# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Menu search with a shared inline keyboard and live results."""
from enigma import eListboxPythonMultiContent, eRCInput, getPrevAsciiCode, getDesktop, gFont, \
	RT_HALIGN_LEFT, RT_HALIGN_RIGHT, RT_VALIGN_CENTER

from Screens.Screen import Screen
from Screens.HelpMenu import HelpableScreen
from Screens.VirtualKeyBoard import VirtualKeyBoard
from Components.ActionMap import ActionMap, HelpableActionMap
from Components.Button import Button
from Components.Label import Label
from Components.HdsCampText import CampText
from Components.HdsTextUnicode import stergeUltimaLitera
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryText
from Components import HdsCautaSetari as C
from Tools.BoundFunction import boundFunction
from Tools.NumericalTextInput import NumericalTextInput

TITLU = 'Caută în meniu'
# cifrele ca la telefon: 0 scrie intai un spatiu (cuvintele se cauta fiecare), apoi cifra; 1 scrie cifra
LITERE_SMS = (' 0', '1', 'abc2', 'def3', 'ghi4', 'jkl5', 'mno6', 'pqrs7', 'tuv8', 'wxyz9')

# culorile din skinul HDSatelit si rezerva pentru un alt skin (0xRRGGBB)
CULORI = {
	'text': ('hdsText', 0xF2F4F8),
	'drum': ('hdsLabel', 0xAEB9CC),
	'valoare': ('hdsBrandLight', 0x9FB4FF),
	'alb': ('white', 0xFFFFFF),
	'alb2': ('hdsText2', 0xC9D2E3),
}

_memorie = {'text': ''}    # ultimul text cautat, cat merge interfata


def _jurnal(text):
	print('[HdsCautaSetari] %s' % text)


def _culoare(cheie):
	nume, implicit = CULORI[cheie]
	try:
		import skin
		c = skin.colorNames.get(nume)
		if c is not None:
			v = c.argb()
			return v & 0xFFFFFF if (v >> 24) == 0xFF else v
	except Exception:
		pass
	return implicit


def _factor():
	try:
		return getDesktop(0).size().width() / 1920.0
	except Exception:
		return 1.0


def _font(alias, nume, marime, inaltime):
	"""(gFont, inaltimea randului) din aliasul skinului (<alias name="HdsCautaSetari..."/>), altfel rezerva scalata dupa
	latimea ecranului. Marimea textului (config.osd.fontscale, skin._hds_scaleaza) se aplica si randului, ca la
	skin.getListFont: cu fontul marit si randul de 88 px, titlul si drumul din meniu se taiau jos de la 115 %."""
	try:
		import skin
		scaleaza = getattr(skin, "_hds_scaleaza", int)
		if alias in skin.fonts:
			_n, _m, h = skin.fonts[alias]
			return skin.parseFont(alias, ((1, 1), (1, 1))), scaleaza(h or inaltime)
	except Exception:
		scaleaza = int
	f = _factor()
	return gFont(nume, scaleaza(int(marime * f))), scaleaza(int(inaltime * f))


class _TasteCautare(VirtualKeyBoard):
	"""Use the keyboard grid and its pointer map without creating a second window."""
	def __init__(self, owner, widget, factor):
		from Components.Language import language
		self.owner = owner
		self["list"] = widget
		self.lang = language.getLanguage()
		self.shiftMode = self.modTastatura = False
		self.hdsCampSecret = False
		self._editText = None
		self._hdsShiftOdata = False
		self.session = owner.session
		self._hdsBaza = factor
		self.focusTaste = True
		self.setLang()
		self.selectedKey = self.hdsColoane() + 1
		self.buildVirtualKeyBoard()

	def scrieText(self, text):
		self.owner._scrie(" " if text == "\t" else text)

	def backClicked(self):
		self.owner.keyStergeLitera()

	def clearText(self):
		self.owner.keyStergeTot()

	def exit(self):
		self.owner.keyCancel()

	def ok(self):
		self.owner._rezultate()

	def comandaText(self, comanda):
		self.owner._mutaCursor(comanda)


class HdsCautaSetari(Screen, HelpableScreen):
	_COMENZI = ('key_red', 'key_green', 'key_yellow', 'key_blue')
	skin = """
	<screen name="HdsCautareCuTaste" position="72,40" size="1776,1000" resolution="1920,1080" flags="wfNoBorder" backgroundColor="hdsPanelDialog" title="Caută în meniu">
		<widget source="Title" render="Label" position="32,12" size="1200,66" font="Regular;38" foregroundColor="hdsText" transparent="1" valign="center" noWrap="1" />
		<eLabel position="32,100" size="1712,68" backgroundColor="hdsBrandLight" zPosition="1" />
		<widget name="cautare" position="35,103" size="1706,62" font="Regular;36" foregroundColor="hdsText" backgroundColor="hdsTrack" valign="center" noWrap="1" zPosition="2" />
		<widget name="indiciu" position="32,172" size="1250,42" font="Regular;26" foregroundColor="hdsLabel" transparent="1" valign="center" noWrap="1" />
		<widget name="numar" position="1290,172" size="454,42" font="Regular;28" foregroundColor="hdsBrandLight" transparent="1" halign="right" valign="center" noWrap="1" />
		<widget name="rezultate" position="32,220" size="1712,352" itemHeight="88" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" backgroundColorSelected="hdsBrand" foregroundColorSelected="white" scrollbarMode="showOnDemand" zPosition="2" />
		<widget name="gol" position="32,302" size="1712,120" font="Regular;30" foregroundColor="hdsText2" halign="center" valign="center" transparent="1" zPosition="3" />
		<widget name="descriere" position="32,578" size="1712,44" font="Regular;26" foregroundColor="hdsText2" transparent="1" noWrap="1" valign="center" />
		<widget name="tastatura" position="188,632" size="1400,300" backgroundColor="hdsPanelDialog" selectionDisabled="1" zPosition="2" />
		<widget name="key_red" position="32,946" size="410,44" font="Regular;26" foregroundColor="hdsText" backgroundColor="#0091323D" halign="center" valign="center" />
		<widget name="key_green" position="466,946" size="410,44" font="Regular;26" foregroundColor="white" backgroundColor="#0009683C" halign="center" valign="center" />
		<widget name="key_yellow" position="900,946" size="410,44" font="Regular;26" foregroundColor="#00151821" backgroundColor="#00E8B93A" halign="center" valign="center" />
		<widget name="key_blue" position="1334,946" size="410,44" font="Regular;26" foregroundColor="white" backgroundColor="#002353A3" halign="center" valign="center" />
	</screen>"""

	def __init__(self, session, text=None):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.skinName = "HdsCautareCuTaste"
		self.setTitle(_(TITLU))
		self.taste = None
		self._comanda = None
		self._confirmare = False
		self.cursor = None
		self.index = None
		self.text = (_memorie['text'] if text is None else text)[:C.MAX_TEXT]
		# textul cautarii de data trecuta se vede, cu rezultatele lui, dar prima litera scrisa incepe o cautare noua
		# (nu se adauga la el); Galben sau tastatura de pe ecran il pastreaza, ca sa poata fi schimbat
		self.vechi = text is None and bool(self.text)
		self.inAsteptare = ''      # litera SMS inca neconfirmata (se mai poate schimba cu aceeasi tasta)
		self.rezultate = []
		self.cautat = None         # textul pentru care sunt rezultatele de pe ecran
		self.inchis = False
		self.deschis = False       # a trecut prima pornire (onExecBegin); dupa ea, intoarcerea dintr-un ecran
		self.modTastatura = None
		self.sms = NumericalTextInput(nextFunc=self._literaConfirmata)
		self.sms.mapping = list(LITERE_SMS)
		self.c = dict((k, _culoare(k)) for k in CULORI)
		self.latime = int(1712 * _factor())
		self.inaltime = int(88 * _factor())

		# randul de cautare: cand textul nu mai incape, se vede coada lui, ce scrii acum (Components/HdsCampText.py)
		self['cautare'] = CampText('')
		self['indiciu'] = Label('')
		if hasattr(VirtualKeyBoard, 'buildVirtualKeyBoard'):
			from Screens.VirtualKeyBoard import VirtualKeyBoardList, _inaltimeTaste
			self.factorTaste = int(6000 * _factor() / _inaltimeTaste())
			self['tastatura'] = VirtualKeyBoardList([], baza=self.factorTaste)
		self['numar'] = Label('')
		self['rezultate'] = MenuList([], content=eListboxPythonMultiContent)
		self['rezultate'].onSelectionChanged.append(self._laSelectie)
		self['gol'] = Label('')
		self['descriere'] = Label('')
		self['key_red'] = Button(_('Șterge tot'))
		self['key_green'] = Button(_('Tastatură'))
		self['key_yellow'] = Button(_('Șterge litera'))
		self['key_blue'] = Button(_('Limba tastaturii'))

		# textele de ajutor (tasta HELP) sunt scurte: lista de ajutor a imaginii taie randurile lungi
		self['actiuni'] = HelpableActionMap(self, 'OkCancelActions', {
			'ok': (self.keyOk, _('Deschide setarea aleasă')),
			'cancel': (self.keyCancel, _('Înapoi')),
		}, -1)
		self['directii'] = HelpableActionMap(self, 'DirectionActions', {
			'up': (self.keyUp, _('Rezultatul de sus')),
			'down': (self.keyDown, _('Rezultatul de jos')),
			'left': (self.keyLeft, _('Pagina de sus')),
			'right': (self.keyRight, _('Pagina de jos')),
			'upRepeated': self.keyUp,
			'downRepeated': self.keyDown,
			'leftRepeated': self.keyLeft,
			'rightRepeated': self.keyRight,
			# ridicarea tastei: nimic de facut, dar legata, ca jurnalul sa nu scrie „unknown action"
			'upUp': self._nimic,
			'downUp': self._nimic,
			'leftUp': self._nimic,
			'rightUp': self._nimic,
		}, -1)
		self['culori'] = HelpableActionMap(self, 'ColorActions', {
			'red': (self.keyStergeTot, _('Șterge tot textul')),
			'green': (self._verde, _('Confirmă')),
			'blue': (self._limba, _('Limba tastaturii')),
			'yellow': (self.keyStergeLitera, _('Șterge ultima literă')),
		}, -1)
		cifre = dict((str(i), boundFunction(self.keyCifra, i)) for i in range(10))
		cifre['2'] = (boundFunction(self.keyCifra, 2), _('Numele setării, cu tastele 0-9'))
		self['cifre'] = HelpableActionMap(self, 'NumberActions', cifre, -1)
		self['text'] = HelpableActionMap(self, 'HdsCautareActions', {
			'cautare': (self.keyTastatura, _('Tastatura de pe ecran')),
		}, -1)
		self['ascii'] = ActionMap(['InputAsciiActions'], {'gotAsciiCode': self.keyAscii}, -1)
		# Backspace de pe o tastatura USB sterge ultima litera (data/keymap.xml; consola nu trimite caracterul lui)
		self['sterge'] = ActionMap(['HdsTastaturaStergeActions'], {'deleteBackward': self.keyStergeLitera}, -1)
		self['meniu'] = HelpableActionMap(self, 'MenuActions', {
			'menu': (self.keyMeniu, _('Închide și meniul')),
		}, -1)

		self.onLayoutFinish.append(self._pregateste)
		self.onExecBegin.append(self._laIntoarcere)
		self.onClose.append(self._laInchidere)

	# ------------------------------------------------------------ indexul si lista

	def _pregateste(self):
		fontTitlu, self.inaltime = _font('HdsCautaSetariTitlu', 'Regular', 32, 88)
		fontMic, _h = _font('HdsCautaSetariMic', 'Regular', 26, 88)
		r = self['rezultate']
		r.l.setFont(0, fontTitlu)
		r.l.setFont(1, fontMic)
		r.l.setItemHeight(self.inaltime)
		try:
			import skin
			if skin.getFontScalePercent() > 100 and r.instance is not None:
				# cu randul marit, lista din skin se scurteaza la randuri intregi (ultimul se vedea taiat pe jumatate)
				from Components.HdsMarireText import randuriIntregi
				randuriIntregi(r.instance, self.inaltime)
		except Exception as e:
			_jurnal('randurile intregi: %s' % e)
		r.l.setBuildFunc(self._rand)
		try:
			self.latime = r.instance.size().width()
		except Exception:
			pass
		if 'tastatura' in self:
			self.taste = _TasteCautare(self, self['tastatura'], self.factorTaste)
			self['tastatura'].instance.allowNativeKeys(False)
			self['rezultate'].instance.allowNativeKeys(False)
			self.keyTastatura()
		self._arataText()
		self._cauta()

	def _indexPregatit(self, idx, eroare=None):
		if self.inchis:
			return
		confirmare, self._confirmare = self._confirmare, False
		if eroare is not None:
			_jurnal('indexul: %s' % eroare)
			self['gol'].setText(_('Meniul nu a putut fi citit. Încearcă din nou.'))
			self['gol'].show()
			return
		self.index = idx
		self._arataText()
		self._afiseazaRezultate()
		if confirmare and self.rezultate:
			self._rezultate()

	def _textCautat(self):
		return self.text + self.inAsteptare

	def _cauta(self):
		if self.inchis:
			return
		anuleaza = getattr(self, '_indexAnuleaza', None)
		if anuleaza is not None:
			anuleaza()
		self.index = None
		self.rezultate = []
		self['rezultate'].setList([])
		self['numar'].setText('')
		self['descriere'].setText('')
		self['gol'].setText(_('Se pregătește meniul...'))
		self['gol'].show()
		self._indexAnuleaza = C.pregatesteIndex(self._indexPregatit)

	def _afiseazaRezultate(self):
		"""Rezultatele pentru textul de acum; lista se reface numai cand s-au schimbat."""
		if self.index is None or self.inchis:
			return
		text = self._textCautat()
		rezultate = self.index.cauta(text)
		if rezultate != self.rezultate or text.strip() != (self.cautat or '').strip():
			self.rezultate = rezultate
			self['rezultate'].setList([(i,) for i in rezultate])
			if rezultate:
				self['rezultate'].moveToIndex(0)
		self.cautat = text
		if not rezultate and self.taste and not self.taste.focusTaste and self._comanda is None:
			self.keyTastatura()
		self['numar'].setText(_('Rezultate: %d') % len(rezultate) if text.strip() else '')
		if not text.strip():
			self['gol'].setText(_('Scrie câteva litere din numele setării.'))
			self['gol'].show()
		elif not rezultate:
			self['gol'].setText(_('Nicio setare nu se potrivește. Galben șterge o literă.'))
			self['gol'].show()
		else:
			self['gol'].setText('')
			self['gol'].hide()
		cheie = getattr(self, '_pastreazaCheie', None)
		self._pastreazaCheie = None
		if cheie:
			for nr, intrare in enumerate(rezultate):
				if intrare.cheie == cheie:
					self['rezultate'].moveToIndex(nr)
					break
		self._laSelectie()

	def _actualizeaza(self):
		# The pending callback always reads the latest text. Do not restart the XML worker per key.
		self._confirmare = False
		self._arataText()
		self._afiseazaRezultate()

	def _arataText(self):
		text = self._textCautat()
		pos = self.cursor if self.cursor is not None else len(text)
		self['cautare'].setText('  ' + (text if self.vechi else text[:pos] + '_' + text[pos:]))

	def _incepeNou(self):
		"""Prima litera scrisa peste textul de data trecuta: textul vechi pleaca."""
		if self.vechi:
			self.vechi = False
			self.text, self.inAsteptare = '', ''

	def _curenta(self):
		cur = self['rezultate'].getCurrent()
		if not cur or not self.rezultate:
			return None
		return cur[0]

	def _laSelectie(self):
		i = self._curenta()
		self['descriere'].setText(i.ajutor if i is not None and i.ajutor else '')

	def _rand(self, intrare):
		c = self.c
		w, h = self.latime, self.inaltime
		f = w / 1712.0
		x = int(16 * f)
		dreapta = w - int(56 * f)          # la dreapta ramane loc pentru bara de derulare
		sus = int(h * 0.55)
		val = C.valoare(intrare)
		latVal = int(520 * f) if val else 0
		e = [None,
			MultiContentEntryText(pos=(x, 0), size=(dreapta - x - latVal - int(16 * f), sus), font=0,
				flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=intrare.titlu, color=c['text'], color_sel=c['alb']),
			MultiContentEntryText(pos=(x, sus), size=(dreapta - x, h - sus - int(6 * f)), font=1,
				flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=intrare.drumText(_), color=c['drum'], color_sel=c['alb2'])]
		if val:
			e.append(MultiContentEntryText(pos=(dreapta - latVal, 0), size=(latVal, sus), font=1,
				flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER, text=val, color=c['valoare'], color_sel=c['alb']))
		return e

	# ------------------------------------------------------------ deschiderea

	def keyOk(self):
		if self._comanda is not None:
			return self._executa(self._comanda)
		if self.taste and self.taste.focusTaste:
			from Screens.VirtualKeyBoard import _dinTastatura
			if _dinTastatura():
				return self._rezultate()
			return self.taste.okClicked()
		if self.index is None:
			return
		self.sms.nextKey()
		self.text += self.inAsteptare
		self.inAsteptare = ''
		intrare = self._curenta()
		if intrare is None:
			self.keyTastatura()
			return
		_memorie['text'] = self.text
		try:
			C.deschide(self.session, intrare, laInchidere=self._dupaEcran)
		except Exception as e:
			_jurnal('deschiderea %s: %s' % (intrare.cheie, e))

	def _dupaEcran(self, *rezultat):
		"""Ecranul deschis de aici s-a inchis: cu MENU (rezultat True) se inchide si cautarea, ca un meniu."""
		if rezultat and rezultat[0]:
			self.close(True)

	def _laIntoarcere(self):
		self._modAscii()
		if not self.deschis:
			self.deschis = True        # prima pornire: lista e abia facuta (_pregateste)
			return
		curenta = self._curenta()
		self._pastreazaCheie = curenta.cheie if curenta is not None else None
		self._cauta()

	def _modAscii(self):
		try:
			rc = eRCInput.getInstance()
			if self.modTastatura is None:
				self.modTastatura = rc.getKeyboardMode()
			rc.setKeyboardMode(rc.kmAscii)
		except Exception:
			pass

	def _laInchidere(self):
		self.inchis = True
		anuleaza = getattr(self, '_indexAnuleaza', None)
		if anuleaza is not None:
			anuleaza()
		if self.taste:
			self.taste.owner = None
			self.taste = None
		self.sms.nextKey()
		_memorie['text'] = (self.text + self.inAsteptare)[:C.MAX_TEXT]
		try:
			if self.modTastatura is not None:
				eRCInput.getInstance().setKeyboardMode(self.modTastatura)
		except Exception:
			pass

	# ------------------------------------------------------------ taste

	def _nimic(self):
		pass

	def keyCancel(self):
		self.close(False)

	def keyMeniu(self):
		self.close(True)

	def keyUp(self):
		if self._comanda is not None:
			return self.keyTastatura()
		if self.taste and self.taste.focusTaste:
			if self.rezultate and self.taste.selectedKey < self.taste.hdsColoane():
				return self._rezultate()
			return self.taste.hdsMuta(0, -1)
		if self.rezultate:
			if self.taste and self['rezultate'].getSelectionIndex() == 0:
				return self.keyTastatura()
			self['rezultate'].up()

	def keyDown(self):
		if self._comanda is not None:
			return self.keyTastatura()
		if self.taste and self.taste.focusTaste:
			if self.taste.selectedKey // self.taste.hdsColoane() == len(self.taste.k_list) - 1:
				return self._alegeComanda(1)
			return self.taste.hdsMuta(0, 1)
		if self.rezultate:
			if self.taste and self['rezultate'].getSelectionIndex() == len(self.rezultate) - 1:
				return self.keyTastatura()
			self['rezultate'].down()

	def keyLeft(self):
		if self._comanda is not None:
			return self._alegeComanda((self._comanda - 1) % len(self._COMENZI))
		if self.taste and self.taste.focusTaste:
			return self.taste.hdsMuta(-1, 0)
		if self.rezultate:
			self['rezultate'].pageUp()

	def keyRight(self):
		if self._comanda is not None:
			return self._alegeComanda((self._comanda + 1) % len(self._COMENZI))
		if self.taste and self.taste.focusTaste:
			return self.taste.hdsMuta(1, 0)
		if self.rezultate:
			self['rezultate'].pageDown()

	def keyStergeTot(self):
		self.cursor = None
		self.vechi = False
		self.sms.nextKey()
		self.text, self.inAsteptare = '', ''
		_memorie['text'] = ''
		self._actualizeaza()

	def keyStergeLitera(self):
		self.vechi = False
		if self.inAsteptare:
			self.sms.nextKey()
			self.inAsteptare = ''
		elif self.cursor is not None:
			left = stergeUltimaLitera(self.text[:self.cursor])
			self.text = left + self.text[self.cursor:]
			self.cursor = len(left)
		elif self.text:
			self.text = stergeUltimaLitera(self.text)
		else:
			return 1
		self._actualizeaza()
		return 1

	def keyCifra(self, n):
		self.cursor = None
		self._incepeNou()
		if len(self.text) >= C.MAX_TEXT:
			return
		litera = self.sms.getKey(n)       # alta tasta decat inainte: litera veche se confirma (_literaConfirmata)
		if litera is None:
			return
		self.inAsteptare = litera
		if len(LITERE_SMS[n]) == 1:       # 1: o singura valoare, se confirma pe loc
			self.sms.nextChar()
		self._actualizeaza()

	def _literaConfirmata(self):
		if self.inAsteptare:
			self.text = (self.text + self.inAsteptare)[:C.MAX_TEXT]
			self.inAsteptare = ''
			self._arataText()

	def keyAscii(self):
		"""O tastatura USB (sau tastatura PC-ului in emulator). Ce nu e litera sau semn (Enter, Esc) nu se consuma (0),
		ca OK si EXIT sa ajunga la harta lor."""
		try:
			cod = getPrevAsciiCode()
		except Exception:
			return 0
		if cod in (8, 127):
			self.keyStergeLitera()
			return 1
		ch = chr(cod)
		if not ch.isprintable():
			return 0
		self._scrie(ch)
		return 1

	def _scrie(self, ch):
		self.sms.nextKey()
		self._incepeNou()
		self.text += self.inAsteptare
		self.inAsteptare = ''
		if len(self.text) < C.MAX_TEXT:
			if self.cursor is None:
				self.text += ch
			else:
				self.text = self.text[:self.cursor] + ch + self.text[self.cursor:]
				self.cursor += len(ch)
		self._actualizeaza()

	def _mutaCursor(self, command):
		self.vechi = False
		self.sms.nextKey()
		self._literaConfirmata()
		n = len(self.text)
		i = n if self.cursor is None else self.cursor
		self.cursor = {'inceput': 0, 'sfarsit': None, 'caracter-inapoi': max(0, i-1),
			'caracter-inainte': min(n, i+1)}[command]
		self._arataText()

	def _alegeComanda(self, index):
		"""Keep the footer reachable on remotes without colour keys."""
		if self._comanda is not None:
			self[self._COMENZI[self._comanda]].instance.setWidgetBorderWidth(0)
		self._comanda = index
		if index is not None:
			from enigma import gRGB
			self._confirmare = False
			self.taste.focusTaste = False
			self.taste.showActiveKey()
			button = self[self._COMENZI[index]].instance
			button.setWidgetBorderColor(gRGB(0xFFFFFF))
			button.setWidgetBorderWidth(max(2, int(4 * _factor())))

	def _executa(self, index):
		if self._comanda is not None:
			self.keyTastatura()
		(self.keyStergeTot, self._verde, self.keyStergeLitera, self._limba)[index]()

	def _limba(self):
		if self.taste:
			self.taste.switchLang()
			self['key_blue'].setText(_('Limba tastaturii') + ' · ' + self.taste.lang.split('_')[0].upper())
			self.keyTastatura()

	def _verde(self):
		if self.taste and (self.taste.focusTaste or self._comanda is not None):
			self._rezultate()
		else:
			self.keyTastatura()

	def _rezultate(self):
		if self.index is None:
			self._confirmare = bool(self._textCautat().strip())
			return
		if not self.rezultate:
			return
		self._alegeComanda(None)
		self.taste.focusTaste = False
		self.taste.showActiveKey()
		self['rezultate'].instance.setSelectionEnable(True)
		self['key_green'].setText(_('Tastatură'))
		self['indiciu'].setText('OK · ' + _('Deschide setarea aleasă'))

	def keyTastatura(self):
		if self.taste:
			self._confirmare = False
			self._alegeComanda(None)
			self.taste.focusTaste = True
			self.taste.showActiveKey()
			self['rezultate'].instance.setSelectionEnable(False)
			self['key_green'].setText(_('Rezultatele căutării'))
			self['indiciu'].setText(_('Confirmă') + '  ›  ' + _('Rezultatele căutării'))

	def hdsGestMouse(self, fel, x=None, y=None, **options):
		if not self.taste or fel not in ('clic', 'dublu') or x is None or y is None:
			return None
		for name in ('cautare', 'rezultate', 'tastatura') + self._COMENZI:
			inst = self[name].instance
			p, s = inst.getAbsolutePosition(), inst.size()
			if not (0 <= x - p.x() < s.width() and 0 <= y - p.y() < s.height()):
				continue
			if name in self._COMENZI:
				self._executa(self._COMENZI.index(name))
				return {'facut': 'tasta'}
			if name == 'rezultate':
				i = inst.getTopIndex() + int((y - p.y()) // self.inaltime)
				if i < len(self.rezultate):
					self._rezultate()
					self[name].moveToIndex(i)
					self.keyOk()
					return {'facut': 'ok'}
				return {'facut': 'nimic'}
			if not self.taste.focusTaste:
				self.keyTastatura()
			if name == 'tastatura':
				return self.taste.hdsGestMouse(fel, x, y, **options)
			return {'facut': 'selectie'}
