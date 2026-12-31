#!/bin/bash
# DNM1312A (13.12.2026): ruleaza pe gazda WSL, fara container si fara bitbake, python3-native al unei constructii OE (aceeasi
# versiune ca Python-ul receptorului, deci acelasi numar magic in .pyc), prin ld.so-ul uninative al constructiei (programele
# native cer interpretorul din /oe, care exista numai in container).
# Folosire: PYNATIV="python-nativ-oe.sh <dosarul constructiei, ex. ~/oe/build-enviroment-60/builds/hds070/dm800se-nand>" ...
#           sau direct: python-nativ-oe.sh <dosar> script.py argumente...
B=$1/tmp; shift
N=$(ls -d "$B"/work/*/hdsatelit-image/*/recipe-sysroot-native 2>/dev/null | head -1)
U=$B/sysroots-uninative/x86_64-linux/lib
[ -n "$N" ] && [ -x "$U/ld-linux-x86-64.so.2" ] || { echo "python-nativ-oe: lipseste recipe-sysroot-native sau uninative in $B" >&2; exit 2; }
export PYTHONHOME=$N/usr
exec "$U/ld-linux-x86-64.so.2" --library-path "$U:$N/usr/lib:$N/lib" "$N/usr/bin/python3-native/python3" "$@"
