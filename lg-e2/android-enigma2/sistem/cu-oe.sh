#!/bin/bash
# Runs a command as the user HDS_USER with /oe visible (the path the cross compiler of the image was made for), without docker: a private
# mount namespace with the same system, all in memory, gone when the command ends. The build folders are seen READ ONLY.
#   wsl -u root -e bash cu-oe.sh COMMAND ...
[ "$1" = --inauntru ] || exec unshare -m --propagation private bash "$0" --inauntru "$@"
shift; U=${HDS_USER:?}; N=/run/e2a2412a-radacina; mkdir -p $N; mount -t tmpfs tmpfs $N
for d in /*; do
	[ -L "$d" ] && { cp -a "$d" $N/; continue; }
	[ -d "$d" ] || continue
	mkdir $N"$d"; mount --rbind "$d" $N"$d" 2>/dev/null
done
mkdir -p $N/oe; mount --bind /home/$U/oe $N/oe; mount -o remount,bind,ro $N/oe
exec nice -n 15 chroot --userspec=$U:$U $N /usr/bin/env HOME=/home/$U "$@"
