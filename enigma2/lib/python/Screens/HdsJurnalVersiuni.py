# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
""""What's new" screen (MENU > System Information > What's new).

What's new: versions not yet seen by the user (after a new receiver flash, with new settings, the running
version); when all have been seen, still the running version. Only these are read and drawn. The older ones, from
newest to oldest, come below them only when asked for, with the green button: a list that kept growing by itself
could never be walked with DOWN to its end, to the "Close" button (CEN2312A). Entries are colored by type (new,
fixed, improved), and the type name is in the interface language. Data and calculations are in
Components/HdsJurnalVersiuni.py (sections), same source as the web interface; the screen does not read the file itself.

The list has a single row height for all rows (eListbox::setItemHeight), so long text cannot get a taller
row: text is broken here, in Python, by words, according to the measured width of letters in the list
font (a hidden label, calculateSize), and each broken row is a list row. The first row of an entry is
selectable, titles and continuation rows are not, so Up/Down jump from entry to entry, and
Left/Right change the page. Continuation rows of the chosen entry also receive the cursor background.

eListbox moves the page only by one full page (lib/gui/elistbox.cpp), so pages are fixed. An entry
that no longer fits on a page starts on the next page (empty rows until the page edge), same for a
version header together with its first entry: no page starts with half an entry.

After the last entry DOWN goes to the "Close" button, UP comes back; LEFT and RIGHT go from one button to the other
and OK presses the chosen one. The screen does this itself, with any remote or gamepad, also where the arrows do not
reach the coloured buttons of the other screens; hdsJosOcupat tells Components/HdsSagetiButoane.py to leave DOWN
alone here (it starts with the green button). The mouse clicks on the buttons and its wheel stays in the list.

On closing, the running version is remembered, so "what's new" is empty until the next update.
"""
import time

from enigma import eListboxPythonMultiContent, eSize, getDesktop, gFont, RT_HALIGN_LEFT, RT_HALIGN_RIGHT, RT_VALIGN_CENTER

from Screens.Screen import Screen
from Screens.HelpMenu import HelpableScreen
from Components.ActionMap import HelpableActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryText
from Components.Sources.StaticText import StaticText
from Components import HdsJurnalVersiuni as J

# id with which the screen enters the notification queue (called once, from mytest.py)
ID_NOTITA = 'hds_jurnal_versiuni'

# how wide is, on average, a character compared to font size, when letter width cannot be measured (reserve):
# measured on log with skin font, rows broken like this fill ~88% of the column and none exit it
LATIME_SEMN = 0.5

# colors from the HDSatelit skin and reserve for another skin (0xRRGGBB, opaque)
CULORI = {
	'titlu': ('hdsBrandLight', 0x9FB4FF),
	'linie': ('hdsTrack', 0x2A3350),
	'eticheta': ('hdsLabel', 0xAEB9CC),
	'text': ('hdsText', 0xF2F4F8),
	'nou': ('hdsGood', 0x4FD18B),
	'reparat': ('hdsAmber', 0xF5B83D),
	'imbunatatit': ('hdsBrandLight', 0x9FB4FF),
	# background of the selected row (same as list cursor) and text on it
	'cursor': ('hdsBrand', 0x374EA1),
	'pe_cursor': ('white', 0xFFFFFF),
}

# the buttons, from left to right, and the full background of the chosen one (white text and border), as in HdsSagetiButoane.py
BUTOANE = ('key_red', 'key_green')
FUNDAL_ALES = {'key_red': 0xC62828, 'key_green': 0x1E7B34}
ALB = 0xFFFFFF

# window: the HDSatelit skin does not (yet) have a <screen name="HdsJurnalVersiuni">, so this is the one
# used. Numbers come from _skinImplicit(), calculated from screen size. "measure" is the hidden label used to
# measure letter width (no line break, so its size doesn't matter).
SKIN = """
	<screen name="HdsJurnalVersiuni" position="%d,%d" size="%d,%d">
		<widget name="lista" position="%d,%d" size="%d,%d" itemHeight="40" scrollbarMode="showOnDemand" transparent="1" zPosition="2" />
		<widget name="stare" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00AEB9CC" valign="center" noWrap="1" transparent="1" zPosition="2" />
		<widget name="key_red" position="%d,%d" size="%d,%d" font="Regular;%d" backgroundColor="#009F1313" foregroundColor="#00FFFFFF" halign="center" valign="center" zPosition="2" />
		<widget source="key_green" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#004FD18B" valign="center" noWrap="1" transparent="1" zPosition="2" />
		<widget name="ajutor" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00AEB9CC" valign="center" noWrap="1" transparent="1" zPosition="2" />
		<widget name="masura" position="0,0" size="1,1" noWrap="1" transparent="1" zPosition="0" />
	</screen>"""


def _jurnal(text):
	print('[HdsJurnalVersiuni] %s' % text)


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


def _ecran():
	try:
		d = getDesktop(0).size()
		return d.width(), d.height()
	except Exception:
		return 1920, 1080


def _factor():
	return _ecran()[0] / 1920.0


def _font(alias, marime):
	"""(gFont, its size in pixels) from the skin alias, if the skin has it, otherwise the size from here
	scaled. Goes through skin.parseFont, so the user-chosen font enlargement is applied."""
	try:
		import skin
		procent = skin.getFontScalePercent()
		if alias in skin.fonts:
			f = skin.parseFont(alias, ((1, 1), (1, 1)))
			return f, max(1, skin.fonts[alias][1] * procent // 100)
		m = max(1, int(marime * _factor()))
		# HDSatelit font and under another chosen skin (skin.fontHds; with HDSatelit chosen it remains "Regular")
		return skin.parseFont('%s;%d' % (skin.fontHds('Regular'), m), ((1, 1), (1, 1))), max(1, m * procent // 100)
	except Exception:
		m = max(1, int(marime * _factor()))
		return gFont('Regular', m), m


def _limba():
	"""Interface language, two letters. An entry without text in that language is shown in English (Components/HdsJurnalVersiuni.text)."""
	try:
		from Components.Language import language
		return str(language.getLanguage() or 'ro')[:2].lower()
	except Exception:
		return 'ro'


def _tasteIesire():
	"""The names of the keys that close the screen (EXIT, Back, the button of the gamepad)"""
	try:
		from Components.HdsControlere import taste_iesire
		return taste_iesire()
	except Exception as e:
		_jurnal('numele tastelor: %s' % e)
		return ['EXIT']


def _rupe(text, semne, latime_text=None, loc=0):
	"""Text broken by words into rows. With latime_text (function: text -> pixels) and location (pixels): as much as
	fits measured; otherwise at most `semne` characters per row. A word longer than a row is cut."""
	if latime_text is not None and loc > 0:
		return _rupeMasurat(text, latime_text, loc)
	semne = max(8, int(semne))
	randuri = []
	rand = ''
	for cuvant in text.split():
		while len(cuvant) > semne:
			if rand:
				randuri.append(rand)
				rand = ''
			randuri.append(cuvant[:semne])
			cuvant = cuvant[semne:]
		if not rand:
			rand = cuvant
		elif len(rand) + 1 + len(cuvant) <= semne:
			rand = '%s %s' % (rand, cuvant)
		else:
			randuri.append(rand)
			rand = cuvant
	if rand:
		randuri.append(rand)
	return randuri or ['']


def _rupeMasurat(text, latime_text, loc):
	spatiu = latime_text(' ')
	randuri = []
	rand, lat = '', 0
	for cuvant in text.split():
		w = latime_text(cuvant)
		while w > loc:
			# a word wider than the row: it is cut as much as fits
			if rand:
				randuri.append(rand)
				rand, lat = '', 0
			n = len(cuvant)
			while n > 1 and latime_text(cuvant[:n]) > loc:
				n -= 1
			randuri.append(cuvant[:n])
			cuvant = cuvant[n:]
			w = latime_text(cuvant)
		if not rand:
			rand, lat = cuvant, w
		elif lat + spatiu + w <= loc:
			rand, lat = '%s %s' % (rand, cuvant), lat + spatiu + w
		else:
			randuri.append(rand)
			rand, lat = cuvant, w
	if rand:
		randuri.append(rand)
	return randuri or ['']


# Retains the request and the fact that the notification was already placed, for each session.
_pornire = {}


def arata_la_pornire(session):
	"""Schedules the check without reading history on the interface thread.
	True means scheduled check; notification is placed after preparation.
	"""
	try:
		curent = J.build_curent()
		if not curent:
			return False
		vazut = J.ultima_vazuta()
		if vazut and J.cheie_build(vazut) >= J.cheie_build(curent):
			return False
		cheie = (id(session), curent)
		if cheie in _pornire:
			return False

		def gata(lista, eroare):
			if eroare:
				_pornire.pop(cheie, None)
				_jurnal('pregatirea la pornire: %s' % eroare)
				return
			try:
				meta = getattr(lista, 'meta', None)
				if meta is None:
					notifica = J.numar_intrari_noi(lista=lista, vazut=J.ultima_vazuta(), curent=curent) != 0
				else:
					notifica = any(v['intrari'] for v in J.versiuni_noi(meta, J.ultima_vazuta(), curent))
				if notifica:
					from Tools.Notifications import AddNotificationWithID
					AddNotificationWithID(ID_NOTITA, HdsJurnalVersiuni)
			except Exception as e:
				_pornire.pop(cheie, None)
				_jurnal('notificarea la pornire: %s' % e)
			else:
				if notifica:
					_pornire[cheie] = True
				else:
					_pornire.pop(cheie, None)

		_pornire[cheie] = J.pregateste(gata, limba=_limba(), curent=curent)
		return True
	except Exception as e:
		_jurnal('aratarea la pornire: %s' % e)
		return False


# Two fonts, up to 256 widths each. Never retain widgets, text or native fonts.
_widths = {}


def _fontWidths(font):
	import sys
	theme = sys.modules.get('Tools.HdsCautareTema')
	if not hasattr(theme, '_generatie') or not hasattr(font, 'family') or not hasattr(font, 'pointSize'):
		return {}
	key = (theme._generatie, font.family, font.pointSize)
	if key not in _widths:
		if len(_widths) >= 2:
			_widths.pop(next(iter(_widths)))
		_widths[key] = {}
	return _widths[key]


class HdsJurnalVersiuni(Screen, HelpableScreen):
	_vechi = False                  # the older versions were asked for
	_spreVechi = False              # the cursor goes to the first of them as soon as it is drawn
	_citeste = False                # a read is on its way
	_cat = False                    # how much was read last (complet from J.pregateste)
	_facute = ()                    # what is already in the list, in the order of self.randuri (_semnRand)
	_buton = None                   # the chosen button (BUTOANE); None = the arrows belong to the list
	_indexLista = 0                 # the row of the cursor when a button was chosen
	_taste = ('EXIT',)

	def __init__(self, session):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.skin = self._skinImplicit()
		self.setTitle(_('Ce e nou'))
		self.limba = _limba()
		self._citire = None
		self._inchis = False
		self._aratat = False
		self._ceasDesen = None
		self._desen = None
		self.randuri = []
		self.latime = 0
		self.pePagina = 0
		self._randuri = []              # drawn rows, in the order from the list
		self._continuari = {}           # first row of an entry -> [(row, type, text)] of the continuation
		self._luminata = None           # first row of the entry whose continuations have the cursor background
		self._semne = {}                # latimea masurata a fiecarui semn, in pixeli

		self['lista'] = MenuList([], content=eListboxPythonMultiContent)
		self['stare'] = Label('')
		self._taste = _tasteIesire()
		self['ajutor'] = Label(self._textAjutor())
		self['key_red'] = Label(_('Închide'))
		self['ales'] = Label('')        # the chosen button, drawn over it (_deseneazaAles); no theme has to know about it
		# Empty sources also hide the button signs from the theme panel. Green gets its text when there are older versions.
		self['key_green'] = StaticText('')
		self['key_yellow'] = StaticText('')
		self['key_blue'] = StaticText('')
		self['masura'] = Label('')

		self['actiuni'] = HelpableActionMap(self, 'OkCancelActions', {
			'ok': (self.keyOk, _('Închide')),
			'cancel': (self.close, _('Închide')),
		}, -1)
		self['culori'] = HelpableActionMap(self, 'ColorActions', {
			'red': (self.close, _('Închide')),
			'green': (self.keyVerde, _('Versiunile mai vechi')),
		}, -1)
		self['directii'] = HelpableActionMap(self, 'DirectionActions', {
			'up': (self.keySus, _('Intrarea anterioară')),
			'down': (self.keyJos, _('Intrarea următoare')),
			'left': (self.keyStanga, _('Pagina anterioară')),
			'right': (self.keyDreapta, _('Pagina următoare')),
			'upRepeated': self.keySus,
			'downRepeated': self.keyJosTinut,
			'leftRepeated': self.keyStanga,
			'rightRepeated': self.keyDreapta,
			# key release: nothing to do, but bound, so log doesn't write "unknown action"
			'upUp': self._nimic,
			'downUp': self._nimic,
			'leftUp': self._nimic,
			'rightUp': self._nimic,
		}, -1)

		self.onLayoutFinish.append(self._pregateste)
		self.onClose.append(self._laInchidere)

	# ------------------------------------------------------------ skin written here

	def _skinImplicit(self):
		"""The HDSatelit skin does not (yet) have a <screen name="HdsJurnalVersiuni">, so this is the one used.
		Numbers are calculated from screen size, so the window looks the same on 1280x720. Under the red button remains
		the same margin as above (four spaces p: top, list-status, status-button, under button)."""
		l, i = _ecran()
		f = _factor()
		# top margin is larger than the bottom one: the title bar is drawn ABOVE the window
		x, y = max(16, int(l * 0.0375)), max(24, int(i * 0.056))
		L, I = l - 2 * x, i - 2 * y
		p = max(8, int(L * 0.009))
		mMic, mButon = max(14, int(24 * f)), max(14, int(26 * f))
		hStare, hButon = max(24, int(40 * f)), max(28, int(52 * f))
		hLista = I - 4 * p - hStare - hButon
		lButon = max(180, int(L * 0.16))
		yJos = p + hLista + p + hStare + p
		return SKIN % (
			x, y, L, I,
			p, p, L - 2 * p, hLista,
			p, p + hLista + p, L - 2 * p, hStare, mMic,
			p, yJos, lButon, hButon, mButon,
			p + lButon + p, yJos, lButon, hButon, mButon,
			p + 2 * (lButon + p), yJos, L - 4 * p - 2 * lButon, hButon, mMic,
		)

	# ------------------------------------------------------------ preparation and shutdown

	def _pregateste(self):
		self.fontTitlu, mTitlu = _font('HdsJurnalTitlu', 30)
		self.fontVersiune, _m = _font('HdsJurnalVersiune', 28)
		self.fontEticheta, mEticheta = _font('HdsJurnalEticheta', 24)
		self.fontText, mText = _font('HdsJurnalText', 26)
		self.c = dict((k, _culoare(k)) for k in CULORI)
		self['masura'].hide()
		self['ales'].hide()
		lista = self['lista']
		lista.l.setFont(0, self.fontTitlu)
		lista.l.setFont(1, self.fontVersiune)
		lista.l.setFont(2, self.fontEticheta)
		lista.l.setFont(3, self.fontText)
		self.inaltime = max(24, int(max(mTitlu, mText) * 1.45))
		lista.l.setItemHeight(self.inaltime)
		# cursor is visible: without it Up/Down would seem like dead keys (page changes only when the
		# unseen cursor exits it). Titles and continuation rows are not selectable, so they skip automatically.
		lista.selectionEnabled(True)
		try:
			self._aseazaAjutorul()
		except Exception as e:
			_jurnal('randul de ajutor: %s' % e)
		try:
			self.latime = lista.instance.size().width()
			self._randuriIntregi(lista)
			self.pePagina = lista.instance.size().height() // self.inaltime
		except Exception as e:
			_jurnal('marimea listei: %s' % e)
			self.latime = int(1744 * _factor())
			self.pePagina = 0
		# scroll bar and its margin are not part of the text width
		self.latime = max(200, self.latime - max(24, int(40 * _factor())))
		self.xEticheta = max(4, int(8 * _factor()))
		# type column: fits the longest type name in the interface language
		etichete = [J.eticheta_tradusa(fel) for fel in J.FELURI]
		masurate = [self._latimeText(e, self.fontEticheta) for e in etichete]
		if None in masurate:
			masurate = [int(len(e) * LATIME_SEMN * mEticheta) for e in etichete]
		self.lEticheta = max(90, int(self.latime * 0.125), max(masurate) + max(8, int(16 * _factor())))
		self.xText = self.xEticheta + self.lEticheta + max(6, int(12 * _factor()))
		self.semne = max(20, int((self.latime - self.xText) / (LATIME_SEMN * max(1, mText))))
		self.semneTitlu = max(16, int(self.latime / (LATIME_SEMN * max(1, mTitlu))))
		try:
			lista.onSelectionChanged.append(self._laSchimbareaCursorului)
		except Exception as e:
			_jurnal('urmarirea cursorului: %s' % e)
		self['stare'].setText(_('Se citește jurnalul versiunilor…'))
		self._citestePagina()

	def _aseazaAjutorul(self):
		"""The row that says which key closes the screen: over the state row, as wide as it, in ordinary text. Placed here for every
		theme: they keep it small, on the row of the buttons, where the green button now is."""
		from enigma import ePoint, gRGB
		lista, stare, ajutor = self['lista'].instance, self['stare'].instance, self['ajutor'].instance
		font, marime = _font('HdsJurnalAjutor', 28)
		h = int(marime * 1.5)
		x, y = stare.position().x(), stare.position().y() - h
		ajutor.setFont(font)
		ajutor.setForegroundColor(gRGB(self.c['text']))
		ajutor.resize(eSize(stare.size().width(), h))
		ajutor.move(ePoint(x, y))
		loc = y - lista.position().y()
		if lista.size().height() > loc:
			lista.resize(eSize(lista.size().width(), loc))

	def _citestePagina(self, complet=False):
		if self._citire is not None:
			self._citire.inchide()
		self._pauza = False
		self._continua = False
		self._citeste = True
		self._cat = complet
		if complet is False:
			self._facute = ()           # from the beginning (the first read, another language)
		self._inceput = time.monotonic()
		self.limba = _limba()
		self._citire = J.pregateste(self._primeste, limba=self.limba,
			curent=J.build_curent(), complet=complet, vazut=J.ultima_vazuta())

	def _randuriIntregi(self, lista):
		"""List is shortened to an integer number of rows: otherwise eListbox also draws the row that
		doesn't fit, cut in half at the bottom edge."""
		marime = lista.instance.size()
		cate = marime.height() // self.inaltime
		if cate > 0 and cate * self.inaltime != marime.height():
			lista.instance.resize(eSize(marime.width(), cate * self.inaltime))

	def _latimeText(self, text, font):
		"""Width of a text in the given font, in pixels, measured with the hidden label; None if it cannot."""
		if font is None:
			return None
		try:
			w = self['masura']
			w.instance.setFont(font)
			w.setText(text)
			return w.instance.calculateSize().width()
		except Exception:
			return None

	def _masuraSemnele(self, texte, font):
		pasi = self._masuraSemnelePasi(texte, font)
		while True:
			try:
				next(pasi)
			except StopIteration as gata:
				return gata.value

	def _masuraSemnelePasi(self, texte, font):
		"""Width of each character in texts (once per character): width of "x<char>x" minus that of "xx", i.e., exactly
		how much the character advances, and for space. Returns the text -> pixels function, or None if the label cannot
		measure (then it breaks by number of characters)."""
		if font is None:
			return None
		if id(font) not in self._semne:
			shared = _fontWidths(font)
			self._semne[id(font)] = (shared.copy(), shared)
		semne, shared = self._semne[id(font)]
		baza = semne.get(None)
		if not baza:
			baza = self._latimeText('xx', font)
			if not baza:
				return None
			semne[None] = shared[None] = baza
		for text in texte:
			for i, s in enumerate(text):
				if s not in semne:
					w = self._latimeText('x%sx' % s, font)
					if w is None:
						return None
					semne[s] = max(0, w - baza)
					if len(shared) < 256:
						shared[s] = semne[s]
					yield
				elif i % 256 == 0:
					yield
		medie = max(1, int(LATIME_SEMN * 26 * _factor()))

		def latime_text(t):
			if len(t) == 1:
				return semne.get(t, medie)
			return sum(semne.get(s, medie) for s in t)
		return latime_text

	def _primeste(self, lista, eroare):
		if self._inchis:
			return
		self._citeste = False
		if self.limba != _limba():
			self._citestePagina()
			return
		self._citit = time.monotonic()
		if lista is None and self._aratat:
			# what is on the screen stays; the older versions can be asked for again
			_jurnal('citirea versiunilor: %s' % eroare)
			self._vechi = self._spreVechi = False
			self._construieste(self._snapshot, decalat=True)
			return
		self._snapshot = lista
		self._construieste(lista if lista is not None else [], decalat=True)

	def _laInchidere(self):
		self._inchis = True
		if self._citire is not None:
			self._citire.inchide()
		if self._ceasDesen is not None:
			self._ceasDesen.stop()
		self._desen = None
		# both opened from menu, and shown alone at startup: after it has seen it, "what's new" starts from the currently
		# running version
		try:
			if self._aratat:
				J.retine_vazuta(self._buildAratat)
		except Exception as e:
			_jurnal('retinerea versiunii vazute: %s' % e)
		try:
			self['lista'].onSelectionChanged.remove(self._laSchimbareaCursorului)
		except Exception:
			pass

	# ------------------------------------------------------------ rows

	def _construieste(self, versiuni=None, decalat=False):
		if versiuni is None:
			versiuni = J.versiuni()
		self._desen = self._construiestePasi(versiuni)
		if decalat:
			from enigma import eTimer
			if self._ceasDesen is None:
				self._ceasDesen = eTimer()
				self._ceasDesen.callback.append(self._pasDesen)
			self._ceasDesen.start(1, True)
		else:
			for _pas in self._desen:
				pass
			self._desen = None

	def _construiestePasi(self, versiuni):
		curent = J.build_curent()
		vazut = J.ultima_vazuta()
		ruleaza = J.versiunea_care_ruleaza(versiuni, curent)
		meta = getattr(versiuni, 'meta', None)
		if meta is not None:
			cateNoi = sum(v['intrari'] for v in J.versiuni_noi(meta, vazut, curent))
		else:
			cateNoi = sum(len(v['intrari']) for v in J.versiuni_noi(versiuni, vazut, curent))
		sus, jos = J.sectiuni(versiuni, vazut, curent)
		totSus, totJos = J.sectiuni(meta, vazut, curent) if meta is not None else (sus, jos)
		# the first page stops at 24 entries: then the new versions are read whole; the older ones only if asked for
		self._continua = getattr(versiuni, 'partial', False) and (self._vechi or (self._cat is False and
			meta is not None and sum(v['intrari'] for v in totSus) > sum(len(v['intrari']) for v in sus)))
		r = []
		if not sus:
			r.append(('titlu', _('Jurnalul versiunilor nu este disponibil.')))
			r.append(('text', _('Fișierul cu ce s-a schimbat lipsește din această instalare.')))
		else:
			if len(totSus) == 1:
				# the title already says the version: its date stays on the same row, without a "0.1.6" row below
				r.append(('titlu', _('Ce e nou în versiunea %s') % sus[0]['versiune'], sus[0].get('data') or ''))
				for x in sus[0]['intrari']:
					r.append(('intrare', x))
					yield
			else:
				r.append(('titlu', _('Ce e nou de la ultima actualizare')))
				for v in sus:
					r.append(('versiune', v))
					for x in v['intrari']:
						r.append(('intrare', x))
						yield
			if jos and self._vechi:
				r.append(('gol',))
				r.append(('titlu', _('Versiunile de dinainte')))
				for v in jos:
					r.append(('versiune', v))
					for x in v['intrari']:
						r.append(('intrare', x))
						yield
		self.randuri = r
		self._buildAratat = curent
		stare = self._textStare(ruleaza, curent, cateNoi)
		yield from self._deseneazaPasi(r, stare, bool(versiuni), bool(totJos) and not self._vechi)

	def _semnRand(self, r):
		"""What a row of self.randuri shows, to know it again after another read"""
		if r[0] == 'intrare':
			return r[0], r[1]['fel'], J.text(r[1], self.limba)
		return (r[0], r[1]['build']) if r[0] == 'versiune' else r

	def _stareSiVerde(self, stare, vechi):
		self['stare'].setText(stare)
		self['key_green'].setText(_('Versiunile mai vechi') if vechi else '')

	def _deseneazaPasi(self, randuri, stare, disponibil, vechi=False):
		# Stop at an entry boundary so headings stay attached to their first row.
		self._latimeIntrare = self._latimeTitlu = None
		# Measure only complete blocks until the first viewport is filled.
		page = 0 if getattr(self, '_aratat', False) else getattr(self, 'pePagina', 0)
		# What is already in the list stays there: the rest is added below it, the cursor does not move.
		start = len(self._facute)
		if start > len(randuri) or any(semn != self._semnRand(r) for semn, r in zip(self._facute, randuri)):
			start = 0
		published = start > 0
		if published:
			self._stareSiVerde(stare, vechi)
			self._aratat = disponibil
		else:
			self._facute = []
		vechile = next((j for j, r in enumerate(randuri) if r[0] == 'gol'), len(randuri))      # where the older ones begin
		for i in range(start, len(randuri)):
			r = randuri[i]
			if r[0] in ('intrare', 'text'):
				t = J.text(r[1], self.limba) if r[0] == 'intrare' else r[1]
				self._latimeIntrare = yield from self._masuraSemnelePasi([t], getattr(self, 'fontText', None))
			elif r[0] == 'titlu':
				self._latimeTitlu = yield from self._masuraSemnelePasi([r[1]], getattr(self, 'fontTitlu', None))
			yield
			batch = 24 if not start and getattr(self, '_aratat', False) else 15
			if i + 1 < len(randuri) and (r[0] != 'intrare' or (not page and i - start < batch)):
				continue
			inainte = len(self._randuri) if start > 0 else 0
			yield from self._listaDesenataPasi(randuri[start:i + 1], start > 0)
			self._facute.extend(self._semnRand(x) for x in randuri[start:i + 1])
			if page and i + 1 < len(randuri) and len(self._randuri) < page:
				start = i + 1
				continue
			page = 0
			snapshot = getattr(self, '_snapshot', None)
			if hasattr(snapshot, 'actual') and not snapshot.actual():
				self._citeste = True
				self._citire.cere()
				return
			lista = self['lista']
			index = lista.getSelectionIndex() if getattr(self, '_ceasDesen', None) and self._aratat else 0
			if self._spreVechi and i > vechile:
				self._spreVechi = False
				alese = [j for j in range(inainte, len(self._randuri)) if self._randuri[j][0] is not None]
				index = alese[sum(1 for x in randuri[start:vechile] if x[0] == 'intrare')]
			self._luminata = None
			self._pauza = False
			lista.setList(self._randuri)
			if index > 0:
				lista.moveToIndex(min(index, len(self._randuri) - 1))
			self._laSchimbareaCursorului()
			if not published:
				published = True
				self._stareSiVerde(stare, vechi)
				if hasattr(self, '_citit'):
					now = time.monotonic()
					_jurnal('read=%.1f ms layout=%.1f ms total=%.1f ms' % (
						1000 * (self._citit - self._inceput), 1000 * (now - self._citit), 1000 * (now - self._inceput)))
				yield 'afisat'
				self._aratat = disponibil
			start = i + 1
			if getattr(self, '_ceasDesen', None) and (start < len(randuri) or self._continua):
				while not self._spreVechi and not self._aproapeDeFinal():
					yield 'pauza'
		if getattr(self, '_ceasDesen', None) and self._continua and not self._citeste:
			self._citestePagina(complet=True if self._vechi else J.NOI)

	def _aproapeDeFinal(self):
		return self['lista'].getSelectionIndex() + max(12, self.pePagina * 2) >= len(self._randuri)

	def _pasDesen(self):
		if self._inchis or self._desen is None:
			return
		if self.limba != _limba() and getattr(self, '_snapshot', None) is not None:
			self._aratat = False
			self._desen = None
			self._citestePagina()
			return
		inceput = time.monotonic()
		try:
			# Bound UI time without imposing a timer round trip per eight words.
			for _pas in range(256):
				rezultat = next(self._desen)
				if rezultat == 'pauza':
					self._pauza = True
					return
				if rezultat == 'afisat':
					break
				if time.monotonic() - inceput >= 0.008:
					break
		except StopIteration:
			self._desen = None
			self._ceasDesen.stop()
			return
		self._ceasDesen.start(1, True)

	def _textStare(self, ruleaza, curent, cateNoi):
		if ruleaza is not None:
			stare = _('Versiunea instalată: %s') % ruleaza['versiune']
			if ruleaza.get('data'):
				stare = '%s (%s)' % (stare, ruleaza['data'])
		elif curent:
			stare = _('Versiunea instalată nu este în jurnal.')
		else:
			stare = _('Versiunea instalată nu se poate citi.')
		if cateNoi:
			from Components.HdsImportSurse import ngettext
			noi = ngettext('%d intrare nouă pentru tine', '%d intrări noi pentru tine', cateNoi) % cateNoi
			stare = '%s · %s' % (stare, noi)
		return stare

	def _rupeText(self, text):
		return _rupe(text, self.semne, getattr(self, '_latimeIntrare', None), self.latime - self.xText)

	def _rupeTitlu(self, text, loc):
		tot = max(1, self.latime - self.xEticheta)
		return _rupe(text, self.semneTitlu * min(1.0, loc / float(tot)), getattr(self, '_latimeTitlu', None), loc)

	def _blocuri(self, randuri):
		for bloc in self._blocuriPasi(randuri):
			if bloc is not None:
				yield bloc

	def _rupePasi(self, text, titlu=False, loc=None):
		"""Same additive font calculation, without quadratic search on long words."""
		import re
		latime = getattr(self, '_latimeTitlu' if titlu else '_latimeIntrare', None)
		loc = loc if loc is not None else self.latime - self.xText
		if latime is None or loc <= 0:
			latime = len
			semne = self.semneTitlu * min(1.0, loc / float(max(1, self.latime - self.xEticheta))) if titlu else self.semne
			loc = max(8, int(semne))
		randuri, rand, lat = [], '', 0
		parcurse = 0
		spatiu = latime(' ')
		for match in re.finditer(r'\S+', text):
			cuvant = match.group()
			w = 0
			for s in cuvant:
				w += latime(s)
				parcurse += 1
				if parcurse % 128 == 0:
					yield
			inceput = 0
			while w > loc:
				if rand:
					randuri.append(rand)
					rand, lat = '', 0
				sfarsit, latBucata = inceput, 0
				while sfarsit < len(cuvant):
					pas = latime(cuvant[sfarsit])
					if sfarsit > inceput and latBucata + pas > loc:
						break
					latBucata += pas
					sfarsit += 1
					if (sfarsit - inceput) % 128 == 0:
						yield
				randuri.append(cuvant[inceput:sfarsit])
				inceput, w = sfarsit, w - latBucata
				yield
			cuvant = cuvant[inceput:]
			if not rand:
				rand, lat = cuvant, w
			elif lat + spatiu + w <= loc:
				rand, lat = '%s %s' % (rand, cuvant), lat + spatiu + w
			else:
				randuri.append(rand)
				rand, lat = cuvant, w
		if rand:
			randuri.append(rand)
		return randuri or ['']

	def _blocuriPasi(self, randuri):
		"""Rows grouped in blocks that do not break between pages: [(type, [drawn rows], continuations)]. A
		version header stays in the same block as its first entry; large title, with the first block below it."""
		lipit = []           # rows waiting to be attached to the next block (titles, version header)
		for r in randuri:
			fel = r[0]
			if fel == 'gol':
				yield 'gol', [[None]], []
			elif fel == 'titlu':
				data = r[2] if len(r) > 2 else ''
				loc = self.latime - self.xEticheta
				if data:
					loc = int(loc * 0.78)
				linii = yield from self._rupePasi(r[1], True, loc)
				for i, linie in enumerate(linii):
					lipit.append(self._randTitlu(linie, i == len(linii) - 1, data if i == 0 else ''))
					yield
			elif fel == 'versiune':
				lipit.append(self._randVersiune(r[1]))
			elif fel == 'text':
				linii = yield from self._rupePasi(r[1])
				desenate = []
				for linie in linii:
					desenate.append(self._randText(linie))
					yield
				yield 'text', lipit + desenate, []
				lipit = []
			else:
				intrare = r[1]
				linii = yield from self._rupePasi(J.text(intrare, self.limba))
				desenate, continuari = [], []
				for i, linie in enumerate(linii):
					desenate.append(self._randIntrare(intrare['fel'], linie, i == 0))
					if i > 0:
						continuari.append((i, intrare['fel'], linie))
					yield
				yield 'intrare', lipit + desenate, (len(lipit), continuari)
				lipit = []
		if lipit:
			yield 'titlu', lipit, []

	def _listaDesenata(self, randuri):
		for _pas in self._listaDesenataPasi(randuri):
			pass
		return self._randuri

	def _listaDesenataPasi(self, randuri, continua=False):
		"""List rows; continuations of each entry remain in self._continuations. With the page known, a block that no
		longer fits on a page starts on the next page; the empty row between parts is not placed at the beginning of
		a page."""
		rez = self._randuri[:] if continua else []
		continuari = self._continuari if continua else {}
		n = getattr(self, 'pePagina', 0)
		for bloc in self._blocuriPasi(randuri):
			if bloc is None:
				yield
				continue
			fel, desenate, extra = bloc
			if fel == 'gol':
				if n and len(rez) % n == 0:
					continue
				rez.extend(desenate)
				yield
				continue
			if n and len(desenate) <= n and (len(rez) % n) + len(desenate) > n:
				rez.extend([[None]] * (n - len(rez) % n))
			if fel == 'intrare':
				inainte, cont = extra
				prim = len(rez) + inainte
				if cont:
					continuari[prim] = [(prim + i, f, t) for i, f, t in cont]
			rez.extend(desenate)
			yield
		self._continuari = continuari
		self._randuri = rez

	def _randTitlu(self, text, ultim, data=''):
		c, h, w = self.c, self.inaltime, self.latime
		linie = max(2, h // 20)
		rand = [None, MultiContentEntryText(pos=(self.xEticheta, 0), size=(w - self.xEticheta, h - 2 * linie),
			font=0, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=text, color=c['titlu'], color_sel=c['titlu'])]
		if data:
			rand.append(MultiContentEntryText(pos=(int(w * 0.6), 0), size=(w - int(w * 0.6) - self.xEticheta,
				h - 2 * linie), font=2, flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER, text=data,
				color=c['eticheta'], color_sel=c['eticheta']))
		if ultim:
			rand.append(MultiContentEntryText(pos=(self.xEticheta, h - 2 * linie), size=(w - self.xEticheta, linie),
				font=0, text='', backcolor=c['linie'], backcolor_sel=c['linie']))
		return rand

	def _randVersiune(self, v):
		c, h, w = self.c, self.inaltime, self.latime
		lStanga = int(w * 0.6)
		return [None,
			MultiContentEntryText(pos=(self.xEticheta, 0), size=(lStanga, h), font=1,
				flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=v['versiune'],
				color=c['titlu'], color_sel=c['titlu']),
			MultiContentEntryText(pos=(lStanga, 0), size=(w - lStanga - self.xEticheta, h), font=2,
				flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER, text=v.get('data') or '',
				color=c['eticheta'], color_sel=c['eticheta']),
		]

	def _randText(self, text):
		"""a standalone note (not an entry): starts from the left margin, below the title, not from
		the entry text column"""
		c, h, w = self.c, self.inaltime, self.latime
		return [None, MultiContentEntryText(pos=(self.xEticheta, 0), size=(w - self.xEticheta, h), font=3,
			flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=text, color=c['text'], color_sel=c['text'])]

	def _randIntrare(self, fel, text, prima, luminat=False):
		"""A row of an entry. On the selected row (cursor, background #374EA1) the label and text are written white;
		continuations of the chosen entry (lit=True) receive the same background, so the entry is seen as a whole."""
		c, h, w = self.c, self.inaltime, self.latime
		culoare = c.get(fel, c['text'])
		# first row of an entry does not start with None, so it is selectable; continuations and titles do, so
		# Up/Down jump from entry to entry, not from row to row
		rand = [fel if prima else None]
		scris = c['pe_cursor'] if luminat else c['text']
		if luminat:
			rand.append(MultiContentEntryText(pos=(0, 0), size=(w + max(24, int(40 * _factor())), h), font=3,
				text='', backcolor=c['cursor'], backcolor_sel=c['cursor']))
		if prima:
			rand.append(MultiContentEntryText(pos=(self.xEticheta, 0), size=(self.lEticheta, h), font=2,
				flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=J.eticheta_tradusa(fel),
				color=culoare, color_sel=c['pe_cursor']))
		rand.append(MultiContentEntryText(pos=(self.xText, 0), size=(w - self.xText, h), font=3,
			flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=text, color=scris, color_sel=c['pe_cursor']))
		return rand

	def _laSchimbareaCursorului(self):
		"""Continuations of the chosen entry receive the cursor background; those of the previous one, the usual background. Rows
		are replaced on the spot in the list and only they are redrawn (invalidateEntry)."""
		lista = self['lista']
		try:
			ales = lista.getSelectionIndex()
		except Exception:
			return
		if getattr(self, '_pauza', False) and self._aproapeDeFinal():
			self._pauza = False
			self._ceasDesen.start(1, True)
		if self._buton is None:
			self._lumineaza(ales)
		elif ales != self._indexLista:
			self._alegeButon(None)          # the mouse chose a row

	def _lumineaza(self, ales):
		"""ales: the first row of the entry with the cursor; None = no entry (a button is chosen)"""
		lista = self['lista']
		if ales == self._luminata:
			return
		schimbate = []
		for prim, luminat in ((self._luminata, False), (ales, True)):
			for i, fel, text in self._continuari.get(prim, []):
				if 0 <= i < len(self._randuri):
					self._randuri[i] = self._randIntrare(fel, text, False, luminat)
					schimbate.append(i)
		self._luminata = ales
		for i in schimbate:
			try:
				lista.l.invalidateEntry(i)
			except Exception as e:
				_jurnal('redesenarea randului %d: %s' % (i, e))
				break

	# ------------------------------------------------------------ the buttons

	def hdsJosOcupat(self):
		"""For Components/HdsSagetiButoane.py: DOWN goes to the buttons from here"""
		return True

	def _textAjutor(self):
		taste = ' / '.join(self._taste)
		if self._buton == 'key_green':
			return '%s: %s' % (taste, _('Închide'))         # OK presses the chosen button
		return '%s · %s' % (_('OK sau %s: închide') % taste, _('Sus/Jos: intrarea următoare · Stânga/Dreapta: pagina'))

	def _alegeButon(self, nume):
		"""The arrows go to a button (its name) or back to the list (None)"""
		lista = self['lista']
		self._buton = nume
		self._indexLista = lista.getSelectionIndex()
		lista.selectionEnabled(nume is None)
		self._lumineaza(None if nume else self._indexLista)
		self['ajutor'].setText(self._textAjutor())
		try:
			self._deseneazaAles()
		except Exception as e:
			_jurnal('butonul ales: %s' % e)
		cititor = getattr(getattr(self, 'session', None), 'hdsCititor', None)
		if nume and cititor is not None and cititor.activ.value:
			cititor._spune(self[nume].text)

	def _elementButon(self, nume):
		"""What draws the text of a button: the component, or the renderer of its source (not the narrow colour sign next to it)"""
		comp = self[nume]
		gasite = [c for c in [comp] + list(self.renderer) if (c is comp or getattr(c, 'source', None) is comp)
			and getattr(c, 'instance', None) is not None]
		return max(gasite, key=lambda c: c.instance.size().width(), default=None)

	def _deseneazaAles(self):
		"""The chosen button is drawn over itself, on a full background in its colour, with a white border: what the other screens show"""
		ales = self['ales']
		element = self._elementButon(self._buton) if self._buton else None
		if element is None:
			ales.hide()
			return
		from enigma import ePoint, gRGB
		buton, desen = element.instance, ales.instance
		gros = max(2, int(3 * _factor()))
		loc = gros + max(4, int(6 * _factor()))        # to the left of the text, inside the border
		mijloc = dict(element.skinAttributes or ()).get('halign') == 'center'
		desen.setFont(buton.getFont())
		desen.setNoWrap(1)
		desen.setVAlign(desen.alignCenter)
		desen.setHAlign(desen.alignCenter if mijloc else desen.alignLeft)
		desen.setPadding(0 if mijloc else loc, 0, 0, 0)
		desen.setBackgroundColor(gRGB(FUNDAL_ALES[self._buton]))
		desen.setForegroundColor(gRGB(ALB))
		desen.setWidgetBorderColor(gRGB(ALB))
		desen.setWidgetBorderWidth(gros)
		desen.setZPosition(5)
		x, y = buton.position().x(), buton.position().y()
		stanga = 0 if mijloc else min(x, loc)
		desen.resize(eSize(buton.size().width() + stanga, buton.size().height()))
		desen.move(ePoint(x - stanga, y))
		ales.setText(self[self._buton].text)
		ales.show()

	def _laCapat(self):
		"""True on the last entry, once everything asked for is drawn: a list that still grows is not at its end"""
		if self._citeste or self._desen is not None:
			return False
		index = self['lista'].getSelectionIndex()
		return not any(r[0] is not None for r in self._randuri[index + 1:])

	def _altButon(self, pas):
		nume = [n for n in BUTOANE if self[n].text]
		if len(nume) > 1:
			self._alegeButon(nume[(nume.index(self._buton) + pas) % len(nume)])

	# ------------------------------------------------------------ keys

	def _nimic(self):
		pass

	def keySus(self):
		if self._buton is not None:
			self._alegeButon(None)
		else:
			self['lista'].up()

	def keyJos(self):
		if self._buton is not None:
			return
		if self._laCapat():
			self._alegeButon('key_red')
		else:
			self['lista'].down()

	def keyJosTinut(self):
		"""DOWN held stops at the last entry; only a new press goes to the buttons"""
		if self._buton is None and not self._laCapat():
			self['lista'].down()

	def keyStanga(self):
		if self._buton is not None:
			self._altButon(-1)
		else:
			self['lista'].pageUp()

	def keyDreapta(self):
		if self._buton is not None:
			self._altButon(1)
		else:
			self['lista'].pageDown()

	def keyOk(self):
		if self._buton == 'key_green':
			self.keyVerde()
		else:
			self.close()

	def keyVerde(self):
		"""The older versions, below the new ones; the cursor goes to the first of them"""
		if not self['key_green'].text:
			return
		self._vechi = self._spreVechi = True
		self['key_green'].setText('')
		if self._buton is not None:
			self._alegeButon(None)
		self['stare'].setText(_('Se citește jurnalul versiunilor…'))
		if getattr(self._snapshot, 'partial', False):
			self._citestePagina(complet=True)
		else:
			self._construieste(self._snapshot, decalat=True)
