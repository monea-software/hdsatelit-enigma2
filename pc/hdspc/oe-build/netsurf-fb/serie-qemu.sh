#!/bin/bash
# serie-qemu.sh: aceleasi pagini (site-ul nostru, YouTube mobil, o pagina de stiri, Wikipedia) cu proba-qemu.sh, cu
# JavaScript oprit si pornit; randurile HDS-NSF MEMORIE si timpii intr-un singur fisier. NSF0512A, 05.12.2026.
# Folosire (din WSL): bash serie-qemu.sh <arh>   ->  ~/nsf0512a/probe/serie-<arh>.txt
set -uo pipefail
ARH="$1"; AICI="$(cd "$(dirname "$0")" && pwd)"; W="${W:-$HOME/nsf0512a}"
O="$W/probe/serie-$ARH.txt"; : > "$O"
PAGINI=("stb https://stb.hdsatelit.com/" "yt https://m.youtube.com/" "hotnews https://www.hotnews.ro/" "wiki https://ro.wikipedia.org/wiki/Televiziune")
for js in 0 1; do
  for p in "${PAGINI[@]}"; do
    set -- $p
    echo "## $1 js$js $(date +%H:%M:%S)" >> "$O"
    bash "$AICI/proba-qemu.sh" "$ARH" "$1-js$js" "$2" 9000 --enable_javascript=$js 2>&1 | grep -E "^cod|MEMORIE|LINISTE|EROARE" >> "$O"
  done
done
echo "## gata $(date +%H:%M:%S)" >> "$O"
cat "$O"
