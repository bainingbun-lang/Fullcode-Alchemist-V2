from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

_MAX_FILES = 200_000
_MAX_EXPANDED = 2 * 1024 * 1024 * 1024
_CHUNK = 1024 * 1024


def _error(detail: str) -> ValueError:
    return ValueError(
        f"{detail}. Supported sources: local directories, ZIP archives, "
        "or local Git repositories with a full commit revision."
    )


def _safe_parts(name: str) -> tuple[str, ...]:
    if not name or "\\" in name or "\x00" in name:
        raise _error(f"Unsafe archive path: {name!r}")
    path = PurePosixPath(name)
    if path.is_absolute() or re.match(r"^[A-Za-z]:", name):
        raise _error(f"Absolute archive path: {name!r}")
    parts = tuple(part for part in path.parts if part not in ("", "."))
    if not parts or any(part == ".." for part in parts):
        raise _error(f"Archive path escapes its root: {name!r}")
    return parts


def _write_member(root: Path, parts: tuple[str, ...], chunks, size: int,
                  seen: set[tuple[str, ...]], budget: list[int], mode: int = 0) -> None:
    if parts in seen:
        raise _error(f"Repeated archive member: {'/'.join(parts)}")
    seen.add(parts)
    if len(seen) > _MAX_FILES:
        raise _error("Archive contains too many entries")
    if size < 0 or budget[0] + size > _MAX_EXPANDED:
        raise _error("Archive exceeds the expanded size limit")
    budget[0] += size
    target = root.joinpath(*parts)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() or target.is_symlink():
        raise _error(f"Archive members collide at: {'/'.join(parts)}")
    written = 0
    with target.open("xb") as output:
        for chunk in chunks:
            written += len(chunk)
            if written > size or budget[0] - size + written > _MAX_EXPANDED:
                raise _error("Archive member exceeds its declared size")
            output.write(chunk)
    if written != size:
        raise _error(f"Truncated archive member: {'/'.join(parts)}")
    target.chmod((mode & 0o777) if mode else 0o644)


def _extract_zip(archive: Path, destination: Path) -> Path:
    seen: set[tuple[str, ...]] = set()
    budget = [0]
    try:
        with zipfile.ZipFile(archive) as bundle:
            for info in bundle.infolist():
                parts = _safe_parts(info.filename.rstrip("/"))
                mode = info.external_attr >> 16
                file_type = stat.S_IFMT(mode)
                if file_type and file_type not in (stat.S_IFREG, stat.S_IFDIR):
                    raise _error(f"Special ZIP entry is not allowed: {info.filename!r}")
                if info.is_dir():
                    if parts in seen:
                        raise _error(f"Repeated archive member: {info.filename!r}")
                    seen.add(parts)
                    if len(seen) > _MAX_FILES:
                        raise _error("Archive contains too many entries")
                    destination.joinpath(*parts).mkdir(parents=True, exist_ok=True)
                    continue
                with bundle.open(info) as stream:
                    _write_member(destination, parts, iter(lambda: stream.read(_CHUNK), b""),
                                  info.file_size, seen, budget, mode & 0o777)
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        raise _error(f"Cannot extract ZIP archive: {exc}") from exc
    return _effective_root(destination)


def _extract_tar_stream(stream, destination: Path) -> Path:
    seen: set[tuple[str, ...]] = set()
    budget = [0]
    count = 0
    try:
        with tarfile.open(fileobj=stream, mode="r|*") as archive:
            for member in archive:
                count += 1
                if count > _MAX_FILES:
                    raise _error("Archive contains too many entries")
                parts = _safe_parts(member.name.rstrip("/"))
                if member.isdir():
                    if parts in seen:
                        raise _error(f"Repeated archive member: {member.name!r}")
                    seen.add(parts)
                    destination.joinpath(*parts).mkdir(parents=True, exist_ok=True)
                elif member.isfile():
                    source = archive.extractfile(member)
                    if source is None:
                        raise _error(f"Cannot read archive member: {member.name!r}")
                    with source:
                        _write_member(destination, parts,
                                      iter(lambda: source.read(_CHUNK), b""),
                                      member.size, seen, budget, member.mode)
                else:
                    raise _error(f"Special archive entry is not allowed: {member.name!r}")
    except (tarfile.TarError, OSError) as exc:
        raise _error(f"Cannot extract Git archive: {exc}") from exc
    return _effective_root(destination)


def _effective_root(destination: Path) -> Path:
    entries = list(destination.iterdir())
    if len(entries) == 1 and entries[0].is_dir() and not entries[0].is_symlink():
        return entries[0]
    return destination


def _copy_directory(source: Path, destination: Path) -> Path:
    source_real = source.resolve()
    destination_real = destination.resolve()
    if destination_real == source_real or source_real in destination_real.parents:
        raise _error("Destination cannot be inside the source directory")

    def copy_tree(src: Path, dst: Path, create: bool = True) -> None:
        if create:
            dst.mkdir()
        with os.scandir(src) as scan:
            for entry in scan:
                if entry.name == ".git":
                    continue
                info = entry.stat(follow_symlinks=False)
                source_child = Path(entry.path)
                destination_child = dst / entry.name
                if stat.S_ISDIR(info.st_mode):
                    copy_tree(source_child, destination_child)
                elif stat.S_ISREG(info.st_mode):
                    shutil.copyfile(source_child, destination_child, follow_symlinks=False)
                    shutil.copystat(source_child, destination_child, follow_symlinks=False)
                else:
                    raise _error(f"Directory contains symlink or special file: {source_child}")

    copy_tree(source, destination, create=False)
    return destination


def _copy_git_revision(source: Path, destination: Path, revision: str) -> Path:
    if not re.fullmatch(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", revision):
        raise _error("Git revision must be a full SHA-1 or SHA-256 commit ID")
    top = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "--show-toplevel"],
        check=False, capture_output=True, text=True,
    )
    if top.returncode or Path(top.stdout.strip()).resolve() != source.resolve():
        raise _error("Git source must be the repository root, not a subdirectory")
    resolved = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "--verify", f"{revision}^{{commit}}"],
        check=False, capture_output=True, text=True,
    )
    if resolved.returncode or resolved.stdout.strip().lower() != revision.lower():
        raise _error("Git revision is not an exact commit in the local repository")
    process = subprocess.Popen(
        ["git", "-C", str(source), "archive", "--format=tar", revision],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    assert process.stdout is not None
    try:
        root = _extract_tar_stream(process.stdout, destination)
    except Exception:
        process.kill()
        process.wait()
        process.stdout.close()
        if process.stderr is not None:
            process.stderr.close()
        raise
    process.stdout.close()
    stderr = process.stderr.read() if process.stderr is not None else b""
    result = process.wait()
    if process.stderr is not None:
        process.stderr.close()
    if result:
        raise _error(f"git archive failed ({result}): {stderr.decode(errors='replace').strip()}")
    return root


def import_project(source: Path, destination: Path, revision: str | None = None) -> Path:
    source = Path(source)
    destination = Path(destination)
    if not source.exists():
        raise _error(f"Source does not exist: {source}")
    if destination.exists() or destination.is_symlink():
        raise _error(f"Destination already exists: {destination}")
    if not source.is_dir() and not zipfile.is_zipfile(source):
        raise _error(f"Unsupported source: {source}")

    if source.is_dir():
        source_info = source.lstat()
        if not stat.S_ISDIR(source_info.st_mode):
            raise _error("Source directory cannot be a symlink or special file")
        destination_real = destination.resolve()
        source_real = source.resolve()
        if destination_real == source_real or source_real in destination_real.parents:
            raise _error("Destination cannot be inside the source directory")

    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.mkdir()
    try:
        if source.is_dir() and revision is not None:
            result = _copy_git_revision(source, destination, revision)
        elif source.is_dir():
            _copy_directory(source, destination)
            result = destination
        else:
            if revision is not None:
                raise _error("A revision can only be used with a local Git repository")
            result = _extract_zip(source, destination)
        return result
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise
