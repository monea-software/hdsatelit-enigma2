#!/bin/bash
# E2A2412A: the tests of ecran.c on the computer (Linux, its own compiler, two seconds): bash proba-ecran.sh
D=$(cd "$(dirname "$0")" && pwd); W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
gcc -O2 -fPIC -shared -w -o $W/ecran.so $D/ecran.c -ldl -lpthread && gcc -O2 -w -o $W/proba $D/proba-ecran.c -lpthread && HDS_ECRAN_FISIER=$W/afara LD_PRELOAD=$W/ecran.so timeout 20 $W/proba
gcc -O2 -w -o $W/deschideri $D/proba-deschideri.c && timeout 20 env HDS_ECRAN=proba.$$ LD_PRELOAD=$W/ecran.so $W/deschideri proba.$$
