SUMMARY = "HDSatelit: serviciul local de traducere a subtitrarilor text (hds-traducator)"
DESCRIPTION = "Proces separat de enigma2 care traduce randurile subtitrarilor text (teletext, DVB text, fisiere \
SRT) cu modelele OPUS-MT convertite pentru CTranslate2 (int8, pachetele hds-traducere-model-*), pe socketul unix \
/tmp/hds-traducator.sock, un rand JSON pe cerere. Pornit la cerere de enigma2 (Components/HdsTraducereLocala.py), \
iese singur dupa --idle-exit secunde fara cereri, ca sa elibereze memoria. Leaga static CTranslate2 4.9.2 (MIT; ruy \
Apache-2.0, cpuinfo BSD-2-Clause, spdlog MIT) si sentencepiece 0.2.0 (Apache-2.0); enigma2 (GPL-2.0-only) vorbeste \
cu el numai prin socket. Numai pe ARM cu NEON: masurat pe SF8008 (HiSilicon 3798MV200, 4 x Cortex-A53) ~2,2 s pe un \
rand englezesc tradus in romana cu 2 fire; pe ZGEMMA H8.2H Plus (fara NEON) 60-200 s, deci acolo nu se construieste. \
Monea Software pentru HD Satelit."
LICENSE = "MIT & Apache-2.0 & BSD-2-Clause"
LIC_FILES_CHKSUM = "file://hds-traducator.cpp;beginline=3;endline=12;md5=c1e835ad7dea9a839f6476599934a2ef \
                    file://ct2/LICENSE;md5=d3fd51533b2da791cd8834be0c55459c \
                    file://ct2/third_party/ruy/LICENSE;md5=3b83ef96387f14655fc854ddc3c6bd57 \
                    file://ct2/third_party/ruy/third_party/cpuinfo/LICENSE;md5=cabca80e8e4a4bbe90e9a4b4ad53f5f4 \
                    file://ct2/third_party/spdlog/LICENSE;md5=bd5cc7fa6ff5ee46fc1047f0f0c895b7 \
                    file://sentencepiece-0.2.0/LICENSE;md5=3b83ef96387f14655fc854ddc3c6bd57"
PV = "1.0.0"
PR = "r0"

# CTranslate2 v4.9.2 si numai submodulele de care are nevoie pe procesor (ruy cu cpuinfo, spdlog), la commiturile
# din depozitul lui la eticheta v4.9.2 (git submodule status); cxxopts (CLI), cpu_features (x86_64), googletest,
# thrust si cutlass (CUDA) nu se aduc. sentencepiece 0.2.0: are protobuf-lite si .pb.cc gata facute (0.2.3 ruleaza
# la constructie protoc-ul compilat pentru tinta, ceea ce nu merge la compilarea incrucisata).
SRC_URI = "file://hds-traducator.cpp \
           file://CMakeLists.txt \
           git://github.com/OpenNMT/CTranslate2.git;protocol=https;nobranch=1;name=ct2;destsuffix=ct2 \
           git://github.com/google/ruy.git;protocol=https;nobranch=1;name=ruy;destsuffix=ct2/third_party/ruy \
           git://github.com/pytorch/cpuinfo.git;protocol=https;nobranch=1;name=cpuinfo;destsuffix=ct2/third_party/ruy/third_party/cpuinfo \
           git://github.com/gabime/spdlog.git;protocol=https;nobranch=1;name=spdlog;destsuffix=ct2/third_party/spdlog \
           git://github.com/google/sentencepiece.git;protocol=https;nobranch=1;name=spm;destsuffix=sentencepiece-0.2.0 \
           file://0001-armv7-nucleele-generice.patch;patchdir=ct2 \
           file://0002-cpuinfo-arm-e-armv7.patch;patchdir=ct2/third_party/ruy/third_party/cpuinfo"
SRCREV_ct2 = "270f605ba80d3c4dc5a73e6a40351420b3deab25"
SRCREV_ruy = "363f252289fb7a1fba1703d99196524698cb884d"
SRCREV_cpuinfo = "082deffc80ce517f81dc2f3aebe6ba671fcd09c9"
SRCREV_spdlog = "76fb40d95455f249bd70824ecfcae7a8f0930fa3"
SRCREV_FORMAT = "ct2"
# FIN1412A (15.12.2026): sentencepiece prin git, la commitul etichetei v0.2.0 (QA src-uri-bad oprea arhiva GitHub)
SRCREV_spm = "17d7580d6407802f85855d2cc9190634e2c95624"

S = "${UNPACKDIR}"

inherit cmake

# numai pe ARM cu NEON si pe AArch64
COMPATIBLE_HOST = "(arm|aarch64).*-linux.*"
python () {
    arh = d.getVar('TARGET_ARCH') or ''
    if arh.startswith('arm') and 'neon' not in (d.getVar('TUNE_FEATURES') or '').split():
        raise bb.parse.SkipRecipe('hds-traducator: ARM fara NEON (traducerea locala nu tine pasul acolo)')
}

# cpuinfo (din ruy) cheama syscall() fara declaratie pe gcc 14+: _GNU_SOURCE il declara din unistd.h
CFLAGS:append = " -D_GNU_SOURCE"
# FIN1412A (15.12.2026): CMake 4 din OE 6.0 refuza cmake_minimum_required < 3.5 (sentencepiece 0.2.0, canarul 0.8.1 18:55)
EXTRA_OECMAKE = "-DHDS_SPM_DIR=${S}/sentencepiece-0.2.0 -DHDS_CT2_DIR=${S}/ct2 -DCMAKE_POLICY_VERSION_MINIMUM=3.5"

do_configure:prepend() {
    if grep -q "$(printf '\r')" ${S}/hds-traducator.cpp ${S}/CMakeLists.txt; then
        bbfatal "hds-traducator: sursa are sfarsit de rand CRLF"
    fi
}

FILES:${PN} = "${bindir}/hds-traducator"
# modelele vin din feed, pe rand, dupa limba omului (Components/HdsTraducereLocala.py le instaleaza la cerere)
RRECOMMENDS:${PN} = ""
