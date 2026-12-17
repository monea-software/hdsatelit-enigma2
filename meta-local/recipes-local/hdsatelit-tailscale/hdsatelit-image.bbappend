# Pachetul original este disponibil pe ARM; serviciul ramane oprit pana la alegerea din TV/web.
# FIN1412A (15.12.2026): numai in feed, nu in imagine: 67,4 MiB instalat impingeau radacina SF8008 la 790,9 MiB (limita cu
# rezerva 701,3 MiB; canarul 0.8.1 21:07). Ecranul Tailscale il instaleaza din feed la cerere (HdsTailscale: opkg install).
EXTRA_IMAGEDEPENDS:append = "${@' hdsatelit-tailscale' if d.getVar('TARGET_ARCH') in ('arm', 'aarch64') else ''}"
