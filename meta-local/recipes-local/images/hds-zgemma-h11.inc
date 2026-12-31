# Zgemma H11.S and H11.2H (machine h11, MACHINEBUILD zgemmah11s; HiSilicon Hi3798MV310). MDL2412A, 24.12.2026: the rows of V14 (13.11.2026,
# layer 0.7.4, never merged) placed after the Zgemma H9.2H SE of today (hds-zgemma-h9se.inc). Read by hdsatelit-image.bb through
# "include recipes-local/images/hds-zgemma-${MACHINE}.inc". One image for both: the same OE machine (h11.conf: MACHINEBUILDS zgemmah112h
# zgemmah11s), the same drivers, kernel and partition table; the two names of the board are in hdsatelit-modele/zgemmah11s.

# The closed DVB driver is split in four modules, each in its own package, for the kernel 4.4.176 of the machine.
HDS_VENDOR_PACHETE_INCHISE[zgemmah11s] = "airdigital-bootargs-3798mv310 airdigital-dvb-modules-h11 airdigital-fastboot-3798mv310 airdigital-libs-3798mv310 airdigital-mali-3798mv310 airdigital-tntfs-3798mv310 firmware-mn8847x kernel-module-h11-1-4.4.176 kernel-module-h11-2-4.4.176 kernel-module-h11-3-4.4.176 kernel-module-h11-4-4.4.176"

# The kernel (defconfig h11) has no CONFIG_WIREGUARD, so the out-of-tree module goes in, as on H8.2H Plus (the same kernel source) and the
# H9 family. The root ext4 of the machine class (airdigital-fastboot8gb_image) has a fixed size, 450 MiB: 1 GiB here, like h9combo and
# h9combose since FIN1412A (the 0.8.1 root is ~727 MiB). Only the file in deploy; the archive for the stick carries rootfs.tar.bz2.
BAD_RECOMMENDATIONS:remove:h11 = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
IMAGE_ROOTFS_SIZE:h11 = "1048576"
# The recovery menu of the manufacturer looks on the stick for the folder h11 (IMAGEDIR of airdigital-oem.inc);
# IMAGE_CMD:zgemmafastboot8gb:append of airdigital-hisil-3798mv310.inc makes ${IMAGE_NAME}_multi.zip with h11/{uImage,rootfs.tar.bz2,
# imageversion,force_h11_READ.ME} and unforce_h11.txt, and the common row of the recipe puts the HDS mark in it.
IMAGEDIR:h11 = "h11"
HDS_MARCAJ_ZIP:h11 = "${IMAGE_NAME}_multi.zip"
# As h9se, h9combo and h9combose (the kernel in linuxkernel1, the system in userdata), so exactly the body of their function.
hds_reguli_model:h11() {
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
