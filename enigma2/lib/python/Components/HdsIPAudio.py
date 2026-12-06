# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Instalarea la cerere a pachetului oficial IPAudioPro, direct de la autor, TV si web.

Pachetul se instaleaza NESCHIMBAT: imaginea nu atinge plugin.py si nici alt fisier al lui (/etc/enigma2/IPAudioPro.json),
nu il pune in imagine si nici in feedul nostru (licenta autorului din 02.12.2026 nu da voie la modificari sau la
redistribuire; regula lui Eduard: pluginurile altora nu le modificam). Daca pluginul nemodificat nu merge, se repara
imaginea (de pilda eNavigation::instance in enigma2, setQpipMode pe serviciu, libswresample incarcata inainte in
Components/HdsAdaptariPluginuri._pregatesteIPaudio), nu pluginul."""
import builtins
import hashlib
import os
import sys
import tempfile
from urllib.request import urlopen

PACHET = 'enigma2-plugin-extensions-ipaudiopro'
DEPENDINTE = 'enigma2-plugin-extensions-ipaudio-dependinte'
SURSA = 'IPAudioPro (autor)'
REV = '19fa20f7efb2df7a8b44b9cc4d74b4742d072ff4'
VERSIUNE = '2.5'
BAZA = 'https://raw.githubusercontent.com/zKhadiri/IPAudioPro-Releases-/' + REV
# Pachete oficiale py3.14 / FFmpeg9, verificate la 05.12.2026 (2.5; pe 02.12 autorul a refacut depozitul si 2.0 nu mai
# exista, adresa ei dadea 404). 2.5 cere eNavigation::instance din enigma2 (lib/nav/core.h). Nu sunt republicate in feed.
PACHETE = {
    'aarch64': ('aarch64', '102e799713eb3d5a9fb50f8f87f2f42f48b313ce14c0ec31ab2597fca0ab15f0', 1162766),
    'armv7ahf-neon': ('arm', '43ec7fc9022a7bcd9851166fb56732644b27a3e3b6ef4e0a313cf7f6e53b34fc', 1174834),
    'cortexa15hf-neon-vfpv4': ('arm', '8a0ffed35969ff67380e08b49d2a3305243928c9421d34c7bdc5fc62ed8f738e', 1174414),
    'cortexa7hf-vfp': ('arm', '395788801cbe1ad39a92b8a0703abbabd7b46279ccffeb84395b45bb90003709', 1171776),
    'cortexa9hf-neon': ('arm', '7acd816e7687c8b3bfa4a94208f97700f8a39f206be210b4c7ed53f43353812b', 1174898),
    'mips32el': ('mipsel', '644eb9637b403a89d5281d0c30d3147ab02a5eeb692ff985b73cc38f7e7a308e', 1210042),
}


def N_(text):
    return text


TEXT_PLUGIN = N_('Instalează pluginul oficial al autorului pentru sunet Internet peste canalul TV. Necesită o repornire a interfeței.')
TEXT_COMPONENTE = N_('Componentele audio IPAudioPro')
TEXT_NOTA = N_('Pachet proprietar, descărcat direct de la autor.')


def oferta(arh):
    folder, sha, marime = PACHETE[arh]
    nume = '%s_%s_%s_py3.14_ff9.0.ipk' % (PACHET, VERSIUNE, arh)
    return {'arhitectura': arh, 'sha256': sha, 'marime': marime,
            'url': BAZA + '/v' + VERSIUNE + '/python3.14/' + folder + '/' + nume}


def completeazaCatalog(catalog, fabrica, radacina='/', versiune=None):
    """Catalog local, fara cereri de retea; aceeasi intrare pe receptor si /extensions."""
    if tuple((versiune or sys.version_info)[:2]) != (3, 14):
        return
    if not os.path.exists(os.path.join(radacina, 'usr/lib/libavcodec.so.63')):
        return
    arh = [a for a in catalog.configurare.arhitecturi if a in PACHETE]
    if not arh:
        return
    arh = max(arh, key=lambda a: catalog.configurare.arhitecturi[a])
    p = catalog._toate.get(PACHET)
    if p is not None and (p.instalat or p.disponibil):
        return
    p = p or fabrica(PACHET)
    p.versiune, p.arhitectura = VERSIUNE, arh
    p.marime = PACHETE[arh][2]
    p.marime_instalat = 6 * 1024 * 1024
    p.sursa, p.depinde = SURSA, [DEPENDINTE]
    p.texte('IPAudioPro', getattr(builtins, '_', lambda text: text)(TEXT_PLUGIN))
    catalog._toate[PACHET] = p
    catalog.pachete[PACHET] = p


def plan(pachet, traducere=lambda t: t):
    t = traducere
    return {'fel': 'instaleaza', 'titlu': t('Instalezi %s?') % 'IPAudioPro',
            'nume': 'IPAudioPro', 'subtitlu': '', 'icoana': 'extensii', 'buton': 'Instalează',
            'randuri': [(t('Versiune'), VERSIUNE), (t('Feed'), 'GitHub / zKhadiri'),
                        (t('Se mai instalează'), t(TEXT_COMPONENTE))],
            'nota': t(TEXT_NOTA),
            'notaCuloare': 'chihlimbar', 'externe': [(SURSA, BAZA)],
            'argumente': [], 'ipaudio': oferta(pachet.arhitectura), 'repornire': True,
            'pachete': [PACHET], 'tinte': [{'nume': PACHET, 'titlu': 'IPAudioPro', 'la': VERSIUNE,
                                          'de': pachet.versiune_instalata, 'acces': False}]}


def descarca(date, deschide=None, director=None, oprit=lambda: False):
    """Rulat pe lucrator. TLS, revizie si SHA fixate; nicio executie a installer.sh."""
    local = oferta(date['arhitectura'])
    if date != local:
        raise ValueError('IPAudioPro: oferta nu mai corespunde catalogului')
    fd, cale = tempfile.mkstemp(prefix='hds-ipaudio-', suffix='.ipk', dir=director or '/tmp')
    try:
        sha, total = hashlib.sha256(), 0
        with os.fdopen(fd, 'wb') as f, (deschide or urlopen)(local['url'], timeout=20) as r:
            while True:
                if oprit():
                    raise ValueError('IPAudioPro: descarcare anulata')
                bucata = r.read(65536)
                if not bucata:
                    break
                total += len(bucata)
                if total > local['marime']:
                    raise ValueError('IPAudioPro: marime diferita')
                sha.update(bucata)
                f.write(bucata)
        if total != local['marime'] or sha.hexdigest() != local['sha256']:
            raise ValueError('IPAudioPro: suma de verificare diferita')
        return cale
    except Exception:
        try:
            os.unlink(cale)
        except OSError:
            pass
        raise
