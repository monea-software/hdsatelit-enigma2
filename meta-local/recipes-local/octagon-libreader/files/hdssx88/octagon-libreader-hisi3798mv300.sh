#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# The four systems share userdata. Never resize it or mount bootoptions here.
rules=${HDS_PAZA_REGULI:-/etc/hdsatelit-model}
guard=${HDS_E2:-/usr/bin/enigma2.sh}
grep -qx 'machinebuild=sx88v2' "$rules" || exit 0
grep -q HDS_PAZA_PLACA_V1 "$guard" || exit 0
hds_t=0
while :; do
    sh "$guard" --paza
    case $? in
        0) break ;;
        2) [ "$hds_t" -lt 10 ] || exit 0 ;;
        *) exit 0 ;;
    esac
    sleep 1
    hds_t=$((hds_t + 1))
done
/usr/bin/libreader 720P_50 &
reader=$!
hds_t=0
while [ "$hds_t" -lt 60 ] && kill -0 "$reader" 2>/dev/null; do
    sleep 1
    hds_t=$((hds_t + 1))
done
sleep 2
