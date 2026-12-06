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
RDEPENDS:${PN}:remove:spark = "python3-cryptography python3-pyopenssl"
# placa: antetele driverelor ST (stmfb, player2) pentru partile sh4 din enigma2 (C.3); --with-boxtype=${MACHINE} il pune deja reteta
DEPENDS:append:spark = " spark-driver-antete"
