# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""LMB1: politica limbilor, comuna receptorului, asistentului si paginii web.

Marcajul vine din reteta, din lista HDS_MASINI_FLASH_MIC; varianta USB are 0.
Nu se curata automat nicio limba. LRS0912A: sunt protejate numai limba salvata si limba meniului de acum;
romana si engleza se pot sterge cand meniul e in alta limba (nu sunt rezerva pentru nimic: gettext cade pe
textul din cod, nu pe alt catalog; engleza ramane protejata cand e limba activa, de pilda rezerva en_EN).
"""
import gettext
import os
import re
import shutil
import struct

MARCAJ = 'etc/hds-limbi-feed'
PREFIX = 'enigma2-hdsatelit-po-'
CHEI = ('hds_limbi_feed', 'hds_limbi_completari')
COPIE = 'etc/enigma2/hds-limba-pastrata'
OCR = {'ro': 'ron', 'en': 'eng', 'de': 'deu', 'fr': 'fra', 'it': 'ita', 'es': 'spa',
       'hu': 'hun', 'pl': 'pol', 'cs': 'ces', 'nl': 'nld', 'pt': 'por', 'ru': 'rus', 'tr': 'tur'}


def _citeste(rad, rel):
    try:
        with open(os.path.join(rad, *rel.split('/')), encoding='utf-8') as f:
            return f.read(1024 * 1024)
    except OSError:
        return ''


def mica(rad='/'):
    return _citeste(rad, MARCAJ).strip() == '1'


def initConfig():
    from Components.config import config, ConfigYesNo
    try:
        restaureazaCatalog()
    except OSError as e:
        print('[HdsLimbiFeed] catalogul salvat asteapta: %s' % e)
    for cheie in CHEI:
        if cheie not in config.osd.content.items:
            setattr(config.osd, cheie, ConfigYesNo(default=True if cheie == CHEI[0] else mica()))
    return [config.osd.content.items[c] for c in CHEI]


def optiuni(rad='/'):
    if rad == '/':
        try:
            return dict(zip(CHEI, (bool(e.value) for e in initConfig())))
        except (ImportError, AttributeError, KeyError):
            pass
    setari = dict(r.split('=', 1) for r in _citeste(rad, 'etc/enigma2/settings').splitlines() if '=' in r)
    return {c: setari.get('config.osd.' + c, 'true' if c == CHEI[0] or mica(rad) else 'false').lower()
            in ('true', '1', 'yes') for c in CHEI}


def aleasa(rad='/'):
    if rad == '/':
        try:
            from Components.config import config
            # Limba de sub cursor nu este inca alegerea salvata.
            e = config.osd.language
            return getattr(e, 'saved_value', e.value) or getattr(e, 'default', e.value)
        except (ImportError, AttributeError, KeyError):
            pass
    for rand in reversed(_citeste(rad, 'etc/enigma2/settings').splitlines()):
        if rand.startswith('config.osd.language='):
            return rand.split('=', 1)[1]
    return 'en_EN'


def cod(limba):
    return limba.split('_', 1)[0].lower()


def estePachet(nume):
    return bool(re.fullmatch(r'enigma2-hdsatelit-po-[a-z]{2,3}', nume or ''))


def activa():
    # Limba in care sunt textele meniului acum (poate fi en_EN cand cea salvata nu are inca catalog).
    try:
        from Components.Language import language
        a = language.activeLanguage
        return a if isinstance(a, str) else ''
    except Exception:
        return ''


def coduriProtejate(rad='/', limba=None):
    """LRS0912A: limba salvata si limba meniului de acum. Cu `limba` data, numai aceea. Romana si engleza nu mai sunt
    protejate dinainte: pachetul -po-ro are numai traducerea romaneasca a textelor Enigma2 scrise in engleza."""
    if limba:
        return {cod(limba)}
    c = {cod(aleasa(rad))}
    if rad == '/' and activa():
        c.add(cod(activa()))
    return c


def protejat(nume, rad='/', limba=None):
    return isinstance(nume, str) and nume in {PREFIX + c for c in coduriProtejate(rad, limba)}


def completari(limba):
    c = cod(limba)
    if not re.fullmatch('[a-z]{2,3}', c):
        return []
    return ['hdsatelit-ajutor-' + c] + (['hdsatelit-ajutor'] if c in ('ro', 'en') else []) + (
        ['hds-ocr-modele-' + OCR[c]] if c in OCR else [])


def textAsteptare(limba, rad='/'):
    # Catalogul ales, daca exista; altfel mesajul are intotdeauna engleza inteligibila.
    sursa = 'Se descarcă la prima conexiune la internet.'
    try:
        baza = os.path.join(rad, 'usr', 'share', 'enigma2', 'po')
        trad = gettext.translation('enigma2', baza, languages=[cod(limba)])
        text = trad.gettext(sursa)
        if text != sursa or cod(limba) == 'ro':
            return text
    except (OSError, ValueError, EOFError, struct.error):
        pass
    return 'It will download at the first internet connection.'


def salveaza(argumente):
    # Validarea intregii cereri precede orice modificare.
    valori = {}
    for c in CHEI:
        if c in argumente:
            if argumente[c] not in ('0', '1'):
                raise ValueError('Alege Da sau Nu.')
            valori[c] = argumente[c] == '1'
    from Components.config import configfile
    for c, e in zip(CHEI, initConfig()):
        if c in valori:
            e.value = valori[c]
            e.save()
    configfile.save()
    from Components import HdsLimbaRestaurare
    HdsLimbaRestaurare.cereAcum()


def areProtejateInstalate(rad='/'):
    # Fara autoremove cand ar putea atinge un catalog protejat instalat ca dependinta.
    return separate(rad) or any(os.path.isfile(os.path.join(rad, 'usr/share/enigma2/po', c,
        'LC_MESSAGES/enigma2.mo')) for c in coduriProtejate(rad))


def separate(rad='/'):
    return os.path.isfile(os.path.join(rad, MARCAJ))


def pastreazaCatalog(rad='/', limba=None):
    """Plasa migrarii de la cataloagele din pachetul principal la pachete separate.

    O singura copie, numai a limbii salvate. Nu blocheaza niciodata pe retea.
    """
    c = cod(limba or aleasa(rad))
    if not re.fullmatch('[a-z]{2,3}', c):
        return
    sursa = os.path.join(rad, 'usr/share/enigma2/po', c, 'LC_MESSAGES/enigma2.mo')
    if not os.path.isfile(sursa):
        return
    baza = os.path.join(rad, COPIE)
    os.makedirs(baza, exist_ok=True)
    shutil.copyfile(sursa, os.path.join(baza, 'catalog.mo.nou'))
    os.replace(os.path.join(baza, 'catalog.mo.nou'), os.path.join(baza, 'catalog.mo'))
    with open(os.path.join(baza, 'limba.nou'), 'w', encoding='utf-8') as f:
        f.write(c)
    os.replace(os.path.join(baza, 'limba.nou'), os.path.join(baza, 'limba'))


def restaureazaCatalog(rad='/'):
    """Inaintea activarii si dupa opkg: un catalog nou nu este inlocuit de copia veche."""
    baza = os.path.join(rad, COPIE)
    c = _citeste(rad, COPIE + '/limba').strip()
    if not re.fullmatch('[a-z]{2,3}', c) or c != cod(aleasa(rad)):
        return False
    sursa = os.path.join(baza, 'catalog.mo')
    tinta = os.path.join(rad, 'usr/share/enigma2/po', c, 'LC_MESSAGES/enigma2.mo')
    if not os.path.isfile(sursa) or os.path.isfile(tinta):
        return False
    os.makedirs(os.path.dirname(tinta), exist_ok=True)
    shutil.copyfile(sursa, tinta + '.nou')
    os.replace(tinta + '.nou', tinta)
    return True


if __name__ == '__main__':
    # Folosit numai de postinst, inclusiv cand actualizarea a fost pornita de codul vechi.
    restaureazaCatalog()
