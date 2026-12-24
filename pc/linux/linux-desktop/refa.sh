#!/bin/bash
# LNX1112A: dupa o schimbare in sursa: make (in ~/lnx1112a/build), make install in stage, apoi pachetul
H=$HOME/lnx1112a
docker run --rm -u "$(id -u):$(id -g)" -v "$H/build:/build" -w /build hdsatelit/e2emu:5 bash -c "nice make -j4 2>&1 | tail -2"
rm -rf "$H/stage"; mkdir "$H/stage"
docker run --rm -u "$(id -u):$(id -g)" -v "$H/build:/build" -v "$H/stage:/out" -w /build hdsatelit/e2emu:5 bash -c "make install DESTDIR=/out > /dev/null 2>&1"
bash "$(dirname "$0")/construieste_linux.sh" | tail -1
