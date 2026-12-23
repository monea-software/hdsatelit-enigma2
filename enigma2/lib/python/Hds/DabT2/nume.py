# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Displayed names of multiplexes from DAB+ and DVB-T2 lists from satellite, in the receiver's language. Made by hdsatelit.com.

The lists (frecvente.json in the image and the one on stb.hdsatelit.com) have names written in Romanian: country in parentheses
at the end ("Dasto Semtel (Bosnia și Herțegovina)", the "country" field of the feed) and some names with Romanian words
("KRRT Ucraina (criptat BISS)"). Displayed name (the "MUX DVB-T2: ..." marker in the bouquet, screens, web page):
  - a name from PHRASES is translated entirely;
  - otherwise, the country in parentheses at the end is replaced with its translated name ("Dasto Semtel (Bosna i Hercegovina)"); the
    country in the middle of the name is not touched ("Oman TV" is the channel name);
  - the rest remains as written (proper names: operators, ensembles).
The texts are msgids of the image catalog (N_ here, so xgettext sees them). A new name in the list on stb with Romanian
words is added to PHRASES; a new country, to COUNTRIES (test_num_nume_limba_075 probe requires them all).
"""
from .limba import N_, _

# country names from the "country" field of the lists (Romanian, as in HdsOperatoriSatelit.NUME_TARI and HdsLocuriDate)
TARI = (
    N_('Spania'), N_('Rusia'), N_('Ucraina'), N_('Cipru'), N_('Italia'), N_('Bosnia și Herțegovina'), N_('Oman'),
    N_('Germania'), N_('Grecia'), N_('Turcia'), N_('Polonia'), N_('Franța'), N_('Portugalia'), N_('Austria'),
    N_('Cehia'), N_('Slovacia'), N_('Ungaria'), N_('Serbia'), N_('Croația'), N_('Slovenia'), N_('Muntenegru'),
    N_('Macedonia de Nord'), N_('Albania'), N_('Bulgaria'), N_('România'), N_('Republica Moldova'),
    N_('Regatul Unit'), N_('Irlanda'), N_('Țările de Jos'), N_('Belgia'), N_('Danemarca'), N_('Norvegia'),
    N_('Suedia'), N_('Finlanda'), N_('Estonia'), N_('Letonia'), N_('Lituania'), N_('Georgia'),
    N_('Armenia'), N_('Azerbaidjan'), N_('Israel'), N_('Egipt'), N_('Maroc'), N_('Algeria'), N_('Tunisia'),
    N_('Arabia Saudită'), N_('Emiratele Arabe Unite'), N_('Irak'), N_('Liban'),
)

# full names from lists that have Romanian words outside the country
FRAZE = (
    N_('MX-7 Ucraina (clar): doar DSNS Informed'),
    N_('KRRT Ucraina (criptat BISS)'),
    N_('RSCC Crimeea'),
)
_FRAZE = frozenset(FRAZE)


def _u(text):
    """Unicode text (on 2.7 the UTF-8 bytes of the translation become unicode)."""
    if text is None:
        return u''
    if isinstance(text, bytes):
        return text.decode('utf-8', 'replace')
    return text if isinstance(text, type(u'')) else u'%s' % (text,)


def tara(text):
    """Country name (Romanian, as in the list) in the receiver's language; the text itself without translation."""
    t = _u(text).strip()
    return _u(_(t)) if t else t


def nume_feed(feed):
    """Displayed name of a feed from the list (dict from frecvente.json), in the receiver's language."""
    nume = _u(feed.get('nume') or feed.get('id') or '').strip()
    if nume in _FRAZE:
        return _u(_(nume))
    t = _u(feed.get('tara') or '').strip()
    if t:
        sufix = u' (%s)' % t
        if nume.endswith(sufix):
            return u'%s (%s)' % (nume[:-len(sufix)], tara(t))
    return nume
