SUMMARY = "HDSatelit: modelele OPUS-MT pentru traducerea subtitrarilor pe receptor (hds-traducator)"
DESCRIPTION = "Modelele de traducere OPUS-MT (Helsinki-NLP, Universitatea din Helsinki, CC-BY 4.0) din engleza in \
romana, franceza, italiana si araba, convertite la constructie pentru CTranslate2 (int8, ~70-85 MB fiecare), in \
/usr/share/hds-traducere/<pereche>. Fiecare pereche e pachet separat (hds-traducere-model-<pereche>), numai in feed: \
receptorul il aduce singur cand omul alege traducerea „Pe receptor” (Components/HdsTraducereLocala.py). Greutatile \
originale Marian sunt luate de la adresele oficiale OPUS-MT (sha256 fix) si convertite cu convertorul din pachetul \
ctranslate2 4.9.2 (roata oficiala de pe PyPI pentru python3-native, numai la constructie), fara torch. Calitatea pe \
60 de propozitii FLEURS (fascicul 1, 05.12.2026): en-ro BLEU 32,7, en-fr 50,8, en-it 26,7, en-ar 17,9 (chrF 51,0)."
HOMEPAGE = "https://github.com/Helsinki-NLP/Opus-MT"
LICENSE = "CC-BY-4.0"
LIC_FILES_CHKSUM = "file://en-ro/LICENSE;md5=3e19557ffd5cbc68a1fd63ac8d687a95 \
                    file://en-fr/LICENSE;md5=3e19557ffd5cbc68a1fd63ac8d687a95 \
                    file://en-it/LICENSE;md5=3e19557ffd5cbc68a1fd63ac8d687a95 \
                    file://en-ar/LICENSE;md5=3e19557ffd5cbc68a1fd63ac8d687a95"
PV = "1.0.0"
PR = "r0"

OPUS = "https://object.pouta.csc.fi"
SRC_URI = "${OPUS}/OPUS-MT-models/en-ro/opus-2019-12-18.zip;name=enro;subdir=en-ro;downloadfilename=opus-mt-en-ro-opus-2019-12-18.zip \
           ${OPUS}/OPUS-MT-models/en-fr/opus-2020-02-26.zip;name=enfr;subdir=en-fr;downloadfilename=opus-mt-en-fr-opus-2020-02-26.zip \
           ${OPUS}/OPUS-MT-models/en-it/opus-2019-12-04.zip;name=enit;subdir=en-it;downloadfilename=opus-mt-en-it-opus-2019-12-04.zip \
           ${OPUS}/Tatoeba-MT-models/eng-ara/opus+bt-2021-04-13.zip;name=enar;subdir=en-ar;downloadfilename=opus-mt-en-ar-opus-bt-2021-04-13.zip \
           https://files.pythonhosted.org/packages/ed/36/4f4b679dbf6fa8c14b805b77c097964b47399cafc017d5a2cc6ad2d26b29/ctranslate2-4.9.2-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl;name=ct2;unpack=0;downloadfilename=ctranslate2-4.9.2-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"
SRC_URI[enro.sha256sum] = "e2cf5ec4618b02c6bfa713a25df09b95a3d43d6e3b84478cf5087a76d44ca883"
SRC_URI[enfr.sha256sum] = "fd2431cea589bf136f11a7428f6f84ba960ce42c3e3f5009deef9e10a766d395"
SRC_URI[enit.sha256sum] = "71089b560928313b2177cfcdd8c9ffe7d4087621d02dd89c4dee1d20c4a8ae30"
SRC_URI[enar.sha256sum] = "cac8acad75d888ced1baa96e838fe12177ad975a194e32a3120fffdcb5f88df8"
SRC_URI[ct2.sha256sum] = "81d33ffa285c16ae5e3525d800b2c8227163b1e5ffe685416afa11b653e4aba5"

S = "${UNPACKDIR}"
# FIN1412A (15.12.2026): B separat de S: do_compile face rm -rf ${B}/<pereche>, iar cu B = S (implicit) stergea chiar
# modelul despachetat inaintea conversiei (canarul 0.8.1 19:03: en-ro/decoder.yml lipsa)
B = "${WORKDIR}/build-modele"

inherit allarch python3native
DEPENDS = "python3-numpy-native python3-pyyaml-native unzip-native"

# perechile si prefixul de limba cerut de modelul cu mai multe tinte (en-ar: >>ara<<; il pune
# Components/HdsTraducereLocala.PERECHI, aici numai se scrie in fisierul hds-pereche.json al modelului)
HDS_PERECHI = "en-ro en-fr en-it en-ar"

do_configure[noexec] = "1"

do_compile() {
    mkdir -p ${B}
    rm -rf ${B}/py
    mkdir -p ${B}/py
    unzip -q -o ${UNPACKDIR}/ctranslate2-4.9.2-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl -d ${B}/py
    for p in ${HDS_PERECHI}; do
        rm -rf ${B}/$p
        PYTHONPATH=${B}/py ${PYTHON} -c "import sys; from ctranslate2.converters import OpusMTConverter; \
OpusMTConverter(sys.argv[1]).convert(sys.argv[2], quantization='int8', force=True)" ${S}/$p ${B}/$p
        for f in source.spm target.spm LICENSE README.md; do
            cp ${S}/$p/$f ${B}/$p/$f
        done
        prefix=""
        [ "$p" = "en-ar" ] && prefix=">>ara<<"
        printf '{"pereche": "%s", "prefix": "%s", "licenta": "CC-BY-4.0", "autor": "Helsinki-NLP / OPUS-MT"}\n' "$p" "$prefix" > ${B}/$p/hds-pereche.json
    done
}

do_install() {
    for p in ${HDS_PERECHI}; do
        install -d ${D}${datadir}/hds-traducere/$p
        for f in model.bin config.json shared_vocabulary.json source.spm target.spm LICENSE README.md hds-pereche.json; do
            install -m 0644 ${B}/$p/$f ${D}${datadir}/hds-traducere/$p/$f
        done
    done
}

python () {
    pn = d.getVar('PN')
    pkgs = []
    for p in d.getVar('HDS_PERECHI').split():
        pk = 'hds-traducere-model-' + p
        pkgs.append(pk)
        d.setVar('FILES:' + pk, '${datadir}/hds-traducere/' + p)
        d.setVar('SUMMARY:' + pk, 'Modelul OPUS-MT %s (CTranslate2 int8) pentru traducerea subtitrarilor pe receptor' % p)
        d.setVar('LICENSE:' + pk, 'CC-BY-4.0')
    d.setVar('PACKAGES', pn + ' ' + ' '.join(pkgs))
}

ALLOW_EMPTY:${PN} = "1"
FILES:${PN} = ""
