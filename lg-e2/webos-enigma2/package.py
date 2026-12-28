# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-only
"""The package of HD Satelit E2 for LG televisions.

package.py WORK [--small VERSION] [--trial]
WORK holds sistem.tar.gz (the system of Enigma2 made for the Android application), tuner.so, retea.py, bridge (bridge.c compiled), webos.so and ecran.so (lib.sh) and stage/ (prepare.NEEDED).
--small: without the system, to free the place of the old version on a television without room for two; it is replaced at once by the whole one.
--trial: with dev/trial.sh, which takes changed files from the RAM of the television. Never for people.
The page is looked at while it runs with the inspector of the Developer Mode of the television (dev/tv.py eval), the service through its log in /tmp."""
import io
import json
import posixpath
import shutil
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ipk  # noqa: E402
import prepare  # noqa: E402
import steps  # noqa: E402

SKIP = ("media/hdd/movie/", "usr/lib/hds/proba-", "usr/lib/hds/aplicatia-proba", "usr/lib/python3.14/site-packages/sitecustomize.py")


def main():
    work, small = Path(sys.argv[1]).resolve(), None
    if "--small" in sys.argv:
        small = sys.argv[sys.argv.index("--small") + 1]
    root, app, svc = work / "root", work / "app", work / "svc"
    for d in (app, svc):
        d.mkdir(exist_ok=True)
        for f in d.iterdir():
            f.unlink()
    for f in ("index.html", "app.js", "appinfo.json"):
        shutil.copyfile(HERE / "web" / f, app / f)
    for f in ("icon.png", "large.png"):
        shutil.copyfile(HERE / f, app / f)
    for f in ("index.js", "package.json", "services.json"):
        shutil.copyfile(HERE / "service" / f, svc / f)
    (svc / "start.sh").write_bytes((HERE / "start.sh").read_bytes().replace(b"\r\n", b"\n"))
    shutil.copyfile(work / "bridge", svc / "bridge")
    if "--trial" in sys.argv:
        (svc / "trial.sh").write_bytes((HERE / "dev/trial.sh").read_bytes().replace(b"\r\n", b"\n"))
    prepare.prepare(work / "stage", root, work / "retea.py", work / "tuner.so", work / "sistem.tar.gz")
    known = {}
    exec((HERE / "start-list.py").read_text(encoding="utf-8"), known)
    (svc / "start.lst").write_bytes("\n".join(known["AHEAD"] + [prepare.BUNDLE, ""]).encode())
    steps.build(root, app, work / "stage")
    version = small or json.loads((app / "appinfo.json").read_text())["version"]

    def system(out, base):
        size, seen = 0, set()
        ipk.folder(out, base + "/root")
        with open(work / "sistem.tar.gz", "rb", buffering=1 << 22) as f, tarfile.open(fileobj=f, mode="r|gz", bufsize=1 << 18) as src:
            for m in src:
                path = posixpath.normpath(m.name)
                # the profile of a flash image belongs only to a receiver
                if path in (".", "etc/hdsatelit-model") or path in prepare.CHANGED + prepare.COMPILED or path.startswith(SKIP):
                    continue
                assert path != ".." and not path.startswith(("/", "../")) and (m.isdir() or m.issym() or m.isfile()), path
                m.name, m.uid, m.gid, m.uname, m.gname, m.mode = base + "/root/" + path, 0, 0, "", "", m.mode & 0o777
                out.addfile(m, src.extractfile(m) if m.isfile() else None)
                size += m.size
                seen.add(path)
        for path in prepare.CHANGED + prepare.COMPILED + (prepare.BUNDLE,):
            size += ipk.add(out, base + "/root/" + path, (root / path).read_bytes(), 0o755 if path.endswith((".so", "/aplay")) else 0o644)
        for path in known["AHEAD"] + ["usr/bin/enigma2", "lib/ld-linux-armhf.so.3", "usr/lib/hds/radacina.so", "usr/lib/libdca.so.0"]:
            assert path in seen, path
        return size
    ipk.build(work / ("com.hdsatelit.e2_%s_all.ipk" % version), app, svc, None if small else system, version)


if __name__ == "__main__":
    main()
