# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: MIT
#
# hds-musl-sh4.bbclass: numele incarcatorului musl pentru SuperH (sh4, sh4eb, sh3), pe care linuxloader.bbclass
# din openembedded-core (ae5cafacec) nu il stie: get_musl_loader_arch() intoarce "NotSupported" pentru TARGET_ARCH sh*,
# deci musl_git.bb ar instala /lib/ld-musl-NotSupported.so.1, iar gcc (gcc/config/sh/linux.h) cere /lib/ld-musl-sh.so.1.
#
# SPK0512A (05.12.2026), pasul C.1 al caii C pentru Galaxy Innovations S 8120 (masina spark, STx7111, SH4, nucleu 2.6.32):
# linia veche cu musl din arborele 6.0, aceeasi cu DM800HD (DHD0412A). Numele vin din trei locuri care trebuie sa se
# potriveasca (verificat in proba C.1, R/STADIU-SPK0512A.md):
#   - musl, arch/sh/reloc.h: LDSO_ARCH = "sh" ENDIAN_SUFFIX FP_SUFFIX ABI_SUFFIX ("eb" la big-endian, "-nofpu" fara FPU,
#     "-fdpic" la FDPIC), deci sh4 little-endian cu FPU = ld-musl-sh.so.1;
#   - gcc 16.2, gcc/config/sh/linux.h (cu peticul OE 0007): SYSTEMLIBS_DIR "ld-musl-sh" + "eb" + "-nofpu" + "-fdpic";
#   - PT_INTERP din binarele facute cu sh4-linux-musl-gcc -m4: /lib/ld-musl-sh.so.1.
#
# Se foloseste NUMAI din configuratia masinii sh (INHERIT += "hds-musl-sh4" in conf/machine/spark.conf), nu global:
# get_linuxloader() -> get_musl_loader() -> get_musl_loader_arch() intra in semnatura retetei glibc (glibc-ld.inc),
# deci o schimbare globala ar reface glibc si tot ce depinde de el la toate modelele. Pe masinile ne-sh functia de mai
# jos intoarce exact ce intoarce cea din openembedded-core (aceleasi ramuri, copiate de la ae5cafacec).
#
# Clasa mosteneste intai linuxloader, apoi redefineste functia; retetele care fac mai tarziu "inherit linuxloader" nu
# mai reincarca clasa (__inherit_cache), deci ramane definitia de aici.
#
# SPF0712A (07.12.2026): calea intreaga classes-recipe/linuxloader.bbclass, nu "inherit linuxloader". INHERIT din
# spark.conf mosteneste clasa asta GLOBAL (cookerdata.py: __bbclasstype = "global"), iar BBHandler.inherit din
# bitbake-ul 6.0 cauta un nume scurt numai in classes-global/ si classes/; linuxloader.bbclass sta in classes-recipe/,
# deci citirea configuratiei gis8120 cadea ("Could not inherit file classes/linuxloader.bbclass", coada CNS0412A,
# 06.12 20:19 si 07.12 04:37/04:43). Un nume terminat in .bbclass e cautat direct in BBPATH, in orice context, si da
# aceeasi cale absoluta pe care o gaseste "inherit linuxloader" dintr-o reteta (classes-recipe/ intai), deci aceeasi
# intrare in __inherit_cache: musl_git.bb, gcompat_git.bb si go.bbclass nu mai reincarca linuxloader peste definitia
# de mai jos (proba teste/test_spf0712a_musl_sh4_global.py).

inherit classes-recipe/linuxloader.bbclass

def get_musl_loader_arch(d):
    import re
    ldso_arch = "NotSupported"

    targetarch = d.getVar("TARGET_ARCH")
    if targetarch.startswith("microblaze"):
        ldso_arch = "microblaze${@bb.utils.contains('TUNE_FEATURES', 'bigendian', '', 'el', d)}"
    elif targetarch.startswith("mips"):
        ldso_arch = "mips${ABIEXTENSION}${MIPSPKGSFX_BYTE}${MIPSPKGSFX_R6}${MIPSPKGSFX_ENDIAN}${@['', '-sf'][d.getVar('TARGET_FPU') == 'soft']}"
    elif targetarch == "powerpc":
        ldso_arch = "powerpc${@['', '-sf'][d.getVar('TARGET_FPU') == 'soft']}"
    elif targetarch.startswith("powerpc64"):
        ldso_arch = "powerpc64${@bb.utils.contains('TUNE_FEATURES', 'bigendian', '', 'le', d)}"
    elif targetarch == "x86_64":
        ldso_arch = "x86_64"
    elif re.search("i.86", targetarch):
        ldso_arch = "i386"
    elif targetarch.startswith("arm"):
        ldso_arch = "arm${ARMPKGSFX_ENDIAN}${ARMPKGSFX_EABI}"
    elif targetarch.startswith("aarch64"):
        ldso_arch = "aarch64${ARMPKGSFX_ENDIAN_64}"
    elif targetarch.startswith("riscv64"):
        ldso_arch = "riscv64${@['', '-sf'][d.getVar('TARGET_FPU') == 'soft']}"
    elif targetarch.startswith("riscv32"):
        ldso_arch = "riscv32${@['', '-sf'][d.getVar('TARGET_FPU') == 'soft']}"
    elif targetarch.startswith("sh4"):
        # SH4 are FPU (tune-sh4.inc: -m4 / -m4a); ST40-300 din STx7111 = sh4 little-endian
        ldso_arch = "sh${@bb.utils.contains('TUNE_FEATURES', 'bigendian', 'eb', '', d)}"
    elif targetarch.startswith("sh"):
        # sh3 si celelalte fara FPU (tune-sh3.inc)
        ldso_arch = "sh${@bb.utils.contains('TUNE_FEATURES', 'bigendian', 'eb', '', d)}-nofpu"
    return ldso_arch
