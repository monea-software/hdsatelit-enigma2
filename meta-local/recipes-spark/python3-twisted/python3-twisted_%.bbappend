# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120 (masina spark: SH4, musl). Rust nu are tinta sh4 (LLVM n-are SuperH;
# rust-target-config.bbclass n-are sh4), deci tot ce cere libstd-rs cade: bitbake hdsatelit-image pe gis8120, 08.12 10:16,
#   ERROR: libstd-rs-1.99.0-r0 do_rust_gen_targets: No rust target defined for sh4
# Pe langa DEPENDS-ul lui enigma2-hdsatelit (recipes-spark/enigma2-hdsatelit), Rust venea prin python3-twisted:
#   - RDEPENDS:${PN}-conch = "... python3-bcrypt python3-cryptography ..." (meta-python): ambele cer Rust (python_setuptools3_rust,
#     python_maturin); bitbake construieste RDEPENDS-urile TUTUROR pachetelor retetei, chiar daca -conch nu intra in imagine;
#   - RDEPENDS:${PN}-core += "python3-service-identity" (meta-oe-alliance python3-twisted_%.bbappend), care cere python3-cryptography.
# Ce nu se pierde: codul imaginii nu foloseste twisted.conch (SSH), service_identity sau bcrypt; stratul cere numai -core si -web
# (packagegroups/hdsatelit-base.bb). service_identity verifica numai numele din certificatele TLS ale lui twisted, iar TLS-ul din
# twisted cere pyOpenSSL, scos deja pe spark (recipes-spark/enigma2-hdsatelit); fara el twisted merge, cu TLS-ul oprit, ca acum.
# -conch nu poate merge fara cryptography (twisted.conch.ssh il importa), deci iese si din pachetul meta python3-twisted (tras de
# python3-treq): nu ocupa loc degeaba in radacina JFFS2 de 119 MiB. Numai pe spark; pe celelalte masini reteta ramane neschimbata.
# Se pune la loc daca Rust primeste vreodata tinta sh4.
RDEPENDS:${PN}-conch:remove:spark = "python3-bcrypt python3-cryptography"
RDEPENDS:${PN}-core:remove:spark = "python3-service-identity"
RDEPENDS:${PN}:remove:spark = "${PN}-conch ${PN}-mail ${PN}-names ${PN}-pair ${PN}-runner ${PN}-words ${PN}-zsh"
# RST0812A (08.12.2026), marimea radacinii gis8120 (136 MiB fata de 104): din pachetul meta python3-twisted (tras de python3-treq)
# raman pe spark numai partile folosite (-core, -web, -protocols); -mail, -names, -pair, -runner, -words si -zsh nu le importa
# nimic din imagine (~0,8 MiB). treq foloseste numai twisted.web si twisted.internet.
# (in randul RDEPENDS:${PN}:remove:spark de sus, un singur rand pentru variabila)
