# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Same-origin elFinder connector. Each worker owns a short-lived ftputil client."""
import base64
import hashlib
import html
from mimetypes import guess_type
import os
import posixpath as posix
import stat

from twisted.web import resource

ROOT = "/usr/share/hds-ftp-web"


def available():
    from importlib.util import find_spec
    return os.path.isfile(ROOT + "/public/js/elfinder.min.js") and find_spec("ftputil") is not None


def connect():
    import ftputil
    from Components import HdsParolaLocala as pwd
    password = pwd.parolaSalvata() if pwd.ceruta(pwd.FTP) else ""
    ftp = ftputil.FTPHost("127.0.0.1", "root", password, timeout=15, encoding="utf-8")
    ftp.use_list_a_option = True
    return ftp


def path_of(token):
    if not token.startswith("f1_"):
        raise ValueError
    path = "/" + base64.urlsafe_b64decode(token[3:] + "===").decode().lstrip("/")
    if target(path) != token or posix.normpath(path) != path:
        raise ValueError
    return path


def join(folder, name):
    if name in ("", ".", "..") or any(c in name for c in "/\0\r\n"):
        raise ValueError
    return posix.join(folder, name)


def entry(ftp, path):
    if path == "/":
        return dict(name="/", hash=target("/"), volumeid="f1_", mime="directory",
                    read=1, write=1, locked=1, dirs=1, size=0, ts=0)
    info = ftp.lstat(path)
    link = stat.S_ISLNK(info.st_mode)
    folder = stat.S_ISDIR(info.st_mode) or (link and ftp.path.isdir(path))
    name = posix.basename(path)
    mime = guess_type(name, strict=False)[0] or "text/plain"
    if name.lower().endswith((".ts", ".ipk", ".so", ".dat", ".bin")):
        mime = "application/octet-stream"
    item = dict(name=name, hash=target(path), phash=target(posix.dirname(path)),
                read=1, write=1, locked=0, ts=int(info.st_mtime or 0), size=info.st_size,
                mime="directory" if folder else mime, isowner=1, perm="%03o" % (info.st_mode & 0o777))
    if folder:
        item["dirs"] = 1
    return item


def listing(ftp, folder):
    return [entry(ftp, join(folder, name)) for name in ftp.listdir(folder)]


def options():
    return dict(path="/", separator="/", disabled=["archive", "extract", "resize", "netmount",
                "search", "zipdl", "quicklook", "duplicate"], uploadMaxConn=1,
                uploadOverwrite=1, copyOverwrite=0, archivers={"create": [], "extract": []})


def copy(ftp, source, dest):
    if ftp.path.islink(source):
        raise ValueError
    if ftp.path.isdir(source):
        ftp.mkdir(dest)
        for name in ftp.listdir(source):
            copy(ftp, join(source, name), join(dest, name))
    else:
        with ftp.open(source, "rb") as src, ftp.open(dest, "wb") as out:
            ftp.copyfileobj(src, out, max_chunk_size=65536)


def upload(ftp, folder, args, names):
    # elFinder serializes the ranges when uploadMaxConn=1. Store beside the
    # destination and commit by RNTO only after the last byte has arrived.
    chunk = args.get(b"chunk", [b""])[0].decode()
    data = args[b"upload[]"]
    if chunk:
        if b"range" not in args:
            return dict(added=[entry(ftp, join(folder, data[0].decode()))])
        name = chunk.rsplit(".", 2)[0]
        dest = join(folder, name)
        offset, length, size = map(int, args[b"range"][0].split(b","))
        key = hashlib.sha256(dest.encode() + args[b"cid"][0]).hexdigest()
        temp = join(folder, ".elfinder-" + key)
        if length != len(data[0]) or offset < 0 or offset + length > size:
            raise ValueError
        if offset and ftp.stat(temp).st_size != offset:
            raise ValueError
        with ftp.open(temp, "wb", rest=offset or None) as out:
            out.write(data[0])
        if offset + length == size:
            ftp.rename(temp, dest)
            return dict(_chunkmerged=key, _name=name, added=[])
        return dict(added=[])
    if not names or len(data) != len(names):
        raise ValueError
    added = []
    for name, content in zip(names, data):
        path = folder
        for part in name.split("/"):
            path = join(path, part)
        parent = posix.dirname(path)
        if parent != folder:
            ftp.makedirs(parent, exist_ok=True)
        with ftp.open(path, "wb") as out:
            out.write(content)
        added.append(entry(ftp, path))
    return dict(added=added)


def command(ftp, args, names):
    def arg(key):
        return args.get(key, [b""])[0].decode()
    cmd = arg(b"cmd")
    path = path_of(arg(b"target")) if arg(b"target") else "/"
    paths = [path_of(value.decode()) for value in args.get(b"targets[]", [])]
    if cmd in ("mkdir", "mkfile", "upload", "get", "put", "rename") and not arg(b"target"):
        return dict(error="errCmdParams")
    if cmd == "open":
        files = listing(ftp, path)
        parent = path
        while parent != "/":
            parent = posix.dirname(parent)
            files.append(entry(ftp, parent))
        return dict(cwd=entry(ftp, path), files=files, options=options(), api="2.1",
                    uplMaxSize="2M", uplMaxFile=20, netDrivers=[])
    if cmd in ("tree", "parents"):
        tree = []
        while True:
            if cmd == "parents":
                path = posix.dirname(path)
            tree.extend(x for x in listing(ftp, path) if x["mime"] == "directory")
            if cmd == "tree" or path == "/":
                break
        return dict(tree=tree)
    if cmd == "ls":
        return dict(list={target(join(path, n)): n for n in ftp.listdir(path)})
    if cmd == "info":
        return dict(files=[entry(ftp, p) for p in paths])
    if cmd == "size":
        # Do not crawl virtual filesystems in the background for a status label.
        return dict(size=sum(ftp.lstat(p).st_size for p in paths
                             if p != "/" and not ftp.path.isdir(p)))
    if cmd == "upload":
        return upload(ftp, path, args, names)
    if cmd in ("mkdir", "mkfile", "rename"):
        dest = join(posix.dirname(path) if cmd == "rename" else path, arg(b"name"))
        if ftp.path.exists(dest) or ftp.path.islink(dest):
            return dict(error="errExists")
        if cmd == "mkdir":
            ftp.mkdir(dest)
        elif cmd == "mkfile":
            with ftp.open(dest, "wb"):
                pass
        elif path != "/":
            ftp.rename(path, dest)
        return dict(added=[entry(ftp, dest)], removed=[target(path)] if cmd == "rename" else [])
    if cmd == "paste":
        folder = path_of(arg(b"dst"))
        cut = arg(b"cut") == "1"
        added, removed = [], []
        # Check the whole selection before moving the first item.
        pairs = [(src, join(folder, posix.basename(src))) for src in paths]
        if len({dest for _, dest in pairs}) != len(pairs):
            return dict(error="errExists")
        for source, dest in pairs:
            if dest.startswith(source + "/") or ftp.path.exists(dest) or ftp.path.islink(dest):
                return dict(error="errExists")
        for source, dest in pairs:
            if cut:
                ftp.rename(source, dest)
                removed.append(target(source))
            else:
                copy(ftp, source, dest)
            added.append(entry(ftp, dest))
        return dict(added=added, removed=removed)
    if cmd == "rm" and "/" not in paths:
        for p in paths:
            if ftp.path.islink(p) or not ftp.path.isdir(p):
                ftp.remove(p)
            else:
                ftp.rmtree(p)
        return dict(removed=[target(p) for p in paths])
    if cmd == "chmod":
        for p in paths:
            ftp.chmod(p, int(arg(b"mode"), 8))
        return dict(changed=[entry(ftp, p) for p in paths])
    if cmd == "get":
        with ftp.open(path, "rb") as src:
            content = src.read(1048577)
        if len(content) > 1048576:
            return dict(error="errFileTooLarge")
        return dict(content=content.decode("utf-8"), encoding="UTF-8")
    if cmd == "put":
        content = args[b"content"][0]
        with ftp.open(path, "wb") as out:
            out.write(content)
        return dict(changed=[entry(ftp, path)])
    return dict(error="errUnknownCmd")


class Stream:
    def __init__(self, path):
        self.ftp = connect()
        try:
            self.size = self.ftp.stat(path).st_size
            self.file = self.ftp.open(path, "rb")
        except Exception:
            self.ftp.close()
            raise

    def __enter__(self):
        return self

    def read(self, size):
        return self.file.read(size)

    def __exit__(self, *exc):
        self.ftp.close()


def open_download(path):
    stream = Stream(path)
    return stream, stream.size, posix.basename(path)


def child(path, panel, respond, download):
    if path == b"assets":
        from twisted.web.static import File
        return File(ROOT + "/public")
    if path != b"ftp":
        return resource.NoResource()

    class Connector(resource.Resource):
        isLeaf = True

        def render(self, request):
            from .fisiere_web import gate, FisiereError
            try:
                session = gate(request, panel)
                args = request.args
                if args.get(b"cmd") == [b"file"]:
                    return download(request, path_of(args[b"target"][0].decode()), session, open_download)
                # Twisted keeps the payload but drops multipart filenames.
                ctype = request.getHeader("content-type") or ""
                raw = request.content.read() if ctype.startswith("multipart/") and b"chunk" not in args else b""

                def work():
                    try:
                        names = []
                        if raw:
                            from email import message_from_bytes, policy
                            msg = message_from_bytes(b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + raw,
                                                     policy=policy.default)
                            names = [p.get_filename() for p in msg.iter_parts() if p.get_filename()]
                        with connect() as ftp:
                            return command(ftp, args, names)
                    except (ValueError, KeyError, IndexError, UnicodeError):
                        return dict(error="errCmdParams")
                    except Exception:
                        return dict(error="errAccess")
                return respond(request, work)
            except FisiereError as error:
                request.setResponseCode(error.status)
                return b'{"error":"errAccess"}'
            except (ValueError, KeyError, IndexError):
                return b'{"error":"errCmdParams"}'
    return Connector()


def locale():
    try:
        from Components.Language import language
        code = language.getLanguage().split("_")[0].lower()
    except (ImportError, AttributeError):
        code = "ro"
    return {"pt": "pt_BR", "zh": "zh_CN", "nb": "no"}.get(code, code)


def target(path):
    raw = (path.strip("/") or "/").encode("utf-8")
    return "f1_" + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def page(request, panel, core):
    lang = locale()
    translation = ""
    if os.path.isfile(ROOT + "/public/js/i18n/elfinder." + lang + ".js"):
        translation = '<script src="/files/assets/js/i18n/elfinder.%s.js"></script>' % lang
    else:
        lang = "en"
    buttons = []
    items = core._default_shortcuts()
    if not any(item["id"] == "default-recordings" for item in items):
        from .fisiere_web import _
        items.append(dict(id="default-recordings", path="/media/hdd/movie", name=_("Înregistrări")))
    for item in items:
        if item["id"] not in ("default-extensions", "default-tuxbox", "default-satellites",
                              "default-logs", "default-recordings", "default-media", "default-run-media"):
            continue
        path = item["path"]
        folder = os.path.dirname(path) if path.endswith("/satellites.xml") else path
        buttons.append('<button type="button" data-dir="%s" data-file="%s">%s</button>' %
                       (target(folder), target(path) if path != folder else "", html.escape(item["name"])))
    request.setHeader(b"content-security-policy",
                      b"default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                      b"script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    return (_PAGE.replace("@LANG@", lang).replace("@CSS@", panel._STIL_COMUN)
            .replace("@I18N@", translation).replace("@LINKS@", "".join(buttons))).encode()


_PAGE = """<!DOCTYPE html>
<html lang="@LANG@"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FTP | HD Satelit</title>
<link rel="stylesheet" href="/files/assets/ui/jquery-ui.min.css">
<link rel="stylesheet" href="/files/assets/css/elfinder.min.css">
<link rel="stylesheet" href="/files/assets/css/theme.css">
<style>
@CSS@
#ftpLinks{display:flex;gap:.45rem;overflow:auto;padding:.45rem 0}
#ftpLinks button{white-space:nowrap;border:1px solid var(--bordura);border-radius:.5rem;
 background:var(--panou);color:var(--text);padding:.55rem .8rem;cursor:pointer}
#ftpLinks button:hover,#ftpLinks button:focus{background:var(--accent);color:white}
#ftp,#ftp .ui-widget-content,#ftp .elfinder-cwd,#ftp .elfinder-workzone,#ftp .elfinder-cwd tr,
#ftp .elfinder-navbar,#ftp .elfinder-cwd-filename,#ftp .elfinder-navbar-dir,#ftp .ui-widget-header,
#ftp .elfinder-button,#ftp .elfinder-statusbar,#ftp .elfinder-cwd th,#ftp .elfinder-cwd td{
 background-color:var(--panou);color:var(--text);border-color:var(--bordura);text-shadow:none}
#ftp .ui-widget-header,#ftp .elfinder-cwd th,#ftp .elfinder-statusbar{background-image:none}
#ftp .elfinder-cwd tr:nth-child(even) td{background-color:var(--fundal)}
#ftp .ui-state-active,#ftp .ui-state-hover,#ftp .ui-selected td,#ftp .ui-selected .elfinder-cwd-filename,
#ftp .elfinder-cwd tr.ui-selected:nth-child(even) td{background:var(--accent);color:white}
#ftp .elfinder-cwd-select input{accent-color:var(--accent);cursor:pointer}
#ftp .elfinder-cwd-file.ui-selected .elfinder-cwd-filename{background:var(--accent)}
#ftp .ui-dialog-content,#ftp .elfinder-dialog,#ftp .elfinder-contextmenu{background:var(--panou);color:var(--text)}
#ftp{border-radius:8px;overflow:hidden}
</style></head>
<body><div id="ftpLinks">@LINKS@</div><div id="ftp"></div>
<script src="/files/assets/js/jquery.min.js"></script>
<script src="/files/assets/ui/jquery-ui.min.js"></script>
<script src="/files/assets/js/elfinder.min.js"></script>
@I18N@
<script>
$(function(){
 if(location.search) history.replaceState(null,'','/files');
 const box = document.getElementById('ftp');
 const height = () => Math.max(230, window.innerHeight - box.getBoundingClientRect().top - 16);
 const fm = $('#ftp').elfinder({
   url:'/files/ftp', requestType:'post', lang:'@LANG@', cssAutoLoad:false,
   rememberLastDir:false, useBrowserHistory:false, defaultView:'list',
   uploadMaxChunkSize:1048576, height:height(), resizable:false,
   uiOptions:{cwd:{showSelectCheckboxUA:['All']},toolbar:[['back','forward','up'],['mkdir','mkfile','upload','download'],
     ['copy','cut','paste'],['rename','edit','chmod','rm'],['view','sort','info']]}
 }).elfinder('instance');
 $('#ftpLinks button').on('click',function(){
   const link = this.dataset;
   if(link.file) fm.one('cwdrender',function(){
     if(fm.cwd().hash===link.dir) fm.trigger('selectfiles',{files:[link.file]});
   });
   fm.request({data:{cmd:'open',target:link.dir}});
 });
 $('<button type="button" id="ftpReload">').text(fm.i18n('cmdreload'))
   .on('click',()=>fm.exec('reload')).prependTo('#ftpLinks');
 $(window).on('resize',()=>fm.resize('auto',height()));
});
</script></body></html>"""
