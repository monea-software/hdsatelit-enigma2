# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# python3-soco 0.30 importa la incarcare requests, xmltodict (core, music_library, music_services), lxml (zonegroupstate,
# data_structures_entry), ifaddr (discovery) si appdirs (music_services/token_store), dar reteta OE-Alliance cere numai python3-requests:
# pe receptor "import soco" cadea cu "No module named 'xmltodict'", apoi cu "No module named 'lxml'" (proba feedului de module pe Amiko
# Viper 4K V20, 07.11.2026, lotul feed-module-071). twisted si aiohttp raman optionale (events_twisted, events_asyncio, numai la cerere).
# PR mai mare, ca opkg sa vada pachetul ca mai nou decat r0 si r1 din feedul de proba.
RDEPENDS:${PN} += "python3-xmltodict python3-lxml python3-ifaddr python3-appdirs"
PR = "r2"
