# The exact check uses the root partition where known, otherwise the machine NAND size.
HDS_NAND_BUDGET := "${THISDIR}/../../files/hds-nand-budget.py"
HDS_NAND_CAPACITY ?= "${FLASHSIZE}"
# PUB2112A (22.12.2026): mtd0 on people's receivers (the data sent at the registration): vusolo2 225.0 MiB on 7 of 7, vuzero 223.0 on 7 of 7,
# vusolose 225.0 on 2 of 3 (the third, a V2, has 481), vuduo2 985.0 on 9 of 9.
HDS_NAND_CAPACITY:sh1 = "250"
HDS_NAND_CAPACITY:h3 = "250"
HDS_NAND_CAPACITY:lc = "250"
HDS_NAND_CAPACITY:h8 = "400"
HDS_NAND_CAPACITY:h8se = "444"
HDS_NAND_CAPACITY:dm520 = "505"
HDS_NAND_CAPACITY:vuduo2 = "985"
HDS_NAND_CAPACITY:vusolo = "116"
HDS_NAND_CAPACITY:vusolo2 = "225"
HDS_NAND_CAPACITY:vusolose = "225"
HDS_NAND_CAPACITY:vuzero = "223"
HDS_NAND_CAPACITY:formuler1 = "501"
HDS_NAND_CAPACITY:u55 = "427"
# The E2 root of the SH4 receivers (gis8120, fulanspark; amikoalien has the spark override too). Without it the check took FLASHSIZE, 64 MiB, and
# stopped the S 8120 of 0.8.2 at 78.75 MiB (VAL2412A, 25.12.2026).
HDS_NAND_CAPACITY:spark = "119"
do_image_ubi[file-checksums] += "${HDS_NAND_BUDGET}:True"

# STU2112A: the SH4 receivers with the root in a 119 MiB JFFS2 partition (gis8120, fulanspark, amikoalien) use the same step
# with their own list. atevio7500 and skylink7111 run only from a stick (HDS_VARIANTA = "usb").
HDS_UBI_SPARK = "${@'1' if d.getVar('MACHINE') in ('spark', 'spark7162') else '0'}"
do_image_jffs2[file-checksums] += "${HDS_NAND_BUDGET}:True"
HDS_UBI_LARGE = "${@'1' if d.getVar('MACHINE') in ('h8', 'h8se', 'dm520', 'u55', 'formuler1') else '0'}"
HDS_UBI_RULES := "${THISDIR}/../../files/hds-nand-mica-${@'extras' if d.getVar('HDS_UBI_LARGE') == '1' else 'spark' if d.getVar('HDS_UBI_SPARK') == '1' else 'ubi'}.txt"
HDS_UBI_TOOL := "${THISDIR}/../../files/hds-nand-mica.py"
HDS_UBI_SMALL = "${@'1' if (d.getVar('HDS_UBI_LARGE') == '1' or d.getVar('HDS_UBI_SPARK') == '1' or d.getVar('MACHINE') in ('vusolo2', 'vusolose', 'vuzero', 'sh1', 'lc', 'h3', 'vuuno', 'vuduo')) and d.getVar('HDS_VARIANTA') != 'usb' else '0'}"
do_rootfs[file-checksums] += "${@'%s:True %s:True %s:True' % (d.getVar('HDS_UBI_RULES'), d.getVar('HDS_UBI_TOOL'), d.getVar('HDS_NAND_BUDGET')) if d.getVar('HDS_UBI_SMALL') == '1' else ''}"
do_rootfs[depends] += "${@'python3-native:do_populate_sysroot' if d.getVar('HDS_UBI_SMALL') == '1' else ''}"

# The switch of the large models: auto = whole when 20% and 80 MiB stay free (hds-nand-budget.py), da = always the essentials with
# the rest on the stick, nu = always whole. The smaller models are not touched by it.
HDS_NAND_JUMATATE ?= "auto"
HDS_NAND_FORMA = "${T}/nand-forma.txt"

hds_nand_ubi_base() {
    [ "${HDS_UBI_SMALL}" = 1 ] || return 0
    P=${STAGING_BINDIR_NATIVE}/python3-native/python3
    rm -f ${HDS_NAND_FORMA}
    if [ "${HDS_UBI_LARGE}" = 1 ]; then
        $P ${HDS_NAND_BUDGET} forma "${IMAGE_ROOTFS}" "${HDS_NAND_CAPACITY}" "${HDS_FACTOR_UBI}" "${HDS_POARTA_ADAOS_MIB}" "${HDS_NAND_JUMATATE}" ${HDS_POARTA_MARIME_TOOL} > ${HDS_NAND_FORMA} || bbfatal "NAND form"
        bbnote "$(cat ${HDS_NAND_FORMA})"
        if grep -q '^intreg' ${HDS_NAND_FORMA}; then return 0; fi
    fi
    if [ "${HDS_UBI_SPARK}" = 1 ]; then echo "jffs2: the root keeps the essentials of hds-nand-mica-spark.txt, the rest installs itself on the stick" > ${HDS_NAND_FORMA}; fi
    U=${HDS_UBI_TOOL}
    L=${HDS_UBI_RULES}
    r=${IMAGE_ROOTFS}
    $P $U scoate "$r" "$L" --stick --raport ${T}/ubi-packages.json || bbfatal "NAND package closure"
    $P $U importuri "$r" "$L" --raport ${T}/ubi-imports.json || bbfatal "NAND startup imports"
    # On SH4 the package already keeps only the bytecode and the sources that are loaded by path (hds-py-numai-pyc.py).
    if [ "${HDS_UBI_SPARK}" != 1 ]; then
        $P -X no_debug_ranges $U pyc "$r" --raport ${T}/ubi-pyc.json || bbfatal "NAND bytecode"
        $P $U fara-py "$r" "$L" --raport ${T}/ubi-source.json || bbfatal "NAND sources"
    fi
    $P $U compacteaza "$r" --raport ${T}/ubi-compact.json || bbfatal "NAND compact"
}
