#!/bin/bash
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# The whole trial application from what is already in WORK (README.md: rootfs.tar, ale-noastre, bin): puts our newest files over the system, packs it and
# builds the APK under a name with its sum, so a file that was given to somebody is never replaced:
#   bash fa-tot.sh WORK          -> WORK/apk/hdsatelit-proba-e2-<first 8 of the sha256>.apk
#   bash fa-tot.sh WORK arhiva   -> WORK/sistem.tar.gz and WORK/proba-mica.apk (the application without the archive in it), for the tests in the emulator
#   bash fa-tot.sh WORK oameni VERSION NUMBER   -> WORK/apk/hdsatelit-tv-VERSION-<sum>-nesemnat.apk, the application for people: without our tests and measures.
#                                    It stops when it could not be answered for: an image that is not the published one, another version, files here in no commit, an old list of channels.
set -e
cd "$(dirname "$0")"; W=$(cygpath -m "$(realpath "$1")"); N=$W/ale-noastre
mkdir -p "$N/usr/lib/hds" "$N/usr/lib/python3.14/site-packages" "$N/usr/lib/enigma2/python/Plugins/SystemPlugins/HdsAndroid" "$N/etc/enigma2" "$W/apk"
cp "$W/bin/radacina.so" "$W/bin/ecran.so" sistem/aplicatia-proba.py plugin-proba/proba-*.py "$N/usr/lib/hds/"
cp masoara/sitecustomize.py "$N/usr/lib/python3.14/site-packages/"
for f in plugin-proba/*.py plugin-proba/*.json; do case $f in */proba-*) ;; *) cp "$f" "$N/usr/lib/enigma2/python/Plugins/SystemPlugins/HdsAndroid/" ;; esac; done
cp seminte/* "$N/etc/enigma2/"
mkdir -p "$N/media/hdd/movie"; ls "$W"/filme/*.mkv > /dev/null 2>&1 && cp "$W"/filme/*.mkv "$N/media/hdd/movie/"		# filme-proba.py: the formats, as films; not for people
if [ "$2" = oameni ]; then
	[ -n "$4" ] || { echo "VERSION and NUMBER?"; exit 1; }
	py -3.12 - "$W" "$3" "$(git --no-optional-locks status --porcelain -- . | wc -l)" <<'EOP'
import datetime, json, sys
w, versiune, schimbate = sys.argv[1], sys.argv[2], int(sys.argv[3])
i, a = json.load(open(w + "/imagine.json", encoding="utf-8"))["image"], json.load(open(w + "/adaugate.json", encoding="utf-8"))
zile = (datetime.date.today() - datetime.date(*map(int, a["version"].split(".")[:3]))).days
rele = [t for t, r in (("the image is %s, not %s" % (i["version"], versiune), i["version"] != versiune), ("the image is not published", "published_sha256" not in i),
	("%d files of this folder are in no commit" % schimbate, schimbate > 0), ("the list of channels is %d days old: lista_canalelor.py" % zile, zile > 3)) if r]
sys.exit("STOPPED: " + "; ".join(rele) if rele else 0)
EOP
	O=$W/ale-oameni; mkdir -p "$O"; py -3.12 - "$N" "$O" <<'EOP'
import filecmp, os, re, shutil, sys
n, o = sys.argv[1:3]
fara = re.compile(r"^media/|^usr/lib/hds/(proba-|aplicatia-proba)|^usr/lib/python3\.14/site-packages/sitecustomize\.py$")		# what only tests and measures
bune = set()
for d, _s, f in os.walk(n):
	for x in f:
		r = os.path.relpath(os.path.join(d, x), n).replace("\\", "/")
		if not fara.search(r):
			bune.add(r)
			os.makedirs(os.path.dirname(o + "/" + r), exist_ok=True)
			shutil.copy2(n + "/" + r, o + "/" + r)
for d, _s, f in os.walk(o):		# what was here from another time and is no longer ours
	for x in f:
		if os.path.relpath(os.path.join(d, x), o).replace("\\", "/") not in bune:
			os.remove(os.path.join(d, x))
EOP
	N=$O; export OAMENI="$3 $4"
fi
# where it comes from: the image (din_imagine.py) and the commit of this folder; "changed": files here that are in no commit yet, so it must not be published
py -3.12 - "$W/imagine.json" "$W/origin.json" "$(git rev-parse HEAD)" "$(git --no-optional-locks status --porcelain -- . | wc -l)" <<'EOP'
import json, sys
import os
o = json.load(open(sys.argv[1], encoding="utf-8"))
a = os.path.dirname(sys.argv[1]) + "/adaugate.json"		# packages of ours that are not in the image (sistem/lista_canalelor.py)
if os.path.exists(a):
	o["added"] = [json.load(open(a, encoding="utf-8"))]
o["source"].update(application_commit=sys.argv[3], application_folder="receptor/android-enigma2", application_changed=int(sys.argv[4]) > 0)
json.dump(o, open(sys.argv[2], "w", encoding="utf-8", newline="\n"), indent=1, ensure_ascii=False)
EOP
mkdir -p "$N/usr/share/hdsatelit"; cp "$W/origin.json" "$N/usr/share/hdsatelit/application-origin.json"
py -3.12 -I sistem/petice.py "$W"
nice py -3.12 -I sistem/fa_pachet.py "$W/rootfs.tar" "$W/nou.tar.gz" "$N" "$W/petice/gata" "$W/liste"
nice py -3.12 -I sistem/inchise.py "$W/rootfs.tar" "$W/nou.tar.gz"		# stops here if anything closed is left
mv -f "$W/nou.tar.gz" "$W/sistem.tar.gz"
py -3.12 -I -c "import sys,tarfile; print(sum(-(-m.size // 4096) * 4096 for m in tarfile.open(sys.argv[1]) if m.isreg()))" "$W/sistem.tar.gz" > "$W/marime.txt"		# as it lies on the disk, in blocks of 4 kB
if [ "$2" = arhiva ]; then bash app-proba/construieste.sh "$W"; cp app-proba/build/proba.apk "$W/proba-mica.apk"; exit; fi
nice py -3.12 -I sistem/imparte.py "$W/sistem.tar.gz" "$W"
bash app-proba/construieste.sh "$W" "$W/sistem.tar.gz"
P=app-proba/build/proba.apk; [ -n "$OAMENI" ] && P=app-proba/build/nesemnat.apk
s=$(sha256sum $P | cut -c1-64); f=$W/apk/hdsatelit-proba-e2-${s:0:8}.apk; [ -n "$OAMENI" ] && f=$W/apk/hdsatelit-tv-$3-${s:0:8}-nesemnat.apk
cp $P "$f"
echo "$f $s $(stat -c %s "$f")"
