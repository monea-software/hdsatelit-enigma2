# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Channel editor logic on the TV (Screens/HdsEditorCanale.py), without anything from enigma: tested on PC
(tests/test_editor_canale_tv_logica.py).

The screen has two columns: SOURCE (left: all channels, satellites, providers, search) and BOUQUET (right: bouquet
list, then entries of a bouquet). Four modes, always shown on screen: BROWSE -
  arrows select the row; OK takes the channel (in bouquet: for moving; in source: adds it to the bouquet);
  SELECT - OK checks / unchecks the row and moves down; colored buttons work on checked ones;
  MOVE - taken rows ("in hand") move through the bouquet with arrows, CH+/CH- and digits; OK drops them, EXIT puts
               them back; the new order is visible on screen before it is made (a single change upon dropping);
  COPY - same, but taken rows are copies (from source or another bouquet), and the original remains.

Here: table of colored buttons by mode and column, hint text, digits for position (like channel changing:
they accumulate and apply after a pause or at OK), order with the moved block, checks (and range checking,
for Shift), keyboard keys put in the receiver (Ctrl and Shift remembered, shortcuts as in the web editor) and
letters for direct writing in search."""

RASFOIRE = 'rasfoire'
MUTA = 'muta'
COPIAZA = 'copiaza'
SELECTEAZA = 'selecteaza'
# order of the mode row on screen
MODURI = (RASFOIRE, MUTA, COPIAZA, SELECTEAZA)
SURSA = 0
BUCHET = 1


def _(text):
	"""Image translation (builtins._ set by Components/Language.py); on PC, in tests, text as is."""
	try:
		import builtins
		f = builtins.__dict__.get('_')
	except Exception:
		f = None
	if f is None or f is _:
		return text
	return f(text)


def N_(text):
	"""Text to be translated later (msgid found by xgettext), returned as is."""
	return text


NUME_MOD = {
	RASFOIRE: N_('Răsfoire'),
	MUTA: N_('Mută'),
	COPIAZA: N_('Copiază'),
	SELECTEAZA: N_('Selectează'),
}

# ---------------------------------------------------------------- colored keys

# (action, text) for red, green, yellow, blue; the screen links the action to its function. The words are
# the same as in the web editor (API.md, "Action names"): Add, Move, Move to..., Copy to..., Delete, Select
# all / Deselect all.
_TASTE_MUTA = (('pune_inapoi', N_('Pune înapoi')), ('lasa', N_('Lasă aici')),
	('capat', N_('La început / la sfârșit')), ('alt_buchet', N_('Mută în…')))
_TASTE_COPIAZA = (('pune_inapoi', N_('Renunță')), ('lasa', N_('Lasă aici')),
	('capat', N_('La început / la sfârșit')), ('alt_buchet', N_('Copiază în…')))
_TASTE_SELECTIE_SURSA = (('debifeaza_tot', N_('Deselectează tot')), ('adauga', N_('Adaugă')),
	('gata', N_('Acțiuni')), ('bifeaza_tot', N_('Selectează tot')))
_TASTE_SELECTIE_BUCHET = (('scoate', N_('Șterge')), ('muta', N_('Mută')),
	('gata', N_('Acțiuni')), ('copiaza', N_('Copiază în…')))
_TASTE_SURSA = (('sursa', N_('Sursa')), ('buchetele', N_('Buchetele')),
	('selecteaza', N_('Selectează')), ('filtre', N_('Filtre')))
_TASTE_RADACINA = (('sursa', N_('Sursa')), ('buchet_nou', N_('Buchet nou')),
	('selecteaza', N_('Selectează')), ('filtre', N_('Filtre')))
_TASTE_BUCHET = _TASTE_SURSA
_TASTE_CITIRE = (('', ''), ('', ''), ('', ''), ('', ''))


def taste_colorate(mod, coloana, radacina=False, numai_citire=False):
	"""(action, msgid) for the four colored buttons, by mode and column. root: bouquet column shows the bouquet
	list. numai_citire: list is open elsewhere (web interface) and nothing changes; only buttons that do
	not change remain (source, filters)."""
	if mod == MUTA:
		return _TASTE_MUTA
	if mod == COPIAZA:
		return _TASTE_COPIAZA
	if mod == SELECTEAZA:
		return _TASTE_SELECTIE_SURSA if coloana == SURSA else _TASTE_SELECTIE_BUCHET
	if coloana == SURSA:
		if numai_citire:
			return (_TASTE_SURSA[0], ('', ''), ('', ''), _TASTE_SURSA[3])
		return _TASTE_SURSA
	if numai_citire:
		return _TASTE_CITIRE
	return _TASTE_RADACINA if radacina else _TASTE_BUCHET


def indiciu(mod, coloana, pe_dosar=False, radacina=False, cifre='', numai_citire=False):
	"""Hint row below columns: what OK, arrows, and digits do now (msgid, untranslated)."""
	if cifre:
		return None   # screen shows the written position (text_cifre)
	if numai_citire:
		return N_('Lista e deschisă acum în interfața web: aici doar o poți privi.')
	if mod == MUTA:
		return N_('Sus / Jos mută rândurile · cifrele: poziția · OK le lasă aici · EXIT le pune înapoi')
	if mod == COPIAZA:
		return N_('Sus / Jos alege locul · cifrele: poziția · OK pune copia aici · EXIT renunță')
	if mod == SELECTEAZA:
		return N_('Selectează')
	if coloana == SURSA:
		if pe_dosar:
			return N_('OK deschide · Stânga / Dreapta: coloana · cifrele scriu numele · HELP ajutor')
		return N_('OK bifează sau debifează')
	if radacina:
		return N_('OK deschide buchetul · Stânga / Dreapta: coloana · < anulează · > refă · HELP ajutor')
	if pe_dosar:
		return N_('OK deschide · cifrele: poziția · < anulează · > refă · HELP ajutor')
	return N_('OK bifează sau debifează')


# ---------------------------------------------------------------- digits for position

CIFRE_MAXIM = 5
PAUZA_CIFRE_MS = 1500


class Cifre(object):
	"""Position written with digits, like channel changing: digits accumulate (at most CIFRE_MAXIM) and apply after
	PAUZA_CIFRE_MS without another digit or at OK. "0" alone is not a position (positions start from 1)."""

	def __init__(self):
		self.text = ''

	def apasa(self, cifra):
		"""Add digit (0-9). -> current text."""
		c = str(int(cifra) % 10)
		if not self.text and c == '0':
			return self.text
		if len(self.text) < CIFRE_MAXIM:
			self.text += c
		return self.text

	def ia(self):
		"""Written position (from 1) and clearing, or None when nothing is written."""
		t, self.text = self.text, ''
		return int(t) if t else None

	def goleste(self):
		self.text = ''


def text_cifre(cifre):
	"""Text shown while writing the position (msgid with %s)."""
	return _('Poziția: %s') % (cifre + '_')


def pozitie_in_lista(pozitie, n):
	"""Position written by the user (from 1) -> row index (from 0), at most the last one; None for an empty list."""
	if n <= 0 or pozitie is None:
		return None
	return max(0, min(int(pozitie) - 1, n - 1))


# ---------------------------------------------------------------- block held in hand (MOVE, COPY)

def ordine_cu_bloc(n, bloc, la):
	"""MOVE: order of rows on screen (old indices) with the block placed at `la`. n = how many rows the list has; block
	= taken indices (in their order from the list); at = how many remaining rows stand before the block (0 .. n-len(block))."""
	luate = set(bloc)
	rest = [i for i in range(n) if i not in luate]
	la = max(0, min(int(la), len(rest)))
	return rest[:la] + sorted(luate) + rest[la:]


def loc_initial(bloc):
	"""MOVE: starting place of the block = how many untaken rows stand before the first taken row (the block seems to
	stay in place until the first arrow)."""
	if not bloc:
		return 0
	prim = min(bloc)
	luate = set(bloc)
	return sum(1 for i in range(prim) if i not in luate)


def maxim_loc(n, k, copie):
	"""Largest place of the block: at MOVE after the n-k remaining rows, at COPY after all n rows."""
	return n if copie else max(0, n - k)


def muta_loc(la, pas, n, k, copie):
	"""Place of the block after a step (+/-1 or a page), between 0 and maxim_loc."""
	return max(0, min(int(la) + int(pas), maxim_loc(n, k, copie)))


def muta_loc_circular(la, pas, n, k, copie):
	"""Like muta_loc, for an Up / Down button pressed: from the first place Up leads to the last, from the last Down leads to the first."""
	maxim = maxim_loc(n, k, copie)
	nou = int(la) + int(pas)
	if nou < 0:
		return maxim
	return 0 if nou > maxim else nou


def rand_circular(i, pas, n):
	"""Row after an Up / Down button pressed, in a list of n rows, with wrapping from one end to the other."""
	return (int(i) + int(pas)) % n if n else 0


def loc_capat(la, n, k, copie):
	"""Yellow button in MOVE / COPY: to the beginning; if already there, to the end."""
	return maxim_loc(n, k, copie) if la == 0 else 0


def loc_din_pozitie(pozitie, n, k, copie):
	"""Written position (from 1) of the first row of the block -> block place."""
	if pozitie is None:
		return None
	return max(0, min(int(pozitie) - 1, maxim_loc(n, k, copie)))


def tinta_operatie(n, bloc, la, copie):
	"""Place to give to the common part upon dropping: index of the row from the previous list before which the rows are placed. At
	COPY the list loses nothing, so the place is exactly `la`. At MOVE the place is in the list without the taken rows."""
	return int(la)


def schimbat(n, bloc, la, copie):
	"""False when dropping changes nothing (MOVE with the block in its place, and taken rows were in order)."""
	if copie:
		return bool(bloc)
	return ordine_cu_bloc(n, bloc, la) != list(range(n))


# ---------------------------------------------------------------- checkboxes

class Bife(object):
	"""Checked rows of a column, by their key (the same key remains checked even after filtering). anchor: the row
	from which range checking starts (Shift + click, Shift + arrow)."""

	def __init__(self):
		self.chei = set()
		self.ordine = []    # checking order (for the taken block: order from the list, not this)
		self.ancora = None

	def __len__(self):
		return len(self.chei)

	def __contains__(self, cheie):
		return cheie in self.chei

	def comuta(self, cheie):
		"""Check or uncheck. -> True if currently checked."""
		self.ancora = cheie
		if cheie in self.chei:
			self.chei.discard(cheie)
			self.ordine = [c for c in self.ordine if c != cheie]
			return False
		self.chei.add(cheie)
		self.ordine.append(cheie)
		return True

	def pune(self, cheie, da=True):
		if da and cheie not in self.chei:
			self.chei.add(cheie)
			self.ordine.append(cheie)
		elif not da and cheie in self.chei:
			self.chei.discard(cheie)
			self.ordine = [c for c in self.ordine if c != cheie]

	def interval(self, chei_lista, i_ancora, i):
		"""Check rows between anchor and i (inclusive), from the keys of the list on screen."""
		if i_ancora is None:
			i_ancora = i
		a, b = sorted((i_ancora, i))
		for c in chei_lista[a:b + 1]:
			self.pune(c, True)

	def toate(self, chei_lista):
		for c in chei_lista:
			self.pune(c, True)

	def goleste(self):
		self.chei = set()
		self.ordine = []
		self.ancora = None

	def pastreaza(self, chei_existente):
		"""Remove checks of rows that no longer exist (after a change or undo)."""
		ex = set(chei_existente)
		self.chei &= ex
		self.ordine = [c for c in self.ordine if c in ex]
		if self.ancora not in ex:
			self.ancora = None

	def indici(self, chei_lista):
		"""Indices of checked rows, in list order."""
		return [i for i, c in enumerate(chei_lista) if c in self.chei]


# ---------------------------------------------------------------- tastatura pusa in receptor

# Linux codes (linux/input.h); eRCMapper translates before Enter = OK, Esc = EXIT, F1-F4 = colors, F5 = MENU
KEY_ESC, KEY_BACKSPACE, KEY_TAB, KEY_ENTER, KEY_SPACE = 1, 14, 15, 28, 57
KEY_LEFTCTRL, KEY_RIGHTCTRL, KEY_LEFTSHIFT, KEY_RIGHTSHIFT, KEY_LEFTALT, KEY_RIGHTALT = 29, 97, 42, 54, 56, 100
KEY_HOME, KEY_UP, KEY_PAGEUP, KEY_LEFT, KEY_RIGHT, KEY_END, KEY_DOWN, KEY_PAGEDOWN = 102, 103, 104, 105, 106, 107, 108, 109
KEY_INSERT, KEY_DELETE = 110, 111
KEY_A, KEY_C, KEY_S, KEY_V, KEY_X, KEY_Y, KEY_Z = 30, 46, 31, 47, 45, 21, 44
KEY_GREEN = 399
KEY_HELP = 138
FLAG_APASAT, FLAG_ELIBERAT, FLAG_REPETAT = 0, 1, 2
CTRL = frozenset((KEY_LEFTCTRL, KEY_RIGHTCTRL))
SHIFT = frozenset((KEY_LEFTSHIFT, KEY_RIGHTSHIFT))

# letter of each key (usual layout, QWERTY), for the first letter written directly in search: after it, the keyboard
# switches to text mode and letters come with the chosen keyboard layout
LITERE = {16: 'q', 17: 'w', 18: 'e', 19: 'r', 20: 't', 21: 'y', 22: 'u', 23: 'i', 24: 'o', 25: 'p', 30: 'a', 31: 's',
	32: 'd', 33: 'f', 34: 'g', 35: 'h', 36: 'j', 37: 'k', 38: 'l', 44: 'z', 45: 'x', 46: 'c', 47: 'v', 48: 'b', 49: 'n',
	50: 'm'}


class Modificatori(object):
	"""Ctrl and Shift held down. eActionMap loses the release of Ctrl when another key came between press and
	release (action.cpp: key release is sent only if it was the last pressed), so the true state is read, when
	possible, from the kernel (read() -> set of codes currently pressed on keyboards, or None); without it
	(emulator, keys sent from program) Ctrl / Shift hold only until the next key (consume())."""

	def __init__(self, citeste=None):
		self.ctrl = set()
		self.shift = set()
		self.citeste = citeste

	def tasta(self, cod, flag):
		"""-> True if the key is Ctrl or Shift (remembered here, has no other meaning)."""
		for grup, multime in ((CTRL, self.ctrl), (SHIFT, self.shift)):
			if cod in grup:
				if flag == FLAG_ELIBERAT:
					multime.discard(cod)
				else:
					multime.add(cod)
				return True
		return False

	def _apasate(self):
		if self.citeste is None:
			return None
		try:
			return self.citeste()
		except Exception:
			return None

	@property
	def are_ctrl(self):
		a = self._apasate()
		return bool(a & CTRL) if a is not None else bool(self.ctrl)

	@property
	def are_shift(self):
		a = self._apasate()
		return bool(a & SHIFT) if a is not None else bool(self.shift)

	def consuma(self):
		"""After a key (or click) that used modifiers: without the kernel state, they no longer hold."""
		if self._apasate() is None:
			self.goleste()

	def goleste(self):
		self.ctrl = set()
		self.shift = set()


def scurtatura(cod, ctrl=False, shift=False):
	"""Action of a keyboard key in the editor (same as in the web editor), or None (key goes further to
	action maps, like from remote control: arrows without modifiers, digits, Enter = OK, Esc = EXIT)."""
	if ctrl:
		return {
			KEY_C: 'copiaza', KEY_X: 'taie', KEY_V: 'lipeste', KEY_Z: 'reface' if shift else 'anuleaza',
			KEY_Y: 'reface', KEY_A: 'bifeaza_tot', KEY_S: 'salveaza', KEY_UP: 'muta_sus', KEY_DOWN: 'muta_jos',
			KEY_HOME: 'inceput', KEY_END: 'sfarsit',
		}.get(cod)
	if shift:
		return {KEY_UP: 'bifeaza_sus', KEY_DOWN: 'bifeaza_jos', KEY_TAB: 'coloana', KEY_DELETE: 'scoate'}.get(cod)
	return {
		KEY_DELETE: 'scoate', KEY_TAB: 'coloana', KEY_PAGEUP: 'pagina_sus', KEY_PAGEDOWN: 'pagina_jos',
		KEY_HOME: 'inceput', KEY_END: 'sfarsit',
	}.get(cod)


def litera(cod):
	"""Letter of a key (without modifiers), for direct writing in search, or None."""
	return LITERE.get(cod)


# ---------------------------------------------------------------- clipboard (Ctrl+C / Ctrl+X / Ctrl+V)

class Clipboard(object):
	"""What was copied or cut with the keyboard: references (from source or bouquet), bouquet they come from and if it is
	a cut (upon pasting rows move from their bouquet, not copied). Remains as long as the editor is open."""

	def __init__(self):
		self.refs = []
		self.din_buchet = None
		self.indici = []
		self.taiere = False

	def pune(self, refs, din_buchet=None, indici=(), taiere=False):
		self.refs = list(refs)
		self.din_buchet = din_buchet
		self.indici = list(indici)
		self.taiere = bool(taiere and din_buchet is not None)

	def gol(self):
		return not self.refs

	def dupa_lipire(self):
		"""After a paste of a cut, what was cut is not pasted again (rows moved)."""
		if self.taiere:
			self.refs = []
			self.indici = []
			self.din_buchet = None
			self.taiere = False


# ---------------------------------------------------------------- status texts

def _forma_ro(unu, multe, n):
	try:
		import builtins
		f = getattr(getattr(builtins.__dict__.get('_'), '__self__', None), 'ngettext', None)
		if f is not None:
			return f(unu, multe, n)
	except Exception:
		pass
	return unu if n == 1 else multe


def ngettext(unu, multe, n):
	"""Translated plural (Components/HdsPlural: in ro.po singular with letters, "o schimbare", and plural without "de"); on
	PC, the Romanian form. The name is the one known by xgettext."""
	try:
		from Components.HdsPlural import ngettext as plural
	except ImportError:
		return _forma_ro(unu, multe, n)
	return plural(unu, multe, n)


def text_nesalvate(n):
	""""3 unsaved changes"; empty at 0."""
	if not n:
		return ''
	return ngettext('%d schimbare nesalvată', '%d schimbări nesalvate', n) % n


def text_bifate(n):
	""""2 checked rows"; empty at 0."""
	if not n:
		return ''
	return ngettext('%d rând bifat', '%d rânduri bifate', n) % n


def text_canale(n):
	""""24 channels" (number of a bouquet or source)."""
	return ngettext('%d canal', '%d canale', n) % n


# ---------------------------------------------------------------- location of the channel list from where the editor is opened

# position from cable and terrestrial references (namespace >> 16), with their names from the common part
POZITII_SPECIALE = {0xFFFF: 'cablu', 0xEEEE: 'terestru'}


def loc_din_radacina(cale):
	"""Location of the channel list (its root, as reference text) in the editor: ('bouquet', file), ('provider', name),
	('satellite', position), ('satellites',), ('providers',), ('all',) or None. position = namespace >> 16, as in
	list requests (0..3599; 0xFFFF cable, 0xEEEE terrestrial). Providers of a satellite (its folder) give the satellite."""
	import re
	t = cale or ''
	m = re.search(r'FROM BOUQUET "([^"]+)"', t)
	if m:
		return ('buchet', m.group(1))
	m = re.search(r'\(provider == "((?:[^"\\]|\\.)*)"\)', t)
	if m:
		return ('furnizor', m.group(1))
	m = re.search(r'\(satellitePosition == (-?\d+)\)', t)
	if m:
		return ('satelit', int(m.group(1)))
	if 'FROM SATELLITES' in t:
		return ('sateliti',)
	if 'FROM PROVIDERS' in t:
		return ('furnizori',)
	if '(type ==' in t and 'ORDER BY' in t:
		return ('toate',)
	return None


def pozitie_din_ns(n):
	"""Position from reference (namespace >> 16) -> common part position (int or "cable" / "terrestrial")."""
	return POZITII_SPECIALE.get(n, n)


# ---------------------------------------------------------------- search result order

# editor filter group in filter selection (Screens/HdsEditorCanaleUnelte.FILTRE_EDITOR); not a search
# index group
FILTRU_EDITOR = 'hds_editor'


def cuvinte_simple(text):
	"""Words of a name for comparison: lowercase, no diacritics, only letters, digits and "+"."""
	import re
	import unicodedata
	t = u''.join(c for c in unicodedata.normalize('NFKD', text or u'') if not unicodedata.combining(c)).lower()
	return re.sub(r'[^0-9a-z+]+', ' ', t).split()


def decodeaza(text):
	"""%xx from a reference (stream address), as eServiceReference::decode."""
	import re
	return re.sub(r'%([0-9A-Fa-f]{2})', lambda m: chr(int(m.group(1), 16)), text or '')


def e_referinta(text):
	"""Text is a service reference (1:0:19:2B66:3F3:1:C00000:0:0:0:), not a name."""
	import re
	return bool(re.match(r'^\d+:\d+:[0-9A-Fa-f]+(:[0-9A-Fa-f]*){7}:', (text or '').strip()))


def _simplu_tipar(text):
	import re
	import unicodedata
	t = u''.join(c for c in unicodedata.normalize('NFKD', text or u'') if not unicodedata.combining(c)).lower()
	return u' '.join(re.sub(r'[^0-9a-z+*?]+', ' ', t).split())


def potrivire_tipar(nume, tipar):
	""""*" = any number of signs, "?" = one, on the whole name (no diacritics and uppercase): "*sport" = ends with sport,
	"pro*" = starts with pro, "?tv" = three signs with tv at the end."""
	import fnmatch
	return fnmatch.fnmatchcase(u' '.join(cuvinte_simple(nume)), _simplu_tipar(tipar))


def aproape(a, b):
	"""Two words at a single mistake: one changed, missing, extra letter or two neighbors swapped between them."""
	if a == b:
		return True
	la, lb = len(a), len(b)
	if abs(la - lb) > 1:
		return False
	if la == lb:
		dif = [i for i in range(la) if a[i] != b[i]]
		if len(dif) == 1:
			return True
		return len(dif) == 2 and dif[1] == dif[0] + 1 and a[dif[0]] == b[dif[1]] and a[dif[1]] == b[dif[0]]
	if la > lb:
		a, b = b, a
	# b are o litera in plus
	i = 0
	while i < len(a) and a[i] == b[i]:
		i += 1
	return a[i:] == b[i + 1:]


MIN_TOLERANT = 4            # shorter words are searched exactly


def _aproape_in(w, text):
	"""A piece of text (pasted name, no spaces) at a single word mistake w: "sprot" in "eurosport"."""
	n = len(w)
	for lung in (n, n - 1, n + 1):
		if lung < 1:
			continue
		for i in range(0, len(text) - lung + 1):
			bucata = text[i:i + lung]
			# first letter is the written one (or first two swapped): without it, "sprot" would find "prot" from Pro TV
			if (bucata[0] == w[0] or bucata[:2] == w[1::-1]) and aproape(w, bucata):
				return True
	return False


def cauta_tolerant(canale, text, nume=lambda c: getattr(c, 'nume', '')):
	"""Channels whose names have each searched word, with one mistake in words of MIN_TOLERANT+ letters, anywhere in the
	name ("sprot" finds "Sport 1" and "Eurosport", "eurosprt" finds "Eurosport")."""
	q = cuvinte_simple(text)
	if not q:
		return []
	rez = []
	for c in canale:
		cuv = cuvinte_simple(nume(c))
		if not cuv:
			continue
		lipit = u''.join(cuv)
		bun = True
		for w in q:
			if w in lipit:
				continue
			if len(w) < MIN_TOLERANT:
				bun = False
				break
			if not _aproape_in(w, lipit):
				bun = False
				break
		if bun:
			rez.append(c)
	return rez


def ordine_cautare(canale, text, nume=lambda c: getattr(c, 'nume', '')):
	"""Search results with names starting with the text first, then those with a word starting with it, then
	the rest (names that only contain it, provider, SID, frequency); in each group the received order remains."""
	q = cuvinte_simple(text)
	if not q:
		return list(canale)
	lipit = u''.join(q)

	def rang(c):
		cuv = cuvinte_simple(nume(c))
		if u''.join(cuv).startswith(lipit):
			return 0
		if any(w.startswith(q[0]) for w in cuv):
			return 1
		return 2
	return sorted(canale, key=rang)
