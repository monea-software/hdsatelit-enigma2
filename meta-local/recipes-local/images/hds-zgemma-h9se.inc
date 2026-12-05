# Zgemma H9.2H SE si H9S SE (masina h9se, MACHINEBUILD zgemmah92hse; HiSilicon Hi3798MV200, linux-airdigital 4.4.35) in
# 0.8.0 A5 (ZGA0412A, 04.12.2026). Randurile V12 (13.11.2026, stratul 0.7.4, neajunse in A5) si pregatirea ZGN0112A (01.12, pe
# unire-082), aduse pe A5. Citit de hdsatelit-image.bb prin "include recipes-local/images/hds-zgemma-${MACHINE}.inc".
# O singura imagine pentru amandoua: aceeasi masina OE (h9se.conf: MACHINEBUILDS zgemmah92hse zgemmah9sse), aceleasi drivere,
# acelasi nucleu, aceeasi tabela; profilul hdsatelit-modele/zgemmah92hse primeste tipurile ambelor placi.

# Poarta vendor (PRT0212B): files/hds-vendor/zgemmah92hse.json, facut de oe-build/pregateste-vendor-zgemma.py NUMAI din
# arhivele fixate in retete (driverele h9se 20211207, bibliotecile SDK 20200625 fara libcrypto/libssl, Mali 20211026 cu
# patchelf, bootargs/fastboot pentru h9se, tntfs scos de bbappend-ul nostru, firmware-mn8847x din A5)
# ZHS0512A (05.12.2026): driverele <masina>_1..4.ko sunt in pachetele kernel-module-<masina>-N-4.4.35 (inherit module din
# airdigital-dvb-himodules.inc); fara ele acoperirea vendor oprea H9 SE la 08:25. Catalogul refacut cu fa-catalog-vendor.py.
HDS_VENDOR_PACHETE_INCHISE[zgemmah92hse] = "airdigital-bootargs-3798mv200 airdigital-dvb-modules-h9se airdigital-fastboot-3798mv200 airdigital-libs-3798mv200 airdigital-mali-3798mv200 airdigital-tntfs-3798mv200 firmware-mn8847x kernel-module-h9se-1-4.4.35 kernel-module-h9se-2-4.4.35 kernel-module-h9se-3-4.4.35 kernel-module-h9se-4-4.4.35"

# V12: nucleul (defconfig h9se, identic cu h9combose) nu are CONFIG_WIREGUARD, deci modulul din afara nucleului intra;
# ext4-ul radacinii din clasa masinii (airdigital-fastboot8gb_image) are marime fixa: 768 MiB, ca H9 COMBO si H9 TWIN SE
BAD_RECOMMENDATIONS:remove:h9se = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
IMAGE_ROOTFS_SIZE:h9se = "786432"
# meniul de recuperare al producatorului cauta pe stick dosarul h9se (IMAGEDIR din airdigital-oem.inc); IMAGE_CMD:
# zgemmafastboot8gb:append din airdigital-emmc.inc face ${IMAGE_NAME}_multi.zip cu h9se/{uImage,rootfs.tar.bz2,imageversion,
# force_h9se_READ.ME} si unforce_h9se.txt, iar randul comun al retetei pune marcajul HDS in el
IMAGEDIR:h9se = "h9se"
HDS_MARCAJ_ZIP:h9se = "${IMAGE_NAME}_multi.zip"
# V12: la fel ca h9combo si h9combose (aceeasi tabela, linuxkernel1 si userdata), deci exact corpul functiei lor
hds_reguli_model:h9se() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
}
