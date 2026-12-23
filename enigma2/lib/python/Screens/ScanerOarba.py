# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""ScanerOarba.py: 'Blind scan on satellite' screen (Scan > Satelit).

Written from scratch.

The tuner chip searches for transponders across the entire band by itself, without pre-known frequencies (our
hds-blindscan program). The screen has two sides: settings (satellite, band, polarizations, minimum rate; satellite defaults
to the one the antenna is currently on, and from 0.7.7 you choose via Left/Right among those reachable without moving the
antenna: the DiSEqC switch / toneburst is sent by the program; for a motorized antenna and satellites it can rotate
to, the antenna rotates first) and searching (progress and list: each
known transponder of the satellite with 'found' / 'searching', new ones with 'new'), then 'Scan channels' = a
regular ServiceScan on known and new ones.

All work is in Components/HdsCautareOarba.py: a single search on the receiver, the same one the /blind web page sees
and starts; the screen just displays it. EXIT during the search stops it cleanly (after the current band segment).

The list no longer mixes what the search found with what was
in the satellite list. While searching: only carriers found so far, the newest at the top (frequency, polarization,
rate, system), and the Duration box is the timer (time elapsed, time remaining for the step). At the end, in sections
with counters: New (each „kept” from factory; Blue discards it or puts it back), Already in list, Failed to tune (after
„Scan channels”), From list, not found, and separately those actually loaded into the channel list.
OK or Green: „Scan channels” with the kept ones, one key.
"""
from __future__ import absolute_import, unicode_literals

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Sources.List import List
from Components.Sources.StaticText import StaticText
from Components import HdsCautareOarba as O
from Components import HdsSatbaseContributii as SB
from Components.HdsCursorLista import pune_randurile

RAND_CAUTA = '_cauta'
RAND_SATBASE = 'satbase'
RAND_CONTRIBUTII = '_contributii'
RAND_NAVIGATOR = '_navigator'
# 0.8.0 (AMR4): report section headers and those from the not-found satellite list (custom keys, so HdsCursorLista
# keeps the cursor on the same row when the list is rebuilt)
RAND_SECTIUNE = '_sectiune_'
RAND_LISTA = '_lista_'
RAND_INCARCAT = '_incarcat_'
# 0.7.7 (M30): for motorized antenna, the "Satelit" row has dozens of satellites; from so many choices, OK opens their list
PRAG_LISTA_SATELITI = 8
# DSG2: search boxes, in the order from the skin (HdsCautareOarba.boxes)
CASETE = ('transp', 'progres', 'durata')


def _vede(eticheta, da):
    """Show or hide a label (DSG2 boxes)."""
    f = getattr(eticheta, 'show' if da else 'hide', None)
    if f is not None:
        f()


def _nume_valoare(lista, cod):
    for c, n in lista:
        if c == cod:
            return n
    return str(cod)


class ScanerOarba(Screen):
    """Window: <screen name="ScanerOarba"> from the HDSatelit skin; on another skin, skin_rezerva from
    Screens/ScanerCablu.py, with the same dimensions as the satellite scanner."""

    COTE = {'lista_h': 564, 'rand': 47, 'eticheta': 440, 'linie_y': 680, 'preview_y': 692, 'preview_h': 160,
            'stare_y': 856, 'stare_h': 64}

    def __init__(self, session, *_argumente):
        Screen.__init__(self, session)
        from Screens.ScanerCablu import skin_rezerva, culoare_valoare
        self.skin = skin_rezerva('ScanerOarba', self.COTE)
        self._culoare_valorii = culoare_valoare()
        self._c = O.cautare()
        try:
            self._antena = O.antena(session)
        except Exception as e:
            print('[ScanerOarba] antena: %s' % e)
            self._antena = {'motiv': _('Nu pot citi setările tunerului de satelit.'), 'osc': None, 'nume': '',
                            'motor': False, 'sateliti': [], 'pozitie': None, 'slot': None}
        self._doua_benzi = O.are_doua_benzi(self._antena.get('osc'))
        self._config = dict(O.ULTIMELE)
        # 0.7.7 (WLD, Wlad forum 948 #2359): satellite chosen in the "Satelit" row (None = the one the antenna is on,
        # of the active channel); does not enter RECENT: each opening starts from the active channel
        self._pozitie = None
        # list side: when search is running (started from here or from web) or when I started it from this screen
        self._urmareste = self._c.in_curs()
        self._mesaj = ''
        # 0.8.0 (AMR4): new rows of the displayed report (key -> row, for Blue and its label); report shown once (cursor
        # placed on the first new one); "Scan channels" started from here (second OK does not restart it)
        self._noi = {}
        self._raport_aratat = False
        self._scanat = False

        self['lista'] = List([], enableWrapAround=True)
        self['preview'] = Label('')
        self['stare'] = Label('')
        self['key_red'] = StaticText('')
        self['key_green'] = StaticText('')
        self['key_yellow'] = StaticText('')
        self['key_blue'] = StaticText('')
        # DSG2: search boxes (HDSatelit skin: DSG2 block from ScanerOarba screen); on another skin it remains preview
        for k in CASETE:
            for parte in ('box', 'lin', 'cap', 'num', 'sub'):
                self['oarba_%s_%s' % (parte, k)] = Label('')
                _vede(self['oarba_%s_%s' % (parte, k)], False)
        self['oarba_loc'] = Label('')
        self['tastatura'] = ActionMap(['ColorActions', 'OkCancelActions', 'DirectionActions'], {
            'red': self.inapoi, 'cancel': self.inapoi, 'green': self.verde, 'yellow': self.galben, 'ok': self.ok,
            'blue': self.albastru,
            'up': self._sus, 'down': self._jos, 'left': lambda: self._cicleaza(-1), 'right': lambda: self._cicleaza(1),
            'upRepeated': self._sus, 'downRepeated': self._jos,
        }, -1)
        self._c.adauga_ascultator(self._schimbare)
        # 0.8.0 (AMR4): timer runs second by second, even when the program writes nothing
        adauga_ceas = getattr(self._c, 'adauga_ascultator_ceas', None)
        if adauga_ceas is not None:
            adauga_ceas(self._la_ceas)
        # 0.7.7 (BSC): on Vu+ Solo SE, bringing the Vu+ program to the first search: the step with elapsed time and failure, here
        self._i = O.instalare_vuplus()
        self._i.adauga_ascultator(self._la_instalare)
        self.onClose.append(self._la_inchidere)
        self.setTitle(_('Căutare oarbă pe satelit'))
        self._arata()
        # boxes are known only after the skin is loaded (hdsAreCasete)
        if hasattr(self, 'onLayoutFinish'):
            self.onLayoutFinish.append(self._arata)
        # 0.8.0 (AMR4): after „Scan channels” the screen is shown again: those failed to tune move to their section
        if hasattr(self, 'onShown'):
            self.onShown.append(self._la_aratare)

    # ---------------------------------------------------------------- what is shown
    def _fata_lista(self):
        return self._urmareste or self._c.in_curs()

    def _arata(self):
        if self._fata_lista():
            self._arata_cautarea()
        else:
            self._arata_alegerile()

    def _campuri(self):
        rez = [('pozitie', _('Satelit'), None)]
        if self._doua_benzi:
            rez.append(('banda', _('Banda'), O.alegeri_traduse('banda')))
        # BSC0512A: on a circular satellite (C band on 3,0E) the row says left/right, with the same values
        rez += [('polarizari', _('Polarizările'), O.alegeri_polarizari(self._antena)),
                ('frecventa_min', _('Frecvență de la (MHz)'), None),
                ('frecventa_max', _('Frecvență până la (MHz)'), None),
                ('manual', _('Intervale manuale'), O.alegeri_traduse('manual')),
                ('intervale', _('Frecvențe start-stop (MHz)'), None),
                ('curata', _('Căutare oarbă curată, fără catalog'), O.alegeri_traduse('curata')),
                ('trepte', _('Treptele căutării'), O.alegeri_traduse('trepte')),
                ('rata_min', _('Rata minimă'), O.alegeri_traduse('rata_min')),
                ('rata_max', _('Rata până la (kS/s)'), None),
                ('golire', _('Golire înainte de căutare'), O.alegeri_traduse('golire'))]
        return rez

    def _text_satelit(self):
        return O.text_satelit(self._antena)

    def _arata_alegerile(self):
        randuri = []
        for cheie, eticheta, lista in self._campuri():
            valoare = (self._text_satelit() if cheie == 'pozitie' else
                       self._config.get(cheie) or _('Oricare') if cheie in O.LIMITE else
                       self._config.get('intervale', '') if cheie == 'intervale' else
                       _nume_valoare(lista, self._config.get(cheie)))
            randuri.append((eticheta, cheie, valoare, self._culoare_valorii))
        randuri.append((_(SB.TEXT_BIFA), RAND_SATBASE, _('Da') if SB.trimite_pornit() else _('Nu'), self._culoare_valorii))
        randuri.append((_(SB.TEXT_CONTRIBUTII), RAND_CONTRIBUTII, '', self._culoare_valorii))
        randuri.append((_(SB.TEXT_NAVIGATOR), RAND_NAVIGATOR, '', self._culoare_valorii))
        randuri.append((_('Caută acum'), RAND_CAUTA, '', self._culoare_valorii))
        pune_randurile(self['lista'], randuri)
        self.hdsArataCasetele(None)
        self['preview'].setText(self._preview())
        self['stare'].setText(self._text_alegeri())
        self['key_red'].setText(_('Înapoi'))
        self['key_green'].setText(_('Caută acum') if not self._antena.get('motiv') else '')
        self['key_yellow'].setText(_('Schimbă'))
        self['key_blue'].setText(_('Plaje și filtre'))

    def _text_alegeri(self):
        """Status row below settings: bringing the Vu+ program (step or failure), refusal of the last start, or help."""
        if self._i.in_curs():
            return self._i.text()
        try:
            rand = self._rand()
        except Exception:
            rand = None           # list not yet created
        if rand and rand[1] in (RAND_SATBASE, RAND_CONTRIBUTII):
            # 0.7.8 (SBT): what leaves and the row about the name, on the same screen with the checkmark; seen = tester id can leave
            return '%s %s' % (_(SB.TEXT_EXPLICATIE), _(SB.TEXT_NUME))
        return self._mesaj or self._i.text() or _('Sus/Jos alege rândul, Stânga/Dreapta sau OK schimbă, Verde '
                                                  'pornește, EXIT oprește.')

    def _la_instalare(self, _i):
        try:
            if not self._fata_lista():
                self['stare'].setText(self._text_alegeri())
        except Exception as e:
            print('[ScanerOarba] starea instalarii: %s' % e)

    def _preview(self):
        return O.text_previzualizare(self._antena, self._config)

    @staticmethod
    def _cu_sistem(sistem, text):
        """Measured system, or the one saved after NIT scan, followed by carrier status."""
        return ', '.join(x for x in (sistem, text) if x)

    def _randuri_raport(self, c):
        """0.8.0 (AMR4): rows at the end, by sections (HdsCautareOarba.sections): header of each with the counter (New and
        Already in list always, others only when they have something), then its carriers."""
        rez = []
        sect = c.sectiuni_acum()
        self._noi = dict((r['cheie'], r) for r in dict(sect).get('noi', []))
        for cheie, lista in sect:
            if not lista and cheie not in ('noi', 'in_lista', 'incarcate'):
                continue
            rez.append((O.titlu_sectiune(cheie, len(lista), c.faza == O.OPRIT), RAND_SECTIUNE + cheie, '',
                        self._culoare_valorii))
            for r in lista:
                if cheie == 'negasite':
                    rez.append((O.text_tp(r['tp']), RAND_LISTA + r['cheie'], O.text_stare(r['stare']),
                                self._culoare_valorii))
                elif r.get('alege'):
                    rez.append((O.text_tp(r['tp']), r['cheie'],
                                self._cu_sistem(r['sistem'], O.text_pastrat(r['pastrat'])), self._culoare_valorii))
                else:
                    rez.append((O.text_tp(r['tp']),
                                RAND_INCARCAT + r['cheie'] if cheie == 'incarcate' else r['cheie'],
                                r['sistem'], self._culoare_valorii))
        return rez

    def _index(self):
        f = getattr(self['lista'], 'getIndex', None)
        try:
            return f() if f is not None else None
        except Exception:
            return None

    def _arata_cautarea(self):
        c = self._c
        if c.gata_sau_oprita():
            randuri = self._randuri_raport(c)
            pune_randurile(self['lista'], randuri)
            if not self._raport_aratat:
                # first report display: cursor on the first new carrier (Blue is visible from the beginning)
                self._raport_aratat = True
                prima = [i for i, r in enumerate(randuri) if r[1] in self._noi]
                self['lista'].setIndex(prima[0] if prima else 0)
        else:
            # 0.8.0 (AMR4): while search is running, only what it has found so far, the newest at the top (short text: in German
            # or Hungarian the long row does not fit)
            self._noi = {}
            self._raport_aratat = False
            # a new search (and one started from the web page): the first OK in its report starts the scan again
            self._scanat = False
            randuri = [(O.text_tp(r['tp']), r['cheie'], self._cu_sistem(r['sistem'], O.text_gasita(r['stare'])),
                        self._culoare_valorii) for r in c.gasite_acum()]
            if not randuri and c.in_curs():
                randuri = [(_('Se caută...'), '', '', self._culoare_valorii)]
            # top cursor stays at the top, on the newest (otherwise pune_randurile keeps it on the same carrier and the window slides
            # towards the old ones); if the user moved down in the list, it stays where it was
            sus = self._index() in (0, None)
            pune_randurile(self['lista'], randuri)
            if sus and randuri:
                self['lista'].setIndex(0)
        self._arata_starea()
        if c.in_curs():
            self['key_red'].setText(_('Oprește') if c.faza != O.OPRESTE else '')
            self['key_green'].setText('')
            self['key_yellow'].setText('')
        else:
            self['key_red'].setText(_('Înapoi'))
            self['key_green'].setText(_('Scanează canalele') if c.stare()['poate_scana'] else '')
            self['key_yellow'].setText(_('Caută din nou'))
        self._eticheta_albastra()

    def _arata_starea(self):
        """Boxes (with timer), satellite row and status row; called even second by second."""
        c = self._c
        satelit = c.nume_satelit or self._text_satelit()
        if c.satelit_schimbat:
            loc = _('Transponderele găsite arată că antena stă pe %s.') % satelit
        else:
            loc = _('Satelit: %s') % satelit
        # with boxes, the satellite row stays below them (oarba_loc), and preview remains empty; otherwise, as before
        self['preview'].setText('' if self.hdsArataCasetele(c.stare(), loc) else loc)
        self['stare'].setText(c.text_stare())

    def _rand_ales(self):
        """0.8.0 (AMR4): report row below the cursor when it is a new carrier (can be left aside), otherwise None.
        From the new rows of the displayed report (_new), without recalculating at each Up/Down."""
        if not self._fata_lista() or not self._c.gata_sau_oprita():
            return None
        rand = self._rand()
        cheie = rand[1] if rand and len(rand) > 1 else None
        return self._noi.get(cheie) if cheie else None

    def _eticheta_albastra(self):
        if not self._fata_lista():
            self['key_blue'].setText(_('Plaje și filtre'))
            return
        r = self._rand_ales()
        self['key_blue'].setText('' if r is None else (_('Nu păstra') if r['pastrat'] else _('Păstrează')))

    def _la_ceas(self, _c):
        try:
            if self._fata_lista() and self._c.in_curs():
                self._arata_starea()
        except Exception as e:
            print('[ScanerOarba] cronometrul: %s' % e)

    def _la_aratare(self):
        try:
            if self._fata_lista():
                self._arata_cautarea()
        except Exception as e:
            print('[ScanerOarba] aratarea din nou: %s' % e)

    def hdsAreCasete(self):
        """True when the skin has the boxes (DSG2 block from ScanerOarba screen of HDSatelit skin)."""
        return bool(getattr(self['oarba_num_transp'], 'skinAttributes', None))

    def hdsArataCasetele(self, st, loc=''):
        """DSG2: search boxes from HdsCautareOarba.boxes(st); st None (settings side) or no boxes in skin: hides them.
        In Pro theme the box background is visible, in Classic the thin top line. True when it showed them."""
        lista = O.casete(st) if st is not None and self.hdsAreCasete() else []
        pro = False
        if lista:
            try:
                from Components import HdsTemaTv
                pro = HdsTemaTv.activa() == 'pro'
            except Exception:
                pro = False
        texte = dict((k, (num, cap, sub)) for k, num, cap, sub in lista)
        for k in CASETE:
            t = texte.get(k)
            for parte, text in zip(('num', 'cap', 'sub'), t or ('', '', '')):
                self['oarba_%s_%s' % (parte, k)].setText(text)
            for parte in ('num', 'cap', 'sub'):
                _vede(self['oarba_%s_%s' % (parte, k)], t)
            _vede(self['oarba_box_%s' % k], t and pro)
            _vede(self['oarba_lin_%s' % k], t and not pro)
        self['oarba_loc'].setText(loc if lista else '')
        return bool(lista)

    def _schimbare(self, _c):
        try:
            # a search started from the web with the screen already open: the screen follows it to the end (otherwise, at the end,
            # in_curs() is false and the screen remained on the last progress, with 'Stop')
            if self._c.in_curs():
                self._urmareste = True
            if self._fata_lista():
                self._arata_cautarea()
        except Exception as e:
            print('[ScanerOarba] actualizarea ecranului: %s' % e)

    # ---------------------------------------------------------------- keys
    def _rand(self):
        return self['lista'].getCurrent()

    def _sus(self):
        self['lista'].selectPrevious()
        self._stare_rand()

    def _jos(self):
        self['lista'].selectNext()
        self._stare_rand()

    def _stare_rand(self):
        if not self._fata_lista():
            self['stare'].setText(self._text_alegeri())
        self._eticheta_albastra()

    def _alegeri_satelit(self):
        """[(position, name, slot)] from the "Satelit" row (HdsCautareOarba.antenna), with two or more: choose."""
        return self._antena.get('alegeri') or []

    def _schimba_satelitul(self, pas):
        """Left/Right/OK on the "Satelit" row: next satellite from settings (its DiSEqC switch / toneburst is
        sent by the program; for motor, antenna rotates before search). Tuner, LNB (so the Band row) and
        note are its own."""
        alegeri = self._alegeri_satelit()
        if len(alegeri) < 2:
            return
        pozitii = [p for p, _n, _s in alegeri]
        cur = self._antena.get('pozitie')
        i = pozitii.index(cur) if cur in pozitii else 0
        self._pune_satelitul(pozitii[(i + pas) % len(pozitii)])

    def _pune_satelitul(self, noua):
        """Chosen satellite (from Left/Right or from list): antenna, tuner, LNB and Band row are its own."""
        try:
            antena = O.antena(self.session, noua)
        except Exception as e:
            print('[ScanerOarba] satelitul ales: %s' % e)
            return
        self._antena = antena
        self._pozitie = noua
        self._doua_benzi = O.are_doua_benzi(antena.get('osc'))
        self._mesaj = ''
        self._arata_alegerile()

    def _cicleaza(self, pas):
        if self._fata_lista():
            return
        rand = self._rand()
        if rand and rand[1] == 'pozitie':
            self._schimba_satelitul(pas)
            return
        if rand and rand[1] == RAND_SATBASE:
            SB.pune_trimite(not SB.trimite_pornit())
            self._arata_alegerile()
            return
        optiuni = O.ALEGERI.get(rand[1]) if rand else None
        if not optiuni:
            return
        chei = [c for c, _n in optiuni]
        cur = self._config.get(rand[1])
        self._config[rand[1]] = chei[(chei.index(cur) + pas) % len(chei)] if cur in chei else chei[0]
        O.ULTIMELE.update(self._config)
        self._mesaj = ''
        self._arata_alegerile()

    def ok(self):
        if self._fata_lista():
            # 0.8.0 (AMR4): at the end OK = „Scan channels”, like Green (by default all new ones are kept); only
            # once: after returning from scan an OK does not start it from the beginning (Green does)
            if not self._c.in_curs() and not self._scanat:
                self.verde()
            return
        rand = self._rand()
        if rand and rand[1] in O.LIMITE:
            from Screens.VirtualKeyBoard import VirtualKeyBoard
            cheie = rand[1]
            self.session.openWithCallback(lambda text: self._limita_aleasa(cheie, text), VirtualKeyBoard,
                title=rand[0], text=self._config.get(cheie, ''))
            return
        if rand and rand[1] == 'intervale':
            from Screens.VirtualKeyBoard import VirtualKeyBoard
            self.session.openWithCallback(self._intervale_alese, VirtualKeyBoard,
                title=_('Intervale (MHz, start-stop; start-stop)'), text=self._config.get('intervale', ''))
            return
        if rand and rand[1] == RAND_CAUTA:
            self.cauta()
        elif rand and rand[1] in (RAND_CONTRIBUTII, RAND_NAVIGATOR):
            self._satbase(rand[1])
        elif rand and rand[1] == 'pozitie' and len(self._alegeri_satelit()) > PRAG_LISTA_SATELITI:
            self._lista_satelitilor()
        else:
            self._cicleaza(1)

    def _limita_aleasa(self, cheie, text):
        if text is None or self._fata_lista():
            return
        text = text.strip()
        if not O.valoare_buna(cheie, text):
            self._mesaj = _('Verifică rata minimă și rata maximă (100-70000 kS/s).') if cheie == 'rata_max' else _(
                'Verifică frecvențele și banda LNB-ului.')
        else:
            self._mesaj = ''
            self._config[cheie] = text
            O.ULTIMELE.update(self._config)
        self._arata_alegerile()

    def _intervale_alese(self, text):
        if text is not None and not self._fata_lista() and O.valoare_buna('intervale', text):
            self._config['intervale'] = text
            O.ULTIMELE.update(self._config)
            self._arata_alegerile()

    def _lista_satelitilor(self):
        """0.7.7 (M30): OK on the "Satelit" row with many choices (motorized antenna): satellite list, cursor on
        the current one; Left/Right continue one by one."""
        lista = [(n, p) for p, n, _s in self._alegeri_satelit()]
        cur = self._antena.get('pozitie')
        sel = 0
        for i, (_n, p) in enumerate(lista):
            if p == cur:
                sel = i
                break
        try:
            from Screens.ChoiceBox import ChoiceBox
            self.session.openWithCallback(self._satelit_din_lista, ChoiceBox, title=_('Satelit'), list=lista,
                                          selection=sel)
        except Exception as e:
            print('[ScanerOarba] lista satelitilor: %s' % e)
            self._schimba_satelitul(1)

    def _satbase(self, rand):
        """0.7.8 (SBT): My contributions to SatBase; SatBase in navigator (without navigator: same screen, with QR code)."""
        try:
            from Screens.HdsSatbaseContributii import HdsSatbaseContributii
            if rand == RAND_NAVIGATOR:
                r = SB.deschide_navigator(self.session)
                if r != 'qr':
                    if r:
                        self['stare'].setText(r)
                    return
            self.session.open(HdsSatbaseContributii, rand == RAND_NAVIGATOR)
        except Exception as e:
            print('[ScanerOarba] SatBase: %s' % e)

    def _satelit_din_lista(self, ales):
        if ales and not self._fata_lista():
            self._pune_satelitul(ales[1])

    def verde(self):
        if not self._fata_lista():
            self.cauta()
        elif not self._c.in_curs() and self._c.stare()['poate_scana']:
            refuz = O.scaneaza_canalele(self.session)
            if refuz:
                self['stare'].setText(refuz)
            else:
                self._scanat = True

    def albastru(self):
        """0.8.0 (AMR4): on a new carrier from the report, leave it aside or put it back (does not go to „Scan channels”);
        the choice belongs to the search, so it is also seen on the web page."""
        if not self._fata_lista():
            from Screens.ScanerOarbaAvansata import ScanerOarbaAvansata
            self.session.open(ScanerOarbaAvansata)
            return
        r = self._rand_ales()
        if r is not None:
            self._c.pastreaza(r['cheie'])

    def galben(self):
        if not self._fata_lista():
            self._cicleaza(1)
        elif not self._c.in_curs():
            # 'Search again': back to settings
            self._urmareste = False
            self._arata_alegerile()

    def inapoi(self):
        if self._c.in_curs():
            # EXIT during search: stops it cleanly and stays on the found list
            self._c.opreste()
            self._arata_cautarea()
            return
        self.close()

    # ---------------------------------------------------------------- search
    def cauta(self):
        if self._antena.get('motiv'):
            self['stare'].setText(self._antena['motiv'])
            return
        refuz = O.porneste_pe_receptor(self.session, O.cerere_din(dict(self._config, pozitie=self._pozitie)))
        if refuz:
            # bringing the Vu+ program writes its own step and failure (_settings_text); other refusals remain here
            dela_instalare = self._i.in_curs() or (self._i.esec_recent() and refuz == self._i.eroare)
            self._mesaj = '' if dela_instalare else refuz
            self._arata_alegerile()
            return
        self._mesaj = ''
        self._urmareste = True
        self._scanat = False
        self['lista'].setIndex(0)
        self._arata_cautarea()

    def _la_inchidere(self):
        # search (if still running) continues; the web page sees it, and at the end the previous channel starts again
        self._c.scoate_ascultator(self._schimbare)
        scoate_ceas = getattr(self._c, 'scoate_ascultator_ceas', None)
        if scoate_ceas is not None:
            scoate_ceas(self._la_ceas)
        self._i.scoate_ascultator(self._la_instalare)
