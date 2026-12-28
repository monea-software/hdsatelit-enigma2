#!/bin/bash
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# What the player of the image writes to the decoder: its own gstreamer and sinks, run with qemu-arm (light, no virtual machine), over radacina.so and ecran.so,
# with decodor-proba.py as the decoder:
# WORK/clipuri is served on http://127.0.0.1:18099/
#   bash proba-redare.sh WORK OUT URI [seconds]        WORK/gst/r = lib, usr/lib/lib*, usr/lib/gstreamer-1.0, usr/bin/gst-* of the system; WORK/bin = our libraries
W=$1; O=$2; U=$3; S=${4:-40}; R=$W/gst/r; D=$(dirname "$0"); N=hds.proba.$$
python3 "$D/decodor-proba.py" $N "$O" ${LINISTE:-6} & P=$!
python3 -m http.server 18099 --bind 127.0.0.1 -d "$W/clipuri" > /dev/null 2>&1 & H=$!
sleep 0.7
LP=$R/usr/lib:$R/lib; PRE=$W/bin/ecran.so:$W/bin/radacina.so; LD=$W/ale-noastre/lib/ld-linux-armhf.so.3
timeout $S env -i HDS_RAD=$R HDS_LDSO=$LD HDS_LIBP=$LP HDS_PRE=$PRE HDS_ECRAN=$N PATH=/usr/bin:/bin HOME=/home/root TMPDIR=/tmp GST_REGISTRY=/tmp/registru GST_REGISTRY_FORK=no ${GST_DEBUG:+GST_DEBUG=$GST_DEBUG} \
	nice -n 15 qemu-arm $LD --library-path $W/ale-noastre/lib:$LP --preload $PRE $R/usr/bin/gst-launch-1.0 playbin uri="$U" flags=${STEAGURI:-0x57} video-sink=dvbvideosink audio-sink=dvbaudiosink 2>&1 | grep -v "^$" | head -${LINII:-30}
wait $P; kill $H
