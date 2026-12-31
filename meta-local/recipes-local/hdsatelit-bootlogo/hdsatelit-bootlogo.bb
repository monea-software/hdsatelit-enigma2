SUMMARY = "Ecranele de pornire HD Satelit"
DESCRIPTION = "Imaginea afisata de enigma2.sh la pornire (/usr/share/backdrop.mvi) si galeria de ecrane gata \
facute, din care utilizatorul alege din meniu sau din interfata web. Pozele nu au text: randul cu siturile si \
versiunea imaginii le scrie interfata peste poza, la pornire. Monea Software pentru HD Satelit."
LICENSE = "CLOSED"
PV = "0.5.0"
PR = "r3"

SRC_URI = " \
    file://backdrop.mvi \
    file://ecrane.json \
    file://ecran-acuarela.mvi \
    file://ecran-antena.mvi \
    file://ecran-aurora.mvi \
    file://ecran-caledelactee.mvi \
    file://ecran-caprioara.mvi \
    file://ecran-cascada.mvi \
    file://ecran-catelus.mvi \
    file://ecran-circuit.mvi \
    file://ecran-cirese.mvi \
    file://ecran-craciun.mvi \
    file://ecran-desert.mvi \
    file://ecran-fibre.mvi \
    file://ecran-grila.mvi \
    file://ecran-hexagon.mvi \
    file://ecran-iarna.mvi \
    file://ecran-inel.mvi \
    file://ecran-lac.mvi \
    file://ecran-lalele.mvi \
    file://ecran-lavanda.mvi \
    file://ecran-munti.mvi \
    file://ecran-orbita.mvi \
    file://ecran-oktus-startup.mvi \
    file://ecran-orhidee.mvi \
    file://ecran-padure.mvi \
    file://ecran-particule.mvi \
    file://ecran-paste.mvi \
    file://ecran-pictura.mvi \
    file://ecran-pisoi.mvi \
    file://ecran-plaja.mvi \
    file://ecran-primavara.mvi \
    file://ecran-toamna.mvi \
    file://ecran-trandafiri.mvi \
    file://ecran-unde.mvi \
    file://ecran-valuri.mvi \
    file://ecran-vulpe.mvi \
    file://mici \
    "
S = "${UNPACKDIR}"

# Continutul pachetului de baza depinde de model si de varianta NAND/USB.
PACKAGE_ARCH = "${MACHINE_ARCH}"

python __anonymous() {
    import json
    import os
    cale = os.path.join(d.getVar('THISDIR'), 'files', 'ecrane.json')
    bb.parse.mark_dependency(d, cale)
    with open(cale, encoding='utf-8') as f:
        catalog = json.load(f)
    suplimente = []
    for ecran in catalog['ecrane']:
        nume = ecran['id']
        if nume == catalog['implicit']:
            continue
        pachet = 'hdsatelit-ecrane-pornire-' + nume
        suplimente.append(pachet)
        d.setVar('FILES:' + pachet, d.getVar('datadir') + '/hdsatelit/ecrane-pornire/' + nume + '.mvi')
        d.setVar('SUMMARY:' + pachet, 'Ecran de pornire HD Satelit: ' + ecran['ro'])
        # No RREPLACES for the files that were in ${PN} up to 0.5.0-r0 (PUB2112A, 22.12.2026): opkg 0.10 would remove the whole old
        # package when it installs the first screen, see enigma2-hdsatelit.bb. The update from the menu uses --force-overwrite; for the
        # start-up repair of the old interface the preinst of hdsatelit-watchdog must have run before (see its recipe).
        d.setVar('RDEPENDS:' + pachet, 'hdsatelit-watchdog (>= 0.1.0-r37)')
    d.prependVar('PACKAGES', ' '.join(suplimente) + ' ')
    d.setVar('HDS_ECRANE_SUPLIMENTARE', ' '.join(suplimente))
}

RDEPENDS:${PN} = "python3-core ${HDS_ECRANE_SUPLIMENTARE}"
RDEPENDS:${PN}:hdsflashmic = "python3-core"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

python do_install() {
    import glob
    import json
    import os
    import shutil
    sursa = d.getVar('S')
    galerie = d.getVar('D') + d.getVar('datadir') + '/hdsatelit/ecrane-pornire'
    os.makedirs(os.path.join(galerie, 'mici'), exist_ok=True)
    def copie(de_la, spre):
        shutil.copyfile(de_la, spre)
        os.chmod(spre, 0o644)
    copie(os.path.join(sursa, 'backdrop.mvi'), d.getVar('D') + d.getVar('datadir') + '/backdrop.mvi')
    copie(os.path.join(sursa, 'ecrane.json'), os.path.join(galerie, 'ecrane.json'))
    for cale in glob.glob(os.path.join(sursa, 'ecran-*.mvi')):
        copie(cale, os.path.join(galerie, os.path.basename(cale)[6:]))
    for cale in glob.glob(os.path.join(sursa, 'mici', '*.jpg')):
        copie(cale, os.path.join(galerie, 'mici', os.path.basename(cale)))
    with open(os.path.join(galerie, 'ecrane.json'), encoding='utf-8') as f:
        catalog = json.load(f)
    feed = {e['id']: 'hdsatelit-ecrane-pornire-' + e['id'] for e in catalog['ecrane']
            if e['id'] != catalog['implicit']}
    with open(os.path.join(galerie, 'feed.json'), 'w', encoding='utf-8') as f:
        json.dump(feed, f, sort_keys=True)
}

# Prima actualizare salveaza alegerea veche INAINTE ca opkg sa scoata fisierele
# mutate in suplimente. Copiile din setari nu apartin niciunui pachet.
# A damaged file of a start-up picture never stops the update of the receiver (RCA2212A A9): the picture of the image is shown.
pkg_preinst:${PN}() {
    [ -z "$D" ] || exit 0
    python3 - <<'PY' || rm -f /etc/enigma2/hdsatelit/ecrane-pastrate/*.nou
import json, os, re, shutil
base = '/etc/enigma2/hdsatelit'
try:
    with open(base + '/ecran-pornire-ales.json', encoding='utf-8') as f:
        ales = json.load(f)
    nume = ales.get('id', '')
    if ales.get('sursa') == 'galerie' and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,39}', nume):
        sursa = '/usr/share/hdsatelit/ecrane-pornire/' + nume + '.mvi'
        dosar = base + '/ecrane-pastrate'
        tinta = dosar + '/' + nume + '.mvi'
        if os.path.isfile(sursa) and not os.path.exists(tinta):
            if os.path.realpath(sursa) != os.path.abspath(sursa) or os.path.realpath(tinta) != os.path.abspath(tinta):
                raise OSError('Calea ecranului ales nu este sigura')
            os.makedirs(dosar, exist_ok=True)
            shutil.copyfile(sursa, tinta + '.nou')
            with open(tinta + '.nou', 'rb+') as f:
                os.fsync(f.fileno())
            os.replace(tinta + '.nou', tinta)
except FileNotFoundError:
    pass
PY
}

pkg_postinst:${PN}() {
    [ -z "$D" ] || exit 0
    python3 - <<'PY' || rm -f /usr/share/backdrop.mvi.nou
import hashlib, json, os, re, shutil
base = '/etc/enigma2/hdsatelit'
sursa = None
try:
    with open(base + '/sigle-pornire/alegeri.json', encoding='utf-8') as f:
        sigla = json.load(f).get('roles', {}).get('backdrop')
    if sigla:
        sha = sigla.get('sha256', '')
        if not re.fullmatch(r'[a-f0-9]{64}', sha):
            raise ValueError('Sigla aleasa nu este valida')
        sursa = base + '/sigle-pornire/alese/' + sha + '.mvi'
        with open(sursa, 'rb') as f:
            if hashlib.sha256(f.read()).hexdigest() != sha:
                raise ValueError('Sigla aleasa nu este intreaga')
except FileNotFoundError:
    pass
if sursa is None:
    try:
        with open(base + '/ecran-pornire-ales.json', encoding='utf-8') as f:
            ales = json.load(f)
        nume = ales.get('id', '')
        if ales.get('sursa') in ('galerie', 'propriu') and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,39}', nume):
            dosar = 'ecrane-pastrate' if ales['sursa'] == 'galerie' else 'ecrane-mele'
            sursa = base + '/' + dosar + '/' + nume + '.mvi'
    except FileNotFoundError:
        pass
if sursa and os.path.isfile(sursa):
    tinta = '/usr/share/backdrop.mvi'
    if os.path.realpath(sursa) != os.path.abspath(sursa) or os.path.realpath(tinta) != os.path.abspath(tinta):
        raise OSError('Calea ecranului ales nu este sigura')
    shutil.copyfile(sursa, tinta + '.nou')
    with open(tinta + '.nou', 'rb+') as f:
        os.fsync(f.fileno())
    os.replace(tinta + '.nou', tinta)
PY
}

FILES:${PN} = "${datadir}/backdrop.mvi ${datadir}/hdsatelit/ecrane-pornire"
