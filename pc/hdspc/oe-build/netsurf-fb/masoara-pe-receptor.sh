#!/bin/sh
# masoara-pe-receptor.sh: pe un receptor (prin ssh sau asistenta), navigatorul mic din DOSAR (implicit /tmp/nsf0512a,
# cu netsurf-fb si acasa/.netsurf/ cu resursele) FARA ecran (HDS_NSF_FB=nimic, fb0 si enigma2 neatinse): aceleasi
# pagini ca serie-qemu.sh, JavaScript oprit si pornit; pentru fiecare: timpul, randul HDS-NSF MEMORIE (VmHWM = varful
# memoriei rezidente a procesului, adevarat aici, nu ca sub qemu) si MemAvailable inainte/dupa. Prajiturile in DOSAR,
# nimic scris in /home/root. NSF0512A, 05.12.2026.
# Folosire: sh masoara-pe-receptor.sh [DOSAR]
D="${1:-/tmp/nsf0512a}"
cd "$D" || exit 1
for js in 0 1; do
  for p in "stb https://stb.hdsatelit.com/" "yt https://m.youtube.com/" "hotnews https://www.hotnews.ro/" "wiki https://ro.wikipedia.org/wiki/Televiziune"; do
    set -- $p
    m0=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
    t0=$(date +%s)
    HOME="$D/acasa" HDS_NSF_FB=nimic HDS_NSF_LINISTE=9000 nice -n 10 "$D/netsurf-fb" --enable_javascript=$js \
      --cookie_file="$D/prajituri" --cookie_jar="$D/prajituri" -f linux -w 1280 -h 720 "$2" > "$D/$1-js$js.out" 2> "$D/$1-js$js.err"
    c=$?
    t1=$(date +%s)
    m1=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
    echo "## $1 js$js cod $c $((t1 - t0)) s memavailable ${m0}->${m1} kB | $(grep -h 'HDS-NSF MEMORIE\|HDS-NSF LINISTE' "$D/$1-js$js.out" | tr '\n' ' ')"
  done
done
