#!/bin/bash
# LNX1112A: arata bibliotecile care lipsesc pachetului pe masina curenta
P=${1:-$HOME/lnx1112a/out/opt/hdsatelit}
export LD_LIBRARY_PATH=$P/usr/lib/hds/lib
ldd "$P/usr/bin/enigma2" | grep "not found"
for f in "$P"/usr/lib/hds/gst/*.so; do ldd "$f" | grep "not found" | sed "s|^|$(basename "$f") |"; done | head -30
