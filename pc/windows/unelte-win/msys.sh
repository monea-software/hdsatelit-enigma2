#!/bin/bash
# WIN1112A: ruleaza o comanda in MSYS2 UCRT64 ($HDS_RADACINA/tools\msys64). Folosire: msys.sh "comanda"
export MSYSTEM=UCRT64 CHERE_INVOKING=1
exec /d/Programare/tools/msys64/usr/bin/bash.exe -lc "$1"
