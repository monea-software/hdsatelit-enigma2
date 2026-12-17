# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Atributele declarative ale ghidului, comune desenului TV si paginii web."""
import time

CULORI = tuple(
    'Entry%sColor%s' % (fel, stare)
    for fel in ('Background', 'Foreground')
    for stare in ('', 'Selected', 'Now', 'NowSelected', 'Past', 'PastSelected')
) + tuple(
    '%s%sColor%s' % (tip, fel, stare)
    for tip in ('Record', 'Zap') for fel in ('Background', 'Foreground')
    for stare in ('', 'Selected')
) + ('EntryBorderColor', 'ServiceBackgroundColor', 'ServiceBackgroundColorNow',
     'ServiceForegroundColor', 'ServiceForegroundColorNow', 'ServiceBorderColor',
     'TimeBackgroundColor', 'TimeForegroundColor', 'PrimeTimeBackgroundColor', 'PrimeTimeForegroundColor')
FONTURI = ('EntryFontGraphical', 'EntryFontInfobar', 'EventFontInfobar', 'ServiceFontGraphical',
           'ServiceFontInfobar', 'TimelineFont', 'TimeFontVertical', 'EventFontVertical')
NUMERE = ('EventBorderWidth', 'EventNamePadding', 'ServiceBorderWidth', 'ServiceNamePadding')
NUME = {n.lower(): n for n in CULORI + FONTURI + NUMERE + ('EntryFontWrap', 'TimelineAlignment')}


def css(culoare):
    """Alfa Enigma2 este transparenta; CSS foloseste opacitatea."""
    return '#%06x%02x' % (culoare & 0xffffff, 255 - ((culoare >> 24) & 255))


def fontWeb(font):
    familie, marime = font
    return dict(fontFamily='"%s",system-ui,sans-serif' % familie.replace('"', ''),
                fontSize='%dpx' % marime, fontWeight='bold' if 'bold' in familie.lower() else 'normal')


class Stil:
    def __init__(self):
        self.valori = {}

    def primeste(self, nume, valoare, parseColor=None):
        nume = NUME.get(nume.lower())
        if nume is None:
            return False
        if nume in CULORI:
            if parseColor is not None:
                culoare = parseColor(valoare)
                valoare = culoare.argb() if hasattr(culoare, 'argb') else int(culoare)
            else:
                valoare = int(valoare.lstrip('#'), 16)
        elif nume in FONTURI:
            familie, marime = valoare.rsplit(';', 1)
            valoare = (familie.strip(), int(marime))
            if not familie.strip() or not 1 <= valoare[1] <= 512:
                raise ValueError(nume)
        elif nume in NUMERE:
            valoare = max(0, min(256, int(valoare)))
        elif nume == 'EntryFontWrap':
            valoare = str(valoare).lower() in ('1', 'true', 'yes')
        elif nume == 'TimelineAlignment':
            valoare = str(valoare).lower()
            if valoare not in ('left', 'center', 'right'):
                raise ValueError(nume)
        self.valori[nume] = valoare
        return True

    def culoare(self, nume, implicit=None):
        return self.valori.get(nume, implicit)

    def emisiune(self, inceput, durata, acum, ales=False, fel='', fond=None, text=None):
        stare = 'Past' if inceput + max(0, durata) <= acum else 'Now' if inceput <= acum else ''
        selectat = 'Selected' if ales else ''
        rez = []
        for tip, implicit in (('Background', fond), ('Foreground', text)):
            candidat = implicit
            for sufix in ('', stare, selectat, stare + selectat):
                candidat = self.culoare('Entry%sColor%s' % (tip, sufix), candidat)
            if fel in ('inregistrare', 'comutare'):
                prefix = 'Record' if fel == 'inregistrare' else 'Zap'
                candidat = self.culoare(prefix + tip + 'Color', candidat)
                if ales:
                    candidat = self.culoare(prefix + tip + 'ColorSelected', candidat)
            rez.append(candidat)
        return tuple(rez)

    def web(self):
        return {k: css(v) if k in CULORI else v for k, v in self.valori.items()}

    def webEmisiune(self, inceput, durata, acum, ales=False, fel='', context='grafic'):
        fond, text = self.emisiune(inceput, durata, acum, ales, fel)
        rez = {}
        for nume, valoare in (('backgroundColor', fond), ('color', text)):
            if valoare is not None:
                rez[nume] = css(valoare)
        for nume, atribut in (('borderColor', 'EntryBorderColor'),):
            if atribut in self.valori:
                rez[nume] = css(self.valori[atribut])
        for nume, atribut in (('borderWidth', 'EventBorderWidth'), ('paddingLeft', 'EventNamePadding'),
                              ('paddingRight', 'EventNamePadding')):
            if atribut in self.valori:
                rez[nume] = '%dpx' % self.valori[atribut]
        if 'EventBorderWidth' in self.valori:
            rez['borderStyle'] = 'solid'
            rez['outline'] = 'none'
        font = self.valori.get('EntryFontGraphical') if context == 'grafic' else (
            self.valori.get('EventFontInfobar') or self.valori.get('EntryFontInfobar') or
            self.valori.get('EventFontVertical'))
        if font:
            rez.update(fontWeb(font))
        if self.valori.get('EntryFontWrap'):
            rez['whiteSpace'] = 'normal'
        return rez

    def webTimp(self, inceput, durata):
        prefix = 'PrimeTime' if inceput <= oraSeara(inceput) < inceput + max(0, durata) else 'Time'
        rez = {}
        for cssNume, atribut in (('backgroundColor', prefix+'BackgroundColor'), ('color', prefix+'ForegroundColor')):
            if atribut in self.valori:
                rez[cssNume] = css(self.valori[atribut])
        if 'TimeFontVertical' in self.valori:
            f = self.valori['TimeFontVertical']
            rez.update(fontWeb(f))
        return rez


def dinTema(context='grafic'):
    """Citeste numai XML-ul temei deja incarcate; nu importa pluginul desemnat de ecran."""
    stil = Stil()
    try:
        import skin
        nume = ('HdsGhidGrafic', 'GraphMultiEPG') if context == 'grafic' else ('EPGSelection',)
        # Ecranul HDS explicit are prioritate fata de contractul grafic comun.
        for cerut in nume:
            for cale, radacina in skin.dom_skins:
                for ecran in radacina.findall('screen'):
                    if ecran.get('name') != cerut:
                        continue
                    for widget in ecran.findall('widget'):
                        if widget.get('name') not in ('grila', 'rigla', 'list', 'list1', 'epg_list', 'timeline_text'):
                            continue
                        for k, v in widget.attrib.items():
                            try:
                                stil.primeste(k, v, skin.parseColor)
                            except (ValueError, TypeError, KeyError, getattr(skin, 'SkinError', ValueError)) as e:
                                skin.skinWarning('Ghid: %s=%s (%s)' % (k, v, e))
                    if stil.valori:
                        return stil
    except (ImportError, AttributeError):
        pass
    return stil


def oraSeara(acum):
    ora, minut = 20, 15
    try:
        from Components.config import config
        ora, minut = config.epgselection.grid.primetime.value
    except (ImportError, AttributeError, TypeError, ValueError):
        pass
    t = time.localtime(acum)
    return int(time.mktime((t.tm_year, t.tm_mon, t.tm_mday, ora, minut, 0, -1, -1, -1)))
