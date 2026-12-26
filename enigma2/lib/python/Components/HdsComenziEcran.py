# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsComenziEcran.py (TEL2312A, Eduard 23.12.2026 19:01): every command of the open screen, with only the few keys of an Android box remote
# (arrows, OK, Back, Menu, Home) or of a gamepad.
#
# The list of the commands of the screen (Screens/HdsComenziEcran.py) is opened by:
# - MENU of a remote, on any screen. What the screen has on MENU is the first row, already chosen: MENU, OK = the main menu at the TV, the menu of
#   the channel list... In a film the subtitle and the sound come first;
# - Home (the house key; HOME, PS or Xbox on a gamepad): the main menu at the TV and in a film, the list on any other screen;
# - OK held (~0,6 s), at the TV and in a film;
#   A screen that has nothing but its own menu (the menus): Home opens that one, so a gamepad without a menu button reaches it too;
# - KEY_OPTION, on any screen: the left stick of a gamepad pressed. Only a shortcut: nothing may be reached from it alone.
# A gamepad has MENU only when it has the small button for it (Components/HdsControlere.py; START is play / pause): otherwise Home and OK held are its
# way. The hints name the button it really has.
# OK on a row SENDS THE KEY to the screen, as from a whole remote (press and release, or held): the keys changed by the person, the pairs press /
# long / release and the maps of the plugins work without anything new. MENU or Home again closes the list.
# Why not OK held everywhere: a screen acts at the press of OK; to know that it is held, the press would have to wait for the release, which the
# infrared gives after ~235 ms.
#
# What a row is called, in this order: the text of the coloured button seen on the screen; the meaning of the key kept by HdsTasteRapide (TV, film,
# channel list, guide, recordings, with the choices of the person); the help text of the action (HelpableActionMap); NUME below; the name of the
# key. A NEW SCREEN has nothing to do: a help text on each action, HelpableActionMap(self, "ColorActions", {"red": (self.f, _("Delete"))}), is
# enough (teste/test_tel2312a_comenzi.py fails for a command without a name). A screen can also give its own rows or refuse the list:
#   def hdsComenzi(self): return [(_("Text"), self.function)]      # rows put first, for what is on no key
#   hdsFaraComenzi = True                                          # MENU and Home go to the screen as before
#
# Speed (RBX2212A, the HK1 RBOX R1 at 1 GHz: 492 ms at the first opening): the window is made once, before the interface is shown, and kept; the
# rows of the screen in front are gathered in slices a moment after the last key (_Receptor.dupaTasta), so the press only shows them.
#
# On a receiver with a whole remote nothing is bound: only the keys that come from a gamepad (HdsControlere) open the list there.
#
# No enigma2 import when loaded: tested on the PC (teste/test_tel2312a_comenzi.py).
import time
import weakref

try:
	_
except NameError:
	def _(text):
		return text


def N_(text):
	"""Marker for xgettext; the texts are translated when used."""
	return text


PRIORITATE = -0x7FFFFFFC      # like HdsSagetiButoane, bound after it: a chosen coloured button keeps OK
APASARE, ELIBERARE, REPETARE, LUNGA, SEMN = 0, 1, 2, 3, 4
KEY_OK, KEY_ENTER, KEY_MENU, KEY_ACASA, KEY_COMENZI = 352, 28, 139, 172, 357      # the last one: KEY_OPTION, on no remote of ours
TASTELE_LISTEI = (KEY_OK, KEY_ENTER, KEY_MENU, KEY_ACASA, KEY_COMENZI)
TINUT_S = 0.45                # OK held: the first repeat after this long (the infrared repeats from 0,5 s, a gamepad from 0,4 s)
PREGATIRE_MS = 250            # after the last key: the rows of the screen in front are made ready
PRIVESTE_MS, PRIVESTE_S = 1000, 60      # then a look now and then: a film comes in front by itself, long after the key that asked for it
INDICIU_DE_ORI, INDICIU_MS, INDICIU_DUPA_MS = 4, 5000, 1200
# TV boxes whose remote has only a few keys, whatever else it can send (the Mecool K5 has colours, but no PLAY, STOP, TEXT)
CUTII = ("hk1box", "hk1rboxr1", "mecoolk5", "x96mini")

# The keys of a whole remote, in the order of the list. (name in HdsTasteRapide, code, name shown when nothing else is known)
TASTE = (
	("red", 398, N_("Roșu")), ("green", 399, N_("Verde")), ("yellow", 400, N_("Galben")), ("blue", 401, N_("Albastru")),
	("subtitle", 370, "SUBTITLE"), ("audio", 392, "AUDIO"), ("info", 358, "INFO"), ("epg", 365, "EPG"),
	("play", 207, "PLAY"), ("pause", 119, "PAUSE"), ("playpause", 164, "PLAY/PAUSE"), ("stop", 128, "STOP"),
	("rewind", 168, "<<"), ("forward", 208, ">>"), ("previous", 412, "<"), ("next", 407, ">"),
	("previoussong", 165, "|<<"), ("nextsong", 163, ">>|"),
	("channelup", 402, "CH+"), ("channeldown", 403, "CH-"),
	("video", 393, "PVR"), ("pvr", 366, "PVR"), ("record", 167, "REC"), ("fav", 364, "FAV"), ("text", 388, "TEXT"),
	("list", 395, "LIST"), ("timer", 359, "TIMER"), ("recall", 158, "RECALL"), ("last", 405, "LAST"),
	("tv", 377, "TV"), ("radio", 385, "RADIO"), ("tv2", 378, "TV/RADIO"), ("portal", 150, "PORTAL"), ("program", 362, "PROGRAM"),
	("mode", 373, "A/V"), ("format", 227, "FORMAT"), ("captura", 438, "F1"), ("sleep", 142, "SLEEP"), ("mute", 113, "MUTE"),
) + tuple(("number_%d" % n, n + 1 if n else 11, str(n)) for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 0)) + (("help", 138, "HELP"),)
COD = dict((t[0], t[1]) for t in TASTE)
NUME_TASTA = dict((t[1], t[2]) for t in TASTE)
CHEIE = dict((t[1], t[0]) for t in TASTE)
CULORI = (398, 399, 400, 401)
CIFRE = tuple(COD["number_%d" % n] for n in range(10))
KEY_HELP, KEY_TEXT = 138, 388
# the keys everybody has: a command on one of them is not a row, nor another key with the same function
SAGETI = {"up": 103, "down": 108, "left": 105, "right": 106, "ok": KEY_OK, "exit": 174}
COD_AVUTE = frozenset(list(SAGETI.values()) + [114, 115, 116])
# order of the first rows at the TV and in a film; the others follow in the order of TASTE
INTAI = {
	"tv": ("meniu", "subtitle", "audio", "info", "epg", "canale", "video", "text", "record", "pause", "stop", "fav", "recall", "red", "green", "blue"),
	"film": ("subtitle", "audio", "pause", "play", "rewind", "forward", "number_1", "number_3", "number_4", "number_6", "number_7", "number_9",
		"stop", "epg", "info", "meniu", "video"),
}

# Names for the actions that have no help text in the screens of the image: (context, action) -> text. Texts that already exist in the catalogues,
# where possible. A context alone (action None) = its actions are not commands of their own (the same thing is on the arrows).
NUME = {
	("InfobarSeekActions", "playpauseService"): N_("Redare"),
	("InfobarTimeshiftActivateActions", "timeshiftActivateEnd"): N_("skip backward"),
	("InfobarTimeshiftActivateActions", "timeshiftActivateEndAndPause"): N_("pause"),
	("InfobarRdsActions", "startRassInteractive"): N_("View Rass interactive..."),
	("InfobarTeletextActions", "startTeletext"): N_("Teletext"),
	("InfobarEPGActions", "showEventInfo"): N_("Informații"),
	("InfobarChannelSelection", "historyBack"): N_("Canalul anterior"),
	("InfobarChannelSelection", "historyNext"): N_("Canalul următor"),
	("InfobarChannelSelection", "openServiceList"): N_("Lista de canale"),
	("VirtualKeyboardActions", "showVirtualKeyboard"): N_("Tastatura"),
	("ShowVirtualKeyboardActions", "showVirtualKeyboard"): N_("Tastatura"),
	("SetupActions", "save"): N_("Save"),
	("InfoActions", "info"): N_("Informații"),
	("MovieSelectionActions", "showEventInfo"): N_("Informații"),
	("EPGSelectActions", "info"): N_("Informații"),
	("ChannelSelectBaseActions", "nextBouquet"): N_("Pagina anterioară"),
	("ChannelSelectBaseActions", "prevBouquet"): N_("Pagina următoare"),
	("EPGSelectActions", "nextBouquet"): N_("Pagina anterioară"),
	("EPGSelectActions", "prevBouquet"): N_("Pagina următoare"),
	("ListboxFallbackActions", "fallbackPageUp"): N_("Pagina anterioară"),
	("ListboxFallbackActions", "fallbackPageDown"): N_("Pagina următoare"),
	("ChannelSelectEPGActions", "showEPGList"): N_("Ghidul canalului"),
	("ChannelSelectBaseActions", "prevMarker"): N_("Marcajul anterior"),
	("ChannelSelectBaseActions", "nextMarker"): N_("Marcajul următor"),
	("TvRadioActions", "keyTV"): N_("Lista de canale TV"),
	("TvRadioActions", "keyRadio"): N_("Lista de canale radio"),
	("EPGSelectActions", "prevService"): N_("Canalul anterior"),
	("EPGSelectActions", "nextService"): N_("Canalul următor"),
	("HdsGhidGraficActions", "dayBack"): N_("Ziua anterioară"),
	("HdsGhidGraficActions", "dayForward"): N_("Ziua următoare"),
	("HdsGhidGraficActions", "now"): N_("Acum"),
	("HdsCautareActions", "cautare"): N_("Căutare"),
	("ChannelSelectEditActions", "contextMenu"): N_("Channel list menu"),
	("HdsListaFavoriteActions", "favLung"): N_("Adaugă sau scoate canalul din Favorite"),
	# (class of the screen, action): only there, before the general ones
	("ChannelContextMenu", "blue"): N_("Pornește sau oprește PiP"),
	("LanguageSelection", "blue"): N_("Limbi instalate"),
	("Menu", "red"): N_("Valori implicite"),
	("Menu", "green"): N_("Save"),
	("Menu", "yellow"): N_("Ascunde sau arată"),
}
# half of a gesture (the press before a release or before a long press), or a second key for what the first one does: not a command
JUMATATI = frozenset((("InfobarAudioSelectionActions", "audioSelectionPressed"), ("InfobarAudioSelectionActions", "audioSelection"),
	("InfobarSubtitleSelectionActions", "subtitlesPressed"),
	("HdsInfobarActions", "favoriteApasat"), ("HdsListaFavoriteActions", "favApasat"), ("HdsListaFavoriteActions", "favEliberat")))
# the same thing is on the keyboard of the screen, opened by OK on a text: < and > delete a letter
STERGERI = ("deleteForward", "deleteBackward")
# functions that only take the key, so that nobody else gets it
NIMIC = frozenset(("nothing", "nimic", "_nimic", "doNothing"))
# keys that do nothing while the TV is watched without timeshift, unless the person gave them something else to do
NUMAI_TIMESHIFT = frozenset(("play", "playpause", "stop", "rewind", "previoussong", "tv"))
# a map that only forwards the keys to the choices of the person: its names are those of HdsTasteRapide
CTX_ALOCARE = "HdsAlocareTasteActions"
# contexts of HdsTasteRapide.sens_tasta that know the keys of the screen better than the help texts
CONTEXTE_SENS = ("live", "radio", "timeshift", "channel_list", "movie_list", "movie", "epg", "epg_grid", "menu")
# screens without a list: nothing to command there, or the first key only wakes the picture; and those whose colours and digits only choose a row
FARA_LISTA = frozenset(("Standby", "ScreenSaver", "HdsScreensaver", "HdsListaComenzi", "HdsAltaTasta", "ChoiceBox", "MessageBox", "HelpMenu",
	"AudioSelection"))


def jurnal(text):
	print("[HdsComenziEcran] %s" % text)


class Comanda(object):
	"""A row of the list: the key it sends (cod, lung), or a function of the screen."""

	def __init__(self, text, cod=None, lung=False, functie=None, cheie=None):
		self.text, self.cod, self.lung, self.functie, self.cheie = text, cod, lung, functie, cheie

	def __repr__(self):
		return "<%s: %s%s>" % (self.text, self.cod if self.functie is None else "functie", " lung" if self.lung else "")


def _clase(ecran):
	return [c.__name__ for c in type(ecran).__mro__]


def felEcran(ecran):
	"""'tv' (the info bar), 'film' (the players made from MoviePlayer), None (any other screen)."""
	clase = _clase(ecran)
	return "film" if "MoviePlayer" in clase else "tv" if "InfoBar" in clase else None


def _text(valoare):
	"""The text of a help row: a string, a function that gives it, or [title, description]."""
	if callable(valoare):
		try:
			valoare = valoare()
		except Exception:
			return ""
	if isinstance(valoare, (list, tuple)):
		valoare = valoare[0] if valoare else ""
	return valoare.strip() if isinstance(valoare, str) else ""


def _curat(text):
	"""A row starts with a capital letter and has no dots at the end ("view recordings..." -> "View recordings")."""
	text = " ".join((text or "").split()).rstrip(".… ")
	try:
		from Components.HelpMenuList import cuLiteraMare
		return cuLiteraMare(text)
	except Exception:
		return text[:1].upper() + text[1:]


# -------------------------------------------------------------------- the keys of the screen
_legate = {}


def _legaturi(context, actiune):
	"""[(key, flags)] as from the remote of the receiver, remembered until a plugin brings a key map of its own."""
	from Tools import KeyBindings as K
	if _legate.get("semn") != len(K.keyBindings):
		_legate.clear()
		_legate["semn"] = len(K.keyBindings)
	cheie = (context, actiune)
	if cheie not in _legate:
		rez, scoase = [], list(K.altDispozitiv.get(cheie, ()))
		for x in K.queryKeyBinding(context, actiune):
			if x[0] in scoase:
				scoase.remove(x[0])          # bound only for another device: a key sent as from our remote would not reach it
			else:
				rez.append(x)
		_legate[cheie] = rez
	return _legate[cheie]


def hartile(ecran, toate=False):
	"""The key maps of the screen that work now (toate: the others too), those asked first in front."""
	valori = list(dict.values(ecran) if isinstance(ecran, dict) else ecran.values())
	harti = [h for h in valori if isinstance(getattr(h, "actions", None), dict) and isinstance(getattr(h, "contexts", None), (list, tuple))
		and (toate or getattr(h, "bound", False))]
	return sorted(harti, key=lambda h: getattr(h, "prio", 0) or 0)


def _randuri(ecran, legaturi=None, toate=False):
	"""{(key, held): [(map, context, action, function)]} for every key bound now by the screen."""
	legaturi = legaturi or _legaturi
	rez = {}
	for h in hartile(ecran, toate):
		oprite = getattr(h, "disbledActions", ())
		contexte = list(h.contexts)
		if getattr(h, "straine", False):
			contexte += [c + ".straine" for c in h.contexts]
		actiuni = [(a, f) for a, f in h.actions.items() if a not in oprite and getattr(f, "__name__", "") not in NIMIC]
		if any(c == "InfobarSeekActions" for c in contexte):
			actiuni += [("seekdef:%d" % n, "seekdef:%d" % n) for n in (1, 3, 4, 6, 7, 9)]      # InfoBarSeekActionMap takes them without a row
		for ctx in contexte:
			for a, f in actiuni:
				for cod, steaguri in legaturi(ctx, a):
					for lung, biti in ((False, 3), (True, 8)):
						if steaguri & biti:
							rez.setdefault((cod, lung), []).append((h, ctx, a, f))
	return rez


def _ajutoare(ecran):
	"""{(context, action) and (map, action): help text} written by the screen. HelpableActionMap keeps only the first context of a map with several."""
	rez = {}
	for rand in getattr(ecran, "helpList", None) or ():
		try:
			harta, ctx, actiuni = rand
			for a, text in actiuni:
				rez.setdefault((id(harta), a), text)
				rez.setdefault((ctx, a), text)
		except (TypeError, ValueError):
			continue
	return rez


def _context(ecran):
	try:
		from Components.HdsTasteRapide import context_ecran
		return context_ecran(ecran)
	except Exception as e:
		jurnal("contextul: %r" % (e,))
		return None


def _sensuri(ecran, context):
	"""{(key name, held): (meaning, text)} from HdsTasteRapide, with the choices of the person; {} for a screen it does not know."""
	try:
		from Components import HdsTasteRapide as T
		if context in ("setup", "button_setup"):
			a = T.sens_tasta(context, "menu")      # the colours of a settings screen are its own: only what MENU does is taken from here
			return {("menu", False): (a, T.text_actiune(a))}
		if context not in CONTEXTE_SENS or context == "menu" and getattr(ecran, "_mutare", None):
			return {}                 # moving the rows of a menu: the colours are those of the move
		stare = {}
		if context in ("epg", "epg_grid"):
			stare["epg_screen"] = ecran
		elif context in ("live", "radio"):
			from Screens.InfoBar import hdsHbbtvDisponibil
			stare["hbbtv"] = hdsHbbtvDisponibil(ecran)
		rez = {}
		for r in T.profil_context(context, **stare):
			rez[(r["key"], False)] = (r["short"], r["text_short"])
			rez[(r["key"], True)] = (r["long"], r["text_long"])
		if context in ("live", "radio"):
			# the keys that can be changed for the TV but are in no profile (TIMER, LIST, REC, PVR ...), and the held digits
			for cheie, scurta, lunga, _elib in T.LEGATURI_TASTE:
				for lung, alegere in ((False, scurta), (True, lunga)):
					if alegere and (cheie, lung) not in rez:
						a = T.actiune_efectiva(alegere)
						rez[(cheie, lung)] = (a, T.text_actiune(a))
		return rez
	except Exception as e:
		jurnal("intelesul tastelor: %r" % (e,))
		return {}


def _numeButoane(ecran):
	"""{code: text} of the coloured buttons seen on the screen; "" = the screen has the button, but without a text now: the key does nothing. The
	labels of other keys too ("TEXT  Search"), only when they say more than the name of the key."""
	try:
		from Components import HdsSagetiButoane as S
		rez = {}
		for cod, comp, _inst in S._colorate(ecran):
			rez[cod] = rez.get(cod) or S.textul(comp)
		for nume, comp in list(dict.items(ecran) if isinstance(ecran, dict) else ecran.items()):
			if nume.startswith(("key_", "tasta", "hds_tasta")):
				cod = S._tastaElementului(ecran, nume)
				if cod in NUME_TASTA and cod not in CULORI:
					text = S.textul(comp)
					cap = text.split(None, 1)
					if len(cap) == 2 and cap[0].strip(":").upper() == NUME_TASTA[cod] and len(cap[1]) <= 60:
						rez[cod] = cap[1]
		return rez
	except Exception as e:
		jurnal("butoanele: %r" % (e,))
		return {}


def _salturi(actiune):
	"""The jumps of the digits in a film: "seekdef:4" -> (text, True)."""
	try:
		from Components.config import config
		n = int(actiune[8:])
		s = {1: config.seek.selfdefined_13, 4: config.seek.selfdefined_46, 7: config.seek.selfdefined_79}[(n - 1) // 3 * 3 + 1].value
		inapoi = n in (1, 4, 7)
		return "%s: %s" % (_curat(_(N_("skip backward")) if inapoi else _(N_("skip forward"))), "%d s" % s if s < 120 or s % 60 else "%d min" % (s // 60))
	except Exception:
		return ""


def _straina(ecran, harta):
	if getattr(harta, "straine", False):
		return True
	return type(ecran).__module__.startswith("Plugins.Extensions.") and not type(ecran).__module__.startswith("Plugins.Extensions.Hds")


def numeleActiunii(ctx, actiune, ajutor, clase=()):
	"""The name of an action from its help text or from NUME, "" when it has none. clase: the names of the classes of the screen."""
	text = _text(ajutor)
	if not text and actiune.startswith("seekdef:"):
		text = _salturi(actiune)
	if not text:
		text = next((NUME[(c, actiune)] for c in clase if (c, actiune) in NUME), NUME.get((ctx, actiune), ""))
		text = _(text) if text else ""
	return _curat(text)


def comenzi(ecran, legaturi=None, toate=False):
	"""[Comanda]: the rows of the list, without the last ones (ultimele)."""
	pasi = aduna(ecran, legaturi, toate)
	while True:
		try:
			next(pasi)
		except StopIteration as gata:
			return gata.value


def semnul(ecran):
	"""What the rows depend on, cheap to read: rows made ready with the same sign are still good. (A key changed by the person is changed on another
	screen, and the rows are made again when this one comes back in front.)"""
	fel = felEcran(ecran)
	return (tuple((id(h), len(h.actions), len(getattr(h, "disbledActions", ()))) for h in hartile(ecran)), _context(ecran), _pePauza(ecran),
		() if fel else tuple(sorted(_numeButoane(ecran).items())))


def aduna(ecran, legaturi=None, toate=False):
	"""comenzi, in slices: a generator that returns the rows."""
	randuri = _randuri(ecran, legaturi, toate)
	yield
	context, fel, clase = _context(ecran), felEcran(ecran), _clase(ecran)
	# over the picture there are no buttons with a text, only the empty ones that themes of others ask for
	ajutoare, sensuri, butoane = _ajutoare(ecran), _sensuri(ecran, context), {} if fel else _numeButoane(ecran)
	yield
	avute, avute_sens = [], set()
	for (cod, lung), r in randuri.items():
		if cod in COD_AVUTE and not lung:
			avute += [f for _h, _c, _a, f in r]
	for cheie in SAGETI:
		s = sensuri.get((cheie, False))
		if s and s[0] not in ("default", "none"):
			avute_sens.add(s[0])
	rez, texte, vazute = [], set(), []

	def pune(c):
		cheie = c.text.lower()
		if c.text and cheie not in texte:
			texte.add(cheie)
			rez.append(c)

	proprii = getattr(ecran, "hdsComenzi", None)
	for text, functie in (proprii() if callable(proprii) else ()):
		pune(Comanda(text, functie=functie))
	if fel == "tv" and callable(getattr(ecran, "openServiceList", None)):
		pune(Comanda(_("Lista de canale"), functie=ecran.openServiceList, cheie="canale"))
	pauza = _pePauza(ecran)
	taste = TASTE
	if fel:
		# the keys with a name of their own before the colours, which do the same things there
		taste = [t for t in TASTE if t[1] not in CULORI] + [t for t in TASTE if t[1] in CULORI]
	for i, (cheie, cod, nume_tasta) in enumerate(taste):
		if i == 20:
			yield
		if cod == KEY_HELP:
			continue                        # its row is one of the last ones
		if (fel == "film" or context == "timeshift") and pauza is not None and cheie in ("play", "pause", "playpause") and (cheie == "pause") == pauza:
			continue                        # what is running is paused, what is paused goes on
		for lung in (False, True):
			sens = sensuri.get((cheie, lung), ("default", ""))
			if sens[0] == "none":
				continue
			if context in ("live", "radio") and cheie in NUMAI_TIMESHIFT and sens[0] in ("default", "play", "stop_timeshift"):
				continue
			if fel == "tv" and cheie == "red" and not lung and sens[0] == "default":
				continue                    # RED on a channel without an HbbTV application
			r = randuri.get((cod, lung))
			if r and cod in CIFRE:
				r = [x for x in r if not x[2].isdigit()]      # the digits are one row (cifre), except those that do something of their own
			if not r:
				continue
			text = ""
			if cod in CULORI and not lung and butoane.get(cod) is not None:
				text = butoane[cod]
				if not text.strip() and sens[0] == "default":
					continue                # the button has no text now, so the key does nothing on this page
			if not text and not lung and cod not in CULORI:
				text = butoane.get(cod, "")
			if not text and sens[0] != "default":
				if sens[0] in avute_sens:
					continue
				text = {"subtitle": _("Subtitrare"), "audio": _("Sunet și subtitrări")}.get(sens[0], sens[1])
				vazute += [x[3] for x in r if x[1] != CTX_ALOCARE]
			if not text:
				# the first map that has a name for the key; a function that is also on the arrows, OK or Back is not a row
				for h, ctx, a, f in r:
					if ctx == CTX_ALOCARE or (ctx, a) in JUMATATI or a in STERGERI:
						continue
					if any(f is x or f == x for x in avute):
						text = None
						break
					if any(f is x or f == x for x in vazute):
						text = None
						break
					text = numeleActiunii(ctx, a, ajutoare.get((id(h), a)) or ajutoare.get((ctx, a)), clase)
					if text:
						vazute.append(f)
						break
				else:
					ale_ecranului = [x for x in r if x[1] != CTX_ALOCARE and (x[1], x[2]) not in JUMATATI and x[2] not in STERGERI]
					text = _(nume_tasta) + (" " + _("(apăsare lungă)") if lung else "") if ale_ecranului else None
					vazute += [x[3] for x in ale_ecranului]
			if text:
				pune(Comanda(_curat(text), cod=cod, lung=lung, cheie=cheie))
	r = randuri.get((KEY_MENU, False))
	if r:
		text = next((t for t in (numeleActiunii(c, a, ajutoare.get((id(h), a)) or ajutoare.get((c, a)), clase) for h, c, a, _f in r) if t), "")
		sens = sensuri.get(("menu", False), ("default", ""))
		if sens[0] not in ("default", "none"):
			text = sens[1]
		proprie = Comanda(_("Meniu principal") if fel else _curat(text) or _("Opțiunile ecranului"), cod=KEY_MENU, cheie="meniu")
		rez.append(proprie) if fel == "film" else rez.insert(0, proprie)
	if fel:
		ordine = INTAI[fel]
		rez.sort(key=lambda c: ordine.index(c.cheie) if c.cheie in ordine and not c.lung else len(ordine))
	if fel != "film" and context != "menu" and any(x[2].isdigit() for c in CIFRE for x in randuri.get((c, False), ())):      # in a menu they choose a row
		rez.append(Comanda(_("Cifre"), cheie="cifre"))
	return rez


def ultimele():
	"""The rows at the end of every list: the help page of the screen and any other key of a whole remote."""
	return [Comanda(_("Ajutor"), cod=KEY_HELP), Comanda(_("Altă tastă"), cheie="altele")]


def _pePauza(ecran):
	"""True / False for a player that knows whether it is paused, None otherwise."""
	stare = getattr(ecran, "seekstate", None)
	return bool(stare[0]) if isinstance(stare, tuple) and len(stare) > 0 else None


def areLista(ecran):
	"""False where MENU and Home stay as they were."""
	if ecran is None or getattr(ecran, "hdsFaraComenzi", False):
		return False
	return not any(c in FARA_LISTA for c in _clase(ecran))


# -------------------------------------------------------------------- used by the inventory (teste/tel2312a_inventar.py), without a screen
def numeStatic(clase, ctx, actiune, taste, ajutor, culori):
	"""True when a command read from the sources has a name in the list. clase: the names of the classes of the screen; taste: its keys ("KEY_RED");
	ajutor: its help text ("" = made at run time, None = none); culori: the coloured buttons of the screen."""
	if ajutor is not None or (ctx, actiune) in NUME or any((c, actiune) in NUME for c in clase) or (ctx, actiune) in JUMATATI or ctx == CTX_ALOCARE or actiune in STERGERI:
		return True
	if any(t in culori for t in taste):
		return True
	from Components import HdsTasteRapide as T
	context = next((T.CONTEXTE_ECRANE[c] for c in clase if c in T.CONTEXTE_ECRANE), None)
	if context not in CONTEXTE_SENS:
		return False
	from keyids import KEYIDS
	chei = [CHEIE[KEYIDS[t]] for t in taste if KEYIDS.get(t) in CHEIE]
	return any(T.sens_tasta(context, c) != "default" for c in chei if c in T.TASTE_PROFIL)


# -------------------------------------------------------------------- the remote
_putine = []


def putineTaste():
	"""True on the TV boxes of CUTII only. HdsSagetiButoane.faraCulori() also asks the driver of the remote what it can send; until that answer is seen
	on real receivers, MENU does not depend on it: a driver that declares only a part of its keys would take the main menu away."""
	if not _putine:
		rez = False
		try:
			from boxbranding import getMachineBuild
			rez = getMachineBuild() in CUTII
		except Exception as e:
			jurnal("modelul: %r" % (e,))
		_putine.append(rez)
	return _putine[0]


class Taste(object):
	"""The keys. curent() = the screen on top; deschide(ecran, key) opens the list; inchide(lista) closes it; indiciu(ecran) = maybe the hint;
	okLiber(ecran) = the short OK opens nothing there."""

	def __init__(self, curent, deschide, inchide, indiciu=None, okLiber=None, ceas=time.monotonic):
		self._curent, self._deschide, self._inchide = curent, deschide, inchide
		self._indiciu, self._okLiber, self._ceas = indiciu, okLiber or (lambda e: True), ceas
		self.pornit = lambda: True    # False on a receiver with a whole remote, for the keys that do not come from a gamepad
		self.dupaTasta = None         # called at the press of any key
		self.trimit = False           # our own keys pass here too
		self.luate = set()            # taken at the press: their repeats and release do not reach the screen
		self._ok = None               # (screen, when, was paused)

	def tasta(self, cod, steag):
		"""1 = the key stops here, 0 = it goes on to the screen."""
		if steag == APASARE and self.dupaTasta is not None:
			self.dupaTasta()
		if cod not in TASTELE_LISTEI or self.trimit or steag == SEMN:
			return 0
		try:
			if steag == APASARE:
				self.luate.discard(cod)
				self._ok = None
				rez = self._apasare(cod) if self.pornit() else 0
				if rez:
					self.luate.add(cod)
				return rez
			if cod in self.luate:
				if steag == ELIBERARE:
					self.luate.discard(cod)
				return 1
			if cod in (KEY_OK, KEY_ENTER):
				return self._okDupa(cod, steag)
		except Exception as e:
			jurnal("tasta %s: %r" % (cod, e))
		return 0

	def _apasare(self, cod):
		ecran = self._curent()
		if ecran is None:
			return 0
		if cod in (KEY_OK, KEY_ENTER):
			if felEcran(ecran) and areLista(ecran) and self._okLiber(ecran):
				self._ok = (weakref.ref(ecran), self._ceas(), _pePauza(ecran))
			if self._indiciu is not None:
				self._indiciu(ecran)
			return 0
		if "HdsListaComenzi" in _clase(ecran) or "HdsAltaTasta" in _clase(ecran):
			self._inchide(ecran)
			return 1
		if not areLista(ecran):
			return 0
		if cod == KEY_ACASA and felEcran(ecran):
			return 0                  # the main menu
		return 1 if self._deschide(ecran, cod) else 0

	def _okDupa(self, cod, steag):
		if self._ok is None:
			return 0
		ecran, cand, pauza = self._ok
		if steag == ELIBERARE:
			self._ok = None
			return 0
		if steag != LUNGA and self._ceas() - cand < TINUT_S:
			return 0
		self._ok = None
		if ecran() is None or self._curent() is not ecran():
			return 0
		if pauza and _pePauza(ecran()) is False:
			ecran().pauseService()    # the press of OK made the film go on
		if not self._deschide(ecran(), cod):
			return 0
		self.luate.add(cod)
		return 1


# -------------------------------------------------------------------- the names of the buttons of a gamepad
SEMNE = {"sud": (N_("Cruce"), "A"), "est": (N_("Cerc"), "B"), "vest": (N_("Pătrat"), "X"), "nord": (N_("Triunghi"), "Y")}


def numeButon(familie, buton):
	"""How a button is called on the gamepad, by its family (Components/HdsControlere.py): "A" on those that speak like an Xbox one, the clones too,
	"Cruce" on a PlayStation one; both ("Cruce / A") when nothing is known about it."""
	if buton not in SEMNE:
		from Components.HdsControlere import eticheta_buton
		return eticheta_buton(familie, buton)
	semn, litera = _(SEMNE[buton][0]), SEMNE[buton][1]
	return {"xbox": litera, "playstation": semn}.get(familie, "%s / %s" % (semn, litera))


def numeControler(cod, implicit):
	"""The button that sends the key `cod` on the connected gamepad, by its map (the one changed by the person too); implicit when there is none.
	A gamepad may lack a button of its family (Controler.areButon)."""
	try:
		from Components.HdsControlere import manager, cod_actiune
		m = manager()
		for c in list(m.controlere.values()):
			harta, are = m.profiluri.harta(c.familie), getattr(c, "areButon", None)
			# the sticks pressed last: harder to use, never the first one to tell
			for buton in ("sud", "est", "vest", "nord", "mod") + tuple(sorted(b for b in harta if b not in ("l3", "r3"))):
				if cod_actiune(harta.get(buton, "")) == cod and (are is None or are(buton)):
					if buton == "mod":
						return "PS" if c.familie == "playstation" else "HOME"
					return numeButon(c.familie, buton)
	except Exception as e:
		jurnal("numele butonului: %r" % (e,))
	return implicit


# -------------------------------------------------------------------- the receiver
class _Receptor(object):
	def __init__(self, session):
		from enigma import eTimer
		self.session = session
		self.coada = []
		self.tCoada = eTimer()
		self.tCoada.callback.append(self._goleste)
		self.fereastra = None
		self.tIndiciu = eTimer()
		self.tIndiciu.callback.append(self._ascundeIndiciul)
		self.tEcran = eTimer()        # a while after OK: the hint for the screen that has opened
		self.tEcran.callback.append(self._indiciuEcran)
		self.deControler = False      # the last OK came from a gamepad
		self.lista, self.semnLista = None, None      # the window of the list, kept
		self.gata = None              # (screen, sign, rows): made ready before the press
		self.lucru = None             # (screen, sign, generator): being made ready
		self.vreunul = False          # some screen was made ready since the start
		self.ultimaTasta = 0.0
		self.tPregatire = eTimer()
		self.tPregatire.callback.append(self._pregateste)
		self.tDeAratat = eTimer()
		self.tDeAratat.callback.append(self._arataAcum)
		self.deAratat = None
		self.legat = False
		self.controler = False        # a key of a gamepad is being sent now
		self.taste = Taste(self.curent, self.deschide, lambda lista: lista.cancel(), self.indiciu, self.okLiber)
		self.taste.pornit = lambda: self.controler or putineTaste()
		self.taste.dupaTasta = self.dupaTasta

	def leaga(self):
		if not self.legat:
			from enigma import eActionMap
			eActionMap.getInstance().bindAction("", PRIORITATE, self.taste.tasta)
			self.legat = True
			self.tPregatire.start(1000, True)

	def curent(self):
		s = self.session
		d = getattr(s, "current_dialog", None)
		if d is None or not getattr(s, "in_exec", False) or getattr(d, "instance", None) is None:
			return None
		return d

	@staticmethod
	def okLiber(ecran):
		"""False when the short OK at the TV was set to something else than the bar (Neutrino layout, a key changed by the person): it has already
		opened its screen when we know that it is held."""
		if felEcran(ecran) != "tv":
			return True
		try:
			from Components import HdsTasteRapide as T
			return T.sens_tasta(T.context_ecran(ecran), "ok") in ("default", "infobar", "none")
		except Exception:
			return True

	# ---------------------------------------------------------------- ready before the press
	def laPornire(self, bara):
		"""From HdsEtapaPornire, before the interface is shown: the windows, the modules and everything remembered about the keys of the info bar."""
		self.fereastraListei()
		self.fereastraIndiciului()
		from Screens.HdsComenziEcran import celule
		celule(comenzi(bara, toate=True) + ultimele())
		self.tPregatire.start(1000, True)      # the info bar, when it is in front
		return True

	def fereastraListei(self):
		"""The window of the list; made again after the theme, the language or the size of the text changed."""
		from Tools import HdsCautareTema
		from Components.config import config
		from Screens import HdsComenziEcran as E
		semn = (HdsCautareTema._generatie, config.osd.language.value, E.marimeText())
		if self.lista is not None and semn != self.semnLista:
			lista, self.lista = self.lista, None
			E.uita()
			self.session.deleteDialog(lista)
		if self.lista is None:
			self.lista, self.semnLista = self.session.instantiateDialog(E.HdsListaComenzi), semn
			self.lista.hdsPastreazaRezumat = True
			pregateste = getattr(self.session, "hdsPregatesteRezumat", None)
			if callable(pregateste):
				pregateste(self.lista)               # what the front display shows is kept too
		return self.lista

	def fereastraIndiciului(self):
		if self.fereastra is None:
			from Screens.HdsComenziEcran import HdsIndiciuComenzi
			self.fereastra = self.session.instantiateDialog(HdsIndiciuComenzi)
		return self.fereastra

	def dupaTasta(self):
		self.ultimaTasta = time.monotonic()
		self.tPregatire.start(PREGATIRE_MS, True)

	def _maiPriveste(self):
		if not self.vreunul or time.monotonic() - self.ultimaTasta < PRIVESTE_S:
			self.tPregatire.start(PRIVESTE_MS, True)

	def _pregateste(self):
		"""One slice of work, then back to the loop: a key that comes meanwhile waits for one slice at most."""
		try:
			ecran = self.curent()
			if self.lucru is not None and self.lucru[0]() is not ecran:
				self.lucru = None
			if ecran is None or not areLista(ecran):
				self.lucru = self.gata = None
				self._maiPriveste()
				return
			if self.lucru is None:
				if self.lista is None:
					self.fereastraListei()            # a gamepad on a receiver with a whole remote: not made at the start
				else:
					semn = semnul(ecran)
					if self.gata is not None and self.gata[0]() is ecran and self.gata[1] == semn:
						self._maiPriveste()
						return
					self.gata, self.lucru = None, (weakref.ref(ecran), semn, aduna(ecran))
			else:
				try:
					next(self.lucru[2])
				except StopIteration as gata:
					from Screens.HdsComenziEcran import celule
					celule(gata.value + ultimele())
					self.gata, self.lucru, self.vreunul = (self.lucru[0], self.lucru[1], gata.value), None, True
					self._maiPriveste()
					return
			self.tPregatire.start(10, True)
		except Exception as e:
			self.lucru = self.gata = None
			jurnal("pregatirea: %r" % (e,))

	# ---------------------------------------------------------------- the list
	def deschide(self, ecran, cod=None):
		inceput = time.monotonic()
		self.tPregatire.stop()
		gata, self.gata, self.lucru = self.gata, None, None
		pregatite = gata is not None and gata[0]() is ecran and gata[1] == semnul(ecran)
		randuri = gata[2] if pregatite else comenzi(ecran)
		if not [c for c in randuri if c.cheie != "meniu"]:
			if randuri and cod in (KEY_ACASA, KEY_COMENZI):
				self.trimiteTaste([(KEY_MENU, False)])      # only its own menu: that one
				return True
			return False                  # nothing beside what is already on the key
		adunate = time.monotonic()
		self._ascundeIndiciul()
		self._invatat(ecran)                 # the person knows: no more hints
		lista = self.fereastraListei()
		lista.pune(randuri + ultimele(), "" if felEcran(ecran) else ecran.getTitle())
		self.session.execDialog(lista)
		lista.callback = lambda rand=None: self.ales(ecran, rand)
		acum = time.monotonic()
		jurnal("%s: %d comenzi in %d ms (%s %d, fereastra %d)" % (type(ecran).__name__, len(randuri), (acum - inceput) * 1000,
			"pregatite" if pregatite else "adunate", (adunate - inceput) * 1000, (acum - adunate) * 1000))
		return True

	def ales(self, ecran, c):
		"""After the list has closed: the screen is in front again."""
		if c is None:
			return
		if c.functie is not None:
			c.functie()
		elif c.cheie == "cifre":
			from Screens.HdsComenziEcran import cereCifrele
			cereCifrele(self.session, lambda cifre: self.trimiteTaste([(COD["number_%s" % x], False) for x in cifre]))
		elif c.cheie == "altele":
			from Screens.HdsComenziEcran import HdsAltaTasta
			self.session.openWithCallback(lambda rand=None: self.ales(ecran, rand), HdsAltaTasta)
		else:
			self.trimiteTaste([(c.cod, c.lung)])

	def trimiteTaste(self, taste):
		self.coada += taste
		self.tCoada.start(0, True)

	def _goleste(self):
		from Components.HdsSagetiButoane import injecteaza
		coada, self.coada = self.coada, []
		self.taste.trimit = True
		try:
			for cod, lung in coada:
				for fel in ((APASARE, LUNGA, ELIBERARE) if lung else (APASARE, ELIBERARE)):
					injecteaza(cod, fel)
		finally:
			self.taste.trimit = False

	# ---------------------------------------------------------------- how to get to the list, only the first times
	@staticmethod
	def _contor(ecran):
		"""One for the TV and the films (OK held), one for the other screens (MENU, or Home of a gamepad)."""
		from Components.config import config, ConfigInteger
		nume = "hds_comenzi_indiciu" if felEcran(ecran) else "hds_comenzi_indiciu_ecran"
		if nume not in config.misc.content.items:
			setattr(config.misc, nume, ConfigInteger(default=0, limits=(0, 99)))
		return getattr(config.misc, nume)

	def _invatat(self, ecran):
		c = self._contor(ecran)
		if c.value < 99:
			c.value = 99
			c.save()

	def _maiSpune(self, ecran):
		return self._contor(ecran).value < INDICIU_DE_ORI and not self.tIndiciu.isActive()

	def indiciu(self, ecran):
		"""At the press of OK: at the TV and in a film at once, together with the bar; otherwise on the screen it opens, when it stays there."""
		self.deControler = self.controler
		if felEcran(ecran) and areLista(ecran) and self.okLiber(ecran):
			if self._maiSpune(ecran):
				meniu = numeControler(KEY_MENU, "") if self.deControler else ""
				self._arataIndiciul(ecran, self._cuTasta(meniu) if meniu else
					_("Ține %s apăsat: toate comenzile") % (numeControler(KEY_OK, "OK") if self.deControler else "OK"))
		elif self._contor(None).value < INDICIU_DE_ORI:
			self.tEcran.start(INDICIU_DUPA_MS, True)

	def _indiciuEcran(self):
		ecran = self.curent()
		if ecran is None or felEcran(ecran) or not areLista(ecran) or not self._maiSpune(ecran):
			return
		if any(c.cheie != "meniu" for c in comenzi(ecran)):
			self._arataIndiciul(ecran, self._cuTasta((numeControler(KEY_MENU, "") or numeControler(KEY_ACASA, "HOME")) if self.deControler else _("Meniu")))

	@staticmethod
	def _cuTasta(tasta):
		toate = _("Toate comenzile")
		return "%s: %s" % (tasta, toate[:1].lower() + toate[1:])

	def _arataIndiciul(self, ecran, text):
		c = self._contor(ecran)
		c.value += 1
		c.save()
		self.deAratat = text
		self.tDeAratat.start(1, True)        # after the key: the bar comes first

	def _arataAcum(self):
		if self.deAratat is not None:
			text, self.deAratat = self.deAratat, None
			self.fereastraIndiciului().arata(text)
			self.tIndiciu.start(INDICIU_MS, True)

	def _ascundeIndiciul(self):
		self.tIndiciu.stop()
		self.deAratat = None
		if self.fereastra is not None:
			self.fereastra.hide()


_STARE = {}


def porneste(session):
	"""Once, from mytest.py, before the first screen, after HdsSagetiButoane."""
	if "r" not in _STARE:
		_STARE["r"] = _Receptor(session)
		if putineTaste():
			_STARE["r"].leaga()
	return _STARE["r"]


def laPornire(bara):
	"""From HdsEtapaPornire, before the interface is shown; nothing on a receiver with a whole remote."""
	r = _STARE.get("r")
	return r.laPornire(bara) if r is not None and putineTaste() else None


def dinControler(trimite, cod, fel):
	"""From HdsControlere: sends a key of a gamepad (trimite(cod, fel)). On a receiver with a whole remote the list works for these keys only."""
	r = _STARE.get("r")
	if r is None or cod not in TASTELE_LISTEI:
		return trimite(cod, fel)
	r.leaga()
	r.controler = True
	try:
		trimite(cod, fel)
	finally:
		r.controler = False
