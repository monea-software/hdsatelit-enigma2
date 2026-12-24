SUMMARY = "Skinul HDSatelit"
DESCRIPTION = "Skinul HDSatelit pentru enigma2 (1920x1080), cu fonturile si componentele lui Python. Monea Software pentru HD Satelit."
LICENSE = "CLOSED"
# Versiunea temei urca odata cu imaginea (0.7.5 si mai departe), ca o tema noua sa ajunga si prin actualizarea din meniu:
# opkg ia numai o versiune mai mare, iar pana la 0.7.4 versiunea era fixa ("0.1.0"), deci receptoarele actualizate din meniu
# pastrau tema veche. 0.7.5-r0 e mai nou decat 0.1.0-r0 si decat 0.1.0-r0.hdsN (actualizarile 0.6.x). Nimeni nu cere tema
# cu o versiune anume (hdsatelit-base o cere fara versiune).
PV = "${DISTRO_VERSION}"
# PR: urcat la fiecare actualizare din meniu cu aceeasi versiune a imaginii (opkg nu ia acelasi PV-PR); r1 = actualizarea 0.7.5 (2), 15.11.2026
# UPD2 (28.11.2026): r2 = Actualizarea 2 de 0.8.0: skin.xml cu schimbarile de tema facute numai in imagine-mica-075 (HDSatelit/skin.xml):
# LOC1 21bcc6712, FX4 1ae572237, FX1 00a1539d8 si f53b019d9 (codecul, procesorul/memoria/temperatura in bara), DAB1 de23a8a7c si fd4a50318;
# 0.8.0-r1 publicat (din stratul lantului a0b0aaba) nu le avea, deci bifele din meniu nu aratau nimic (AS276).
# UPD3: r3 include HdsVremea si indiciile tastaturii din e5ab38fc9/cf98d0ba9.
# Lista meteo pastreaza cele 6 optiuni actuale; OSD este generat de cod dupa zile si scara, fara un ecran static in tema.
# PUB2112A (22.12.2026): r4 instead of the row of suffixes. Version and revision had 130 characters, the feed takes at most 128
# (feed_actualizare._VERSIUNE), so the four themes were refused and no 0.8.2 feed could be made. PV 0.8.2 is newer than every
# published theme, and r4 is newer than the r3... of the test images. A new change adds ONE to the number, not a suffix.
PR = "r4"
# THM0112A: a treia tema, Simplu (skin_simplu.xml, tema/simplu.jpg) si alegerea temei cu trei cartonase
# THM0112B si THM0212A: randuri-card, chenarul randului ales, tastatura cu taste mari, PIN-ul in casute, a doua bara
# UNI0212B (Actualizarea 5): ecranul YouTubeMain (TDN5 6c9f9a0bf, YouTube lizibil) era numai in copia skinului din
# depozitul imaginii, deci nu ajungea pe receptor; acum e si in skin.xml al pachetului (si in Simplu, prin unealta)
# PYC1512A (15.12.2026): .py din pachet aveau alta data decat antetul .pyc (cursa SOURCE_DATE_EPOCH la ambalare);
# pachetul refacut are alti octeti, deci nume nou, ca opkg sa-l ia peste 0.8.1-r3 rau (.122/.133)
# Geometria codecului din tema Pro trebuie sa ajunga si la pachetele actualizate.
# MNV1812B: Aspectul ecranelor cu poza mare si centrata, doua poze (meniul si bara canalului) pentru HDSatelit, in engleza
# STU2112A (0.8.2): one bump for the Pro bar (FAW1612N, FAX1612Q, FAJ1612P), the two optional themes (FAV2012E) and the separate
# 2K artwork (NMC2012A). It stays at the END: ".nmc1" in the middle sorted below the published ".prm2pal1" (opkg compares letters).

# arborele de instalare al skinului, montat doar-citire de oe.sh din hdsatelit-unelte/receptor/skin/src/usr;
# o cale file:// absoluta se despacheteaza cu tot cu cale, deci sursa ajunge in skin/hds/skin
SRC_URI = "file:///hds/skin;subdir=skin"
S = "${UNPACKDIR}/skin/hds/skin"

inherit allarch python3native

# Acelasi compilator ca pentru programul imaginii. Sursele temei ramaneau
# fara .pyc si se compilau pe flash dupa instalare sau actualizare.
FILESEXTRAPATHS:prepend := "${THISDIR}/../enigma2-hdsatelit/files:"
SRC_URI:append = " file://hds-pyc-pornire.py file://teme_feed.py file://HDS-Laguna.png file://HDS-Onix.png"

# Ship as optional allarch packages in the feed, outside the installed base skin.
PACKAGES += "enigma2-plugin-skins-hds-laguna enigma2-plugin-skins-hds-onix"
FILES:enigma2-plugin-skins-hds-laguna = "${datadir}/enigma2/HDS-Laguna"
FILES:enigma2-plugin-skins-hds-onix = "${datadir}/enigma2/HDS-Onix"
RDEPENDS:enigma2-plugin-skins-hds-laguna = "${PN}"
RDEPENDS:enigma2-plugin-skins-hds-onix = "${PN}"
SUMMARY:enigma2-plugin-skins-hds-laguna = "HD Satelit Laguna"
SUMMARY:enigma2-plugin-skins-hds-onix = "HD Satelit Onix"
DESCRIPTION:enigma2-plugin-skins-hds-laguna = "HD Satelit Laguna FHD"
DESCRIPTION:enigma2-plugin-skins-hds-onix = "HD Satelit Onix FHD"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${datadir}/enigma2 ${D}${libdir}/enigma2
    cp -R --no-preserve=ownership ${S}/share/enigma2/HDSatelit ${D}${datadir}/enigma2/
    if [ -d ${S}/lib/enigma2/python ]; then
        cp -R --no-preserve=ownership ${S}/lib/enigma2/python ${D}${libdir}/enigma2/
        find ${D}${libdir}/enigma2/python -name "__pycache__" -type d -prune -exec rm -rf {} +
        # Copiile din sursa se scot; compilatele pentru Python-ul imaginii se refac mai jos.
        find ${D}${libdir}/enigma2/python -name "*.pyc" -type f -delete
        # do_rootfs esua (20.09.2026): Components/Converter/Hds*.py (47 fisiere) sunt o COPIE VECHE,
        # ramasa in arborele skinului dintr-o vreme cand codul convertoarelor traia aici; codul CHIAR
        # intretinut acum e in hdsatelit-image/lib/python/Components/Converter/ (Makefile.am il instaleaza
        # deja prin reteta enigma2-hdsatelit, de care skinul depinde oricum -- vezi RDEPENDS mai jos), ultima
        # modificare 17.09 acolo fata de 15.09 aici, cu imbunatatiri reale (identificare Amiko Viper 4K,
        # tratare erori la numarul de clienti de flux) absente in copia asta. Cele doua retete instalau
        # amandoua acelasi loc (${libdir}/enigma2/python/Components/Converter/...), ceea ce facea do_rootfs
        # sa esueze la revendicarea fisierelor. Skinul insusi nu are nimic altceva sub Components/ (verificat:
        # doar Converter/Hds*.py existau acolo) -- Plugins/Extensions/HdsSkinSetari/ (singurul cod Python
        # skin-specific real) ramane instalat normal, neatins de linia de mai jos.
        rm -rf ${D}${libdir}/enigma2/python/Components
    fi
    root="${D}${datadir}/enigma2"
    ${PYTHON} ${UNPACKDIR}/teme_feed.py "$root/HDSatelit" "$root"
    # Reference the shared fonts and graphics without duplicating them in flash.
    for theme in HDS-Laguna HDS-Onix; do
        for item in "$root"/HDSatelit/*; do
            case "$item" in */prev.png|*.xml) continue ;; esac
            ln -s "../HDSatelit/$(basename "$item")" "$root/$theme/"
        done
    done
    find ${D} -type d -exec chmod 0755 {} +
    find ${D} -type f -exec chmod 0644 {} +
}

# PYC1512A: a treia valoare e limita SOURCE_DATE_EPOCH_FALLBACK; data din pachet e EPOCA_PYC fixa (vezi scriptul).
do_install:append() {
    ${PYTHON} ${UNPACKDIR}/hds-pyc-pornire.py ${D} ${libdir}/enigma2/python ${SOURCE_DATE_EPOCH_FALLBACK} ${PYTHON_BASEVERSION}
}

# Separate high-resolution artwork so a 128 MiB Solo can install it on external storage.
PACKAGES =+ "${PN}-2k"
FILES:${PN}-2k = "${datadir}/enigma2/HDSatelit/2k"
# PUB2112A: the preinst of hdsatelit-watchdog must run before the first package with files that moved (see its recipe)
RDEPENDS:${PN}-2k = "hdsatelit-watchdog (>= 0.1.0-r37)"
# The files moved out of ${PN}. No RREPLACES for that (PUB2112A, 22.12.2026): opkg 0.10 would remove the whole old ${PN} when it installs
# this package, see enigma2-hdsatelit.bb. "file already provided by hdsatelit-skin" stops only an opkg without --force-overwrite,
# which every update from the menu has.
FILES:${PN} = "${datadir}/enigma2/HDSatelit ${libdir}/enigma2/python"
# componentele Python ale skinului (HdsCommon) folosesc json
RDEPENDS:${PN} = "enigma2-hdsatelit python3-json"
