# Biblioteci care nu sunt importate la pornire (paza reala in do_image).
# Modulele actualizarii semnate, reteaua si twisted.web raman in baza.
RDEPENDS:${PN}:remove:dm800sev2 = "python3-future python3-pillow python3-image python3-trio python3-treq \
    python3-puremagic python3-pexpect python3-pyusb"
RRECOMMENDS:${PN}:remove:dm800sev2 = "enigma2-hdsatelit-youtube enigma2-hdsatelit-oaweather-compat hdsatelit-opensubtitles"
PR:append:dm800sev2 = ".mic1"
