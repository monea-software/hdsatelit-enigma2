#!/bin/bash
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# TNR2512A: tuner.so and ecran.so compiled for this PC, a program that asks what Enigma2 asks (proba-demux.c) and the pretended television. Light, under a minute, no qemu.
#   wsl -e bash proba-demux.sh OUT_FOLDER FILE.ts VPID STREAMTYPE APID BYPASS TXTPID
D=$(cd "$(dirname "$0")" && pwd); O=$1; S=$D/../../tuner-retea/pc/dvbfals; mkdir -p "$O"; N=hds.demux.$$
gcc -std=gnu11 -O2 -g -fPIC -shared -Wall -I"$S" -o "$O/tuner.so" "$S"/{dvbfals,legatura,sha256,json}.c "$D/robinet.c" -ldl -lpthread || exit 1
gcc -O2 -g -fPIC -shared -Wno-all -o "$O/ecran.so" "$D/ecran.c" -ldl -lpthread || exit 1
gcc -O2 -g -Wall -o "$O/proba-demux" "$D/proba-demux.c" -lpthread || exit 1
timeout 90 env LD_PRELOAD="$O/tuner.so:$O/ecran.so" HDS_DEMUX=1 HDS_TUNER_LOG=1 HDS_ECRAN=$N "$O/proba-demux" "$2" ${SECUNDE:-24} $3 $4 $5 $6 $7 2>&1 | tee "$O/tot.txt" | python3 "$D/televizor-proba.py" $N "$O" > "$O/televizor.txt" 2>&1
grep "ok\|WRONG\|PAT\|clock:" "$O/tot.txt"; grep "STREAM\|end of" "$O/televizor.txt"; grep "robinet\|nu citeste" "$O/tot.txt" | tail -5
! grep -q WRONG "$O/tot.txt" && grep -q DONE "$O/tot.txt"
