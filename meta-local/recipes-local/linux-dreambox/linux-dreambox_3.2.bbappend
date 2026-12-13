# HD Satelit (V21B, 14.11.2026): Dreambox DM8000HD si DM800SE, sistemul pe stick cu pornirea mica in memoria interna.
# 1. Linia nucleului din autoexec.bat (reteta OE-Alliance o alege dupa IMAGE_FSTYPES, care difera intre HDS_VARIANTA=usb,
#    unde e tar.bz2, si constructia NAND): fixata pe jffs2, numai citire (hds-pornire-stick nu scrie in memoria interna),
#    fara autosuspend USB (stickul tine radacina). La dm8000 initramfs-ul OE-Alliance din nucleu citeste root= si rootfstype=.
# 2. kernel-image nu mai monteaza si nu mai scrie partitia boot din memoria interna la instalare sau actualizare (pe aceste
#    masini sistemul de pe stick are pachetul numai ca evidenta): REGULI-FLASH-RECEPTOR, nicio scriere in memoria interna
#    din sistemul pornit. Nucleul se schimba numai cu un .nfi nou al pornirii mici, din modul de salvare.
# Celelalte masini (dm7020hd si restul) raman neatinse: totul e sub :dm8000 / :dm800se.
CMDLINE:dm8000 = "root=/dev/mtdblock3 rootfstype=jffs2 ro usbcore.autosuspend=-1 ${CMDLINE_CONSOLE}"
CMDLINE:dm800se = "root=/dev/mtdblock3 rootfstype=jffs2 ro usbcore.autosuspend=-1 ${CMDLINE_CONSOLE}"

pkg_preinst:kernel-image:dm8000() {
:
}
pkg_prerm:kernel-image:dm8000() {
:
}
pkg_postinst:kernel-image:dm8000() {
:
}
pkg_postrm:kernel-image:dm8000() {
:
}
pkg_preinst:kernel-image:dm800se() {
:
}
pkg_prerm:kernel-image:dm800se() {
:
}
pkg_postinst:kernel-image:dm800se() {
:
}
pkg_postrm:kernel-image:dm800se() {
:
}

# DM500HD (DHD0412A, 04.12.2026): ca DM800SE, pornirea mica a noastra in memoria interna si sistemul intreg pe discul eSATA.
# Linia nucleului fixata pe jffs2 numai citire (hds-pornire-stick nu scrie memoria interna). Placa nu are USB gazda, deci
# fara usbcore. Sigla Dream (bootlogo-dm500hd) ramane in autoexec: pe ea scrie pornirea mica ce are de facut omul.
CMDLINE:dm500hd = "root=/dev/mtdblock3 rootfstype=jffs2 ro ${CMDLINE_CONSOLE}"
pkg_preinst:kernel-image:dm500hd() {
:
}
pkg_prerm:kernel-image:dm500hd() {
:
}
pkg_postinst:kernel-image:dm500hd() {
:
}
pkg_postrm:kernel-image:dm500hd() {
:
}

# DM500HD varianta B (DHB0412A, 04.12.2026): tot sistemul in NAND (classes/hds-nand-mica.bbclass). files/hds-pornire-nand
# monteaza din partitia JFFS2 sistemul ca squashfs xz (prin loop) si il uneste cu stratul scriibil prin unionfs; defconfig-ul
# Dream are SQUASHFS=m numai cu zlib, fara XZ_DEC, si UNION_FS=m, iar pornirea nu are module. Le punem in nucleu, pe
# dm500hd la ambele variante (acelasi pachet kernel-image si aceeasi linie din autoexec.bat; varianta A nu le foloseste).
# Constructia se opreste daca .config-ul final nu le are (nedovedit pana la prima constructie: optiunile exista in 3.2).
MACHINE_KERNEL_PR:append:dm500hd = ".hdsdhb1"
do_configure:append:dm500hd() {
	for o in SQUASHFS SQUASHFS_XZ XZ_DEC UNION_FS; do
		${S}/scripts/config --file ${B}/.config --enable $o
	done
	${KERNEL_CONFIG_COMMAND}
	for o in SQUASHFS SQUASHFS_XZ XZ_DEC UNION_FS; do
		grep -qx "CONFIG_$o=y" ${B}/.config || bbfatal "DM500HD varianta B: CONFIG_$o nu e in nucleu"
	done
}

# DM800SE V1 varianta B (DSE0512A, 05.12.2026): acelasi drum ca DM500HD (defconfig-ul Dream dm800se are aceleasi SQUASHFS=m
# numai zlib, fara XZ_DEC, UNION_FS=m). Puse in nucleu pe dm800se la ambele variante (acelasi pachet kernel-image, aceeasi
# linie din autoexec.bat; varianta A nu le foloseste, iar /boot ramane verificat sub 3500 KiB de pornirea mica V21B).
MACHINE_KERNEL_PR:append:dm800se = ".hdsdse1"
do_configure:append:dm800se() {
	for o in SQUASHFS SQUASHFS_XZ XZ_DEC UNION_FS; do
		${S}/scripts/config --file ${B}/.config --enable $o
	done
	${KERNEL_CONFIG_COMMAND}
	for o in SQUASHFS SQUASHFS_XZ XZ_DEC UNION_FS; do
		grep -qx "CONFIG_$o=y" ${B}/.config || bbfatal "DM800SE varianta B: CONFIG_$o nu e in nucleu"
	done
}

# NFV1112A (11.12.2026): zram pe Dreambox V1 (DM800SE si DM500HD), pentru memoria mica. Rapoartele DM800SE 0.8.0 (DSE0912A) arata
# MemTotal ~135 MB, SwapTotal 0 si MemFree ~10 MB cu interfata pornita: paginile de cod se reincarca mereu (de pe USB la varianta A,
# din squashfs la varianta B), iar pe varianta B nu e niciun disc pe care sa stea un fisier swap. Defconfig-ul Dream 3.2 are
# `# CONFIG_ZRAM is not set` (masurat in .config-ul constructiilor dm800se-nand/dm500hd-nand), cu STAGING, BLOCK, SYSFS si LZO
# deja pornite. Modul (zram.ko, pachetul kernel-module-zram): Components/HdsSwap.py (SPK0912S) pune singur zram ca swap cu
# prioritate mare, jumatate din RAM, prin modprobe, pe orice receptor cu memorie putina unde nucleul il are.
MACHINE_KERNEL_PR:append:dm500hd = ".hdsnfv1"
MACHINE_KERNEL_PR:append:dm800se = ".hdsnfv1"
do_configure:append:dm500hd() {
	${S}/scripts/config --file ${B}/.config --module ZRAM
	${KERNEL_CONFIG_COMMAND}
	grep -qx "CONFIG_ZRAM=m" ${B}/.config || bbfatal "DM500HD: CONFIG_ZRAM=m nu e in nucleu (NFV1112A)"
}
do_configure:append:dm800se() {
	${S}/scripts/config --file ${B}/.config --module ZRAM
	${KERNEL_CONFIG_COMMAND}
	grep -qx "CONFIG_ZRAM=m" ${B}/.config || bbfatal "DM800SE: CONFIG_ZRAM=m nu e in nucleu (NFV1112A)"
}
