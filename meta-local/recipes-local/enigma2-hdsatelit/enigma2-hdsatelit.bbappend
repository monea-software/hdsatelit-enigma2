# Bytecode recovery is available on every machine, before third-party plugins
# are installed. The decompiler runs out of process and has no Python ABI.
RDEPENDS:${PN}:append = " hds-pycdc (>= 0.8.2-r1.jr10c1) python3-resource python3-compression python3-io"
RDEPENDS:${PN}:append = " python3-zoneinfo tzdata-europe"

# Biblioteca de desen ceruta de teme, inclusiv la actualizarea unei imagini instalate.
RDEPENDS:${PN}:append = " python3-pycairo hds-epg-hungary"

# Bibliotecile folosite de randarea SVG prin ctypes.
RDEPENDS:${PN}:append = " librsvg (>= 2.46) cairo"

# Agenda proprie foloseste parserul iCalendar, iar posta numai IMAP cu TLS.
RDEPENDS:${PN}:append = " python3-icalendar python3-dateutil python3-email python3-tzdata"

# Playerul serviciilor native nu depinde de instalarea navigatorului.
# Modulul comercial este adus separat de utilizator, cu licenta lui.
RDEPENDS:${PN}:append:arm = " hds-ocdm-gstreamer (>= 0.1-r4)"

# Copia NAND foloseste numai citirea MTD si generatoare de fisiere pe USB.
RDEPENDS:${PN}:append:vusolose = " mtd-utils mtd-utils-ubifs"
RDEPENDS:${PN}:append:vusolo2 = " mtd-utils mtd-utils-ubifs"
RDEPENDS:${PN}:append:vuduo2 = " mtd-utils mtd-utils-ubifs"
RDEPENDS:${PN}:append:vuzero = " mtd-utils mtd-utils-ubifs"
RDEPENDS:${PN}:append:formuler1 = " mtd-utils mtd-utils-ubifs"
RDEPENDS:${PN}:append:inihde = " mtd-utils mtd-utils-ubifs"

RDEPENDS:${PN}:append = " libxcrypt"
