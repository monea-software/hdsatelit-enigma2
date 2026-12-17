# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# SPK0512A (05.12.2026), pasul C.2, Galaxy Innovations S 8120 (masina spark, SH4).
# python3-cryptography NU se poate construi pentru sh4: reteta din openembedded-core (ae5cafacec) e „inherit pypi
# python_maturin cargo-update-recipe-crates”, deci cere Rust, iar Rust nu are tinta SuperH (LLVM n-are backend SH;
# rust-target-config.bbclass n-are sh4). python3-pyopenssl cere python3-cryptography (RDEPENDS in reteta lui), deci nici el.
# Functiile raman, cu rezerve facute in enigma2 (C.3, TODO din R/STADIU-SPK0512A.md), NU scoase:
#   - semnatura Ed25519 a actualizarilor (HdsSemnatura._ed25519): prin libcrypto (OpenSSL) cu ctypes, probata pe sh4 in C.1
#     (oe-build/sh4-musl/proba/proba-python.py, vectorul RFC 8032); fara ea actualizarile ar ramane FARA_VERIFICARE;
#   - certificatul HTTPS al interfetei web (HdsWebControl/https_web.py) si TLS-ul din twisted (pyOpenSSL): prin libcrypto /
#     programul openssl si ssl-ul din biblioteca Python.
# Pana la rezerve, imaginea spark nu se publica (actualizarile nesemnate nu se primesc).
RDEPENDS:${PN}:remove:spark = "python3-cryptography python3-pyopenssl python3-trio python3-future"
# RST0812A (08.12.2026): reteta are si `DEPENDS += "python3-cryptography"` (pentru ordinea constructiei si QA build-deps),
# deci pe spark tot se construia python3-cryptography si constructia cadea la libstd-rs do_rust_gen_targets („No rust target
# defined for sh4”, gis8120, 08.12 10:16). Iese si din DEPENDS, numai pe spark; pe celelalte masini ramane.
DEPENDS:remove:spark = "python3-cryptography"
# placa: antetele driverelor ST (stmfb, player2) pentru partile sh4 din enigma2 (C.3); --with-boxtype=${MACHINE} il pune deja reteta
DEPENDS:append:spark = " spark-driver-antete"

# Evita transformarile bazate pe aliasing care pot produce acces nealiniat pe SH4.
CFLAGS:append:sh4 = " -fno-strict-aliasing"
CXXFLAGS:append:sh4 = " -fno-strict-aliasing"
# RST0812A (08.12.2026), marimea: radacina JFFS2 a lui gis8120 iesea 136 MiB fata de pragul de 104 (paza hdsflashmic, coada
# 08.12 18:56). Pe spark enigma2 pastreaza numai bytecode-ul (X.pyc refacut cu optimize=2, fara X.py) pentru modulele care nu
# sunt cerute dupa nume de fisier, iar tot bytecode-ul se compileaza fara coloanele din urmele erorilor (-X no_debug_ranges).
# Python-ul de pe receptor (peticul OE-Alliance use-legacy-path-for-pycs) foloseste X.pyc de langa X.py ca cache; modulele
# cerute dupa cale (spec_from_file_location, _langa, enigma2.sh, programul enigma2, HdsVpn._caleScript) raman cu X.py si cu
# X.pyc CHECKED_HASH (mkfs.jffs2 --faketime pune data 0, deci un antet TIMESTAMP ar fi rescris pe flash la primul import).
# Din alte pachete: HdsLimbiFeed.py (pkg_postinst-ul retetei) si HdsParteaDoua.py
# (hdsatelit-partea-doua). Regula si lista: files/hds-py-numai-pyc.py. Castig pe 0.8.0, comprimat ca JFFS2: ~7,5 MiB de .py
# + ~1,9 MiB din docstringuri (runda 1), apoi ~6,5 MiB (runda 2: lista mai stramta, fara coloane).
# python3-trio si python3-future: in RDEPENDS numai pentru pluginurile altora (codul imaginii nu le importa); un plugin care le
# cere le aduce din feed la instalare. Pe spark nu intra in imagine (~1,3 MiB).
FILESEXTRAPATHS:prepend:spark := "${THISDIR}/files:"
SRC_URI:append:spark = " file://hds-py-numai-pyc.py"
# RST0812A (09.12.2026), proba 2 la Wlad: imaginea pornea pana la ecranul de pornire, apoi enigma2 iesea cu codul 1 si
# enigma2.sh facea /sbin/halt (standby adanc, ceasul pe afisaj; orice tasta de pe telecomanda = pornire de la zero). Doua
# greseli de musl in sursa lui enigma2 (si pe dm800, tot musl; de reparat in sursa pentru toate, vezi DE UNIT):
#  0001: libopen.so (LD_PRELOAD) citea in dlerror() eroarea lasata de FreeType (hb_version_atleast) si facea exit(1) la primul
#        socket() (eDVBCAHandler); probat cu qemu-sh4 pe biblioteca din imagine: dlsym esuat + socket() = cod 1;
#  0002: eEnv rezolva ${prefix}/${datadir}/${libdir} cu wordexp, pe care musl il refuza cu acolade (WRDE_BADCHAR): toate
#        caile ieseau goale (PYTHONPATH, pal.png, mytest.py, teme, fonturi). Acum le rezolva pe loc, fara shell.
SRC_URI:append:spark = " file://0001-libopen-sterge-dlerror-vechi-musl.patch file://0002-eenv-fara-wordexp-pe-musl.patch"
# Peticele locale trebuie sa poata actualiza pachetul construit din acelasi commit.
PR:append:spark = ".musl1"
# SPK0912S (09.12.2026), proba 3 la Wlad: prima pornire a lui enigma2 cadea cu semnalul 11, iar fisierul de cauza spunea
# numai "c++: semnalul 11, in" (pe sh4 bsod.cpp avea NO_OOPS_SUPPORT). 0003: pe __sh__ PC, PR, SP, registrii si adresa
# gresita (si_addr) din ucontext, descrise prin dladdr (biblioteca+deplasarea) in fisierul de cauza si in jurnalul caderii.
SRC_URI:append:spark = " file://0003-bsod-registrele-caderii-pe-sh4.patch"
do_install:append:spark() {
	${PYTHON} -X no_debug_ranges ${UNPACKDIR}/hds-py-numai-pyc.py ${D} ${libdir}/enigma2/python ${SOURCE_DATE_EPOCH} \
		HdsLimbiFeed.py HdsParteaDoua.py
}
# (python3-trio si python3-future sunt in randul RDEPENDS:${PN}:remove:spark de sus, un singur rand pentru variabila)
