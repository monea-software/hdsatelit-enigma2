# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-only
"""LICENCES.md from the list that the image itself carries: licences.py ARCHIVE.tar.gz OUT.md (the archive that package.py packs)"""
import json
import sys
import tarfile
from pathlib import Path

L, O, P = "usr/share/hdsatelit/licente/lista.json", "usr/share/hdsatelit/application-origin.json", "var/lib/opkg/status"
got = {}
with tarfile.open(sys.argv[1]) as t:
    for m in t:
        n = m.name.lstrip("./")
        if n in (L, O, P):
            got[n] = t.extractfile(m).read().decode("utf-8")
            if len(got) == 3:
                break
d, o = json.loads(got[L]), json.loads(got[O])
inside = {l[9:].strip() for l in got[P].splitlines() if l.startswith("Package: ")}
renamed = {v: k for k, v in d["redenumite"].items()}
text = ["# Licences of HD Satelit E2 for LG televisions", "",
    "The complete texts are in the application: folder `usr/share/hdsatelit/licente` and the screen Information > Licences.", "",
    "- **The application** (this folder, ../android-enigma2, ../tuner-retea/pc/dvbfals): GPL-2.0-only, Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit). `bridge` is linked with the static glibc of the openlgtv toolchain (LGPL-2.1-or-later).",
    "- **Enigma2 of the image**: GPL-2.0-only. HD Satelit %s, commit `%s`, build layer `%s`, archive `%s` (sha256 `%s`)." % (o["image"]["version"], o["source"]["image_commit"], o["source"]["layer_commit"], o["image"]["published_archive"], o["image"]["published_sha256"]),
    "- **glibc**: LGPL-2.1-or-later, changed by `../android-enigma2/sistem/repara_libc.py`.",
    "- **%s** %s: %s, from %s" % (o["added"][0]["package"], o["added"][0]["version"], o["added"][0]["licence"], o["added"][0]["from"]),
    "- No closed program of the maker of a receiver and no file of LG is in the package.", "", "## Parts with their own licence", ""]
text += ["- %s: %s" % (c["nume"], c["licenta"]) for c in d["componente"] if not c.get("pachet") or c["pachet"] in inside or renamed.get(c["pachet"]) in inside]
text += ["", "## Fonts", ""] + ["- %s: %s" % (c["nume"], c["licenta"]) for c in d["fonturi"]]
text += ["", "## Packages of the system", "This is the list of the image; its drivers, firmware and web browser are not in this package.", "", "| Component | Version | Licence |", "|---|---|---|"]
for r in sorted(d["retete"], key=lambda r: r["nume"].lower()):
    if any(p in inside or d["redenumite"].get(p) in inside or renamed.get(p) in inside for p in r["pachete"]):
        l = " AND ".join(r["licente"])
        text.append("| %s | %s | %s |" % (r["nume"], r["versiune"], "GPL-2.0-only (ours)" if l == "CLOSED" else l.replace("|", "or")))
Path(sys.argv[2]).write_text("\n".join(text) + "\n", encoding="utf-8", newline="\n")
print(len(text), "rows,", len(inside), "packages,", [r["nume"] for r in d["retete"] if r["licente"] == ["CLOSED"]])
