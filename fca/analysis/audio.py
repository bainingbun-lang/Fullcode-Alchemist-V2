from __future__ import annotations

import re

from fca.analysis.shader_extract import _TOKEN, _blank_token, _literal_text

_AUDIO_API = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?:SDL_OpenAudioDevice|SDL_QueueAudio|Mix_OpenAudio|Mix_LoadWAV|Mix_PlayMusic)"
    r"(?![A-Za-z0-9_])"
)
_AUDIO_FORMAT = re.compile(r"\.(?:wav|ogg|mp3)(?![A-Za-z0-9_])", re.IGNORECASE)


def detect_audio(source: str) -> dict:
    code = _TOKEN.sub(_blank_token, source)
    apis = sorted(set(_AUDIO_API.findall(code)))
    formats = sorted({
        match.group().lower()
        for token in _TOKEN.finditer(source)
        if token.group("literal") is not None
        for match in _AUDIO_FORMAT.finditer(_literal_text(token))
    })
    return {
        "apis": apis,
        "formats": formats,
        "uses_mixer": any(api.startswith("Mix_") for api in apis),
    }
