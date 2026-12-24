SUMMARY = "HDSatelit: dictionarul cautarii din meniu (cum cauta oamenii setarile, in limbile meniului)"
DESCRIPTION = "Pentru fiecare meniu, intrare de meniu, rand de setari si raspuns la problemele dese al imaginii: frazele \
cu care il cauta oamenii (sinonime, numele folosite pe alte aparate, problema spusa in cuvinte), cate un fisier pe limba, \
deja normalizate. Le citeste a doua trecere a cautarii din „Cauta in meniu” (Components/HdsCautaSetari.py, pe televizor \
si in pagina web /search-settings): limba meniului, romana si engleza. Pachet separat de enigma2: cand se schimba \
frazele, vine prin feed fara o versiune noua a imaginii; fara el cautarea merge ca inainte. Datele din files/ le scrie \
dictionar_cautare.py, din uneltele noastre (nu se schimba de mana). Monea Software pentru HD Satelit."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
# PV = data la care s-au schimbat datele (AAAA.LL.ZZ, cu .N la a doua schimbare din aceeasi zi); il scrie
# dictionar_cautare.py, numai cand amprenta datelor de mai jos nu mai e aceeasi (nu se schimba de mana)
# amprenta datelor: 3724561b6568465293e7681b08e859ddf2d8a9e92343c797cf0b4bcf12162626
PV = "2026.12.05.2"
PR = "r0"

LIMBI_DICTIONAR = "ro en de fr es it pt nl pl cs hu ru uk tr ar"
# aceleasi limbi ca LIMBI_DICTIONAR, scrise de mana (ca la hdsatelit-ajutor)
SRC_URI = "file://ro.json file://en.json file://de.json file://fr.json file://es.json file://it.json file://pt.json \
           file://nl.json file://pl.json file://cs.json file://hu.json file://ru.json file://uk.json file://tr.json \
           file://ar.json file://verifica_dictionar.py"
S = "${UNPACKDIR}"

inherit allarch

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${datadir}/hdsatelit-cauta-dictionar
    for l in ${LIMBI_DICTIONAR}; do
        install -m 0644 ${S}/$l.json ${D}${datadir}/hdsatelit-cauta-dictionar/$l.json
    done
    # paza: fiecare fisier e JSON valid, cu versiunea retetei si limba lui, chei stabile si fraze normalizate; altfel
    # constructia se opreste. verifica_dictionar.py nu se instaleaza.
    python3 ${S}/verifica_dictionar.py ${D}${datadir}/hdsatelit-cauta-dictionar "${PV}" ${LIMBI_DICTIONAR} || bbfatal "hdsatelit-cauta-dictionar: datele nu sunt bune"
}

FILES:${PN} = "${datadir}/hdsatelit-cauta-dictionar"
