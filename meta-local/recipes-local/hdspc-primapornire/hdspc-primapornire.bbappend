# Scriptul de init trebuie instalat cu terminatoare POSIX inclusiv din surse CRLF.
PR:append = ".tur1212a1"
do_install:append() {
    sed -i 's/\r$//' ${D}${sysconfdir}/init.d/hdspc-primapornire
}
