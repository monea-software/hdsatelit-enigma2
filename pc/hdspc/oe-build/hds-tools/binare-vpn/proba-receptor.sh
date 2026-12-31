#!/bin/sh
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# ZTT2112A: run on a receiver, from RAM (/tmp/ztt, with ts-arm-hds2, tsu-arm-hds2 and zt-arm in it): start time, memory, state
# without an account, clean stop. It joins no network.
cd /tmp/ztt; chmod 755 ts-arm-hds2 tsu-arm-hds2 zt-arm; ls -la
mem() { grep -E "VmRSS|RssAnon|RssFile|VmHWM|Threads" /proc/$1/status | tr '\n' ' '; echo; }
for b in ts-arm-hds2 tsu-arm-hds2; do
 echo "== $b version"; time ./$b --version 2>&1 | head -3
 mkdir -p st-$b; ln -sf ./$b tailscale
 TS_DEBUG_NETSTACK_SUBNETS=1 ./$b --state=/tmp/ztt/st-$b/s --socket=/tmp/ztt/$b.sock > $b.log 2>&1 &
 p=$!; i=0; while [ ! -S $b.sock ] && [ $i -lt 100 ]; do usleep 100000; i=$((i+1)); done; echo "socket dupa ${i}00 ms"; sleep 4; mem $p
 ./tailscale --socket=/tmp/ztt/$b.sock status; echo rc=$?
 curl -s --unix-socket $b.sock http://local-tailscaled.sock/localapi/v0/status | head -c 700; echo
 grep Hugetlb /dev/null; ip addr show tailscale0 2>&1 | head -4
 kill $p; i=0; while kill -0 $p 2>/dev/null && [ $i -lt 50 ]; do usleep 100000; i=$((i+1)); done; echo "oprit dupa ${i}00 ms"
 tail -c 1800 $b.log
done
echo "== zerotier"; ./zt-arm -v; mkdir -p zh
./zt-arm -U -p9993 /tmp/ztt/zh > zt.log 2>&1 & p=$!; sleep 5; mem $p; ls -la zh; ln -sf ./zt-arm zerotier-cli; ./zerotier-cli -D/tmp/ztt/zh status; ./zerotier-cli -D/tmp/ztt/zh listnetworks
kill $p; i=0; while kill -0 $p 2>/dev/null && [ $i -lt 50 ]; do usleep 100000; i=$((i+1)); done; echo "oprit dupa ${i}00 ms"; tail -c 500 zt.log; ls zh
