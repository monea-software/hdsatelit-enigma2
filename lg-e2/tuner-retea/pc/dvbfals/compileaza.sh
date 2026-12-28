#!/bin/bash
# Compileaza dvbfals.so pentru x86_64 (in imaginea emulatorului) si, la cerere, pentru ARM/MIPS.
# Autor: Monea Software (moneasoftware.com) pentru HD Satelit (hdsatelit.com)
# Folosire (in WSL):
#   bash /mnt/d/Programare/hdsatelit-unelte/receptor/tuner-retea/pc/dvbfals/compileaza.sh            # x86_64
#   TINTA=arm bash .../compileaza.sh      # armv7 hard-float (gcc-arm-linux-gnueabihf)
#   TINTA=mips bash .../compileaza.sh     # mipsel (gcc-mipsel-linux-gnu)
set -euo pipefail
D=$(cd "$(dirname "$0")" && pwd)
TINTA=${TINTA:-x86_64}
IESIRE=$D/iesire/$TINTA
mkdir -p "$IESIRE"
SURSE="dvbfals.c decodor.c legatura.c stat_cale.c sha256.c json.c"
FLAGS="-O2 -g -fPIC -shared -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-missing-field-initializers -std=gnu11 -fvisibility=default"
case "$TINTA" in
x86_64)
	docker run --rm -v "$D:/src" -w /src hdsatelit/e2emu-atv:2 bash -c \
		"gcc $FLAGS -o iesire/x86_64/dvbfals.so $SURSE -ldl -lpthread && gcc -O2 -Wall -o iesire/x86_64/proba_dvb proba_dvb.c && gcc -O2 -Wall -o iesire/x86_64/proba_vectori proba_vectori.c legatura.c sha256.c json.c -lpthread && ./iesire/x86_64/proba_vectori"
	;;
arm|mips)
	# compilatoare incrucisate intr-o imagine separata (nu se atinge imaginea emulatorului)
	IMG=hdsatelit/dvbfals-cross:1
	if ! docker image inspect "$IMG" > /dev/null 2>&1; then
		docker build -t "$IMG" - <<'EOF'
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends gcc-arm-linux-gnueabihf libc6-dev-armhf-cross \
    gcc-mipsel-linux-gnu libc6-dev-mipsel-cross qemu-user-static ca-certificates && rm -rf /var/lib/apt/lists/*
EOF
	fi
	CC=arm-linux-gnueabihf-gcc
	[ "$TINTA" = mips ] && CC=mipsel-linux-gnu-gcc
	docker run --rm -v "$D:/src" -w /src "$IMG" bash -c \
		"$CC $FLAGS -o iesire/$TINTA/dvbfals.so $SURSE -ldl -lpthread && $CC -O2 -Wall -o iesire/$TINTA/proba_dvb proba_dvb.c"
	;;
*) echo "TINTA necunoscuta: $TINTA"; exit 1 ;;
esac
ls -l "$IESIRE"
