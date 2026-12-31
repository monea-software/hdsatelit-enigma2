#!/bin/bash
# Apply only to the private release layer or an unpacked control directory.
set -eu
for f in "$@"; do
    test "$(grep -c '^# Update (0.7.7, report 132786)' "$f")" = 1
    test "$(grep -c '^# First install' "$f")" = 1
    test "$(grep -c '^# No Stream Relay' "$f")" = 1
    # Retain the recipe's own file guards. A dangling symlink is also user data.
    sed -i '
        /^# Update (0.7.7, report 132786)/,/^# First install/c\
# Only supply defaults if the main configuration is absent.\
if [ ! -L "$C" ] && [ ! -e "$C/oscam.conf" ] && [ ! -L "$C/oscam.conf" ] && [ ! -e "$C/ncam.conf" ] && [ ! -L "$C/ncam.conf" ]; then
        /^# No Stream Relay/i fi
        /if \[ -e "\$C\/\$b-opkg.backup" \]; then/,+2d
        s|\[ ! -e "\(\$C/[^"]*\)" \]|[ ! -e "\1" ] \&\& [ ! -L "\1" ]|g
    ' "$f"
done
