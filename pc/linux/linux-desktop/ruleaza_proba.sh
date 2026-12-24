#!/bin/bash
# LNX1112A: porneste programul din ~/lnx1112a/out cu datele in ~/lnx1112a/data, T secunde, jurnal in run.log
T=${1:-40}
export HDS_DATA=${HDS_DATA:-$HOME/lnx1112a/data}
[ -n "${CURAT:-}" ] && rm -rf "$HDS_DATA"
timeout "$T" "$HOME/lnx1112a/out/opt/hdsatelit/bin/hdsatelit" > "$HOME/lnx1112a/run.log" 2>&1
echo "rc=$?" >> "$HOME/lnx1112a/run.log"
