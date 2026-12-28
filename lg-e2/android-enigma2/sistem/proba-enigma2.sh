#!/bin/bash
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# A whole Enigma2 of the application (sistem.tar.gz), run with qemu-arm on this computer, playing channels by itself (plugin-proba/proba-canal.py) into
# televizor-proba.py. No Android and no virtual machine, but minutes of processor: only through the common lock (o_proba.py --liber 8).
#   wsl -e bash proba-enigma2.sh WORK [bits of the codecs: picture,sound]
#   RADACINA=folder: another unpacked system (two runs at once need two); IESIRE=folder for its files; PROBA=- : no test inside, Enigma2 as a person leaves it;
#   TUNER=1: with the demultiplexer of tuner.so (WORK/bin, compileaza-tuner.sh), and the recordings in WORK/ts sent by a pretended receiver (receptor-fals.py)
#   MEMORIE=1: its memory once a minute (memorie-qemu.py) in OUT/memorie.txt
W=$1; D=$(cd "$(dirname "$0")" && pwd); R=${RADACINA:-$W/e2r}; O=${IESIRE:-$W/enigma2-qemu}; N=hds.e2.$$; mkdir -p "$O"; rm -f "$O/enigma2.log"
# the whole system only once (minutes on a Windows disk), then only our own files over it, as fa-tot.sh puts them in the archive
if [ ! -f "$R/.gata" ] || [ "$W/rootfs.tar" -nt "$R/.gata" ]; then mkdir -p "$R"; tar xzf "$W/sistem.tar.gz" -C "$R" --overwrite && touch "$R/.gata"; echo "unpacked"; fi
cp -r "$W/ale-noastre/." "$R/"; for f in "$D"/../plugin-proba/*.py "$D"/../plugin-proba/*.json; do case $f in */proba-*) ;; *) cp "$f" "$R/usr/lib/enigma2/python/Plugins/SystemPlugins/HdsAndroid/" ;; esac; done
# changes of the image taken early (petice.sh): over the files of the image, whose compiled ones are then old
[ -z "$FARA_PETICE" ] && [ -d "$W/petice/gata" ] && (cd "$W/petice/gata" && find . -name '*.py') | while read -r f; do cp "$W/petice/gata/$f" "$R/$f"; rm -f "$R/${f}c"; done
cp "$D"/../plugin-proba/proba-*.py "$R/usr/lib/hds/"
cp /etc/resolv.conf "$R/etc/resolv.conf"		# as Sistem.retea() does on a television
mkdir -p "$R"/{tmp,run,var/volatile/tmp,var/volatile/log,home/root/logs,media/hdd,dev/input,dev/shm,dev/dvb/adapter0,proc/stb/vmpeg/0,sys/class/net}
for f in dev/input/event0 dev/dvb/adapter0/video0 dev/dvb/adapter0/audio0; do ln -sf /dev/null "$R/$f"; done
echo "0xf0000000-0xf2102000 34611200 application" > "$R/proc/vmallocinfo"; rm -f "$R"/proc/stb/vmpeg/0/dst_*
mkdir -p "$R/run/hds-bara-pornire"; rm -f "$R/run/hds-bara-pornire/pasi" "$R/run/hds-primul-ecran"		# as Pornire.java: Enigma2 writes here its steps and the sign of its first window
[ -n "$HDS_CANALE" ] && rm -f "$R/etc/enigma2/hdsandroid-canale.json"
grep -q ultimaVazuta "$R/etc/enigma2/settings" || printf "config.hdsatelit.jurnal.ultimaVazuta=$(sed -n 's/^version=//p' "$R/etc/image-version")"'\nconfig.hdsatelit.cautaSetariAnuntat=True\nconfig.osd.language=ro_RO\nconfig.plugins.hdswebcontrol.activ=False\n' >> "$R/etc/enigma2/settings"
python3 "$D/../canale-proba.py" "$W/clipuri" > /dev/null & H=$!
[ "$PROBA" = proba-emby.py ] && { python3 "$D/../emby-fals.py" "$W/clipuri/emby" > "$O/emby.txt" 2>&1 & H="$H $!"; }
[ -n "$TUNER" ] && { cp "$W/bin/tuner.so" "$R/usr/lib/hds/"; server=(); [ "$PROBA" = proba-retea.py ] && server=(8001 second); python3 "$D/../receptor-fals.py" "$W/ts" "${server[@]}" > "$O/receptor-fals.txt" 2>&1 & H="$H $!"; }
LP=$R/usr/lib:$R/lib:$R/usr/lib/pulseaudio; PRE=${TUNER:+$R/usr/lib/hds/tuner.so:}$R/usr/lib/hds/ecran.so:$R/usr/lib/hds/radacina.so; LD=$R/lib/ld-linux-armhf.so.3; cd "$R/home/root"
BAZA=0x200000000; [ "$PROBA" = - ] && P= || P=/usr/lib/hds/${PROBA:-proba-canal.py}; M=
[ -n "$MEMORIE" ] && { python3 "$D/memorie-qemu.py" $N $BAZA ${TIMP:-420} > "$O/memorie.txt" 2>&1 & M=$!; }
timeout ${TIMP:-420} env -i HDS_RAD=$R HDS_LDSO=$LD HDS_LIBP=$LP HDS_PRE=$PRE HDS_ECRAN=$N HDS_REDARE=$N.redare HDS_PROBA=${P} HDS_JURNAL_AFARA=1 HDS_PRIMUL_ECRAN=/run/hds-primul-ecran HDS_TELEVIZOR_FALS=1 ${TUNER:+HDS_DEMUX=1 HDS_TUNER_LOG=1} HDS_MINUTE=${HDS_MINUTE:-5} HDS_FARA_ANIMATII=$HDS_FARA_ANIMATII HDS_CANALE=$HDS_CANALE HDS_TARA=${HDS_TARA:-RO} MALLOC_ARENA_MAX=2 \
	PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/home/root LANG=C.UTF-8 TMPDIR=/tmp GCONV_PATH=$R/usr/lib/gconv LOCPATH=$R/usr/lib/locale TZDIR=$R/usr/share/zoneinfo TZ=Europe/Bucharest \
	nice -n 10 qemu-arm -B $BAZA $LD --library-path $LP --preload $PRE --argv0 /usr/bin/enigma2 $R/usr/bin/enigma2 2>&1 | VMPEG=$R/proc/stb/vmpeg/0 python3 "$D/televizor-proba.py" $N "$O" ${2:-}
echo "test helpers: $H $M"; kill $H $M 2>/dev/null
# As Sistem.ramase(): what Enigma2 has left running. Only by number, from a list of the processes of exactly this run (its HDS_REDARE; ecran.c takes HDS_ECRAN away from the
# programs started by Enigma2), printed first; a longer list is a mistake.
L=$(for p in /proc/[0-9]*; do [ -r $p/environ ] && tr '\0' '\n' < $p/environ | grep -qxF "HDS_REDARE=$N.redare" && echo ${p#/proc/}; done 2>/dev/null)
for p in $L; do echo "left running after the end: $p $(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | sed 's/.*--argv0//' | cut -c1-160)"; done
if [ $(echo $L | wc -w) -gt 6 ]; then echo "too many, none is stopped"; elif [ -n "$L" ]; then kill -9 $L; fi
tail -4 "$O/enigma2.log"
