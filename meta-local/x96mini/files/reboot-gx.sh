#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# usage: reboot-gx.sh amlx3sd-reboot
# The restart into Android has to say so: on HD Satelit a restart without a reason stays on the card (amlgx-reboot-reason).
set -eu
file=$1
test "$(grep -cxF '                target=android' "$file")" = 1
sed -i '/^                target=android$/a\
                reason=/sys/module/amlgx_reboot_reason/parameters/fallback\
                [ -w "$reason" ] \&\& echo normal > "$reason"' "$file"
sh -n "$file"
