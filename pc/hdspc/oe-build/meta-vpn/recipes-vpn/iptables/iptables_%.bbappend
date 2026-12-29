# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: MIT
# The external VPN plugin already requires iptables. Pull the kernel umbrella
# through that real installation path, including with --no-install-recommends.
# Keep the generic dependency name: opkg selects the receiver's machine package.
PR:append = ".hds1"
RDEPENDS:${PN} += "iptables-modules hds-vpn-nucleu-firewall"
