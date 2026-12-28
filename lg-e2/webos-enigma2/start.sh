#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# start.sh SESSION NAME: Enigma2 of the package in a root of its own, made by the bridge (session() in bridge.c). The program stays where it was installed and is only read; what
# changes at every start is in the folder of the session (RAM), what the person chooses is in state/, which stays when the application is updated.
# Each command here is a process, about 28 ms on the television: as few as possible.
set -eu
R=$1
N=$2
D=$PWD/root
S=$PWD/state
export HDS_RAD="$R" HDS_ECRAN="$N" HDS_REDARE="$N.redare" HDS_VOICE="$N.voice"
export GST_REGISTRY="${HDS_CACHE:-/tmp}/gst-registry.bin" GST_REGISTRY_FORK=no GST_PLUGIN_SYSTEM_PATH_1_0=/usr/lib/gstreamer-1.0
export HDS_LDSO="$R/lib/ld-linux-armhf.so.3"
export HDS_LIBP="$R/usr/lib:$R/lib:$R/usr/lib/pulseaudio"
export HDS_PRE="$R/usr/lib/hds/webos.so:$R/usr/lib/hds/tuner.so:$R/usr/lib/hds/ecran.so:$R/usr/lib/hds/radacina.so"
export HDS_PRIMUL_ECRAN=/run/hds-primul-ecran HDS_DEMUX=1 HDS_TARA=RO HDS_FARA_ANIMATII=1
export HDS_JURNAL_AFARA=1 MALLOC_ARENA_MAX=2 PYTHONDONTWRITEBYTECODE=1
export SSL_CERT_FILE="$D/etc/ssl/certs/ca-certificates.crt"
export GCONV_PATH="$R/usr/lib/gconv" LOCPATH="$R/usr/lib/locale" TZDIR="$D/usr/share/zoneinfo"
export LANG=C.UTF-8 TZ="${HDS_TZ:-Europe/Bucharest}"
if [ -d /tmp/hds-e2-mute ]; then export HDS_NIGHT=1; fi		# our trials at night: no sound, no question
umask 077
# What the program will ask of the flash page by page, about 3 s of it, is read ahead in one go while the rest is prepared.
if [ -f start.lst ]; then ( (cd "$D" && exec cat $(cat ../start.lst) >/dev/null 2>&1) & ); fi
cd "$R"
if [ -d /tmp/hds-e2-first ]; then S=/tmp/hds-e2-first; ln -sfn "$S/enigma2" etc/enigma2; fi		# our trials: the first start of a person, beside the settings of this television
# The first start copies the settings and the lists of the package; the next ones find those of the person.
if [ ! -d "$S/enigma2" ]; then
    mkdir -p "$S"
    rm -rf "$S/.new"
    cp -R "$D/etc/enigma2" "$S/.new"
    mv "$S/.new" "$S/enigma2"
fi
if [ -f "$D/../trial.sh" ]; then . "$D/../trial.sh"; fi
cd home/root
unset LD_LIBRARY_PATH LD_PRELOAD NODE_PATH
if [ -z "${HDS_LOG:-}" ]; then exec >/dev/null 2>&1; fi
export PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/home/root TMPDIR=/tmp
exec "$HDS_LDSO" --library-path "$HDS_LIBP" --preload "$HDS_PRE" --argv0 /usr/bin/enigma2 "$R/usr/bin/enigma2"
