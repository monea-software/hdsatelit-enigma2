# Modulul initramfs este citit de /bin/sh, inclusiv cand sursa Git contine CRLF.
PR:append = ".tur1212a1"
do_install:append() {
    sed -i 's/\r$//' ${D}/init.d/95-hdsdate
}
