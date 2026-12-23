# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""ScanerCablu.py: cable scanner (DVB-C) of the HDSatelit image.

Written from scratch.
Opened from menu: Scan -> Cable -> one of the five modes (data/menu.xml sends the mode as an argument):
  "frequency" a frequency chosen from the list; the receiver tries the symbol rate and modulation itself
  "band" sweeping the entire cable band (122-858 MHz, step of 8 MHz), plus networks found in the signal
  "operator" an operator: first those in the user's country (in Romania: Digi, Vodafone and Nextgen from
               data/cablu-romania.json, with start frequency, then lists from cables.xml), then by country
  "manual" frequency, symbol rate and modulation written by hand, a single transponder
  "automatic" a start frequency, then networks read from the signal (NIT table) In
"frequency" and "manual" the network table (NIT) is read only for information (flag hdsNitInformativ, at most 12
s waiting on transponder when the operator does not send it): network name and channel numbers, without other
frequencies in the scan.

Everything that decides what is searched stays in the module function prepare(mode, values), without a screen,
also used by the web interface; cerere_scanare(result) makes the list that ServiceScan receives from the result;
choices(field) gives the rows of the choice lists. Core data and rules stay in Components/HdsListeCabluTerestru.py.

Also here is EcranScaner, the common screen for cable and terrestrial scanners (Screens/ScanerTerestru.py uses
it), and AlegereDinLista, the choice window for all scanners (and Screens/ScanerSatelit.py uses it too).

Window: in the HDSatelit skin, screens ScanerCablu, ScanerTerestru and HdsAlegereScaner (frame HdsCadru1240,
at 72,40, 1240x1000, without the window style title bar; the panel stops at x 1312, so it does not enter
under the PiP window from 1344). On other skins, skin_rezerva() makes the same design, written on 1920 and
multiplied by screen width / 1920, only with the Regular font and colors written as numbers. List rows are
(label, key, value, value color), drawn in two columns by the TemplatedMultiContent template: label to the left,
value right-aligned; each text is clipped at its column edge (elistboxcontent.cpp, painter.clip), so a long
value does not go over the label.
"""
from __future__ import absolute_import, unicode_literals
import os

from Screens.Screen import Screen
from Components.ActionMap import ActionMap, NumberActionMap
from Components.Label import Label
from Components.Sources.StaticText import StaticText
from Screens.ChoiceBox import ChoiceBox

# reload remakes the postponed names, just as a new import remakes the modulation table.
_NUME_AMANATE = ('liste', 'List', 'pune_randurile', 'BANDA_MOD')
for _nume_amanat in _NUME_AMANATE:
    globals().pop(_nume_amanat, None)

CALE_CONFIG = '/etc/enigma2/hdsscaner_cablu.conf'
FELURI = ('frecventa', 'banda', 'operator', 'manual', 'automat')
# A long estimate is shown before Scan now, without a separate confirmation.
MINUTE_CU_DURATA = 10
# The row in the choice list that opens another scan mode, not a value: key "mode:<mode>". Orange does not
# publish its frequencies, so its row opens "Whole band".
PREFIX_FEL = 'fel:'


def _int(v, implicit):
    try:
        return int(v)
    except (ValueError, TypeError):
        return implicit


def nume_feluri():
    return [('frecventa', _('După frecvență')), ('banda', _('Toată banda')), ('operator', _('După operator')),
            ('manual', _('Cu date introduse manual')), ('automat', _('Automat, din rețeaua semnalului'))]


def titluri_scurte():
    """Mode in window title: short, so the title fits even with fonts enlarged to 130 % (HdsBold 52 in 1000 px); the
    full name remains in the mode row and in the menu."""
    return {'frecventa': _('După frecvență'), 'banda': _('Toată banda'), 'operator': _('După operator'),
            'manual': _('Manual'), 'automat': _('Automat')}


def modulatii():
    return [(0, _('Auto')), (1, 'QAM16'), (2, 'QAM32'), (3, 'QAM64'), (4, 'QAM128'), (5, 'QAM256')]


def optiuni_banda_sr():
    return [('ambele', _('6900 și 6875 kSymb/s')), ('6900', '6900 kSymb/s'), ('6875', '6875 kSymb/s')]


def optiuni_banda_mod():
    return [('ambele', _('QAM256 și QAM64')), ('256', 'QAM256'), ('64', 'QAM64'),
            ('auto', _('Auto (numai dacă tunerul o află singur)'))]


BANDA_SR = {'ambele': (6900, 6875), '6900': (6900,), '6875': (6875,)}


def _dependenta(nume):
    """Resolves only once and respects the replacements explicitly set by the module consumers."""
    if nume in globals():
        return globals()[nume]
    return __getattr__(nume)


def _modulatii_banda():
    """Keeps the public table, but reads backend constants only when requested."""
    if 'BANDA_MOD' not in globals():
        liste = _dependenta('liste')
        globals()['BANDA_MOD'] = {
            'ambele': (liste.CAB_QAM256, liste.CAB_QAM64), '256': (liste.CAB_QAM256,),
            '64': (liste.CAB_QAM64,), 'auto': (liste.CAB_MOD_AUTO,)}
    return globals()['BANDA_MOD']


def __dir__():
    return sorted(set(globals()).union(_NUME_AMANATE))


def __getattr__(nume):
    """Exported names remain available, without scanner dependencies on the choice window path."""
    if nume == 'BANDA_MOD':
        return _modulatii_banda()
    if nume == 'liste':
        import Components.HdsListeCabluTerestru as valoare
    elif nume == 'List':
        from Components.Sources.List import List as valoare
    elif nume == 'pune_randurile':
        from Components.HdsCursorLista import pune_randurile as valoare
    else:
        raise AttributeError("module %r has no attribute %r" % (__name__, nume))
    globals()[nume] = valoare
    return valoare


# ---------------------------------------------------------------- configuration (last used parameters)
def citeste_config(cale, implicit):
    c = dict(implicit)
    if not os.path.exists(cale):
        return c
    try:
        with open(cale, 'r', encoding='utf-8', errors='replace') as f:
            for linie in f:
                linie = linie.strip()
                if not linie or linie.startswith('#') or '=' not in linie:
                    continue
                k, v = linie.split('=', 1)
                k = k.strip().lower()
                if k in c:
                    c[k] = v.strip()
    except (IOError, OSError):
        pass
    return c


def scrie_config(cale, c, antet):
    linii = ['# %s' % antet] + ['%s = %s' % (k, v) for k, v in c.items()]
    try:
        with open(cale, 'w', encoding='utf-8') as f:
            f.write('\n'.join(linii) + '\n')
    except (IOError, OSError):
        pass


def _din_tara(cale_xml=None):
    liste = _dependenta('liste')
    tara3 = liste.tara_alfa3()
    return [l for l in liste.liste_cablu(cale_xml) if tara3 and l['tara'] == tara3]


def config_implicit(cale_xml=None):
    """Default start frequency: first transponder of the first operator in the user's country (in Romania: Digi,
    306 MHz, 6900 kSymb/s, QAM64). Without a known operator, the field remains empty and the screen asks for the
    frequency."""
    liste = _dependenta('liste')
    c = {'fel': 'manual', 'frecventa_lista': '', 'operator': '', 'frecventa': '', 'sr': '6900',
         'mod': str(liste.CAB_MOD_AUTO), 'banda_sr': 'ambele', 'banda_mod': 'ambele', 'operator_ales': ''}
    for lista in _din_tara(cale_xml):
        if lista['transpondere']:
            tp = lista['transpondere'][0]
            c.update(frecventa=liste.mhz(tp['frequency'] * 1000), sr=str(tp['symbol_rate'] // 1000),
                     mod=str(tp['modulation']), frecventa_lista=str(tp['frequency']), operator=lista['cheie'])
            break
    return c


# ---------------------------------------------------------------- what is searched (without screen: screen and web)
def _frecvente_pornire(lista):
    """'306' or '306, 314': start frequencies of an operator, each once, in the order from the file."""
    liste = _dependenta('liste')
    vazute = []
    for tp in lista['transpondere']:
        text = liste.mhz(tp['frequency'] * 1000)
        if text not in vazute:
            vazute.append(text)
    return ', '.join(vazute)


def nume_operator(lista):
    """Name to show: for Romanian lists from cables.xml, the name in Romanian (they are in English there)."""
    if lista.get('tara') == 'ROU' and lista.get('nume') == 'DIGI Bucharest':
        return _('Digi București, lista veche')
    return lista['nume']


def _text_operator(lista):
    """Operator row in the choice list, full (a row that does not fit scrolls, lib/gui/elabel.h)."""
    liste = _dependenta('liste')
    if lista.get('fel') == 'pornire':
        sufix = _(': toată rețeaua, pornind de la %s MHz') % _frecvente_pornire(lista)
    else:
        n = len(lista['transpondere'])
        sufix = liste.ngettext(', %d frecvență', ', %d frecvențe', n) % n
    return nume_operator(lista) + sufix


def _si(parti):
    """['QAM64', 'QAM256'] -> 'QAM64 and QAM256'; three or more, with comma between the first ones."""
    if len(parti) < 2:
        return ''.join(parti)
    return _('%s și %s') % (', '.join(parti[:-1]), parti[-1])


def descriere_pornire(transpondere):
    """'306 MHz (6900 kSymb/s, QAM64 and QAM256)': start transponders, grouped by frequency and rate."""
    liste = _dependenta('liste')
    grupe = []
    for tp in transpondere:
        for g in grupe:
            if (g[0], g[1]) == (tp['frequency'], tp['symbol_rate']):
                if tp['modulation'] not in g[2]:
                    g[2].append(tp['modulation'])
                break
        else:
            grupe.append((tp['frequency'], tp['symbol_rate'], [tp['modulation']]))
    nume_mod = dict(modulatii())
    return ', '.join('%s MHz (%d kSymb/s, %s)' % (liste.mhz(f * 1000), sr // 1000,
                                                    _si([nume_mod.get(m, str(m)) for m in mods]))
                     for f, sr, mods in grupe)


def nota_operator(cheie):
    """Note added to the preview of a specific operator ('' if it has none)."""
    if cheie == 'ro:nextgen':
        return _('Rețeaua Nextgen trece pe Orange. Dacă nu găsește nimic, alege „Toată banda”.')
    return ''


def note_tara(tara3):
    """Rows placed under a country's operators in the choice list: [(text, key)]. Key None = note (a tip,
    cannot be chosen); key PREFIX_FEL + mode = the row opens that mode (Orange does not publish its frequencies,
    so OK on it opens "Whole band")."""
    if tara3 == 'ROU':
        return [(_('Orange: căutare pe toată banda (frecvențele nu sunt publice)'), PREFIX_FEL + 'banda'),
                (_('INES, Moldtelecom, StarNet: televiziune prin internet, nu prin cablu.'), None)]
    return []


def text_nota_web(cheie):
    """In the /scan web page the row that opens another mode cannot be chosen from the list: it becomes a note, with the path."""
    if cheie == PREFIX_FEL + 'banda':
        return _('Orange: frecvențele nu sunt publice; caută cu Cablu, „Toată banda”.')
    return ''


def _cu_note(randuri, toate):
    """Place each country's notes (note_tara) after its last operator in the selection list. Note rows have a
    None key and right-aligned text (liste.este_nota), so they cannot be selected."""
    tara_cheii = dict((l['cheie'], l['tara']) for l in toate)
    ultimul = {}
    for i, (_text, cheie) in enumerate(randuri):
        if cheie is not None and tara_cheii.get(cheie):
            ultimul[tara_cheii[cheie]] = i
    for tara3, i in sorted(ultimul.items(), key=lambda x: -x[1]):
        randuri[i + 1:i + 1] = [('   ' + text, cheie) for text, cheie in note_tara(tara3)]
    return randuri


def campuri(fel):
    """Row types: [(key, label, type, options)]. type: 'list' (options = [(code, text)]), 'selection'
    (rows come from selections(key)) or 'numeric'. Same rows in screen and web form."""
    if fel == 'frecventa':
        return [('frecventa_lista', _('Frecvența'), 'alegere', None)]
    if fel == 'banda':
        return [('banda_sr', _('Rata de simbol'), 'lista', optiuni_banda_sr()),
                ('banda_mod', _('Modulația'), 'lista', optiuni_banda_mod())]
    if fel == 'operator':
        return [('operator', _('Operatorul'), 'alegere', None)]
    eticheta = _('Frecvența de pornire (MHz)') if fel == 'automat' else _('Frecvența (MHz)')
    return [('frecventa', eticheta, 'numeric', None),
            ('sr', _('Rata de simbol (kSymb/s)'), 'numeric', None),
            ('mod', _('Modulația'), 'lista', modulatii())]


def alegeri(camp, cale_xml=None):
    """Selection list rows for a field: [(text, key)]; group titles and notes have a None key (notes
    are distinguished by right-aligned text, liste.este_nota)."""
    liste = _dependenta('liste')
    if camp == 'operator':
        # Lists without a country in cables.xml are sweeps, not operators; the sweep has its own type ("Full band").
        toate = liste.liste_cablu(cale_xml)
        return _cu_note(liste.alegeri_pe_tari(toate, liste.tara_alfa3(), _text_operator, cu_generale=False), toate)
    if camp == 'frecventa_lista':
        stiute = {}
        for lista in _din_tara(cale_xml):
            for tp in lista['transpondere']:
                nume = stiute.setdefault(tp['frequency'], [])
                # An old list from cables.xml for the same operator ("DIGI Bucharest" next to "Digi") is no longer written.
                primul = lista['nume'].split()[0].lower() if lista['nume'].split() else ''
                if lista['nume'] not in nume and not any(n.split()[0].lower() == primul for n in nume if n.split()):
                    nume.append(lista['nume'])
        randuri = []
        for khz in sorted(set(f * 1000 for f in liste.FRECVENTE_CABLU_MHZ) | set(stiute)):
            text = '%s MHz' % liste.mhz(khz * 1000)
            if khz in stiute:
                text += ' (%s)' % ', '.join(stiute[khz])
            randuri.append((text, str(khz)))
        return randuri
    return []


def _fara_dubluri(transpondere):
    """The same transponder (frequency, rate, modulation) coming from multiple operators is scanned only once."""
    vazute, rez = set(), []
    for tp in transpondere:
        semn = (tp['frequency'], tp['symbol_rate'], tp['modulation'])
        if semn not in vazute:
            vazute.add(semn)
            rez.append(tp)
    return rez


def pregateste(fel, valori, nimmanager=None, cale_xml=None):
    """What to scan for the chosen type and given values (same keys as in screen configuration).
    Returns {'type', 'transponders': [dict in kernel units], 'slot', 'flags', 'text', 'question'} or {'error':
    text}. Channel duration and interruption are shown in the text before starting."""
    liste = _dependenta('liste')
    BANDA_MOD = _modulatii_banda()
    valori = valori or {}
    if fel not in FELURI:
        return {'eroare': _('Felul de scanare „%s" nu există. Alege unul din listă.') % fel}
    if nimmanager is None:
        from Components.NimManager import nimmanager
    slot, eroare = liste.tuner_pentru(nimmanager, 'DVB-C')
    if eroare:
        return {'eroare': eroare}
    from enigma import eComponentScan
    retea = eComponentScan.scanNetworkSearch
    # Cable without network scan: NIT (network name, channel numbers) read only for information, without other frequencies
    # in the scan (lib/dvb/scan.h); a kernel without a flag gives 0, as before.
    informativ = getattr(eComponentScan, 'hdsNitInformativ', 0)
    flags, note = 0, []

    if fel == 'frecventa':
        khz = _int(valori.get('frecventa_lista'), 0)
        if not khz:
            return {'eroare': _('Alege frecvența din listă (OK).')}
        flags = informativ
        # At 306 MHz, for example, Digi (QAM64 and QAM256), Vodafone (QAM256) and the DIGI Bucharest list (QAM64) together
        # provide two different transponders, not four.
        stiute = _fara_dubluri([tp for l in _din_tara(cale_xml) for tp in l['transpondere'] if tp['frequency'] == khz])
        if stiute:
            tps = stiute
            text = _('Căutare pe %s MHz, cu rata și modulația cunoscute ale operatorului.') % liste.mhz(khz * 1000)
        else:
            tps = [liste.tp_cablu(khz, sr * 1000, m) for sr in liste.SR_CABLU_OBISNUITE
                   for m in BANDA_MOD['ambele']]
            text = _('Căutare pe %s MHz: %d încercări, cu 6900 și 6875 kSymb/s, QAM256 și QAM64.') % (
                liste.mhz(khz * 1000), len(tps))
    elif fel == 'banda':
        tps = liste.maturare_cablu(BANDA_SR.get(valori.get('banda_sr'), BANDA_SR['ambele']),
                                   BANDA_MOD.get(valori.get('banda_mod'), BANDA_MOD['ambele']))
        flags = retea
        text = _('Toată banda de cablu, %d-%d MHz din 8 în 8 MHz: %d încercări, cel mult %d minute, plus '
                 'rețelele găsite în semnal.') % (liste.FRECVENTE_CABLU_MHZ[0], liste.FRECVENTE_CABLU_MHZ[-1],
                                                  len(tps), liste.minute_maxime(len(tps)))
        if valori.get('banda_mod') == 'auto':
            note.append(_('Cu modulația Auto, dacă ies 0 canale, alege QAM256 și QAM64.'))
    elif fel == 'operator':
        lista = liste.gaseste(liste.liste_cablu(cale_xml), valori.get('operator'))
        if lista is None:
            return {'eroare': _('Alege operatorul din listă (OK).')}
        tps = list(lista['transpondere'])
        if not tps:
            return {'eroare': _('Lista operatorului %s nu are nicio frecvență.') % lista['nume']}
        # Frequencies in the file are the starting point; the operator's up-to-date list comes from its network table (NIT).
        flags = retea
        if lista.get('fel') == 'pornire':
            text = _('Operatorul %s (%s): pornire pe %s, apoi toate frecvențele anunțate de rețea în semnal.') % (
                nume_operator(lista), liste.nume_tara(lista['tara']), descriere_pornire(tps))
        else:
            text = liste.ngettext('Operatorul %s (%s): %d frecvență cunoscută, plus cele anunțate în semnal.',
                                  'Operatorul %s (%s): %d frecvențe cunoscute, plus cele anunțate în semnal.',
                                  len(tps)) % (nume_operator(lista), liste.nume_tara(lista['tara']), len(tps))
        nota = nota_operator(lista['cheie'])
        if nota:
            note.append(nota)
        if lista['ajustate']:
            note.append(_('%d valori din listă pe care imaginea nu le știe au trecut pe Auto.') % lista['ajustate'])
    else:
        hz = liste.hz_din_mhz(valori.get('frecventa'))
        sr = _int(valori.get('sr'), 0)
        if not hz or sr <= 0:
            return {'eroare': _('Introdu frecvența (MHz) și rata de simbol (kSymb/s), de exemplu 306 și 6900.')}
        tps = [liste.tp_cablu(hz // 1000, sr * 1000, _int(valori.get('mod'), liste.CAB_MOD_AUTO))]
        if fel == 'automat':
            flags = retea
            text = _('Pornire de pe %s MHz, apoi toate frecvențele anunțate în semnal.') % liste.mhz(hz)
        else:
            flags = informativ
            text = _('Un singur transponder: %s MHz, %d kSymb/s.') % (liste.mhz(hz), sr)
        if tps[0]['modulation'] == liste.CAB_MOD_AUTO:
            note.append(_('Cu modulația Auto, dacă ies 0 canale, alege QAM256 sau QAM64.'))

    for tp in tps:
        motiv = liste.motiv_refuz_cablu(tp)
        if motiv:
            return {'eroare': _('Nu se poate căuta: %s.') % motiv}
    minute = liste.minute_maxime(len(tps))
    if minute > MINUTE_CU_DURATA and fel != 'banda':
        note.append(_('Căutarea are %d încercări și poate dura până la %d minute.') % (len(tps), minute))
    try:  # SCN1312A: the channel on the other tuner continues (Components/HdsCautareTv.py)
        from Components.HdsCautareTv import nota_intrerupere
        note.append(nota_intrerupere(slot, nimmanager))
    except ImportError:
        note.append(_('Canalul se întrerupe pe durata căutării.'))
    if note:
        text += ' ' + ' '.join(note)
    return {'fel': fel, 'transpondere': tps, 'slot': slot, 'flags': flags, 'text': text, 'intrebare': ''}


def cerere_scanare(rez, clasa=None):
    """Result of prepare -> list received by Screens.ServiceScan.ServiceScan."""
    liste = _dependenta('liste')
    if clasa is None:
        from enigma import eDVBFrontendParametersCable as clasa
    parametri = [liste.in_parametri(clasa, tp)[0] for tp in rez['transpondere']]
    # hds_fel: scan mode in /api/scan-latest (Components/HdsScanareUltima.py)
    return [{"transponders": parametri, "feid": rez['slot'], "flags": rez['flags'],
             "hds_fel": "cablu/%s" % rez.get('fel', '')}]


# ---------------------------------------------------------------- Screen
# colors window for skins that do not have hds* names (same values as the HDSatelit skin palette).
CULORI_REZERVA = {'hdsPanelDialog': '#0D10162A', 'hdsLine': '#99FFFFFF', 'hdsDivider': '#D9FFFFFF',
                  'hdsText': '#00F2F4F8', 'hdsText2': '#00C9D2E3', 'hdsAmber': '#00F5B83D', 'hdsBrand': '#00374EA1',
                  'hdsBrandLight': '#009FB4FF', 'key_red': '#00E5484D', 'key_green': '#0046B06A',
                  'key_yellow': '#00E8B93A', 'key_blue': '#003D7BE0'}
# Window dimensions, on 1920 (same as in skin.xml): list (height, row, label column length),
# preview, and status row.
COTE_SCANER = {'lista_h': 480, 'rand': 60, 'eticheta': 440, 'linie_y': 596, 'preview_y': 608, 'preview_h': 244,
               'stare_y': 856, 'stare_h': 64}


def factor_ecran():
    """Screen width / 1920 (1 on 1920x1080, 2/3 on 1280x720)."""
    try:
        from enigma import getDesktop
        latime = getDesktop(0).size().width()
        return latime / 1920.0 if latime > 0 else 1.0
    except Exception:
        return 1.0


def culoare_valoare():
    """Value color in the list: hdsBrandLight from the active skin palette, otherwise the same value as a number."""
    c = _culoare_skin('hdsBrandLight')
    return 0x9FB4FF if c is None else c


def latime_valoare(cote=None):
    """Value column width, on 1920: list of 1176 px minus margins of 16 and the label column
    (sablon_randuri); 672 for scanners, 632 for import."""
    k = dict(COTE_SCANER)
    k.update(cote or {})
    return 1176 - 2 * 16 - (16 + k['eticheta'] + 16)


def valoare_scurta(text, cote=None):
    """Value in the right column, full: a row that does not fit scrolls (lib/gui/elabel.h)."""
    return text


def _procent_fonturi():
    try:
        import skin
        return skin.getFontScalePercent()
    except Exception:
        return 100


def potriveste_textul(eticheta, font, marime, marja=4):
    """"OSD font size" over 100 % (Screens/FontSetup.py) enlarges text box letters (skin.parseFont), not the boxes
    themselves. Text that no longer fits in its box is written with smaller letters, down to the size at 100
    % (`marime`, the one from skin.xml), searched by bisection: at most four text layouts
    (eLabel.calculateSize, with broken rows as on screen). At 100 % it does nothing. Called after setText and
    after window layout (instance exists only then)."""
    procent = _procent_fonturi()
    inst = getattr(eticheta, 'instance', None)
    if procent <= 100 or inst is None:
        return
    try:
        from enigma import gFont
        inaltime = inst.size().height() - marja
        mare = marime * procent // 100
        inst.setFont(gFont(font, mare))
        if inst.calculateSize().height() <= inaltime:
            return
        jos, sus = marime, mare - 1
        while jos < sus:
            m = (jos + sus + 1) // 2
            inst.setFont(gFont(font, m))
            if inst.calculateSize().height() <= inaltime:
                jos = m
            else:
                sus = m - 1
        inst.setFont(gFont(font, jos))
    except Exception as eroare:
        print('[ScanerCablu] potrivirea textului: %s' % eroare)


def fonturi_texte(nume_ecran):
    """(font, size at 100 %) of the preview and status: those from skin.xml when the skin has the screen, otherwise
    those from skin_rezerva. For potriveste_textul."""
    try:
        import skin
        din_skin = skin.lookupScreen(nume_ecran, 0)[0] is not None
    except Exception:
        din_skin = True
    if din_skin:
        return {'preview': ('HdsRegular', 28), 'stare': ('HdsCond', 26)}
    f = factor_ecran()
    return {'preview': ('Regular', max(15, int(round(28 * f)))), 'stare': ('Regular', max(15, int(round(26 * f))))}


_TASTATURA = []


def tastatura():
    """Scanner keyboard: VirtualKeyBoard in the HdsTastaturaScaner window from the HDSatelit skin (our screen
    frame, without the window style title bar, stopped at x 1312 so it doesn't go under the PiP window from
    1344); on other skins, their VirtualKeyBoard. The class is created at first use (Screens.VirtualKeyBoard
    is loaded only then)."""
    if not _TASTATURA:
        from Screens.VirtualKeyBoard import VirtualKeyBoard

        class TastaturaScaner(VirtualKeyBoard):
            def __init__(self, session, title='', text=''):
                VirtualKeyBoard.__init__(self, session, title=title, text=text)
                self.skinName = ['HdsTastaturaScaner', 'VirtualKeyBoard']
                self.setTitle(title)

        _TASTATURA.append(TastaturaScaner)
    return _TASTATURA[0]


def sablon_randuri(latime, rand, eticheta, font_eticheta, font_valoare, margine=16, nume_eticheta='Regular',
                   nume_valoare='Regular'):
    """TemplatedMultiContent list template: label (row 0 column) on the left, from 16 px, `eticheta` long;
    value (2 column) right-aligned, from label + 32 up to 32 px from the list edge (scroll bar starts at
    width - 27), in the color from the 3 column. Same dimensions in skin.xml (written there manually) and
    in skin_rezerva."""
    x_valoare = margine + eticheta + margine
    return ('{"template": [MultiContentEntryText(pos=(%d, 0), size=(%d, %d), font=0, flags=RT_HALIGN_LEFT | '
            'RT_VALIGN_CENTER, text=0), MultiContentEntryText(pos=(%d, 0), size=(%d, %d), font=1, '
            'flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER, text=2, color=MultiContentTemplateColor(3))], '
            '"fonts": [gFont("%s", %d), gFont("%s", %d)], "itemHeight": %d}'
            % (margine, eticheta, rand, x_valoare, latime - 2 * margine - x_valoare, rand, nume_eticheta, font_eticheta,
               nume_valoare, font_valoare, rand))


def skin_rezerva(nume, cote=None, factor=None):
    """Window skin for skins that do not have the `nume` screen: the design from skin.xml (frame with title and clock
    in the plate, two-column list, preview, status, the four keys with their color bar), written on 1920 and multiplied
    by the screen factor; only Regular font (Bold is not guaranteed on every skin), colors as numbers."""
    k = dict(COTE_SCANER)
    k.update(cote or {})
    f = factor_ecran() if factor is None else factor

    def s(v):
        return max(1, int(round(v * f)))

    def fnt(v):
        # Letters do not go below 15 px (1280x720) and not below 22 px on 1920.
        return max(15, int(round(v * f)))

    c = CULORI_REZERVA
    taste = ''
    for i, (tasta, culoare) in enumerate((('key_red', c['key_red']), ('key_green', c['key_green']),
                                          ('key_yellow', c['key_yellow']), ('key_blue', c['key_blue']))):
        x = 32 + 294 * i
        # Color bar is visible only when the key has text (as in HdsCadru1240): an unused key does not leave an empty bar.
        taste += ('<widget source="%s" render="FixedLabel" position="%d,%d" size="%d,%d" backgroundColor="%s" '
                  'zPosition="1"><convert type="ConditionalShowHide" /></widget>'
                  '<widget source="%s" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" '
                  'foregroundColor="%s" backgroundColor="%s" transparent="1" valign="center" noWrap="1" '
                  'zPosition="1" />' % (tasta, s(x), s(944), s(6), s(32), culoare, tasta, s(x + 16), s(936), s(270),
                                        s(48), fnt(28), c['hdsText'], c['hdsPanelDialog']))
    lista = sablon_randuri(s(1176), s(k['rand']), s(k['eticheta']), fnt(32), fnt(30), s(16))
    return (
        '<screen name="%s" position="%d,%d" size="%d,%d" backgroundColor="%s" flags="wfNoBorder">'
        '<eLabel position="0,0" size="%d,%d" backgroundColor="%s" zPosition="1" />'
        '<widget source="Title" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="%s" '
        'backgroundColor="%s" transparent="1" valign="center" noWrap="1" zPosition="1" />'
        '<widget source="global.CurrentTime" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" '
        'foregroundColor="%s" backgroundColor="%s" transparent="1" halign="right" valign="center" zPosition="1">'
        '<convert type="ClockToText">Format:%%H:%%M</convert></widget>'
        '<eLabel position="%d,%d" size="%d,1" backgroundColor="%s" zPosition="1" />'
        '<widget source="lista" render="Listbox" position="%d,%d" size="%d,%d" foregroundColor="%s" '
        'backgroundColor="%s" foregroundColorSelected="#00FFFFFF" backgroundColorSelected="%s" transparent="1" '
        'scrollbarMode="showOnDemand" zPosition="2"><convert type="TemplatedMultiContent">%s</convert></widget>'
        '<eLabel position="%d,%d" size="%d,1" backgroundColor="%s" zPosition="1" />'
        '<widget name="preview" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="%s" '
        'backgroundColor="%s" transparent="1" zPosition="1" />'
        '<widget name="stare" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="%s" '
        'backgroundColor="%s" transparent="1" valign="center" zPosition="1" />'
        '<eLabel position="%d,%d" size="%d,1" backgroundColor="%s" zPosition="1" />'
        '%s</screen>' % (
            nume, s(72), s(40), s(1240), s(1000), c['hdsPanelDialog'],
            s(1240), s(2), c['hdsLine'],
            s(32), s(18), s(1000), s(56), fnt(40), c['hdsText'], c['hdsPanelDialog'],
            s(1048), s(18), s(160), s(56), fnt(40), c['hdsText'], c['hdsPanelDialog'],
            s(32), s(88), s(1176), c['hdsDivider'],
            s(32), s(104), s(1176), s(k['lista_h']), c['hdsText'], c['hdsPanelDialog'], c['hdsBrand'], lista,
            s(32), s(k['linie_y']), s(1176), c['hdsDivider'],
            s(32), s(k['preview_y']), s(1176), s(k['preview_h']), fnt(28), c['hdsText2'], c['hdsPanelDialog'],
            s(32), s(k['stare_y']), s(1176), s(k['stare_h']), fnt(26), c['hdsAmber'], c['hdsPanelDialog'],
            s(32), s(924), s(1176), c['hdsDivider'],
            taste))


def _rand_din_skin(nume):
    """(x, y, width, height) from <parameter name=name value="x,y,width,height"> of the active skin,
    with the selection list row height (alias ChoiceList, with user-chosen font size), or None."""
    try:
        from skin import getParameterFromSkin, getListFont
        cote, din_skin = getParameterFromSkin(nume, (0, 0, 0, 0))
        if not din_skin:
            return None
        _font, inaltime = getListFont('ChoiceList', ('Regular', 20, 25))
        return (cote[0], cote[1], cote[2], inaltime or cote[3])
    except Exception:
        return None


class AlegereDinLista(ChoiceBox):
    """Selection window for all scanners (cable, terrestrial, satellite): many rows, with group titles by country
    and notes. In this window, no row has a key (keys=['']*n): Green and OK select the highlighted row, and Red means
    back, as in scanners. Arrows skip rows without a key (titles and notes), so only with arrows and OK can you reach
    selectable rows. In the HDSatelit skin, the screen
    is HdsAlegereScaner (HdsCadru1240 frame, with title in the plate and keys at the bottom); there, if the skin
    provides the HdsAlegereScanerRand parameter (x,y,width,height), the rows are drawn across the full width of the
    list, with group titles and notes in their own colors. On other skins, their ChoiceBox remains."""

    def __init__(self, session, title='', list=None, selection=0):
        randuri = list or []
        ChoiceBox.__init__(self, session, title=title, list=randuri, keys=[''] * len(randuri), selection=selection,
                           skin_name=['HdsAlegereScaner'])
        self.setTitle(title)
        self['key_red'] = StaticText(_('Înapoi'))
        self['key_green'] = StaticText(_('Alege'))
        cote = _rand_din_skin('HdsAlegereScanerRand')
        if cote:
            self.list = [self._rand(r, cote) for r in randuri]
            self['list'].setList(self.list)
            # Content placed before the list has its size: scroll bar appears only at the first key; a move on the
            # same row, after window layout, draws it from the beginning (the list seems to end differently).
            self.onLayoutFinish.append(self._arataBaraDeDerulare)
        # Left / right give page (in a long list you get anywhere quickly only with arrows); held down,
        # arrows go further; key release is bound without effect, so the log doesn't write "unknown action".
        try:
            actiuni = getattr(self['actions'], 'actions', None)
        except KeyError:
            actiuni = None
        if isinstance(actiuni, dict):
            actiuni.update({'left': self.paginaSus, 'right': self.paginaJos, 'leftRepeated': self.paginaSus,
                            'rightRepeated': self.paginaJos, 'upRepeated': self.up, 'downRepeated': self.down})
            for nume in TASTE_RIDICATE:
                actiuni.setdefault(nume, _nimic)

    def _arataBaraDeDerulare(self):
        try:
            lista = self['list']
            lista.instance.moveSelectionTo(lista.l.getCurrentSelectionIndex())
        except Exception as eroare:
            print('[ScanerCablu] bara de derulare: %s' % eroare)

    @staticmethod
    def _rand(rand, cote):
        """Row drawn by us: text across the full width given by the skin; group title in hdsBrandLight,
        note in hdsAmber, selectable row in list color. Text is full: a row that does not fit scrolls
        (lib/gui/elabel.h)."""
        from enigma import eListboxPythonMultiContent, RT_HALIGN_LEFT, RT_VALIGN_CENTER
        culoare = None
        if rand[1] is None:
            liste = _dependenta('liste')
            culoare = _culoare_skin('hdsAmber' if liste.este_nota(rand) else 'hdsBrandLight')
        x, y, w, h = cote
        return [rand, (eListboxPythonMultiContent.TYPE_TEXT, x, y, w, h, 0, RT_HALIGN_LEFT | RT_VALIGN_CENTER,
                       rand[0], culoare)]

    def _sari(self, sus):
        """Move the highlighted row to the first row with a key in the given direction; if none exists, it stays where it was."""
        lista = self['list']
        n = len(lista.list)
        if not n:
            return
        pas = lista.instance.moveUp if sus else lista.instance.moveDown
        inapoi = lista.instance.moveDown if sus else lista.instance.moveUp
        facuti = 0
        for _i in range(n):
            inainte = lista.l.getCurrentSelectionIndex()
            lista.instance.moveSelection(pas)
            if lista.l.getCurrentSelectionIndex() == inainte:
                break
            facuti += 1
            rand = lista.l.getCurrentSelection()[0]
            if rand[1] is not None:
                self.updateSummary(lista.l.getCurrentSelectionIndex())
                return
        for _i in range(facuti):
            lista.instance.moveSelection(inapoi)

    def up(self):
        self._sari(True)

    def down(self):
        self._sari(False)

    def _pagina(self, sus):
        """One page up or down; if the page stops on a title or note, the highlighted row moves to the first
        row with a key below it (or above it, at the end of the list)."""
        lista = self['list']
        if not lista.list:
            return
        lista.instance.moveSelection(lista.instance.pageUp if sus else lista.instance.pageDown)
        if lista.l.getCurrentSelection()[0][1] is None:
            inainte = lista.l.getCurrentSelectionIndex()
            self._sari(False)
            if lista.l.getCurrentSelectionIndex() == inainte:
                self._sari(True)
        self.updateSummary(lista.l.getCurrentSelectionIndex())

    def paginaSus(self):
        self._pagina(True)

    def paginaJos(self):
        self._pagina(False)

    def keyGreen(self):
        self.go()

    def keyRed(self):
        self.cancel()


def _nimic():
    pass


# Arrow release (keymap.xml, DirectionActions, flags="b"): reaches any map bound to DirectionActions.
TASTE_RIDICATE = ('upUp', 'downUp', 'leftUp', 'rightUp')

# Key for the action row at the end of the scanner list: OK on it starts the scan (same as Green), so the
# screen can be used only with arrows and OK. The row is only in the screen list, not in fields(type), which
# the /scan web page also reads; the key never reaches the saved configuration.
RAND_CAUTA = '_cauta'


def _culoare_skin(nume):
    """Color `nume` from the active skin, as a number for a list drawn from Python, or None. Alpha FF would be read
    by the list as a reference to a row column (MultiContentTemplateColor), so it is removed."""
    try:
        import skin
        c = skin.colorNames.get(nume)
        if c is not None:
            v = c.argb()
            return v & 0xFFFFFF if (v >> 24) == 0xFF else v
    except Exception:
        pass
    return None


class EcranScaner(Screen):
    """Rows of the chosen type, changed with OK, left and right; scan starts with OK on the last row ("Scan now",
    RAND_CAUTA) or with Green. Opened without type, the first row is the scan type; opened from the menu with the
    type given, the row is missing (a single path to each type).
    Subclass provides: CALE_CONFIG, ANTET_CONFIG, FEL_IMPLICIT, CAMPURI_MHZ and methods types(),
    fields(type), selections(field), config_implicit(), prepare(type, values), request(res), titlu_fel(type),
    preview(res).
    Row types: 'list' (left/right through values), 'selection' (OK opens large list, with titles by country),
    'numeric' (OK opens keyboard). Keys are
    StaticText (key_red..key_blue), drawn by the HdsCadru1240 frame with their color bar; as sources, on a skin that
    doesn't have them, it doesn't leave "skin is missing element" in the log."""

    CALE_CONFIG = CALE_CONFIG
    ANTET_CONFIG = 'Scaner'
    FEL_IMPLICIT = 'manual'
    CAMPURI_MHZ = ('frecventa',)
    COTE = {}

    def __init__(self, session, fel=None, config_initial=None):
        List = _dependenta('List')
        Screen.__init__(self, session)
        self.skin = skin_rezerva(self.__class__.__name__, self.COTE)
        self._fonturi = fonturi_texte(self.__class__.__name__)
        # Selection list rows do not change while the screen is open: they are made once per field (an arrow on the
        # "Operator" row used to request them two-three times, reading the lists each time).
        self._cache_alegeri = {}
        self._config = self.potriveste_config(citeste_config(self.CALE_CONFIG, self.config_implicit()))
        for cheie, valoare in (config_initial or {}).items():
            if cheie in self._config and valoare is not None:
                self._config[cheie] = str(valoare)
        coduri = [f for f, _n in self.feluri()]
        self._fel_fix = fel if fel in coduri else None
        if fel in coduri:
            self._config['fel'] = fel
        elif self._config.get('fel') not in coduri:
            self._config['fel'] = self.FEL_IMPLICIT
        self._rez_in_asteptare = None
        self._camp_in_editare = None
        self._alegere_in_editare = None
        self._culoare_valorii = culoare_valoare()
        self._intrari = []
        self._construieste_lista()

        self['lista'] = List(self._intrari, enableWrapAround=True)
        self['preview'] = Label('')
        self['stare'] = Label(self.ajutor())
        self['key_red'] = StaticText(_('Înapoi'))
        self['key_green'] = StaticText(_('Caută acum'))
        self['key_yellow'] = StaticText(_('Schimbă'))
        self['key_blue'] = StaticText('')
        actiuni = {
            'red': self.inchide,
            'green': self.cauta,
            'yellow': self._galben,
            'ok': self.schimba_valoare,
            'cancel': self.inchide,
            'up': self._sus,
            'down': self._jos,
            'left': self._stanga,
            'right': self._dreapta,
            'upRepeated': self._sus,
            'downRepeated': self._jos,
            'leftRepeated': self._stanga,
            'rightRepeated': self._dreapta,
        }
        # Key release, without effect, so the log doesn't write "unknown action".
        actiuni.update((nume, _nimic) for nume in TASTE_RIDICATE)
        self['tastatura'] = ActionMap(['ColorActions', 'OkCancelActions', 'DirectionActions'], actiuni, -1)
        # Maumixio (Digital-Forum 224632, 26.11): on a number row the remote digits write the value directly, no
        # keyboard; the first digit starts a new value, the next ones are added, another row or key ends it
        self._cifre_camp = None
        self['cifre'] = NumberActionMap(['NumberActions'], dict((str(i), self._cifra) for i in range(10)), -1)
        self._actualizeaza_preview()
        self.setTitle(self.titlu_fel(self._config['fel']))
        self.onLayoutFinish.append(self._potriveste_textele)

    def potriveste_config(self, c):
        """Space for subclass: updates values written by an older version of the screen."""
        return c

    def ajutor(self):
        """Status row when there is nothing to say: what the keys do. A single row even with fonts enlarged to 130
        % (Green, "Scan now", is seen in the key bar)."""
        return _('Parametrii se păstrează automat. Schimbă cu OK sau săgețile.')

    # ---- Texts below the list (preview and status) ----
    def _potriveste_textele(self):
        for nume in ('preview', 'stare'):
            potriveste_textul(self[nume], *self._fonturi[nume])

    def scrie_stare(self, text):
        self['stare'].setText(text)
        potriveste_textul(self['stare'], *self._fonturi['stare'])

    def _alegeri(self, cheie):
        if cheie not in self._cache_alegeri:
            self._cache_alegeri[cheie] = self.alegeri(cheie)
        return self._cache_alegeri[cheie]

    def _la_schimbare(self, cheie):
        """A value chosen by the user: the chosen operator remains theirs (potriveste_config no longer moves it)."""
        if cheie == 'operator' and 'operator_ales' in self._config:
            self._config['operator_ales'] = '1'

    # ---- rows ----
    def _campuri(self):
        campuri = list(self.campuri(self._config['fel']))
        if self._fel_fix:
            return campuri
        return [('fel', _('Felul scanării'), 'lista', self.feluri())] + campuri

    def _scurt(self, text):
        """Value from the list, full (valoare_scurta)."""
        return valoare_scurta(text, self.COTE)

    def _eticheta_valoare(self, cheie, tip, optiuni):
        val = self._config.get(cheie, '')
        if tip == 'numeric':
            return val if val else '-'
        if tip == 'alegere':
            for text, c in self._alegeri(cheie):
                if c is not None and c == val:
                    return self._scurt(text.strip())
            return _('(alege cu OK)')
        for c, text in optiuni or []:
            if str(c) == str(val):
                return self._scurt(text)
        return val

    def _construieste_lista(self):
        self._intrari = [(eticheta, cheie, self._eticheta_valoare(cheie, tip, optiuni), self._culoare_valorii)
                         for cheie, eticheta, tip, optiuni in self._campuri()]
        self._intrari.append((_('Caută acum'), RAND_CAUTA, '', self._culoare_valorii))

    def _actualizeaza_preview(self):
        try:
            rez = self.pregateste(self._config['fel'], self._config)
        except Exception as e:
            rez = {'eroare': _('Eroare: %s') % e}
        self['preview'].setText(self.preview(rez))
        potriveste_textul(self['preview'], *self._fonturi['preview'])

    def preview(self, rez):
        return rez.get('eroare') or rez.get('text', '')

    def _reactualizeaza(self):
        """Rows again after a change; cursor remains on the changed row (after key, Components/HdsCursorLista): setList
        alone would take it to the first row."""
        pune_randurile = _dependenta('pune_randurile')
        self._construieste_lista()
        pune_randurile(self['lista'], self._intrari)
        self._actualizeaza_preview()
        self.setTitle(self.titlu_fel(self._config['fel']))

    def _camp_curent(self):
        selectat = self['lista'].getCurrent()
        if not selectat:
            return None
        for camp in self._campuri():
            if camp[0] == selectat[1]:
                return camp
        return None

    # ---- keys ----
    def _sus(self):
        self._cifre_camp = None
        self['lista'].selectPrevious()

    def _jos(self):
        self._cifre_camp = None
        self['lista'].selectNext()

    CIFRE_MAXIM = 9

    def _cifra(self, numar):
        """A remote digit on a 'numeric' row: the value written directly (first digit replaces, the next ones add)."""
        camp = self._camp_curent()
        if not camp or camp[2] != 'numeric':
            return
        cheie = camp[0]
        val = self._config.get(cheie, '') if self._cifre_camp == cheie else ''
        self._config[cheie] = (val + str(numar))[:self.CIFRE_MAXIM]
        self._cifre_camp = cheie
        self.scrie_stare(self.ajutor())
        self._reactualizeaza()

    def _cicleaza(self, pas):
        camp = self._camp_curent()
        if not camp:
            return
        cheie, _eticheta, tip, optiuni = camp
        if tip == 'lista' and optiuni:
            coduri = [str(c) for c, _t in optiuni]
        elif tip == 'alegere':
            # Rows that open another scan type (PREFIX_FEL) are not values: left / right skip them.
            coduri = [c for _t, c in self._alegeri(cheie) if c is not None and not str(c).startswith(PREFIX_FEL)]
        else:
            return
        if not coduri:
            return
        val = str(self._config.get(cheie, ''))
        idx = coduri.index(val) if val in coduri else (-1 if pas > 0 else 0)
        self._config[cheie] = coduri[(idx + pas) % len(coduri)]
        self._la_schimbare(cheie)
        self._reactualizeaza()

    def _stanga(self):
        self._cicleaza(-1)

    def _dreapta(self):
        self._cicleaza(1)

    def _galben(self):
        """Yellow ("Change") changes only values; on the "Scan now" row it does not start the scan."""
        selectat = self['lista'].getCurrent()
        if selectat and selectat[1] == RAND_CAUTA:
            return
        self.schimba_valoare()

    def schimba_valoare(self):
        """OK: selections of the highlighted row (selection window; keyboard for numbers); on the "Scan now" row it starts
        the scan, like Green."""
        self._cifre_camp = None
        selectat = self['lista'].getCurrent()
        if selectat and selectat[1] == RAND_CAUTA:
            self.cauta()
            return
        camp = self._camp_curent()
        if not camp:
            return
        cheie, eticheta, tip, optiuni = camp
        if tip == 'lista':
            # Same selection window as for rows with long lists (and as in Detailed scan): OK shows values,
            # does not jump to the next; left / right change them on the spot.
            randuri = [(text, str(c)) for c, text in optiuni or []]
            if not randuri:
                return
            val = str(self._config.get(cheie, ''))
            poz = [i for i, r in enumerate(randuri) if r[1] == val]
            self._alegere_in_editare = cheie
            self.session.openWithCallback(self._dupaAlegere, AlegereDinLista, title=eticheta, list=randuri,
                                          selection=poz[0] if poz else 0)
        elif tip == 'alegere':
            randuri = self._alegeri(cheie)
            if not randuri:
                self.scrie_stare(_('Lista e goală: fișierul cu frecvențe lipsește de pe receptor.'))
                return
            val = self._config.get(cheie, '')
            poz = [i for i, r in enumerate(randuri) if r[1] is not None and r[1] == val]
            if not poz:
                poz = [i for i, r in enumerate(randuri) if r[1] is not None]
            self._alegere_in_editare = cheie
            self.session.openWithCallback(self._dupaAlegere, AlegereDinLista, title=eticheta, list=randuri,
                                          selection=poz[0] if poz else 0)
        elif tip == 'numeric':
            self._camp_in_editare = cheie
            self.session.openWithCallback(self._dupaTastatura, tastatura(), title=eticheta,
                                          text=self._config.get(cheie, ''))

    def deschide_fel(self, fel):
        """Row in the selection list that leads to another scan type (PREFIX_FEL): window of that type, above this
        one (Back returns here). Subclass provides its class."""
        self.session.open(self.__class__, fel)

    def _dupaAlegere(self, rand=None):
        liste = _dependenta('liste')
        cheie, self._alegere_in_editare = self._alegere_in_editare, None
        if not rand or cheie is None:
            return
        if rand[1] is None:
            if liste.este_nota(rand):
                self.scrie_stare(_('Acel rând e o explicație și nu se poate alege.'))
            else:
                self.scrie_stare(_('Acela e un titlu de grupă. Alege un rând de sub el.'))
            return
        if str(rand[1]).startswith(PREFIX_FEL):
            # Not a field value (configuration remains as it was): opens that type.
            self.deschide_fel(str(rand[1])[len(PREFIX_FEL):])
            return
        self._config[cheie] = rand[1]
        self._la_schimbare(cheie)
        self.scrie_stare(self.ajutor())
        self._reactualizeaza()

    def _dupaTastatura(self, text=None):
        liste = _dependenta('liste')
        cheie, self._camp_in_editare = self._camp_in_editare, None
        if text is None or cheie is None:
            return
        text = text.strip()
        if cheie in self.CAMPURI_MHZ:
            bun = not text or liste.hz_din_mhz(text) is not None
        else:
            bun = not text or text.isdigit()
        if not bun:
            self.scrie_stare(_('Valoare nevalidă: aici se scrie un număr.'))
            return
        self._config[cheie] = text
        self.scrie_stare(self.ajutor())
        self._reactualizeaza()

    # ---- scan ----
    def cauta(self):
        scrie_config(self.CALE_CONFIG, self._config, self.ANTET_CONFIG)
        try:
            rez = self.pregateste(self._config['fel'], self._config)
        except Exception as e:
            self.scrie_stare(_('Eroare: %s') % e)
            return
        if rez.get('eroare'):
            self._eroare(rez['eroare'])
            return
        if rez.get('intrebare'):
            self._rez_in_asteptare = rez
            from Screens.MessageBox import MessageBox
            self.session.openWithCallback(self._dupaIntrebare, MessageBox, rez['intrebare'], MessageBox.TYPE_YESNO)
            return
        self._porneste(rez)

    def _dupaIntrebare(self, da=False):
        rez, self._rez_in_asteptare = self._rez_in_asteptare, None
        if not rez:
            return
        if not da:
            self.scrie_stare(_('Căutarea nu a pornit.'))
            return
        self._porneste(rez)

    def _porneste(self, rez):
        try:
            cerere = self.cerere(rez)
        except Exception as e:
            self.scrie_stare(_('Eroare: %s') % e)
            return
        # What is being scanned remains written in the preview; upon returning from the scan, the status shows the help again.
        self.scrie_stare(self.ajutor())
        from Screens.ServiceScan import ServiceScan
        self.session.open(ServiceScan, cerere)

    def _eroare(self, text):
        self.scrie_stare(text)
        from Screens.MessageBox import MessageBox
        self.session.open(MessageBox, text, MessageBox.TYPE_ERROR)

    def inchide(self):
        scrie_config(self.CALE_CONFIG, self._config, self.ANTET_CONFIG)
        self.close()


class ScanerCablu(EcranScaner):
    """Cable scanner: the five types from TYPES, on the first DVB-C tuner started."""

    CALE_CONFIG = CALE_CONFIG
    ANTET_CONFIG = 'Scaner de cablu HDSatelit: ultimii parametri folositi'
    FEL_IMPLICIT = 'manual'
    CAMPURI_MHZ = ('frecventa',)

    def __init__(self, session, fel=None, config_initial=None):
        EcranScaner.__init__(self, session, fel, config_initial)

    def feluri(self):
        return nume_feluri()

    def titlu_fel(self, fel):
        return '%s: %s' % (_('Scanare prin cablu'), titluri_scurte().get(fel, ''))

    def config_implicit(self):
        return config_implicit()

    def potriveste_config(self, c):
        """Operator saved by an older version, when the screen remembered every row (operator_ales empty), and which is not
        from the user's country (e.g., Ziggo, the first row of the old list) switches to the first operator in their
        country. After a user choice (_on_change), the operator remains whatever it is."""
        liste = _dependenta('liste')
        if c.get('operator_ales') == '1':
            return c
        tara3 = liste.tara_alfa3()
        lista = liste.gaseste(liste.liste_cablu(), c.get('operator'))
        if tara3 and (lista is None or lista.get('tara') != tara3):
            implicit = config_implicit()
            if implicit.get('operator'):
                c['operator'] = implicit['operator']
        return c

    def campuri(self, fel):
        return campuri(fel)

    def alegeri(self, camp):
        return alegeri(camp)

    def pregateste(self, fel, valori):
        return pregateste(fel, valori)

    def cerere(self, rez):
        return cerere_scanare(rez)


# Including import with * keeps public names available before postponement.
__all__ = [nume for nume in __dir__() if not nume.startswith('_')]
