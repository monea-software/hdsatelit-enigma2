# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""DAB+ and DVB-T2 code translations from satellite. Made by hdsatelit.com.

Texts in the code are in Romanian without diacritics (msgid); Romanian with diacritics comes from the catalog (ro).
Two ways of working, depending on the package name:
  - In the HDSatelit image (Hds.DabT2 package): texts stay in the image catalog (enigma2 domain, po/<lang>.po) and are
    translated by the _ function placed by Enigma2 in builtins; Components.Language puts it back on language change,
    so it is searched at every call, not once at import;
  - as a plugin on other images (Plugins/SystemPlugins/HdsComun): own catalog, HdsComun domain,
    locale/<language>/LC_MESSAGES/HdsComun.mo next to the module (made from .po with tools/po_in_mo.py); language
    comes from Components.Language, and outside the 13 languages, English is
used. `seteaza()` remains for plugins: binds the language change only once and does not change the domain.
"""
import gettext
import os

LIMBI = ('ro', 'en', 'de', 'fr', 'es', 'it', 'pt', 'pl', 'nl', 'tr', 'cs', 'hu', 'ru')
IMPLICIT = 'en'
DOMENIU = 'HdsComun'
# In the image the package is Hds.DabT2; as a plugin, Plugins.SystemPlugins.HdsComun (or HdsComun in probes).
IN_IMAGINE = __name__.startswith('Hds.')

_stare = {'domeniu': DOMENIU, 'cale': os.path.join(os.path.dirname(os.path.abspath(__file__)), 'locale'),
          'limba': None, 'traducere': None, 'fortat': None, 'legat': False}


def seteaza(domeniu=None, cale_plugin=None):
    """Called from plugin.py. Arguments are kept for old plugins; the catalog is the common one."""
    _stare['limba'] = None
    if _stare['legat']:
        return
    try:
        from Components.Language import language
        language.addCallback(_limba_schimbata)
        _stare['legat'] = True
    except Exception:
        pass


def forteaza_limba(cod):
    """For probes: given language, without Components.Language."""
    _stare['fortat'] = cod
    _stare['limba'] = None


def _limba_schimbata(*a):
    _stare['limba'] = None


def limba_enigma2():
    if _stare['fortat']:
        return _stare['fortat']
    try:
        from Components.Language import language
        return language.getLanguage() or ''
    except Exception:
        return ''


def cod_limba(text):
    cod = (text or '').replace('-', '_').split('_')[0].lower()
    return cod if cod in LIMBI else IMPLICIT


def _traducere():
    text_limba = limba_enigma2()
    # without language from enigma2 (tools, watchdog outside the interface): text from code, as in 0.1.4
    cod = cod_limba(text_limba) if text_limba else ''
    if _stare['limba'] != cod:
        t = None
        if cod and _stare['domeniu'] and _stare['cale']:
            try:
                t = gettext.translation(_stare['domeniu'], _stare['cale'], languages=[cod], fallback=True)
            except Exception:
                t = None
        _stare['traducere'] = t
        _stare['limba'] = cod
    return _stare['traducere']


def N_(text):
    """Marker for xgettext (--keyword=N_): text is translated only at display, with _()."""
    return text


def _din_imagine(text):
    """Translation from the image catalog (_ function from builtins, placed by Components.Language)."""
    try:
        import builtins
    except ImportError:               # Python 2.7
        import __builtin__ as builtins
    f = getattr(builtins, '_', None)
    if not callable(f):
        return text
    try:
        return f(text)
    except Exception:
        return text


def _plural_ro(unu, multe, n):
    """Romanian rule (msgids are in Romanian), without "de": 2 posturi, 20 posturi."""
    return unu if n == 1 else multe


def _forma(text, multe):
    """Chosen form, with % that works even when the form for 1 doesn't have the number (Components/HdsPlural.Forma, in image)."""
    try:
        from Components.HdsPlural import Forma
    except ImportError:
        return text
    return Forma(text, multe)


def ngettext(unu, multe, n):
    """Translated plural. In image: image catalog, with chosen language forms (Components.HdsListeCabluTerestru);
    as plugin: common catalog. Without catalog, Romanian rule."""
    if IN_IMAGINE and not _stare['fortat']:
        try:
            from Components.HdsListeCabluTerestru import ngettext as plural
            return plural(unu, multe, n)
        except Exception:
            return _plural_ro(unu, multe, n)
    try:
        t = _traducere()
        if t is not None:
            tradus = t.ngettext(unu, multe, n)
            if tradus not in (unu, multe):
                return _forma(tradus, multe)
    except Exception:
        pass
    return _plural_ro(unu, multe, n)


def _(text):
    if not text:
        return text   # gettext('') would return the catalog header.
    if IN_IMAGINE and not _stare['fortat']:
        return _din_imagine(text)
    try:
        t = _traducere()
        return t.gettext(text) if t is not None else text
    except Exception:
        return text


def text_lamedb(rez, normal=''):
    """Translate the disk result on the UI thread, for both TV and web."""
    if not rez:
        return normal
    if rez.get('stricat'):
        return _('Lista de canale este deteriorată. Nu am putut să o repar automat.')
    if rez.get('eroare'):
        return _('Nu am putut salva lista de canale.')
    if rez.get('reparat'):
        mesaj = _('Am reparat automat lista de canale. Am păstrat o copie.')
        return (normal + ' ' + mesaj) if normal else mesaj
    return normal
