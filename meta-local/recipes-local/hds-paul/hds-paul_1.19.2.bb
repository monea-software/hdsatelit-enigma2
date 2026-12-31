SUMMARY = "Vocea romaneasca Paul pentru citirea subtitrarilor, chiar pe receptor (RHVoice)"
DESCRIPTION = "PRP2112A (Eduard 21.12.2026 16:13): voce de barbat in limba romana, fara internet, usoara (16,5 MB, 40 MB memorie). \
Programul hds-paul tine vocea in memorie si vorbeste cu imaginea numai prin stdin/stdout. Pachet numai in feed: receptorul il aduce singur cand \
dublajul e pornit in romana (Components/HdsDublajPaul.py). Vocea: Paul Bogorin (vorbitorul), Stefan Moisei (limba romana si \
vocea), Zvonimir Stanecic (antrenarea), Tomasz Bilecki (egalizarea), CC-BY-SA 4.0. RHVoice: Olga Yakovleva si altii, \
LGPL-2.1-or-later; motorul HTS: GPL-2.0-or-later."
HOMEPAGE = "https://rhvoice.org"
LICENSE = "GPL-2.0-or-later & LGPL-2.1-or-later & CC-BY-SA-4.0"
LIC_FILES_CHKSUM = "file://LICENSE.md;md5=b234ee4d69f5fce4486a80fdaf4a4263 \
                    file://data/languages/Romanian/LICENSE;md5=1803fa9c2c3ce8cb06b4861d75310742 \
                    file://data/voices/paul/license;md5=b296faaab9c17d5874fd17967df54736"
SRC_URI = "git://github.com/RHVoice/RHVoice.git;protocol=https;branch=master;name=rhvoice;destsuffix=rhvoice \
           git://github.com/RHVoice/romanian-bin.git;protocol=https;branch=main;name=romana;destsuffix=rhvoice/data/languages/Romanian \
           git://github.com/RHVoice/paul-ron.git;protocol=https;branch=main;name=paul;destsuffix=rhvoice/data/voices/paul \
           file://hds-paul.c file://Makefile file://mini"
SRCREV_rhvoice = "8a819d0b481bb40c4c62f5293d1997e5918625c9"
SRCREV_romana = "bc750da58f88ccaaf3518f4f76431579a638d322"
SRCREV_paul = "a8521acdd522153b07daab9c9176b7519302bb5a"
SRCREV_FORMAT = "rhvoice_romana_paul"
S = "${UNPACKDIR}/rhvoice"
B = "${WORKDIR}/build"

do_configure[noexec] = "1"
do_compile() {
    oe_runmake -f ${UNPACKDIR}/Makefile SRC=${S}/src HERE=${UNPACKDIR}
}
do_install() {
    install -d ${D}${bindir} ${D}${datadir}/hds-paul/languages/Romanian ${D}${datadir}/hds-paul/voices/paul/24000 ${D}${datadir}/licenses/hds-paul
    install -m 0755 ${B}/hds-paul ${D}${bindir}/
    for f in ${S}/data/languages/Romanian/*; do
        case "$f" in *.bak_*|*/LICENSE) continue ;; esac
        install -m 0644 "$f" ${D}${datadir}/hds-paul/languages/Romanian/
    done
    install -m 0644 ${S}/data/voices/paul/voice.info ${S}/data/voices/paul/voice.params ${D}${datadir}/hds-paul/voices/paul/
    install -m 0644 ${S}/data/voices/paul/24000/* ${D}${datadir}/hds-paul/voices/paul/24000/
    # the authors and the licences next to the voice
    install -m 0644 ${S}/data/voices/paul/README.md ${D}${datadir}/licenses/hds-paul/voce-Paul-CITESTE.md
    install -m 0644 ${S}/data/voices/paul/license ${D}${datadir}/licenses/hds-paul/voce-Paul-CC-BY-SA-4.0.txt
    install -m 0644 ${S}/data/languages/Romanian/LICENSE ${D}${datadir}/licenses/hds-paul/limba-romana-LGPL-2.1.txt
    install -m 0644 ${S}/LICENSE.md ${D}${datadir}/licenses/hds-paul/RHVoice-GPL-2.0.txt
}
FILES:${PN} = "${bindir}/hds-paul ${datadir}/hds-paul ${datadir}/licenses/hds-paul"
