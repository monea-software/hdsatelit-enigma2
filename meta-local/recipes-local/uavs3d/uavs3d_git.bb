# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
SUMMARY = "uavs3d: decodorul AVS3 (IEEE 1857.10)"
HOMEPAGE = "https://github.com/uavs3/uavs3d"
LICENSE = "BSD-3-Clause"
LIC_FILES_CHKSUM = "file://COPYING;md5=6d76c6a0092b020f8077fd5c441b2d7b"

SRC_URI = "git://github.com/uavs3/uavs3d.git;protocol=https;branch=master file://0001-respect-toolchain.patch file://0003-fara-mesaj-pe-stdout.patch"
# MIPS opreste programul la citirile si scrierile nealiniate: 0002 numai acolo (pe ARM sursa ramane neschimbata).
SRC_URI:append:mipsarch = " file://0002-unaligned-bitstream.patch"
# Fisierele NEON .S nu au nota .note.GNU-stack, deci biblioteca cerea stiva executabila (GNU_STACK RWE); glibc 2.44
# refuza atunci dlopen ("cannot enable executable stack") si gst-libav nu se mai incarca deloc (niciun avdec_*,
# masurat pe .134 la 29.11). Stiva nu trebuie executabila: legam cu -z noexecstack.
LDFLAGS:append = " -Wl,-z,noexecstack"
PR = "r2"
# 0e20d2c (2025-08-26), probat de COD1
SRCREV = "0e20d2c291853f196c68922a264bcd8471d75b68"
PV = "1.2.0+git"

inherit cmake pkgconfig

# 10 biti: canalele DVB-I de proba sunt PQ10 / 10 biti; CMakeLists cere cmake vechi
EXTRA_OECMAKE = "-DCOMPILE_10BIT=1 -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DBUILD_SHARED_LIBS=ON"

do_configure:prepend() {
    (cd ${S} && sh ./version.sh)
}

# NEON este decis de masina OE, niciodata de simpla denumire arm.
EXTRA_OECMAKE += "-DHDS_ARM_NEON=${@bb.utils.contains('TUNE_FEATURES', 'neon', 'ON', 'OFF', d)}"
# PCP1312A 15.12 (Eduard, NOTA 12:43): si pe HD Satelit OS (x86-64); upstream are ramura x86 (C generic + SSE/AVX2)
COMPATIBLE_HOST = "(arm|aarch64|mips|x86_64).*-linux"
# Upstream instaleaza biblioteca comuna fara numar SONAME.
SOLIBS = ".so"
FILES_SOLIBSDEV = ""
