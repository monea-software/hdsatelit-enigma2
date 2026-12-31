# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# JLF1312A (13.12.2026, 0.8.2): serverul Jellyfin (GPLv2) pentru receptoarele cu sistem pe 64 de biti, ca pachet optional
# din feed (Meniu > Setari > Retea > Servere media > Filme). Construit DIN SURSA de noi, cu unealta
# lucru-sesiune/paralel-1111b/runda-0013/JLF1312A/jellyfin_din_sursa.sh (serverul cu `dotnet publish -r linux-arm64
# --self-contained`, interfata web jellyfin-web cu npm, comiterile in SURSE.txt din arhiva). In OE nu se poate construi
# .NET (nu exista SDK-ul pentru gazda in straturile noastre), deci reteta impacheteaza arhiva noastra; runtime-ul .NET e cel
# oficial Microsoft (MIT), venit prin `dotnet publish`.
# Pe ARM 32 de biti Jellyfin 10.11+ nu mai exista (echipa Jellyfin l-a scos), iar 10.10.7 nu porneste pe receptoarele
# noastre (masurat: .133 fara NEON = Illegal instruction, .122 = Bus error), deci COMPATIBLE_HOST = aarch64.
# Arhiva: HDS_JELLYFIN_DOSAR/jellyfin-server-${PV}-linux-arm64.tar.xz (local; se publica si langa sursele GPL ale feedului).
SUMMARY = "Jellyfin: serverul filmelor si al serialelor din casa (optional)"
HOMEPAGE = "https://jellyfin.org"
# Licente: Jellyfin GPL-2.0; runtime-ul .NET si SkiaSharp/HarfBuzzSharp (pachetele NuGet, cu bibliotecile native
# libSkiaSharp, libHarfBuzzSharp luate gata facute) MIT; Skia BSD-3-Clause; SQLitePCLRaw e_sqlite3 (SQLite) domeniu public.
LICENSE = "GPL-2.0-only & MIT & BSD-3-Clause & PD"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6 \
                    file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302 \
                    file://${COMMON_LICENSE_DIR}/BSD-3-Clause;md5=550794465ba0ec5312d6919e203a55f9 \
                    file://${COMMON_LICENSE_DIR}/PD;md5=b3597d12946881e13cb3b548d1173851"

HDS_JELLYFIN_DOSAR ??= "/oe/jlf1312a/jellyfin"
FILESEXTRAPATHS:prepend := "${HDS_JELLYFIN_DOSAR}:"
SRC_URI = "file://jellyfin-server-${PV}-linux-arm64.tar.xz;subdir=jf"
S = "${UNPACKDIR}/jf/jellyfin"

COMPATIBLE_HOST = "aarch64.*-linux"
INHIBIT_PACKAGE_STRIP = "1"
INHIBIT_SYSROOT_STRIP = "1"
INHIBIT_PACKAGE_DEBUG_SPLIT = "1"
EXCLUDE_FROM_SHLIBS = "1"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
	install -d ${D}${libdir}/jellyfin
	cp -R --no-preserve=ownership ${S}/. ${D}${libdir}/jellyfin/
	chmod 0755 ${D}${libdir}/jellyfin/jellyfin
	# programul se cauta in /usr/lib/jellyfin/jellyfin (hds-servere-media); /usr/lib e acelasi pe aarch64 (libdir = /usr/lib)
	if [ "${libdir}" != "/usr/lib" ]; then
		install -d ${D}/usr/lib
		ln -s ${libdir}/jellyfin ${D}/usr/lib/jellyfin
	fi
}

FILES:${PN} = "${libdir}/jellyfin /usr/lib/jellyfin"
# .NET deschide singur ICU si OpenSSL (dlopen), deci shlibdeps nu le vede; ffmpeg pentru coperti si transformare.
# r0: numele fara numar (libicuuc, libssl) au ramas asa in control, fiindca pkgdata lor nu era cerut: opkg nu le-ar fi gasit.
# r2: DEPENDS pe retetele lor aduce pkgdata, iar OE pune singur numele din feed (libicuuc78, libssl3, libz1).
DEPENDS = "icu openssl zlib ffmpeg"
# libicuuc78/libicui18n78/libstdc++6/libz1 dau Provides pe numele fara numar, deci opkg le gaseste; libssl3 nu da
# „libssl”: nu se cere (libssl3 e in toate imaginile aarch64, verificat pe manifestele 0.8.0 dreamone/dreamtwo).
RDEPENDS:${PN} = "hds-servere-media ffmpeg libicuuc libicui18n libstdc++ zlib"
INSANE_SKIP:${PN} = "already-stripped ldflags textrel file-rdeps libdir dev-so staticdev arch"
PR = "r4"
