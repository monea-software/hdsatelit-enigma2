# SPDX-License-Identifier: GPL-2.0-only
# rest_measure.sh OTHER_APP: on the television, only when it is ours: Enigma2 rests behind another application for five minutes. Every 20 s: is it alive, its memory, the memory of the
# television, who is in front; then how fast it comes back. OTHER_APP: the identifier of an application of the television.
cd "$(dirname "$0")"; T="py -3.12 tv.py"; ID=com.hdsatelit.e2
LOOK='P=$(ps -ef | grep -v grep | grep "argv0 /usr/bin/enigma2" | awk "{print \$2}" | head -1); [ -n "$P" ] && awk "/VmRSS|VmSwap/{printf \"%s %d MB  \", \$1, \$2/1024}" /proc/$P/status || printf "GONE  "; awk "/MemAvailable|SwapFree/{printf \"%s %d MB  \", \$1, \$2/1024}" /proc/meminfo; a=$(head -1 /proc/stat); sleep 3; b=$(head -1 /proc/stat); echo $a $b | awk "{for(i=2;i<=9;i++)t+=\$(i+11)-\$i; print \"idle\", int(100*(\$16-\$5)/t) \"%\"}"'
$T launch $ID >/dev/null; sleep 35; echo "in front:  $($T ssh "$LOOK")"
$T launch $1 >/dev/null
for i in $(seq 1 13); do sleep 17; echo "$((i * 20)) s $($T front | tail -1): $($T ssh "$LOOK")"; done
$T launch $ID >/dev/null; sleep 12; $T log e2 30 | grep "back\|page ready\|INTERFACE\|PLAYING\|start node\|rest,\|SIGKILL" | tail -8 | cut -c1-110
