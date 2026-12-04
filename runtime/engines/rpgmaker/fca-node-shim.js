(function () {
    if (typeof require === "function") return;
    var KEY = "fca:file:", DIR = "fca:dir:";
    var manifest = { files: {}, dirs: {} };
    try {
        var m = new XMLHttpRequest();
        m.open("GET", "fca-manifest.json", false);
        m.send();
        manifest = JSON.parse(m.responseText);
    } catch (e) {}

    function norm(p) {
        var out = [];
        String(p).replace(/\\/g, "/").split("/").forEach(function (s) {
            if (s === "..") out.pop(); else if (s && s !== ".") out.push(s);
        });
        return out.join("/");
    }
    function lead(p) { return String(p).charAt(0) === "/"; }
    function trail(p) { return /\/$/.test(String(p)); }
    var path = {
        sep: "/",
        normalize: function (p) { return (lead(p) ? "/" : "") + norm(p) + (trail(p) && norm(p) ? "/" : ""); },
        join: function () {
            var parts = Array.prototype.slice.call(arguments).filter(Boolean);
            var joined = parts.join("/");
            return (lead(joined) ? "/" : "") + norm(joined) + (trail(parts[parts.length - 1] || "") && norm(joined) ? "/" : "");
        },
        resolve: function () { return "/" + norm(Array.prototype.slice.call(arguments).join("/")); },
        dirname: function (p) { var n = norm(p).split("/"); n.pop(); return "/" + n.join("/"); },
        basename: function (p, ext) {
            var b = norm(p).split("/").pop();
            return ext && b.slice(-ext.length) === ext ? b.slice(0, -ext.length) : b;
        },
        extname: function (p) { var b = path.basename(p), i = b.lastIndexOf("."); return i > 0 ? b.slice(i) : ""; }
    };

    function stored(n) { return localStorage.getItem(KEY + n); }
    function readAsset(n) {
        var x = new XMLHttpRequest();
        x.open("GET", encodeURI(n), false);
        x.overrideMimeType("text/plain; charset=utf-8");
        x.send();
        return x.responseText;
    }
    function fail(code, p) { var e = new Error(code + ": " + p); e.code = code; return e; }
    var fs = {
        existsSync: function (p) {
            var n = norm(p);
            return n === "" || stored(n) !== null || !!manifest.files[n] || !!manifest.dirs[n] || localStorage.getItem(DIR + n) !== null;
        },
        readFileSync: function (p) {
            var n = norm(p), v = stored(n);
            if (v !== null) return v;
            if (manifest.files[n]) return readAsset(n);
            throw fail("ENOENT", p);
        },
        writeFileSync: function (p, data) { localStorage.setItem(KEY + norm(p), String(data)); },
        mkdirSync: function (p) { localStorage.setItem(DIR + norm(p), "1"); },
        unlinkSync: function (p) { localStorage.removeItem(KEY + norm(p)); },
        renameSync: function (a, b) { fs.writeFileSync(b, fs.readFileSync(a)); fs.unlinkSync(a); },
        readdirSync: function (p) {
            var n = norm(p), prefix = n ? n + "/" : "", seen = {};
            Object.keys(manifest.files).forEach(function (f) { if (f.indexOf(prefix) === 0) seen[f.slice(prefix.length).split("/")[0]] = 1; });
            for (var i = 0; i < localStorage.length; i++) {
                var k = localStorage.key(i);
                if (k.indexOf(KEY + prefix) === 0) seen[k.slice(KEY.length + prefix.length).split("/")[0]] = 1;
            }
            return Object.keys(seen);
        },
        statSync: function (p) {
            var n = norm(p), dir = n === "" || !!manifest.dirs[n] || localStorage.getItem(DIR + n) !== null;
            if (!dir && !fs.existsSync(p)) throw fail("ENOENT", p);
            return { isDirectory: function () { return dir; }, isFile: function () { return !dir; }, size: 0, mtime: new Date() };
        },
        readFile: function (p, o, cb) {
            cb = cb || o;
            try { cb(null, fs.readFileSync(p)); } catch (e) { cb(e); }
        },
        writeFile: function (p, d, o, cb) {
            cb = cb || o;
            try { fs.writeFileSync(p, d); cb(null); } catch (e) { cb(e); }
        }
    };

    var noop = function () {};
    var loose = new Proxy(function () {}, {
        get: function (t, k) { return k === "get" ? function () { return loose; } : k === "isFullscreen" ? false : loose; },
        apply: function () { return loose; }
    });
    var nw = { Window: { get: function () { return loose; } }, App: { argv: [], dataPath: "/" }, Screen: loose };
    window.nw = nw;
    window.process = {
        platform: "android", versions: {}, argv: [], env: {}, cwd: function () { return "/"; },
        mainModule: { filename: "/index.html" }, nextTick: function (f) { setTimeout(f, 0); },
        on: noop, exit: noop
    };
    var modules = { fs: fs, path: path, "nw.gui": nw, os: { platform: function () { return "android"; }, EOL: "\n" } };
    window.require = function (name) {
        if (modules[name]) return modules[name];
        throw new Error("Cannot find module '" + name + "'");
    };
})();
