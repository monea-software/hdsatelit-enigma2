# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HdsDvbI: DVB-I screens (internet channels) in the HDSatelit image.

Written from scratch.
Accessed from menu: Settings > Internet Sources > DVB-I.

DVB-I screens (Stitch design):
  HdsDvbISetup "Internet channels (DVB-I)": country and region chosen from DVB-I registries, country lists (the real
                    ones checked automatically, test ones to be checked manually), automatic switch to internet,
                    channels tried from home, manually entered addresses (advanced). Green reloads, Yellow tries
                    channels, Blue adds an
  address. HdsDvbIAlegeTara list of countries from registries (cached response; registries are queried again when
  missing). HdsDvbIAvansat predefined lists, manually entered addresses and DVB-I startup (what was previously the
  settings screen). HdsDvbIOprit message for a channel blocked for the user's country, with key to
  VPN setting. HdsDvbIReloadNow reload now (DVB-I Reload
Now). All logic is in Components/HdsDvbISetari.py (same in web page /dvb-i, HdsWebControl/internet_web.py).
"""
from __future__ import absolute_import, unicode_literals

import time

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.Button import Button
from Components.Sources.StaticText import StaticText
from enigma import eTimer, eListboxPythonMultiContent, RT_HALIGN_LEFT, RT_VALIGN_CENTER

# ---------------------------------------------------------------- settings
# Reading and writing /etc/enigma2/hdsdvbi.conf, predefined lists (from the DVB-I plugin, a single list) and
# reloading stay in Components/HdsDvbISetari.py, the same for these screens and for the web page /dvb-i
# (HdsWebControl/internet_web.py). Previously, there was a copy of the reading and writing here, which lost interval_refresh.
from Components import HdsDvbISetari as S
from Components import HdsMarireText as MT

CALE_CONFIG = S.CALE_CONFIG
CITIRE_MS = 1500
# DRL0412A: how long a page of the chosen row explanation stays when it does not fit in the label (like Screens/Setup.AJUTOR_PAGINA_MS)
RAND_PAGINA_MS = 6000

# HD system colors Satelit Control (Stitch): background, lines, accent, texts, green, amber, red
FUNDAL = "#0010162a"
LINIE = "#001c2440"
ALBASTRU = "#00374ea1"
TEXT = "#00f2f4f8"
TEXT2 = "#00c9d2e3"
TEXT3 = "#00aeb9cc"
VERDE = "#004fd18b"
GALBEN = "#00f1c40f"
ROSU = "#00ff6b5e"
CULORI_STARE = {"bun": VERDE, "chihlimbar": GALBEN, "rau": ROSU, "slab": TEXT3}


def _citeste_config():
    return S.citeste()


def _scrie_config(config):
    S.scrie(config)


def _taste(y, taste):
    """colored pills and key labels (Stitch sheet: pill 28x16, label 24 px, 44 px between keys)"""
    culori = {"red": ROSU, "green": VERDE, "yellow": GALBEN, "blue": ALBASTRU}
    rez = []
    for nume, x, latime in taste:
        rez.append('<eLabel position="%d,%d" size="28,16" backgroundColor="%s" zPosition="2" />' % (x, y + 12, culori[nume]))
        rez.append('<widget source="key_%s" render="Label" position="%d,%d" size="%d,40" font="Regular;24" valign="center" '
            'foregroundColor="%s" backgroundColor="%s" transparent="1" zPosition="2" />' % (nume, x + 40, y, latime, TEXT, FUNDAL))
    return "\n".join(rez)


def _stari(x, y, latime, inaltime, font):
    return "\n".join('<widget source="stare_%s" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" valign="center" '
        'foregroundColor="%s" backgroundColor="%s" transparent="1" zPosition="1" />' % (k, x, y, latime, inaltime, font, c, FUNDAL)
        for k, c in sorted(CULORI_STARE.items()))


# ---------------------------------------------------------------- main DVB-I screen
class HdsDvbIReloadNow(Screen):
    """HDSatelit: "DVB-I Reload Now" from the menu opened exactly
    the same screen as "DVB-I Setup", without any real action. New, minimal screen: effectively
    starts reloading the configured lists (plugin.reincarca_acum(), separate thread, does
    not block the interface) and shows the result when finished."""

    skin = """
        <screen name="HdsDvbIReloadNow" resolution="1920,1080" position="center,center" size="760,220" flags="wfNoBorder" backgroundColor="#0010162a" title="DVB-I: Reîncărcare">
            <eLabel position="0,0" size="760,1" backgroundColor="#00374ea1" zPosition="1" />
            <widget name="stare" position="40,30" size="680,120" font="Regular;26" halign="center" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" transparent="1" />
            <eLabel position="40,166" size="28,16" backgroundColor="#00ff6b5e" zPosition="2" />
            <widget name="buton_rosu" position="80,154" size="300,40" font="Regular;24" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" transparent="1" />
        </screen>"""

    def __init__(self, session):
        Screen.__init__(self, session)
        self._inchis = False
        self['stare'] = Label(_('Se reîncarcă listele DVB-I configurate...'))
        self['buton_rosu'] = Button(_('Înapoi'))
        self['tastatura'] = ActionMap(['ColorActions', 'OkCancelActions'],
            {'red': self.close, 'cancel': self.close, 'ok': self.close}, -1)
        self.onLayoutFinish.append(self._porneste)

    def close(self, *args):
        ceas = getattr(self, '_ceas', None)
        if ceas is not None:
            ceas.stop()
        # HDSatelit (found through real testing, KeyError not captured): reloading
        # runs on a separate thread; if the user closes the screen BEFORE it finishes, the
        # _ready() callback would come later anyway and try to write to a widget of an already
        # closed screen ("self['status']" -> KeyError: 'status'). Simple flag, checked in
        # _ready() before touching any widget.
        self._inchis = True
        Screen.close(self, *args)

    def _porneste(self):
        # a reload already started (from web or settings screen) reports its result here when finished
        if not S.reincarca(la_gata=self._gata):
            self._ceas = eTimer()
            self._ceas.callback.append(self._verifica)
            self._ceas.start(500, False)

    def _verifica(self):
        st = S.stareReincarcare()
        if st['in_curs']:
            return
        self._ceas.stop()
        self._gata(st['succes'], st['eroare'])

    def _gata(self, succes, eroare):
        if self._inchis:
            return
        if succes and S.stareReincarcare().get('fara_liste'):
            # 0.6.2: no list to download (no country, lists or addresses): not "successfully finished"
            self['stare'].setText(_(S.TEXT_FARA_LISTE))
        elif succes:
            self['stare'].setText(_('Reîncărcare terminată cu succes.\nApasă OK sau Roșu pentru a închide.'))
        else:
            self['stare'].setText(_('Reîncărcarea a eșuat: %s\nApasă OK sau Roșu pentru a închide.') % (eroare or '?'))


def _factor():
    try:
        import skin
        return skin.factorHds()
    except Exception:
        return 1.0, 1.0, 1.0


def _fontHds(nume):
    """HD font Satelit with role `nume` under a foreign skin (skin.fontHds); with HDSatelit chosen, `nume`"""
    try:
        import skin
        return skin.fontHds(nume)
    except Exception:
        return nume


def _bifa(aleasa):
    """list box (lists/bifa_on.png / bifa_off.png from skin, like SelectionList), or None"""
    try:
        from skin import getListPixmap
        return getListPixmap("SelectionListImage", "on" if aleasa else "off")
    except Exception:
        return None, False


class ListaRanduri(MenuList):
    """DVB-I screen rows drawn from Python: text centered on the row and, for country lists, box checked or not
    (Stitch sheet: rows of 64 px, text 28 px, box before name). Numbers are on 1920 (skin.factorHds). Font
    is set from code, so it follows Text Size (Components/HdsMarireText); with text enlarged the row grows with
    it (at 100 % same numbers)."""

    def __init__(self, inaltime=64, font=28):
        MenuList.__init__(self, [], content=eListboxPythonMultiContent)
        sx, sy, sf = _factor()
        self._sx, self._sy = sx, sy
        self._inaltime = MT.inaltimeCod(max(1, int(round(inaltime * sy))))
        self.l.setFont(0, MT.fontCod(_fontHds("Regular"), max(1, int(round(font * sf)))))
        self.l.setItemHeight(self._inaltime)

    def applySkin(self, desktop, parent):
        ret = MenuList.applySkin(self, desktop, parent)
        # itemHeight from skin (64) would put the row back: with text enlarged it remains what is calculated here
        MT.randuriCod(self, self._inaltime)
        return ret

    def intrare(self, text, bifa=None, latime=1304):
        sx, h = self._sx, self._inaltime
        rez = [text]
        x = int(round(20 * sx))
        if bifa is not None:
            png, din_skin = _bifa(bifa)
            if png is not None:
                m = int(round(32 * sx))
                rez.append((eListboxPythonMultiContent.TYPE_PIXMAP_ALPHABLEND if din_skin else
                    eListboxPythonMultiContent.TYPE_PIXMAP_ALPHATEST, x, max(0, (h - m) // 2), m, m, png))
                x += m + int(round(16 * sx))
            else:
                text = ("[x] " if bifa else "[  ] ") + text
        rez.append((eListboxPythonMultiContent.TYPE_TEXT, x, 0, max(1, int(round(latime * sx)) - x), h, 0,
            RT_HALIGN_LEFT | RT_VALIGN_CENTER, text))
        return rez


def _plugin():
    try:
        from Plugins.SystemPlugins.HdsDvbI import plugin
        return plugin
    except Exception:
        return None


def _rezumatIncercari():
    try:
        from Components import HdsDvbIDate
        return HdsDvbIDate.rezumat()
    except Exception:
        return {}


def _stareIncercare():
    p = _plugin()
    try:
        return p.stareIncercare() if p is not None else {}
    except Exception:
        return {}


def _dateEcran(config, incercare):
    """Data and files only; no widgets or native calls."""
    culoare, text, detalii = S.rezumatEcran(config)
    randuri = S.randuriSetari(config, rez=_rezumatIncercari(), incercare=incercare)
    return culoare, text, detalii, randuri


class HdsDvbISetup(Screen):
    """Internet channels (DVB-I): country, region, country lists, switch to internet, channels tried from home.
    Stitch sheet: dvbi-048/stitch/tv-dvbi-settings (window of 1400 px, rows of 64 px, explanation in amber)."""

    skin = """
        <screen name="HdsDvbISetup" resolution="1920,1080" position="center,center" size="1400,920" flags="wfNoBorder" backgroundColor="#0010162a" title="DVB-I: Configurare">
            <eLabel position="0,0" size="1400,1" backgroundColor="#00374ea1" zPosition="1" />
            <widget source="titlu" render="Label" position="48,30" size="1304,56" font="Regular;40" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" transparent="1" zPosition="1" />
            %(stari)s
            <widget source="detalii" render="Label" position="48,140" size="1304,64" font="Regular;22" valign="top" foregroundColor="#00aeb9cc" backgroundColor="#0010162a" transparent="1" zPosition="1" />
            <widget name="list" position="48,210" size="1304,512" itemHeight="64" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" backgroundColorSelected="#00374ea1" foregroundColorSelected="#00ffffff" transparent="1" scrollbarMode="showOnDemand" zPosition="2" />
            <widget source="rand" render="Label" position="48,734" size="1304,60" font="Regular;24" valign="top" foregroundColor="#00f1c40f" backgroundColor="#0010162a" transparent="1" zPosition="1" />
            <widget source="mesaj" render="Label" position="48,796" size="1304,36" font="Regular;22" valign="top" foregroundColor="#00c9d2e3" backgroundColor="#0010162a" transparent="1" zPosition="1" />
            <eLabel position="48,846" size="1304,1" backgroundColor="#001c2440" zPosition="1" />
            %(taste)s
        </screen>""" % {"stari": _stari(48, 92, 1304, 44, 32), "taste": _taste(862, (("red", 48, 200), ("green", 300, 230),
        ("yellow", 590, 290), ("blue", 940, 320)))}

    def __init__(self, session):
        Screen.__init__(self, session)
        self._config = _citeste_config()
        self._randuri = []
        self._mesajPana = 0
        self._inchis = False
        self._citireDate = None
        titlu = _('Canale de pe internet (DVB-I)')
        self.setTitle(titlu)
        self['titlu'] = StaticText(titlu)
        for k in CULORI_STARE:
            self['stare_' + k] = StaticText('')
        self['detalii'] = StaticText('')
        self['list'] = ListaRanduri()
        self['rand'] = StaticText('')
        self['mesaj'] = StaticText('')
        self['key_red'] = StaticText(_('Închide'))
        self['key_green'] = StaticText(_('Reîncarcă'))
        self['key_yellow'] = StaticText(_('Încearcă canalele'))
        self['key_blue'] = StaticText(_('Adaugă adresă'))
        self['tastatura'] = ActionMap(
            ['ColorActions', 'OkCancelActions', 'DirectionActions'],
            {
                'red':    self.inchide,
                'green':  self.reincarca,
                'yellow': self.incearca,
                'blue':   self.adauga_url,
                'ok':     self.ok,
                'cancel': self.inchide,
                'up':     self.sus,
                'down':   self.jos,
                'left':   self.stanga,
                'right':  self.dreapta,
            }, -1)
        self['list'].onSelectionChanged.append(self._randAles)
        self._ceas = eTimer()
        self._ceas.callback.append(self._citeste)
        # a country or region change reloads lists after 2 s of silence (repeated presses do not start a reload,
        # and the last choice is actually downloaded, even when a reload was already in progress)
        self._ceasReincarcare = eTimer()
        self._ceasReincarcare.callback.append(self._reincarcaAcum)
        # DRL0412A: explanation of the chosen row, on pages that change automatically when it does not fit (_showRow)
        self._randText = None
        self._randPagini = []
        self._randPagina = 0
        self._ceasRand = eTimer()
        self._ceasRand.callback.append(self._randPaginaUrmatoare)
        self.onLayoutFinish.append(self._porneste)
        self.onClose.append(self._laInchidere)
        self.onClose.append(self._ceasRand.stop)

    def _laInchidere(self):
        self._inchis = True
        self._ceas.stop()
        if self._citireDate is not None:
            self._citireDate.inchide()

    # ------------------------------------------------------------------ reading

    def _porneste(self):
        self._citeste()
        # registries were never queried (or the response is old): querying now, in the background
        try:
            from Components import HdsDvbIRegistru as R
            if R.deIntrebat(R.incarca()):
                S.intreabaRegistrele(la_gata=self._registreGata)
        except Exception as eroare:
            print('[HdsDvbI] registrele: %r' % (eroare,))

    def _registreGata(self, raspuns):
        if not self._inchis:
            self._citeste()

    def _citeste(self):
        if self._inchis:
            return
        self._ceas.stop()
        if self._citireDate is None:
            from Components.HdsDateFundal import Citire
            self._citireDate = Citire(_dateEcran, self._dateCitite)
        from copy import deepcopy
        self._citireDate.cere(deepcopy(self._config), dict(_stareIncercare()))

    def _dateCitite(self, date, eroare):
        if self._inchis:
            return
        if eroare is not None:
            print('[HdsDvbI] citirea ecranului: %s' % eroare)
            self._ceas.start(CITIRE_MS, True)
            return
        culoare, text, detalii, randuri = date
        for k in CULORI_STARE:
            self['stare_' + k].setText(text if k == culoare else '')
        self['detalii'].setText(detalii)
        self._puneRanduri(randuri)
        if self._mesajPana and self._mesajPana < time.time():
            self['mesaj'].setText('')
            self._mesajPana = 0
        self._ceas.start(CITIRE_MS, True)

    def _puneRanduri(self, noi):
        if [r[:3] + r[4:5] for r in noi] == [r[:3] + r[4:5] for r in self._randuri]:
            self._randuri = noi
            self._randAles()
            return
        ales = self._randAlesAcum()
        self._randuri = noi
        self['list'].setList([self['list'].intrare(r[0], r[4]) for r in noi])
        index = 0
        if ales is not None:
            for i, r in enumerate(noi):
                if r[1] == ales[1] and r[2] == ales[2]:
                    index = i
                    break
        self['list'].moveToIndex(index)
        self._randAles()

    def _randAlesAcum(self):
        index = self['list'].getSelectionIndex()
        if 0 <= index < len(self._randuri):
            return self._randuri[index]
        return None

    def _randAles(self):
        r = self._randAlesAcum()
        self._arataRandul(r[3] if r is not None else '')

    def _etichetaRand(self):
        """Label that draws the explanation (row source), from the skin here or from the theme; None without it."""
        sursa = self['rand']
        for r in getattr(self, 'renderer', None) or []:
            if getattr(r, 'source', None) is sursa and getattr(r, 'instance', None) is not None:
                return r.instance
        return None

    def _arataRandul(self, text):
        """DRL0412A: explanation of the chosen row stays in the row source label (two rows in skin); a longer one (trials row,
        with protected channels) was cut off at the bottom. Like the help in Setup (Screens/Setup.arataAjutorul): on pages measured
        with the label itself, which change automatically at RAND_PAGINA_MS. The same text (reading from CITIRE_MS puts it again)
        does not restart the pages from the beginning."""
        inst = self._etichetaRand()
        if inst is not None and text == self._randText:
            return
        # without label (before layout, other theme) the text is placed in full, as before, and measured at the next reading
        self._randText = text if inst is not None else None
        pagini = [text]
        if inst is not None and text:
            try:
                from Screens.Setup import imparteAjutorul
                from enigma import fontRenderClass
                inaltime = inst.size().height()
                rand = fontRenderClass.getInstance().getLineHeight(inst.getFont())
                # full rows only: the letter box (calculateSize) of the row cut off at the bottom might fit in the box
                if rand and 0 < rand <= inaltime:
                    inaltime = (inaltime // rand) * rand

                def incape(t):
                    inst.setText(t)
                    return inst.calculateSize().height() <= inaltime
                pagini = imparteAjutorul(text, incape) or [text]
            except Exception as eroare:
                print('[HdsDvbI] explicatia pe pagini: %r' % (eroare,))
                pagini = [text]
        self._randPagini = pagini
        self._randPagina = 0
        if inst is not None:
            inst.setText(pagini[0])
        self['rand'].setText(pagini[0])
        if len(pagini) > 1:
            self._ceasRand.start(RAND_PAGINA_MS, False)
        else:
            self._ceasRand.stop()

    def _randPaginaUrmatoare(self):
        if len(self._randPagini) > 1:
            self._randPagina = (self._randPagina + 1) % len(self._randPagini)
            self['rand'].setText(self._randPagini[self._randPagina])

    def _mesaj(self, text):
        self['mesaj'].setText(text)
        self._mesajPana = time.time() + 15

    # ------------------------------------------------------------------ keys

    def sus(self):
        self['list'].up()

    def jos(self):
        self['list'].down()

    def _salveaza(self, reincarca=False):
        _scrie_config(self._config)
        if reincarca:
            self._ceasReincarcare.start(2000, True)
        self._citeste()

    def _reincarcaAcum(self):
        if not S.reincarca():
            # a reload is already in progress (with the previous choice): ours starts after it
            self._ceasReincarcare.start(2000, True)

    def stanga(self):
        self._sageata(-1)

    def dreapta(self):
        self._sageata(+1)

    def _sageata(self, pas):
        r = self._randAlesAcum()
        if r is None:
            return
        if r[1] == S.R_TARA:
            S.seteazaTara(self._config, S.tariVecine(self._config, pas))
            self._salveaza(reincarca=True)
            self._mesaj(_('Țara aleasă: %s. Listele ei se descarcă acum.') % S.numeTara(self._config.get('tara', '')))
        elif r[1] == S.R_REGIUNE:
            S.seteazaRegiune(self._config, S.regiuneVecina(self._config, pas))
            self._salveaza(reincarca=True)
        elif r[1] in (S.R_REZERVA, getattr(S, 'R_IN_LISTA', None)):
            self.ok()

    def ok(self):
        r = self._randAlesAcum()
        if r is None:
            return
        actiune, valoare = r[1], r[2]
        if actiune == S.R_TARA:
            self.session.openWithCallback(self._taraAleasa, HdsDvbIAlegeTara, self._config.get('tara', ''), self._config)
        elif actiune == S.R_REGIUNE:
            self._sageata(+1)
        elif actiune == S.R_LISTA:
            if S.comutaListaTarii(self._config, valoare):
                self._salveaza(reincarca=True)
        elif actiune == S.R_REZERVA:
            S.comutaRezerva(self._config)
            self._salveaza()
        elif actiune == getattr(S, 'R_TOATE', None):
            # TODO 1883: lists from all countries started / stopped; bouquet is rebuilt
            S.comutaToateTarile(self._config)
            self._salveaza(reincarca=True)
        elif actiune == S.R_PUBLIC:
            S.comutaPublice(self._config)
            self._salveaza(reincarca=True)
        elif actiune == S.R_RTL:
            S.comutaRtlItalia(self._config)
            self._salveaza(reincarca=True)
        elif actiune == S.R_MEDIASET:
            S.comutaMediasetLocale(self._config)
            self._salveaza(reincarca=True)
        elif actiune == getattr(S, 'R_PROBA', None):
            # DVI2: registry test lists, from all countries, started / stopped; bouquet is rebuilt
            S.comutaProba(self._config)
            self._salveaza(reincarca=True)
        elif actiune == getattr(S, 'R_IN_LISTA', None):
            # DVB-I list put back in channel list or removed, on the spot (row shows new status)
            S.comutaInLista()
            self._citeste()
        elif actiune == S.R_INCERCARI:
            self.incearca()
        elif actiune == S.R_AVANSAT:
            self.session.openWithCallback(self._dupaAvansat, HdsDvbIAvansat)
        elif actiune == S.R_INCHIDE:
            self.inchide()

    def _taraAleasa(self, tara=None):
        if tara is None:
            return
        S.seteazaTara(self._config, tara)
        self._salveaza(reincarca=True)
        if tara:
            self._mesaj(_('Țara aleasă: %s. Listele ei se descarcă acum.') % S.numeTara(tara))

    def _dupaAvansat(self, *rezultat):
        self._config = _citeste_config()
        self._citeste()

    def incearca(self):
        p = _plugin()
        if p is not None and p.incearca_acum(forteaza=True):
            self._mesaj(_('Canalele se încearcă acum din casă, unul câte unul.'))
        else:
            self._mesaj(_('Canalele se încearcă deja.'))
        self._citeste()

    def adauga_url(self):
        self.session.openWithCallback(self._url_introdus, HdsDvbIAdaugaURL)

    def _url_introdus(self, url=None):
        if url:
            reusit, mesaj = S.adaugaUrl(self._config, url)
            if reusit:
                self._salveaza(reincarca=True)
                self._mesaj(_('Adresa a fost adăugată.'))
            else:
                self._mesaj(mesaj)

    def reincarca(self):
        """Reload now, same as DVB-I Reload Now and as in the web page (Components/HdsDvbISetari.py); file is written
        first, so that the checked lists are also downloaded."""
        try:
            _scrie_config(self._config)
            if S.reincarca():
                self._mesaj(_('Se reîncarcă listele DVB-I...'))
            else:
                self._mesaj(_('O reîncărcare e deja în curs.'))
        except Exception as e:
            self._mesaj(_('Eroare: %s') % e)
        self._citeste()

    def inchide(self):
        _scrie_config(self._config)
        if self._ceasReincarcare.isActive():
            # the choice made just before exit is downloaded anyway
            self._ceasReincarcare.stop()
            S.reincarca()
        self.close()


# ---------------------------------------------------------------- country list
class HdsDvbIAlegeTara(Screen):
    """Countries that have DVB-I lists in registries (Stitch sheet tv-dvbi-country): "Germany · lists: 26", last row
    "No country". When the cached response is missing, registries are queried now; if none respond, the screen says
    what was queried and what each responded."""

    skin = """
        <screen name="HdsDvbIAlegeTara" resolution="1920,1080" position="center,center" size="760,840" flags="wfNoBorder" backgroundColor="#0010162a" title="Alege țara">
            <eLabel position="0,0" size="760,1" backgroundColor="#00374ea1" zPosition="1" />
            <widget source="titlu" render="Label" position="42,26" size="676,50" font="Regular;36" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" transparent="1" zPosition="1" />
            <widget source="nota" render="Label" position="42,80" size="676,64" font="Regular;22" valign="top" foregroundColor="#00aeb9cc" backgroundColor="#0010162a" transparent="1" zPosition="1" />
            <widget name="list" position="42,150" size="676,560" itemHeight="56" font="Regular;28" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" backgroundColorSelected="#00374ea1" foregroundColorSelected="#00ffffff" transparent="1" scrollbarMode="showOnDemand" textOffset="16,11" zPosition="2" />
            <eLabel position="42,738" size="676,1" backgroundColor="#001c2440" zPosition="1" />
            %(taste)s
        </screen>""" % {"taste": _taste(764, (("red", 42, 220), ("green", 330, 300)))}

    def __init__(self, session, tara='', config=None):
        Screen.__init__(self, session)
        self._tara = tara or ''
        # REP0112A (G6): current DVB-I settings; with public lists on No, the countries and numbers are those of the used lists
        self._config_dvbi = config
        self._coduri = []
        self._inchis = False
        self.setTitle(_('Alege țara'))
        self['titlu'] = StaticText(_('Alege țara'))
        self['nota'] = StaticText('')
        self['list'] = MenuList([])
        self['key_red'] = StaticText(_('Înapoi'))
        self['key_green'] = StaticText(_('Alege'))
        self['tastatura'] = ActionMap(['ColorActions', 'OkCancelActions', 'DirectionActions'], {
            'ok': self.alege, 'green': self.alege, 'red': self.inapoi, 'cancel': self.inapoi,
            'up': lambda: self['list'].up(), 'down': lambda: self['list'].down(),
        }, -1)
        # while registries are being queried (from here or from the settings screen), the list fills up when the response comes
        self._ceas = eTimer()
        self._ceas.callback.append(self._asteapta)
        self.onLayoutFinish.append(self._umple)
        self.onClose.append(self._laInchidere)

    def _laInchidere(self):
        self._inchis = True
        self._ceas.stop()

    def _asteapta(self):
        if S.stareRegistre()['in_curs']:
            self._ceas.start(1000, True)
        else:
            self._umple(intreaba=False)

    def _umple(self, intreaba=True):
        from Components import HdsDvbIRegistru as R
        registru = R.incarca()
        tari = S.tariOrdonate(registru, self._config_dvbi)
        if tari:
            self['nota'].setText(_('Țările care au liste DVB-I în registre. Listele lor se iau singure.'))
        elif S.stareRegistre()['in_curs'] or (intreaba and S.intreabaRegistrele(la_gata=self._raspuns)):
            self['nota'].setText(_('Se întreabă registrele DVB-I...'))
            self._ceas.start(1000, True)
        randuri, self._coduri = [], []
        for cod, nume, n, reale in tari:
            if reale:
                randuri.append('%s · %s %d' % (nume, _('liste:'), reale))
            else:
                randuri.append('%s · %s' % (nume, _('numai liste de probă')))
            self._coduri.append(cod)
        randuri.append(_('Nicio țară (numai adresele puse de mână)'))
        self._coduri.append('')
        self['list'].setList(randuri)
        # without a chosen country the cursor stays on the first country (not on "No country", at the end of the list)
        if self._tara and self._tara in self._coduri:
            self['list'].moveToIndex(self._coduri.index(self._tara))

    def _raspuns(self, raspuns):
        if self._inchis:
            return
        if raspuns and raspuns.get('liste'):
            self._umple()
            return
        # no registry responded with lists: what was queried and what each responded
        self['nota'].setText(S.textFaraRegistre(raspuns))

    def alege(self):
        i = self['list'].getSelectionIndex()
        if 0 <= i < len(self._coduri):
            self.close(self._coduri[i])

    def inapoi(self):
        self.close(None)


# ---------------------------------------------------------------- advanced: predefined lists and manual addresses
class HdsDvbIAvansat(Screen):
    """Predefined lists, manually entered addresses and DVB-I startup (what was previously the settings screen)."""

    skin = """
        <screen name="HdsDvbIAvansat" resolution="1920,1080" position="center,center" size="1400,840" flags="wfNoBorder" backgroundColor="#0010162a" title="DVB-I: avansat">
            <eLabel position="0,0" size="1400,1" backgroundColor="#00374ea1" zPosition="1" />
            <widget source="titlu" render="Label" position="48,30" size="1304,56" font="Regular;40" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" transparent="1" zPosition="1" />
            <widget source="stare" render="Label" position="48,92" size="1304,40" font="Regular;26" valign="center" foregroundColor="#00aeb9cc" backgroundColor="#0010162a" transparent="1" zPosition="1" />
            <widget name="lista" position="48,146" size="1304,576" itemHeight="64" font="Regular;28" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" backgroundColorSelected="#00374ea1" foregroundColorSelected="#00ffffff" transparent="1" scrollbarMode="showOnDemand" textOffset="20,15" zPosition="2" />
            <eLabel position="48,746" size="1304,1" backgroundColor="#001c2440" zPosition="1" />
            %(taste)s
        </screen>""" % {"taste": _taste(772, (("red", 48, 200), ("green", 300, 230), ("yellow", 590, 290), ("blue", 940, 320)))}

    def __init__(self, session):
        Screen.__init__(self, session)
        self._config = _citeste_config()
        self._construieste_lista()
        self.setTitle(_('Adrese puse de mână și liste predefinite'))
        self['titlu'] = StaticText(_('Adrese puse de mână și liste predefinite'))
        self['stare'] = StaticText(S.textStare(self._config))
        self['lista'] = ListaRanduri()
        self['lista'].setList(self._randuri())
        # DVK (15.11.2026, L4088): for a custom address that does not respond, the whole phrase stays in the status label
        self['lista'].onSelectionChanged.append(self._stareAleasa)
        self['key_red'] = StaticText(_('Înapoi'))
        self['key_green'] = StaticText(_('Reîncarcă'))
        self['key_yellow'] = StaticText(_('Pornit/Oprit'))
        self['key_blue'] = StaticText(_('Adaugă adresă'))
        self['tastatura'] = ActionMap(
            ['ColorActions', 'OkCancelActions', 'DirectionActions'],
            {
                'red':    self.inchide,
                'green':  self.reincarca,
                'yellow': self.toggle_activ,
                'blue':   self.adauga_url,
                'ok':     self.toggle_selectat,
                'cancel': self.inchide,
                'up':     lambda: self['lista'].up(),
                'down':   lambda: self['lista'].down(),
            }, -1)

    def _construieste_lista(self):
        """Builds the list of displayed entries: predefined + custom URLs."""
        self._intrari = []
        predefinite_active = set(self._config.get('predefinite', []))

        self._intrari.append((_('--- Liste predefinite ---'), None))
        for cheie, descriere, _adresa, _tara in S.listePredefinite():
            self._intrari.append((descriere, ('predefinit', cheie), cheie in predefinite_active))

        self._intrari.append((_('--- Adrese proprii ---'), None))
        # DVK (15.11.2026): address that does not respond has the sign in front (long address scrolls, sign remains visible)
        nu = S.stariAdrese(self._config.get('url_uri', []))
        # kept for the status label: moving the cursor no longer requests anything
        self._nu = nu
        for i, url in enumerate(self._config.get('url_uri', [])):
            # full address: a row that does not fit scrolls (lib/gui/elabel.h)
            semn = '(%s) ' % _(S.TEXT_SEMN_NU_RASPUNDE) if url in nu else ''
            self._intrari.append(('  ' + semn + url, ('url', i)))

    def _randuri(self):
        """Drawn rows: predefined ones have their box, checked or not"""
        lista = self['lista']
        return [lista.intrare(r[0], r[2] if len(r) > 2 else None, 1160) for r in self._intrari]

    def _reactualizeaza(self):
        """Rebuilds the list and updates the status."""
        self._construieste_lista()
        self['lista'].setList(self._randuri())
        self['stare'].setText(self._textStare())
        _scrie_config(self._config)

    def _textStare(self):
        """Full phrase (from when it does not respond, next attempt) for the chosen custom address, from the status kept when
        building the list; otherwise the usual row."""
        index = self['lista'].getSelectionIndex() if 'lista' in self else -1
        rand = self._intrari[index] if 0 <= index < len(self._intrari) else None
        if rand and rand[1] and rand[1][0] == 'url':
            adrese = self._config.get('url_uri', [])
            i = rand[1][1]
            if 0 <= i < len(adrese) and self._nu.get(adrese[i]):
                return self._nu[adrese[i]]
        return S.textStare(self._config)

    def _stareAleasa(self):
        self['stare'].setText(self._textStare())

    def toggle_selectat(self):
        """OK on a predefined entry activates/deactivates it."""
        index = self['lista'].getSelectionIndex()
        selectat = self._intrari[index] if 0 <= index < len(self._intrari) else None
        if not selectat or not selectat[1]:
            return
        tip, valoare = selectat[1]
        if tip == 'predefinit':
            if S.comutaPredefinita(self._config, valoare):
                self._reactualizeaza()
        elif tip == 'url':
            # OK on a custom address deletes it, after a question with No pre-selected (like web page /dvb-i)
            from Screens.MessageBox import MessageBox
            self.session.openWithCallback(lambda da, i=valoare: self._stergeUrl(i, da), MessageBox,
                _('Ștergi adresa din listele DVB-I?') + '\n' + selectat[0].strip(), MessageBox.TYPE_YESNO, default=False)

    def _stergeUrl(self, index, da):
        if da and S.stergeUrl(self._config, index) is not None:
            self._reactualizeaza()

    def toggle_activ(self):
        S.comutaActiv(self._config)
        self._reactualizeaza()

    def adauga_url(self):
        self.session.openWithCallback(self._url_introdus, HdsDvbIAdaugaURL)

    def _url_introdus(self, url=None):
        if url and S.adaugaUrl(self._config, url)[0]:
            self._reactualizeaza()

    def reincarca(self):
        try:
            _scrie_config(self._config)
            S.reincarca()
            self['stare'].setText(_('Se reîncarcă... Canalele apar în câteva secunde în buchetul Canale de pe '
                'internet (DVB-I).'))
        except Exception as e:
            self['stare'].setText(_('Eroare: %s') % e)

    def inchide(self):
        _scrie_config(self._config)
        self.close()


# ---------------------------------------------------------------- channel blocked for the user's country
class HdsDvbIOprit(Screen):
    """Message for a DVB-I channel blocked for the user's country (television response measured from home: 403/451/401),
    with Green to VPN setting (Screens/HdsVpn.py). Stitch sheet: tv-dvbi-blocked. After exiting the VPN setting,
    blocked channels are tried again automatically (DVB-I plugin sees the VPN change); close(True) when VPN was opened."""

    skin = """
        <screen name="HdsDvbIOprit" resolution="1920,1080" position="center,center" size="1000,440" flags="wfNoBorder" backgroundColor="#0010162a" title="DVB-I">
            <eLabel position="0,0" size="1000,6" backgroundColor="#00f1c40f" zPosition="1" />
            <widget source="titlu" render="Label" position="48,40" size="904,52" font="Regular;36" valign="center" foregroundColor="#00f1c40f" backgroundColor="#0010162a" transparent="1" zPosition="1" />
            <widget source="text" render="Label" position="48,112" size="904,200" font="Regular;26" valign="top" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" transparent="1" zPosition="1" />
            <eLabel position="48,336" size="904,1" backgroundColor="#001c2440" zPosition="1" />
            %(taste)s
        </screen>""" % {"taste": _taste(364, (("green", 48, 260), ("red", 360, 260)))}

    def __init__(self, session, text, titlu=None, cu_vpn=True):
        Screen.__init__(self, session)
        self._cu_vpn = cu_vpn
        self.setTitle(titlu or _('Canalul e oprit pentru țara ta'))
        self['titlu'] = StaticText(titlu or _('Canalul e oprit pentru țara ta'))
        self['text'] = StaticText(text)
        self['key_green'] = StaticText(_('Setări VPN') if cu_vpn else '')
        self['key_red'] = StaticText(_('Închide'))
        self['tastatura'] = ActionMap(['ColorActions', 'OkCancelActions'], {
            'green': self.vpn, 'ok': self.vpn if cu_vpn else self.inchide, 'red': self.inchide, 'cancel': self.inchide,
        }, -1)

    def vpn(self):
        if not self._cu_vpn:
            return
        try:
            from Components.SystemInfo import SystemInfo
            if SystemInfo.get('HdsVpn'):
                from Screens.HdsVpn import HdsVpn
                self.session.openWithCallback(self._dupaVpn, HdsVpn)
                return
        except Exception as eroare:
            print('[HdsDvbI] setarea VPN: %r' % (eroare,))
        self['text'].setText(_('Programele VPN nu sunt în această imagine. Setarea VPN e în Meniu > Setări > Rețea și internet > VPN.'))

    def _dupaVpn(self, *rezultat):
        self.close(True)

    def inchide(self):
        self.close(False)


# ---------------------------------------------------------------- dialog adauga URL
class HdsDvbIAdaugaURL(Screen):
    """Simple dialog for entering a DVB-I URL."""

    skin = """
        <screen name="HdsDvbIAdaugaURL" resolution="1920,1080" position="center,center" size="900,280" flags="wfNoBorder" backgroundColor="#0010162a" title="Adaugă adresă">
            <eLabel position="0,0" size="900,1" backgroundColor="#00374ea1" zPosition="1" />
            <widget name="eticheta" position="40,24"  size="820,36" font="Regular;24" halign="left" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" transparent="1" />
            <widget name="input"    position="40,70"  size="820,56" font="Regular;26" halign="left" foregroundColor="#00ffffff" backgroundColor="#00374ea1" />
            <widget name="eroare"   position="40,136" size="820,36" font="Regular;22" foregroundColor="#00ff6b5e" halign="left" backgroundColor="#0010162a" transparent="1" />
            <eLabel position="40,212" size="28,16" backgroundColor="#004fd18b" zPosition="2" />
            <widget name="buton_verde"  position="80,200"  size="300,40" font="Regular;24" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" transparent="1" />
            <eLabel position="420,212" size="28,16" backgroundColor="#00ff6b5e" zPosition="2" />
            <widget name="buton_rosu"   position="460,200" size="300,40" font="Regular;24" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" transparent="1" />
        </screen>"""

    # Opened with openWithCallback (settings screen): address leaves via close(url), None on cancel. Previously,
    # __init__ also requested a callback that openWithCallback does not give, so Blue (Add URL) crashed with
    # TypeError. HDSatelit: previously, 'input' was a simple Label, and
    # self._url was NEVER modified from anywhere -- there was no key listener, no virtual
    # keyboard, nothing; Save always gave "Invalid URL" because self._url remained "". Repaired
    # with virtual keyboard already existing in the image (Screens/VirtualKeyBoard.py, used
    # everywhere where there is no native text input widget) -- standard pattern Dreambox, no new code.

    def __init__(self, session):
        Screen.__init__(self, session)
        self._url      = ''

        # 0.6.2: "address", like web page and the rest of the DVB-I screen (previously "URL"); texts were already translated
        self['eticheta']    = Label(_('Adresă nouă (http:// sau https://)'))
        self['input']       = Label(self._url or _('(apasă OK sau Verde ca să scrii adresa)'))
        self['eroare']      = Label('')
        self['buton_verde'] = Button(_('Scrie adresa'))
        self['buton_rosu']  = Button(_('Anulează'))

        self['tastatura'] = ActionMap(
            ['ColorActions', 'OkCancelActions'],
            {
                'green':  self._deschideTastatura,
                'ok':     self._deschideTastatura,
                'red':    self._anuleaza,
                'cancel': self._anuleaza,
            }, -1)
        self.setTitle(_('Adaugă adresă'))
        self.onFirstExecBegin.append(self._deschideTastatura)

    def _deschideTastatura(self):
        from Screens.VirtualKeyBoard import VirtualKeyBoard
        self.session.openWithCallback(self._dupaTastatura, VirtualKeyBoard,
            title=_('Adresă nouă (http:// sau https://)'), text=self._url)

    def _dupaTastatura(self, text=None):
        if text is None:
            if not self._url:
                self.close(None)
            return
        self._url = text.strip()
        self['input'].setText(self._url or _('(apasă OK sau Verde ca să scrii adresa)'))
        self['eroare'].setText('')
        if self._url:
            self._salveaza()

    def _salveaza(self):
        url = self._url.strip()
        if not S.urlBun(url):
            self['eroare'].setText(_('Adresa trebuie să înceapă cu http:// sau https://.'))
            return
        self.close(url)

    def _anuleaza(self):
        self.close(None)
