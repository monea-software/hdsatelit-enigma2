# HDSatelit, 13.12.2026 (CVD1312A): scriptul flash-apploader scos si din pachetul Hi3798CV200 (Vivant DINOBOT 4K mini, u53;
# acelasi pachet il cer si u532, u533 in stratul OE-Alliance).
#
# Aceeasi hotarare ca in dinobot-partitions-hisi3798mv200.bbappend (acolo e explicatia intreaga si trimiterile): pachetul
# dinobot-partitions-hisi3798cv200 (meta-dinobot, cerut de masina prin MACHINE_ESSENTIAL_EXTRA_RDEPENDS din
# dinobot-oem.inc) pune /etc/init.d/flash-apploader, pornit la fiecare pornire (S90), care rescrie partitia "loader"
# (Maintenance Mode) din /usr/share/apploader.bin cand difera. Scriptul e acelasi fisier al stratului OE-Alliance pentru
# MV200 si CV200 (recipes-bsp/files/flash-apploader), deci si paza e aceeasi. Imaginea noastra nu scrie niciodata pe
# partitiile de pornire.
# Arhiva hisi3798cv200-partitions-20190716.zip (sha256 a55964f6, verificata de CVD1312A) are un singur fisier,
# apploader.bin; el ramane (date, nu scrie nimic singur), ca dependinta ceruta de masina sa fie satisfacuta.
# PR cu ".hds1", ca pachetul schimbat sa se vada in manifest si in "opkg list-installed" pe receptor.

PR:append = ".hds1"

INHIBIT_UPDATERCD_BBCLASS = "1"

do_install:append() {
    rm -f ${D}${sysconfdir}/init.d/flash-apploader
    rmdir ${D}${sysconfdir}/init.d ${D}${sysconfdir} 2>/dev/null || true
    # Paza: in pachet trebuie sa ramana un singur fisier, /usr/share/apploader.bin.
    rest=$(find ${D} ! -type d ! -path ${D}/usr/share/apploader.bin)
    if [ -n "$rest" ]; then
        bbfatal "HDSatelit: in pachet a ramas altceva decat /usr/share/apploader.bin: $rest"
    fi
}
