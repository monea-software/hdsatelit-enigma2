# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAsistentaSemn.py: the sign on the screen while Remote support is active and the connection with the receiver (the
# part that needs enigma2). Logic is in Components/HdsAsistenta.py (no enigma); here are:
#   - small top bar, always on top (non-modal window, like the network message), on a single row: until it is
#     turned on and the path to Stop (Menu > Settings > Remote support), without the session code (internal);
#     it is visible over the full-screen image and over menus, above the window title row (it does not cover it);
#     while the support screen is open (it shows status and time), the bar hides;
#   - Controller: an observer that shows, refreshes (once per second) and hides the bar; it also collects, on thread enigma2,
#     what the operator requests on the screen, because the broker runs on another thread and is not allowed to touch
#     the interface: messages (op "message"), non-modal, with HdsAnuntRetea, over any screen, in a queue (one does not
#     replace another sooner than MESAJ_S seconds); each stays until the first key pressed after MESAJ_TASTA_MS (the
#     key goes through, it is not consumed), at most MESAJ_MAX_S, and remains intact in the support log (TV and web);
#     and team conclusions (op "conclusions"), in modal window HdsAsistentaConcluzii, which stays until OK, opened
#     immediately over any screen (not in the notification queue, which shows it only at the channel image, sometimes over a
#     new session), once when they arrive and once more at the end of the session, with the thanks; and team
#     questions (op "question", 0.7.7): a Yes/No window (MessageBox) with options, over any screen, closed before the
#     answer leaves for the team (_question), with the message window hidden while it stays; from 0.7.8 and the written
#     answer ("*" in options): the "Write answer" row opens the on-screen keyboard (VirtualKeyBoard), which becomes the question
#     window; EXIT or empty text return to the question;
#   - ctxReceptor(session): current settings for the copy made when the team enters ("Put back as it was", setari_acum,
#     on thread enigma2) and tools given to the broker that need the receiver: video capture with OSD, small JPEG, same
#     as what is on the TV (without hidden screens and without
#     asterisks). Placing a message and conclusions, and control (level B): screen text (op
#     "screen"), remote control keys (op "keys", one per tick of eTimer) and text in a field (op "text"), all on thread enigma2
#     (Control.PeFir: reactor.callFromThread, and the controller clock empties the queue like a net); while a control
#     op is running, the top bar says "HD Satelit is working on your receiver now";
#   - start(...) and resume(session): starting a session with the appropriate ctx (from the receiver or web) and resuming
#     after interface restart (called from mytest.py);
#   - puneInapoi(session): Blue "Put back as it was" from the support screens (question, request, restart).
#   - PesteNavigator (0.7.8, ASV4): questions, messages, conclusions and announcements are seen and receive keys even while
#     the navigator (HbbTV or web) holds the screen: the navigator hides before and returns once after the last window.
# Nothing heavy is imported when loading mytest.py; functions are called when needed.

import subprocess
import time
import sys
import threading

# A first import from a worker is not allowed to execute GUI modules. A concurrent
# import, after the one on the main thread, uses the module already published by Python.
if threading.current_thread() is not threading.main_thread():
	raise ImportError("semnul asistentei se incarca pe firul principal")

from enigma import eTimer
from Screens.Screen import Screen
from Components import HdsAsistentaControl as Control

# Installed before plugin windows; weak registers, no access values.
import enigma as _enigmaCaptura
_observatorCaptura = vars(_enigmaCaptura).get("_hdsObservatorCaptura") or Control.ObservatorCaptura()
_observatorCaptura.instaleaza(_enigmaCaptura, Screen)

# Observation precedes imports that may create windows or apply the theme.
from Components.Sources.StaticText import StaticText
from Components import HdsAsistenta as A

GRAB = "/usr/bin/grab"
# grab runs on the support session thread, never on thread enigma2: on our test receiver (HiSilicon, like Trio 4K and SF8008)
# grab took 1,2 s from ssh, but started on thread enigma2, with the loop stopped while waiting, it exceeded the deadline (8 s),
# so no capture via support worked from 09.11 to 0.7.5 (2) (TRI, TODO 09.11 07:10, FAA7MED). The web interface already ran
# it in a separate thread. On thread enigma2 only the screen stack (before and after) and copy cleanup remain.
CAPTURA_TERMEN_S = 8
# With the navigator open (HbbTV or web, WebKit drawn on the processor, for example on Solo4K) grab can take longer:
# up to CAPTURA_TERMEN_NAVIGATOR_S, on the support session thread, not on thread enigma2 (the navigator interface
# and keys do not wait for it). Coordinator's decision (12.11.2026), after "capture could not be done now" at olo.
CAPTURA_TERMEN_NAVIGATOR_S = 15
# Wait limit after stop, common to all other capture paths.
CAPTURA_OPRIRE_S = 2
# capture: small JPEG to stay under the broker's ceiling
CAPTURA_LATIME = 960
CAPTURA_CALITATE = 70


def _jurnal(text):
	print("[HdsAsistentaSemn] %s" % text)


def _asteaptaTasteleIntrebarii(dlg):
	"""Keys remaining from the previous menu are consumed without response, 1,5 s after drawing the window."""
	dlg.hdsTasteDupa = None
	for nume, functie in list(dlg["actions"].actions.items()):
		def laTasta(*args, _functie=functie, **kwargs):
			pana = dlg.hdsTasteDupa
			if pana is not None and A._acum() >= pana:
				return _functie(*args, **kwargs)
			return 1
		dlg["actions"].actions[nume] = laTasta

	def aratata():
		if dlg.hdsTasteDupa is None and getattr(dlg, "shown", False) and getattr(dlg, "execing", False):
			dlg.hdsTasteDupa = A._acum() + 1.5
	dlg.onShown.append(aratata)
	dlg.onShow.append(aratata)
	aratata()


def _inStandby():
	"""The receiver is in standby (Screens.Standby.inStandby); False at any error. It is also read from the session thread
	(a simple read of the module variable)."""
	try:
		from Screens import Standby
		return Standby.inStandby is not None
	except Exception:
		return False


def _hms(secunde):
	secunde = max(0, int(secunde))
	return "%d:%02d:%02d" % (secunde // 3600, (secunde % 3600) // 60, secunde % 60)


def _prelungesteScrisulLaTaste(dlg, nr):
	"""Question keyboard only: each action keeps the time for writing."""
	try:
		actiuni = dlg["actions"].actions
	except (AttributeError, KeyError, TypeError):
		return

	def inveleste(functie):
		def laTasta(*args, **kwargs):
			A.incepeScrisul(nr)
			try:
				rezultat = functie(*args, **kwargs)
			finally:
				retine()
			try:
				A.incepeScrisul(nr, text=dlg["text"].getText())
			except (AttributeError, KeyError, TypeError):
				pass
			return rezultat
		return laTasta

	def retine():
		try:
			A.retineTextInceput(nr, dlg["text"].getText())
		except (AttributeError, KeyError, TypeError):
			pass

	# close also catches direct exit, without ActionMap (stop, closing the dialog).
	if callable(getattr(dlg, "close", None)):
		inchide = dlg.close
		def laInchidere(*args, **kwargs):
			retine()
			return inchide(*args, **kwargs)
		dlg.close = laInchidere

	for nume, functie in list(actiuni.items()):
		if callable(functie):
			actiuni[nume] = inveleste(functie)


# ---------------------------------------------------------------- sign bar (non-modal window)

# Bar (and in skin HDSatelit, HDSatelit/skin.xml, shape HdsAjutorDistantaSemn): a row of 40 px at y 14, above the
# large window title (their frame has the title at y 58); text and path on the same row.
SKIN_BANDA = """
	<screen name="HdsAsistentaSemn" resolution="1920,1080" position="290,14" size="1340,40" flags="wfNoBorder" backgroundColor="#00101828" zPosition="20">
		<eLabel position="0,0" size="6,40" backgroundColor="#00c0392b" zPosition="1" />
		<widget source="text" render="Label" position="22,0" size="1300,40" font="Regular;24" halign="center" valign="center" foregroundColor="#00ffffff" backgroundColor="#00101828" transparent="1" noWrap="1" zPosition="2" />
	</screen>"""

# screens that show the support status themselves: while they are on top, the bar is not shown (the title would cover them)
ECRANE_FARA_BANDA = ("HdsAsistenta", "HdsAsistentaAlege", "HdsAsistentaTermeni", "HdsAsistentaConcluzii")
# team messages (op "message"): the next one replaces the one on the screen only after MESAJ_S seconds; each stays until
# the first key pressed after MESAJ_TASTA_MS (a key pressed right then does not delete it unread; the key goes further to
# the screen underneath), at most MESAJ_MAX_S; text remains in the support log
MESAJ_S = 8
MESAJ_TASTA_MS = 5000
MESAJ_MAX_S = 8
# cereMesaj's response when the receiver is in standby: the message waits in the queue for standby exit (op "message" tells
# the team it was not seen)
MESAJ_IN_STANDBY = "standby"
# question window responses (op "question") that are not the user's: window time ended, or we closed it
# (response from web, question time, support stop)
INTREBARE_TERMEN = "termen"
INTREBARE_INCHISA = "inchisa"
# MSG1412A (14.12.2026, support AS1031, Lanus, Vu+ Duo 4K Lite: the 215 signs explanation was refused and the user saw only
# the Yes/No question). From 0.8.2 the team message and question have up to 2000 of signs, with rows. Texts that do not
# fit SCROLL, they are not cut:
# - the message that fits on the bar (one row, at most MESAJ_BANDA_SEMNE) remains on the non-modal bar, as before; one
#   longer or with rows opens in the image message window (MessageBox for information, from the theme: on pages, Up/Down and
#   CH+/CH-, with "page 1 of 3"), which stays until OK or EXIT; a question that comes in the meantime waits for its closing
#   (response time does not start);
# - the long question remains the image Yes/No window (HdsIntrebareEchipa), with options always under the text: Down (and OK) gives
#   the next page as long as there is text, then Down moves between options; Up on the first option gives the previous page. OK
#   does not choose anything until the last page, and at the last page the keys wait again INTREBARE_ULTIMA_PAGINA_S (a held OK does
#   not choose instead of the user). Focus does not jump by itself to options; the first option remains the one chosen at opening.
MESAJ_BANDA_SEMNE = 200
INTREBARE_RANDURI = 12
INTREBARE_ULTIMA_PAGINA_S = 1.5


def mesajLung(text):
	"""MSG1412A: the message does not fit on the bar (it has rows or over MESAJ_BANDA_SEMNE): scrolled window, until OK."""
	return isinstance(text, str) and ("\n" in text.strip() or len(text) > MESAJ_BANDA_SEMNE)


def titluMesaj():
	"""Long message window title: the already translated text of the bar, without colons."""
	return _("Mesaj de la HD Satelit:").rstrip(" :：")


def _deschideMesajLung(session, dupa, text):
	"""MSG1412A: long message window: same class as the question (OK gives the next page until the end, only at the last
	page it closes), without options and without deadline; keys remaining from the screen underneath (an OK pressed right
	then, or a team key) do not close it unread: they wait 1,5 s after drawing, like for the question. -> window, or True
	when Session did not return it (as before: it is known that it is open)."""
	from Screens.MessageBox import MessageBox
	dlg = session.openWithCallback(dupa, clasaIntrebare(), text, MessageBox.TYPE_INFO, timeout=-1, title=titluMesaj())
	if dlg is None or dlg is True:
		return True
	try:
		_asteaptaTasteleIntrebarii(dlg)
	except Exception as e:
		_jurnal("tastele mesajului lung: %r" % (e,))
	return dlg


_clasaIntrebare = [None]


def clasaIntrebare():
	"""MSG1412A: team question window, image MessageBox (same theme, same place for options and keys) with scrolling
	of the long text before the options. Made at the first question (screens are not imported at module loading).
	A question that fits in one page behaves exactly like MessageBox."""
	if _clasaIntrebare[0] is not None:
		return _clasaIntrebare[0]
	from Screens.MessageBox import MessageBox

	class HdsIntrebareEchipa(MessageBox):
		def _semnPagina(self, pagina, pagini):
			# Up/Down also give the page (in MessageBox, with options, only CH+ and CH-)
			return _("Sus, Jos, CH+ și CH-: altă pagină (%s)") % (_("page %d of %d") % (pagina, pagini))

		def maiEText(self):
			"""There is more text after the current page."""
			return len(self.paginiText) > 1 and self.paginaText < len(self.paginiText) - 1

		def _schimbaPagina(self, pas):
			# like in MessageBox, but without stopTimer: the deadline is the question's (A.Question), the window clock shows it
			if len(self.paginiText) < 2:
				return
			p = max(0, min(len(self.paginiText) - 1, self.paginaText + pas))
			if p == self.paginaText:
				return
			self.paginaText = p
			self._arataPagina()
			if p == len(self.paginiText) - 1 and getattr(self, "hdsTasteDupa", None) is not None:
				# last page: OK pressed multiple times to read does not choose the option either
				self.hdsTasteDupa = max(self.hdsTasteDupa, A._acum() + INTREBARE_ULTIMA_PAGINA_S)

		def _sageataPeText(self, pas):
			if len(self.paginiText) < 2:
				return False
			if pas > 0 and self.maiEText():
				self._schimbaPagina(1)
				return True
			if pas < 0 and self.paginaText > 0 and self["list"].getSelectionIndex() == 0:
				self._schimbaPagina(-1)
				return True
			return False

		def ok(self):
			if self.maiEText():
				self._schimbaPagina(1)
				return
			MessageBox.ok(self)

	_clasaIntrebare[0] = HdsIntrebareEchipa
	return HdsIntrebareEchipa


def N_(text):
	"""Marker for xgettext (--keyword=N_): text is translated at use."""
	return text


# from where it stops, on the top bar (anytime, even at "permanent")
TEXT_OPRESTI = N_("Oprești oricând din %s")
# the announcement on the screen when the team approves the request (the support screen told the user "We will notify you when we enter")
TEXT_CONECTAT = N_("Echipa HD Satelit s-a conectat. Poți folosi receptorul ca de obicei.")


# ---------------------------------------------------------------- over the browser (HbbTV or web)
#
# 0.7.8 (ASV4): the browser (Plugins/Extensions/HdsNavigator/lansator.py) is a separate process
# that, while on screen, holds the graphic layer (fbClass.lock: enigma2 no longer draws) and the remote control
# (bindAction with priority -0x7FFFFFFF; in HbbTV mode it is linked by Components/HdsHbbtvPornire.Controller). An
# assistance window opened then (question, message, conclusions) was invisible, and keys went to the application; EXIT
# closed the application HbbTV as well (Controller._key -> close). Like the OE-Alliance HbbTV plugin (enigma2 window only
# with fb and rc unlocked, then locked back), before the window, the browser hides via its contract (hide/resume, same
# as for pages requested by the window) and the Controller keys are unlocked; after the last window, everything is
# restored once. The page learns nothing (no "visible" event), the application does not close, the channel does not
# change. Without the browser, nothing changes compared to 0.7.7. Only attribute reads in memory (sys.modules), no
# imports, disk, or waits on the enigma2 thread.

def _navigatorSiControlor():
	"""(launcher module or None, navigator open or None, controller HbbTV or None), only from what is already loaded:
	an unloaded module means nothing has opened since startup."""
	L = sys.modules.get("Plugins.Extensions.HdsNavigator.lansator")
	nav = None
	if L is not None:
		try:
			nav = L.activ()
		except Exception:
			nav = None
	c = None
	P = sys.modules.get("Components.HdsHbbtvPornire")
	if P is not None:
		lista = getattr(P, "_CONTROLOR", None) or []
		c = lista[0] if lista else None
	return L, nav, c


class PesteNavigator(object):
	"""Assistant window contract over the browser: ready() before each window, restore() after the last one. The token
	remembers what we did (browser hidden, controller keys unlinked) and to whom; restore() puts back only that much,
	once, and only if it is the same browser and it still needs it (a page hidden in the meantime by the application
	remains hidden, a closed page has nothing to resume)."""

	def __init__(self, gaseste=None):
		self._gaseste = gaseste or _navigatorSiControlor
		self._jeton = None

	@staticmethod
	def _const(L, nume):
		return getattr(L, nume, nume.lower())

	def _lucreaza(self, L, nav, c):
		"""The browser holds the screen (on screen or hiding still in progress) or the HbbTV controller holds the keys."""
		if nav is not None and (nav.stare == self._const(L, "ARATAT") or getattr(nav, "_fb_blocat", False)):
			return True
		return c is not None and c.nav is not None and bool(getattr(c, "_taste", False))

	def tine(self):
		"""An assistant window opened now would be under the browser or the application would take its keys (or we suspended
		the browser for a window)."""
		try:
			L, nav, c = self._gaseste()
			if self._jeton is not None and self._jeton["nav"] is not nav:
				self.reda()      # The suspended browser has closed: nothing to restore on another one.
			return self._jeton is not None or self._lucreaza(L, nav, c)
		except Exception as e:
			_jurnal("navigatorul: %r" % (e,))
			return False

	def suspendat(self):
		return self._jeton is not None

	def anunta(self, text):
		if self.suspendat():
			return False
		try:
			_L, nav, _c = self._gaseste()
			f = getattr(nav, "anuntAsistenta", None)
			return bool(f and f(text))
		except Exception:
			return False

	def gata(self, trezeste=None, sigur=False):
		"""Before an assistant window: True when it can open now (the screen and keys belong to enigma2); False
		when waiting (browser hiding is in progress, wake() comes when ready, or a HbbTV application is
		loading: a window over the bar would close it) and it tries at the next tick."""
		try:
			L, nav, c = self._gaseste()
			j = self._jeton
			if j is not None and j["nav"] is not nav:
				# The browser from suspension has closed (or another one took its place): we do not touch another one.
				self._jeton = j = None
			hbbtv = c is not None and c.nav is not None and c.nav is nav
			if nav is not None and nav.stare in (self._const(L, "PORNIRE"), self._const(L, "INCARCARE")) and \
					not (hbbtv and c.fundal):
				# Loading: at the first page it would take the screen over the window (an auto-started application remains hidden).
				return False
			if j is None and not self._lucreaza(L, nav, c):
				return True
			if hbbtv and not c.fundal and not c.aratat and (not c.pornita or getattr(c, "_asteapta_arata", False)):
				# First page or show() still expected: Controller._askShow would close the application ("another window over
				# the bar"); TERMEN_ARATA_MS (10 s) leaves it hidden, then the window opens.
				return False
			if j is None:
				j = self._jeton = {"nav": nav, "controlor": c if hbbtv or (c is not None and c.nav is not None) else None,
					"ascuns": False, "taste": False}
				_jurnal("ferestrele asistentei peste navigator: suspendat (mod %s, stare %s)" % (
					getattr(nav, "mod", "-"), getattr(nav, "stare", "-")))
			if c is not None and c.nav is not None and getattr(c, "_taste", False):
				c._legaTaste(False)
				j["taste"] = True
				j["controlor"] = c
			if nav is not None and nav.stare == self._const(L, "ARATAT"):
				j["ascuns"] = True
				nav.ascunde(trezeste)
				return False
			return not getattr(nav, "_fb_blocat", False) if nav is not None else True
		except Exception as e:
			_jurnal("suspendarea navigatorului: %r" % (e,))
			return not sigur

	def reda(self):
		"""After the last window: controller keys linked back and page resumed, only what we took, once. -> True
		when something was suspended."""
		j, self._jeton = self._jeton, None
		if j is None:
			return False
		try:
			L, nav, c = self._gaseste()
			c0 = j["controlor"]
			if j["taste"] and c0 is not None and c0 is c and c.nav is not None and not c.fundal and \
					not getattr(c, "_taste", False) and (j["nav"] is None or c.nav is j["nav"]):
				c._legaTaste(True)
			if j["ascuns"] and nav is not None and nav is j["nav"] and nav.stare == self._const(L, "ASCUNS"):
				if c is not None and c.nav is nav:
					# HbbTV: only if the application still wants to be seen (a hide() of its own in the meantime remains).
					if c.aratat and not c.fundal:
						nav.reia()
				else:
					nav.reia()
			_jurnal("ferestrele asistentei peste navigator: redat")
		except Exception as e:
			_jurnal("reluarea navigatorului: %r" % (e,))
		return True


class HdsAsistentaSemn(Screen):
	skin = SKIN_BANDA

	def __init__(self, session):
		Screen.__init__(self, session)
		self.skinName = "HdsAjutorDistantaSemn"
		self["text"] = StaticText("")

	def pune(self, text, cale=""):
		self["text"].setText("%s  ·  %s" % (text, cale) if cale else text)


# ---------------------------------------------------------------- the controller (observer + clock + messages)

class Controler(object):
	def __init__(self, session):
		self.session = session
		self.banda = None
		self.fereastraMesaj = None
		self.ceas = eTimer()
		self.ceas.callback.append(self._tic)
		self._mesaje = []
		# MESSAGES IN STANDBY (at _tick): the session that put the messages in the queue (its ID), so a new session does not see the
		# old one's messages (like for conclusions, A.fereastraVeche).
		self._mesaje_ses = None
		self._mesaj_liber_la = 0.0
		self._mesaj_aratat = None
		# MSG1412A: long message window open now (stays until OK; the next message and the question wait for it).
		self._dlgMesaj = None
		self._concluzii = []
		self._stare_vazuta = None
		# the session seen as active (its ID): at its end, if the team sent conclusions, the window once more.
		self._id_activ = None
		# the team's questions (op "question", A.Question) to open on the TV and (nr, window) of the one opened.
		self._intrebari = []
		self.fereastraIntrebare = None
		self._afisareIntrebare = None
		# the questions (nr) for which the user chose "Write answer": upon opening from the queue, the keyboard comes, not the window.
		self._deScris = set()
		# over the browser (0.7.8, ASV4): the contract, the windows to show while the browser holds the screen ((type, data):
		# "conclusions" (entry, la_sfarsit) and "announcement" text; team messages remain in _messages) and the open window.
		self.navigator = PesteNavigator()
		self._coadaNav = []
		self._dlgNav = None
		# the conclusion windows (and the end one) that are waiting to be able to open now ((entry, la_sfarsit)):
		# at every tick, over any screen; those of an old session no longer open (A.fereastraVeche).
		self._amanate = []

	def instaleaza(self):
		A.adaugaObservator(self._schimbare)
		self._schimbare()

	def cereMesaj(self, text):
		"""Called from the session thread (broker): puts a message in the queue; _tick shows it on the enigma2 thread. -> STANDBY
		when the receiver is in standby (the message remains in the queue, unseen, until it exits standby: MESSAGES IN STANDBY,
		at _tick), otherwise None (shown as before)."""
		ses = A.sesiune()
		id_ = getattr(ses, "id", None)
		if self._mesaje and id_ != self._mesaje_ses:
			# the remaining messages of another session (kept in standby) no longer make sense next to the new ones.
			del self._mesaje[:]
		self._mesaje_ses = id_
		# MSG1412A: the lines kept (up to 2000 of signs), without control signs, like for conclusions.
		self._mesaje.append(A.curataConcluzii(text) or text)
		if _inStandby():
			return MESAJ_IN_STANDBY
		return None

	def cereConcluzii(self, text):
		"""Called from the session thread (op "conclusions"): keeps the conclusions on the receiver (they are reread from the assistant
		screen and from the web) and puts them in the queue; _tick opens the window on the enigma2 thread. -> number of signs."""
		ses = A.sesiune()
		intrare = A.salveazaConcluzii(text, ses.id if ses is not None else None)
		if not intrare:
			return 0
		self._concluzii.append(intrare)
		return len(intrare["text"])

	def _schimbare(self):
		ses = A.sesiune()
		if ses is not None and ses.activa():
			if self.banda is None:
				try:
					self.banda = self.session.instantiateDialog(HdsAsistentaSemn)
				except Exception as e:
					_jurnal("banda: %r" % (e,))
			self._tic()
			self.ceas.start(1000, False)
		else:
			if self.banda is not None:
				try:
					self.banda.hide()
				except Exception:
					pass
			# the end of the session (conclusion window, remaining messages) is handled by _tick at the next second, not here:
			# the stop can come from a screen that closes immediately after (Red on the assistant screen).
			if self._id_activ is not None or self._mesaje or self._concluzii or self._coadaNav or self._amanate or \
					self.navigator.suspendat():
				self.ceas.start(1000, False)
			else:
				self.ceas.stop()

	def _tic(self):
		import time
		# net: the work requested by the session thread on the enigma2 thread, if the wake-up via reactor did not arrive.
		try:
			_peFir.goleste()
		except Exception as e:
			_jurnal("coada: %r" % (e,))
		ses = A.sesiune()
		if ses is not None and getattr(ses, "paza", None) is not None:
			ses.paza.ui()
		activa = ses is not None and ses.activa()
		if self._afisareIntrebare is not None:
			q, _dlg, callback = self._afisareIntrebare
			if A.intrebareCuNr(q.id) is not q:
				A._inchideLaTermen(q)
				self.inchideIntrebare(q.id)
			else:
				# And after the late handover of the browser, if onShow has already passed.
				callback()
		if self._intrebari:
			self._deschideIntrebarea(activa)
		# messages: in order, each at least MESAJ_S seconds (and after stopping, those remaining in the queue); not while a team
		# question is open: the message window, non-modal and on top, would cover it (seen on the receiver over Yes/No). While
		# the browser holds the screen, messages, conclusions, and announcements come over it, modal (_overBrowser).
		# MESSAGES IN STANDBY (assistant AS351, 02.12.2026: in standby the message "shows" on a dark screen and leaves the
		# queue after MESAJ_MAX_S, unseen): while the receiver is in standby, messages remain in the queue and show upon exit,
		# like conclusions: even after the end of the session that sent them, unless another session is running now.
		if self._mesaje and activa and self._mesaje_ses is not None and getattr(ses, "id", None) != self._mesaje_ses:
			_jurnal("%d mesaje ale sesiunii %s nu se mai arata: merge alta sesiune" % (len(self._mesaje), self._mesaje_ses))
			del self._mesaje[:]
		standby = bool(self._mesaje) and _inStandby()
		if self._pesteNavigator():
			pass
		elif standby:
			pass
		elif self._mesaje and self._dlgMesaj is None and time.time() >= self._mesaj_liber_la and \
				self.fereastraIntrebare is None and not self._deScris:
			if mesajLung(self._mesaje[0]):
				# MSG1412A: scrolled window, until OK; when it cannot open now, at the next tick.
				if self._arataMesajLung(self._mesaje[0]):
					self._mesaje.pop(0)
			else:
				self._mesaj_aratat = self._mesaje.pop(0)
				self._arataMesaj(self._mesaj_aratat)
				self._mesaj_liber_la = time.time() + MESAJ_S
		while self._concluzii:
			self._arataConcluzii(self._concluzii.pop(0))
		# the conclusion windows that could not be opened at the previous tick (a closing in progress, standby).
		self._deschideAmanate()
		if activa:
			self._id_activ = getattr(ses, "id", None) or self._id_activ
		elif self._id_activ is not None:
			# the session has ended (user, deadline, server): its conclusions once more, with thanks.
			id_ = self._id_activ
			self._id_activ = None
			c = A.ultimeleConcluzii()
			de_om = A.opritDeOm(id_)
			if c and c.get("id") == id_:
				self._arataConcluzii(dict(c, de_om=True) if de_om else c, la_sfarsit=True)
			elif de_om:
				# CR4 (0.7.8, Eduard 18.11 17:25): stopped by the user without conclusions: still the window, with confirmation and thanks.
				self._arataConcluzii({"text": "", "ora": 0, "id": id_, "de_om": True}, la_sfarsit=True)
			# and a short, non-modal announcement when it stopped without the user (team closed it, time passed): the user
			# finds out it ended even when the conclusion window is already open or has been closed (orion_bilo, 14.11.2026).
			self._anuntaSfarsit(id_)
		self._redaDacaLiber()
		if not activa:
			if self.banda is not None:
				self.banda.hide()
			if not self._mesaje and not self._coadaNav and not self._amanate and not self.navigator.suspendat():
				self.ceas.stop()
			return
		# the request was approved (waiting -> connected): the user finds out, wherever they are on the receiver (on the assistant screen
		# it already says "Connected."); after an interface restart, the previous state is unknown, so it is not announced.
		if self._stare_vazuta == A.ASTEAPTA and ses.stare == A.CONECTAT and not self._ecranAsistenta():
			self._anunta(_(TEXT_CONECTAT), "anuntul conectarii")
		self._stare_vazuta = ses.stare
		if self.banda is not None:
			q = A.intrebareDeschisa()
			if q is not None and q["asteapta_afisarea"] and q["dialog_asteptat"] == "HdsAsistentaConcluzii":
				# The non-modal banner leaves the conclusions and user keys intact.
				self.banda.pune(q["motiv_asteptare"])
				self.banda.show()
				return
			if self._ecranAsistenta():
				self.banda.hide()
				return
			# always from where it stops; on the left what the team is doing ("working now" after any request, "finished..." after
			# conclusions), otherwise that it is started and until when ("until DD.MM, HH:MM" / "without end").
			activitate = _activitate(ses)
			self.banda.pune(activitate or A.textPana(ses, banda=True), _(TEXT_OPRESTI) % A.drumMeniu(scurt=True))
			self.banda.show()

	def _anuntaSfarsit(self, id_):
		try:
			text = A.textSfarsit(id_)
		except Exception as e:
			_jurnal("anuntul de sfarsit: %r" % (e,))
			return
		if text:
			self._anunta(text, "anuntul de sfarsit")

	def _anunta(self, text, ce):
		"""The short, non-modal announcement (HdsAnuntRetea), as before; while the browser holds the screen it comes over it, modal."""
		if self.navigator.tine():
			self._coadaNav.append(("anunt", text))
			return
		try:
			from Screens import HdsAnuntRetea
			HdsAnuntRetea.arata(self.session, text, "info")
		except Exception as e:
			_jurnal("%s: %r" % (ce, e))

	def _ecranAsistenta(self):
		"""The assistant screen is on top (it shows the status and time): the banner does not show over it."""
		try:
			dlg = self.session.current_dialog
			return type(dlg).__name__ in ECRANE_FARA_BANDA
		except Exception:
			return False

	def _arataMesaj(self, text):
		# own window (not the network announcement one, which could be placed over it), non-modal, on top of any screen:
		# it does not take anyone's keys; stays until the first key pressed after MESAJ_TASTA_MS (the key goes further),
		# at most MESAJ_MAX_S.
		try:
			from Screens import HdsAnuntRetea
			if self.fereastraMesaj is None:
				self.fereastraMesaj = self.session.instantiateDialog(HdsAnuntRetea.HdsAnuntRetea)
			self.fereastraMesaj.anunta("%s %s" % (_("Mesaj de la HD Satelit:"), text), "info",
				durata_ms=MESAJ_MAX_S * 1000, ascunde_la_tasta=MESAJ_TASTA_MS)
		except Exception as e:
			_jurnal("mesaj: %r" % (e,))

	def _arataMesajLung(self, text):
		"""MSG1412A: the message that does not fit on the banner, in the image information window (MessageBox: on pages,
		Up/Down and CH+/CH-, with "page 1 of 3"), modal, until OK or EXIT, over any screen. -> True when it opened;
		False when it cannot now (a closing in progress, question open): it remains in the queue for the next tick. A
		question waiting in the queue does not stop it (it waits for it: _openQuestion)."""
		if self.fereastraIntrebare is not None or self._deScris or not self._poateDeschide() or _inStandby():
			return False
		try:
			from Screens.MessageBox import MessageBox
			if self.fereastraMesaj is not None:
				# a short message still on the banner would stay over the window.
				self.fereastraMesaj.ascunde()
			self._mesaj_aratat = None
			self._dlgMesaj = _deschideMesajLung(self.session, self._dupaMesajLung, text)
		except Exception as e:
			_jurnal("mesajul lung: %r" % (e,))
			self._dlgMesaj = None
		return True

	def _dupaMesajLung(self, *rez):
		"""The long message window closed (OK or EXIT): the next message or the question that was waiting, immediately."""
		self._dlgMesaj = None
		self._mesaj_liber_la = 0.0
		self._redaDacaLiber()
		self._trezesteTic()

	def _arataConcluzii(self, intrare, la_sfarsit=False, verifica_navigatorul=True):
		"""Conclusion window (modal, until OK), opened immediately over any screen (menu, plugin, movie, channel image,
		assistant screen); when Session.open cannot open now (a closing in progress, standby), at the next tick
		(_openDeferred). At the end of the session, it does not open a second time if it is still open. 0.7.6 (ASF,
		assistant 222923): on the assistant screen immediately. 0.7.8 (ASV4): while the browser holds the screen, the window
		comes over it (_overBrowser), not unseen under it. Before, over a screen other than the assistant's,
		the window went into the notification queue and opened only at the channel image: a user who had stopped the assistant
		and started it again from the menu saw "Assistant stopped at your request" of the old session over the new one, 8
		minutes later. Now it opens immediately, and one from a session other than the one running no longer opens."""
		if verifica_navigatorul and self.navigator.tine():
			self._coadaNav.append(("concluzii", (intrare, la_sfarsit)))
			return
		self._amanate.append((intrare, la_sfarsit))
		self._deschideAmanate()

	def _deschideAmanate(self):
		"""The first conclusion window that is waiting, if it can open now; those of an old session (another session is
		running now) and the end one when the conclusion window is already open are left. The controller clock remains
		running while waiting for one."""
		while self._amanate:
			intrare, la_sfarsit = self._amanate[0]
			try:
				from Screens.HdsAsistenta import HdsAsistentaConcluzii
				if _fereastraVeche(intrare):
					self._amanate.pop(0)
					_jurnal("concluziile sesiunii %s nu se mai arata: merge alta sesiune" % (intrare.get("id"),))
					continue
				if la_sfarsit and HdsAsistentaConcluzii.deschise:
					self._amanate.pop(0)
					continue
				if not self._poateDeschideFereastra():
					self.ceas.start(1000, False)
					return
			except Exception as e:
				self._amanate.pop(0)
				_jurnal("concluzii: %r" % (e,))
				return
			self._amanate.pop(0)
			try:
				continut = dict(intrare, sfarsit=True) if la_sfarsit else intrare
				self.session.open(HdsAsistentaConcluzii, continut)
			except Exception as e:
				_jurnal("concluzii: %r" % (e,))
			# one per tick: after an opening, Session.open waits until the new window runs.
			return

	def _poateDeschideFereastra(self):
		"""An assistant window can open now over the top screen: Session.open can, the receiver is not in standby,
		and the team's question (or its keyboard) is not open."""
		if self.fereastraIntrebare is not None or self._intrebari or self._deScris or not self._poateDeschide():
			return False
		try:
			from Screens import Standby
			return not Standby.inStandby
		except Exception:
			return True

	def _poateDeschidePesteAsistenta(self):
		"""The assistant screen is up, running, and no closing is waiting (otherwise Session.open would fail)."""
		return self._ecranAsistenta() and self._poateDeschide()

	def _poateDeschide(self):
		"""The top screen is running and no closing is waiting: Session.open can open a window now."""
		s = self.session
		if not getattr(s, "in_exec", False):
			return False
		try:
			return not s.delay_timer.isActive()
		except Exception:
			return False

	# ---- over the browser (0.7.8, ASV4)

	def _ocupatDeNoi(self):
		"""An assistant window is open or coming immediately (question, keyboard, message, or conclusions)."""
		return self.fereastraIntrebare is not None or bool(self._deScris) or self._dlgNav is not None or \
			bool(self._intrebari) or self._dlgMesaj is not None

	def _pesteNavigator(self):
		"""The windows from _queueNav and the team messages while the browser holds the screen: one by one, modal (OK or EXIT
		closes them, the message also by itself after MESAJ_S), after the browser has hidden. -> True when they were
		handled here (shown or waiting); False: messages go on the usual, non-modal path."""
		mesaj_nav = bool(self._mesaje) and self.navigator.tine()
		if not self._coadaNav and not mesaj_nav:
			return False
		if not self.navigator.tine():
			# the browser closed in the meantime: the expected windows show as if without a browser.
			coada, self._coadaNav = self._coadaNav, []
			for fel, date in coada:
				if fel == "concluzii":
					self._arataConcluzii(date[0], date[1], verifica_navigatorul=False)
				else:
					self._anunta(date, "anuntul")
			return False
		lung = mesaj_nav and not self._coadaNav and mesajLung(self._mesaje[0])
		ocupat = self._ocupatDeNoi()
		if lung:
			# MSG1412A: the question in the queue waits for the long message (_openQuestion), so it does not stop it.
			ocupat = self.fereastraIntrebare is not None or bool(self._deScris) or self._dlgNav is not None or \
				self._dlgMesaj is not None
		if ocupat or not self._poateDeschide():
			return True
		if mesaj_nav and not self._coadaNav:
			if time.time() < self._mesaj_liber_la:
				return True
			text = "%s %s" % (_("Mesaj de la HD Satelit:"), self._mesaje[0])
			if not lung and self.navigator.anunta(text):
				self._mesaje.pop(0)
				self._mesaj_aratat = None
				self._mesaj_liber_la = time.time() + MESAJ_S
				return True
		if not self.navigator.gata(self._trezesteTic):
			return True
		try:
			from Screens.MessageBox import MessageBox
			if self._coadaNav:
				fel, date = self._coadaNav.pop(0)
				if fel == "concluzii":
					from Screens.HdsAsistenta import HdsAsistentaConcluzii
					intrare, la_sfarsit = date
					if (la_sfarsit and HdsAsistentaConcluzii.deschise) or _fereastraVeche(intrare):
						return True
					continut = dict(intrare, sfarsit=True) if la_sfarsit else intrare
					self._dlgNav = self.session.openWithCallback(self._dupaFereastraNav, HdsAsistentaConcluzii, continut) or True
				else:
					self._dlgNav = self.session.openWithCallback(self._dupaFereastraNav, MessageBox, date,
						MessageBox.TYPE_INFO, timeout=MESAJ_S) or True
				return True
			text = self._mesaje.pop(0)
			self._mesaj_aratat = None
			if mesajLung(text):
				# MSG1412A: the long message, scrolled, until OK (not 8 s).
				self._dlgNav = self._dlgMesaj = _deschideMesajLung(self.session, self._dupaFereastraNav, text)
			else:
				self._dlgNav = self.session.openWithCallback(self._dupaFereastraNav, MessageBox, "%s %s" % (
					_("Mesaj de la HD Satelit:"), text), MessageBox.TYPE_INFO, timeout=MESAJ_S) or True
		except Exception as e:
			_jurnal("fereastra peste navigator: %r" % (e,))
			self._dlgNav = None
		return True

	def _dupaFereastraNav(self, *rez):
		"""The message, announcement, or conclusions from over the browser closed (OK, EXIT, time): the next one, or page
		back."""
		self._dlgNav = None
		self._dlgMesaj = None
		self._redaDacaLiber()
		if self._coadaNav or self._mesaje:
			self._trezesteTic()

	def _redaDacaLiber(self):
		"""The browser suspended by us receives the screen and keys back when no assistant window is open
		anymore and none is waiting to come over it (two questions in a row: a single resume)."""
		if not self.navigator.suspendat() or self._ocupatDeNoi() or self._coadaNav or self._mesaje or self._concluzii:
			return
		if self._id_activ is not None:
			ses = A.sesiune()
			if ses is None or not ses.activa():
				# _tick adds the end windows first; the page does not return between them and the question.
				return
		self.navigator.reda()

	# ---- the team's question (op "question", 0.7.7)

	def cereIntrebare(self, q):
		"""Called from the session thread (_question): puts the question in the queue; _tick opens it on the enigma2 thread."""
		if A.asteaptaAfisarea(q):
			self._intrebari.append(q)

	def _deschideIntrebarea(self, activa):
		"""First question from queue, on TV: a Yes/No window (MessageBox) with question options, first selected (no
		options: No), with question time remaining, over any screen, when Session.open can open now (otherwise at
		next tick). In standby not shown: team finds out on the spot. Message window hides while it stands. FAJ1612L
		(AS1032): the start question ("Cu ce te ajut?") is not closed in standby; it stays open, so the web page
		shows it, and it opens on the TV at the first tic after the receiver wakes up."""
		q = self._intrebari[0]
		if not activa or A.sesiune() is not q.sesiune:
			A.inchideIntrebarea(q.id, "oprita")
		if q.gata.is_set() or q.ramasS() <= 0 or not activa:
			A._inchideLaTermen(q)
			self._intrebari.pop(0)
			self._deScris.discard(q.id)
			return
		try:
			from Screens import Standby
			if Standby.inStandby:
				if getattr(q, "inceput", False):
					A.amanaAfisarea(q, "standby")
					return
				self._intrebari.pop(0)
				self._deScris.discard(q.id)
				A.inchideIntrebarea(q.id, "standby")
				return
		except Exception:
			pass
		if not self._poateDeschide():
			A.amanaAfisarea(q, "interfata")
			return
		if self.fereastraIntrebare is not None:
			# an old question remaining on the screen (replaced by this one) closes first, so the user sees only the current
			# question; the new one opens at the next tick (after a closing, Session.open must wait).
			self._inchideFereastraIntrebarii()
			return
		# Already open conclusions remain the user's; the question waits for their closing.
		modul = sys.modules.get("Screens.HdsAsistenta")
		concluzii = getattr(modul, "HdsAsistentaConcluzii", None)
		if getattr(concluzii, "deschise", 0):
			A.amanaAfisarea(q, "concluzii", "HdsAsistentaConcluzii")
			return
		if self._dlgMesaj is not None or (self._mesaje and mesajLung(self._mesaje[0]) and not _inStandby()):
			# MSG1412A: the long message (the explanation before the question, usually) is read first, until OK; and when it
			# came in the queue before it, but has not opened yet.
			A.amanaAfisarea(q, "mesaj", "MessageBox")
			return
		if not self.navigator.gata(self._trezesteTic, sigur=True):
			# 0.7.8 (ASV4): the browser hides first (or the HbbTV application is still loading); at the next tick.
			A.amanaAfisarea(q, "navigator")
			return
		A.amanaAfisarea(q, "deschidere", "MessageBox")
		self._intrebari.pop(0)
		if q.id in self._deScris:
			self._deschideTastatura(q)
			return
		try:
			from Screens.MessageBox import MessageBox
			if self.fereastraMesaj is not None:
				# the message still on the screen (the user hasn't pressed any key since it came) comes again after the question (the team sends a
				# message often, then a question); one closed by the user remains only in the log.
				pe_ecran = getattr(self.fereastraMesaj, "shown", None)
				if pe_ecran is None:
					# a window without its state (other than HdsAnuntRetea): as before, in the first MESAJ_S seconds.
					import time
					pe_ecran = time.time() < self._mesaj_liber_la
				self.fereastraMesaj.ascunde()
				if self._mesaj_aratat is not None and pe_ecran:
					self._mesaje.insert(0, self._mesaj_aratat)
				self._mesaj_aratat = None
				self._mesaj_liber_la = 0.0
			lista = [(eticheta, str(i)) for i, eticheta in enumerate(q.etichete)]
			if getattr(q, "scris", False):
				# the written answer (0.7.8): the last line; at "*" alone it is the only one, so already chosen
				# AST8: the initial question has its label ("Something else, I'll write").
				lista.append((getattr(q, "eticheta_scris", None) or _(A.TEXT_INTREBARE_SCRIE), A.INTREBARE_SCRIS))
			inchisa = [False]

			def dupa(rez=None):
				if not inchisa[0]:
					inchisa[0] = True
					self._dupaIntrebare(q.id, rez)

			dlg = self.session.openWithCallback(dupa, clasaIntrebare(), q.text,
				MessageBox.TYPE_YESNO, timeout=0, timeout_default=INTREBARE_TERMEN, list=lista,
				default=0, title=_(A.TEXT_INTREBARE_TITLU), randuri=INTREBARE_RANDURI)
			if inchisa[0]:
				return
			if dlg is None:
				# Session can refuse/postpone the opening. The technical budget remains the initial one.
				if not q.gata.is_set():
					self._intrebari.insert(0, q)
				return
			_asteaptaTasteleIntrebarii(dlg)
			self.fereastraIntrebare = (q.id, dlg)
			if q.gata.is_set():
				# Web/stop during construction: this dialog must also be withdrawn.
				self._inchideFereastraIntrebarii()
				return

			confirmata = [False]

			def afisata():
				if not confirmata[0] and not inchisa[0]:
					confirmata[0] = self._confirmaAfisarea(q, dlg)
					if confirmata[0] and self._afisareIntrebare is not None and self._afisareIntrebare[0] is q:
						self._afisareIntrebare = None

			# onShown is in execBegin, before show(). We request both the drawing and the execution.
			dlg.onShown.append(afisata)
			dlg.onShow.append(afisata)
			self._afisareIntrebare = (q, dlg, afisata)
			afisata()  # the synchronous opening has already passed through both callbacks.
		except Exception as e:
			_jurnal("intrebarea: %r" % (e,))
			A.inchideIntrebarea(q.id, "nearatata: %s" % type(e).__name__)

	def _confirmaAfisarea(self, q, dlg):
		"""The identity of the window and the question, the execution and the drawing confirm the start of the answer."""
		f = self.fereastraIntrebare
		if f is None or f[0] != q.id or f[1] is not dlg or q.gata.is_set():
			return False
		if _inStandby():
			if getattr(q, "inceput", False):
				# FAJ1612L: wait for the wake-up; the web page keeps showing the start question
				A.amanaAfisarea(q, "standby")
			else:
				A.inchideIntrebarea(q.id, "standby")
			return False
		if self.session.current_dialog is not dlg or not self._poateDeschide() or \
				not getattr(dlg, "execing", False) or not getattr(dlg, "shown", False):
			return False
		if not self.navigator.gata(self._trezesteTic, sigur=True) or not A.confirmaAfisarea(q):
			return False
		# The callback becomes inert; we do not move the list that Screen is traversing now.
		# MessageBox decreases the first second in initTimeout if it is already in execution.
		# Its clock starts only now, with the same budget as the TV/web object.
		dlg.initTimeout(max(1, q.ramasS()) + 1)
		dlg.startTimer()
		return True

	def _dupaIntrebare(self, nr, rez):
		"""Window answer: OK on a variant ("0", "1" ...) is the user's answer; EXIT (False) closes without an answer;
		the window time (INTREBARE_TERMEN) and the closing by us (INTREBARE_INCHISA) no longer change anything."""
		if self.fereastraIntrebare is not None and self.fereastraIntrebare[0] == nr:
			self.fereastraIntrebare = None
		if self._afisareIntrebare is not None and self._afisareIntrebare[0].id == nr:
			self._afisareIntrebare = None
		if isinstance(rez, str) and rez.isdigit():
			A.raspundeIntrebare(nr, int(rez), "televizor")
		elif rez == getattr(A, "INTREBARE_SCRIS", None):
			# "Write answer" (0.7.8): the same question opens from the queue as a keyboard, on the enigma2 thread, at tick.
			q = A.intrebareCuNr(nr)
			if q is not None and q.scris:
				self._deScris.add(nr)
				self._intrebari.insert(0, q)
				self._trezesteTic()
		elif rez is False or rez is None or rez is True:
			# True: Green (alwaysOK of the Yes/No window) is not a variant; like EXIT, so the team doesn't wait in vain for the whole time.
			A.inchideIntrebarea(nr, "exit")
		# 0.7.8 (ASV4): browser page back, if no more assistant window comes (once).
		self._redaDacaLiber()

	def _trezesteTic(self):
		"""_tick immediately (after closing the current window), not at the next second of the clock; the clock remains the net."""
		try:
			_trezeste(self._tic)
		except Exception as e:
			_jurnal("trezirea intrebarii: %r" % (e,))

	def _deschideTastatura(self, q):
		"""Open the TV keyboard. Green or OK submits the reply. The opening question
		can also time out while idle. Web replies and session stop close the keyboard."""
		self._deScris.discard(q.id)
		try:
			from Screens.VirtualKeyBoard import VirtualKeyBoard
			if self.fereastraMesaj is not None:
				self.fereastraMesaj.ascunde()
			if not A.incepeScrisul(q.id, tastatura=True):
				return
			dlg = self.session.openWithCallback(lambda text=None, nr=q.id: self._dupaTastatura(nr, text), VirtualKeyBoard,
				title=q.text, text=getattr(q, "ciorna_inceput", ""), windowTitle=_(A.TEXT_INTREBARE_TITLU))
			if dlg is None:
				raise RuntimeError("tastatura nu s-a deschis")
			dlg.hdsRaspunsScris = True
			_prelungesteScrisulLaTaste(dlg, q.id)
			self.fereastraIntrebare = (q.id, dlg)
		except Exception as e:
			_jurnal("tastatura raspunsului: %r" % (e,))
			A.gataScrisul(q.id)
			# without a keyboard, the user chooses everything from the question window (the variants, or EXIT).
			if A.intrebareCuNr(q.id) is not None:
				self._intrebari.insert(0, q)

	def _dupaTastatura(self, nr, text=None):
		"""The answer keyboard closed. A text (cleaned, non-empty) is the user's answer; if the question closed in the meantime,
		the user finds out on the screen (they don't lose in silence what they wrote). EXIT or an empty text: back to the question
		window, via the queue (tick). A closing done by us (close(None), after fereastraIntrebare was removed) does nothing."""
		try:
			self._dupaTastaturaIntrebarii(nr, text)
		finally:
			# 0.7.8 (ASV4): browser page back, if no more assistant window comes (once).
			self._redaDacaLiber()

	def _dupaTastaturaIntrebarii(self, nr, text):
		al_nostru = self.fereastraIntrebare is not None and self.fereastraIntrebare[0] == nr
		if al_nostru:
			self.fereastraIntrebare = None
		A.gataScrisul(nr)
		text = A.curataRaspunsScris(text) if isinstance(text, str) else ""
		if text:
			if not A.raspundeIntrebareText(nr, text, "televizor"):
				self._anunta(_(A.TEXT_INTREBARE_INCHISA), "anuntul intrebarii inchise")
			return
		if not al_nostru:
			return
		ses = A.sesiune()
		if ses is not None and A.textInceputNeterminat(ses):
			ses._scrie_stare()
		q = A.intrebareCuNr(nr)
		if q is not None:
			self._intrebari.insert(0, q)
			self._trezesteTic()

	def inchideIntrebare(self, nr):
		"""On the enigma2 thread, after the session thread received the answer (or time passed, or it was answered from the
		web): question no. leaves the queue, and its window closes before the team receives the answer, so that an OK key
		sent later by the team cannot choose it instead of the user. -> True."""
		self._intrebari = [q for q in self._intrebari if q.id != nr]
		self._deScris.discard(nr)
		if self._afisareIntrebare is not None and self._afisareIntrebare[0].id == nr:
			self._afisareIntrebare = None
		if self.fereastraIntrebare is not None and self.fereastraIntrebare[0] == nr:
			self._inchideFereastraIntrebarii()
		return True

	def _inchideFereastraIntrebarii(self):
		"""Closes only our dialog. If it is covered, Screen.close withdraws it at the next execution, without
		closing the screen on top and without leaving an unseen dialog with zero timeout."""
		f = self.fereastraIntrebare
		self.fereastraIntrebare = None
		if f is None:
			return
		try:
			if self.session.current_dialog is f[1] or not getattr(f[1], "execing", False):
				# the answer keyboard (0.7.8) gives the text upon closing: None, so nothing seems written by the user.
				f[1].close(None if getattr(f[1], "hdsRaspunsScris", False) else INTREBARE_INCHISA)
		except Exception as e:
			_jurnal("inchiderea intrebarii: %r" % (e,))


_controler = [None]


def dialogPrioritar(session):
	"""Keep background popups out of the entire question/keyboard exchange."""
	c = _controler[0]
	return c is not None and c.session is session and c._ocupatDeNoi()


def instaleaza(session):
	"""Called once from mytest.py: prepares the sign controller and resumes a remaining session (after an interface
	restart)."""
	if _controler[0] is None:
		_controler[0] = Controler(session)
		_controler[0].instaleaza()
	reia(session)


# ---------------------------------------------------------------- the receiver tools given to the broker

def _lucreazaAcum():
	try:
		return A.lucreazaAcum()
	except Exception:
		return False


def _activitate(ses):
	"""The banner text about what the team is doing (A.textActivitate), or "" at any error."""
	try:
		return A.textActivitate(ses)
	except Exception:
		return ""


def _fereastraVeche(intrare):
	"""The conclusion window belongs to a session other than the one running now (A.fereastraVeche); False at any error."""
	try:
		return bool(A.fereastraVeche(intrare))
	except Exception:
		return False


def _trezeste(functie):
	"""Puts the function on the enigma2 thread (e2reactor: callFromThread wakes the loop)."""
	from twisted.internet import reactor
	reactor.callFromThread(functie)


# the work on the enigma2 thread requested by the session thread (screen text, keys, text)
_peFir = Control.PeFir(trezeste=_trezeste)
# while the session thread waits for an answer from the enigma2 thread
TERMEN_FIR_S = 15
# clocks for key sequences in progress
_vii = set()


def _session():
	c = _controler[0]
	return c.session if c is not None else None


def _stivaAcum():
	s = _session()
	return Control.stiva(s) if s is not None else []


def _navigatorDeschis():
	"""Navigator row opened over the screen (HbbTV or web), or "": it is a separate process, the stack does not see it."""
	try:
		from Plugins.Extensions.HdsNavigator import lansator
		return lansator.textAsistenta()
	except Exception as e:
		_jurnal("navigatorul: %r" % (e,))
		return ""


def _hbbtvStare():
	"""Hbbtv op: controller snapshot is read only on the enigma2 thread."""
	def lucru(gata):
		from Components.HdsHbbtvPornire import stareAsistenta
		gata(stareAsistenta())
	return _peFir.cere(lucru, TERMEN_FIR_S)
def _semnNavigatorCaptura():
	"""Scalar identity (id, state, pid), without text or duration."""
	try:
		from Plugins.Extensions.HdsNavigator import lansator
	except ImportError:
		return None
	navigator = lansator.activ()
	return (id(navigator), navigator.stare, navigator._pid) if navigator is not None else None


def _semnVideoYouTube():
	"""The decoder loan belongs to the GUI thread. Do not load an idle browser."""
	module = sys.modules.get("Plugins.Extensions.HdsNavigator.lansator")
	read = getattr(module, "semnVideoYouTube", None)
	if read and module.activ() is not None:
		return _peFir.cere(lambda done: done(read()), TERMEN_FIR_S)


def _ecranText():
	"""Screen text (op "screen"), read on the enigma2 thread; with the navigator open, its row first."""
	def lucru(gata):
		text = Control.textEcran(_stivaAcum(), Control.modAscii())
		nav = _navigatorDeschis()
		gata(nav + "\n" + text if nav else text)
	return _peFir.cere(lucru, TERMEN_FIR_S)


def _taste(lista):
	"""Acknowledge dispatch after the last required GUI step, including the EXIT fallback."""
	def lucru(gata):
		sir = Control.SirTaste(lista, _stivaAcum)
		ceas = eTimer()
		activa = getattr(gata, "activa", None)

		def opreste():
			ceas.stop()
			_vii.discard(ceas)
			ceas.callback[:] = []

		def tic():
			if ceas not in _vii:
				return
			if activa is not None and not activa():
				opreste()
				gata(None)
				return
			try:
				mai_sunt = sir.pas()
				# EXIT may need one more tick to dismiss the assistance panel.
				mai_sunt = mai_sunt or (getattr(sir, "_dupa_exit", False) and not sir.oprit)
			except Exception as e:
				_jurnal("tasta: %r" % (e,))
				sir.oprit = "eroare: %s" % type(e).__name__
				mai_sunt = False
			if mai_sunt:
				return
			opreste()
			cap = "taste trimise: %s" % (" ".join(sir.trimise) or "(niciuna)")
			if sir.oprit:
				cap += "\n" + sir.oprit
			# PeFir acknowledges keys only. Direct synchronous callers still expect the screen.
			ecran = Control._textDupaTaste() if activa is not None else Control.textEcran(_stivaAcum(), Control.modAscii())
			gata((1 if sir.oprit else 0, cap + "\n\n" + ecran))

		ceas.callback.append(tic)
		_vii.add(ceas)
		tic()
		if ceas in _vii:
			ceas.start(Control.PAUZA_MS, False)
	return _peFir.cere(lucru, Control.asteptareTaste(len(lista)))


def _text(text):
	"""Text in the open field (op "text"), on the enigma2 thread. -> (code, message) or None after the term."""
	def lucru(gata):
		from Components import HdsMouseEcran
		s = _session()
		ecrane = _stivaAcum()
		mouse = HdsMouseEcran.MouseEcran(lambda: s.current_dialog if s is not None else None,
			apasa=lambda cod: Control.apasaTasta(cod))
		cod, mesaj = Control.scrieText(ecrane, text, Control.modAscii(), mouse.text)
		if cod == 0:
			mesaj += "\n\n" + Control.textEcran(_stivaAcum(), Control.modAscii())
		gata((cod, mesaj))
	return _peFir.cere(lucru, TERMEN_FIR_S)


def _grab(termen_s, navigator="", cu_imagine=True, numai_video=False):
	from Components import HdsCapturi
	cu = " (navigatorul deschis)" if navigator else ""
	stare, cod, rez = HdsCapturi.ruleazaGrab(
		[GRAB, "-q", "-s", "-p"] + (["-v"] if numai_video else ([] if cu_imagine else ["-o"])),
		termen_s, CAPTURA_OPRIRE_S)
	if stare == "termen":
		_jurnal("captura nereusita%s: grab a depasit %d s" % (cu, termen_s))
	elif stare == "ramas":
		_jurnal("captura nereusita%s: grab-ul de dinainte, oprit dupa termen, n-a iesit inca" % cu)
	elif stare == "ocupat":
		_jurnal("captura nereusita%s: alta captura este in curs" % cu)
	elif stare == "lipsa":
		_jurnal("captura nereusita%s: grab nu porneste" % cu)
	elif not rez:
		_jurnal("captura nereusita%s: grab nu a dat nimic (cod %s)" % (cu, cod))
	else:
		return rez
	return None


def _refuzText():
	"""Text for the team when cleanup refused the capture (reason from Control.motivCaptura), or False when the reason
	is unknown (the response remains "capture could not be done now"). 0.7.5 JRN, TODO 12.11 20:36 (EventView on Trio)."""
	motiv = Control.motivCaptura()
	return "(captura oprita: %s)" % motiv if motiv else False


_lacatCapturaEchipa = threading.Lock()


def _captura(cu_imagine=True, numai_video=False):
	if type(cu_imagine) is not bool or type(numai_video) is not bool or _inStandby():
		return _textRefuzCaptura()
	if not _lacatCapturaEchipa.acquire(False):
		_jurnal("captura refuzata: alta captura este in curs (lacat)")
		return _textRefuzCaptura()
	try:
		_observatorCaptura.incepe()
		if numai_video:
			return _capturaPeLucrator(cu_imagine=cu_imagine, numai_video=True)
		return _capturaPeLucrator(cu_imagine)
	finally:
		_observatorCaptura.termina()
		_lacatCapturaEchipa.release()


def _ptsCaptura():
	"""Read service information on the GUI thread, never the IPTV device."""
	try:
		import NavigationInstance
		from enigma import iServiceInformation as I
		nav = NavigationInstance.instance
		service = nav.getCurrentService()
		info = service.info() if service is not None else None
		if info is None:
			return None, False
		try:
			pts = info.getInfo(I.sUser + 40)
		except Exception:
			pts = None
		if type(pts) is int and 0 <= pts <= 0x7fffffff:
			return pts, False
		# External players may expose dimensions but not the DVB PTS extension.
		ref = nav.getCurrentlyPlayingServiceReference()
		if (ref is not None and ref.type in (4097, 5001, 5002)
				and info.getInfo(I.sVideoWidth) > 0 and info.getInfo(I.sVideoHeight) > 0):
			return None, True
	except Exception:
		pass
	return None, False


def _ptsDecodorCaptura():
	"""Sample video0 on the capture worker, using the same low bits as DVB."""
	try:
		from Components.HdsIptvRedare import _ptsVideo
		pts = _ptsVideo()
		if type(pts) is int and 0 <= pts < (1 << 33):
			return pts & 0x7fffffff
	except Exception:
		pass
	return None


def _capturaPeLucrator(cu_imagine=True, numai_video=False):
	"""Read geometry and service metadata on the GUI thread. Only release a sanitized image
	if the screen generation stays unchanged across the worker's grab."""
	navigator = _navigatorDeschis()
	if navigator and not numai_video:
		_jurnal("captura refuzata: navigatorul e deschis")
		return _textRefuzCaptura()
	semn_navigator = _semnNavigatorCaptura() if numai_video else None
	cu = " (navigatorul deschis)" if navigator else ""
	if _session() is None:
		return "(captura: interfata nu e gata)"
	# Keep decoder observations outside the geometry compared by the privacy guard.
	from Components.HdsCapturi import _origineCaptura
	origine = _origineCaptura()
	pts = []
	def plan(gata, redeseneaza=False, generatie=None):
		from enigma import getDesktop
		desktop = getDesktop(0)
		termen = time.monotonic() + 2.0
		ceas = eTimer()
		activa = getattr(gata, "activa", None)
		def verifica():
			try:
				# Discard stale frames before walking the new screen. Stable frames still need both plans.
				if ((activa is not None and not activa()) or _inStandby()
						or (generatie is not None and _observatorCaptura.generatie != generatie)):
					ceas.stop()
					ceas.callback[:] = []
					gata(False)
				elif numai_video or desktop.captureReady():
					ceas.stop()
					ceas.callback[:] = []
					geometry = Control.planCapturaEchipa(_session(), _observatorCaptura)
					if cu_imagine or numai_video:
						pts.append(_ptsCaptura())
					gata(geometry)
				elif time.monotonic() >= termen:
					ceas.stop()
					ceas.callback[:] = []
					gata(False)
				else:
					ceas.start(20, True)
			except Exception as e_:
				_jurnal("captura: planul geometriei a cazut: %s: %s" % (type(e_).__name__, e_))
				ceas.stop()
				ceas.callback[:] = []
				gata(False)
		ceas.callback.append(verifica)
		if redeseneaza and not numai_video and not desktop.requestCaptureRedraw():
			gata(False)
		else:
			verifica()
	inainte = _peFir.cere(lambda gata: plan(gata, True), TERMEN_FIR_S)
	if inainte is None:
		_jurnal("captura nereusita%s: firul interfetei nu a raspuns in %d s" % (cu, TERMEN_FIR_S))
		return None
	if not inainte:
		_jurnal("captura refuzata: planul geometriei a venit gol (%r)" % (inainte,))
		return _textRefuzCaptura()
	# Select one clock for both samples, even if the service starts reporting
	# its own PTS during grab. Neither sample proves what reached HDMI.
	primul, rezerva = pts[0] if pts else (None, False)
	nativ = rezerva and not navigator and _origineCaptura() == origine
	if nativ:
		primul = _ptsDecodorCaptura()
	# Grab returns no frame PTS. Timestamp acquisition, never delivery or a retry.
	start_ms = time.time_ns() // 1000000
	start = time.monotonic_ns()
	if numai_video:
		# Video excludes the browser OSD but still requires the same privacy checks.
		brut = _grab(termen_s=CAPTURA_TERMEN_NAVIGATOR_S if navigator else CAPTURA_TERMEN_S,
			navigator=navigator, numai_video=True)
	else:
		brut = _grab(CAPTURA_TERMEN_S, navigator, cu_imagine=cu_imagine)
	elapsed_ms = (time.monotonic_ns() - start) // 1000000
	if not brut:
		return None

	if nativ:
		ultimul = _ptsDecodorCaptura() if _origineCaptura() == origine else None
	dupa = _peFir.cere(lambda gata: plan(gata, generatie=inainte[0]), TERMEN_FIR_S)
	if dupa != inainte or (numai_video and _semnNavigatorCaptura() != semn_navigator):
		_jurnal("captura refuzata: geometria s-a schimbat intre doua citiri")
		return _textRefuzCaptura()
	try:
		clean = Control.sanitizaCapturaEchipa(brut, inainte, CAPTURA_LATIME)
		clean.cadru = dict(captura_unix_ms=start_ms, durata_ms=elapsed_ms,
			mod="video" if numai_video else "mixt" if cu_imagine else "osd")
		if len(pts) == 2:
			if _origineCaptura() != origine:
				primul = ultimul = None
			elif not nativ:
				ultimul = pts[1][0]
			clean.cadru.update(pts_inainte=primul, pts_dupa=ultimul)
		return clean
	except Exception as e_:
		_jurnal("captura refuzata la curatare: %s: %s" % (type(e_).__name__, e_))
		return _textRefuzCaptura()


def _textRefuzCaptura():
	return _("Captura pentru asistență nu este disponibilă pe acest ecran sau ecranul s-a schimbat. Încearcă din nou.")


def _pisteCanal():
	"""Rows with the open channel tracks, for op "channel" (0.7.5, TC308, channels without sound from 101W): audio tracks as the
	kernel understood them (PID, description, language) and tracks from the PMT that the kernel does not know
	(iServiceInformation.sPisteNecunoscute, "pid:stream_type:recording" in hex). This is how one sees immediately why a channel has
	no sound, without keys on the user's screen. Read-only; for any missing item, the row states what is missing."""
	randuri = ["[piste]"]
	try:
		import NavigationInstance
		from enigma import iServiceInformation
		nav = NavigationInstance.instance
		serviciu = nav.getCurrentService() if nav else None
		info = serviciu and serviciu.info()
		if not info:
			randuri.append("  (fara canal deschis)")
			return randuri
		sunete = []
		from Components.HdsPisteLimbi import audioTracks
		piste = audioTracks(serviciu)
		n = piste.getNumberOfTracks() if piste else 0
		for i in range(n):
			t = piste.getTrackInfo(i)
			if t is None:
				continue
			sunete.append("%04x %s %s" % (t.getPID() & 0x1FFF, t.getDescription() or "?", t.getLanguage() or "-"))
		randuri.append("  Piste de sunet = %s" % (", ".join(sunete) if sunete else "niciuna"))
		randuri.append("  Piste necunoscute (PMT) = %s" % (info.getInfoString(iServiceInformation.sPisteNecunoscute) or "niciuna"))
	except Exception as e:
		randuri.append("  (pistele nu se pot citi: %r)" % (e,))
	return randuri


def _tunerBrut():
	"""Complete dictionary of the current channel's tuner, read only on the interface thread."""
	import NavigationInstance
	try:
		nav = NavigationInstance.instance
		serviciu = nav.getCurrentService() if nav is not None else None
		frontend = serviciu.frontendInfo() if serviciu is not None else None
		if frontend is None:
			return []
		date = frontend.getAll(True)
		if not isinstance(date, dict) or not date:
			return []
		return [_("Raw tuner data (getFrontendStatus)")] + ["  %s = %r" % (k, date[k]) for k in sorted(date)]
	except Exception as eroare:
		return [_("Raw tuner data could not be read: %s") % eroare]


def _canal():
	"""Collect the channel pages and a short video PTS trace in one UI request."""
	def lucru(gata):
		from Plugins.Extensions.HdsWebControl import canal_info_web
		d = canal_info_web.stare()
		randuri = ["Canal deschis: %s%s" % ("da" if d.get("are_canal") else "nu", " (standby)" if d.get("standby") else "")]
		for p in d.get("pagini") or []:
			randuri.append("[%s]" % p.get("id"))
			for r in p.get("randuri") or []:
				if len(r) >= 2 and (str(r[0]).strip() or str(r[1]).strip()):
					randuri.append("  %s = %s" % (r[0], r[1]))
		randuri.extend(_pisteCanal())
		randuri.extend(_tunerBrut())

		def terminat(rez):
			# Never attach partial samples from a cancelled session or a zap.
			if rez[0] == 0:
				randuri.extend(("[video_pts]", rez[1]))
			gata("\n".join(randuri))

		if d.get("are_canal") and not d.get("standby"):
			try:
				import NavigationInstance
				from enigma import iServiceInformation
				serviciu = NavigationInstance.instance.getCurrentService()
				info = serviciu.info() if serviciu is not None else None
				if info is not None and 0 < info.getInfo(iServiceInformation.sVideoPID) < 0x1fff:
					return _imagineVie(secunde=1, gata_ui=terminat)
			except Exception:
				# Keep the static report even if the driver or timer is unavailable.
				pass
		gata("\n".join(randuri))
	return _peFir.cere(lucru, TERMEN_FIR_S)


def _canalEcm():
	def lucru(gata):
		from Components import HdsOrdineAcces as O, HdsDiagnosticAcces as D
		s = _session()
		if not s or s.nav.getRecordings() or getattr(s, "pipshown", False) or O._fluxuri():
			gata(None)
		else:
			x = O._info()
			gata(x + (getattr(D._controler, "generatie", None),) if x else None)
	return _peFir.cere(lucru, TERMEN_FIR_S)


def _repornesteEcm(sufix, revenire):
	"""Only the selected module. Restore must work even after request cancellation."""
	def lucru(gata):
		from Components import HdsModuleAcces as H, HdsDiagnosticAcces as D
		def terminat(r):
			ok = r.get("ok") and r.get("motiv") == "repornit"
			if ok and D._controler is not None:
				# File change was already applied, not a new import.
				D._controler.reia_semne.add(("softcam", sufix))
			gata(ok)
		H.Operatie("reporneste", fel="softcam", sufix=sufix, la_final=terminat,
			dupa_configurare=True, proba_jurnal="revenire" if revenire else "inceput", limita=15).porneste()
	return _peFir.cere(lucru, 60)


def _flux():
	"""Op "stream": from the enigma2 thread only the reference of the open channel and its demux (HdsAnalizaFlux.parameters,
	simple numbers); section filters are then read by the broker, on the session thread (Components/HdsAsistentaFlux)."""
	def lucru(gata):
		import NavigationInstance
		from Components.HdsAnalizaFlux import parametri
		nav = NavigationInstance.instance
		serviciu = nav.getCurrentService() if nav is not None else None
		ref = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
		if serviciu is None or ref is None:
			gata({})
			return
		sref = ref.toString()
		canal = ""
		try:
			info = serviciu.info()
			canal = (info.getName() if info else "") or ""
		except Exception:
			pass
		# for internet television (4097, 5001, 5002...) the reference has an address: it does not leave, and the demux does not exist
		if not sref.startswith("1:"):
			gata({"ref": "iptv", "demux": None})
			return
		p = parametri(serviciu, sref, canal)
		try:
			# a recording or a network TS stream (1:...:path): the demux belongs to the playback, not the tuner
			p["din_cale"] = bool(ref.getPath())
		except Exception:
			pass
		gata(p)
	return _peFir.cere(lucru, TERMEN_FIR_S)


# Op "stream" on a chosen transponder (TODO 15.11 01:55): raw channel of the free tuner, kept only as long as the broker
# reads it. The reference is released ONLY on the enigma2 thread (then the tuner is freed), after reading or, if the session
# breaks in the middle, only after HdsAsistentaFlux.PAZA_S.
_fluxTp = {"canal": None, "paza": None}


def _lasaTunerulFlux():
	"""On the enigma2 thread: release the tuner taken by the stream op (raw channel reference released) and stop the guard."""
	_fluxTp["canal"] = None
	paza = _fluxTp["paza"]
	_fluxTp["paza"] = None
	if paza is not None:
		try:
			paza.stop()
		except Exception:
			pass


def _pozitieMotor(slot):
	"""Where the motorized tuner's antenna is, according to the kernel (hdsKnownRotorPosition; -1 = unknown), or None."""
	try:
		from enigma import eDVBSatelliteEquipmentControl
		return int(eDVBSatelliteEquipmentControl.getInstance().hdsKnownRotorPosition(slot))
	except Exception:
		return None


def _fluxTransponder(cerut):
	"""Op "stream" with transponder: on the enigma2 thread a free tuner set for position, tuned to the requested transponder, with
	the demux taken (Components/HdsAsistentaFlux.ia_tuner_liber); the user's channel does not change. Filters are then read by
	the broker, on the session thread, and calls _releaseStreamTp. -> dict (with "error" when not possible) or None."""
	def lucru(gata):
		import time
		from enigma import eDVBResourceManager
		from Components import HdsAsistentaFlux as F
		from Components import HdsGasireSemnal as G
		_lasaTunerulFlux()

		def aloca(slot):
			return eDVBResourceManager.getInstance().allocateRawChannel(slot)
		urm = G.urmatoarea_inregistrare()
		curand = urm is not None and urm - time.time() < F.FARA_INREGISTRARE_S
		rez, canal = F.ia_tuner_liber(cerut, G.tunere(), G.transpondere, aloca, G.acordeaza,
			motiv_refuz=G._reguli().motiv_refuz, pozitie_motor=_pozitieMotor, inregistrare_curand=curand)
		if canal is not None:
			_fluxTp["canal"] = canal
			paza = eTimer()
			paza.callback.append(_lasaTunerulFlux)
			paza.start(int(F.PAZA_S * 1000), True)
			_fluxTp["paza"] = paza
			_jurnal("flux: tunerul %s luat pentru %s (demux %s)" % (rez.get("litera"), F.text_cerut(cerut), rez.get("demux")))
		gata(rez)
	return _peFir.cere(lucru, TERMEN_FIR_S)


def _elibereazaFluxTp():
	"""From the session thread, after reading the stream op: the free tuner is released on the enigma2 thread."""
	def lucru(gata):
		_lasaTunerulFlux()
		gata(True)
	return _peFir.cere(lucru, TERMEN_FIR_S)


def _zap(referinta):
	"""Start channel (op "zap"), as from the channel list, on the enigma2 thread. -> (code, text)."""
	def lucru(gata):
		import NavigationInstance
		from enigma import eServiceReference
		nav = NavigationInstance.instance
		if nav is None:
			gata((1, "(navigatia nu e gata)"))
			return
		ref = eServiceReference(referinta)
		if not ref.valid():
			gata((1, "(referinta rea)"))
			return
		nav.playService(ref)
		try:
			from Components.HdsCanalTinut import tine_minte
			tine_minte(ref)
		except Exception:
			pass
		from Components.HdsLaCanal import arata
		arata(ref)
		gata((0, "pornit: %s" % referinta))
	return _peFir.cere(lucru, TERMEN_FIR_S)


TEXT_REPORNESTE_INTERFATA = N_("HD Satelit repornește acum interfața receptorului. Asistența continuă după repornire.")
TEXT_REPORNESTE_RECEPTOR = N_("HD Satelit repornește acum receptorul. Asistența continuă după repornire.")
REPORNIRE_DUPA_MS = 6000


def _reporneste(ce):
	"""Restart (op "restart"): announcement on screen, then, after REPORNIRE_DUPA_MS (the response leaves in the meantime
	and the session state is written), interface (quitMainloop 3) or receiver (quitMainloop 2). The session resumes itself after
	restart (A.resume, from the state file). -> (code, text)."""
	def lucru(gata):
		s = _session()
		if s is None:
			gata((1, "(fara sesiunea enigma2)"))
			return
		target = ce
		if ce == "interfata":
			try:
				from Components.HdsPlatforma import dreamOaspete
				if dreamOaspete():
					target = "receptor"
			except ImportError:
				pass
		cod = 3 if target == "interfata" else 2
		try:
			from Screens import HdsAnuntRetea
			HdsAnuntRetea.arata(s, _(TEXT_REPORNESTE_INTERFATA if cod == 3 else TEXT_REPORNESTE_RECEPTOR), "info")
		except Exception as e:
			_jurnal("anuntul repornirii: %r" % (e,))
		ceas = eTimer()

		def acum():
			from Components import HdsPaznic
			if HdsPaznic.memoriePutina() and HdsPaznic.pornireInCurs():
				ceas.start(1000, True)
				return
			ceas.stop()
			_vii.discard(ceas)
			try:
				from Screens.Standby import TryQuitMainloop
				s.open(TryQuitMainloop, cod)
			except Exception as e:
				_jurnal("repornirea: %r" % (e,))
				from enigma import quitMainloop
				quitMainloop(cod)
		ceas.callback.append(acum)
		_vii.add(ceas)
		ceas.start(REPORNIRE_DUPA_MS, True)
		from Components import HdsPaznic
		if HdsPaznic.memoriePutina() and HdsPaznic.pornireInCurs():
			gata((0, "repornirea %s este programata dupa terminarea pornirii; asistenta continua" % target))
		else:
			gata((0, "repornesc %s in %d s; asistenta continua dupa repornire" % (target, REPORNIRE_DUPA_MS // 1000)))
	return _peFir.cere(lucru, TERMEN_FIR_S)


TEXT_REPARA_PORNITA = ("pornit: cautarea in feedul HD Satelit, apoi instalarea (si pachetele imaginii ramase la jumatate sau cu "
	"fisiere sterse, cu --force-reinstall, ca la Repară imaginea) si repornirea interfetei; pasii in jurnalul "
	"hds-actualizari.log (randurile 'repara imaginea'), asistenta continua dupa repornire")


def _reparaActualizarea():
	"""Op "repair-update" (0.7.5, JAK, TODO 13.11 11:20): quick update from the menu (HdsActualizari.actualizeazaRapid: signed
	search, plan with image packages left halfway, installation and interface restart), started on the enigma2 thread,
	as "Yes" to a version from the feed (HdsImagineOnline.porneste_feed). The user types nothing, and the team gives no opkg
	command: only packages from the signed feed. -> (code, text) immediately; the rest is told by the log."""
	def lucru(gata):
		from Components import HdsActualizari as Act
		a = Act.actualizari
		if a.ocupat():
			gata((1, "(actualizarile lucreaza acum: %s; incearca peste un minut)" % a.faza))
			return
		try:
			from Plugins.Extensions.HdsWebControl.actualizari_web import reporneste_rapid
		except ImportError as e:
			gata((1, "(repornirea dupa actualizare lipseste: %s)" % e))
			return
		# 0.7.8 (RPR8): "Repair image" with update (all=True: also the update found, as before, plus deleted
		# image files put back); an older module in memory: quick update, as before
		if hasattr(a, "reparaImaginea"):
			pornit = a.reparaImaginea(reporneste_rapid(_session), tot=True)
		else:
			pornit = a.actualizeazaRapid(reporneste_rapid(_session))
		if not pornit:
			gata((1, "(actualizarea nu a pornit: %s)" % (a.mesaj or a.poate_porni() or "?")))
			return
		gata((0, TEXT_REPARA_PORNITA))
	return _peFir.cere(lucru, TERMEN_FIR_S)


def _reparaBuchetele():
	"""Starts on the interface thread; waits only for the broker thread."""
	def lucru(gata):
		from Components import HdsReparaBuchete as R
		def terminat(rez):
			if rez is None:
				gata((1, R.mesaj_web() or _("Lista nu s-a putut repara. Nu am șters niciun buchet.")))
			else:
				gata((0, R.mesaj(rez) or _("Lista de buchete este în regulă. Nu am schimbat nimic.")))
		if not R.cerere(la_gata=terminat):
			gata((1, _("Lista de canale este în lucru. Încearcă din nou peste câteva secunde.")))
	return _peFir.cere(lucru, 60)


def _setare(cheie, valoare):
	"""A setting written directly (op "setting-write"), on the enigma2 thread, with its effects; for tuners, updating them as from the
	menu. -> (code, text)."""
	def lucru(gata):
		from Components.config import config, configfile

		parti = cheie.split(".")
		if len(parti) == 4 and parti[:2] == ["config", "Nims"] and parti[2].isdigit() and parti[3] == "multiType":
			# On simple dynamic tuners, assignment leaves old type in
			# slot. Configuration rebuild updates SEC too, once only.
			def aplicaTip(nou):
				from Components.NimManager import hdsAplicaTipTuner, hdsTipSalvatDeOm, nimmanager
				slot = int(parti[2])
				hdsAplicaTipTuner(nimmanager, slot, nou)
				hdsTipSalvatDeOm(nimmanager, slot)
			return gata(Control.scrieSetare(config, cheie, valoare, salveaza=configfile.save, aplica=aplicaTip))

		def dupa(c):
			if c.startswith("config.Nims."):
				from Components.NimManager import nimmanager
				nimmanager.sec.update()
		gata(Control.scrieSetare(config, cheie, valoare, salveaza=configfile.save, dupa=dupa))
	return _peFir.cere(lucru, TERMEN_FIR_S)


def _intrebare(text, variante="", secunde="", stop=None):
	"""Op "question" (the broker, on the session thread): the new question (A.puneIntrebare) goes to the controller (window on
	the TV; web page sees it in A.state()), the thread waits for the response (A.asteaptaRaspuns: user's response, time,
	EXIT, stopping assistance), then the window closes on the enigma2 thread and only after that the request response leaves.
	-> (code, text) for the team."""
	c = _controler[0]
	if c is None:
		return 1, "(intrebarea nu se poate arata: interfata nu e gata)"
	# ASP7 (RULE 0, 22.11.2026): written response is requested for any question, including about passwords, keys or
	# MSG1412A accounts: long question rows kept, without control signs, as in conclusions
	text = A.curataConcluzii(text) or text
	q = A.puneIntrebare(text, variante, secunde, asteapta_afisarea=True)
	if q is None:
		return 1, "(variante rele: intre 2 si %d, diferite, fiecare cel mult %d semne, despartite cu |)" % (
			A.INTREBARE_VARIANTE_MAX, A.INTREBARE_VARIANTA_SEMNE)
	c.cereIntrebare(q)
	try:
		# window immediately, not at the next second of the controller clock
		_trezeste(c._tic)
	except Exception as e:
		_jurnal("trezirea intrebarii: %r" % (e,))
	def inchide():
		_peFir.cere(lambda gata: gata(c.inchideIntrebare(q.id)), TERMEN_FIR_S)

	A.asteaptaRaspuns(q, stop, inchide=inchide)
	return A.textRaspunsIntrebare(q)


def _setariAcum():
	"""current settings for the copy from before the assistance (A.Session._copy_before, "Put back as it was"):
	HdsCopieSetari.text_setari_acum (SETARI_FIXE set, then config.pickle()), on the enigma2 thread, as for "Copy settings". ->
	text or None (after the term or without the config tree: the copy then takes the file from disk)."""
	def lucru(gata):
		from Components import HdsCopieSetari
		gata(HdsCopieSetari.text_setari_acum())
	return _peFir.cere(lucru, TERMEN_FIR_S)


def _imagineVie(secunde=5, dupa=0, gata_ui=None):
	def lucru(gata):
		import NavigationInstance
		from enigma import iServiceInformation
		from Components.HdsImagineVie import Proba
		nav = NavigationInstance.instance
		ses = A.sesiune()
		ref = nav.getCurrentlyPlayingServiceReference() if nav else None
		identitate = ref.toString() if ref else None
		if identitate is None:
			return gata((1, _('No service is playing.')))
		# A restart or A-B-A zap can keep the same reference between two ticks.
		generatie = getattr(nav, "hdsGeneratieZap", None)

		def valida():
			acum = nav.getCurrentlyPlayingServiceReference()
			return (A.sesiune() is ses and ses is not None and ses.activa()
				and getattr(nav, "hdsGeneratieZap", None) == generatie
				and acum is not None and acum.toString() == identitate)

		def citeste():
			serviciu = nav.getCurrentService()
			info = serviciu.info() if serviciu is not None else None
			return info.getInfo(iServiceInformation.sUser + 40) if info is not None else None

		def terminat(rez):
			_vii.discard(proba)
			gata(rez)

		def acces():
			import sys
			info = nav.getCurrentService().info()
			if info.getInfoString(iServiceInformation.sServiceref) != identitate:
				return None
			# Only use the latest result. The legacy field can favour another CAID.
			monitor = sys.modules.get('Components.HdsDiagnosticAcces')
			return monitor.stare(identitate).get('corelare_video', {}) if monitor else {}

		def timpi():
			info = nav.getCurrentService().info()
			if info.getInfoString(iServiceInformation.sServiceref) != identitate:
				return False
			return info.getInfoObject(iServiceInformation.sUser + 45)

		proba = Proba(citeste, terminat, eTimer, valida, secunde, dupa)
		if getattr(ref, 'type', None) == 1 and not ref.getPath():
			proba.acces = acces
		if getattr(ref, 'type', None) == 1 and not ref.getPath():
			from Components.HdsDiagnosticAcces import CronologieAcces
			proba.cronologie = CronologieAcces(timpi)
		_vii.add(proba)
	# The channel report already runs on the UI thread. Never queue a wait there.
	if gata_ui is not None:
		return lucru(gata_ui)
	return _peFir.cere(lucru, int(secunde) + int(dupa) + TERMEN_FIR_S)


def _reincarcaPluginuri():
	"""Run plugin imports on the GUI thread, as in Extensions."""
	def lucru(gata):
		from Components import HdsExtensiiLucru as L
		L.catalogVechi()
		gata(L.reincarcaPluginuri())
	return _peFir.cere(lucru, TERMEN_FIR_S)


def ctxReceptor(session):
	ctx = {}
	ctx["captura"] = _captura
	ctx["video_youtube"] = _semnVideoYouTube
	# current settings, for the copy made when the team enters; only the receiver's ctx has it (and thus makes the copy)
	ctx["setari_acum"] = _setariAcum
	# AST8: with the response to the initial question above (_screenWithStart)
	ctx["ecran"] = _ecranCuInceput
	ctx["hbbtv"] = _hbbtvStare
	ctx["taste"] = _taste
	ctx["text"] = _text
	ctx["canal"] = _canal
	ctx["canal_ecm"] = _canalEcm
	ctx["reporneste_ecm"] = _repornesteEcm
	ctx["flux"] = _flux
	ctx["flux_tp"] = _fluxTransponder
	ctx["flux_tp_elibereaza"] = _elibereazaFluxTp
	ctx["zap"] = _zap
	ctx["imagine_vie"] = _imagineVie
	ctx["reporneste"] = _reporneste
	ctx["reincarca_pluginuri"] = _reincarcaPluginuri
	ctx["setare"] = _setare
	ctx["repara_actualizarea"] = _reparaActualizarea
	ctx["repara_buchetele"] = _reparaBuchetele
	ctx["intrebare"] = _intrebare
	if _controler[0] is not None:
		ctx["mesaj"] = _controler[0].cereMesaj
		ctx["concluzii"] = _controler[0].cereConcluzii
	else:
		ctx["mesaj"] = lambda t: None
		ctx["concluzii"] = _concluziiFaraControler
	return ctx


def _concluziiFaraControler(text):
	# without controller (does not happen after interface startup): conclusions remain at least for re-reading
	ses = A.sesiune()
	intrare = A.salveazaConcluzii(text, ses.id if ses is not None else None)
	return len(intrare["text"]) if intrare else 0


# ---------------------------------------------------------------- startup and resumption

def porneste(session, nivel=None, durata_min=None, de_la="televizor", versiune_text=None, nevoie="", detalii=""):
	if versiune_text is None:
		versiune_text = A.VERSIUNE_TEXT
	if nivel is None:
		nivel = A.NIVEL_PORNIRE
	if durata_min is None:
		durata_min = A.DURATA_IMPLICITA_MIN
	limba = _limba()
	rez = A.porneste(nivel=nivel, durata_min=durata_min, limba=limba, de_la=de_la,
		versiune_text=versiune_text, ctx=ctxReceptor(session), nevoie=nevoie, detalii=detalii)
	if rez[0]:
		# Only retire summaries already open at Start. Yellow can still reopen history later.
		concluzii = getattr(sys.modules.get("Screens.HdsAsistenta"), "HdsAsistentaConcluzii", None)
		if getattr(concluzii, "deschise", 0):
			for dialog in [session.current_dialog] + [d for d, _shown in session.dialog_stack]:
				if isinstance(dialog, concluzii):
					dialog.inchideLaPornire()
		pornesteInceput()
	return rez


def reia(session):
	import os
	controller = _controler[0]
	if getattr(controller, "_resume", None) is not None or A.sesiune() is not None or not os.path.isfile(A.STARE_FISIER):
		return
	from Components.HdsDateFundal import Citire
	ctx = ctxReceptor(session)
	started = False

	def restore():
		nonlocal started
		started = True
		A.reia(ctx=ctx)

	def ready(result, error):
		controller._resume.inchide()
		controller._resume = None
		if error:
			_jurnal("reluare: %s" % error)
			if not started:
				try:
					restore()
				except Exception as e:
					_jurnal("reluare: %r" % (e,))
				return
		# Worker notifications are ignored. Start GUI observers on the main loop.
		if A.sesiune() is not None:
			A._anunta()

	# Keep reading, parsing and syncing the saved session on the same worker.
	controller._resume = Citire(restore, ready)
	controller._resume.cere()


def puneInapoi(session):
	"""Blue "Put back as it was" (Screens/HdsAsistenta.py: assistance screen and home page): a single question, with
	"No" chosen (same as for "Copy settings": HdsCopieSetari.text_intrebare_punere), then the request
	(A.cerePunereaInapoi) and interface restart, as in Screens/HdsCopieSetari.py; the copy is put back by enigma2.sh,
	before the interface. The assistance session does not stop (it resumes itself after restart). Here, not
	in Screens/HdsAsistenta.py: there Start starts without any question (rule 0.6.13)."""
	copie = A.stareCopie()
	if not copie:
		return
	from Screens.MessageBox import MessageBox

	def dupa(da=False):
		if not da:
			return
		ok, mesaj = A.cerePunereaInapoi()
		if not ok:
			session.open(MessageBox, mesaj, MessageBox.TYPE_ERROR, timeout=10)
			return
		from Screens.Standby import TryQuitMainloop
		session.open(TryQuitMainloop, 3)
	session.openWithCallback(dupa, MessageBox, copie["intrebare"], MessageBox.TYPE_YESNO, default=False)


# Red "Stop" on the assistance screen, after Start (RCF, 15-16.11.2026)
TEXT_OPRESTI_ASISTENTA = N_("Oprești asistența?")
# a question left open (user left the TV) would get in the way of keys sent by the team: after so many seconds it
# closes itself with "No", and the assistance remains running
OPRIRE_INTREBARE_S = 30


def intreabaOprirea(session, dupa):
	"""Red "Stop" on the assistance screen (Screens/HdsAsistenta.py), while assistance is running: a short question, with "No"
	chosen. On the home page Red is "Back", and after Start, on the same screen and in the same place, it stops; on 15.11.2026 three
	sessions stopped like this, by mistake, at 35 s - 2 minutes after greeting (STADIU-ASX.md). after(yes) receives True
	only at "Yes"; "No", EXIT and elapsed time give False. Here, not in Screens/HdsAsistenta.py: there Start starts without any
	question (rule 0.6.13). Same for Red from the conclusions window: only Red + "Yes" stop the assistance. Green
	(alwaysOK in MsgBoxActions) would have closed the window with True, meaning "Yes" without the chosen row, and on the
	assistance screen Green is "Change duration": here Green does what OK does on the chosen row ("No", chosen at opening)."""
	from Screens.MessageBox import MessageBox
	dlg = session.openWithCallback(lambda da=False: dupa(da is True), MessageBox, _(TEXT_OPRESTI_ASISTENTA),
		MessageBox.TYPE_YESNO, default=False, timeout=OPRIRE_INTREBARE_S, timeout_default=False)
	try:
		if dlg is not None:
			def confirma():
				# Check the key source now, before the deferred close callback.
				if not Control.tastaDeLaEchipa():
					dlg.ok()

			dlg["actions"].actions.update(ok=confirma, alwaysOK=confirma)
	except Exception as e:
		_jurnal("intrebarea opririi (Verde): %r" % (e,))
	return dlg


def alegeDurata(session, dupa):
	"""Green "Change duration" on the started assistance screen (Screens/HdsAsistenta.py): list of the five durations
	(A.alegeriDurata), with the current one chosen; OK changes it on the spot, calculated from now (A.schimbaDurata), without another question.
	EXIT leaves the duration as it was. after(success) after choice (False at EXIT). Here, like intreabaOprirea: the assistance screen
	does not open choice windows itself."""
	from Screens.ChoiceBox import ChoiceBox
	alegeri = A.alegeriDurata()
	ses = A.sesiune()
	acum = getattr(ses, "durata_min", None)
	minute = [m for m, t in alegeri]
	sel = minute.index(acum) if acum in minute else 0

	def gata(ales=None):
		reusit = False
		if ales:
			reusit, _mesaj = A.schimbaDurata(ales[1], "televizor")
		dupa(reusit)
	session.openWithCallback(gata, ChoiceBox, title=_("Cât timp"), list=[(text, m) for m, text in alegeri],
		selection=sel)


TEXT_WEB_PE_RECEPTOR = N_("Pe receptor s-a deschis Asistența de la distanță: apasă Start acolo.")
TEXT_WEB_NU_POT = N_("Nu pot deschide Asistența de la distanță pe receptor acum.")


def _durataAleasa(durata_min):
	"""Duration from web (minutes, as text or number): one from A.DURATE_PRIMITE, otherwise the default (2 hours)."""
	try:
		durata_min = int(durata_min)
	except (TypeError, ValueError):
		return A.DURATA_IMPLICITA_MIN
	return durata_min if durata_min in A.DURATE_PRIMITE else A.DURATA_IMPLICITA_MIN


def pornesteWeb(session, nivel=None, durata_min=None):
	"""Start from web, after local gate: starts directly and announces on the receiver.
	Full assistance, with duration chosen on the page (missing: 2 hours), without questions. -> (success, message)."""
	ses = A.sesiune()
	if ses is not None and ses.activa():
		return False, _("Asistența merge deja.")
	reusit, mesaj = porneste(session, nivel=nivel if nivel in A.NIVELE else A.NIVEL_PORNIRE,
		durata_min=_durataAleasa(durata_min),
		de_la="web")
	if reusit:
		try:
			from Screens import HdsAnuntRetea
			ses = A.sesiune()
			text = _("Asistența a pornit.") if ses is not None and ses.id else _(A.TEXT_VERIFICA)
			HdsAnuntRetea.arata(session,
				"%s (%s)" % (text, _("din pagina web")), "info")
		except Exception as e:
			_jurnal("anuntul pornirii din web: %r" % (e,))
	return reusit, mesaj


def cerereWeb(session, nivel="A", durata_min=None, nevoie="", detalii=""):
	"""Reserve for untrusted calls: opens the home page on the receiver, with the duration chosen on the web
	page put on the "How long" row. Starts only at Start pressed there. Other parameters remain for old calls.
	Local web route uses pornesteWeb. -> (success, message) about opening the page."""
	if session is None:
		return False, _(TEXT_WEB_NU_POT)
	ses = A.sesiune()
	if ses is not None and ses.activa():
		return False, _("Asistența merge deja.")
	try:
		from Tools import Notifications
		from Screens.HdsAsistenta import HdsAsistenta
		Notifications.AddNotification(HdsAsistenta, din_web=_durataAleasa(durata_min))
		return True, _(TEXT_WEB_PE_RECEPTOR)
	except Exception as e:
		_jurnal("cerere web: %r" % (e,))
		return False, _(TEXT_WEB_NU_POT)


def _limba():
	try:
		from Components.Language import language
		return (language.getLanguage() or "ro")[:2]
	except Exception:
		return "ro"


# ---------------------------------------------------------------- initial question, exit, reason for shutdown (AST8)
#
# 22.11.2026 (AS115, AS118, AS116): a person started and stopped assistance five times in 19-111 s without saying what they wanted, and
# another stopped it after five questions in a row. Therefore:
# - as soon as the session has started (starts, before recording and the team), on the TV and web page the question "How can I help
#   you?" with channel problems (INCEPUT_CANALE), other categories and the row "Something else, I'll write" (on-screen keyboard, written
#   response); on 0.7.7 "Something else" is a common variant. It is the same question as for op "question" (A.Question, a single place),
#   waited for by its own thread (_waitStart), not by a request: the session thread does not wait for it. The response reaches the
#   team as the first row of op "screen" (_screenWithStart: "initial question ...: response: ..."; "still open" while the user
#   hasn't chosen), so without a new field on the server and without a new op in the catalog;
# - EXIT on the assistance screen leaves the assistance running (as before) and says so in a short announcement (anuntaIesirea);
# - Red "Stop" + Yes: a single optional question, "Why are you stopping?" (intreabaMotivul); EXIT or time skip it. The reason
#   goes to the server in the "reason" field at closing (its pattern: ASCII, at most 60 signs): "by user (screen): finished". Texts:
# N_ (translations from .po, when they come) and, until then, INCEPUT_LIMBI for languages in which people ask us for help (a
# test package on 0.7.7 does not bring .po).

INCEPUT_TEXT = N_("Cu ce te ajut?")
# (key for the team, ASCII; label for the user)
INCEPUT_VARIANTE = (
	("Canale si receptie", N_("Canale și recepție")),
	("Internet si IPTV", N_("Internet și IPTV")),
	("Imagine si sunet", N_("Imagine și sunet")),
	("Extensii si actualizari", N_("Extensii și actualizări")),
)
# Channel problem is chosen directly, in the same question (AS194).
# The key keeps the category for the team and adds the concrete response.
INCEPUT_CANALE = (
	("Canale si receptie / lipsa", N_("Canale lipsă sau scanare")),
	("Canale si receptie / fara imagine", N_("Canal fără imagine")),
	("Canale si receptie / ordine", N_("Ordinea canalelor")),
	("Canale si receptie / sacadari", N_("Sacadări sau înghețări")),
)
# Backup translations, as for initial categories: also the test package without .po.
INCEPUT_CANALE_LIMBI = {
	"ar": ('قنوات مفقودة أو مسح', 'قناة بدون صورة', 'ترتيب القنوات', 'تقطيع أو تجميد'),
	"bg": ('Липсващи канали или сканиране', 'Канал без картина', 'Подредба на каналите', 'Накъсване или замразяване'),
	"ca": ('Canals faltants o cerca', 'Canal sense imatge', 'Ordre dels canals', 'Talls o congelacions'),
	"cs": ('Chybějící kanály nebo skenování', 'Kanál bez obrazu', 'Pořadí kanálů', 'Sekání nebo zamrzání'),
	"da": ('Manglende kanaler eller scanning', 'Kanal uden billede', 'Kanalrækkefølge', 'Hakken eller frysning'),
	"de": ('Fehlende Sender oder Suchlauf', 'Sender ohne Bild', 'Senderreihenfolge', 'Ruckeln oder Einfrieren'),
	"el": ('Χαμένα κανάλια ή σάρωση', 'Κανάλι χωρίς εικόνα', 'Σειρά καναλιών', 'Κόλλημα ή πάγωμα'),
	"en": ('Missing channels or scan', 'Channel without picture', 'Channel order', 'Stuttering or freezing'),
	"es": ('Canales faltantes o escaneo', 'Canal sin imagen', 'Orden de canales', 'Tirones o bloqueos'),
	"et": ('Puuduvad kanalid või otsing', 'Kanal pildita', 'Kanalite järjestus', 'Hakkimine või külmutumine'),
	"fi": ('Puuttuvat kanavat tai haku', 'Kanava ilman kuvaa', 'Kanavajärjestys', 'Nykiminen tai jäätyminen'),
	"fr": ('Chaînes manquantes ou recherche', 'Chaîne sans image', 'Ordre des chaînes', 'Saccades ou gel'),
	"fy": ('Untbrekende kanalen of scannen', 'Kanaal sûnder ôfbylding', 'Kanaalfolchoarder', 'Haperjen of beferzen'),
	"hr": ('Nedostajući kanali ili pretraga', 'Kanal bez slike', 'Redoslijed kanala', 'Trzanje ili smrzavanje'),
	"hu": ('Hiányzó csatornák vagy keresés', 'Csatorna kép nélkül', 'Csatornasorrend', 'Akadozás vagy fagyás'),
	"is": ('Vantar rásir eða leit', 'Rás án myndar', 'Rásaröð', 'Hökk eða frysting'),
	"it": ('Canali mancanti o scansione', 'Canale senza immagine', 'Ordine dei canali', 'Scatti o congelamento'),
	"lt": ('Trūkstami kanalai arba paieška', 'Kanalas be vaizdo', 'Kanalų tvarka', 'Trūkčiojimas arba užstrigimas'),
	"lv": ('Trūkstošie kanāli vai meklēšana', 'Kanāls bez attēla', 'Kanālu secība', 'Raustīšanās vai aizsalšana'),
	"nl": ('Ontbrekende zenders of zoeken', 'Zender zonder beeld', 'Zendervolgorde', 'Haperen of bevriezen'),
	"no": ('Manglende kanaler eller søk', 'Kanal uten bilde', 'Kanalrekkefølge', 'Hakking eller frysing'),
	"pl": ('Brakujące kanały lub skanowanie', 'Kanał bez obrazu', 'Kolejność kanałów', 'Przycinanie lub zamrażanie'),
	"pt": ('Canais em falta ou busca', 'Canal sem imagem', 'Ordem dos canais', 'Engasgos ou congelamentos'),
	"ro": ('Canale lipsă sau scanare', 'Canal fără imagine', 'Ordinea canalelor', 'Sacadări sau înghețări'),
	"ru": ('Пропавшие каналы или поиск', 'Канал без изображения', 'Порядок каналов', 'Рывки или зависания'),
	"sk": ('Chýbajúce kanály alebo skenovanie', 'Kanál bez obrazu', 'Poradie kanálov', 'Sekanie alebo zamŕzanie'),
	"sl": ('Manjkajoči kanali ali iskanje', 'Kanal brez slike', 'Vrstni red kanalov', 'Zastajanje ali zamrzovanje'),
	"sq": ('Kanalet mungojnë ose skanimi', 'Kanal pa imazh', 'Rendi i kanaleve', 'Ngerçi ose ngrirja'),
	"sr": ('Недостајући канали или претрага', 'Канал без слике', 'Редослед канала', 'Трзање или замрзавање'),
	"sv": ('Saknade kanaler eller sökning', 'Kanal utan bild', 'Kanalordning', 'Hack eller frysning'),
	"tr": ('Kayıp kanallar veya tarama', 'Görüntüsüz kanal', 'Kanal sıralaması', 'Takılma veya donma'),
	"uk": ('Відсутні канали або сканування', 'Канал без зображення', 'Порядок каналів', 'Ривки або зависання'),
	"uz": ("Yo'qolgan kanallar yoki qidirish", 'Tasvirsiz kanal', 'Kanallar tartibi', 'Qotish yoki muzlash'),
}
_CANALE_ORDINE = tuple(e for _c, e in INCEPUT_CANALE)
INCEPUT_ALTCEVA = ("Altceva", N_("Altceva"))
INCEPUT_SCRIU = N_("Altceva, scriu eu")
INCEPUT_CIORNA = N_("Folosesc cererea păstrată")
INCEPUT_SCHIMB = N_("Schimb cererea păstrată")
INCEPUT_CIORNA_TEXT = N_("Cererea anterioară: %s\nDacă alegi o categorie, echipa vede și cererea anterioară.")
_CIORNA_LIMBI = {
	"ar": {
		INCEPUT_CIORNA_TEXT: "الطلب السابق: %s\nإذا اخترت فئة، سيرى الفريق أيضًا الطلب السابق.",
		INCEPUT_CIORNA: "استخدم الطلب المحفوظ",
		INCEPUT_SCHIMB: "غيّر الطلب المحفوظ",
	},
	"en": {
		INCEPUT_CIORNA_TEXT: "Previous request: %s\nIf you choose a category, the team also sees the previous request.",
		INCEPUT_CIORNA: "Use previous request",
		INCEPUT_SCHIMB: "Change previous request",
	},
}
MOTIV_NESPUS = N_("Fără motiv")
# how long it stays open (as long as the team's longest question); the user closes it anytime with EXIT
INCEPUT_S = 600
TEXT_FUNDAL = N_("Asistența lucrează. Poți privi televizorul; te anunț pe ecran când am ceva.")
TEXT_DE_CE_OPRESTI = N_("De ce oprești?")
# (code for the reason on the server, short ASCII; label for the user)
MOTIVE_OM = (
	("terminat", N_("Am terminat")),
	("dura-mult", N_("Durează prea mult")),
	("nu-stiu", N_("Nu știam ce să fac")),
	("altceva", N_("Altceva")),
)
# how long "Why are you stopping?" stays (on the test receiver, loaded, 20 s were not enough: user's keys went then into the menu)
MOTIV_S = 30
# announcement at EXIT: how long it stays (does not disappear at key: EXIT itself, on release, would hide it immediately)
ANUNT_IESIRE_MS = 8000
INCEPUT_RAND = "intrebarea de inceput (Cu ce te ajut?)"

INCEPUT_LIMBI = {
	"en": ("How can I help you?", "Channels and reception", "Internet and IPTV",
		"Picture and sound", "Plugins and updates", "Something else", "Something else, I'll type it",
		"Assistance keeps working. You can watch TV; I'll let you know on screen when I have something.",
		"Why are you stopping?", "I'm done", "It takes too long", "I didn't know what to do"),
	"pl": ("W czym mogę pomóc?", "Kanały i odbiór", "Internet i IPTV", "Obraz i dźwięk",
		"Wtyczki i aktualizacje", "Coś innego", "Coś innego, napiszę",
		"Pomoc działa dalej. Możesz oglądać telewizję; dam znać na ekranie, gdy będę coś miał.",
		"Dlaczego wyłączasz?", "Skończyłem", "Trwa za długo", "Nie wiedziałem, co robić"),
	"it": ("Come posso aiutarti?", "Canali e ricezione", "Internet e IPTV",
		"Immagine e audio", "Plugin e aggiornamenti", "Altro", "Altro, lo scrivo io",
		"L'assistenza continua a lavorare. Puoi guardare la TV; ti avviso sullo schermo quando ho qualcosa.",
		"Perché la fermi?", "Ho finito", "Ci vuole troppo", "Non sapevo cosa fare"),
	"de": ("Wobei kann ich helfen?", "Kanäle und Empfang", "Internet und IPTV",
		"Bild und Ton", "Plugins und Updates", "Etwas anderes", "Etwas anderes, ich schreibe es",
		"Die Hilfe arbeitet weiter. Du kannst fernsehen; ich melde mich auf dem Bildschirm, wenn ich etwas habe.",
		"Warum beendest du?", "Ich bin fertig", "Dauert zu lange", "Ich wusste nicht, was ich tun soll"),
	"fr": ("Comment puis-je t'aider ?", "Chaînes et réception",
		"Internet et IPTV", "Image et son", "Plugins et mises à jour", "Autre chose", "Autre chose, je l'écris",
		"L'assistance continue. Tu peux regarder la télé ; je te préviens à l'écran quand j'ai du nouveau.",
		"Pourquoi arrêtes-tu ?", "J'ai fini", "C'est trop long", "Je ne savais pas quoi faire"),
	"tr": ("Sana nasıl yardım edebilirim?", "Kanallar ve sinyal", "İnternet ve IPTV",
		"Görüntü ve ses", "Eklentiler ve güncellemeler", "Başka bir şey", "Başka bir şey, yazacağım",
		"Destek çalışmaya devam ediyor. Televizyon izleyebilirsin; bir şey olduğunda ekranda haber veririm.",
		"Neden durduruyorsun?", "Bitirdim", "Çok uzun sürüyor", "Ne yapacağımı bilmiyordum"),
	"ru": ("Чем могу помочь?", "Каналы и приём", "Интернет и IPTV",
		"Изображение и звук", "Плагины и обновления", "Другое", "Другое, напишу сам",
		"Помощь продолжает работать. Можете смотреть ТВ; я сообщу на экране, когда что-то будет.",
		"Почему вы останавливаете?", "Я закончил", "Слишком долго", "Не знал, что делать"),
	"es": ("¿En qué te ayudo?", "Canales y recepción", "Internet e IPTV",
		"Imagen y sonido", "Plugins y actualizaciones", "Otra cosa", "Otra cosa, la escribo",
		"La asistencia sigue trabajando. Puedes ver la tele; te aviso en pantalla cuando tenga algo.",
		"¿Por qué la detienes?", "Ya terminé", "Tarda demasiado", "No sabía qué hacer"),
	"el": ("Πώς μπορώ να σε βοηθήσω;", "Κανάλια και λήψη", "Internet και IPTV",
		"Εικόνα και ήχος", "Πρόσθετα και ενημερώσεις", "Κάτι άλλο", "Κάτι άλλο, θα το γράψω",
		"Η βοήθεια συνεχίζει. Μπορείς να βλέπεις τηλεόραση· θα σε ειδοποιήσω στην οθόνη όταν έχω κάτι.",
		"Γιατί τη σταματάς;", "Τελείωσα", "Αργεί πολύ", "Δεν ήξερα τι να κάνω"),
	"hu": ("Miben segíthetek?", "Csatornák és vétel", "Internet és IPTV",
		"Kép és hang", "Bővítmények és frissítések", "Más", "Más, beírom",
		"A segítség tovább dolgozik. Nézheted a tévét; szólok a képernyőn, ha van valami.",
		"Miért állítod le?", "Végeztem", "Túl sokáig tart", "Nem tudtam, mit tegyek"),
}
# order of texts from INCEPUT_LIMBI (Romanian texts above)
_INCEPUT_ORDINE = (INCEPUT_TEXT,) + tuple(e for _c, e in INCEPUT_VARIANTE) + (INCEPUT_ALTCEVA[1], INCEPUT_SCRIU,
	TEXT_FUNDAL, TEXT_DE_CE_OPRESTI) + tuple(e for _c, e in MOTIVE_OM[:3])

# (session, question) for the session started now
_inceput = [None]


def trInceput(text):
	"""Translated text: from .po when it exists; otherwise, in languages from INCEPUT_LIMBI, from there; otherwise Romanian."""
	try:
		tradus = _(text)
	except Exception:
		tradus = text
	limba = _limba()
	if tradus == text and limba == "ar" and text == INCEPUT_VARIANTE[1][1]:
		return "الإنترنت و IPTV"
	if tradus == text and limba in INCEPUT_CANALE_LIMBI and text in _CANALE_ORDINE:
		return INCEPUT_CANALE_LIMBI[limba][_CANALE_ORDINE.index(text)]
	if tradus != text or limba == "ro" or limba not in INCEPUT_LIMBI or text not in _INCEPUT_ORDINE:
		return tradus
	return INCEPUT_LIMBI[limba][_INCEPUT_ORDINE.index(text)]


def textIesire():
	return trInceput(TEXT_FUNDAL)


def _trCiorna(text):
	translated = _(text)
	return translated if translated != text else _CIORNA_LIMBI.get(_limba(), {}).get(text, text)


def puneInceput():
	"""Initial question, the one opened now (A.Question with channel problems directly and other categories; when the image knows the written
	response, row "Something else, I'll write"; otherwise variant "Something else"). -> question."""
	scris = hasattr(A, "INTREBARE_SCRIS")
	# Internet/IPTV is visible (ASI1212A); channel problem is chosen directly (AST1212J AS194).
	variante = (INCEPUT_VARIANTE[1],) + INCEPUT_CANALE + INCEPUT_VARIANTE[2:]
	chei = [c for c, _e in variante] + ([] if scris else [INCEPUT_ALTCEVA[0]])
	etichete = [trInceput(e) for _c, e in variante] + ([] if scris else [trInceput(INCEPUT_ALTCEVA[1])])
	identitate = A.identitateCiornaInceput()
	ciorna = A.ciornaInceput(identitate) if scris else ""
	text = trInceput(INCEPUT_TEXT)
	if ciorna:
		text += "\n\n" + _trCiorna(INCEPUT_CIORNA_TEXT) % ciorna
		chei.append("ciorna-inceput")
		etichete.append(_trCiorna(INCEPUT_CIORNA))
	with A._lacatIntrebare:
		vechi = A._intrebare[0]
		if vechi is not None and not vechi.gata.is_set():
			vechi.fara = "inlocuita"
			vechi.gata.set()
		A._intrebareNr[0] += 1
		if scris:
			q = A.Intrebare(A._intrebareNr[0], text, chei, etichete, INCEPUT_S, scris=True)
			# Both the TV keyboard and the web input use this label.
			q.eticheta_scris = _trCiorna(INCEPUT_SCHIMB) if ciorna else trInceput(INCEPUT_SCRIU)
		else:
			q = A.Intrebare(A._intrebareNr[0], trInceput(INCEPUT_TEXT), chei, etichete, INCEPUT_S)
		q.inceput = True
		q.identitate_ciorna = identitate
		q.ciorna_inceput = ciorna
		if q.sesiune is not None:
			q.sesiune.inceput_neterminat = None
		A._intrebare[0] = q
	return q


def pornesteInceput():
	"""After Start (starts): initial question on TV and web, without waiting for the team; its thread closes it at response,
	at time or at assistance stop, like op "question". Does not throw."""
	try:
		c = _controler[0]
		ses = A.sesiune()
		if c is None or ses is None or not ses.activa():
			return
		q = puneInceput()
		_inceput[0] = (ses, q)
		c.cereIntrebare(q)
		try:
			_trezeste(c._tic)
		except Exception as e:
			_jurnal("trezirea intrebarii de inceput: %r" % (e,))
		import threading
		fir = threading.Thread(target=_asteaptaInceput, args=(c, q), name="HdsAsistentaInceput")
		fir.daemon = True
		fir.start()
	except Exception as e:
		_jurnal("intrebarea de inceput: %r" % (e,))


def _asteaptaInceput(c, q):
	try:
		A.asteaptaRaspuns(q)
		if q.sesiune is A.sesiune() and getattr(q.sesiune, "cerere_inceput", None):
			q.sesiune._scrie_stare()
		_peFir.cere(lambda gata: gata(c.inchideIntrebare(q.id)), TERMEN_FIR_S)
		_jurnal("intrebarea de inceput: %s" % A.textRaspunsIntrebare(q)[1])
	except Exception as e:
		_jurnal("intrebarea de inceput (fir): %r" % (e,))


def randInceput():
	"""Row for the team (first row of op "screen"): response to the current session's initial question, "still open"
	while the user hasn't chosen, or "" when the session has no initial question (resumed after a restart)."""
	o = _inceput[0]
	if o is None or o[0] is not A.sesiune():
		r = A.cerereInceputReluata()
		parti = ["%s: %s" % (INCEPUT_RAND, r)] if r else []
		neterminat = A.textInceputNeterminat(A.sesiune())
		if neterminat:
			parti.append(neterminat)
		return "; ".join(parti)
	q = o[1]
	if not q.gata.is_set() and q.ramasS() > 0 and q.asteapta_afisarea and q.motiv_afisare == "standby":
		# FAJ1612L: the dispatcher relies on the "inca deschisa" prefix
		text = "%s: inca deschisa numai in pagina web de %d s: receptorul e in standby (pe televizor apare cand omul il " \
			"aprinde; raspunsul vine la un op ecran urmator)" % (INCEPUT_RAND, max(0, int(A._acum() - q.pornita)))
		neterminat = A.textInceputNeterminat(o[0])
		return text + ("; " + neterminat if neterminat else "")
	if not q.gata.is_set() and q.ramasS() > 0:
		text = "%s: inca deschisa pe televizor de %d s (raspunsul vine la un op ecran urmator)" % (
			INCEPUT_RAND, max(0, int(A._acum() - q.pornita)))
		neterminat = A.textInceputNeterminat(o[0])
		return text + ("; " + neterminat if neterminat else "")
	text = A.textRaspunsIntrebare(q)[1]
	if q.raspuns is not None and q.ciorna_inceput:
		text += A.contextCerereInceput(getattr(o[0], "cerere_inceput", None))
	return "%s: %s" % (INCEPUT_RAND, text)


def _ecranCuInceput():
	"""Op "screen": screen text, with the initial question row above (when it is)."""
	text = _ecranText()
	rand = "\n".join(r for r in (randInceput(), A.randStareIntrebare()) if r)
	if not rand:
		return text
	return rand + "\n\n" + (text if text is not None else "(ecranul nu a raspuns la timp)")


# announcement clock at EXIT (kept, so eTimer does not disappear prematurely)
_ceasIesire = [None]


def anuntaIesirea(session, dupa_ms=400):
	"""EXIT on the assistance screen, while running: assistance remains running; a short, non-modal announcement says so.
	Comes after dupa_ms, when the screen underneath (menu or channel image) has shown: put before closing, the screen
	shown after would cover it (seen on the test receiver, 22.11.2026)."""
	try:
		t = eTimer()
		t.callback.append(lambda: _arataIesirea(session))
		t.start(dupa_ms, True)
		_ceasIesire[0] = t
	except Exception as e:
		_jurnal("anuntul iesirii (ceas): %r" % (e,))
		_arataIesirea(session)


def _arataIesirea(session):
	try:
		from Screens import HdsAnuntRetea as AR
		# announcement window (same as AR.show), but without hiding at key: lifting EXIT would hide it immediately
		# (seen on the test receiver, 22.11.2026)
		if AR._fereastra[0] is None:
			AR._fereastra[0] = session.instantiateDialog(AR.HdsAnuntRetea)
		AR._fereastra[0].anunta(textIesire(), "info", durata_ms=ANUNT_IESIRE_MS, ascunde_la_tasta=False)
	except Exception as e:
		_jurnal("anuntul iesirii: %r" % (e,))


def intreabaMotivul(session, dupa):
	"""After Red + Yes: "Why are you stopping?", a single, optional question. after(code) receives the code (MOTIVE_OM) or
	"" at EXIT, at time or when the window cannot be opened; stopping is done anyway (not a second confirmation)."""
	coduri = [c for c, _e in MOTIVE_OM]
	try:
		from Screens.MessageBox import MessageBox
		lista = [(_(MOTIV_NESPUS), "")] + [(trInceput(e), c) for c, e in MOTIVE_OM[:3]] + [(trInceput(INCEPUT_ALTCEVA[1]), MOTIVE_OM[3][0])]
		dlg = session.openWithCallback(lambda rez=None: dupa(rez if rez in coduri else ""), MessageBox,
			trInceput(TEXT_DE_CE_OPRESTI), MessageBox.TYPE_YESNO, timeout=MOTIV_S, timeout_default="", list=lista,
			default=0)
		if dlg is not None:
			_asteaptaTasteleIntrebarii(dlg)
	except Exception as e:
		_jurnal("intrebarea motivului: %r" % (e,))
		dupa("")


def motivOprire(cod):
	"""Reason for server and log: "by user (screen)" or "by user (screen): finished"."""
	return "de om (ecran): %s" % cod if cod else "de om (ecran)"
