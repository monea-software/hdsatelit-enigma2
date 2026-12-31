#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Keep the BSP's device protection, slot mounts and PID 1 handoff intact.
set -eu
lib=$1
init=$2
src=$(dirname "$0")
for name in x96-boot.py x96-journal x96-rescue amlgx-ethaddr amlx3sd-owner.py; do
    install -m 0755 "$src/$name" "$lib/$name"
done
once() { test "$(grep -cxF -- "$1" "$init")" = 1; }
once 'while :; do'
grep -qx '    .*amlx3sd.py "\$mode".*menu.log.*' "$init"
once 'rescue() {'
once 'for dir in dev proc sys; do'
once '. /run/amlx3sd/boot.env'
once '/usr/bin/python3 /usr/lib/amlx3sd/amlx3sd.py protect'
once 'mount -t ext4 -o rw,noatime "$DATA" /slotdata || rescue "cannot mount $DATA"'
sed -i '
/^rescue() {$/a\
    echo "$*" >> /run/amlx3sd/rescue.log\
    /usr/lib/amlx3sd/x96-rescue >> /run/amlx3sd/rescue.log 2>\&1 \&
/^\/usr\/bin\/python3 \/usr\/lib\/amlx3sd\/amlx3sd.py protect$/a\
# "reboot update" has to reach the boot firmware, or every restart ends in Android.\
modprobe amlgx-reboot-reason || echo "X96: no reboot reason, a restart goes to Android"\
# The same MAC address at every start, for the recovery and for every slot.\
/usr/lib/amlx3sd/amlgx-ethaddr eth0
/^while :; do$/,/^done$/c\
/usr/bin/python3 -u /usr/lib/amlx3sd/x96-boot.py "$mode" >>/run/amlx3sd/menu.log 2>\&1 || rescue "boot selection failed"\
[ -s /run/amlx3sd/boot.env ] || rescue "no slot selected"
/^mount -t ext4 -o rw,noatime "$DATA" \/slotdata || rescue/a\
/usr/bin/python3 /usr/lib/amlx3sd/amlx3sd-owner.py /slotdata >>/run/amlx3sd/owner.log 2>\&1 || cat /run/amlx3sd/owner.log
/^for dir in dev proc sys; do$/i\
# HD Satelit stays on the card at every kind of restart ("reboot -f", a panic, a flash program); its restart into\
# Android asks for it by name. Other images keep the rule of the vendor kernels.\
reason=/sys/module/amlgx_reboot_reason/parameters/fallback\
[ -f /newroot/etc/hdsatelit-model ] \&\& [ -w "$reason" ] \&\& echo update > "$reason"\
/usr/lib/amlx3sd/x96-journal "switch_root pending $SLOT $DATA" || echo "X96: journal unavailable"
' "$init"
sh -n "$init"
