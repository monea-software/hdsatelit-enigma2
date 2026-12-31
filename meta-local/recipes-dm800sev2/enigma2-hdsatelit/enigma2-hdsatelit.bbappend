# Biblioteci care nu sunt importate la pornire (paza reala in do_image).
# Modulele actualizarii semnate, reteaua si twisted.web raman in baza.
RDEPENDS:${PN}:remove:dm800sev2 = "python3-future python3-pillow python3-image python3-trio python3-treq \
    python3-puremagic python3-pexpect python3-pyusb"
RRECOMMENDS:${PN}:remove:dm800sev2 = "enigma2-hdsatelit-youtube enigma2-hdsatelit-oaweather-compat hdsatelit-opensubtitles"
# GIS2012 (20.12.2026): 0.8.1 added ffmpeg and hds-edge-tts to the RDEPENDS of enigma2-hdsatelit (DUB1612A) and
# PyGObject/pycairo to hdsatelit-base (FAM1612F); ffmpeg pulled the whole libav set (x264, dav1d, gnutls, srt, bluray ...)
# back into the web NFI: 147.8 MB estimated against the 120 MiB budget (17.12: 121.8 MB). Measured without bitbake
# (GIS2012/masoara-ubi-dm800sev2.sh): without ffmpeg, Edge TTS and gi the NFI is 123,976,576 bytes (1.77 MiB under).
# Nothing is taken out: they come automatically from the feed with hds-dm800sev2-completari-continut, like the rest.
RDEPENDS:${PN}:remove:dm800sev2 += "ffmpeg hds-edge-tts"
PR:append:dm800sev2 = ".mic1"
