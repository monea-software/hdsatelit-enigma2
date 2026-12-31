SUMMARY = "Sigla video HD Satelit, cu predarea decodorului inaintea interfetei"
LICENSE = "CLOSED"
PV = "1.0.0"
PACKAGE_ARCH = "${MACHINE_ARCH}"

# Nu exista modele activate fara redare/predare si timpi masurati pe hardware.
# Coordonatorul adauga profilul si dovada in acest JSON dupa poarta de proba.
HDS_SIGLA_ANIMATA_MODELE ?= "{}"
HDS_SIGLA_ANIMATA_FORMAT ?= "h264"
SRC_URI = "file://hds-sigla-animata file://bootvideo-hisi.mp4 file://bootvideo-bcm.m2v"
S = "${UNPACKDIR}"
RDEPENDS:${PN} = "enigma2-hdsatelit python3-core python3-fcntl python3-json python3-ctypes exteplayer3 showiframe"

inherit update-rc.d
INITSCRIPT_NAME = "hds-sigla-animata"
INITSCRIPT_PARAMS = "start 98 S . stop 01 0 6 ."

do_configure[noexec] = "1"
do_compile[noexec] = "1"

python do_install() {
    import json
    import os
    import shutil
    modele = json.loads(d.getVar('HDS_SIGLA_ANIMATA_MODELE'))
    if not isinstance(modele, dict):
        bb.fatal('HDS_SIGLA_ANIMATA_MODELE trebuie sa fie un obiect JSON')
    fmt = d.getVar('HDS_SIGLA_ANIMATA_FORMAT')
    if fmt not in ('h264', 'mpeg2'):
        bb.fatal('Format necunoscut pentru sigla animata')
    sursa = d.getVar('S')
    dest = d.getVar('D')
    share = dest + d.getVar('datadir')
    init = dest + d.getVar('sysconfdir') + '/init.d'
    os.makedirs(share + '/hdsatelit', exist_ok=True)
    os.makedirs(init, exist_ok=True)
    shutil.copyfile(sursa + '/hds-sigla-animata', init + '/hds-sigla-animata')
    os.chmod(init + '/hds-sigla-animata', 0o755)
    film = 'bootvideo.mp4' if fmt == 'h264' else 'bootvideo.m2v'
    sursa_film = 'bootvideo-hisi.mp4' if fmt == 'h264' else 'bootvideo-bcm.m2v'
    if os.path.getsize(sursa + '/' + sursa_film) >= 2000000:
        bb.fatal('Sigla animata depaseste 2 MB')
    shutil.copyfile(sursa + '/' + sursa_film, share + '/' + film)
    os.chmod(share + '/' + film, 0o644)
    with open(share + '/hdsatelit/sigla-animata.json', 'w') as f:
        json.dump({'versiune': 1, 'modele': modele}, f, sort_keys=True)
        f.write('\n')
    # Init-ul nu porneste nici macar Python daca nu exista un profil validat.
    if any(isinstance(p, dict) and p.get('validat') is True for p in modele.values()):
        with open(share + '/hdsatelit/sigla-animata.validee', 'w') as f:
            f.write('da\n')
}

CONFFILES:${PN} = "${datadir}/${@'bootvideo.mp4' if d.getVar('HDS_SIGLA_ANIMATA_FORMAT') == 'h264' else 'bootvideo.m2v'}"
FILES:${PN} = "${sysconfdir}/init.d/hds-sigla-animata ${datadir}/bootvideo.* ${datadir}/hdsatelit/sigla-animata.*"
