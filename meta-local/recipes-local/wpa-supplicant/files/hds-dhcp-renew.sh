#!/bin/sh
# Reia DHCP dupa asociere, inclusiv cand adaptorul USB a fost scos.
[ "$2" = "CONNECTED" ] || exit 0
case "$1" in ''|*[!a-zA-Z0-9_.:-]*) exit 0 ;; esac

# O adresa statica ramane cea aleasa de utilizator.
awk -v iface="$1" '$1 == "iface" && $2 == iface && $3 == "inet" && $4 == "dhcp" { found=1 } END { exit !found }' /etc/network/interfaces || exit 0

PIDFILE="/var/run/udhcpc.$1.pid"
clientul_placii() {
    PID=$(cat "$PIDFILE" 2>/dev/null)
    case "$PID" in ''|*[!0-9]*) return 1 ;; esac
    [ "$(cat /proc/$PID/comm 2>/dev/null)" = "udhcpc" ] || return 1
    tr '\000' '\n' < "/proc/$PID/cmdline" | awk -v iface="$1" '
        (previous == "-i" && $0 == iface) || $0 == "-i" iface { found=1 }
        { previous=$0 } END { exit !found }'
}

LOCK="/var/run/hds-wpa-dhcp-$1.lock"
mkdir "$LOCK" 2>/dev/null || exit 0
trap 'rmdir "$LOCK" 2>/dev/null' EXIT
trap 'exit 0' HUP INT TERM
if clientul_placii "$1"; then
    kill -USR2 "$PID" 2>/dev/null
    kill -USR1 "$PID" 2>/dev/null && exit 0
fi
udhcpc -R -b -t 3 -T 1 -A 2 -x "hostname:$(hostname)" -p "$PIDFILE" -i "$1" >> "/tmp/hds-wpa-dhcp-$1.log" 2>&1
exit 0
