# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPazaModel.py: model safeguard. The image is written and boots only on the receiver it is built for.
#
# Rules are in a single file, /etc/hdsatelit-model, written at build time by the image recipe
# (hdsatelit-image.bb): receiver name, chip, board type from driver, factory header of deviceinfo partition
# (HW=) and partition layout given by bootloader. The same file, plus version and SHA-256 sums of kernel.bin and
# rootfs.tar.bz2, enters the update package as e2/update/hdsatelit-model (package marker). It is read by: this
# module (on thread enigma2 and on PC, in preparation scripts), boot guard from tools/enigma2.sh.in
# (awk) and web page paza_model_web.py. Without the rules file (emulator on PC, other image) the
# safeguard "does not apply" and changes nothing.
#
# Version from texts ("This software (HD Satelit x.y.z)", screen, /protection-model, /update): the one running now, from
# /etc/image-version (versiuneAcum), not version= from rules, which remains of the image written on the receiver and
# does not change through a package update (0.6.2: after 0.6.1 the page said "HD Satelit 0.6.0"). The written image
# is shown separately, only when it differs ("Base image", as in About image).
#
# Receiver fingerprint:
# - chip: CHIP_VERSION from /proc/msp/sys (HiSilicon driver reads it from the chip);
# - partitions: blkdevparts from /proc/cmdline (table given by bootloader) and kernel partition size from
#   /proc/partitions;
# - board: HW= field from deviceinfo partition header (first 4 KiB, written at factory). From the header only HW= and
#   MAGICNUM= are kept; MAC address from the same header is not kept anywhere;
# - board type from driver: /proc/stb/info/boxtype (proves the driver, not the receiver; enters matching so a foreign
#   driver can be tested on PC);
# - label at 0x3F6000 of deviceinfo partition ("BOX_TYPE:<type> UPD_PATH:<path>"): written by the image's showiframe
#   that ran, from the board type stated by its driver. On a receiver of a different type (e.g., u571), at the first boot
#   of our image, the label is still its own, the only sign that distinguishes it when chip and partitions are the same.
#   That is why a BOX_TYPE that exists and differs from the rule is a mismatch ("label"); a missing label decides
#   nothing, and UPD_PATH (model name) is only shown.
# - internal memory (eMMC): the size of the whole disk mmcblk0 from /proc/partitions. Amiko Viper 4K V30 has the same
#   board, same chip, same board type (u57) and same partition layout as V20; only the internal memory differs (8 GB
#   vs 4 GB: 3, 66 GiB, 3837952 KiB, on V20). Rules can provide limits (emmc_min_kib=, emmc_max_kib=, in KiB);
#   rules written on current receivers don't have them and don't change via update (they come with the image),
#   so for machinebuild=viper4kv20 without limits in rules, EMMC_IMPLICIT is used: at most EMMC_MAXIM_V20_KIB (5 GiB,
#   with margin from both). Decides in both steps; without limits (other model) it is not checked. An unlisted
#   whole disk decides nothing (like a missing label): on a real receiver /proc/partitions always lists it, and an
#   unread /proc/partitions already fails at "kernel"; PC tools sometimes give only p9 and p10 lines.
# - board model (model_id key, E108 and E208 codes): known model names (MODELE_CUNOSCUTE) from the device tree (DT:
#   bolt/board, model, compatible) and driver nodes (/proc/stb/info/model, gbmodel, vumodel, boxtype). The value
#   names the receiver in the message and provides its page (MODELE_PLACI). Rules without model_id= (all models up
#   to 0.7.1): stop only if a DT names a known model different from the required one; a missing, generic, or unknown DT
#   is inconclusive (driver nodes already compare the boxtype key). Rules with model_id= (boards where the driver
#   type is common to multiple models, e.g., gigablue): the required model must be among those read; none read = E208,
#   only others = E108. Informative: board_revision (a driver constant,
# same on all u57 boards), tuners, and for the diagnostic screen and web page (informatiiPornire),
# what the receiver bootloader provides in /proc/cmdline (MACHINEBUILD=, OEM=, and MODEL= from the bootargs partition,
# e.g., on Octagon MODEL=sf8008, and mem=), tuner code from the driver (/proc/stb/info/type), chip name from the driver
# (/proc/stb/info/chipset), and driver version from /proc/msp/sys (SDK_VERSION row). On Octagon SF8008, SF8008
# MINI, and the first Viper 4K, the board type from the driver is a constant of the running image driver (hi-dvb.ko:
# sf8008, sf8008m, viper4k, regardless of the board), and the deviceinfo label does not exist (showiframe does not
# write it): there, MODEL= from bootargs is the only sign coming from the receiver. It only names the receiver in
# the message (numeReceptor), chooses the recovery text (octagon) and, only for the names in alta_placa= of the rules
# (altaPlaca, GRD082), proves another receiver. Without the board type from the driver, but with the processor read, the board driver did not load.
# (driverLipsa): the message says it like
# this. Never the serial (/proc/stb/info/sn) or MAC address.
#
# Kernel and system partition names (0.6.3): on V20, V30 and V40 they are called "kernel" and "rootfs" in blkdevparts.
# The first Amiko Viper 4K (V10, machine viper4k) calls them differently: kernel in "linuxkernel1" (p12, with three more
# places linuxkernel2-4) and system in a subfolder (rootsubdir=linuxrootfs1) of the "userdata" partition (p16). Rules
# can give names with optional keys kernel_name= and rootfs_name= (only letters, digits and _; otherwise rules are
# broken); without them they remain "kernel" and "rootfs", so today's rules give exactly the verdict as before. Kernel
# location is calculated after the name in the rules it compares with (_differences, locNucleu): fingerprint keeps the whole
# list of partitions and all sizes from /proc/partitions, because the menu update reads the fingerprint once and compares
# it with the marker of each package (another model's might have other names).
# At startup unread fields only warn; package installation still fails closed.
#
# Multiboot (pornireMultiboot, same rule in guard from enigma2.sh): /proc/cmdline shows a different slot than the base rule slot
# when kernel= is different from /dev/<kernel_part>, when root= is missing or different from /dev/<rootfs_part> (USB, UUID=,
# other disk, other partition) or when rootsubdir= is different from linuxrootfs1 (the base slot on HiSilicon). Then the
# partitions (table, location and size of the kernel and system) describe the slot, not the receiver: if only these do not match,
# the receiver passes (comparaPornire), and the diagnostic shows the booted slot and a note if it could not be read. If anything
# else does not match (different receiver), the verdict and list remain as before. On normal boot (base slot), without cmdline
# read and on NAND, the partitions remain the proof, as before. When checking a package, compare() keeps the strict
# requirements from the tag. Installation in the running location (verificaPachetLoc: New image from stick and from internet,
# like the full copy) receives the same tolerance as the guard, ONLY on Broadcom on eMMC: there, the location of the kernel and
# root comes from the kernel= and root= of the booted location (AX HD51 locations 2-4, Duo 4K Lite locations 2-8), not
# from the tag. On HiSilicon, the location is taken from the partition names in blkdevparts, not from the booted location; there
# and on NAND, the tolerance does not apply.
#
# Two stages. First stage (model confirmed on a real receiver; rules without "confirmed=no", like all those written
# so far): all the keys above decide. Second stage (a new model, with rules not yet verified on the device,
# "confirmed=no"): only the chip, board type (from driver and label, compared to the list in "boxtype=", for
# example u57,u571) and the kernel and system location (kernel and rootfs partitions at the locations in the
# rules, both present) decide; the board (HW=), partition table and kernel size are only warnings: the interface
# starts, and a note shows the read values ("unconfirmed model"). "boxtype=" can be a list in the first stage as
# well; a single value is compared as before. Internal memory and board model decide in both stages.
#
# At boot, the guard from enigma2.sh decides (before showiframe) and writes the verdict to /tmp/hds-paza-model.stare
# (RAM), together with the read values. verdict() uses that file as the only source for status and for the fingerprint
# rows (after it, showiframe booted or not); what is read differently now is given separately ("nepotriviri_acum").
# Only if the file is missing is the same comparison done here. inPaza() reads only the rules and the status file
# (without fingerprint), because the web panel calls it at every
# request. On write (update from menu, Screens/HdsSoftwareUpdate.py), the package tag, its match with the fingerprint,
# and the SHA-256 sums of the files being written are required; long tasks (unzipping, sums) run on a separate thread
# (LucrareFundal), the result is collected with a eTimer.
#
# The file imports nothing from enigma2 on load; all reads receive `radacina`, so that PC tests provide a fake
# receiver. HDS_PAZA_RADACINA and HDS_PAZA_STARE are only for tests; no one puts them on the receiver.

import hashlib
import os
import re
import threading

def _(text):
	try:
		from Components.HdsDiagnostic import traduce
		return traduce(text)
	except ImportError:
		return text

FISIER_REGULI = "etc/hdsatelit-model"          # compared to the
# root, the currently running version (version= row, the 16 or 19-digit build): it is written by the enigma2-hdsatelit package,
# so a package update changes it; version= from FISIER_REGULI remains that of the image written on the receiver (0.6.2)
FISIER_VERSIUNE = "etc/image-version"          # relative to root
FISIER_STARE = "/tmp/hds-paza-model.stare"
NUME_MARCAJ = "hdsatelit-model"                # in e2/update/, next to kernel.bin
FORMAT = "1"
DISTRO = "hdsatelit"
MARIME_MAXIMA_TEXT = 16384
OCTETI_ANTET = 4096
DEPLASARE_ETICHETA = 0x3F6000
OCTETI_ETICHETA = 256
BLOC_SUMA = 1024 * 1024

# deciding keys, in the order of the message; the first five are calculated even when rules are broken
CHEI_AMPRENTA = ("cip", "hw", "partitii", "kernel", "boxtype", "eticheta", "model_id", "emmc")
CHEI_DE_BAZA = CHEI_AMPRENTA[:5]
# stage two: keys that only give a warning (for "kernel" only the size; the location decides)
CHEI_AVERTISMENT = ("hw", "partitii", "kernel")
# booted slot keys: during a multiboot startup, they are not proof of the receiver (comparaPornire)
CHEI_SLOT = ("partitii", "kernel")
# base slot on HiSilicon (rootsubdir= of normal startup)
SUBDOSAR_BAZA = "linuxrootfs1"
# the key and value that put the rules into stage two (any other value, or absence, = stage one)
CHEIE_CONFIRMAT = "confirmat"
NECONFIRMAT = "nu"
# NAND internal memory (stocare=nand; Vu+ Solo SE, from 0.7.0): chip from /proc/stb/info/chipset, board type from
# /proc/stb/info/vumodel, partitions from /proc/mtd (mtd0, mtd1 ...), without factory header (hw=-), without label, without
# eMMC. Key absence = eMMC, as before.
CHEIE_STOCARE = "stocare"
STOCARE_NAND = "nand"
FARA_ANTET = "-"
# models confirmed on a real receiver AFTER their image was built with "confirmat=nu" (rules come with the image, so a
# package update does not change them): Amiko Viper 4K V30, from 0.6.6 (tested by a tester on a real receiver: works).
# For them, the note and the message "Unconfirmed model: software for testers" no longer appear (confirmat());
# the read values that differ remain technical rows in the message and on the page. The DECISION stage remains the one from the rules (treapta()): on V30, the hw, partition, and kernel size
# values from the rules are still those from V20, unmeasured on a V30, and stage one would make them decisive and could
# stop the interface on a real V30; the enigma2.sh guard (awk) treats them the same. V30 rules receive the measured values
# (and without confirmat=nu) in the next image. V40: confirmed from 0.7.5 (below). Vu+ Ultimo4K
# (vuultimo4k), from 0.7.5: 0.7.4 alpha tested by a tester on a real receiver (13.11.2026: 7444s chip, ultimo4k board, FBC
# modules, several hours). Its rules remain with confirmat=nu and kernel_kib=0 (unmeasured), so stage two, for the
# same reason as V30; here only the note goes away. AX HD51 (ax51, same
# image and board as Mut@nt HD51), Vu+ Duo4K Lite (vuduo4klite), and Amiko Viper 4K V40 (viper4kv40), from 0.7.5: 0.7.4 alpha
# started by beta testers on real receivers (13.11.2026: model recognized on its own, channels tuned; on V40 both
# cable and motor). Their rules remain with confirmat=nu, like V30; here only the note goes away. Vu+ Zero4K
# (vuzero4k) and Vu+ Duo4K SE (vuduo4kse), from 0.7.5: moved to beta on 14.11.2026 (0.7.4 started on a beta tester's receiver
# enrolled from the menu, "suitable" guard; alfa_beta_zilnic.py). Here only the note goes away, like V30.
# 12.12.2026: individual confirmations from GUI hours and tester assistance.
# Variants with the same board remain separate; here only the note changes.
MODELE_CONFIRMATE = (
	"viper4kv30", "vuultimo4k", "ax51", "vuduo4klite", "viper4kv40", "vuzero4k", "vuduo4kse",
	"pulse4k", "pulse4kmini", "dm520", "dreamone", "dreamtwo", "gi11000", "gbx34k",
	"novaler4k", "novaler4kpro", "novaler4kse", "dual", "vusolo2", "vuzero",
	"zgemmah9combo", "zgemmah9twinse", "zgemmah92hse", "zgemmah17combo", "zgemmah7",
)
# mandatory keys of the rules file and the marker
CHEI_REGULI = ("format", "distro", "model", "machinebuild", "chip", "boxtype", "hw", "partitions", "kernel_part",
	"kernel_kib", "rootfs_part")
CHEI_SUME = ("kernel_sha256", "rootfs_sha256")
# optional keys with the names of the kernel and system partitions in blkdevparts, and their names without the key
CHEI_NUME_PARTITII = (("kernel_name", "kernel"), ("rootfs_name", "rootfs"))
FISIERE_SUME = (("kernel_sha256", "kernel.bin"), ("rootfs_sha256", "rootfs.tar.bz2"))

STARE_POTRIVIT = "potrivit"
STARE_NEPOTRIVIT = "nepotrivit"
STARE_NU_SE_APLICA = "nu-se-aplica"

# reasons for package refusal
PACHET_BUN = "bun"
REFUZ_FARA_MARCAJ = "fara-marcaj"
REFUZ_MARCAJ_STRICAT = "marcaj-stricat"
REFUZ_ALT_RECEPTOR = "alt-receptor"
REFUZ_NECITIT = "necitit"
REFUZ_SUMA = "suma"
REFUZ_SCHIMBAT = "schimbat"
REFUZ_ORM = "orm"
# Vu+ 4K archives on the site have the kernel in vuplus/<model>/kernel_auto.bin, not in kernel.bin. Both installations (from stick
# and internet) recognize them; scriereVuplusPermisa admits only the confirmed model and location. The kernel is copied
# with the name kernel.bin (the writing program takes as kernel any name containing kernel and .bin), so the sums, file signature, and
# simulation verification remain as they are now.
REFUZ_VUPLUS = "vuplus"
NUME_NUCLEU_VUPLUS = "kernel_auto.bin"
SCRIERE_VUPLUS = False
# There is no global opening. Each archive passes the model gate and the booted location plan.
MODELE_SCRIERE_VUPLUS = ("vuduo4k", "vuduo4kse", "vuduo4klite", "vusolo4k", "vuultimo4k", "vuuno4k", "vuuno4kse", "vuzero4k")

# board types from the label and a known receiver of that type (oe-alliance, u571.conf); for message only
EXEMPLU_TIP = {"u571": "Amiko Viper 4K V40", "sf8008": "Octagon SF8008 4K UHD", "sf8008m": "Octagon SF8008 MINI 4K",
	"viper4k": "Amiko Viper 4K V10", "ustym4kpro": "Uclan Ustym 4K PRO", "gbmv200": "GigaBlue UHD TRIO 4K",
	"dual": "Qviart DUAL 4K UHD", "dagsmv200": "Qviart DUAL 4K UHD",
	"pulse4k": "AB-COM PULSe 4K", "pulse4kmini": "AB-COM PULSe 4K MINI", "og2s4k": "Qviart OG 2S 4K",
	"gbtrio4kpro": "GigaBlue UHD TRIO 4K PRO",
	"ustym4ks2ottx": "Uclan Ustym 4K S2 OTT X"}
# Octagon machines: recovery is from the receiver's boot menu (Recovery From USB), not Maintenance Mode
MASINI_OCTAGON = ("sf8008", "sf8008m")
# Ustym 4K PRO has a RECOVERY button on the back (manufacturer's manual); the text only mentions the button: the boot sequence is not tested here
MASINA_UCLAN = "ustym4kpro"

# internal memory: limits for rules that do not write them, by machinebuild (min_kib, max_kib; None = no limit)
EMMC_MAXIM_V20_KIB = 5 * 1024 * 1024
EMMC_IMPLICIT = {"viper4kv20": (None, EMMC_MAXIM_V20_KIB)}
# a known receiver with internal memory larger / smaller than required by the rules; for message only
EXEMPLU_EMMC = {("viper4kv20", "mare"): "Amiko Viper 4K V30", ("viper4kv30", "mica"): "Amiko Viper 4K V20"}

_CARACTERE_SIGURE = re.compile(r"[^A-Za-z0-9_.:/ ,()'=?+-]")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")

# Receiver family (0.7.1, vuplus4k batch: Vu+ Solo 4K, Uno 4K SE, Duo 4K). Without key: HiSilicon, as before. With
# "familie=broadcom", the fingerprint is read differently, because on Broadcom there is no /proc/msp/sys, blkdevparts, and
# deviceinfo partition: chip from /proc/stb/info/chipset; board type from /proc/stb/info/boxtype or, when
# missing, /proc/stb/info/vumodel (like getBoxProc from Tools/StbHardware.py of other images); system from root=
# of /proc/cmdline; kernel from kernel= of /proc/cmdline (AX HD51, from STARTUP) or, when missing (Vu+: line is forced in
# kernel), kernel_part= partition from rules, only if it exists in /proc/partitions. Board (hw=) and table
# (partitions=, can be "-") are not read and not compared. Chipset and vumodel values are fixed in the running image
# driver (like boxtype on HiSilicon), so Broadcom models remain with "confirmat=nu" until a tester's sheet. Broadcom
# with NAND memory ("familie=broadcom" and "stocare=nand", Vu+ Solo SE, merging vuplus4k and mips-solose batches):
# fingerprint from amprentaNandDinTexte (chip, board type, table from /proc/mtd), kernel and system location by partition
# names from /proc/mtd, and the table is compared (warning in stage two); the board is still not compared. The chip
# is compared without "bcm" in front on both (_cipFaraBcm); Broadcom rules write it as the driver gives it (7241).
CHEIE_FAMILIE = "familie"
# chip=- in Broadcom rules: the chip is not read and not compared (AX HD51, chipset node unreliable; MHD 12.11.2026)
FARA_CIP = "-"
FAMILIE_BROADCOM = "broadcom"
FAMILIE_MESON64 = "meson64"
FAMILIE_GX = "amlogic-gx"
FAMILIE_RK = "rockchip"
FAMILII = (FAMILIE_BROADCOM, "hisilicon", "amlogic-sm1", FAMILIE_MESON64, FAMILIE_GX, FAMILIE_RK)
# SM1 machines (familie=amlogic-sm1) and the board each one runs on (model_id= and boxtype= of its rules); a machine
# missing from PLACA_SM1 is its own board. TWF1712A: starnet-twin4000 = STARNET Twin 4000, a GT Combo C20 variant.
MASINI_SM1 = ("gtcombo", "gtxcombo", "xcyber", "hk1box", "mecoolk5", "starnet-twin4000")
PLACA_SM1 = {"xcyber": "gtxcombo", "starnet-twin4000": "twin4000"}
PLACI_SM1 = ("gtcombo", "gtxcombo", "hk1box", "mecoolk5", "twin4000")
# CTV1912A (19.12.2026): Amlogic GXL Android TV boxes on the OE-Alliance mainline SD image (amlgxlsd, Linux 7.3), booted
# only from a card or stick (familie=amlogic-gx). The board is the mainline reference device tree the box starts with
# (X96 mini = P281, "amlogic,p281"); the chip is read from the model of that tree ("Meson GXL"). The kernel names every
# board "amlgxlsd" in /proc/stb/info, so the tree is the only board evidence.
MASINI_GX = ("x96mini",)
PLACA_GX = {"x96mini": "p281"}
PLACI_GX = ("p281",)
CIP_GX = "gxl"


def placaGx(text_dt):
	"""(board, chip) of an amlogic-gx box from the lowercase device tree text; "" for what is not read."""
	placa = "p281" if "amlogic,p281" in text_dt else ""
	return placa, (CIP_GX if placa and "meson gxl" in text_dt else "")


# RBX2012A (20.12.2026): Rockchip Android TV boxes on our mainline machines (familie=rockchip), one raw image on the eMMC
# or an SD card. The board is the compatible of our device tree (HK1 RBOX R1 = "hk1,rbox-r1"), the chip its SoC compatible
# ("rockchip,rk3318"); the kernel has no /proc/stb/info of a receiver, so the tree is the only board evidence.
MASINI_RK = ("hk1rboxr1",)
PLACA_RK = {"hk1rboxr1": "rboxr1"}
PLACI_RK = ("rboxr1",)
CIP_RK = "rk3318"


def placaRk(text_dt):
	"""(board, chip) of a rockchip box from the lowercase device tree text; "" for what is not read."""
	placa = "rboxr1" if "hk1,rbox-r1" in text_dt else ""
	return placa, (CIP_RK if placa and "rockchip,rk3318" in text_dt else "")

# Startup evidence only. Unknown values remain visible as warnings; package checks stay strict.
# Values from our hardware profiles, not a guess based on a receiver name.
TIPURI_CUNOSCUTE = frozenset("gtcombo gtxcombo twin4000 p281 rboxr1 H9Combo H9Twin h9combo h9twin H9TwinSE H9ComboSE h9combose h9twinse "
	"H9.2H.SE H9S.SE H9.S.SE H9.2S.SE H9SE H9SSE h9.2h.se h9s.se h9.s.se h9.2s.se h9se h9sse zgemmah92hse zgemmah9sse H9.2H H9.2S H9.S H9.T H9.SPLUS H9.S.PLUS H9 h9.2h h9.2s h9.s h9.t h9.splus h9.s.plus h9 zgemmah92h zgemmah92s zgemmah9s zgemmah9splus zgemmah9t "
	"zgemmah9twinse zgemmah9combose dm7020hd dm8000 dm800se dm900 dm920 dreamone dreamtwo et11000 ET11000 duo2 duo4k duo4kse gbmv200 gbtrio4kpro "
	"gigablue h7 H7 zgemmah7 sf4008 SF4008 h8 h8se h17 H17 h17combo H17Combo H17COMBO zgemmah17combo hd51 bre2ze4k multiboxpro novaler4kpro h17twin H17TWIN H17Twin zgemmah17twin formuler1 FORMULER1 F1 ini-1000sv INI-1000SV mbmini "
	"multiboxse novaler4kse osmini4k osmio4k osmio4kplus pulse4k pulse4kmini PULSe4KMINI PULSE4KMINI Pulse4KMini dual dagsmv200 sf8008 sf8008m sh1 lc h3 zgemmass zgemmas2s zgemmash1 zgemmash2 zgemmaslc zgemmahs zgemmah2s zgemmah2h zgemmah2splus zgemmah3ac zgemmah32tc "
	"og2s4k solo2 solo4k solose sx88v2 sx988 u57 u571 ultimo4k uno4kse ustym4kpro ustym4ks2ottx viper4k vuplus zero zero4k".split())
CIPURI_CUNOSCUTE = frozenset("7241 7251s 7252s 72604 7278 7356 7358 7362 7581 7376 7424 7444s hi3716mv430 hi3796mv200 hi3798mv200 hi3798mv300 hi3798cv200".split())
PLACI_CUNOSCUTE = frozenset(("00000001", "U5SLIM", "U5TWIN"))

# Board model (model_id key, digit 08 of E108 and E208 codes). Short names of known models, as given by the
# device tree (DT) and driver nodes, without "vu" in front, in alphabetical order (enigma2.sh guard writes
# them in the same order). A generic chip name (brcm, bcm7252s) or an unknown one does not name any model.
MODELE_CUNOSCUTE = ("dm900", "dm920", "dreamone", "dreamtwo", "gtcombo", "gtxcombo", "hk1box", "mecoolk5", "twin4000", "duo4k", "duo4klite", "duo4kse", "gbmv200", "gbquad4k", "gbquad4kpro", "gbtrio4k", "gbtrio4kpro", "gbue4k", "gbx34k", "h8", "h8se",
	"protek4k", "sf8008", "sf8008m", "solo4k", "ultimo4k", "uno4k", "uno4kse", "ustym4kpro", "viper4k", "viper4kv20",
	"viper4kv30", "viper4kv40", "zero4k")
# another name for the same board (/proc/stb/info/gbmodel on GigaBlue UHD Quad 4K Pro)
ALIAS_MODELE = {"quad4kpro": "gbquad4kpro"}
# boards with human-readable names and site page; model_id= in rules can only be one of them. The driver type of GigaBlue
# boards (gigablue) is common to multiple models: their rules require the exact model via model_id=.
MODELE_PLACI = {
	"gtcombo": ("GT Media GT Combo C20", "gtmedia-gt-combo"),
	"gtxcombo": ("GT Media GTX Combo C21", "gtmedia-gtx-combo"),
	# TV box S905X3 booted from card/stick (AML1312A); our dts has compatible hk1,hk1box
	"hk1box": ("HK1 BOX S905X3", "hk1-box-s905x3"),
	# TV box S905X3 with tuner, booted from card/stick (MCK1312A); our dts has compatible mecool,mecoolk5
	"mecoolk5": ("Mecool K5", "mecool-k5"),
	# STARNET Twin 4000 (TWF1712A): a GT Combo C20 board booted from a USB stick; its device tree model is "STARNET Twin 4000"
	"twin4000": ("STARNET Twin 4000", "starnet-twin-4000"),
	# X96 mini S905W (CTV1912A): an Android TV box on the mainline P281 device tree, booted from a card or stick
	"p281": ("X96 mini S905W", "x96-mini-s905w"),
	# HK1 RBOX R1 (RBX2012A): an Android TV box Rockchip RK3318 on our mainline device tree, image on eMMC or SD card
	"rboxr1": ("HK1 RBOX R1", "hk1-rbox-r1"),
	"dreamone": ("Dreambox One", "dreambox-dreamone"),
	"dreamtwo": ("Dreambox Two", "dreambox-dreamtwo"),
	"h8": ("ZGEMMA H8.2H PLUS", "zgemma-h8-2h-plus"),
	"h8se": ("ZGEMMA H8.2H SE", "zgemma-h8-2h-se"),
	"gbx34k": ("GigaBlue UHD X3 4K", "gigablue-uhd-x3-4k"),
	# GigaBlue UHD TRIO 4K PRO (GBT0112A): its hi-dvb.ko writes "gbtrio4kpro" in boxtype and in gbmodel
	"gbtrio4kpro": ("GigaBlue UHD TRIO 4K PRO", "gigablue-uhd-trio-4k-pro"),
	"gbquad4k": ("GigaBlue UHD QUAD 4K", "gigablue-uhd-quad-4k"),
	"gbue4k": ("GigaBlue UHD UE 4K", "gigablue-uhd-ue-4k"),
	"gbquad4kpro": ("GigaBlue UHD Quad 4K Pro", "gigablue-uhd-quad-4k-pro"),
	"duo4kse": ("Vu+ Duo 4K SE", "vu-duo4k-se"),
	"duo4k": ("Vu+ Duo 4K", "vu-duo4k"),
	"duo4klite": ("Vu+ Duo 4K Lite", "vu-duo4klite"),
	"uno4kse": ("Vu+ Uno 4K SE", "vu-uno4k-se"),
	"solo4k": ("Vu+ Solo 4K", "vu-solo4k"),
	"ultimo4k": ("Vu+ Ultimo4K", "vu-ultimo4k"),
}
PAGINA_MODEL = "https://stb.hdsatelit.com/receptoare/%s/"
# Bootloader names are only hints for recovery, never evidence that permits writing.
MODELE_PORNIRE = {
	"dual": ("Qviart DUAL 4K UHD", "qviart-dual-4k-uhd"),
	"dagsmv200": ("Qviart DUAL 4K UHD", "qviart-dual-4k-uhd"),
	"pulse4k": ("AB-COM PULSe 4K", "ab-com-pulse-4k"),
	"pulse4kmini": ("AB-COM PULSe 4K MINI", "ab-com-pulse-4k-mini"),
	"sf8008": ("Octagon SF8008 4K UHD", "octagon-sf8008-4k-uhd"),
	"sf8008m": ("Octagon SF8008 MINI 4K", "octagon-sf8008-mini-4k"),
	# Qviart OG 2S 4K (OGS1712A): MODEL=og2s4k in the bootargs of the vendor loader
	"og2s4k": ("Qviart OG 2S 4K", "qviart-og-2s-4k"),
	# Uclan Ustym 4K S2 OTT X (MDD1912B): MODEL=ustym4ks2ottx in the bootargs of the vendor loader (ustym4ks2ottx-partitions-20230217)
	"ustym4ks2ottx": ("Uclan Ustym 4K S2 OTT X", "uclan-ustym-4k-s2-ott-x"),
}


def numeScurt(text):
	"""Short name of a model: lowercase, without "vu" in front, with ALIAS_MODELE (same in enigma2.sh guard)"""
	text = (text or "").lower()
	if text.startswith("vu"):
		text = text[2:]
	return ALIAS_MODELE.get(text, text)


def modeleDinTexte(*texte):
	"""Known models named in texts (bytes or text): short names, sorted, joined with commas; "" when none. Words are
	split at any character that is not an ASCII letter or digit (like tr -c 'A-Za-z0-9' in the guard)."""
	gasite = set()
	for text in texte:
		if isinstance(text, bytes):
			text = text.decode("ascii", "replace")
		text = (text or "").encode("ascii", "replace").decode("ascii")
		text = text.replace("gtmedia,gt-combo", "gtcombo").replace("gtmedia,gtx-combo", "gtxcombo")
		# STARNET Twin 4000 (TWF1712A): DT model "STARNET Twin 4000" and our compatible "starnet,twin4000" name one board
		text = re.sub(r"(?i)starnet[\s,]+twin[\s-]*4000", "twin4000", text)
		# The SE designation must not be split into a fake h8 model.
		text = text.lower().replace("h8.2h.se", "h8se")
		for cuvant in re.split(r"[^a-z0-9]+", text.lower()):
			if numeScurt(cuvant) in MODELE_CUNOSCUTE:
				gasite.add(numeScurt(cuvant))
	return ",".join(sorted(gasite))


def modelCerut(reguli):
	"""Model required by rules: model_id=, otherwise the short name from machinebuild= (for texts only)"""
	reguli = reguli or {}
	return reguli.get("model_id") or numeScurt(reguli.get("machinebuild", ""))


def modelDtDiferit(reguli, dt):
	"""Rules without model_id=: True only when DT names a known model different from the required ones (types from
	boxtype= and machinebuild=) and none required. Missing, generic, or unknown DT is inconclusive."""
	cerute = [numeScurt(x) for x in tipuriPlaca(reguli)] + [numeScurt(reguli.get("machinebuild", ""))]
	gasite = [x for x in modeleDinTexte(dt).split(",") if x]
	return bool(gasite) and not any(x in cerute for x in gasite)


def tunerSpiderX(radacina=None):
	"""The GPL frontend registers only after the I2C probe, on the shared adapter."""
	return (_citesteText(_cale(radacina, "sys/module/hds_gx1133/parameters/adapter"), 16) or "").strip() == "0" and \
		os.path.isdir(_cale(radacina, "sys/class/dvb/dvb0.frontend0")) and \
		os.path.exists(_cale(radacina, "dev/dvb/adapter0/frontend0"))


def lipsaTunerSpiderX(radacina=None):
	"""What the driver says that does not work: the frontend is also registered when only the demodulator was identified, so its name has to say it.
	"" = both work, or a driver from before these two parameters."""
	for cheie, scurt in (("rf_state", "no RF"), ("ts_state", "no TS")):
		stare = (_citesteText(_cale(radacina, "sys/module/hds_gx1133/parameters/" + cheie), 128) or "ok").strip()
		if not stare.startswith("ok"):
			return scurt
	return ""


def numeTunerSpiderX(tunere):
	return any(re.search(r"\bGX1133\b", t, re.I) for t in (tunere or []))


def textNeoBootSpiderX():
	return _("Spider X 4K nu pornește prin NeoBoot. Folosește un loc liber din meniul Multiboot al receptorului.")


def textTunerSpiderX():
	return _("Tunerul GX1133 nu a fost detectat. Revino la imaginea din locul anterior.")


def textRedareSpiderX():
	# Also used by the shell launcher before the GUI is available.
	return _("Programul de redare nu a pornit. Revino la imaginea din locul anterior.")


def altaPlaca(reguli, a):
	"""GRD082: MODEL= written by the loader of the board, when the rules list that name as another receiver (alta_placa=, comma
	separated); otherwise "". In the HiSilicon family of the SF8008 nothing else tells sister boards apart: the chip, HW= and the table
	are the same and the box type is the constant of our driver. The key comes only with a written image, never with a package update:
	without it nobody is refused by this name. "gx1133" in the list = the tuner of the Spider X 4K, seen in /proc/bus/nim_sockets when the
	image is a NeoBoot guest there. Same rule in the guard of enigma2.sh."""
	a = a or {}
	semne = [(a.get("pornire_model") or "").lower()]
	if a.get("model_id") == "gx1133" or any("GX1133" in t for t in a.get("tunere") or []):
		semne.append("gx1133")
	reguli = reguli or {}
	al_nostru = ("", (reguli.get("machinebuild") or "").lower())  # a list cut in the middle of a name could end with the image's own
	return next((x for x in re.split(r"[ \t,]+", (reguli.get("alta_placa") or "").lower()) if x not in al_nostru and x in semne), "")


def _placaSx(reguli, a):
	"""A machine name compiled into a driver cannot identify the physical board."""
	model = reguli.get("machinebuild")
	if model not in ("sx88v2", "spiderx4k"):
		return True
	chip = (a.get("cip") or "").lower()
	boot = (a.get("pornire_model") or "").lower()
	gx = a.get("model_id") == "gx1133" or any(re.search(r"\bGX1133\b", t, re.I) for t in a.get("tunere") or ())
	if reguli.get("machine") != "sx88v2" or a.get("pornire_ambigua"):
		return False
	if model == "spiderx4k":
		return chip == "hi3798mv200" and gx and boot in ("", "spiderx4k", "spider", "sx88v2", "sf8008", "sf8008m", "u57")
	return (chip == "hi3798mv300" and not gx and boot == model and a.get("boxtype") == model and
		(a.get("pornire_oem") or "").lower() in ("", "octagon") and
		(a.get("pornire_masina") or "").lower() in ("", model))


def modelDiferit(reguli, a):
	"""True when the board model indicates a different receiver (model_id key). With model_id= in rules, the required
	model must be among those read from all sources (a["model_id"]); none read gives the empty value (E208), only others
	E108. Without model_id=, only DT decides (modelDtDiferit). A model named in DT also enters a["model_id"] (same files,
	read at least for the length of a["dt"]), so without model_id= the value is never empty: only E108."""
	if (reguli or {}).get("machinebuild") == "spiderx4k" and not numeTunerSpiderX((a or {}).get("tunere")):
		return True
	if altaPlaca(reguli, a):
		return True
	cerut = (reguli or {}).get("model_id")
	if cerut:
		return cerut not in (a.get("model_id") or "").split(",")
	return modelDtDiferit(reguli, a.get("dt"))


def paginaModel(a):
	"""Page of the read receiver (a single known model, with page), or "" """
	model = MODELE_PLACI.get((a or {}).get("model_id"))
	if not model and not (a or {}).get("model_id"):
		model = MODELE_PORNIRE.get((a or {}).get("pornire_model"))
	return PAGINA_MODEL % model[1] if model else ""


def broadcom(reguli):
	"""True for Broadcom receiver rules ("family=broadcom")"""
	# Both families expose the model nodes and an eMMC root in cmdline.
	return (reguli or {}).get(CHEIE_FAMILIE) in (FAMILIE_BROADCOM, FAMILIE_MESON64)


def radacinaImplicita():
	return os.environ.get("HDS_PAZA_RADACINA") or "/"


def caleStare():
	return os.environ.get("HDS_PAZA_STARE") or FISIER_STARE


def _cale(radacina, rel):
	return os.path.join(radacina or radacinaImplicita(), rel)


def _procFundal(functie, *argumente):
	# driver files (/proc/msp, /proc/hisi), read from the main thread: via background thread
	# (Components/HdsProcFundal.py); without module (PC tests), directly.
	try:
		from Components import HdsProcFundal
	except Exception:
		return functie(*argumente)
	return HdsProcFundal.citeste(functie, *argumente)


def _citesteOcteti_direct(cale, maxim, deplasare=0):
	"""at most `maxim` bytes from `deplasare`, or None if it cannot be read (read-only, O_RDONLY)"""
	try:
		with open(cale, "rb") as f:
			if deplasare:
				f.seek(deplasare)
			return f.read(maxim)
	except (IOError, OSError, ValueError):
		return None


def _citesteOcteti(cale, maxim, deplasare=0):
	"""Like _readBytes_direct; reads driver files (/proc/msp, /proc/hisi) on the background thread."""
	return _procFundal(_citesteOcteti_direct, cale, maxim, deplasare)


def _citesteText(cale, maxim=MARIME_MAXIMA_TEXT):
	date = _citesteOcteti(cale, maxim)
	if date is None:
		return None
	return date.decode("utf-8", "replace")


def _simplu(text, maxim=32):
	"""only letters, digits, _ . - (like tr -cd in the guard from enigma2.sh), at most `maxim`"""
	return re.sub(r"[^A-Za-z0-9_.-]", "", text or "")[:maxim]


def curat(text, maxim=80):
	"""text without control characters or weird signs, truncated; for screen, web, and status file"""
	return _CARACTERE_SIGURE.sub("", text or "")[:maxim].strip()


# ------------------------------------------------------------------ rules file and package marker

def cheiValori(text):
	"""{key: value} from "key=value" lines; skip empty lines and those with #; first occurrence wins"""
	rez = {}
	for rand in (text or "").splitlines():
		rand = rand.strip()
		if not rand or rand.startswith("#") or "=" not in rand:
			continue
		cheie, valoare = rand.split("=", 1)
		cheie = cheie.strip()
		if cheie and cheie not in rez:
			rez[cheie] = valoare.strip()
	return rez


def reguliValide(reguli, cu_sume=False):
	"""True if it has all keys, format, and our distribution (and sums, at packet mark)"""
	if not reguli:
		return False
	for cheie in CHEI_REGULI + (CHEI_SUME if cu_sume else ()):
		if not reguli.get(cheie):
			return False
	if reguli.get("format") != FORMAT or reguli.get("distro") != DISTRO:
		return False
	if CHEIE_FAMILIE in reguli and reguli[CHEIE_FAMILIE] not in FAMILII:
		return False
	# Boards SM1: GT Media and TV boxes HK1 BOX S905X3 (hk1box, AML1312A) and Mecool K5 (mecoolk5, MCK1312A), only from card/stick
	gtmedia = reguli.get("machinebuild") in MASINI_SM1
	if gtmedia != (reguli.get(CHEIE_FAMILIE) == "amlogic-sm1"):
		return False
	# XCONN X-CYBER (xcyber, AML1312A): GTX Combo board, its device tree also has compatible gtmedia,gtx-combo
	placa_sm1 = PLACA_SM1.get(reguli.get("machinebuild"), reguli.get("machinebuild"))
	if gtmedia and (reguli.get("model_id") != placa_sm1 or
			reguli.get("boxtype") != placa_sm1 or reguli.get("chip") != "sm1"):
		return False
	# CTV1912A: amlogic-gx TV boxes (X96 mini): the board of PLACA_GX in model_id= and boxtype=, chip gxl
	gx = reguli.get("machinebuild") in MASINI_GX
	if gx != (reguli.get(CHEIE_FAMILIE) == FAMILIE_GX):
		return False
	if gx and (reguli.get("model_id") != PLACA_GX[reguli["machinebuild"]] or
			reguli.get("boxtype") != PLACA_GX[reguli["machinebuild"]] or reguli.get("chip") != CIP_GX):
		return False
	# RBX2012A: rockchip TV boxes (HK1 RBOX R1): the board of PLACA_RK in model_id= and boxtype=, chip rk3318
	rk = reguli.get("machinebuild") in MASINI_RK
	if rk != (reguli.get(CHEIE_FAMILIE) == FAMILIE_RK):
		return False
	if rk and (reguli.get("model_id") != PLACA_RK[reguli["machinebuild"]] or
			reguli.get("boxtype") != PLACA_RK[reguli["machinebuild"]] or reguli.get("chip") != CIP_RK):
		return False
	if reguli.get(CHEIE_FAMILIE) == "hisilicon" and reguli.get("model_id") not in ("h8", "h8se"):
		return False
	if "model_id" in reguli and reguli["model_id"] not in MODELE_PLACI:
		return False
	if not ((broadcom(reguli) or reguli.get("familie") in ("amlogic-sm1", FAMILIE_GX, FAMILIE_RK)) and reguli.get("partitions") == "-") and partitiiDinReguli(reguli.get("partitions")) is None:
		return False
	if not reguli.get("kernel_kib", "").isdigit():
		return False
	for cheie, _implicit in CHEI_NUME_PARTITII:
		if reguli.get(cheie) and not re.match(r"^[A-Za-z0-9_]+$", reguli[cheie]):
			return False
	if CHEIE_STOCARE in reguli and reguli[CHEIE_STOCARE] != STOCARE_NAND:
		return False
	if cu_sume:
		for cheie in CHEI_SUME:
			if not _HEX64.match(reguli.get(cheie, "")):
				return False
	return True


def citesteReguli(radacina=None):
	"""Rules of the running image, or None if the file is missing (guard does not apply). An existing but
	unparseable file yields an empty dict: guard applies and nothing matches."""
	text = _citesteText(_cale(radacina, FISIER_REGULI))
	if text is None:
		return None
	reguli = cheiValori(text)
	return reguli if reguliValide(reguli) else {}


# X-CYBER AS A GUEST (XCB1712A, 17.12.2026). On the XCONN X-CYBER the HD Satelit image runs only as a guest, in a slot of
# the XC boot chain: one kernel shared by every image on the receiver (mmcblk0p9 on eMMC, partition 4 on a stick), the
# linuxrootfsN slots on XCDATA (mmcblk0p10; XC_OPENATV_USB on a stick), the STARTUP_N records on XCSTARTUP (XCBOOT on a
# stick), the recovery on XCORM. The kernel and the modules are those of slot 1. From here we NEVER write the shared
# kernel, the whole XCDATA, XCSTARTUP or the eMMC (Android): writing an image (from a stick, online, a restored backup),
# the board driver package from the menu and choosing the place in STARTUP stop when oaspeteXC() is True. Ordinary
# package updates stay. The signs, any one is enough, reads only, no blkid and no mounts:
#   - machinebuild=xcyber in etc/hdsatelit-model: in 0.8.1 the X-CYBER has no other boot chain of ours;
#   - an xc.* parameter in /proc/cmdline (xc.slotinit=1 and xc.emmc=1 of the shared XC kernel);
#   - the "xconn,x-cyber" compatible in /proc/device-tree/compatible;
#   - an XC label in /dev/disk/by-label (ETICHETE_XC);
#   - /run/xc-boot/xc/raw-kernel-v1 with "XC raw kernel v1" (the XC images put it there when they run).
# On GT Combo / GTX Combo with the GTX chain (GTX* labels, gtx.slotinit) and on every other model the answer is False.
ETICHETE_XC = ("XCSTARTUP", "XCDATA", "XCBOOT", "XC_OPENATV_USB", "XCORM")
SEMN_XC = "run/xc-boot/xc/raw-kernel-v1"
TEXT_SEMN_XC = "XC raw kernel v1"


def oaspeteXC(radacina=None):
	"""True when image runs as guest in X-CYBER XC boot chain (see above); False otherwise. Does not
	raise exceptions: a failed read is not a sign."""
	try:
		reguli = cheiValori((_citesteOcteti_direct(_cale(radacina, FISIER_REGULI), 16384) or b"").decode("utf-8", "replace"))
		if reguli.get("machinebuild") == "xcyber":
			return True
		# UNR1712F (17.12.2026): the other signs count only on the Amlogic SM1 boards. An XC stick plugged into another
		# receiver (an SF8008, a Vu+) is not its boot chain and must not stop its image writes. A rules file of a known
		# model outside the amlogic-sm1 family answers False; without a rules file every sign still counts.
		if reguli.get("machinebuild") and reguli.get(CHEIE_FAMILIE) != "amlogic-sm1":
			return False
		cmd = (_citesteOcteti_direct(_cale(radacina, "proc/cmdline"), 16384) or b"").decode("ascii", "replace")
		if any(c.startswith("xc.") for c in cmd.split()):
			return True
		dt = _citesteOcteti_direct(_cale(radacina, "proc/device-tree/compatible"), 4096) or b""
		if b"xconn,x-cyber" in dt.split(b"\0"):
			return True
		for eticheta in ETICHETE_XC:
			if os.path.lexists(_cale(radacina, "dev/disk/by-label/" + eticheta)):
				return True
		semn = (_citesteOcteti_direct(_cale(radacina, SEMN_XC), 64) or b"").decode("ascii", "replace")
		return semn.strip() == TEXT_SEMN_XC
	except Exception as eroare:
		print("[HdsPazaModel] oaspeteXC: %r" % (eroare,))
		return False


def textOaspeteXC():
	return _("Pe X-CYBER, HD Satelit rulează într-un slot al meniului de pornire XC. Nucleul și celelalte sloturi "
		"sunt comune tuturor imaginilor de pe receptor, deci de aici nu scriem nimic peste ele. Imaginea nouă se pune într-un "
		"slot liber, din instalatorul XC. Nu s-a scris nimic.")


def versiuneAcum(radacina=None):
	"""Version currently running, "0.6.1", from etc/image-version (HdsJurnalVersiuni: build_curent and
	versiune_din_build); "" when the file is missing, has another format or HdsJurnalVersiuni cannot be loaded
	(the single copy of this file from the preparation scripts). Rules only state the image written on the receiver,
	which does not change via package update."""
	J = None
	try:
		from Components import HdsJurnalVersiuni as J
	except Exception:
		try:
			import importlib.util
			cale = os.path.join(os.path.dirname(os.path.abspath(__file__)), "HdsJurnalVersiuni.py")
			if os.path.exists(cale):
				spec = importlib.util.spec_from_file_location("HdsJurnalVersiuni_paza", cale)
				J = importlib.util.module_from_spec(spec)
				spec.loader.exec_module(J)
		except Exception:
			J = None
	if J is None:
		return ""
	try:
		return J.versiune_din_build(J.build_curent(_cale(radacina, FISIER_VERSIUNE))) or ""
	except Exception:
		return ""


def versiuni(reguli, radacina=None):
	"""(current version, flashed image) for texts: current version from etc/image-version, otherwise the one from
	rules; flashed image (version= from rules) only when different from current, otherwise empty string"""
	baza = (reguli or {}).get("version") or ""
	acum = versiuneAcum(radacina) or baza
	return acum, (baza if baza and baza != acum else "")


# ------------------------------------------------------------------ partitions

def _kib(marime):
	"""'32M' -> 32768, '1024K' -> 1024, '1G' -> 1048576, '512' (bytes) -> 0.5 rounded down; '-' or garbage -> None"""
	m = re.match(r"^(\d+)([KkMmGg]?)$", marime or "")
	if not m:
		return None
	n = int(m.group(1))
	unitate = m.group(2).upper()
	if unitate == "K":
		return n
	if unitate == "M":
		return n * 1024
	if unitate == "G":
		return n * 1024 * 1024
	return n // 1024


def numePartitii(reguli):
	"""(kernel partition name, system partition name) in blkdevparts, according to rules: kernel_name= and
	rootfs_name=, otherwise "kernel" and "rootfs" (and when the value is corrupted: then reguliValide rejects them anyway)"""
	rez = []
	for cheie, implicit in CHEI_NUME_PARTITII:
		v = (reguli or {}).get(cheie) or ""
		rez.append(v if re.match(r"^[A-Za-z0-9_]+$", v) else implicit)
	return tuple(rez)


def partitiiDinReguli(text):
	"""'boot:1M,...,kernel:32M,rootfs' -> [('boot', 1024), ..., ('kernel', 32768), ('rootfs', None)]; None if
	corrupted (no spaces, as in enigma2.sh guard)"""
	rez = []
	for bucata in (text or "").split(","):
		if ":" in bucata:
			nume, marime = bucata.split(":", 1)
			kib = _kib(marime)
			if kib is None:
				return None
		else:
			nume, kib = bucata, None
		if not re.match(r"^[A-Za-z0-9_]+$", nume):
			return None
		rez.append((nume, kib))
	return rez or None


def blkdevpartsBrut(cmdline, disc="mmcblk0"):
	"""Part for `disc` from the first blkdevparts= word from /proc/cmdline, as text ("1M(boot),..."), or "" """
	for cuvant in (cmdline or "").split(" "):
		cuvant = cuvant.strip("\n")
		if not cuvant.startswith("blkdevparts="):
			continue
		for parte in cuvant[len("blkdevparts="):].split(";"):
			if parte.startswith(disc + ":"):
				return parte[len(disc) + 1:]
		return ""
	return ""


def partitiiDinText(brut):
	"""'1M(boot),...,-(others)' -> [(name, kib or None for "-")]; None if missing or an entry is corrupted"""
	if not brut or re.search(r"[^A-Za-z0-9_@(),.-]", brut):
		return None
	rez = []
	for bucata in brut.split(","):
		m = re.match(r"^([0-9]+[KkMmGg]?|-)(?:@[0-9]+[KkMmGg]?)?\(([A-Za-z0-9_]+)\)(ro)?$", bucata)
		if not m:
			return None
		rez.append((m.group(2), None if m.group(1) == "-" else _kib(m.group(1))))
	return rez or None


def partitiiDinCmdline(cmdline, disc="mmcblk0"):
	"""blkdevparts for `disc` from /proc/cmdline -> [(name, kib or None)], or None"""
	return partitiiDinText(blkdevpartsBrut(cmdline, disc))


def _indexDeviceinfo(brut):
	"""Index (from 1) of the first entry containing "(deviceinfo)" in the blkdevparts text, or None"""
	if not brut or re.search(r"[^A-Za-z0-9_@(),.-]", brut):
		return None
	for i, bucata in enumerate(brut.split(","), 1):
		if "(deviceinfo)" in bucata:
			return i
	return None


def textPartitii(lista):
	"""[(name, kib)] -> 'boot:1M,...,rootfs:7200M,others:-' (for screen, web, and status file)"""
	if not lista:
		return ""
	bucati = []
	for nume, kib in lista:
		if kib is None:
			bucati.append("%s:-" % nume)
		elif kib % 1024 == 0:
			bucati.append("%s:%dM" % (nume, kib // 1024))
		else:
			bucati.append("%s:%dK" % (nume, kib))
	return ",".join(bucati)


def _marimiProcPartitions(text):
	"""{name: kib} from /proc/partitions"""
	rez = {}
	for rand in (text or "").splitlines():
		c = rand.split()
		if len(c) == 4 and c[2].isdigit():
			rez[c[3]] = int(c[2])
	return rez


def _campuriAntet(date):
	"""HW= and MAGICNUM= only from deviceinfo header (the rest, with MAC address, is not kept)"""
	rez = {}
	if not date:
		return rez
	for bucata in re.split(b"[\0\r\n]", date):
		for cheie in (b"HW", b"MAGICNUM"):
			if bucata.startswith(cheie + b"=") and cheie.decode() not in rez:
				valoare = bucata[len(cheie) + 1:]
				m = re.match(b"^[A-Za-z0-9_.-]{1,32}", valoare)
				rez[cheie.decode()] = m.group(0).decode("ascii") if m else ""
	return rez


def _eticheta(date):
	"""'BOX_TYPE:u57 UPD_PATH:/amiko/viper4kv20' from deviceinfo label area, or ''"""
	if not date:
		return ""
	i = date.find(b"BOX_TYPE:")
	if i < 0:
		return ""
	bucata = re.split(b"[\0\r\n]", date[i:])[0]
	return curat(bucata.decode("ascii", "replace"), 120)


def _faraGhilimele(text):
	return (text or "").replace("'", "").replace('"', "")


def tipDinEticheta(eticheta):
	"""BOX_TYPE from label, without quotes ('' if missing); same rule as in enigma2.sh guard"""
	m = re.search(r"BOX_TYPE:([^ ]*)", eticheta or "")
	return _faraGhilimele(m.group(1)) if m else ""


def caleDinEticheta(eticheta):
	"""UPD_PATH from label, without quotes ('' if missing)"""
	m = re.search(r"UPD_PATH:([^ ]*)", eticheta or "")
	return _faraGhilimele(m.group(1)) if m else ""


# ------------------------------------------------------------------ receiver fingerprint

def amprentaDinTexte(msp_sys=None, boxtype=None, cmdline=None, partitions=None, antet=None, eticheta=None,
		board_revision=None, compatibil=None, nim_sockets=None, nume_partitii=("kernel", "rootfs"), tip=None,
		chipset=None, familie=None, vumodel=None, kernel_part=None, model_placa=None, gbmodel=None):
	"""Fingerprint from what was read (None = unread). `antet`: first 4 KiB of the deviceinfo partition, as
	bytes (only HW= and MAGICNUM= are kept); `eticheta`: those 256 bytes from 0x3F6000 of the same
	partition; `compatibil`: device tree (bolt/board, model and compatible, each at most 128 bytes, separated by the
	0 byte), as bytes. `model_placa`, `gbmodel`, `vumodel`: /proc/stb/info/model, gbmodel, vumodel (at most 64
	bytes); together with DT and `boxtype` they give model_id (modeleDinTexte). Used by fingerprint() and PC scripts
	that receive the texts via ssh (upload-to-stick). Keys: chip, boxtype, partitions (text), partitii_lista,
	kernel_part, kernel_kib, rootfs_part, rootfs_kib, hw, magicnum, label, board_revision, dt, model_id, tuners,
	marimi_partitii (all sizes from /proc/partitions, for locNucleu). `nume_partitii`: kernel and system names for kernel_part and
	rootfs_part (numePartitii(rules); default "kernel" and "rootfs"). `tip` and `chipset`: /proc/stb/info/type
	and /proc/stb/info/chipset; they and the keys from informatiiPornire are only informative."""
	a = {}
	a["cip"] = ""
	for rand in (msp_sys or "").split("\n"):
		m = re.match(r"^[ \t\r\f\v]*CHIP_VERSION[ \t\r\f\v]*:[ \t\r\f\v]*([^ \t\r\f\v]*)", rand)
		if m:
			a["cip"] = _simplu(m.group(1))
			break
	a["boxtype"] = _simplu((boxtype or "").split("\n")[0])
	a["board_revision"] = _simplu((board_revision or "").split("\n")[0])
	brut = blkdevpartsBrut(cmdline)
	lista = partitiiDinText(brut)
	a["partitii_lista"] = lista or []
	a["partitii"] = textPartitii(lista)
	marimi = _marimiProcPartitions(partitions)
	a["marimi_partitii"] = marimi
	a["kernel_part"], a["kernel_kib"], a["rootfs_part"], a["rootfs_kib"] = _loc(lista, marimi, nume_partitii)
	# multiboot: kernel of the booted location (kernel= from /proc/cmdline) is shown; verdict remains on the table (_loc)
	a["kernel_pornit"], a["rootsubdir"] = nucleuPornit(cmdline)
	a["emmc_kib"] = marimi.get("mmcblk0", "")
	campuri = _campuriAntet(antet) if _indexDeviceinfo(brut) is not None else {}
	a["hw"] = campuri.get("HW", "")
	a["magicnum"] = campuri.get("MAGICNUM", "")
	a["eticheta"] = _eticheta(eticheta) if _indexDeviceinfo(brut) is not None else ""
	a["dt"] = curat(",".join(x.decode("ascii", "replace") for x in (compatibil or b"").split(b"\0") if x), 80)
	a["model_id"] = modeleDinTexte(compatibil, model_placa, gbmodel, vumodel, boxtype)
	tunere = []
	for rand in (nim_sockets or "").splitlines():
		rand = rand.strip()
		if rand.startswith("Name:"):
			tunere.append(curat(rand[5:], 40))
	a["tunere"] = tunere[:8]
	if familie == FAMILIE_BROADCOM:
		# Broadcom (CHEIE_FAMILIE): `vumodel` = /proc/stb/info/vumodel, `kernel_part` = kernel_part= from rules
		c = _cuvinteCmdline(cmdline)
		a["cip"] = _simplu((chipset or "").split("\n")[0])
		# board type: boxtype, otherwise vumodel (Vu+), otherwise model (Dreambox DM900/DM920, MDM: Dream drivers give
		# only /proc/stb/info/model), as guard from enigma2.sh; only on eMMC (here): amprentaNandDinTexte does not take model
		a["boxtype"] = (a["boxtype"] or _simplu((vumodel or "").split("\n")[0])
			or _simplu((model_placa or "").split("\n")[0]))
		a["partitii_lista"] = []
		a["partitii"] = ""
		rp = _partitieDinCmdline(c.get("root"))
		kp = _partitieDinCmdline(c.get("kernel"))
		if not kp and kernel_part and kernel_part in marimi:
			kp = kernel_part
		a["kernel_part"], a["kernel_kib"] = kp, (marimi.get(kp, "") if kp else "")
		a["rootfs_part"], a["rootfs_kib"] = rp, (marimi.get(rp, "") if rp else "")
		a["hw"] = a["magicnum"] = a["eticheta"] = ""
	a.update(informatiiPornire(msp_sys, cmdline, tip, chipset))
	# Sanitising a value for display must not turn a malformed name into a valid identity.
	identity = [word.split("=", 1) for word in (cmdline or "").split() if word.startswith(("MODEL=", "OEM=", "MACHINEBUILD="))]
	if len(dict(identity)) != len(identity) or any(not v or v != _simplu(v) for k, v in identity):
		a["pornire_ambigua"] = True
	a.update(slotDinCmdline(cmdline, marimi))
	return a


def _partitieDinCmdline(valoare):
	"""'mmcblk0p4' from '/dev/mmcblk0p4' (root= or kernel= from /proc/cmdline); "" for anything else"""
	m = re.match(r"^/dev/(mmcblk[0-9]+p[0-9]+)$", valoare or "")
	return m.group(1) if m else ""


def _cuvinteCmdline(cmdline):
	"""{key: value} from key=value words of /proc/cmdline; first occurrence wins"""
	rez = {}
	for cuvant in (cmdline or "").split():
		cheie, egal, valoare = cuvant.partition("=")
		if egal and cheie and cheie not in rez:
			rez[cheie] = valoare
	return rez


def _valoareSlot(c, cheie):
	"""Value of kernel=, root= or rootsubdir= from /proc/cmdline words (_cmdlineWords); "" when missing, has
	other characters, or exceeds 160 (same in enigma2.sh guard)"""
	text = c.get(cheie, "")
	if len(text) > 160 or not re.match(r"^[A-Za-z0-9_./:=+-]+$", text):
		return ""
	return text


def pornireMultiboot(reguli, cmdline):
	"""True when /proc/cmdline shows boot from a multiboot slot, not from the base slot of the rules: kernel= other
	than /dev/<kernel_part>, root= missing or other than /dev/<rootfs_part> (USB, UUID=, other disk, other
	partition), rootsubdir= other than linuxrootfs1. False without read cmdline, on NAND (the /proc/mtd table is
	the receiver's) and with corrupted rules: then partitions remain the proof. Same rule in enigma2.sh guard."""
	if not (cmdline or "").split() or not reguliValide(reguli) or nand(reguli):
		return False
	c = _cuvinteCmdline(cmdline)
	kernel, root, subdosar = _valoareSlot(c, "kernel"), _valoareSlot(c, "root"), _valoareSlot(c, "rootsubdir")
	return bool((kernel and kernel != "/dev/" + reguli["kernel_part"]) or root != "/dev/" + reguli["rootfs_part"] or
		(subdosar and subdosar != SUBDOSAR_BAZA))


def slotDinCmdline(cmdline, marimi=None):
	"""Booted slot, for diagnostic only. Does not assume the slot from rules."""
	c = _cuvinteCmdline(cmdline)
	marimi = marimi or {}
	def cale(cheie):
		return _valoareSlot(c, cheie)
	def partitie(text):
		m = re.match(r"^/dev/(mmcblk[0-9]+p[0-9]+|sd[a-z]+[0-9]+|nvme[0-9]+n[0-9]+p[0-9]+)$", text)
		return m.group(1) if m else ""
	kernel, root = cale("kernel"), cale("root")
	kp, rp = partitie(kernel), partitie(root)
	_, rsd = nucleuPornit(cmdline)
	lizibil = bool(kp in marimi and rp in marimi)
	nota = ("Boot partitions read from the running slot; they do not identify the receiver." if lizibil else
		"The boot slot could not be read; partitions do not block startup.")
	text = textKernel(kp or kernel, marimi.get(kp, ""), rp or root)
	if not text and root:
		text = "?, %s" % (rp or root)
	if rsd:
		text += " (%s)" % rsd
	return {"slot_kernel": kernel, "slot_root": root, "slot_lizibil": lizibil,
		"slot_nota": nota, "slot_text": text, "rootsubdir": rsd}


def informatiiPornire(msp_sys=None, cmdline=None, tip=None, chipset=None):
	"""Values only informative, for the diagnostic screen and web page (not included in matching, nor in the guard's
	status file): pornire_masina, pornire_oem, pornire_model (MACHINEBUILD=, OEM=, MODEL= from /proc/cmdline, given
	by the receiver bootloader from its bootargs partition), ram (mem=), tip_tunere (/proc/stb/info/type), chipset
	(/proc/stb/info/chipset), versiune_drivere (line SDK_VERSION from /proc/msp/sys). "" = unread or missing."""
	c = _cuvinteCmdline(cmdline)
	vd = re.search(r"SDK_VERSION[ \t]*:[ \t]*\[?([A-Za-z0-9_.-]+)", msp_sys or "")
	return {"pornire_masina": _simplu(c.get("MACHINEBUILD")), "pornire_oem": _simplu(c.get("OEM")),
		"pornire_model": _simplu(c.get("MODEL")), "ram": _simplu(c.get("mem"), 16),
		"tip_tunere": _simplu((tip or "").split("\n")[0], 16), "chipset": _simplu((chipset or "").split("\n")[0]),
		"versiune_drivere": _simplu(vd.group(1), 64) if vd else ""}


def marcaRecuperare(a, reguli=None):
	"""Recovery advice only. A shared build machine does not identify the bootloader."""
	reguli = reguli or {}
	oem = (a.get("pornire_oem") or "").lower()
	if oem:
		return oem if oem in ("octagon", "uclan", "amiko") else ""
	if a.get("eticheta"):
		return "amiko" if numeDinEticheta(a) else ""
	model = reguli.get("machinebuild") or reguli.get("machine")
	if model in MASINI_OCTAGON:
		return "octagon"
	if model == MASINA_UCLAN:
		return "uclan"
	if model in ("viper4kv20", "viper4kv30", "viper4kv40"):
		return "amiko"
	return ""


def octagon(a, reguli=None):
	"""True when receiver seems to be an Octagon (recovery from its boot menu): OEM=octagon stated by receiver
	bootloader; without OEM=, rules of an Octagon machine and no label (label is left only by Dinobot and
	Amiko images). For recovery text only."""
	a = a or {}
	return marcaRecuperare(a, reguli) == "octagon"


def uclan(a, reguli=None):
	"""True when receiver seems to be a Uclan: OEM=uclan stated by receiver bootloader; without OEM=, rules of Ustym machine
	and no label, like octagon(). For recovery text only."""
	a = a or {}
	return marcaRecuperare(a, reguli) == "uclan"


def mesajFaraScriere():
	return _("Ca să nu strice receptorul, software-ul nu scrie nimic în memoria lui și nu pornește mai departe.")


def recuperareGenerica():
	return _("Urmează instrucțiunile producătorului pentru recuperarea receptorului.")


def driverLipsa(a):
	"""True when board type from driver could not be read, but processor does: board driver (on HiSilicon hi-dvb.ko,
	which creates /proc/stb) did not load. Not a sign of another receiver."""
	a = a or {}
	return not a.get("boxtype") and bool(a.get("cip"))


def _loc(lista, marimi, nume_partitii, nand=False):
	"""(kernel_part, kernel_kib, rootfs_part, rootfs_kib) by partition names; "" for what is not found. On NAND
	partitions are named mtd0, mtd1 ... (from 0), on eMMC mmcblk0p1, mmcblk0p2 ... (from 1)."""
	nume = [n for n, _k in (lista or [])]
	kn, rn = nume_partitii
	if nand:
		kp = ("mtd%d" % nume.index(kn)) if kn in nume else ""
		rp = ("mtd%d" % nume.index(rn)) if rn in nume else ""
	else:
		kp = ("mmcblk0p%d" % (nume.index(kn) + 1)) if kn in nume else ""
		rp = ("mmcblk0p%d" % (nume.index(rn) + 1)) if rn in nume else ""
	return kp, (marimi.get(kp, "") if kp else ""), rp, (marimi.get(rp, "") if rp else "")


def nand(reguli):
	"""True for rules of a receiver with NAND memory (storage=nand; Vu+ Solo SE, since 0.7.0)"""
	return (reguli or {}).get(CHEIE_STOCARE) == STOCARE_NAND


def partitiiDinMtd(text):
	"""/proc/mtd -> [(name, kib)] in order mtd0, mtd1 ...; names cleaned as in enigma2.sh guard (any sign other
	than letters, digits, and _ becomes _: "rootfs(redundant)" -> rootfs_redundant_); None if unreadable"""
	rez = []
	for rand in (text or "").splitlines():
		m = re.match(r'^mtd([0-9]+):\s+([0-9a-fA-F]+)\s+[0-9a-fA-F]+\s+"([^"]*)"', rand)
		if m:
			rez.append((re.sub(r"[^A-Za-z0-9_]", "_", m.group(3)), int(m.group(2), 16) // 1024))
	return rez or None


def amprentaNandDinTexte(chipset=None, vumodel=None, boxtype=None, mtd=None, nim_sockets=None,
		nume_partitii=("kernel", "rootfs"), tip=None, compatibil=None, cmdline=None, partitions=None, model_placa=None,
		gbmodel=None):
	"""Fingerprint of a receiver with NAND (storage=nand): chip from /proc/stb/info/chipset, board type
	from /proc/stb/info/vumodel (otherwise /proc/stb/info/boxtype), partitions from /proc/mtd.. Same keys
	as amprentaDinTexte, with model_id from the same sources; hw, label and emmc_kib remain empty (board has no
	factory header, no label, no eMMC)."""
	a = {}
	a["cip"] = _simplu((chipset or "").split("\n")[0])
	bt = _simplu((vumodel or "").split("\n")[0])
	a["boxtype"] = bt or _simplu((boxtype or "").split("\n")[0])
	a["board_revision"] = ""
	lista = partitiiDinMtd(mtd)
	a["partitii_lista"] = lista or []
	a["partitii"] = textPartitii(lista)
	marimi = dict(("mtd%d" % i, kib) for i, (_n, kib) in enumerate(lista or []))
	a["marimi_partitii"] = marimi
	a["nand"] = True
	a["kernel_part"], a["kernel_kib"], a["rootfs_part"], a["rootfs_kib"] = _loc(lista, marimi, nume_partitii, nand=True)
	a["emmc_kib"] = ""
	a["hw"] = ""
	a["magicnum"] = ""
	a["eticheta"] = ""
	a["dt"] = curat(",".join(x.decode("ascii", "replace") for x in (compatibil or b"").split(b"\0") if x), 80)
	a["model_id"] = modeleDinTexte(compatibil, model_placa, gbmodel, vumodel, boxtype)
	tunere = []
	for rand in (nim_sockets or "").splitlines():
		rand = rand.strip()
		if rand.startswith("Name:"):
			tunere.append(curat(rand[5:], 40))
	a["tunere"] = tunere[:8]
	a.update(informatiiPornire(None, cmdline, tip, chipset))
	a.update(slotDinCmdline(cmdline, _marimiProcPartitions(partitions)))
	return a


def _cipFaraBcm(text):
	"""'BCM7241' / 'bcm7241' / '7241' -> '7241' (on Broadcom and NAND the chip is compared without "bcm" prefix, as in
	enigma2.sh; Vu+ driver writes the chip without it, and its rules write it the same)"""
	t = (text or "").lower()
	return t[3:] if t.startswith("bcm") else t


def locNucleu(reguli, a):
	"""(kernel_part, kernel_kib, rootfs_part, rootfs_kib) of the `a` fingerprint by partition names from `reguli`; a
	fingerprint without sizes (from elsewhere than amprentaDinTexte) gives its values."""
	marimi = a.get("marimi_partitii")
	if isinstance(marimi, dict) and (a.get("nand") or nand(reguli)):
		# NAND (and Broadcom with NAND, Vu+ Solo SE): location by partition names from /proc/mtd (mtd0, mtd1 ...)
		return _loc(a.get("partitii_lista"), marimi, numePartitii(reguli), nand=True)
	if not isinstance(marimi, dict) or broadcom(reguli):
		# Broadcom on eMMC: location comes from /proc/cmdline and rules (amprentaDinTexte), not from partition names
		return (a.get("kernel_part") or "", a.get("kernel_kib", ""), a.get("rootfs_part") or "",
			a.get("rootfs_kib", ""))
	return _loc(a.get("partitii_lista"), marimi, numePartitii(reguli))


def amprenta(radacina=None, reguli=None):
	"""What the receiver says about itself now (amprentaDinTexte with files under `radacina`). Values that cannot be
	read are "" (decisive keys) or missing. The deviceinfo partition is taken according to its place in blkdevparts.
	`reguli`: kernel and system partition names (numePartitii); without them "kernel" and "rootfs". Family (broadcom()) and
	kernel_part= for Broadcom come from `reguli` or, without them, from the running image's rules; same for NAND memory
	(nand(): storage=nand, Vu+ Solo SE), with fingerprint from amprentaNandDinTexte."""
	fam = reguli if reguli is not None else citesteReguli(radacina)
	cmdline = _citesteText(_cale(radacina, "proc/cmdline"), 4096)
	dt = b"\0".join(_citesteOcteti(_cale(radacina, "proc/device-tree/" + nume), 128) or b""
		for nume in ("bolt/board", "model", "compatible"))
	# board model from driver nodes (model_id; same files and lengths as in enigma2.sh guard)
	model_placa = _citesteText(_cale(radacina, "proc/stb/info/model"), 64)
	gbmodel = _citesteText(_cale(radacina, "proc/stb/info/gbmodel"), 64)
	vumodel = _citesteText(_cale(radacina, "proc/stb/info/vumodel"), 64)
	if nand(fam):
		a = amprentaNandDinTexte(
			chipset=_citesteText(_cale(radacina, "proc/stb/info/chipset"), 64),
			vumodel=vumodel,
			boxtype=_citesteText(_cale(radacina, "proc/stb/info/boxtype"), 4096),
			mtd=_citesteText(_cale(radacina, "proc/mtd"), 8192),
			nim_sockets=_citesteText(_cale(radacina, "proc/bus/nim_sockets"), 8192),
			nume_partitii=numePartitii(fam),
			tip=_citesteText(_cale(radacina, "proc/stb/info/type"), 64), compatibil=dt, cmdline=cmdline,
			partitions=_citesteText(_cale(radacina, "proc/partitions"), 65536), model_placa=model_placa,
			gbmodel=gbmodel)
		if broadcom(fam) and fam.get("machinebuild", "").startswith(("dm", "dream")) and model_placa and \
				(a["boxtype"] in ("", "ultimo") or a["boxtype"].startswith(("dm", "dream"))):
			a["boxtype"] = _simplu(model_placa.split("\n")[0]) or a["boxtype"]
		# H8 native model nodes are measured; the display boxtype uses a different spelling.
		if (model_placa or "").strip() in ("h8", "h8se") and a["boxtype"] not in TIPURI_CUNOSCUTE:
			a["boxtype"] = model_placa.strip()
		return a
	if (fam or {}).get("familie") == "amlogic-sm1":
		a = amprentaDinTexte(compatibil=dt, cmdline=cmdline,
			partitions=_citesteText(_cale(radacina, "proc/partitions"), 65536),
			nim_sockets=_citesteText(_cale(radacina, "proc/bus/nim_sockets"), 8192))
		text_dt = dt.decode("ascii", "replace").lower()
		# TWF1712A: the STARNET Twin 4000 tree keeps the GT Combo compatible (our kernel drivers need it); the STARNET
		# model name is the more exact board, so it wins over the generic GT Combo name.
		if "twin4000" in a["model_id"].split(","):
			a["model_id"] = "twin4000"
		a["boxtype"] = a["model_id"] if a["model_id"] in PLACI_SM1 else ""
		# The SM1 BSP DTS declares the generic G12A family; the exact board model restricts it.
		a["cip"] = "sm1" if a["boxtype"] and "amlogic,g12a" in text_dt.replace("amlogic, g12a", "amlogic,g12a") else ""
		a["multiboot"] = True
		return a
	if (fam or {}).get("familie") == FAMILIE_GX:
		# CTV1912A: amlogic-gx box on the mainline kernel: board and chip from the device tree only (placaGx)
		a = amprentaDinTexte(compatibil=dt, cmdline=cmdline,
			partitions=_citesteText(_cale(radacina, "proc/partitions"), 65536),
			nim_sockets=_citesteText(_cale(radacina, "proc/bus/nim_sockets"), 8192))
		a["model_id"], a["cip"] = placaGx(dt.decode("ascii", "replace").lower())
		a["boxtype"] = a["model_id"]
		a["multiboot"] = True
		return a
	if (fam or {}).get("familie") == FAMILIE_RK:
		# RBX2012A: rockchip box on our mainline kernel: board and chip from the device tree only (placaRk)
		a = amprentaDinTexte(compatibil=dt, cmdline=cmdline,
			partitions=_citesteText(_cale(radacina, "proc/partitions"), 65536),
			nim_sockets=_citesteText(_cale(radacina, "proc/bus/nim_sockets"), 8192))
		a["model_id"], a["cip"] = placaRk(dt.decode("ascii", "replace").lower())
		a["boxtype"] = a["model_id"]
		a["multiboot"] = False
		return a
	antet = eticheta = None
	di = _indexDeviceinfo(blkdevpartsBrut(cmdline))
	if di is not None:
		dispozitiv = _cale(radacina, "dev/mmcblk0p%d" % di)
		antet = _citesteOcteti(dispozitiv, OCTETI_ANTET)
		eticheta = _citesteOcteti(dispozitiv, OCTETI_ETICHETA, DEPLASARE_ETICHETA)
	a = amprentaDinTexte(
		msp_sys=_citesteText(_cale(radacina, "proc/msp/sys")),
		boxtype=_citesteText(_cale(radacina, "proc/stb/info/boxtype"), 4096),
		cmdline=cmdline,
		partitions=_citesteText(_cale(radacina, "proc/partitions"), 65536),
		antet=antet,
		eticheta=eticheta,
		board_revision=_citesteText(_cale(radacina, "proc/stb/info/board_revision"), 64),
		compatibil=dt,
		nim_sockets=_citesteText(_cale(radacina, "proc/bus/nim_sockets"), 8192),
		nume_partitii=numePartitii(reguli),
		tip=_citesteText(_cale(radacina, "proc/stb/info/type"), 64),
		chipset=_citesteText(_cale(radacina, "proc/stb/info/chipset"), 64),
		familie=FAMILIE_BROADCOM if broadcom(fam) else None,
		vumodel=vumodel,
		model_placa=model_placa,
		gbmodel=gbmodel,
		kernel_part=(fam or {}).get("kernel_part") if broadcom(fam) else None)
	# A registered GX1133 (the tuner of Spider X 4K) is evidence of the board also when nim_sockets is not written yet.
	if tunerSpiderX(radacina) and not numeTunerSpiderX(a["tunere"]):
		a["tunere"].insert(0, "GX1133")
	# Dream's native node takes precedence over compatibility nodes such as vumodel=ultimo.
	if broadcom(fam) and (fam or {}).get("machinebuild", "").startswith(("dm", "dream")) and model_placa and \
			(a["boxtype"] in ("", "ultimo") or a["boxtype"].startswith(("dm", "dream"))):
		a["boxtype"] = _simplu(model_placa.split("\n")[0]) or a["boxtype"]
	if (model_placa or "").strip() in ("h8", "h8se") and a["boxtype"] not in TIPURI_CUNOSCUTE:
		a["boxtype"] = model_placa.strip()
	# startup from a multiboot slot (pornireMultiboot): partitions describe the slot, not the receiver
	a["multiboot"] = pornireMultiboot(fam, cmdline)
	if (fam or {}).get("machinebuild") == "gbquad4kpro":
		try:
			from Tools.BlockDevices import runtimePartitionLayout
		except ImportError:
			a["gpt_runtime"] = {"error": "partition-helper-unavailable"}
		else:
			a["gpt_runtime"] = runtimePartitionLayout(radacina, fam, cmdline or "")
	return a


def amprentaDinStare(st, baza=None):
	"""Fingerprint written by the guard in the status file, over `baza` (current fingerprint): each key written by the
	guard (chip, hw, boxtype, model_id, partitions, kernel, label) takes the value from startup; a missing key from the file
	remains the current one. For the verdict lines at startup."""
	a = dict(baza or {})
	st = st or {}
	for cheie in ("cip", "hw", "boxtype", "model_id"):
		if cheie in st:
			# the guard can also write a name from alta_placa= that is not in MODELE_CUNOSCUTE
			a[cheie] = (modeleDinTexte(st.get(cheie)) if cheie == "model_id" else "") or _simplu(st.get(cheie))
	if "partitii" in st:
		lista = partitiiDinText(st.get("partitii", ""))
		a["partitii"] = textPartitii(lista)
		a["partitii_lista"] = lista or []
	if "kernel" in st:
		a["kernel_text"] = curat(st.get("kernel", ""), 120)
	if "slot" in st:
		a["slot_lizibil"] = st["slot"] == "citit"
		a["slot_nota"] = ("Boot partitions read from the running slot; they do not identify the receiver."
			if a["slot_lizibil"] else "The boot slot could not be read; partitions do not block startup.")
	if "eticheta" in st:
		a["eticheta"] = curat(st.get("eticheta", ""), 120)
	if "emmc" in st:
		e = (st.get("emmc") or "").strip()
		a["emmc_kib"] = int(e) if e.isdigit() else ""
	return a


def treapta(reguli):
	"""2 for rules of an unconfirmed model ("confirmed=no"), otherwise 1 (and without rules). DECISION step
	(which key stops and which key only warns), same as enigma2.sh guard; "unconfirmed model" note relates to
	confirmed()."""
	return 2 if (reguli or {}).get(CHEIE_CONFIRMAT) == NECONFIRMAT else 1


def confirmat(reguli):
	"""True for a confirmed model: rules without "confirmed=no" or a model from MODELE_CONFIRMATE (V30,
	Ultimo4K). Decides only the texts: startup note and the screen and model guard page message."""
	reguli = reguli or {}
	return treapta(reguli) == 1 or reguli.get("machinebuild", "") in MODELE_CONFIRMATE


def tipuriPlaca(reguli):
	"""List from "boxtype=" ("u57" -> ["u57"], "u57,u571" -> ["u57", "u571"]); no spaces, no empty entries"""
	tipuri = [t.strip() for t in ((reguli or {}).get("boxtype") or "").split(",") if t.strip()]
	# Same model: native node and name read from boxtype in factory.
	for nativ, denumire in (("h8", "H8.2H"), ("h8se", "H8.2H.SE")):
		if nativ in tipuri or denumire in tipuri:
			tipuri.extend(t for t in (nativ, denumire) if t not in tipuri)
	return tipuri


def limiteEmmc(reguli):
	"""(min_kib, max_kib) for internal memory (None = no limit at that end), or None when not checked. From
	rules (emmc_min_kib=, emmc_max_kib=, digits only), otherwise EMMC_IMPLICIT by machinebuild."""
	reguli = reguli or {}
	mic, mare = reguli.get("emmc_min_kib", "").strip(), reguli.get("emmc_max_kib", "").strip()
	mic = int(mic) if mic.isdigit() else None
	mare = int(mare) if mare.isdigit() else None
	if mic is None and mare is None:
		return EMMC_IMPLICIT.get(reguli.get("machinebuild", ""))
	return mic, mare


def textEmmc(kib):
	"""'3748 MiB'; "" for an unread size"""
	if kib == "" or kib is None:
		return ""
	return "%d MiB" % (int(kib) // 1024)


def _emmcAfara(reguli, kib):
	"""None when size is within limits, not checked, or not listed; "large" / "small" otherwise"""
	lim = limiteEmmc(reguli)
	if lim is None or kib == "" or kib is None:
		return None
	mic, mare = lim
	if mare is not None and int(kib) > mare:
		return "mare"
	if mic is not None and int(kib) < mic:
		return "mica"
	return None


def _diferente(reguli, a):
	"""{key: (expected, found)} for each key that does not match, after first step rule; at "kernel"
	and "kernel_loc" (only kernel and system location, without size). Rules must be valid."""
	d = {}
	if reguli.get("familie") in ("amlogic-sm1", FAMILIE_GX, FAMILIE_RK):
		for cheie, asteptat, gasit in (("cip", reguli["chip"], a.get("cip", "")),
			("boxtype", reguli["boxtype"], a.get("boxtype", "")),
			("model_id", reguli.get("model_id", ""), a.get("model_id", ""))):
			if not gasit or gasit != asteptat:
				d[cheie] = (asteptat, gasit)
		return d
	cip = a.get("cip", "")
	if broadcom(reguli) and reguli["chip"] == FARA_CIP:
		# chip=- (MHD, AX HD51): on Broadcom boards whose driver does not provide a certain chip, the chip is not compared (like hw=-)
		cip_rau = False
	elif nand(reguli) or broadcom(reguli):
		cip_rau = not cip or _cipFaraBcm(cip) != _cipFaraBcm(reguli["chip"])
	else:
		cip_rau = not cip or cip.lower() != reguli["chip"].lower()
	if cip_rau:
		d["cip"] = (reguli["chip"], cip)
	# Broadcom (CHEIE_FAMILIE) and hw=- (board without factory header, NAND): board is not read, so it is not compared
	if not broadcom(reguli) and reguli["hw"] != FARA_ANTET and (not a.get("hw") or a.get("hw") != reguli["hw"]):
		d["hw"] = (reguli["hw"], a.get("hw", ""))
	# Broadcom on eMMC (partitions=-): table is not read; on NAND table comes from /proc/mtd and is compared
	if broadcom(reguli) and (not nand(reguli) or reguli["partitions"] == "-"):
		asteptat = []
	else:
		asteptat = partitiiDinReguli(reguli["partitions"])
	gasit = a.get("partitii_lista") or []
	bune = len(gasit) >= len(asteptat)
	if bune:
		for (n1, k1), (n2, k2) in zip(asteptat, gasit):
			if n1 != n2 or (k1 is not None and k1 != k2):
				bune = False
				break
	if not bune:
		d["partitii"] = (reguli["partitions"], a.get("partitii", ""))
	kp, kib, rp, rkib = locNucleu(reguli, a)
	loc_bun = kp == reguli["kernel_part"] and rp == reguli["rootfs_part"] and str(kib) != "" and rkib != ""
	if not loc_bun or str(kib) != reguli["kernel_kib"]:
		d["kernel"] = (asteptat_text(reguli, "kernel"), textKernel(kp, kib, rp))
	if not loc_bun:
		d["kernel_loc"] = d["kernel"]
	tipuri = tipuriPlaca(reguli)
	if not a.get("boxtype") or a.get("boxtype") not in tipuri:
		d["boxtype"] = (reguli["boxtype"], a.get("boxtype", ""))
	tip = tipDinEticheta(a.get("eticheta"))
	if reguli.get("machinebuild") == "spiderx4k":
		# Both driver and rewritable label may name a different image.
		d.pop("boxtype", None)
	elif tip and tip not in tipuri:
		d["eticheta"] = (reguli["boxtype"], tip)
	if _emmcAfara(reguli, a.get("emmc_kib", "")):
		d["emmc"] = (asteptat_text(reguli, "emmc"), textEmmc(a.get("emmc_kib", "")))
	if reguli.get("machinebuild") == "spiderx4k" and not numeTunerSpiderX(a.get("tunere")):
		d["model_id"] = ("GX1133", ", ".join(a.get("tunere") or []))
	elif modelDiferit(reguli, a):
		d["model_id"] = (modelCerut(reguli), altaPlaca(reguli, a) or a.get("model_id", ""))
	return d


def compara(reguli, a):
	"""[(key, expected, found)] for each decisive key that does not match; "" at found = unread.
	In second step only chip, board type, label, and kernel/system location decide."""
	if not reguliValide(reguli):
		return [(c, "", valoareGasita(a, c)) for c in CHEI_DE_BAZA]
	d = _diferente(reguli, a)
	if treapta(reguli) == 2:
		chei = [c for c in CHEI_AMPRENTA if c not in CHEI_AVERTISMENT or (c == "kernel" and "kernel_loc" in d)]
	else:
		chei = CHEI_AMPRENTA
	return [(c,) + d[c] for c in chei if c in d]


def avertismente(reguli, a):
	"""[(key, expected, found)] for what does not match, but stops nothing: only in second step, when
	kernel and system location are good (board, partition table, kernel size); otherwise []"""
	if not reguliValide(reguli) or treapta(reguli) != 2:
		return []
	d = _diferente(reguli, a)
	return [(c,) + d[c] for c in CHEI_AVERTISMENT if c in d and not (c == "kernel" and "kernel_loc" in d)]


def comparaPornire(reguli, a, dovezi=False):
	"""compare() for the startup verdict. At a multiboot startup (a["multiboot"], pornireMultiboot) partitions describe
	the started slot: when only they don't match, the receiver passes. If something else doesn't match (other
	receiver), the list remains whole, as before. On regular startup, partitions remain the proof."""
	nepotriviri = compara(reguli, a)
	# Only the actual startup opts into evidence filtering. Restore/install callers retain strict checks.
	if dovezi and reguliValide(reguli):
		nepotriviri = [n for n in nepotriviri if dovadaPornire(reguli, a, n[0])]
	if a.get("multiboot") and all(n[0] in CHEI_SLOT for n in nepotriviri):
		return []
	return nepotriviri


def dovadaPornire(reguli, a, cheie):
	"""True only for a known, read mismatch. Never use absence as board evidence."""
	if cheie == "model_id" and reguli.get("machinebuild") == "spiderx4k":
		return True
	if cheie == "cip":
		if reguli.get("familie") == "amlogic-sm1":
			return a.get("cip") == "sm1"
		if reguli.get("familie") == FAMILIE_GX:
			return a.get("cip") == CIP_GX
		if reguli.get("familie") == FAMILIE_RK:
			return a.get("cip") == CIP_RK
		return _cipFaraBcm(a.get("cip")) in CIPURI_CUNOSCUTE
	if cheie in ("boxtype", "eticheta"):
		tip = (a.get("boxtype") or "") if cheie == "boxtype" else tipDinEticheta(a.get("eticheta"))
		# Both model and mid in stb-core are build constants, not a hardware measurement.
		if reguli.get("machinebuild", "").startswith(("dm", "dream")) and tip.startswith("dm"):
			return False
		return tip in TIPURI_CUNOSCUTE
	if cheie == "hw":
		return a.get("hw") in PLACI_CUNOSCUTE
	if cheie == "partitii":
		# A truncated table is not a mismatch; compare only entries actually read.
		return any(n1 != n2 or (k1 is not None and k2 is not None and k1 != k2)
			for (n1, k1), (n2, k2) in zip(partitiiDinReguli(reguli["partitions"]), a.get("partitii_lista") or []))
	if cheie == "kernel":
		kp, kib, rp, rkib = locNucleu(reguli, a)
		# Each read position is independent evidence. Missing siblings cannot erase it.
		return bool((kp and kp != reguli["kernel_part"]) or (rp and rp != reguli["rootfs_part"]) or
			(treapta(reguli) == 1 and str(kib).isdigit() and str(kib) != reguli["kernel_kib"]))
	if cheie == "model_id":
		return bool(altaPlaca(reguli, a) or modeleDinTexte(a.get("model_id")))
	if cheie == "emmc":
		return str(a.get("emmc_kib", "")).isdigit()
	return False


def avertismentePornire(reguli, a):
	"""Keep every unproven startup difference visible on TV and web."""
	if not reguliValide(reguli):
		return []
	nep = compara(reguli, a)
	ignorate = {n[0] for n in nep if not dovadaPornire(reguli, a, n[0])}
	vechi = {n[0] for n in avertismente(reguli, a)}
	d = _diferente(reguli, a)
	return [(c,) + d[c] for c in CHEI_AMPRENTA if c in ignorate or c in vechi]


def nucleuPornit(cmdline):
	"""(booted kernel partition, e.g., "mmcblk0p15", rootsubdir) from kernel= and rootsubdir= from /proc/cmdline; "" when
	missing or weird."""
	kp, rsd = "", ""
	for cuvant in (cmdline or "").split():
		if cuvant.startswith("kernel=/dev/") and not kp:
			kp = cuvant[12:]
		elif cuvant.startswith("rootsubdir=") and not rsd:
			rsd = cuvant[11:]
	bun = lambda t: t if t and len(t) <= 32 and all(c.isalnum() or c == "_" for c in t) else ""
	return bun(kp), bun(rsd)


def textKernel(kernel_part, kernel_kib, rootfs_part):
	"""Keep either read position visible; an empty result means neither was read."""
	if not kernel_part and not rootfs_part:
		return ""
	return "%s %s KiB, %s" % (kernel_part or "?", kernel_kib if kernel_kib != "" else "?", rootfs_part or "-")


def valoareGasita(a, cheie):
	"""Value read for a decisive key, as text ("" = unread; at label, "" = no label)"""
	if cheie == "kernel":
		if "kernel_text" in a:
			return a["kernel_text"]
		# multiboot: booted slot, as provided by /proc/cmdline (like guard's kernel= line)
		if a.get("multiboot") and "slot_text" in a:
			return a["slot_text"]
		kpo = a.get("kernel_pornit") or ""
		if kpo and a.get("kernel_part") and kpo != a.get("kernel_part"):
			text = textKernel(kpo, (a.get("marimi_partitii") or {}).get(kpo, ""), a.get("rootfs_part") or "")
			return text + (" (%s)" % a["rootsubdir"] if a.get("rootsubdir") else "")
		return textKernel(a.get("kernel_part") or "", a.get("kernel_kib", ""), a.get("rootfs_part") or "")
	if cheie == "eticheta":
		return tipDinEticheta(a.get("eticheta"))
	if cheie == "emmc":
		return textEmmc(a.get("emmc_kib", ""))
	return a.get(cheie, "") or ""


def asteptat_text(reguli, cheie):
	"""Expected value of a decisive key, as text"""
	if not reguli:
		return ""
	if cheie == "model_id" and reguli.get("machinebuild") == "spiderx4k":
		return "GX1133"
	if cheie == "cip":
		if reguli.get("familie") == "amlogic-sm1":
			return reguli.get("chip", "")
		return reguli.get("chip", "")
	if cheie == "partitii":
		return reguli.get("partitions", "")
	if cheie == "kernel":
		return textKernel(reguli.get("kernel_part", ""), reguli.get("kernel_kib", ""), reguli.get("rootfs_part", ""))
	if cheie == "eticheta":
		return reguli.get("boxtype", "")
	if cheie == "emmc":
		lim = limiteEmmc(reguli)
		if lim is None:
			return ""
		mic, mare = lim
		if mic is not None and mare is not None:
			return "%s - %s" % (textEmmc(mic), textEmmc(mare))
		if mare is not None:
			return _("cel mult %s") % textEmmc(mare)
		return _("cel puțin %s") % textEmmc(mic)
	if cheie == "model_id":
		return modelCerut(reguli)
	return reguli.get(cheie, "")


def verifica(radacina=None, reguli=None):
	"""{status, rules, fingerprint, mismatches, warnings, step}. status: STARE_NU_SE_APLICA without rules
	file, otherwise STARE_POTRIVIT or STARE_NEPOTRIVIT."""
	if reguli is None:
		reguli = citesteReguli(radacina)
	if reguli is None:
		return {"stare": STARE_NU_SE_APLICA, "reguli": None, "amprenta": {}, "nepotriviri": [], "avertismente": [],
			"treapta": 1, "versiune": "", "versiune_baza": ""}
	a = amprenta(radacina, reguli)
	nepotriviri = comparaPornire(reguli, a, dovezi=True)
	# multiboot on the right receiver: slot partitions are shown only informatively, with slot note
	informative = bool(a.get("multiboot")) and not nepotriviri
	avert = [] if nepotriviri else avertismentePornire(reguli, a)
	if informative:
		avert = [n for n in avert if n[0] not in CHEI_SLOT]
	acum, baza = versiuni(reguli, radacina)
	return {"stare": STARE_NEPOTRIVIT if nepotriviri else STARE_POTRIVIT, "reguli": reguli, "amprenta": a,
		"nepotriviri": nepotriviri, "avertismente": avert,
		"partitii_informative": informative, "nota_slot": a.get("slot_nota", "") if informative else "",
		"treapta": treapta(reguli), "versiune": acum, "versiune_baza": baza}


# ------------------------------------------------------------------ startup verdict

def stareaPornirii(cale=None):
	"""File written by guard from enigma2.sh ({key: value}), or None if it does not exist"""
	text = _citesteText(cale or caleStare(), 4096)
	if text is None:
		return None
	return cheiValori(text)


def _stareValida(st):
	return bool(st) and st.get("stare") in (STARE_POTRIVIT, STARE_NEPOTRIVIT)


def verdict(radacina=None, cale_stare=None):
	"""Verdict for interface, dict of verify() plus:
	- "source": boot (guard file) or now (without file: current comparison);
	- „amprenta_verdict”: fingerprint by which the verdict was given (at startup, the one from the guard file);
	- „nepotriviri_acum”: what doesn't match read now (may differ from startup, e.g., a crashed driver). With the
	startup verdict, status and "mismatches" come only from the guard file, so the screen and web page don't contradict each
	other; "fingerprint" remains the current one (for what is shown only informatively)."""
	v = verifica(radacina)
	v["sursa"] = "acum"
	v["amprenta_verdict"] = v["amprenta"]
	v["nepotriviri_acum"] = list(v["nepotriviri"])
	v["avertismente_acum"] = list(v["avertismente"])
	if v["stare"] == STARE_NU_SE_APLICA:
		return v
	st = stareaPornirii(cale_stare)
	if not _stareValida(st):
		return v
	a_p = amprentaDinStare(st, v["amprenta"])
	# guard writes slot= line only on multiboot boot; passed, partitions were only informative
	v["partitii_informative"] = "slot" in st and st["stare"] == STARE_POTRIVIT
	v["nota_slot"] = a_p.get("slot_nota", "") if v["partitii_informative"] else ""
	v["sursa"] = "pornire"
	v["stare"] = st["stare"]
	v["amprenta_verdict"] = a_p
	if st["stare"] == STARE_POTRIVIT:
		v["nepotriviri"] = []
		# Keep only real warnings in the saved fingerprint, including unread fields in tier one.
		permise = {n[0] for n in avertismentePornire(v["reguli"], a_p)}
		# The guard saved kernel text, not its parsed positions. Do not validate it against today's sizes.
		if "kernel" in st:
			if a_p["kernel_text"] != asteptat_text(v["reguli"], "kernel"):
				permise.add("kernel")
			else:
				permise.discard("kernel")
		chei = [c for c in (st.get("avertismente") or "").split() if c in permise]
		v["avertismente"] = [(c, asteptat_text(v["reguli"], c), valoareGasita(a_p, c)) for c in chei]
	else:
		chei = [c for c in (st.get("nepotriviri") or "").split() if c in CHEI_AMPRENTA] or ["cip"]
		v["nepotriviri"] = [(c, asteptat_text(v["reguli"], c), valoareGasita(a_p, c)) for c in chei]
		v["avertismente"] = []
	return v


def inPaza(radacina=None, cale_stare=None):
	"""True when interface must show only the message (other receiver, or unread fingerprint). Reads only rules
	and guard verdict; fingerprint is read only when verdict is missing."""
	try:
		reguli = citesteReguli(radacina)
		if reguli is None:
			return False
		st = stareaPornirii(cale_stare)
		if _stareValida(st):
			return st["stare"] == STARE_NEPOTRIVIT
		return verifica(radacina, reguli)["stare"] == STARE_NEPOTRIVIT
	except Exception as eroare:
		print("[HdsPazaModel] verdictul: %s" % eroare)
		return inchisLaEroare(radacina, cale_stare)


def inchisLaEroare(radacina=None, cale_stare=None):
	"""A code error is not board evidence. Retain only an existing negative startup verdict."""
	try:
		st = stareaPornirii(cale_stare)
		return bool(_stareValida(st) and st["stare"] == STARE_NEPOTRIVIT and st.get("nepotriviri"))
	except Exception:
		return False


# ------------------------------------------------------------------ texts

def numeReceptor(a, reguli=None, nepotriviri=None):
	"""Receiver name for simple phrase, by label from deviceinfo (not proof: shown only on mismatch).
	UPD_PATH /amiko/viper4kvNN (with or without quotes) gives the name; otherwise a BOX_TYPE different from rule
	gives "a <type> receiver" (with an example, when we know it). A label with the name from rules is not trusted
	(our image booted before on another receiver rewrites it so). Raw label never enters here (technical lines)."""
	model = MODELE_PLACI.get(a.get("model_id"))
	if model:
		return model[0]
	eticheta = a.get("eticheta") or ""
	m = re.match(r"^/?amiko/viper4kv(\d+)/?$", caleDinEticheta(eticheta))
	nume = ("Amiko Viper 4K V%s" % m.group(1)) if m else ""
	if nume and not (reguli and nume == reguli.get("model")):
		return nume
	tip = tipDinEticheta(eticheta)
	if tip and not (reguli and tip in tipuriPlaca(reguli)):
		if tip in EXEMPLU_TIP:
			return _("un receptor %(tip)s (de exemplu %(model)s)") % {"tip": tip, "model": EXEMPLU_TIP[tip]}
		return _("un receptor %s") % tip
	# without label (Octagon, first Viper 4K): model stated by receiver bootloader (MODEL= from bootargs), when
	# different from rules
	model = a.get("pornire_model") or ""
	if model and not (reguli and (model == reguli.get("machinebuild") or model in tipuriPlaca(reguli))):
		if model in EXEMPLU_TIP:
			return _("un receptor %(tip)s (de exemplu %(model)s)") % {"tip": model, "model": EXEMPLU_TIP[model]}
		return _("un receptor %s") % model
	# same board type, but different internal memory (e.g., an Amiko Viper 4K V30 with V20 image)
	if nepotriviri and "emmc" in [n[0] for n in nepotriviri]:
		afara = _emmcAfara(reguli, a.get("emmc_kib", ""))
		model = EXEMPLU_EMMC.get(((reguli or {}).get("machinebuild", ""), afara))
		if afara == "mare":
			return (_("un receptor cu memoria internă mai mare (de exemplu %s)") % model) if model else \
				_("un receptor cu memoria internă mai mare")
		if afara == "mica":
			return (_("un receptor cu memoria internă mai mică (de exemplu %s)") % model) if model else \
				_("un receptor cu memoria internă mai mică")
	return _("model necunoscut")


def numeDinEticheta(a, reguli=None):
	"""True if label names an Amiko Viper 4K model (UPD_PATH /amiko/viper4kvNN): then raw label should no
	longer be shown (name is in simple phrase, or it is our name, written by one of our images)"""
	return bool(re.match(r"^/?amiko/viper4kv(\d+)/?$", caleDinEticheta(a.get("eticheta"))))


def textPentru(reguli, versiune=None):
	""""This software (HD Satelit 0.1.6) is for the receiver ...". `versiune` = the one running now (verify():
	"version", from etc/image-version); without it, version= from rules (written image, which remains the same
	after a package update: after 0.6.1 the page still said 0.6.0)"""
	valori = {"model": reguli.get("model") or "?", "hw": reguli.get("hw") or "?", "cip": reguli.get("chip") or "?"}
	versiune = versiune or reguli.get("version")
	if versiune:
		valori["versiune"] = versiune
		return _("Acest software (HD Satelit %(versiune)s) este pentru receptorul %(model)s (placa %(hw)s, procesor "
			"%(cip)s).") % valori
	return _("Acest software este pentru receptorul %(model)s (placa %(hw)s, procesor %(cip)s).") % valori


def textPentruPachet(marcaj):
	""""This package (HD Satelit 0.1.6) is for the receiver ..." (refusal of a package for a different receiver)"""
	valori = {"model": marcaj.get("model") or "?", "hw": marcaj.get("hw") or "?", "cip": marcaj.get("chip") or "?",
		"versiune": marcaj.get("version") or "?"}
	return _("Acest software (HD Satelit %(versiune)s) este pentru receptorul %(model)s (placa %(hw)s, procesor "
		"%(cip)s).") % valori


def textAlTau(a, reguli=None, nepotriviri=None):
	""""Your receiver: ...\""""
	return _("Receptorul tău: %(model)s, placa %(hw)s, procesor %(cip)s.") % {
		"model": numeReceptor(a, reguli, nepotriviri),
		"hw": a.get("hw") or _("necunoscută"),
		"cip": a.get("cip") or _("necunoscut")}


def eticheteAmprenta():
	"""{decisive key: its human-readable name}, for the screen and for the web"""
	return {
		"cip": _("Procesorul"),
		"hw": _("Placa (antetul partiției deviceinfo)"),
		"partitii": _("Partițiile din memorie"),
		"kernel": _("Partițiile nucleului și ale sistemului"),
		"boxtype": _("Tipul plăcii spus de driver"),
		"eticheta": _("Tipul plăcii din eticheta receptorului"),
		"emmc": _("Memoria internă (eMMC)"),
		"model_id": _("Modelul plăcii"),
	}


def primaDiferentaKernel(asteptat, gasit):
	"""(expected, found) shortened to the first differing part of two texts "mmcblk0p9 32768 KiB, mmcblk0p10": the
	kernel (partition and size), otherwise the system partition; full texts if no difference is visible"""
	def parti(text):
		nucleu, _v, sistem = (text or "").partition(", ")
		return nucleu, sistem
	na, sa = parti(asteptat)
	ng, sg = parti(gasit)
	if na != ng:
		return na, ng
	if sa != sg:
		return sa, sg or "-"
	return asteptat, gasit


def randuriTehnice(nepotriviri):
	"""One line for each mismatch (shown smaller, after the simple phrase)"""
	etichete = eticheteAmprenta()
	randuri = []
	for cheie, asteptat, gasit in nepotriviri:
		ce = etichete.get(cheie, cheie)
		if not gasit:
			randuri.append(_("%(ce)s: așteptat %(asteptat)s, dar nu s-a putut citi.") % {
				"ce": ce, "asteptat": asteptat or "?"})
			continue
		if cheie == "partitii" and asteptat:
			loc, asteptat, gasit = primaDiferenta(asteptat, gasit)
			randuri.append(_("%(ce)s: pe locul %(loc)d așteptat %(asteptat)s, găsit %(gasit)s.") % {
				"ce": ce, "loc": loc, "asteptat": asteptat, "gasit": gasit})
			continue
		if cheie == "kernel" and asteptat:
			asteptat, gasit = primaDiferentaKernel(asteptat, gasit)
		randuri.append(_("%(ce)s: așteptat %(asteptat)s, găsit %(gasit)s.") % {
			"ce": ce, "asteptat": asteptat or "?", "gasit": gasit})
	return randuri


def primaDiferenta(asteptat, gasit):
	"""(location from 1, expected entry, found entry) at the first partition that does not match, from two lists
	"name:size,..." (an expected entry without size accepts any size); on screen, instead of the full lists"""
	a = asteptat.split(",")
	g = gasit.split(",")
	for i, intrare in enumerate(a):
		gi = g[i] if i < len(g) else ""
		if gi == intrare or (":" not in intrare and gi.split(":", 1)[0] == intrare):
			continue
		return i + 1, intrare, gi or _("nimic")
	return len(a), a[-1] if a else "?", g[len(a) - 1] if 0 < len(a) <= len(g) else _("nimic")


def necitit(nepotriviri):
	"""True if a mismatch comes only from what could not be read"""
	return bool(nepotriviri) and all(not gasit for _c, _a, gasit in nepotriviri)


def randEticheta(a, reguli=None):
	"""Technical line with raw label, when it exists and does not name an Amiko Viper 4K model (otherwise [])"""
	eticheta = a.get("eticheta") or ""
	if not eticheta or numeDinEticheta(a, reguli):
		return []
	return [_("Eticheta din memoria receptorului: %s") % eticheta]


def mesajPornire(v):
	"""(title, [simple phrases], [technical lines]) for the TV screen and for the web; the fingerprint is the one used
	for the verdict"""
	reguli = v.get("reguli") or {}
	a = v.get("amprenta_verdict") or v.get("amprenta") or {}
	nep = v.get("nepotriviri") or []
	if necitit(nep):
		titlu = _("Receptorul nu poate fi recunoscut")
		if [c for c, _a, _g in nep] == ["boxtype"] and driverLipsa(a):
			prima = _("Driverul plăcii nu s-a încărcat, deci tipul plăcii nu s-a putut citi și nu se poate dovedi că "
				"acest software este pentru el.")
		else:
			prima = _("Nu am putut citi procesorul sau partițiile receptorului, deci nu se poate dovedi că acest "
				"software este pentru el.")
		fraze = [prima, textPentru(reguli, v.get("versiune"))]
		pornire = MODELE_PORNIRE.get(a.get("pornire_model"))
		if pornire:
			fraze.append(_("The bootloader reports %s. Hardware identification is incomplete.") % pornire[0])
		tehnice = randuriTehnice(nep)
	else:
		titlu = _("Software pentru alt receptor")
		fraze = [textPentru(reguli, v.get("versiune")), textAlTau(a, reguli, nep)]
		tehnice = randuriTehnice(nep) + randEticheta(a, reguli)
	fraze.append(mesajFaraScriere())
	marca = marcaRecuperare(a, reguli)
	pagina = paginaModel(a)
	if pagina:
		fraze.append(_("Imaginea pentru receptorul tău și pașii de instalare: %s") % pagina)
	elif marca == "octagon":
		fraze.append(_("Pune la loc software-ul potrivit cu un stick USB, cum arată producătorul receptorului "
			"(la Octagon: ține apăsat Standby pe receptor la pornire, apoi Recovery From USB)."))
	elif marca == "uclan":
		fraze.append(_("Pune la loc software-ul potrivit cu un stick USB, cum arată producătorul receptorului "
			"(la Uclan Ustym 4K PRO: butonul RECOVERY din spate)."))
	elif marca == "amiko":
		fraze.append(_("Pune la loc software-ul potrivit cu un stick USB, cum arată producătorul receptorului "
			"(la Amiko: Maintenance Mode)."))
	else:
		fraze.append(recuperareGenerica())
	return titlu, fraze, tehnice


_TRIO = {"gbtrio4k": "TRIO 4K", "gbtrio4kpro": "TRIO 4K PRO"}


def avertizareTrio(reguli, a):
	"""The DVB driver identifies its own build. Only flag two matching boot hints, never change the verdict."""
	imagine = (reguli or {}).get("machinebuild")
	model = (a or {}).get("pornire_model")
	if imagine not in _TRIO or model not in _TRIO or imagine == model or a.get("pornire_masina") != model:
		return ""
	return _("La pornire apare %s. Imaginea pentru %s folosește alt driver de satelit. "
		"Alege imaginea pentru modelul de pe etichetă.") % (_TRIO[model], _TRIO[imagine])


def avertizareTrioScanare(radacina=None):
	"""Read only the image marker and boot arguments when no satellite frontend is present."""
	reguli = citesteReguli(radacina)
	if (reguli or {}).get("machinebuild") not in _TRIO:
		return ""
	cmdline = _citesteText(_cale(radacina, "proc/cmdline"), 4096)
	return avertizareTrio(reguli, informatiiPornire(cmdline=cmdline))


def avertizareSpiderX(reguli, radacina=None):
	if (reguli or {}).get("machinebuild") != "spiderx4k":
		return ""
	if multibootStrain(radacina) in ("NeoBoot", "multiboot"):
		return textNeoBootSpiderX()
	return "" if tunerSpiderX(radacina) else textTunerSpiderX()


def mesajNeconfirmat(v):
	"""(title, [phrases], [technical lines]) for an unconfirmed model (second stage) that passed the guard: the interface
	starts; technical lines are the warnings (read values that differ from the expected ones)"""
	reguli = v.get("reguli") or {}
	return (_("Model neconfirmat: software pentru testeri"), [textPentru(reguli, v.get("versiune")),
		_("Modelul acesta nu este încă confirmat pe un receptor adevărat. Software-ul pornește, dar e numai pentru "
			"testeri: trimite-ne valorile de mai jos sau fișa receptorului, ca să îl putem confirma.")],
		randuriTehnice(v.get("avertismente") or []))


def mesajStare(v):
	"""(title, [phrases], [technical lines]) for any state (the web page shows it on the correct receiver too)"""
	if v.get("stare") == STARE_NEPOTRIVIT:
		return mesajPornire(v)
	if v.get("stare") == STARE_POTRIVIT:
		nota = avertizareTrio(v.get("reguli"), v.get("amprenta"))
		if nota:
			return (_("Verifică modelul GigaBlue"), [nota, textPentru(v["reguli"], v.get("versiune"))],
				randuriTehnice(v.get("avertismente") or []))
		if not confirmat(v.get("reguli")):
			return mesajNeconfirmat(v)
		# a confirmed model after writing the image (MODELE_CONFIRMATE) may still have warnings: technical lines at
		# multiboot slot partitions didn't compare: the phrase doesn't mention them
		potrivit = _("This receiver matches the hardware required by the software.") if v.get("partitii_informative") \
			else _("Receptorul acesta se potrivește: procesorul, placa și partițiile sunt cele cerute de software.")
		return (_("Receptorul este cel potrivit"), [textPentru(v.get("reguli") or {}, v.get("versiune")), potrivit],
			randuriTehnice(v.get("avertismente") or []))
	return (_("Paza de model nu se aplică aici"), [_("Software-ul care rulează nu are semnul receptorului (de exemplu "
		"în emulatorul de pe calculator), deci paza de model nu verifică nimic.")], [])


def notaNeconfirmat(radacina=None, cale_stare=None):
	"""The boot note text for an unconfirmed model that passed the guard (title on the first line, phrases,
	then technical lines), or None (confirmed model, different receiver, no rules). For mytest.py."""
	reguli = citesteReguli(radacina)
	if not reguli or confirmat(reguli):
		return None
	v = verdict(radacina, cale_stare)
	if v.get("stare") != STARE_POTRIVIT:
		return None
	titlu, fraze, tehnice = mesajNeconfirmat(v)
	return "\n\n".join([titlu] + fraze + (["\n".join(tehnice)] if tehnice else []))


def randuriAcum(v):
	"""Technical lines for what is read now differently than at boot ([] when it is the same or without a verdict from
	boot); the web page shows them separately, under "Read now\""""
	if v.get("sursa") != "pornire":
		return []
	pornire = list(v.get("nepotriviri") or []) + list(v.get("avertismente") or [])
	acum = list(v.get("nepotriviri_acum") or []) + list(v.get("avertismente_acum") or [])
	if acum == pornire:
		return []
	if not acum:
		return [_("Acum toate valorile se potrivesc.")]
	return randuriTehnice(acum)


# ------------------------------------------------------------------ update package

def verificaPachet(text_marcaj, radacina=None, a=None):
	"""Package marker against this receiver, without sums (fast, on enigma2 thread). `a` is the given fingerprint
	(a single read for all packages in the list; PC scripts read it via ssh); without it, it is read now from under
	`radacina`. Returns (code, text for human, marker as dict). code = PACHET_BUN or REFUZ_*."""
	if text_marcaj is None:
		return REFUZ_FARA_MARCAJ, textRefuz(REFUZ_FARA_MARCAJ), {}
	marcaj = cheiValori(text_marcaj)
	if not reguliValide(marcaj, cu_sume=True):
		return REFUZ_MARCAJ_STRICAT, textRefuz(REFUZ_MARCAJ_STRICAT), marcaj
	# The SM1 kernel is common to ORM slots; the generic writer does not know its policy. CTV1912A: the same on the
	# amlogic-gx boxes, whose card slots and shared kernel belong to the amlx3sd boot menu and recovery.
	# RBX2012A: the rockchip boxes too: their image is one raw disk image (loader + system) written as a whole.
	if marcaj.get("familie") in ("amlogic-sm1", FAMILIE_GX, FAMILIE_RK) or \
			(citesteReguli(radacina) or {}).get("machinebuild") in MASINI_SM1 + MASINI_GX + MASINI_RK:
		return REFUZ_ORM, textRefuz(REFUZ_ORM), marcaj
	if a is None:
		a = amprenta(radacina)
	if marcaj["machinebuild"] == "spiderx4k":
		if multibootStrain(radacina) in ("NeoBoot", "multiboot"):
			return REFUZ_ALT_RECEPTOR, textNeoBootSpiderX(), marcaj
		if not numeTunerSpiderX(a.get("tunere")):
			return REFUZ_NECITIT, textTunerSpiderX(), marcaj
	nep = compara(marcaj, a)
	if nep:
		cod = REFUZ_NECITIT if necitit(nep) else REFUZ_ALT_RECEPTOR
		return cod, textRefuz(cod, marcaj, a, nep), marcaj
	return PACHET_BUN, "", marcaj


# Installation only. A shared board identifier is not evidence of shared drivers.
_DRIVERE_COMUNE = frozenset(("viper4kv20", "viper4kv30", "protek4kx2", "hitube4kplus", "hitube4kpro"))


def modeleInstalare(marcaj, radacina=None):
	"""Call only after PACHET_BUN. Keep both identities for the last check, independently of display names."""
	acum = citesteReguli(radacina) or {}
	x, y = marcaj.get("machinebuild"), acum.get("machinebuild")
	if not x or not y or x == y or (x in _DRIVERE_COMUNE and y in _DRIVERE_COMUNE):
		return None
	return x, y, marcaj.get("model") or x, acum.get("model") or y


# Also needed by the small Python update on receivers with older message catalogs.
_MODEL_ARHIVA = {
	"ar": "الأرشيف مخصص لـ %s. الصورة قيد التشغيل مخصصة لـ %s.",
	"bg": "Архивът е за %s. Стартираният образ е за %s.",
	"ca": "L’arxiu és per a %s. La imatge en execució és per a %s.",
	"cs": "Archiv je pro %s. Spuštěný obraz je pro %s.",
	"da": "Arkivet er til %s. Det aktive system er til %s.",
	"de": "Das Archiv ist für %s. Das laufende Image ist für %s.",
	"el": "Το αρχείο είναι για %s. Η εικόνα που εκτελείται είναι για %s.",
	"en": "The archive is for %s. The running image is for %s.",
	"es": "El archivo es para %s. La imagen en uso es para %s.",
	"et": "Arhiiv on mudelile %s. Töötav süsteemitõmmis on mudelile %s.",
	"fi": "Arkisto on mallille %s. Käynnissä oleva järjestelmäkuva on mallille %s.",
	"fr": "L’archive est prévue pour %s. L’image en cours est prévue pour %s.",
	"fy": "It argyf is foar %s. It aktive systeem is foar %s.",
	"hr": "Arhiva je za %s. Pokrenuti image je za %s.",
	"hu": "Az archívum a(z) %s modellhez készült. A futó rendszer a(z) %s modellhez készült.",
	"is": "Safnskráin er fyrir %s. Kerfið sem er í gangi er fyrir %s.",
	"it": "L’archivio è per %s. L’immagine in uso è per %s.",
	"ka": "არქივი განკუთვნილია მოდელისთვის %s. გაშვებული სისტემა განკუთვნილია მოდელისთვის %s.",
	"lt": "Archyvas skirtas modeliui %s. Veikiantis sistemos atvaizdas skirtas modeliui %s.",
	"lv": "Arhīvs ir paredzēts modelim %s. Aktīvais sistēmas attēls ir paredzēts modelim %s.",
	"nl": "Het archief is voor %s. De actieve image is voor %s.",
	"no": "Arkivet er for %s. Systemet som kjører, er for %s.",
	"pl": "Archiwum jest przeznaczone dla %s. Uruchomiony obraz jest przeznaczony dla %s.",
	"pt": "O arquivo é para %s. A imagem em execução é para %s.",
	"ru": "Архив предназначен для %s. Запущенный образ предназначен для %s.",
	"sk": "Archív je pre %s. Spustený obraz je pre %s.",
	"sl": "Arhiv je za %s. Zagnana slika sistema je za %s.",
	"sq": "Arkivi është për %s. Imazhi në përdorim është për %s.",
	"sr": "Arhiva je za %s. Pokrenuti image je za %s.",
	"sv": "Arkivet är för %s. Systemet som körs är för %s.",
	"tr": "Arşiv %s modeli içindir. Çalışan imaj %s modeli içindir.",
	"uk": "Архів призначено для %s. Запущений образ призначено для %s.",
	"ur": "آرکائیو %s کے لیے ہے۔ چلنے والا فرم ویئر %s کے لیے ہے۔",
	"uz": "Arxiv %s uchun. Ishlayotgan tizim tasviri %s uchun.",
	"zh": "此压缩包适用于 %s。当前运行的镜像适用于 %s。",
}


def textModeleInstalare(modele):
	if not modele:
		return ""
	try:
		from Components.Language import limbaInterfata
		limba = limbaInterfata()[:2].lower()
	except ImportError:
		limba = "en"
	if limba == "ro":
		text = _("Arhiva este pentru %s. Imaginea pornită este pentru %s.")
	else:
		text = _MODEL_ARHIVA.get(limba, _MODEL_ARHIVA["en"])
	x, y, arhiva, acum = modele
	if arhiva == acum:
		arhiva, acum = x, y
	return text % (arhiva, acum)



def verificaPachetLoc(text_marcaj, radacina=None, a=None):
	"""verificaPachet for a package written in the place currently running (New image from stick, New image from internet).
	On Broadcom on eMMC started from a multiboot place (a["multiboot"]) the kernel and root are those of the started place
	(kernel=, root=), not the base ones from the marker: if only they differ (comparaPornire, like the startup guard),
	the package is good. Other receiver (chip, board type, model), a corrupted marker or without sums, what couldn't be
	read and any regular startup remain refused as at verificaPachet; HiSilicon and NAND don't change."""
	if a is None:
		a = amprenta(radacina)
	cod, text, marcaj = verificaPachet(text_marcaj, radacina=radacina, a=a)
	if cod == REFUZ_ALT_RECEPTOR and a.get("multiboot") and broadcom(marcaj) and not nand(marcaj) and \
			not comparaPornire(marcaj, a):
		return PACHET_BUN, "", marcaj
	return cod, text, marcaj


def _partitieGptVuplus(nume, radacina=None):
	"""Unique GPT name on eMMC, read without the boot manager (the bridge may have an older one)."""
	baza = _cale(radacina, "sys/class/block")
	try:
		gasite = []
		for disc in os.listdir(baza):
			if not re.fullmatch(r"mmcblk0p[1-9][0-9]*", disc):
				continue
			randuri = (_citesteText(os.path.join(baza, disc, "uevent"), 4096) or "").splitlines()
			etichete = [r[len("PARTNAME="):] for r in randuri if r.startswith("PARTNAME=")]
			if etichete == [nume]:
				marime = (_citesteText(os.path.join(baza, disc, "size"), 64) or "").strip()
				if marime.isdigit() and int(marime) > 0:
					gasite.append("/dev/" + disc)
		return gasite[0] if len(gasite) == 1 else ""
	except OSError:
		return ""


def tintaVuplus(cmdline, reguli=None, radacina=None):
	"""Own plan for the booted location. Does not modify boot and does not write the Recovery kexec location."""
	r = citesteReguli(radacina) if reguli is None else reguli
	masina = (r or {}).get("machinebuild")
	if masina not in MODELE_SCRIERE_VUPLUS or not broadcom(r) or nand(r):
		raise ValueError(textVuplus())
	campuri = [c.split("=", 1) for c in (cmdline or "").split() if "=" in c]
	if any(sum(k == c for k, _v in campuri) > 1 for c in ("root", "kernel", "rootsubdir", "kexec", "rootfstype", "chkroot")):
		raise ValueError(textVuplus())
	p = dict(campuri)
	root, sub, kernel = p.get("root", ""), p.get("rootsubdir", ""), p.get("kernel", "")
	if p.get("rootfstype", "ext4") != "ext4" or p.get("chkroot", "0") != "0" or p.get("kexec", "0") not in ("0", "1"):
		raise ValueError(textVuplus())
	kp, rp = (r or {}).get("kernel_part", ""), (r or {}).get("rootfs_part", "")
	if not all(re.fullmatch(r"mmcblk0p[1-9][0-9]*", x) for x in (kp, rp)) or kp == rp:
		raise ValueError(textVuplus())
	if p.get("kexec") == "1":
		m = re.fullmatch(r"(?:(%s)/)?linuxrootfs([1-9][0-9]?)" % re.escape(masina[2:]), sub)
		if masina == "vuduo4klite" or not m or kernel.lstrip("/") not in ("", sub + "/zImage"):
			raise ValueError(textVuplus())
		usb = bool(re.fullmatch(r"/dev/sd[a-z][1-9][0-9]*", root))
		if not usb and (m.group(1) or root != "/dev/" + rp):
			raise ValueError(textVuplus())
		loc = m.group(2)
		args = "-r%s -k" % root[5:]
		if m.group(1):
			args += " -s%s/linuxrootfs" % m.group(1)
		return {"fel": "kexec_usb" if usb else "kexec", "argumente": args + " -m" + loc,
			"subdosar": sub, "radacina": root, "nucleu": "/oldroot_remount/%s/zImage" % sub, "loc": loc, "kernel_pornit": kernel}
	loc = ""
	if sub:
		# Lite has eight separate cores, and systems are subfolders on userdata. GPT confirms the pair.
		if masina != "vuduo4klite":
			raise ValueError(textVuplus())
		m = re.fullmatch(r"linuxrootfs([1-8])", sub)
		if not m:
			raise ValueError(textVuplus())
		loc = m.group(1)
		nucleu = _partitieGptVuplus("linuxkernel" + loc, radacina)
		rad = _partitieGptVuplus("userdata", radacina)
		if not nucleu or not rad or root != rad or kernel != nucleu or root == nucleu:
			raise ValueError(textVuplus())
	else:
		nucleu = "/dev/" + kp
		if masina == "vuduo4klite" or root != "/dev/" + rp or kernel not in ("", nucleu):
			raise ValueError(textVuplus())
	return {"fel": "memorie" if loc else "unic", "argumente": "-r%s -k%s%s" %
		(root[5:], nucleu[5:], " -m" + loc if loc else ""), "subdosar": sub, "radacina": root, "nucleu": nucleu, "loc": loc,
		"kernel_pornit": kernel}


def scriereVuplusPermisa(text_marcaj, cmdline, radacina=None):
	"""Admits only the verifiable own image of the same model, for a known plan. Content
	sums, environment, copy and simulation are mandatory in callers, after extraction."""
	try:
		r = citesteReguli(radacina) or {}
		m = cheiValori(text_marcaj or "")
		if m.get("machinebuild") != r.get("machinebuild") or r.get("machinebuild") not in MODELE_SCRIERE_VUPLUS:
			return False
		cod, _text, _m = verificaPachetLoc(text_marcaj, radacina=radacina)
		if cod != PACHET_BUN:
			return False
		t = tintaVuplus(cmdline, r, radacina)
		if m.get("copie_completa") == "da":
			return m.get("backup_boot") == "kexec-slot" and t["fel"] in ("kexec", "kexec_usb")
		return not m.get("backup_boot")
	except (ValueError, OSError, TypeError, KeyError):
		return False


def refuzLocScriere(tinta, radacina=None):
	"""Compare the writer's actual plan with the visible root. Missing evidence never adds a veto."""
	def necunoscut():
		print("[HdsPazaModel] mountinfo: root location unknown, keeping existing installation checks")

	rad = radacina or radacinaImplicita()
	dest = (tinta or {}).get("radacina") or ""
	bloc = r"/dev/(?:mmcblk\d+p\d+|sd[a-z]+\d+|mtdblock\d+)"
	ubi = r"ubi\d+:[\w.-]+"
	if not re.fullmatch(bloc, dest) and not re.fullmatch(ubi, dest):
		return necunoscut()
	try:
		montare = None
		with open(_cale(rad, "proc/self/mountinfo"), errors="replace") as f:
			for line in f:
				st, _sep, dr = line.partition(" - ")
				a, b = st.split(), dr.split()
				if len(a) >= 5 and a[4] == "/" and b[:1] != ["rootfs"]:
					montare = (a[2], a[3], b[0], b[1]) if len(b) >= 3 else None
		if not montare:
			return necunoscut()
		numar, sub, tip, dev = montare
		if not re.fullmatch(r"\d+:\d+", numar) or not sub.startswith("/") or "\ufffd" in sub:
			return necunoscut()
		if rad == "/" and hasattr(os, "major"):
			d = os.stat("/").st_dev
			if numar != "%d:%d" % (os.major(d), os.minor(d)):
				return necunoscut()
		if tip == "ubifs":
			if not re.fullmatch(ubi, dev) or (dest.startswith("ubi") and dev != dest):
				return necunoscut()
		elif tip in ("ext2", "ext3", "ext4", "jffs2"):
			# The kernel can name the source /dev/root or retain an alias after switch_root.
			if not re.fullmatch(bloc, dev):
				with open(_cale(rad, "proc/partitions")) as f:
					nume = ["/dev/" + c[3] for c in map(str.split, f) if len(c) == 4 and c[0] + ":" + c[1] == numar]
				if len(nume) != 1 or not re.fullmatch(bloc, nume[0]):
					return necunoscut()
				dev = nume[0]
			if rad == "/" and hasattr(os, "major"):
				import stat
				node = os.stat(dev)
				if not stat.S_ISBLK(node.st_mode) or node.st_rdev != d:
					return necunoscut()
		else:
			return necunoscut()
	except (OSError, ValueError):
		return necunoscut()
	sub = re.sub(r"\\(040|011|012|134)", lambda m: chr(int(m.group(1), 8)), sub)
	activ = dev + sub.rstrip("/")
	cerut = (dest + "/" + (tinta.get("subdosar") or "").lstrip("/")).rstrip("/")
	if activ != cerut:
		return "\n".join((_("Instalarea este oprită"), _("Locul: %s") % activ + " (" + _("pornit acum") + ")", _("Locul ales: %s") % cerut))


def radacinaVuplusConfirmata(tinta, radacina=None):
	"""Root mounted directly on the plan device; a guest moved by initramfs does not pass."""
	import stat
	try:
		rad = os.stat(_cale(radacina, ""))
		d = os.stat(_cale(radacina, tinta["radacina"].lstrip("/")))
		if not stat.S_ISBLK(d.st_mode) or rad.st_dev != d.st_rdev:
			return False
		if tinta["nucleu"].startswith("/dev/"):
			return stat.S_ISBLK(os.stat(_cale(radacina, tinta["nucleu"][1:])).st_mode)
		return True
	except (OSError, ValueError, KeyError):
		return False


def simulareVuplus(iesire, tinta):
	"""Destinations, mode and subfolder exactly unique; success printed by the program is not proof."""
	randuri = [r.strip().lower() for r in (iesire or "").splitlines()]
	if any(x in "\n".join(randuri) for x in ("error", "not found", "missing", "no such file", "aborting", "flashing currently not running image", "flashing without rootsubdir check")):
		return False
	tinte = {"kernel": set(), "rootfs": set()}
	for rand in randuri:
		m = re.fullmatch(r"(?:found|using) cmdline (kernel|rootfs) device: (\S+)", rand)
		if m:
			tinte[m.group(1)].add(m.group(2))
		m = re.fullmatch(r"using (\S+) as (kernel|rootfs) device", rand)
		if m:
			tinte[m.group(2)].add(m.group(1))
	if tinte != {"kernel": {tinta["nucleu"].lower()}, "rootfs": {tinta["radacina"].lower()}}:
		return False
	for prefix, asteptate in (("current rootfs is:", {tinta["radacina"].lower()}),
			("current kernel is:", {tinta["kernel_pornit"].lower()}), ("chkroot mode is:", {"0"}),
			("current root sub dir is:", {tinta["subdosar"].lower()}),
			("flashing multiboot partition ", {tinta["loc"]} if tinta["loc"] else set())):
		if {r[len(prefix):].strip() for r in randuri if r.startswith(prefix)} != asteptate:
			return False
	moduri = {r[len("kexec mode is:"):].strip() for r in randuri if r.startswith("kexec mode is:")}
	if tinta["fel"] in ("kexec", "kexec_usb"):
		return moduri == {"1"}
	return moduri in ({""}, {"0"})


def textRefuz(cod, marcaj=None, a=None, nepotriviri=None, fisier=None):
	"""Package refusal text; simple paragraph always ends with "Nothing written to receiver.", and
	technical lines (if any) follow an empty line. `fisier`: a name or a list of names (at REFUZ_SUMA)."""
	nimic = _("Nu s-a instalat nimic pe receptor.")
	if cod == REFUZ_ORM:
		t = _("Instalează această imagine din Open Recovery Manager, pe un mediu de probă separat.")
	elif cod == REFUZ_FARA_MARCAJ:
		t = _("Acest software nu spune pentru ce receptor este făcut, deci poate fi pentru alt tip de receptor. Software-ul HD Satelit spune asta de la versiunea 0.1.6; o versiune mai veche sau o imagine de la altcineva se instalează numai cu un stick USB, cum arată producătorul receptorului.")
	elif cod == REFUZ_MARCAJ_STRICAT:
		t = _("Datele despre receptor din acest software sunt stricate sau de altă versiune, deci nu se poate verifica "
			"pentru ce receptor este.")
	elif cod == REFUZ_ALT_RECEPTOR:
		t = textPentruPachet(marcaj or {}) + "\n" + textAlTau(a or {}, marcaj, nepotriviri)
	elif cod == REFUZ_NECITIT:
		t = _("Nu am putut citi procesorul sau partițiile receptorului, deci nu se poate dovedi că acest software "
			"este pentru el.")
	elif cod == REFUZ_SUMA:
		nume = [fisier] if isinstance(fisier, str) else list(fisier or [])
		if len(nume) > 1:
			t = _("Software-ul este stricat sau schimbat: %s nu au suma de control așteptată. Copiază-l din nou "
				"pe stick.") % ", ".join(nume)
		else:
			t = _("Software-ul este stricat sau schimbat: %s nu are suma de control așteptată. Copiază-l din nou "
				"pe stick.") % (nume[0] if nume else "?")
	elif cod == REFUZ_SCHIMBAT:
		t = _("Fișierele software-ului s-au schimbat după verificare. Verifică-l din nou.")
	elif cod == REFUZ_VUPLUS:
		t = textVuplus()
	else:
		t = ""
	t = (t + "\n" + nimic) if t else nimic
	if nepotriviri and cod in (REFUZ_ALT_RECEPTOR, REFUZ_NECITIT):
		tehnice = randuriTehnice(nepotriviri)
		if cod == REFUZ_ALT_RECEPTOR:
			tehnice += randEticheta(a or {}, marcaj)
		t += "\n\n" + "\n".join(tehnice)
	return t


def scurtRefuz(cod):
	"""A few words for the package row in the list (refusals all start with "cannot install")"""
	if cod == PACHET_BUN:
		return _("pentru acest receptor, se verifică la OK")
	if cod == REFUZ_FARA_MARCAJ:
		return _("nu se poate instala: poate fi pentru alt tip de receptor")
	if cod == REFUZ_ALT_RECEPTOR:
		return _("nu se poate instala: este pentru alt tip de receptor")
	if cod == REFUZ_MARCAJ_STRICAT:
		return _("nu se poate instala: fișierele sunt stricate")
	if cod in (REFUZ_SUMA, REFUZ_SCHIMBAT):
		return _("nu se poate instala: fișierele sunt stricate sau schimbate")
	if cod == REFUZ_VUPLUS:
		return _("verifică modelul și locul de instalare")
	return _("nu se poate instala: receptorul nu se poate verifica")


def textVuplus():
	"""Common refusal when the model, marking or Vu+ location cannot be confirmed."""
	return _("Modelul sau locul de instalare nu a putut fi confirmat. Pornește imaginea din locul pe care vrei să îl "
		"înlocuiești și verifică din nou. Pentru o copie completă veche, fă o copie nouă din Copia completă a imaginii.")


def randSusRefuz(cod):
	"""Top line of the update screen after a refusal: "Not writing: ... Nothing was written to the receiver.\""""
	scurt = scurtRefuz(cod)
	return "%s%s. %s" % (scurt[:1].upper(), scurt[1:], _("Nu s-a instalat nimic pe receptor."))


def sumeSha256(dosar, oprit=None, progres=None):
	"""{cheie_suma: hex} for kernel.bin and rootfs.tar.bz2 from `dosar` (read in chunks of 1 MiB; on a separate thread,
	hashlib releases the GIL). `oprit` is a function: True = abort (returns None). `progres`: a dict where "total"
	(bytes to read) and "done" (bytes read) are written, so the screen shows the percentage."""
	rez = {}
	if progres is not None:
		total = 0
		for _cheie, nume in FISIERE_SUME:
			try:
				total += os.path.getsize(os.path.join(dosar, nume))
			except OSError:
				pass
		progres["total"], progres["gata"] = total, 0
	for cheie, nume in FISIERE_SUME:
		h = hashlib.sha256()
		with open(os.path.join(dosar, nume), "rb") as f:
			while True:
				if oprit is not None and oprit():
					return None
				bucata = f.read(BLOC_SUMA)
				if not bucata:
					break
				h.update(bucata)
				if progres is not None:
					progres["gata"] = progres.get("gata", 0) + len(bucata)
		rez[cheie] = h.hexdigest()
	return rez


def sumeGresite(marcaj, sume):
	"""Names of files whose sums are not those in the marking (empty list = all good)"""
	gresite = []
	for cheie, nume in FISIERE_SUME:
		if not sume or sume.get(cheie) != (marcaj or {}).get(cheie):
			gresite.append(nume)
	return gresite


def semnFisiere(dosar):
	"""(size, mtime) for kernel.bin, rootfs.tar.bz2 and marking; None for a missing file. Compared before writing
	with the one taken during sum verification."""
	semn = []
	for nume in ("kernel.bin", "rootfs.tar.bz2", NUME_MARCAJ):
		try:
			st = os.stat(os.path.join(dosar, nume))
			semn.append((nume, st.st_size, int(st.st_mtime)))
		except OSError:
			semn.append((nume, None, None))
	return tuple(semn)


class LucrareFundal(object):
	"""function() on a separate thread; la_sfarsit(result, error) on the enigma2 thread, collected by a eTimer at 100 ms.
	The caller keeps the object alive until the end (otherwise the eTimer is collected)."""

	def __init__(self, functie, la_sfarsit, interval_ms=100):
		from enigma import eTimer
		self._rez = {}
		self._oprit = False
		self._la_sfarsit = la_sfarsit
		self._ceas = eTimer()
		try:
			self._legatura = self._ceas.timeout.connect(self._verifica)
		except AttributeError:
			self._ceas.callback.append(self._verifica)
		from Tools.HdsFirScurt import FirScurt
		self._fir = FirScurt(self._ruleaza, (functie,), "HdsPazaModel")
		self._ceas.start(interval_ms, False)

	def oprit(self):
		return self._oprit

	def _ruleaza(self, functie):
		try:
			self._rez["r"] = functie()
		except Exception as eroare:
			self._rez["e"] = str(eroare) or eroare.__class__.__name__
		self._rez["gata"] = True

	def _verifica(self):
		if not self._rez.get("gata"):
			return
		self._ceas.stop()
		la_sfarsit, self._la_sfarsit = self._la_sfarsit, None
		if la_sfarsit is not None:
			la_sfarsit(self._rez.get("r"), self._rez.get("e"))

	def opreste(self):
		"""The result is no longer wanted; the thread stops at the next read chunk."""
		self._oprit = True
		self._la_sfarsit = None
		self._ceas.stop()
