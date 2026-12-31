# Scriptul de init trebuie instalat cu terminatoare POSIX inclusiv din surse CRLF.
PR:append = ".tur1212a1"
do_install:append() {
    sed -i 's/\r$//' ${D}${sysconfdir}/init.d/hdspc-primapornire
}

# The PC boots with unrelated disks attached. Leave mounting to the boot
# scripts for our own volumes and to user requests for everything else.
PR:append:hdspc = ".pc1"
do_install:append:hdspc() {
    install -d ${D}${sysconfdir}/udev/mount.ignorelist.d
    printf '/dev/\n' > ${D}${sysconfdir}/udev/mount.ignorelist.d/hdspc
}
