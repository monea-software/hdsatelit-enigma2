#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# usage: bootscript-gx.sh aml_autoscript.cmd [extra kernel arguments]
# The boot script of the card for the mainline kernel (amlgx):
# - vout=1080p60hz,dis is an argument of the vendor kernels, meson-drm does not read it. Without an argument it takes
#   the first mode of the TV; an X96 mini with 1 GB of memory then stayed without a signal. 1280x720 at 60 Hz is taken
#   by every HDMI TV and needs the least memory; Enigma2 sets the chosen mode when it starts.
# - keymac=: the MAC address the maker burned (${mac}, read from the key storage by the vendor U-Boot), see amlgx-ethaddr.
set -eu
file=$1
extra=${2:-}
[ -z "$extra" ] || extra="$extra "
test "$(grep -c 'vout=1080p60hz,dis' "$file")" = 1
test "$(grep -c '^    if test "x${ethaddr}" != "x"; then setenv amlx3_args' "$file")" = 1
sed -i \
    -e "s/vout=1080p60hz,dis/${extra}video=HDMI-A-1:1280x720@60/" \
    -e '/^    if test "x${ethaddr}" != "x"; then setenv amlx3_args/a\
    if test "x${mac}" != "x"; then setenv amlx3_args "${amlx3_args} keymac=${mac}"; fi' "$file"
test "$(grep -c "${extra}video=HDMI-A-1:1280x720@60 rdinit=/init" "$file")" = 1
test "$(grep -c 'keymac=${mac}' "$file")" = 1
