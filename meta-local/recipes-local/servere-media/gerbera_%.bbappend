# JLF1312A (13.12.2026): Gerbera, al doilea motor DLNA (ales din Servere media > MENU). Fara JavaScript (duktape) si fara
# libmagic: dosarele se citesc dupa extensie, ca la MiniDLNA; pachetul ramane mic.
PACKAGECONFIG = "curl taglib inotify exif matroska"
# Pornirea proprie a pachetului (/etc/init.d/gerbera, S90, adusa de alt strat) nu se mai inscrie: la instalare pornea un al
# doilea Gerbera cu /etc/gerbera/config.xml pe portul 49152 (vazut pe .133, 14.12.2026). Il porneste numai hds-servere-media.
INHIBIT_UPDATERCD_BBCLASS = "1"
PR:append = ".hds2"
# hds-servere-media vine cu el (pornirea din Servere media si din web)
RDEPENDS:${PN}:append = " hds-servere-media"
