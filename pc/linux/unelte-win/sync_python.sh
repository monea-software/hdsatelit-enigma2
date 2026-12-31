#!/bin/bash
# WIN1112C: copiaza Python-ul si datele imaginii (Components, Screens, Tools, menu.xml, skin.py, win/python) din arborele win1112a in radacina de proba
# (vroot, litera W:). Foloseste cp -u: numai ce e mai nou.
A=${HDS_WIN_IMAGE:-/d/Programare/hdsatelit-image-win1112a}; V=${1:-/d/Programare/tools/win-build/vroot}
# Every Python package must come from this same tree, including web pages and plugins.
(cd "$A/lib/python" && find . -type f -name '*.py' -print0 | tar --null -T - -cf -) | tar -xf - -C "$V/usr/lib/enigma2/python"
# the root of the repository too (the list of build/root.mk; boxbranding.py and keyids.py of a PC are made by the build)
for f in Navigation NavigationInstance RecordTimer SleepTimer ServiceReference keymapparser mytest skin timer tools GlobalActions e2reactor; do
	cp "$A/$f.py" "$V/usr/lib/enigma2/python/$f.py" || exit 1
done
cp -u $A/data/setup.xml $V/usr/share/enigma2/setup.xml; cp -u $A/data/menu.xml $V/usr/share/enigma2/menu.xml; cp -u $A/skin.py $V/usr/lib/enigma2/python/
cp -u $A/win/python/*.py $V/usr/lib/enigma2/python/
find $V/usr/lib/enigma2/python -name "__pycache__" -type d -prune -exec rm -rf {} + 2>/dev/null
mkdir -p $V/dev/dvb/adapter0 $V/proc/bus; for n in frontend0 frontend1 demux0 demux1 demux2 dvr0 dvr1 dvr2; do [ -e $V/dev/dvb/adapter0/$n ] || : > $V/dev/dvb/adapter0/$n; done
echo sync_python ok
