# OCR general si hds-ocr folosesc aceeasi biblioteca, in procese separate.
# Pastram un singur fir pentru subtitrari. Capabilitatile OCR nu sunt servicii:
# ScrollView se conecteaza/porneste numai cand este cerut explicit de depanare.
PR:append = ".tsf1012a"
EXTRA_OECONF += "--disable-openmp"
CPPFLAGS:append = " -DSCROLLVIEW_PATH=${datadir}/tessdata"

PACKAGECONFIG ??= "legacy graphics curl archive"
PACKAGECONFIG[legacy] = "--enable-legacy,--disable-legacy"
PACKAGECONFIG[graphics] = "--enable-graphics,--disable-graphics"
PACKAGECONFIG[curl] = "--with-curl,--without-curl,curl"
PACKAGECONFIG[archive] = "--with-archive,--without-archive,libarchive"

# Java este optional si NU intra in dependintele bibliotecii/hds-ocr.
# Activarea cere meta-java, openjdk-8-native si openjre-8 cu AWT/X11.
# Java fara interfata grafica nu poate inlocui acest runtime.
PACKAGECONFIG[scrollview] = ",,openjdk-8-native"
HDS_SCROLLVIEW_JDK = "${STAGING_LIBDIR_NATIVE}/jvm/openjdk-8-native"
PACKAGES =+ "${@bb.utils.contains('PACKAGECONFIG', 'scrollview', '${PN}-scrollview', '', d)} ${@bb.utils.contains('PACKAGECONFIG', 'legacy', '${PN}-legacy-eng', '', d)}"
FILES:${PN}-scrollview = "${datadir}/tessdata/*.jar ${datadir}/tesseract/scrollview-licenses"
RDEPENDS:${PN}-scrollview = "${PN} (= ${EXTENDPKGV}) openjre-8"
ALLOW_EMPTY:${PN}-legacy-eng = "1"
RDEPENDS:${PN}-legacy-eng = "${PN} (= ${EXTENDPKGV}) tesseract-lang-eng"

# CLI tesseract este deja bin_PROGRAMS in reteta upstream. Modelele fast ale
# subtitrarii raman neschimbate; pentru OEM0 se instaleaza explicit modelul
# compatibil din tessdata (reteta tesseract-lang), nu tessdata_fast.
RRECOMMENDS:${PN}:remove = "tesseract-lang-eng"

HDS_SCROLLVIEW_URI = " \
    https://repo.maven.apache.org/maven2/org/piccolo2d/piccolo2d-core/3.0.1/piccolo2d-core-3.0.1.jar;name=svcore;unpack=0 \
    https://repo.maven.apache.org/maven2/org/piccolo2d/piccolo2d-extras/3.0.1/piccolo2d-extras-3.0.1.jar;name=svextras;unpack=0 \
    https://repo.maven.apache.org/maven2/javax/xml/bind/jaxb-api/2.3.1/jaxb-api-2.3.1.jar;name=svjaxb;unpack=0 \
    https://repo.maven.apache.org/maven2/org/piccolo2d/piccolo2d-core/3.0.1/piccolo2d-core-3.0.1-sources.jar;name=svsources;unpack=0 \
"
SRC_URI:append = "${@bb.utils.contains('PACKAGECONFIG', 'scrollview', d.getVar('HDS_SCROLLVIEW_URI'), '', d)}"
SRC_URI[svcore.sha256sum] = "9acad723136ddb996e96f5d488b9b046753a1d4c60ea639d5e3f9701deaf60ad"
SRC_URI[svextras.sha256sum] = "ba45f343e9ebc06c9b4ce165c8bb539b11cbf59e93d1df48489ab173f74375a8"
SRC_URI[svjaxb.sha256sum] = "88b955a0df57880a26a74708bc34f74dcaf8ebf4e78843a28b50eae945732b06"
SRC_URI[svsources.sha256sum] = "6c1976aba3a5d9999f14d7fa19045ed04409364b8856f78e74a34d161c9ea515"
LICENSE:append = "${@bb.utils.contains('PACKAGECONFIG', 'scrollview', ' & BSD-3-Clause & CDDL-1.1', '', d)}"
LICENSE:${PN}-scrollview = "Apache-2.0 & BSD-3-Clause & CDDL-1.1"
LIC_FILES_CHKSUM:append = "${@bb.utils.contains('PACKAGECONFIG', 'scrollview', ' file://${UNPACKDIR}/hds-scrollview-licenses/PICCOLO.txt;md5=70d65bfe29dc840d4b63baf575f6f97e file://${UNPACKDIR}/hds-scrollview-licenses/JAXB.txt;md5=7860956fe015618df8ab3341afee8189', '', d)}"

python __anonymous () {
    if bb.utils.contains('PACKAGECONFIG', 'scrollview', True, False, d):
        if not bb.utils.contains('PACKAGECONFIG', 'graphics', True, False, d):
            bb.fatal('ScrollView necesita PACKAGECONFIG graphics')
        if not bb.utils.contains('DISTRO_FEATURES', 'x11', True, False, d):
            bb.fatal('ScrollView necesita X11 si openjre-8 cu AWT; runtime headless nu este suficient')
}

python do_unpack:append () {
    if bb.utils.contains('PACKAGECONFIG', 'scrollview', True, False, d):
        import pathlib
        import zipfile
        root = pathlib.Path(d.getVar('UNPACKDIR'))
        dest = root / 'hds-scrollview-licenses'
        dest.mkdir(exist_ok=True)
        with zipfile.ZipFile(root / 'piccolo2d-core-3.0.1-sources.jar') as jar:
            text = jar.read('org/piccolo2d/PCanvas.java')
            (dest / 'PICCOLO.txt').write_bytes(b''.join(text.splitlines(keepends=True)[:28]))
        with zipfile.ZipFile(root / 'jaxb-api-2.3.1.jar') as jar:
            (dest / 'JAXB.txt').write_bytes(jar.read('META-INF/LICENSE.txt'))
}

do_compile:append () {
    if ${@bb.utils.contains('PACKAGECONFIG', 'scrollview', 'true', 'false', d)}; then
        # Fara fetch-jars: toate dependintele sunt aduse/verificate de fetcher.
        install -d ${B}/java
        install -m 0644 ${UNPACKDIR}/piccolo2d-core-3.0.1.jar ${B}/java/
        install -m 0644 ${UNPACKDIR}/piccolo2d-extras-3.0.1.jar ${B}/java/
        install -m 0644 ${UNPACKDIR}/jaxb-api-2.3.1.jar ${B}/java/
        # Clasele upstream au aceeasi comanda javac; nu o lansam in paralel.
        oe_runmake -j1 -C ${B}/java JAVAC="${HDS_SCROLLVIEW_JDK}/bin/javac -source 8 -target 8" JAR=${HDS_SCROLLVIEW_JDK}/bin/jar ScrollView.jar
    fi
}

do_install:append () {
    if ${@bb.utils.contains('PACKAGECONFIG', 'scrollview', 'true', 'false', d)}; then
        install -d ${D}${datadir}/tessdata ${D}${datadir}/tesseract/scrollview-licenses
        install -m 0644 ${B}/java/ScrollView.jar ${B}/java/piccolo2d-core-3.0.1.jar ${B}/java/piccolo2d-extras-3.0.1.jar ${B}/java/jaxb-api-2.3.1.jar ${D}${datadir}/tessdata/
        install -m 0644 ${UNPACKDIR}/hds-scrollview-licenses/*.txt ${D}${datadir}/tesseract/scrollview-licenses/
        install -m 0644 ${S}/LICENSE ${D}${datadir}/tesseract/scrollview-licenses/TESSERACT.txt
    fi
}
