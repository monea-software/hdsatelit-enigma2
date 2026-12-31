# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), DM800HD (masina dm800: mips32el-nf, SOFT-FLOAT, musl). Blocul MJT8 din recipes-local/wpewebkit pune pe
# :mipsarch LLInt-ul in asamblare MIPS si JIT-ul de baza (peticele 0022-0032, -DENABLE_JIT=ON -DENABLE_C_LOOP=OFF,
# HDS_REQUIRE_JIT), facute pentru MIPS32 hard-float (Vu+ Solo SE, Duo2). Asamblarea LLInt foloseste FPU (mtc1, cvt.d.w, add.d,
# sdc1), iar BCM7401 al lui DM800HD n-are FPU (DEFAULTTUNE mips32el-nf, -msoft-float): do_compile cadea la
# LowLevelInterpreter.cpp.o cu „opcode not supported on this processor: mips32 (mips32) `mtc1 ...'” (proba RST0812A, 08.12
# ~16:40). Pe dm800 WebKit revine la calea dinainte de MJT8 (pachetul r0.video3, probat pe MIPS): interpretorul C_LOOP, fara JIT
# si fara peticele JIT. Tokenii -DENABLE_*:BOOL= sunt altii decat cei scosi de :remove:mipsarch, ca sa nu fie scosi si ei.
# Numai pe dm800; Solo SE, Duo2 si celelalte MIPS raman cu JIT.
SRC_URI:remove:dm800 = " \
    file://0022-JSC-allow-existing-ARMv7-JIT-backends-when-requested.patch \
    file://0023-JSC-include-declarations-used-by-32-bit-JIT-headers.patch \
    file://0024-JSC-guard-the-64-bit-only-BigInt-allocation-helper.patch \
    file://0025-JSC-repair-ARM32-cache-header-and-slow-path-selection.patch \
    file://0026-JSC-omit-DFG-cache-alternative-in-baseline-only-builds.patch \
    file://0027-JSC-include-compilation-result-in-baseline-only-builds.patch \
    file://0028-JSC-guard-64-bit-megamorphic-getter-cache-handlers.patch \
    file://0029-JSC-include-baseline-registers-in-32-bit-DFG.patch \
    file://0030-JSC-preserve-ARM32-DFG-string-and-generic-sort-paths.patch \
    file://0031-JSC-ARMv7-keep-the-put_by_val-profile-out-of-the-handler-register.patch \
    file://0032-JSC-restore-the-MIPS32-assembler-LLInt-and-baseline-JIT.patch \
"
EXTRA_OECMAKE:remove:dm800 = "-DENABLE_JIT=ON -DENABLE_C_LOOP=OFF"
EXTRA_OECMAKE:append:dm800 = " -DENABLE_JIT:BOOL=OFF -DENABLE_C_LOOP:BOOL=ON"
CXXFLAGS:remove:dm800 = "-DHDS_REQUIRE_JIT=1"
# Reteta pastreaza ${B} intre configurari (do_configure[cleandirs] = "", pentru reconstructii scurte), deci pe dm800 ramasesera
# din prima configurare (cu JIT) cache-ul CMake (CMAKE_CXX_FLAGS cu -DHDS_REQUIRE_JIT=1, scris CACHE fara FORCE) si antetele WTF
# copiate din sursa peticita: a doua proba cadea tot cu „#error HDS requested JIT ...” desi CXXFLAGS nu-l mai avea (bitbake -e).
# Daca ${B} vine de la configurarea cu JIT, il golim o data; dupa aceea configurarile raman incrementale.
do_configure:prepend:dm800() {
	if [ -f ${B}/CMakeCache.txt ] && grep -q "HDS_REQUIRE_JIT" ${B}/CMakeCache.txt; then
		bbnote "wpewebkit dm800: golesc ${B}, ramas de la configurarea cu JIT (MJT8)"
		find ${B} -mindepth 1 -delete
	fi
}
