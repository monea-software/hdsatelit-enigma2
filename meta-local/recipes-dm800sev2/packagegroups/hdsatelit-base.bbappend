# Aceeasi politica MIPS ca pe celelalte modele cu nuclee vechi.
# Navigatorul ramane instalabil din feed, pentru bugetul NFI web.
# Driverul extern rt8188fu din baza cere nucleu 4.x; driverele BSP raman.
RDEPENDS:${PN}:remove:dm800sev2 = "hds-navigator rt8188fu firmware-rt8188fu ${@' '.join(p for p in (d.getVar('HDS_FUNCTII_MIPS_IN_ASTEPTARE') or '').split() if p not in (d.getVar('HDS_FUNCTII_MIPS_PREGATITE') or '').split())}"
RRECOMMENDS:${PN}:remove:dm800sev2 = "hds-navigator"
PR:append:dm800sev2 = ".nfi1.mic2"

# Numai transportul initial: toate aceste functii sunt in metapachetul
# hds-dm800sev2-completari-continut, instalat singur prin feedul semnat.
HDS_DM800SEV2_DIN_FEED = "ffmpeg hds-software-video gstreamer1.0-libav gstreamer1.0-plugin-hds-mpegh \
    gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
    gstreamer1.0-plugins-ugly-asf gstreamer1.0-plugins-ugly-dvdsub \
    gstreamer1.0-plugins-bad-mpegpsdemux gstreamer1.0-plugins-bad-mpegtsdemux \
    gstreamer1.0-plugins-bad-opusparse gstreamer1.0-plugins-bad-videoparsersbad \
    gstreamer1.0-plugins-bad-dash gstreamer1.0-plugins-bad-hls \
    libdvdread libdvdnav libdreamdvd python3-tmdbsimple python3-mutagen \
    python3-backports-lzma python3-sqlite3 python3-xmlrpc python3-zoneinfo \
    openvpn parted mtools exfatprogs \
    python3-pygobject python3-pycairo"
# GIS2012 (20.12.2026): python3-pygobject python3-pycairo (FAM1612F) too: they and cairo pushed the web NFI over its budget.
RDEPENDS:${PN}:remove:dm800sev2 += "${HDS_DM800SEV2_DIN_FEED}"
RDEPENDS:${PN}:append:dm800sev2 = " libcap-ng"

# PUB2112A (22.12.2026): not in this image either, as in enigma2-hdsatelit.bbappend: it comes with hds-dm800sev2-completari.
RRECOMMENDS:${PN}:remove:dm800sev2 = "enigma2-hdsatelit-youtube"
# VAL2712A (28.12.2026): the writer of images stays in the image, as on the other models: the feed does not carry it (the gate of the kernel refuses it
# there), so on the stick list it never came and the menu could not write an image. 1.9 MB of the 3.57 MiB that were free under the 120 MiB of the web page.
