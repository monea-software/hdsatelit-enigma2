# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Instalarea la cerere a pachetului oficial IPAudioPro, direct de la autor, TV si web."""
import ast
import builtins
import hashlib
import json
import os
import shutil
import sys
import tempfile
from urllib.request import urlopen

PACHET = 'enigma2-plugin-extensions-ipaudiopro'
DEPENDINTE = 'enigma2-plugin-extensions-ipaudio-dependinte'
SURSA = 'IPAudioPro (autor)'
REV = 'da60dc4849da76ae3c343e9defc8df0d7ef7d105'
BAZA = 'https://raw.githubusercontent.com/zKhadiri/IPAudioPro-Releases-/' + REV
# Pachete oficiale py3.14 / FFmpeg9, verificate la 30.11.2026. Nu sunt republicate in feed.
PACHETE = {
    'aarch64': ('aarch64', 'e0815a1054233b6df5acd21b565760afce2618a2b579f32578591ff992b315ec', 1102844),
    'armv7ahf-neon': ('arm', 'c9b512b7975b2395458da3807911adde73a953a30341e4022e8e8698f3dd5cb7', 1114390),
    'cortexa15hf-neon-vfpv4': ('arm', '9308f3d957440f4db94d16dcb9048b02c1853225a03b4e92a8b9fde420eff53c', 1115018),
    'cortexa7hf-vfp': ('arm', '4ad403149c199d27fe351756d8aa8373dbb00b8668e426ecea48f812166ecc91', 1113924),
    'cortexa9hf-neon': ('arm', '69eefa20edb0baf2c6f6a433904b3311d59070e386e1955e154a61adb2d5db15', 1114290),
    'mips32el': ('mipsel', '53bd2b3215562f209fe1ea4fb45906fc2f1b177f591fbbae9727a7ab248d21e0', 1146750),
}


def N_(text):
    return text


TEXT_PLUGIN = N_('Instalează pluginul oficial al autorului pentru sunet Internet peste canalul TV. Necesită o repornire a interfeței.')
TEXT_COMPONENTE = N_('Componentele audio IPAudioPro')
TEXT_NOTA = N_('Pachet proprietar, descărcat direct de la autor. Setările tale Timeshift se păstrează.')


def oferta(arh):
    folder, sha, marime = PACHETE[arh]
    nume = '%s_2.0_%s_py3.14_ff9.0.ipk' % (PACHET, arh)
    return {'arhitectura': arh, 'sha256': sha, 'marime': marime,
            'url': BAZA + '/v2.0/python3.14/' + folder + '/' + nume}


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
    p.versiune, p.arhitectura = '2.0', arh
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
            'randuri': [(t('Versiune'), '2.0'), (t('Feed'), 'GitHub / zKhadiri'),
                        (t('Se mai instalează'), t(TEXT_COMPONENTE))],
            'nota': t(TEXT_NOTA),
            'notaCuloare': 'chihlimbar', 'externe': [(SURSA, BAZA)],
            'argumente': [], 'ipaudio': oferta(pachet.arhitectura), 'repornire': True,
            'pachete': [PACHET], 'tinte': [{'nume': PACHET, 'titlu': 'IPAudioPro', 'la': '2.0',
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


def _atomic(cale, text):
    fd, nou = tempfile.mkstemp(prefix='.hds-ipaudio-', dir=os.path.dirname(cale))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text)
        os.chmod(nou, os.stat(cale).st_mode & 0o777)
        os.replace(nou, cale)
    finally:
        if os.path.exists(nou):
            os.unlink(nou)


def pastreazaSetarile(radacina='/'):
    """Corecteaza numai fortarea Timeshift si exemplul invalid din pluginul instalat."""
    cale = os.path.join(radacina, 'usr/lib/enigma2/python/Plugins/Extensions/IPaudioPro/plugin.py')
    with open(cale, encoding='utf-8') as f:
        text = f.read()
    arbore = ast.parse(text)
    linii = text.splitlines(keepends=True)
    chei = ('config.timeshift.skipreturntolive', 'config.usage.timeshift_skipreturntolive')
    schimbat = False
    for nod in ast.walk(arbore):
        if isinstance(nod, ast.Assign) and isinstance(nod.value, ast.Constant) and nod.value.value is True:
            if len(nod.targets) == 1 and ast.unparse(nod.targets[0]) in tuple(k + '.value' for k in chei):
                for i in range(nod.lineno - 1, nod.end_lineno):
                    linii[i] = ' ' * nod.col_offset + 'pass\n' if i == nod.lineno - 1 else '\n'
                schimbat = True
    if schimbat:
        nou = ''.join(linii)
        ast.parse(nou)
        if not os.path.exists(cale + '.hds-original'):
            shutil.copy2(cale, cale + '.hds-original')
        _atomic(cale, nou)
    cale = os.path.join(radacina, 'etc/enigma2/IPAudioPro.json')
    if not os.path.isfile(cale):
        return
    with open(cale, encoding='utf-8') as f:
        date = json.load(f)
    streams = date.get('Playlist', {}).get('streams', [])
    rele = [s for s in streams if s.get('url') == 'http://streams-link']
    if rele:
        streams[:] = [s for s in streams if s not in rele]
        url = 'https://icecast.radiofrance.fr/fip-hifi.aac'
        if not any(s.get('url') == url for s in streams):
            streams.append({'name': 'FIP', 'display_name': 'FIP - AAC', 'url': url})
        _atomic(cale, json.dumps(date, ensure_ascii=False, indent=4) + '\n')
