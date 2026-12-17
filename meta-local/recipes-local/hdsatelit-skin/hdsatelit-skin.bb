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
PR = "r3.hds1"
PR:append = ".prm2pal1.tdn3badge1.tdn3bara1.tdn3bprev1"
PR:append = ".tdn8pro1"
# THM0112A: a treia tema, Simplu (skin_simplu.xml, tema/simplu.jpg) si alegerea temei cu trei cartonase
PR:append = ".thm0112a1"
# THM0112B si THM0212A: randuri-card, chenarul randului ales, tastatura cu taste mari, PIN-ul in casute, a doua bara
PR:append = ".thm0212a1"
# UNI0212B (Actualizarea 5): ecranul YouTubeMain (TDN5 6c9f9a0bf, YouTube lizibil) era numai in copia skinului din
# depozitul imaginii, deci nu ajungea pe receptor; acum e si in skin.xml al pachetului (si in Simplu, prin unealta)
PR:append = ".uni6yt1"
# PYC1512A (15.12.2026): .py din pachet aveau alta data decat antetul .pyc (cursa SOURCE_DATE_EPOCH la ambalare);
# pachetul refacut are alti octeti, deci nume nou, ca opkg sa-l ia peste 0.8.1-r3 rau (.122/.133)
PR:append = ".pyc1512a"
# Geometria codecului din tema Pro trebuie sa ajunga si la pachetele actualizate.
PR:append = ".egl0312a1"

# arborele de instalare al skinului (dosarul skin/usr al sursei), pus sau montat doar-citire in /hds/skin;
# o cale file:// absoluta se despacheteaza cu tot cu cale, deci sursa ajunge in skin/hds/skin
SRC_URI = "file:///hds/skin;subdir=skin"
S = "${UNPACKDIR}/skin/hds/skin"

inherit allarch python3native

# Acelasi compilator ca pentru programul imaginii. Sursele temei ramaneau
# fara .pyc si se compilau pe flash dupa instalare sau actualizare.
FILESEXTRAPATHS:prepend := "${THISDIR}/../enigma2-hdsatelit/files:"
SRC_URI += " file://hds-pyc-pornire.py"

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
    find ${D} -type d -exec chmod 0755 {} +
    find ${D} -type f -exec chmod 0644 {} +
}

# PYC1512A: a treia valoare e limita SOURCE_DATE_EPOCH_FALLBACK; data din pachet e EPOCA_PYC fixa (vezi scriptul).
do_install:append() {
    ${PYTHON} ${UNPACKDIR}/hds-pyc-pornire.py ${D} ${libdir}/enigma2/python ${SOURCE_DATE_EPOCH_FALLBACK} ${PYTHON_BASEVERSION}
}

FILES:${PN} = "${datadir}/enigma2/HDSatelit ${libdir}/enigma2/python"
# componentele Python ale skinului (HdsCommon) folosesc json
RDEPENDS:${PN} = "enigma2-hdsatelit python3-json"
