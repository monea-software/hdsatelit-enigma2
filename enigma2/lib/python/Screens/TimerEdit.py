# -*- coding: utf-8 -*-
# Modified by moneasoftware.com and hdsatelit.com, 2026
#
# TimerEdit.py: "Scheduled recordings" (TIMER button, Menu > Recordings) and the overlapping recordings
# window.
#
# TimerEditList: timer list (Components/TimerList.py draws the rows), below it the details of the selected one and the
# location of new recordings with free space (Components/HdsInregistrariProgramate.stareLocNou: same logic and
# texts as the "Recording location" screen, read on a thread). Buttons: OK (or MENU) opens the short list of actions
# for the selected recording (Modify, Stop / Start, Delete, Log, Add, Delete finished, Recording location), so
# everything is handled only with arrows and OK; on an empty list, OK adds (or, when the recording location is invalid,
# it asks first: add or choose location). Green adds, Red deletes, Yellow stops or restarts, Blue deletes finished,
# INFO shows the log; HELP shows them all (HelpableActionMap). A button with no effect has no text; with the HDSatelit
# skin (HdsTimerEditList screen) the buttons are StaticText and the colored bar of a button without text is not
# drawn. On other skins, they remain as Button, as expected by them (widget name="key_red"), and the screen is
# still searched for as TimerEditList. Colored buttons are from ColorActions (one press, not repeated while the
# button is held: each press saves the list to disk).
#
# Any question or open list for a recording remains linked to that timer (boundFunction), not to the row selected at
# the moment of the response: in the meantime, the web page, guide, or second bar might remove it, the list is rebuilt
# (RecordTimer.on_state_change) and the selection moves to the neighbor. Before any change, it is checked if the timer
# is still in RecordTimer (HIP.existaInca); timer.py throws ValueError on a removed one, and an exception in a C++
# call means the error screen.
#
# TimerSanityConflict: "Overlapping recordings", opened by the list, guide, second bar, and immediate recording with
# (session, [new one, overlapping ones...]); it closes with (True, new one) only after a modification or a stop (the one
# who opened it tries again) and with (False, new one) on EXIT, with a message that the new recording was not set. On
# the HDSatelit skin (HdsTimerSanityConflict screen) the new one stays at the top, unhighlighted, and below it the list
# of overlapping ones, with an explanation; on other skins, their widgets remain (timer1, list, timer2). OK opens the short
# list of actions.
#
# List order, status, details, location, default times, and stopping a recurring recording that is running come from the
# same module as the web page (temporizatoare_web.py).

from Components.ActionMap import HelpableActionMap
from Components.MenuList import MenuList
from Components.Sources.StaticText import StaticText
from Components.TimerList import TimerList
from Components.TimerSanityCheck import TimerSanityCheck
from Components.UsageConfig import preferredTimerPath
from Components import HdsInregistrariProgramate as HIP
from RecordTimer import RecordTimerEntry, parseEvent, AFTEREVENT
from .Screen import Screen
from Screens.ChoiceBox import ChoiceBox
from Screens.HelpMenu import HelpableScreen
from Screens.MessageBox import MessageBox
from ServiceReference import ServiceReference
from .TimerEntry import TimerEntry, TimerLog, ECRAN_HDS, skinulHds, areEcran, tasta, puneText
from Tools.BoundFunction import boundFunction

# how often (ms) the screen checks for the location read result and how long it waits at most (s)
CEAS_LOC_MS = 250
ASTEPTARE_LOC_S = 15

# HDSatelit screen of the overlap window (new one on top, overlapping ones below)
ECRAN_SUPRAPUNERE_HDS = "HdsTimerSanityConflict"

# what Yellow does on the chosen recording
GALBEN_NIMIC = 0
GALBEN_PORNESTE = 1
GALBEN_OPRESTE = 2


def numeInregistrare(t):
	return (getattr(t, "name", "") or HIP.numeCanal(t)) if t is not None else ""


def galbenPentru(t, procesat):
	"""What Yellow does on the given recording: starts it (stopped), stops it (pending, or a repeating one that is running
	now: first the three choices) or nothing (finished, or a simple one that is running now)."""
	if t is None:
		return GALBEN_NIMIC
	if t.disabled:
		return GALBEN_PORNESTE
	if procesat:
		return GALBEN_NIMIC
	if t.isRunning() and not t.repeated:
		return GALBEN_NIMIC
	return GALBEN_OPRESTE


class TimerEditList(Screen, HelpableScreen):
	EMPTY = 0
	ENABLE = 1
	DISABLE = 2
	CLEANUP = 3
	DELETE = 4

	def __init__(self, session):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.skinName = [ECRAN_HDS, "TimerEditList"]
		self.titlu = _("Înregistrări programate")
		self.setTitle(self.titlu)

		self.list = []
		self.fillTimerList()
		self["timerlist"] = TimerList(self.list)

		self.key_red_choice = self.EMPTY
		self.key_yellow_choice = self.EMPTY
		self.key_blue_choice = self.EMPTY

		hds = skinulHds()
		self["key_red"] = tasta(hds)
		self["key_green"] = tasta(hds, _("Adaugă"))
		self["key_yellow"] = tasta(hds)
		self["key_blue"] = tasta(hds)
		# below list: empty list message, details of the chosen one, location of new recordings (phrase, problem, detail)
		self["lista_goala"] = StaticText("")
		self["detalii"] = StaticText("")
		self["loc"] = StaticText("")
		self["loc_problema"] = StaticText("")
		self["loc_detaliu"] = StaticText("")

		self["actions"] = HelpableActionMap(self, "OkCancelActions", {
			"ok": (self.keyOk, _("Meniul cu ce poți face; pe lista goală, cu locul înregistrărilor bun, o înregistrare nouă")),
			"cancel": (self.leave, _("Închide lista")),
		}, -1)
		self["culori"] = HelpableActionMap(self, "ColorActions", {
			"red": (self.keyRosu, _("Șterge înregistrarea aleasă (întreabă înainte)")),
			"green": (self.addCurrentTimer, _("Adaugă o înregistrare pe canalul de acum")),
			"yellow": (self.keyGalben, _("Oprește înregistrarea aleasă sau o pornește din nou")),
			"blue": (self.keyAlbastru, _("Șterge din listă înregistrările terminate")),
		}, -1)
		self["directii"] = HelpableActionMap(self, "DirectionActions", {
			"up": (self.up, _("Înregistrarea de deasupra")),
			"down": (self.down, _("Înregistrarea de dedesubt")),
			"left": (self.left, _("Pagina de deasupra")),
			"right": (self.right, _("Pagina de dedesubt")),
			# button held down continues; releasing it does nothing (no "unknown action" in log)
			"upRepeated": self.up,
			"downRepeated": self.down,
			"leftRepeated": self.left,
			"rightRepeated": self.right,
			"upUp": self._nimic,
			"downUp": self._nimic,
			"leftUp": self._nimic,
			"rightUp": self._nimic,
		}, -1)
		self["jurnal"] = HelpableActionMap(self, "TimerEditActions", {
			"log": (self.keyJurnal, _("Jurnalul înregistrării alese")),
		}, -1)
		self["meniu"] = HelpableActionMap(self, "MenuActions", {
			"menu": (self.meniu, _("Meniul cu ce poți face cu înregistrarea aleasă")),
		}, -1)
		self.session.nav.RecordTimer.on_state_change.append(self.onStateChange)

		from enigma import eTimer
		self._inchis = False
		self._loc = None
		self._locCerutLa = 0
		self._ceasLoc = eTimer()
		try:
			self._ceasLoc.callback.append(self._bateLoc)
		except AttributeError:
			self._ceasLoc_conn = self._ceasLoc.timeout.connect(self._bateLoc)
		self.onLayoutFinish.append(self._dupaAsezare)
		self.onShown.append(self.updateState)
		self.onShown.append(self._citesteLocul)
		self.onClose.append(self._laInchidere)

	def _dupaAsezare(self):
		self.setTitle(self.titlu)

	def _nimic(self):
		pass

	def _laInchidere(self):
		self._inchis = True
		self._ceasLoc.stop()
		try:
			self.session.nav.RecordTimer.on_state_change.remove(self.onStateChange)
		except ValueError:
			pass

	# ------------------------------------------------------------------ location of new recordings

	def _citesteLocul(self):
		"""At every show (and when returning from another screen): what is known, then a new read on a thread."""
		from time import time
		self._locCerutLa = time()
		self._arataLocul(HIP.stareLocNou(din_nou=True))
		self._ceasLoc.start(CEAS_LOC_MS, False)

	def _bateLoc(self):
		from time import time
		if self._inchis:
			self._ceasLoc.stop()
			return
		rez = HIP.stareLocNou()
		if rez.get("citit") and not rez.get("se_citeste"):
			self._ceasLoc.stop()
			self._arataLocul(rez)
		elif time() - self._locCerutLa > ASTEPTARE_LOC_S:
			# without result in time (slow disk, clock shifted in the meantime): what is known, otherwise the message
			self._ceasLoc.stop()
			if rez.get("citit"):
				self._arataLocul(rez)
			else:
				self._loc = None
				self["loc"].setText("")
				self["loc_problema"].setText(_("Nu am putut citi locul înregistrărilor."))
				self["loc_detaliu"].setText(rez.get("cale") or "")
		elif rez.get("citit"):
			self._arataLocul(rez)

	def _arataLocul(self, rez):
		if not rez.get("citit"):
			self["loc"].setText(rez.get("text", ""))
			self["loc_problema"].setText("")
			self["loc_detaliu"].setText("")
			return
		self._loc = rez
		if rez.get("bun"):
			self["loc"].setText(rez.get("text", ""))
			self["loc_problema"].setText("")
			self["loc_detaliu"].setText(rez.get("detaliu", ""))
		else:
			self["loc"].setText("")
			self["loc_problema"].setText(rez.get("text", ""))
			self["loc_detaliu"].setText(("%s %s" % (rez.get("detaliu", ""), _("OK deschide meniul, cu „Locul înregistrărilor”."))).strip())

	def _locRau(self):
		return self._loc is not None and not self._loc.get("bun")

	def alegeLocul(self):
		""""Recording location" screen (Screens/HdsLocInregistrari.py) for the location of new recordings; upon
		return the list reads the location again (onShown). "Menu" goal: its opening phrase is the neutral one ("I have
		nowhere to record."), and after choosing a disk it remains open with "Ready..."."""
		try:
			from Screens.HdsLocInregistrari import HdsLocInregistrari
		except ImportError:
			self.session.open(MessageBox, _("Alegerea locului nu este în această imagine."), MessageBox.TYPE_INFO,
				timeout=5)
			return
		self.session.open(HdsLocInregistrari, HIP.locNou(), None, "meniu")

	# ------------------------------------------------------------------ movement in the list

	def up(self):
		self["timerlist"].instance.moveSelection(self["timerlist"].instance.moveUp)
		self.updateState()

	def down(self):
		self["timerlist"].instance.moveSelection(self["timerlist"].instance.moveDown)
		self.updateState()

	def left(self):
		self["timerlist"].instance.moveSelection(self["timerlist"].instance.pageUp)
		self.updateState()

	def right(self):
		self["timerlist"].instance.moveSelection(self["timerlist"].instance.pageDown)
		self.updateState()

	def _ales(self):
		"""(chosen timer, processed) or (None, False)."""
		try:
			sel = self["timerlist"].l.getCurrentSelection()
		except Exception:
			sel = None
		if not sel:
			return None, False
		return sel[0], bool(sel[1])

	def _mai_exista(self, t):
		"""Timer is still in RecordTimer; otherwise the list is rebuilt (someone else removed it in the meantime)."""
		if HIP.existaInca(self.session.nav.RecordTimer, t):
			return True
		self.refill()
		self.updateState()
		return False

	# ------------------------------------------------------------------ OK / MENU: short list

	def keyOk(self):
		cur, _procesat = self._ales()
		if cur is None and not self._locRau():
			self.addCurrentTimer()
		else:
			self.meniu()

	def meniu(self):
		cur, procesat = self._ales()
		lista = []
		if cur is not None:
			lista.append((_("Modifică"), "modifica"))
			galben = galbenPentru(cur, procesat)
			if galben == GALBEN_PORNESTE:
				lista.append((_("Pornește"), "galben"))
			elif galben == GALBEN_OPRESTE:
				lista.append((_("Oprește"), "galben"))
			lista.append((_("Șterge"), "sterge"))
			lista.append((_("Jurnalul înregistrării"), "jurnal"))
		lista.append((_("Adaugă o înregistrare"), "adauga"))
		if HIP.areTerminate(self.list):
			lista.append((_("Șterge cele terminate"), "curata"))
		lista.append((_("Locul înregistrărilor"), "loc"))
		if cur is not None:
			titlu = numeInregistrare(cur)
		elif self._locRau():
			titlu = _("Nu am unde să înregistrez. Alege locul sau adaugă o înregistrare.")
		else:
			titlu = self.titlu
		dlg = self.session.openWithCallback(boundFunction(self._dinMeniu, cur, procesat), ChoiceBox, title=titlu,
			list=lista)
		dlg.setTitle(self.titlu)

	def _dinMeniu(self, t, procesat, ales=None):
		if not ales:
			return
		ce = ales[1]
		if ce == "adauga":
			self.addCurrentTimer()
		elif ce == "curata":
			self.cleanupQuestion()
		elif ce == "loc":
			self.alegeLocul()
		elif t is None or not self._mai_exista(t):
			return
		elif ce == "modifica":
			self.openEdit(t)
		elif ce == "galben":
			self.toggleDisabledState(t)
		elif ce == "sterge":
			self.removeTimerQuestion(t)
		elif ce == "jurnal":
			self.showLog(t)

	# ------------------------------------------------------------------ colored buttons and INFO

	def keyRosu(self):
		cur, _procesat = self._ales()
		if cur is not None:
			self.removeTimerQuestion(cur)

	def keyGalben(self):
		cur, procesat = self._ales()
		if galbenPentru(cur, procesat) != GALBEN_NIMIC:
			self.toggleDisabledState(cur)

	def keyAlbastru(self):
		if HIP.areTerminate(self.list):
			self.cleanupQuestion()

	def keyJurnal(self):
		cur, _procesat = self._ales()
		if cur is not None:
			self.showLog(cur)

	# ------------------------------------------------------------------ stop / start

	def toggleDisabledState(self, t=None):
		if t is None:
			t, _procesat = self._ales()
		if t is None or not self._mai_exista(t):
			return
		rt = self.session.nav.RecordTimer
		if t.disabled:
			print("[TimerEdit] enable timer")
			t.enable()
			timersanitycheck = TimerSanityCheck(rt.timer_list, t)
			if not timersanitycheck.check():
				t.disable()
				print("[TimerEdit] sanity check failed")
				simulTimerList = timersanitycheck.getSimulTimerList()
				if simulTimerList is not None:
					self.session.openWithCallback(self.finishedEdit, TimerSanityConflict, simulTimerList)
			else:
				if timersanitycheck.doubleCheck():
					t.disable()
		else:
			if t.isRunning():
				if t.repeated:
					dlg = self.session.openWithCallback(boundFunction(self.runningEventCallback, t), ChoiceBox,
						title=HIP.intrebareRepetata(t), list=HIP.alegeriRepetata())
					dlg.setTitle(numeInregistrare(t))
				return
			t.disable()
		rt.timeChanged(t)
		# timeChanged() only reorders in memory (timer.py); without saveTimer() the new state would be
		# lost on a power outage before the next save
		rt.saveTimer()
		self.refill()
		self.updateState()

	def runningEventCallback(self, t, result=None):
		if result is None or not self._mai_exista(t):
			return
		HIP.opresteRepetata(self.session.nav.RecordTimer, t, result[1])
		self.refill()
		self.updateState()

	# ------------------------------------------------------------------ buttons and texts below the list

	def updateState(self):
		cur, procesat = self._ales()
		if cur:
			if self.key_red_choice != self.DELETE:
				puneText(self["key_red"], _("Șterge"))
				self.key_red_choice = self.DELETE
			galben = galbenPentru(cur, procesat)
			if galben == GALBEN_PORNESTE and self.key_yellow_choice != self.ENABLE:
				puneText(self["key_yellow"], _("Pornește"))
				self.key_yellow_choice = self.ENABLE
			elif galben == GALBEN_OPRESTE and self.key_yellow_choice != self.DISABLE:
				puneText(self["key_yellow"], _("Oprește"))
				self.key_yellow_choice = self.DISABLE
			elif galben == GALBEN_NIMIC and self.key_yellow_choice != self.EMPTY:
				puneText(self["key_yellow"], "")
				self.key_yellow_choice = self.EMPTY
			self["lista_goala"].setText("")
			self["detalii"].setText(HIP.detalii(cur, procesat))
		else:
			if self.key_red_choice != self.EMPTY:
				puneText(self["key_red"], "")
				self.key_red_choice = self.EMPTY
			if self.key_yellow_choice != self.EMPTY:
				puneText(self["key_yellow"], "")
				self.key_yellow_choice = self.EMPTY
			# no "OK" here: with bad recording location OK opens the menu (keyOk), and loc_detaliu says that
			self["lista_goala"].setText(_("Nu ai nicio înregistrare programată. Apasă VERDE ca să adaugi una sau "
				"alege o emisiune din ghidul TV."))
			self["detalii"].setText("")

		showCleanup = HIP.areTerminate(self.list)
		if showCleanup and (self.key_blue_choice != self.CLEANUP):
			puneText(self["key_blue"], _("Șterge cele terminate"))
			self.key_blue_choice = self.CLEANUP
		elif (not showCleanup) and (self.key_blue_choice != self.EMPTY):
			puneText(self["key_blue"], "")
			self.key_blue_choice = self.EMPTY

	def fillTimerList(self):
		rt = self.session.nav.RecordTimer
		self.list[:] = HIP.listaDin(rt)

	def showLog(self, t=None):
		if t is None:
			t, _procesat = self._ales()
		if t is not None and self._mai_exista(t):
			self.session.openWithCallback(self.finishedEdit, TimerLog, t)

	def openEdit(self, t=None):
		if t is None:
			t, _procesat = self._ales()
		if t is not None and self._mai_exista(t):
			self.session.openWithCallback(self.finishedEdit, TimerEntry, t)

	def cleanupQuestion(self):
		self.session.openWithCallback(self.cleanupTimer, MessageBox, _("Ștergi din listă înregistrările terminate?"),
			default=False)

	def cleanupTimer(self, delete=None):
		if delete:
			self.session.nav.RecordTimer.cleanup()
			# cleanup() only changes the list in memory; without save, the deleted ones would return after a reboot
			self.session.nav.RecordTimer.saveTimer()
			self.refill()
			self.updateState()

	def removeTimerQuestion(self, cur=None):
		if cur is None:
			cur, _procesat = self._ales()
		if not cur:
			return
		self.session.openWithCallback(boundFunction(self.removeTimer, cur), MessageBox,
			_("Ștergi înregistrarea programată „%s”?") % numeInregistrare(cur), default=False)

	def removeTimer(self, cur, result=None):
		""""Yes" to "Delete X?" deletes X (linked to the prompt), never the row chosen now; X removed in the meantime = nothing."""
		if not result or cur is None:
			return
		rt = self.session.nav.RecordTimer
		if HIP.existaInca(rt, cur):
			cur.afterEvent = AFTEREVENT.NONE
			rt.removeEntry(cur)
		self.refill()
		self.updateState()

	def refill(self):
		"""List again from RecordTimer, with the same timer chosen (if it still exists)."""
		lst = self["timerlist"]
		ales = lst.getCurrent()
		try:
			index = lst.getCurrentIndex()
		except Exception:
			index = 0
		self.fillTimerList()
		lst.l.setList(self.list)
		if not self.list or lst.instance is None:
			return
		for i, (t, procesat) in enumerate(self.list):
			if t is ales:
				lst.moveToIndex(i)
				return
		lst.moveToIndex(min(index, len(self.list) - 1))

	def addCurrentTimer(self):
		event = None
		service = self.session.nav.getCurrentService()
		if service is not None:
			info = service.info()
			if info is not None:
				event = info.getEvent(0)

		# current channel; without channel on, TimerEntry requests its choice at save
		serviceref = ServiceReference(self.session.nav.getCurrentlyPlayingServiceReference())

		if event is None:
			# without program from guide: same times as in the web page (in a few minutes, one hour)
			inceput, sfarsit = HIP.oreImplicite()
			data = (inceput, sfarsit, "", "", None)
		else:
			data = parseEvent(event, description=False)

		self.addTimer(RecordTimerEntry(serviceref, checkOldTimers=True, dirname=preferredTimerPath(), *data))

	def addTimer(self, timer):
		self.session.openWithCallback(self.finishedAdd, TimerEntry, timer)

	def finishedEdit(self, answer=None):
		if answer and answer[0]:
			entry = answer[1]
			rt = self.session.nav.RecordTimer
			if not HIP.existaInca(rt, entry):
				# removed in the meantime (web page, guide): timeChanged() would throw ValueError
				self.refill()
				self.updateState()
				self.session.open(MessageBox, _("Înregistrarea a fost ștearsă între timp, deci schimbarea nu s-a "
					"salvat."), MessageBox.TYPE_INFO, timeout=6)
				return
			timersanitycheck = TimerSanityCheck(rt.timer_list, entry)
			success = False
			if not timersanitycheck.check():
				simulTimerList = timersanitycheck.getSimulTimerList()
				if simulTimerList is not None:
					for x in simulTimerList:
						if x.setAutoincreaseEnd(entry):
							rt.timeChanged(x)
					if not timersanitycheck.check():
						simulTimerList = timersanitycheck.getSimulTimerList()
						if simulTimerList is not None:
							self.session.openWithCallback(self.finishedEdit, TimerSanityConflict, timersanitycheck.getSimulTimerList())
					else:
						success = True
			else:
				success = True
			if success:
				rt.timeChanged(entry)
				# same pattern as on shutdown: timeChanged() without saveTimer() would keep the modification only in memory
				rt.saveTimer()

		self.refill()
		self.updateState()

	def finishedAdd(self, answer=None):
		if answer and answer[0]:
			entry = answer[1]
			simulTimerList = self.session.nav.RecordTimer.record(entry)
			if simulTimerList is not None:
				for x in simulTimerList:
					if x.setAutoincreaseEnd(entry):
						self.session.nav.RecordTimer.timeChanged(x)
				simulTimerList = self.session.nav.RecordTimer.record(entry)
				if simulTimerList is not None:
					self.session.openWithCallback(self.finishSanityCorrection, TimerSanityConflict, simulTimerList)
			self.refill()
			self.updateState()

	def finishSanityCorrection(self, answer):
		self.finishedAdd(answer)

	def leave(self):
		self.close()

	def onStateChange(self, entry):
		if self._inchis:
			return
		self.refill()
		self.updateState()


class TimerSanityConflict(Screen, HelpableScreen):
	def __init__(self, session, timer):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.timer = timer
		self.titlu = _("Înregistrări care se suprapun")
		self.setTitle(self.titlu)
		# a method, not lambda: GUISkin.createGUIScreen calls only methods directly (the rest it gives to exec)
		self.onLayoutFinish.append(self._dupaAsezare)
		self.hds = areEcran(ECRAN_SUPRAPUNERE_HDS)

		self.list = []
		self.list2 = []
		for x in timer[1:]:
			self.list2.append((x, False))
		self["timer1"] = TimerList(self.getTimerList(timer[0]))
		self["timer2"] = TimerList(self.list2)
		if self.hds:
			# new one on top (unhighlighted, skin has selectionDisabled), overlapping ones below, an explanation at the bottom
			self.skinName = [ECRAN_SUPRAPUNERE_HDS, "TimerSanityConflict"]
			self["eticheta_noua"] = StaticText(_("Înregistrarea nouă"))
			self["eticheta_alte"] = StaticText(_("Se suprapune cu") if len(timer) > 1 else "")
			self["explicatie"] = StaticText(self._explicatie())
		else:
			# other skins: their widgets (timer1, list, timer2), list rows with new texts
			for x in timer[1:]:
				self.list.append((_("Se suprapune cu „%s”") % numeInregistrare(x), x))
			if len(timer) == 1:
				self.list.append(_("Niciun tuner nu poate recepționa acest canal la ora aleasă."))
			self["list"] = MenuList(self.list)

		hds = skinulHds()
		self["key_red"] = tasta(hds, _("Modifică cea nouă"))
		self["key_green"] = tasta(hds)
		self["key_yellow"] = tasta(hds)
		self["key_blue"] = tasta(hds)

		self["actions"] = HelpableActionMap(self, "OkCancelActions", {
			"ok": (self.keyOk, _("Modifică sau oprește o înregistrare")),
			"cancel": (self.leave_cancel, _("Nu pune înregistrarea nouă")),
		}, -1)
		self["culori"] = HelpableActionMap(self, "ColorActions", {
			"red": (self.editTimer1, _("Modifică înregistrarea nouă")),
			"green": (self.keyVerde, _("Oprește sau pornește înregistrarea nouă")),
			"yellow": (self.keyGalben, _("Modifică înregistrarea aleasă din listă")),
			"blue": (self.keyAlbastru, _("Oprește sau pornește înregistrarea aleasă din listă")),
		}, -1)
		self["directii"] = HelpableActionMap(self, "DirectionActions", {
			"up": (self.up, _("Înregistrarea de deasupra")),
			"down": (self.down, _("Înregistrarea de dedesubt")),
			"upRepeated": self.up,
			"downRepeated": self.down,
			# left / right and button release have nothing to do here (no "unknown action" in log)
			"left": self._nimic,
			"right": self._nimic,
			"leftRepeated": self._nimic,
			"rightRepeated": self._nimic,
			"upUp": self._nimic,
			"downUp": self._nimic,
			"leftUp": self._nimic,
			"rightUp": self._nimic,
		}, -1)
		self.onShown.append(self.updateState)

	def _dupaAsezare(self):
		self.setTitle(self.titlu)

	def _explicatie(self):
		if len(self.timer) == 1:
			ce = _("Niciun tuner nu poate recepționa acest canal la ora aleasă.") + " " + \
				_("Verifică antena și tunerele sau alege alt canal.")
		else:
			ce = _("Receptorul nu le poate prinde pe toate deodată. Alege una și apasă OK ca s-o modifici sau s-o "
				"oprești; după schimbare încerc din nou.")
		return ce + " " + _("EXIT: nu pun înregistrarea nouă.")

	def getTimerList(self, timer):
		return [(timer, False)]

	def _nimic(self):
		pass

	def _alta(self):
		"""Recording chosen from the list of overlapping ones (or None)."""
		if len(self.timer) < 2:
			return None
		if self.hds:
			x = self["timer2"].getCurrent()
		else:
			try:
				i = self["list"].getSelectedIndex()
			except Exception:
				i = 0
			x = self.timer[i + 1] if 0 <= i < len(self.timer) - 1 else None
		return x

	def _poateOpri(self, t):
		return t is not None and (t.disabled or not t.isRunning() or t.repeated)

	# ------------------------------------------------------------------ OK: short list

	def keyOk(self):
		t0 = self.timer[0]
		alta = self._alta()
		lista = [(_("Modifică înregistrarea nouă"), ("modifica", t0))]
		if self._poateOpri(t0):
			lista.append(((_("Pornește înregistrarea nouă") if t0.disabled else _("Oprește înregistrarea nouă")),
				("comuta", t0)))
		if alta is not None:
			nume = numeInregistrare(alta)
			lista.append((_("Modifică „%s”") % nume, ("modifica", alta)))
			if self._poateOpri(alta):
				lista.append(((_("Pornește „%s”") if alta.disabled else _("Oprește „%s”")) % nume, ("comuta", alta)))
		lista.append((_("Nu pune înregistrarea nouă"), ("renunta", None)))
		dlg = self.session.openWithCallback(self._dinMeniu, ChoiceBox, title=_("Ce faci cu înregistrările care se "
			"suprapun?"), list=lista)
		dlg.setTitle(self.titlu)

	def _dinMeniu(self, ales=None):
		if not ales:
			return
		ce, t = ales[1]
		if ce == "renunta":
			self.leave_cancel()
		elif ce == "modifica":
			self.session.openWithCallback(self.finishedEdit, TimerEntry, t)
		elif ce == "comuta":
			self._comuta(t)

	# ------------------------------------------------------------------ keys

	def editTimer1(self):
		self.session.openWithCallback(self.finishedEdit, TimerEntry, self.timer[0])

	def keyVerde(self):
		if self._poateOpri(self.timer[0]):
			self._comuta(self.timer[0])

	def keyGalben(self):
		alta = self._alta()
		if alta is not None:
			self.session.openWithCallback(self.finishedEdit, TimerEntry, alta)

	def keyAlbastru(self):
		alta = self._alta()
		if self._poateOpri(alta):
			self._comuta(alta)

	def _comuta(self, t):
		"""Stop (or start) the data recording, then whoever opened the window tries again."""
		if t.disabled:
			t.disabled = False
		elif not t.isRunning() or t.repeated:
			t.disabled = True
		self._dupaSchimbare(t)

	def finishedEdit(self, answer=None):
		if answer and answer[0]:
			self._dupaSchimbare(answer[1])

	def _dupaSchimbare(self, t):
		# an existing recording, changed here, is reordered and saved; the new one is placed by whoever opened
		# the window when they try again
		rt = self.session.nav.RecordTimer
		if t is not self.timer[0] and HIP.existaInca(rt, t):
			try:
				rt.timeChanged(t)
				rt.saveTimer()
			except ValueError as eroare:
				print("[TimerEdit] suprapunere: %s" % eroare)
		self.leave_ok()

	def leave_ok(self):
		self.close((True, self.timer[0]))

	def leave_cancel(self):
		t0 = self.timer[0]
		if HIP.existaInca(self.session.nav.RecordTimer, t0):
			self.close((False, t0))
			return
		alte = ", ".join("„%s”" % numeInregistrare(x) for x in self.timer[1:4])
		if alte:
			text = _("Înregistrarea „%s” nu s-a pus: se suprapune cu %s.") % (numeInregistrare(t0), alte)
		else:
			text = _("Înregistrarea „%s” nu s-a pus: niciun tuner nu poate recepționa canalul la ora aleasă.") % \
				numeInregistrare(t0)
		self.session.openWithCallback(self._dupaMesaj, MessageBox, text, MessageBox.TYPE_INFO, timeout=8)

	def _dupaMesaj(self, *argumente):
		self.close((False, self.timer[0]))

	def up(self):
		if self.hds:
			self["timer2"].instance.moveSelection(self["timer2"].instance.moveUp)
		else:
			self["list"].instance.moveSelection(self["list"].instance.moveUp)
			self["timer2"].moveToIndex(self["list"].getSelectedIndex())
		self.updateState()

	def down(self):
		if self.hds:
			self["timer2"].instance.moveSelection(self["timer2"].instance.moveDown)
		else:
			self["list"].instance.moveSelection(self["list"].instance.moveDown)
			self["timer2"].moveToIndex(self["list"].getSelectedIndex())
		self.updateState()

	def updateState(self):
		t0 = self.timer[0]
		if not self._poateOpri(t0):
			puneText(self["key_green"], "")
		else:
			puneText(self["key_green"], _("Pornește cea nouă") if t0.disabled else _("Oprește cea nouă"))
		alta = self._alta()
		if alta is None:
			# on skin HDSatelit the key without text is not visible; on others only the empty text remains
			puneText(self["key_yellow"], "")
			puneText(self["key_blue"], "")
			return
		puneText(self["key_yellow"], _("Modifică cealaltă"))
		if not self._poateOpri(alta):
			puneText(self["key_blue"], "")
		else:
			puneText(self["key_blue"], _("Pornește cealaltă") if alta.disabled else _("Oprește cealaltă"))
