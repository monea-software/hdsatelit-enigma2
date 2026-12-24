# HDSatelit, 23.09.2026: scoase ramurile u57 si other1/other2 din /etc/init.d/partitions-by-name.
#
# De ce: scriptul comun (meta-oe/recipes-support/partitions-by-name/files/partitions-by-name.sh, versiunea din
# 23.09.2026) are doua ramuri care, la fiecare pornire (S04), pot scoate protectia la scriere de pe zona ascunsa
# mmcblk0boot1 a eMMC-ului (echo 0 > .../force_ro) si o pot lega ca /dev/block/by-name/others, pentru
# un multiboot pe care imaginea nu il are:
#  - r. 93-98, ramura pentru masina u57 (V20/V30). Pe V20 azi nu apuca sa ruleze (/proc/stb/info/boxtype nu
#    exista inca la S04), dar e o cursa, nu o garantie;
#  - r. 59-64, ramura other1/other2. Nu tine de masina: functia search face legaturi by-name si pentru
#    partitiile de pe stick-uri si discuri (sda..sdd, mmcblk1), dupa numele lor GPT. Un stick cu doua partitii
#    numite other1 si other2, legat la pornire, ar debloca boot1 (gasit la verificarea adversariala din 23.09).
# Imaginea HDSatelit nu are meniu de multiboot si nu foloseste boot1; varianta A2 tine alegerea pe p10.
# Hotarare: cercetare-multiboot/RAPORT-MULTIBOOT.md, sectiunea 4; facuta si probata in
# cercetare-multiboot/A2-paznici-imagine.md; regula in REGULI-FLASH-RECEPTOR.md (Regula 22).
#
# Cum: ramurile se sterg cu sed din fisierul instalat (fisier comun, citit doar pentru intelegere, nimic
# copiat, cf. AGENTS.md regula #0). Fiecare ramura are 6 randuri, de la 'if ...' pana la primul 'fi' de la
# inceput de rand. Compilarea se opreste cu eroare, nu trece tacut, daca: nu s-au scos exact 12 randuri, "u57"
# sau by-name/other1 mai apar, sau raman alte scrieri force_ro decat cele 3 ale ramurilor dm820/dm7080/dm900/dm920,
# et11000/sf4008 si beyonwizu4 (legate de /proc/stb/info/model si boxtype, care pe u57 nu se potrivesc).
# PR cu ".hds1", ca pachetul schimbat sa se vada in manifest si in "opkg list-installed" pe receptor.

PR:append = ".hds1"

do_install:append() {
    f=${D}${sysconfdir}/init.d/partitions-by-name
    inainte=$(wc -l < $f)
    sed -i '/^if grep -q -E "u57" \/proc\/stb\/info\/boxtype; then$/,/^fi$/d' $f
    sed -i '/^if  \[ -e "\/dev\/block\/by-name\/other1" ] && \[ -e "\/dev\/block\/by-name\/other2" ]; then$/,/^fi$/d' $f
    dupa=$(wc -l < $f)
    # expr, nu aritmetica shell cu paranteze duble: analizorul de shell al lui bitbake nu o stie
    # (NotImplementedError la parsare, vazut pe 23.09.2026)
    if [ "$(expr $inainte - $dupa)" != "12" ]; then
        bbfatal "HDSatelit: ramurile u57 si other1/other2 din partitions-by-name nu au fost scoase exact ($inainte -> $dupa randuri)"
    fi
    if grep -q '"u57"' $f; then
        bbfatal "HDSatelit: partitions-by-name inca pomeneste u57"
    fi
    if grep -q 'by-name/other1' $f; then
        bbfatal "HDSatelit: partitions-by-name inca are ramura other1/other2"
    fi
    if [ "$(grep -c force_ro $f)" != "3" ]; then
        bbfatal "HDSatelit: partitions-by-name scrie force_ro in alte locuri decat ramurile dm*, et11000/sf4008, beyonwizu4"
    fi
}

# Galaxy Innovations ET11000 (ETX0412A, 04.12.2026; masina et1x000, Regula 22 din REGULI-FLASH-RECEPTOR.md): pe aceasta placa
# ramura OE-Alliance `grep -q -E "et11000|sf4008" /proc/stb/info/boxtype` (8 randuri, cu if-ul interior) s-ar aplica imaginii
# noastre: la fiecare pornire `echo 0 > /sys/block/mmcblk0boot1/force_ro` si legatura by-name/others. Imaginea nu foloseste
# boot1 (fara multiboot-ul OE-Alliance pe aceasta masina, kexec-multiboot.inc), deci pe et1x000 se scoate si ea. NUMAI pe
# et1x000 (varianta fara efect pe celelalte modele propusa de V13 pentru SF4008, propunere-partitions-by-name-sf4008.patch):
# pachetul ia arhitectura masinii, ca un continut diferit sa nu stea cu acelasi nume si aceeasi versiune in dosarul comun
# cortexa15hf-neon-vfpv4 al feedului. Ruleaza dupa do_install:append-ul de mai sus (care cere inca 3 force_ro), deci aici
# raman 2 (dm* si beyonwizu4) si nicio pomenire a lui et11000/sf4008.
PACKAGE_ARCH:et1x000 = "${MACHINE_ARCH}"
PR:append:et1x000 = ".et1"
# Epoca 1 numai pe et1x000: opkg alege intai dupa versiune, nu dupa arhitectura, deci o versiune comuna mai mare din dosarul
# cortexa15hf-neon-vfpv4 al feedului (facuta pe alt model, cu ramura et11000/sf4008 inca in ea) ar inlocui-o la actualizare;
# cu epoca 1 pachetul masinii ramane mereu cel mai nou pe ET11000 (si se reface din aceeasi reteta, cu schimbarile comune).
PE:et1x000 = "1"
do_install:append:et1x000() {
    f=${D}${sysconfdir}/init.d/partitions-by-name
    inainte=$(wc -l < $f)
    sed -i '/^if grep -q -E "et11000|sf4008" \/proc\/stb\/info\/boxtype; then$/,/^fi$/d' $f
    dupa=$(wc -l < $f)
    if [ "$(expr $inainte - $dupa)" != "8" ]; then
        bbfatal "HDSatelit: ramura et11000/sf4008 din partitions-by-name nu a fost scoasa exact pe et1x000 ($inainte -> $dupa randuri)"
    fi
    if grep -q -E 'et11000|sf4008' $f; then
        bbfatal "HDSatelit: partitions-by-name inca pomeneste et11000/sf4008 pe et1x000"
    fi
    if [ "$(grep -c force_ro $f)" != "2" ]; then
        bbfatal "HDSatelit: partitions-by-name pe et1x000 scrie force_ro in alte locuri decat ramurile dm* si beyonwizu4"
    fi
}

# Keep the model-specific tail after the existing boot area checks.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://hds-partitions.sh"
PR:append = ".ofg1"
hds_partition_links() {
    f=${D}${sysconfdir}/init.d/partitions-by-name
    grep -q '^if .*"/dev/block/by-name/flag"' "$f" || bbfatal "Unknown partitions-by-name layout"
    install -m 0755 ${UNPACKDIR}/hds-partitions.sh "$f.new"
    sed -n '/^if .*"\/dev\/block\/by-name\/flag"/,$p' "$f" >> "$f.new"
    sh -n "$f.new" || bbfatal "Invalid partitions-by-name script"
    mv "$f.new" "$f"
}
do_install[postfuncs] += " hds_partition_links"
