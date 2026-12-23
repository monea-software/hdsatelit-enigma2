# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# CamSetup.py: "Conditional Access modules" screen (Conditional Access menu), access modules and card servers
# installed on the receiver.
#   - list = only installed modules: scripts /etc/init.d/<type>.<x> placed by their packages, plus "None"
#     (and card server scripts, only when one is installed); no executable guessed from /usr/bin; types are
#     found by Components/HdsModuleAcces.py by shape, without names written in code;
#   - each row says if the module is chosen (link /etc/init.d/<type>, started at receiver boot) and if it is
#     running (from /proc, without commands started on thread enigma2);
#   - Green selects and starts, Red stops, Yellow restarts, only through the module script, without blocking, with
#     a message when the script finished or crashed; no signal sent directly to a process;
#   - Blue (0.2.8): own web interface of the running module, opened ON TV, unchanged, in
#     the image browser (Plugins/Extensions/HdsNavigator, cam module: only its address on the receiver, 127.0.0.1:<its
#     port>, found at runtime by Components/HdsInterfeteCam.py). Nothing is read or changed here from the module
#     (neither readers nor lines): what can be done on its page is decided by its page. Without a running
#     module: a message, the browser does not start. INFO opens "Decryption info" (Screens/CamInfo.py), which
#     was previously on Blue;
#   - only with arrows and OK: OK on a running module opens a short list (Stop, Restart, Web interface, About
#     decryption, and Select when not chosen); on a stopped one or on "None", OK does what Green does;
#   - details (process memory and threads, in simple words) are rewritten only when something has changed, and the page
#     scrolled with Left / Right remains at the read from 5 in 5 seconds;
#   - readable address of the web interface stays in the active module details. Only httpport is read from the configuration
#     indicated by the process, on a separate thread, without network test; + means HTTPS;
#   - at the end of details (0.7.1), Stream Relay: how many channels the list has, where it is added from, and why the relay does
#     not respond (Components/HdsStreamRelay.liniiStare), as on the Conditional Access web page.
#   - on the running module (0.7.4, 11.11.2026), when SoftCSA is not ready with it (does not know protocol 3 with
#     extended words, like OSCam-smod): a row that it does not decrypt ICAM channels and which module
#     decrypts them (Components/HdsSoftCsa.randModul), same as on the Conditional Access
# web page. All logic is in Components/HdsModuleAcces.py (the same one used by the web
# interface, HdsWebControl/acces_conditionat_web.py); the screen just shows it. text_rezultat and pid_de_aratat are also used by the web page, so the texts are
# the same. 0.7.7 (16.11.2026; LinuxSat 164183 #970691 and #970816): on a module that is not running, details say in a sentence why
# it cannot start (program missing, no start permission, is for another processor, missing a library; Components/HdsModulNepornit.py), and
# OK gives as the first choice "Install <module> from HD feed Satelit": our package of the same module, installed, chosen, and
# started. 0.7.7: under the installed modules of each type, modules from HD feeds Satelit that are not installed
# (Components/HdsModulNepornit.dinFeed), one row "Install <module> from HD feed Satelit"; OK (or Green) installs it, chooses it, and
# starts it, without the path through Extensions. Row details: package description and version.
from enigma import eTimer
import threading

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Components import HdsModuleAcces
from Components import HdsInterfeteCam

REIMPROSPATARE = 5000   # ms: status (what is running) is re-read while the screen is open.
# Rows at the end of the list, read-only (MDA, darog69, forum 479 #2447): a module started by another program
# (HdsModuleAcces.pornite_de_alt_program) and the CI module in each slot (HdsModuleAcces.sloturi_ci). In self.rows they
# have instead of the type one of the signs below (no type starts with "*"), so status() gives None and no module
# command leaves from them: OK on the CI row opens the Common Interface screen, on the other "About decryption".
RAND_ALT = "*alt"
RAND_CI = "*ci"
# 0.7.7: row of a module from the feed that is not installed (HdsModulNepornit.dinFeed); in self.rows (RAND_FEED, the package)
RAND_FEED = "*feed"
RANDURI_SPECIALE = (RAND_ALT, RAND_CI, RAND_FEED)


def _nepornit(fel, sufix, sistem=None):
	"""0.7.7: why the module cannot start (Components/HdsModulNepornit.diagnosticPeEcran), or None"""
	if sufix is None or fel in RANDURI_SPECIALE:
		return None
	try:
		from Components import HdsModulNepornit
		return HdsModulNepornit.diagnosticPeEcran(sistem or HdsModuleAcces.SistemAcces(), fel, sufix)
	except Exception as e:
		print("[CamSetup] modulul care nu porneste: %r" % (e,))
		return None


def _dinFeed():
	"""0.7.7: modules from the feed that are not installed (Components/HdsModulNepornit.dinFeed), or [] when they cannot be read"""
	try:
		from Components import HdsModulNepornit
		return HdsModulNepornit.dinFeed()
	except Exception as e:
		print("[CamSetup] modulele din feed: %r" % (e,))
		return []


def text_ci(slot, cod, nume):
	"""Row of a CI slot (HdsModuleAcces.sloturi_ci), same in the screen and on the web page."""
	if cod == 2:
		stare = nume or _("modul pregătit")
	elif cod == 1:
		stare = _("se pornește")
	else:
		stare = _("slot oprit")
	return _("Modul CI în slotul %d: %s") % (slot + 1, stare) + "  (%s)" % _("Common Interface")


def text_alt(a):
	"""Row of a module started by another program (HdsModuleAcces.pornite_de_alt_program)."""
	return _("Rulează acum: %s (pornit de alt program)") % a["nume"]


def detalii_alt(a):
	"""Its details, same in the screen and on the web page: executable, PID, and who stops it."""
	rez = [_("Programul: %s (PID %s).") % (a["cale"], ", ".join(str(p) for p in a["pids"])),
		_("L-a pornit alt program (alt manager de module sau o comandă), nu lista de aici. "
			"Se oprește și se repornește din programul care l-a pornit.")]
	if a.get("sters"):
		# CAM0612A (AS545): its program was deleted from disk (HdsModuleAcces.program_sters)
		rez.append(_("Programul lui a fost șters de pe receptor: merge până la repornire, apoi nu mai pornește. "
			"Alege un modul din listă ca să ai unul care pornește singur."))
	return rez


def gazda_interfata_web():
	"""Address from the receiver network, without DNS lookup or connections."""
	try:
		from Components.Network import iNetwork
		for adaptor in iNetwork.getConfiguredAdapters():
			ip = iNetwork.getAdapterAttribute(adaptor, 'ip')
			if iNetwork.getAdapterAttribute(adaptor, 'up') and ip and len(ip) == 4 and any(ip):
				return '.'.join(str(x) for x in ip)
	except Exception:
		pass
	import socket
	return socket.gethostname()


def randuri_interfata_web(interfata):
	"""Detail rows with the web interface address of a module (an element from HdsModuleAcces.interfete_web): same text
	on the module row in the list and on the one started by another program."""
	adresa = '%s://%s:%d/' % (interfata['protocol'], gazda_interfata_web(), interfata['port'])
	randuri = [_("Interfața web: %s") % adresa]
	# the user and password rows only when the module's configuration sets them (an empty "Password:" row made
	# people think they need one; AS207)
	if interfata.get("utilizator"):
		randuri.append(_("Utilizator: %s") % interfata["utilizator"])
	if interfata.get("parola"):
		randuri.append(_("Parolă") + ": " + interfata["parola"])
	randuri.append(_("Deschide adresa în browserul telefonului sau al calculatorului din aceeași rețea."))
	return randuri


def randuri_panou_oprit(x):
	"""0.8.0 OSC0: rows of the module running without a web panel, because its configuration does not have it (an element from
	HdsModuleAcces.fara_panou_web): why the address does not open and the key that starts it."""
	if x.get("tip") == "dvbapi":
		return [x["mesaj"], _("Blue: enable DVB API and restart the module. Existing settings are backed up.")]
	return [_("Panoul web e oprit în configurarea modulului (%s), de aceea adresa lui nu se deschide.") % x["cale"],
		_("Albastru: pornește panoul web pe portul %d. Restul configurării rămâne la fel, iar copia veche stă lângă ea.") %
		(x.get("port") or HdsModuleAcces.PANOU_PORT)]


def _liniiStreamRelay(stari=None):
	"""Stream Relay rows at the end of details (0.7.1, HdsStreamRelay.liniiStare), or [] on an error. With `stari` (0.7.7:
	modules read on thread, citesteEcranul), the relay reason takes them from them, without another module read."""
	try:
		from Components import HdsStreamRelay
		if stari is not None:
			return HdsStreamRelay.stare(H=HdsModuleAcces.ModuleCitite(stari))["linii"]
		return HdsStreamRelay.liniiStare()
	except Exception as e:
		print("[CamSetup] Stream Relay: %s" % e)
		return []


def _randIcam(ruleaza):
	"""ICAM row of the running module (0.7.4, Components/HdsSoftCsa.randModul), or "" on an error."""
	try:
		from Components import HdsSoftCsa
		return HdsSoftCsa.randModul(_, ruleaza)
	except Exception as e:
		print("[CamSetup] ICAM: %s" % e)
		return ""


def _vmrss(sistem, pid):
	"""VmRSS in kB from /proc/<pid>/status, or -1 when it cannot be read"""
	for r in HdsModuleAcces.memorie(sistem, pid):
		parti = r.split()
		if parti[0] == "VmRSS:" and len(parti) > 1 and parti[1].isdigit():
			return int(parti[1])
	return -1


def pid_de_aratat(sistem, pids):
	"""The working process, among those started by the same script (HdsModuleAcces.Emulator.pids). An emulator with an internal
	watchdog has two processes with the same executable: the watchdog (small, one thread, no devices) and the child, which
	decrypts. The process holding the decryption socket (HdsInterfeteCam.SOCKET_DECRIPTARE) or a card reader / CA device is
	chosen; when none is seen (no read permission in /proc/<pid>/fd), the one with the largest VmRSS; in case of a tie,
	the first one. None without processes."""
	pids = list(pids or [])
	if len(pids) < 2:
		return pids[0] if pids else None
	socketuri = HdsInterfeteCam.inode_decriptare(sistem)
	for pid in pids:
		p = HdsInterfeteCam.citeste_proces(sistem, pid)
		if p is None:
			continue
		if p.socketuri & socketuri:
			return pid
		for d in p.dispozitive:
			if HdsInterfeteCam._CITITOR_CARD.match(d) or HdsInterfeteCam._CA.match(d):
				return pid
	return max(pids, key=lambda pid: _vmrss(sistem, pid))


def randuri_proces(linii):
	"""rows from /proc/<pid>/status (HdsModuleAcces.memory or the whole file) in simple terms: memory used (VmRSS,
	in rounded MB, at least 1) and working threads (Threads); the rest of the rows are not shown"""
	rez = []
	for r in linii:
		parti = r.split()
		if len(parti) < 2 or not parti[1].isdigit():
			continue
		if parti[0] == "VmRSS:":
			rez.append(_("Memoria folosită: %s MB") % max(1, int(round(int(parti[1]) / float(1 << 10)))))
		elif parti[0] == "Threads:":
			rez.append(_("Fire de lucru: %s") % parti[1])
	return rez


def citesteEcranul(sistem=None):
	"""0.7.7: everything the screen (and web page) reads at a refresh, without widgets and without enigma, so good
	to run on a thread (HdsModuleAcces.CitirePeFir): modules by type, those started by another program, memory of the
	shown process of each running module, and why each stopped module cannot start. Each link, folder, and file is read only
	once (HdsModuleAcces.SistemCuMemorie). Scripts are not prepared here (HdsModuleAcces.pregateste_scripturi remains on
	thread enigma2)."""
	sistem = HdsModuleAcces.SistemCuMemorie(sistem or HdsModuleAcces.SistemAcces())
	stari = HdsModuleAcces.feluri_de_aratat(sistem, pregateste=False)
	alte = HdsModuleAcces.pornite_de_alt_program(sistem, stari)
	memorie, nepornit, pids, acces_local = {}, {}, {}, {}
	pluginuri = {}
	destinatie = getattr(HdsModuleAcces, 'configurare_plugin', None)
	for st in stari:
		for e in st.emulatoare:
			# A live update can leave the previous component loaded until the next GUI restart.
			if hasattr(HdsModuleAcces, "rand_acces_local"):
				acces_local[(st.fel, e.sufix)] = HdsModuleAcces.rand_acces_local(sistem, e, _)
			if e.pids:
				plugin = destinatie(sistem, e) if destinatie else None
				if plugin:
					pluginuri[(st.fel, e.sufix)] = HdsModuleAcces.text_configurare_plugin(plugin)
				pid = pids[(st.fel, e.sufix)] = pid_de_aratat(sistem, e.pids)
				memorie[(st.fel, e.sufix)] = HdsModuleAcces.memorie(sistem, pid) if pid is not None else []
			else:
				nepornit[(st.fel, e.sufix)] = _nepornit(st.fel, e.sufix, sistem)
	for a in alte:
		memorie[(RAND_ALT, a["pids"][0])] = HdsModuleAcces.memorie(sistem, pid_de_aratat(sistem, a["pids"]))
	extern = getattr(HdsModuleAcces, "pornire_externa", None)
	return {"stari": stari, "alte": alte, "memorie": memorie, "nepornit": nepornit, "pid": pids, "acces_local": acces_local,
		"pluginuri": pluginuri, "pornire_externa": extern(sistem, stari[0]) if extern and stari else {}}


def _alegere():
	"""ChoiceBox with all its map actions handled: ChoiceBox binds also DirectionActions, but handles only up /
	down, so each release of an arrow would write "unknown action" in the log"""
	from .ChoiceBox import ChoiceBox

	class Alegere(ChoiceBox):
		def __init__(self, session, **k):
			ChoiceBox.__init__(self, session, **k)
			actiuni = self["actions"].actions
			for nume in ("left", "right", "upUp", "downUp", "leftUp", "rightUp", "upRepeated", "downRepeated",
					"leftRepeated", "rightRepeated"):
				actiuni.setdefault(nume, self.nimic)

		def nimic(self):
			pass
	return Alegere


def text_pornire_externa(extern):
	return "%s: %s (%s)" % (_("Pornire automată"), extern["sufix"], extern["cale"])


def _eticheta(fel, nume, principal):
	"""row name: for standard modules (type `principal`, first of HdsModuleAcces.types) with nothing
	in front, for card servers with "Card server:" in front"""
	if fel == principal:
		return nume
	return _("Server de carduri: %s") % nume


def text_rezultat(r):
	"""message for the result of an operation (HdsModuleAcces.Operation)"""
	nume = r.get("nume") or ""
	m = r.get("motiv")
	if m == "ales":
		text = _("%s a pornit.") % nume + " " + _("Pornește la fiecare pornire a receptorului.")
	elif m == "niciunul":
		text = _("La pornirea receptorului nu pornește niciun modul.")
	elif m == "pornit":
		text = _("%s a pornit.") % nume
	elif m == "oprit":
		text = _("%s s-a oprit.") % nume
		if r.get("ramane_ales"):
			text += " " + _("Rămâne ales: pornește din nou la pornirea receptorului.")
	elif m == "repornit":
		text = _("%s a repornit.") % nume
	elif m == "ruleaza_deja":
		text = _("%s rulează deja.") % nume
	elif m == "nimic_pornit":
		text = _("Niciun modul nu rulează.")
	elif m == "niciunul_ales":
		text = _("Nu este ales niciun modul.")
	elif m == "ocupat":
		text = _("Așteaptă să se termine comanda de acum.")
	elif m == "nu_e_legatura":
		text = _("%s nu este o legătură; alegerea nu se schimbă.") % nume
	elif m == "legatura":
		text = _("Alegerea nu s-a putut salva: %s") % (r.get("eroare") or "")
	elif m == "nu_s_a_oprit":
		text = _("%s nu s-a oprit.") % nume
	elif m == "nu_a_pornit":
		text = _("%s nu a pornit.") % nume
	elif m == "termen":
		text = _("Scriptul lui %s nu a terminat în %s secunde.") % (nume, r.get("secunde") or 0)
	else:  # unknown
		text = _("%s nu mai este instalat.") % nume
	if not r.get("ok") and r.get("cod") is not None:
		text += "\n" + _("Răspunsul scriptului (codul %s): %s") % (r["cod"], r.get("raspuns") or "-")
	if not r.get("ok") and r.get("diagnostic"):
		# CAM0612A (AS545): why it did not start, same phrase as in module details (Components/HdsModulNepornit.text)
		try:
			from Components import HdsModulNepornit
			fraza = HdsModulNepornit.text(r["diagnostic"])
			if fraza:
				text += "\n" + fraza
		except Exception as e:
			print("[CamSetup] diagnosticul rezultatului: %r" % (e,))
	return text


def _limitaPagina(w, pagina):
	"""scrolled page, at most the last page of a ScrollLabel (pages attribute: None = a single page)"""
	if not hasattr(w, "pages"):
		return pagina
	return max(0, min(pagina, (w.pages or 1) - 1))


def text_pas(actiune, nume):
	"""what starts an operation now (HdsModuleAcces.Operation, la_pas): script action and module name"""
	if actiune == "stop":
		return _("Se oprește %s...") % nume
	if actiune == "restart":
		return _("Se repornește %s...") % nume
	return _("Se pornește %s...") % nume


def _anunta_dupa_inchidere(r):
	"""result of an operation finished after the screen closed: a short window over what is on the screen"""
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text_rezultat(r), MessageBox.TYPE_INFO if r.get("ok") else MessageBox.TYPE_ERROR, 10,
			"HdsModuleAcces")
	except Exception as e:
		print("[CamSetup] rezultat dupa inchidere: %s (%s)" % (r.get("motiv"), e))


# 0.7.7: row of human public keys (Components/HdsCheiPublice.py), at the end of the list, after CI modules; in self.rows (RAND_CHEI,
# None). It is a special row like the others (no module command starts from it): OK and Green bring the keys, Yellow changes the
# address from where they are fetched.
RAND_CHEI = "*chei"
RANDURI_SPECIALE = RANDURI_SPECIALE + (RAND_CHEI,)
# 0.8.0: the last row, "add your own program (OSCam or NCam)" (Components/HdsModulPropriu.py): OK searches the stick, the
# disk, /tmp and /usr/softcam on a thread, then the chosen file is copied and gets its start script (FAA7MED, forum 588)
RAND_PROPRIU = "*propriu"
RANDURI_SPECIALE = RANDURI_SPECIALE + (RAND_PROPRIU,)

RAND_SERVERE = "hds-starea-serverelor"
RAND_CICLU = "hds-ciclu"
RANDURI_SPECIALE = RANDURI_SPECIALE + (RAND_SERVERE, RAND_CICLU)


def _propriu():
	"""Components.HdsModulPropriu, or None when it cannot be loaded (then the row does not show)"""
	try:
		from Components import HdsModulPropriu
		return HdsModulPropriu
	except Exception as e:
		print("[CamSetup] programul propriu: %r" % (e,))
		return None


def _cheiPublice():
	"""Components.HdsCheiPublice, or None when it cannot load (then the row does not appear)."""
	try:
		from Components import HdsCheiPublice
		return HdsCheiPublice
	except Exception as e:
		print("[CamSetup] cheile publice: %r" % (e,))
		return None


class CamSetup(Screen):
	skin = """
	<screen name="CamSetup" position="center,center" size="1240,860" title="Module de acces condiționat">
		<widget name="lista" position="30,20" size="1180,300" font="Regular;30" itemHeight="50" scrollbarMode="showOnDemand" />
		<widget name="stare" position="30,332" size="1180,76" font="Regular;26" foregroundColor="#ffcc66" />
		<widget name="detalii" position="30,418" size="1180,352" font="Regular;24" />
		<widget source="key_red" render="Label" position="30,790" size="280,50" zPosition="1" font="Regular;24" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget source="key_green" render="Label" position="330,790" size="280,50" zPosition="1" font="Regular;24" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
		<widget source="key_yellow" render="Label" position="630,790" size="280,50" zPosition="1" font="Regular;24" halign="center" valign="center" backgroundColor="#a08000" transparent="0" />
		<widget source="key_blue" render="Label" position="930,790" size="280,50" zPosition="1" font="Regular;24" halign="center" valign="center" backgroundColor="#185090" transparent="0" />
	</screen>
	"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Module de acces condiționat"))
		self["lista"] = MenuList([])
		self["stare"] = Label("")
		self["detalii"] = ScrollLabel("")
		self["key_red"] = StaticText(_("Oprește"))
		self["key_green"] = StaticText(_("Pornește"))
		self["key_yellow"] = StaticText(_("Repornește"))
		self["key_blue"] = StaticText(_("Interfața web"))

		# WizardActions and ColorActions have only the actions below, all handled: no "unknown action" in the
		# log (DirectionActions would have sent upUp, downRepeated...). Left/Right page in details.
		self["actions"] = ActionMap(["WizardActions", "ColorActions"],
		{
			"ok": self.ok,
			"back": self.close,
			"up": self.sus,
			"down": self.jos,
			"left": self.paginaSus,
			"right": self.paginaJos,
			"red": self.rosu,
			"green": self.verde,
			"yellow": self.galben,
			"blue": self.albastru,
		}, -1)
		# INFO: "Decryption information". The InfobarEPGActions context has only the INFO key (data/keymap.xml),
		# so no unhandled action.
		self["info_actions"] = ActionMap(["InfobarEPGActions"], {"showEventInfo": self.informatii}, -1)

		self.stari = []          # HdsModuleAcces.Status, one for each shown type (first: of standard modules)
		self.alte = []           # HdsModuleAcces.pornite_de_alt_program: modules started by another program
		self.ci = []             # HdsModuleAcces.sloturi_ci: (slot, status, name)
		self.dinFeed = []        # HdsModulNepornit.dinFeed: modules from the feed that are not installed
		self.randuri = []        # (type, suffix or None for "None"), in the order from the list
		self.texte = []
		self.textDetalii = None     # text shown in details and its row: same = no rewrite (scrolling remains)
		self.randDetalii = None
		self.paginaDetalii = 0      # how many pages were scrolled in details (Left / Right), put back after a rewrite
		self.operatie = None
		self.interfeteWeb = []
		self.faraPanou = []      # 0.8.0 OSC0: modules running without a web panel in configuration
		self.rezultatPanou = None
		self._panouDupaCitire = None
		self.ceasPanou = eTimer()
		self.ceasPanou.callback.append(self.verificaPanoul)
		self.rezultatWeb = None
		self.ceasWeb = eTimer()
		self.ceasWeb.callback.append(self.verificaInterfeteWeb)
		self.ceas = eTimer()
		self.ceas.callback.append(self.reimprospateaza)
		self["lista"].onSelectionChanged.append(self.arataDetalii)
		self.onLayoutFinish.append(self.porneste)
		self.onClose.append(self.laInchidere)
		# 0.7.7: progress of the job "Install <module> from HD feed Satelit" (started from here or from the web page)
		try:
			from Components import HdsModulNepornit
			HdsModulNepornit.asculta(self.laInlocuire)
		except Exception as e:
			print("[CamSetup] HdsModulNepornit: %r" % (e,))
		# 0.7.7: progress of fetching public keys (started from here or from the web page)
		self.chei = _cheiPublice()
		if self.chei is not None:
			self.chei.asculta(self.laChei)
			self.onClose.append(self.lasaChei)

	# ------------------------------------------------ state
	def porneste(self):
		# 0.7.7: reading modules runs on a thread (citesteEcranul, HdsModuleAcces.CitirePeFir); here, on thread
		# enigma2, remain the prepared scripts (when something changed in their folder), CI slots and modules from the feed
		self.cititor = HdsModuleAcces.CitirePeFir()
		self.citita = None          # last read (citesteEcranul): memory and diagnostics of each row, without other reads
		if HdsModuleAcces.citire_pe_fir(HdsModuleAcces.SistemAcces()):
			# a module installed just before (from Extensions) immediately becomes the chosen one, when none is chosen (module guard)
			HdsModuleAcces.paza_acum()
		self.reimprospateaza()
		self.ceas.start(REIMPROSPATARE, False)

	def laInchidere(self):
		self._panouDupaCitire = None
		try:
			from Components import HdsModulNepornit
			HdsModulNepornit.lasa(self.laInlocuire)
		except Exception:
			pass
		if getattr(self, "cititor", None) is not None:
			self.cititor.opreste()
		self.ceas.stop()
		self.ceasWeb.stop()
		del self.ceasWeb.callback[:]
		self.ceasPanou.stop()
		del self.ceasPanou.callback[:]
		del self.ceas.callback[:]
		if self.operatie is not None and not self.operatie.gata:
			self.operatie.desprinde(_anunta_dupa_inchidere)
		self.operatie = None

	def reimprospateaza(self):
		"""0.7.7: reading (citesteEcranul) on a thread; list and details are written in the app, on thread enigma2. On the test system
		(a root in a folder, HdsModuleAcces.citire_pe_fir) everything on the spot. While a read is running, another does not start;
		if in the meantime a module command finished (HdsModuleAcces.generation), its result is old: it is discarded and read again."""
		if getattr(self, "cititor", None) is None:
			self.cititor = HdsModuleAcces.CitirePeFir()
		sistem = HdsModuleAcces.SistemAcces()
		self.pregatesteScripturi(sistem)
		if self.cititor.in_curs():
			return
		if not HdsModuleAcces.citire_pe_fir(sistem):
			self.aplica(self.citesteAcum(sistem))
			return
		generatie = HdsModuleAcces.generatie()
		try:
			self.cititor.porneste(lambda: (generatie, citesteEcranul(sistem)), self.dupaCitire)
		except Exception as e:
			print("[CamSetup] citirea pe fir: %r" % (e,))
			self.aplica(self.citesteAcum(sistem))
			return
		if getattr(self, "citita", None) is None and not self.texte:
			# first read, with the list still empty (usually under a second)
			self.textCitire = _("citesc lista...")
			self["stare"].setText(self.textCitire)

	def pregatesteScripturi(self, sistem):
		"""Module scripts put by another manager and those deleted by the removal of another package (HdsModuleAcces.pregateste_scripturi),
		on thread enigma2, only when something changed in their folders (HdsModuleAcces.pregateste_la_schimbare)."""
		HdsModuleAcces.pregateste_la_schimbare(sistem)

	def citesteAcum(self, sistem):
		try:
			return citesteEcranul(sistem)
		except Exception as e:
			print("[CamSetup] citirea modulelor: %s" % e)
			return None

	def dupaCitire(self, rezultat, eroare):
		if eroare is not None:
			print("[CamSetup] citirea modulelor: %r" % (eroare,))
		if rezultat is not None and rezultat[0] != HdsModuleAcces.generatie():
			self.reimprospateaza()
			return
		self.aplica(rezultat[1] if rezultat is not None else None)

	def aplica(self, citita):
		"""List and details from the `citita` read (citesteEcranul; None = could not be read), on thread enigma2."""
		self.citita = citita
		if getattr(self, "textCitire", None):
			try:
				if self["stare"].getText() == self.textCitire:
					self["stare"].setText("")
			except Exception:
				pass
			self.textCitire = None
		self.stari = citita["stari"] if citita else []
		self.extern = (citita or {}).get("pornire_externa", {})
		self.randExtern = (self.extern["fel"], self.extern["sufix"]) if self.extern else None
		ales_acum = self.randCurent()
		randuri, texte = [], []
		principal = self.felPrincipal()
		self.dinFeed = _dinFeed()
		for st in self.stari:
			niciunul = st.ales_emulator() is None and st.fel != self.extern.get("fel")
			randuri.append((st.fel, None))
			texte.append(_eticheta(st.fel, _("Niciunul"), principal) + ("  (%s)" % _("ales") if niciunul else ""))
			for e in st.emulatoare:
				semne = []
				if e.ales:
					semne.append(_("ales"))
				elif (st.fel, e.sufix) == self.randExtern:
					semne.append(_("Pornire automată"))
				if e.pids:
					semne.append(_("rulează"))
				elif citita and citita.get("nepornit", {}).get((st.fel, e.sufix)):
					# CAM0612A (AS545): script left without a program (or with a broken program) is visible from the list
					semne.append(_("nu poate porni"))
				elif e.ales:
					semne.append(_("oprit"))
				# name with the actual module version next to it (HdsModuleAcces.versiune_modul)
				texte.append(_eticheta(st.fel, HdsModuleAcces.eticheta_modul(e), principal) +
					("  (%s)" % ", ".join(semne) if semne else ""))
				randuri.append((st.fel, e.sufix))
			for x in self.dinFeed:
				if x["fel"] == st.fel:
					from Components import HdsModulNepornit
					randuri.append((RAND_FEED, x["pachet"]))
					texte.append(_eticheta(st.fel, HdsModulNepornit.textOfertaFeed(x), principal))
		self.alte = citita["alte"] if citita else []
		self.ci = HdsModuleAcces.sloturi_ci()
		for a in self.alte:
			randuri.append((RAND_ALT, a["pids"][0]))
			texte.append(text_alt(a))
		for slot, cod, nume in self.ci:
			randuri.append((RAND_CI, slot))
			texte.append(text_ci(slot, cod, nume))
		self.adaugaRandChei(randuri, texte)
		randuri.append((RAND_SERVERE, None))
		texte.append(_("Starea serverelor"))
		randuri.append((RAND_CICLU, None))
		texte.append(_("Verifică cheile (CW Cycle Check)"))
		MP = _propriu()
		if MP is not None:
			randuri.append((RAND_PROPRIU, None))
			texte.append(_(MP.TEXT_RAND))
		dorit = getattr(self, "randDorit", None)
		muta = dorit is not None and dorit in randuri
		if muta:
			# the module just added: the cursor goes to its row
			self.randDorit = None
			ales_acum = dorit
		if texte != self.texte or randuri != self.randuri or muta:
			self.randuri, self.texte = randuri, texte
			self["lista"].setList([(t, r) for t, r in zip(texte, randuri)])
			if ales_acum in randuri:
				self["lista"].moveToIndex(randuri.index(ales_acum))
			else:
				# Focus the startup choice only when opening the list.
				for i, (fel, sufix) in enumerate(randuri):
					st = self.stare(fel)
					ales = st.ales_emulator() if st is not None else None
					if (fel, sufix) == self.randExtern or (ales is not None and ales.sufix == sufix):
						self["lista"].moveToIndex(i)
						break
		# Stream Relay once per read, with modules already read (without reading them a second time on thread enigma2)
		self.liniiReleu = _liniiStreamRelay(self.stari) if citita else None
		self.arataDetalii()
		self.citesteInterfeteWeb()
		if self._panouDupaCitire is not None:
			generatie, in_curs = self._panouDupaCitire
			self._panouDupaCitire = None
			if generatie == HdsModuleAcces.generatie() and getattr(self, "execing", True):
				# A read already in flight at keypress may predate the restart.
				if in_curs and not self.alte and not any(st.pornite() for st in self.stari):
					self._panouDupaCitire = (generatie, False)
					self.reimprospateaza()
				else:
					self.albastru(verificat=True)

	def citesteInterfeteWeb(self):
		"""Configuration is read on a thread; no widget and no connection from that thread."""
		if self.rezultatWeb is not None:
			return
		rezultat = {}
		self.rezultatWeb = rezultat
		stari = self.stari

		def citeste():
			try:
				interfete = HdsModuleAcces.interfete_web(stari=stari)
			except Exception:
				interfete = []
			try:
				rezultat['fara'] = HdsModuleAcces.fara_panou_web(stari=stari, interfete=interfete)
			except Exception:
				rezultat['fara'] = []
			try:
				rezultat['dvbapi'] = HdsModuleAcces.fara_dvbapi(stari=stari)
			except Exception:
				rezultat['dvbapi'] = []
			try:
				from Components import HdsAccesLocal
				rezultat['recuperari'] = HdsAccesLocal.recuperari(HdsModuleAcces, _, stari)
			except Exception:
				rezultat['recuperari'] = []
			rezultat['gata'] = interfete
		try:
			fir = threading.Thread(target=citeste)
			fir.daemon = True
			fir.start()
			self.ceasWeb.start(150, False)
		except Exception:
			self.rezultatWeb = None

	def verificaInterfeteWeb(self):
		rezultat = self.rezultatWeb
		if rezultat is None or 'gata' not in rezultat:
			return
		self.ceasWeb.stop()
		self.interfeteWeb = rezultat['gata']
		self.faraPanou = (rezultat.get('dvbapi') or []) + (rezultat.get('fara') or [])
		self.rezultatWeb = None
		self.arataDetalii()
		for oferta in rezultat.get("recuperari", ()):
			if self.oferaRecuperare(oferta):
				break

	def oferaRecuperare(self, oferta):
		if self.session.current_dialog is not self or not self.execing or self.rezultatPanou is not None:
			return False
		if not hasattr(self, "recuperariIntrebate"):
			self.recuperariIntrebate = set()
		if oferta["semn"] in self.recuperariIntrebate:
			return False
		from Screens.MessageBox import MessageBox
		self.recuperariIntrebate.add(oferta["semn"])

		def raspuns(da):
			if da is True:
				self.pornestePanoul(dict(oferta, tip="recuperare"))
		self.session.openWithCallback(raspuns, MessageBox, oferta["text"], type=MessageBox.TYPE_YESNO, default=False)
		return True

	def stare(self, fel):
		for st in self.stari:
			if st.fel == fel:
				return st
		return None

	def felPrincipal(self):
		"""type of standard modules: first shown (HdsModuleAcces.feluri_de_aratat always puts it first)"""
		return self.stari[0].fel if self.stari else None

	def randCurent(self):
		c = self["lista"].getCurrent()
		return c[1] if c else None

	def feed(self, pachet):
		for x in self.dinFeed:
			if x["pachet"] == pachet:
				return x
		return None

	def alt(self, pid):
		for a in self.alte:
			if a["pids"][0] == pid:
				return a
		return None

	def memorieRand(self, cheie, pids):
		"""0.7.7: memory rows of the shown process of row `cheie` ((type, suffix) or (RAND_ALT, pid)) from the last read
		(citesteEcranul), without other reads when moving the cursor; read now only when the row is not in it."""
		citita = getattr(self, "citita", None)
		if citita and cheie in citita["memorie"]:
			return citita["memorie"][cheie]
		sistem = HdsModuleAcces.SistemAcces()
		pid = pid_de_aratat(sistem, pids)
		return HdsModuleAcces.memorie(sistem, pid) if pid is not None else []

	def nepornitRand(self, fel, sufix):
		"""0.7.7: why the row's module cannot start, from the last read (citesteEcranul), otherwise read now (_not_started)."""
		citita = getattr(self, "citita", None)
		if citita and (fel, sufix) in citita["nepornit"]:
			return citita["nepornit"][(fel, sufix)]
		return _nepornit(fel, sufix)

	def arataDetaliiSpeciale(self, rand):
		"""Details of rows RAND_ALT, RAND_CI and RAND_FEED; colored keys have no module command there."""
		fel, cheie = rand
		self["key_blue"].setText(_("Interfața web"))
		if fel == RAND_CICLU:
			self["key_red"].setText("")
			self["key_yellow"].setText("")
			self["key_green"].setText(_("Setări"))
			self.scrieDetalii(_("Apasă OK ca să alegi verificarea pentru 0B00 sau pentru alte sisteme de acces."), rand)
			return
		if fel == RAND_SERVERE:
			self["key_red"].setText("")
			self["key_yellow"].setText("")
			self["key_green"].setText(_("Starea serverelor"))
			self.scrieDetalii(_("Apasă OK sau INFO: %s") % _("Despre decriptare"), rand)
			return
		if fel == RAND_CHEI:
			self.arataDetaliiChei(rand)
			return
		if fel == RAND_PROPRIU:
			self["key_red"].setText("")
			self["key_yellow"].setText("")
			self["key_green"].setText(_("Adaugă"))
			MP = _propriu()
			self.scrieDetalii(_(MP.TEXT_DETALII) if MP is not None else "", rand)
			return
		randuri = []
		if fel == RAND_FEED:
			x = self.feed(cheie)
			if x is not None:
				from Components import HdsModulNepornit
				if x["descriere"]:
					randuri.append(_("Descriere: %s") % x["descriere"])
				randuri.append("%s  %s" % (x["nume"], x["versiune"]))
				randuri.append(HdsModulNepornit.randOkFeed(x))
			self["key_green"].setText("")
		elif fel == RAND_ALT:
			a = self.alt(cheie)
			if a is not None:
				randuri += detalii_alt(a)
				randuri += ["  " + r for r in randuri_proces(self.memorieRand((RAND_ALT, cheie), a["pids"]))]
				# web interface of the module started by another program (HdsModuleAcces.interfete_web: type '', pid = its row)
				for interfata in self.interfeteWeb:
					if not interfata.get('fel') and interfata.get('pid') == a["pids"][0]:
						randuri += randuri_interfata_web(interfata)
				randuri.append(_("Apasă OK sau INFO: %s") % _("Despre decriptare"))
				st = self.stari[0] if self.stari else None
				if st is not None and st.ecm:
					randuri.append("")
					randuri.append(_("Decriptarea de acum (%s):") % HdsModuleAcces.FISIER_ECM)
					randuri += ["  " + r for r in st.ecm]
			self["key_green"].setText("")
		else:
			randuri.append(_("Modulul CI din slot are ecranul lui: %s (meniul Acces condiționat).") % _("Common Interface"))
			randuri.append(_("Apasă OK pentru el."))
			self["key_green"].setText(_("Common Interface"))
		self["key_red"].setText("")
		self["key_yellow"].setText("")
		self.scrieDetalii("\n".join(randuri), rand)

	def arataDetalii(self):
		rand = self.randCurent()
		if rand is None:
			return
		fel, sufix = rand
		if fel in RANDURI_SPECIALE:
			self.arataDetaliiSpeciale(rand)
			return
		st = self.stare(fel)
		if st is None:
			return
		self["key_red"].setText(_("Oprește"))
		self["key_yellow"].setText(_("Repornește"))
		self["key_blue"].setText(_("Interfața web"))
		e = st.emulator(sufix) if sufix is not None else None
		randuri = [_(getattr(HdsModuleAcces, "TEXT_CCCAM",
			"NCam și OSCam pot citi CCcam.cfg din dosarul lor de configurare."))]
		if e is not None:
			if e.descriere:
				randuri.append(_("Descriere: %s") % e.descriere)
			citita = getattr(self, 'citita', None) or {}
			plugin = citita.get('pluginuri', {}).get((fel, sufix))
			if plugin:
				randuri.append(plugin)
			potrivire = citita.get('acces_local', {}).get((fel, sufix), '')
			if potrivire:
				randuri.append(potrivire)
			if e.pids:
				randuri.append(_("Rulează (PID %s).") % ", ".join(str(p) for p in e.pids))
				randuri += ["  " + r for r in randuri_proces(self.memorieRand((fel, sufix), e.pids))]
				randuri.append(_("Apasă OK pentru oprire, repornire sau informații."))
				randuri.append("INFO: " + _("Despre decriptare"))
				icam = _randIcam(True)
				if icam:
					randuri.append(icam)
				for interfata in self.interfeteWeb:
					if interfata['fel'] == fel and interfata['sufix'] == sufix:
						randuri += randuri_interfata_web(interfata)
				x = self.panouOprit(fel, sufix)
				if x is not None:
					randuri += randuri_panou_oprit(x)
					# Blue starts the web panel on this row (albastru), so the label says that
					self["key_blue"].setText(_("Enable DVB API") if x.get("tip") == "dvbapi" else _("Pornește panoul web"))
			else:
				randuri.append(_("Nu rulează."))
				# 0.7.7: why it cannot start and what can be done from a press (Components/HdsModulNepornit.py)
				d = self.nepornitRand(fel, sufix)
				if d:
					from Components import HdsModulNepornit
					randuri.append(HdsModulNepornit.text(d))
					randuri.append(HdsModulNepornit.randOk(sufix))
			if e.ales:
				randuri.append(_("Pornește la fiecare pornire a receptorului."))
			elif rand == self.randExtern:
				randuri.append(text_pornire_externa(self.extern))
			ales = e.ales or rand == self.randExtern
		else:
			if fel == self.extern.get("fel"):
				randuri.append(text_pornire_externa(self.extern))
			elif not st.emulatoare:
				randuri.append(_("Nu este instalat niciun modul de acces condiționat. După ce se instalează pachetul unui modul, acesta apare aici."))
				if st.fara_script:
					randuri.append(_("Programe fără script de pornire, care nu se pot porni de aici: %s") % ", ".join(st.fara_script))
			elif st.ales_emulator() is None:
				randuri.append(_("La pornirea receptorului nu pornește niciun modul."))
			# MDA: a module started by another program decrypts anyway (its row is lower in the list)
			if self.alte and st.fel == self.felPrincipal():
				randuri.append(_("Rulează totuși un modul pornit de alt program: %s (rândul lui e mai jos).")
					% ", ".join(a["nume"] for a in self.alte))
			ales = st.ales_emulator() is None
		if st.ecm:
			randuri.append("")
			randuri.append(_("Decriptarea de acum (%s):") % HdsModuleAcces.FISIER_ECM)
			randuri += ["  " + r for r in st.ecm]
		# 0.7.1: Stream Relay (Components/HdsStreamRelay.liniiStare, same rows as its settings screen and Conditional Access
		# web page): how many channels the list has, where to add from, if the relay responds and why not
		releu = getattr(self, "liniiReleu", None)   # 0.7.7: once per read, with modules read on the thread (app)
		if releu is None:
			releu = _liniiStreamRelay()
		if releu:
			randuri.append("")
			randuri += releu
		self.scrieDetalii("\n".join(randuri), rand)
		self["key_green"].setText(_("Pornește") if ales and e is not None else _("Alege"))

	def scrieDetalii(self, text, rand):
		"""ScrollLabel.setText moves text to the beginning: nothing to rewrite when the text is the same; at the same row,
		with different text (memory or ecm.info changed), the scrolled page is put back (ScrollLabel.pageDown stops
		itself at the last page)"""
		if text == self.textDetalii and rand == self.randDetalii:
			return
		if rand != self.randDetalii:
			self.paginaDetalii = 0
		self.textDetalii, self.randDetalii = text, rand
		w = self["detalii"]
		w.setText(text)
		self.paginaDetalii = _limitaPagina(w, self.paginaDetalii)
		for _i in range(self.paginaDetalii):
			w.pageDown()

	def sus(self):
		self["lista"].up()

	def jos(self):
		self["lista"].down()

	def paginaSus(self):
		self.paginaDetalii = max(0, self.paginaDetalii - 1)
		self["detalii"].pageUp()

	def paginaJos(self):
		self.paginaDetalii = _limitaPagina(self["detalii"], self.paginaDetalii + 1)
		self["detalii"].pageDown()

	# ------------------------------------------------ commands
	def pornesteOperatia(self, cerere, fel, sufix=None):
		if self.operatie is not None and not self.operatie.gata or HdsModuleAcces.in_curs() is not None:
			self["stare"].setText(_("Așteaptă să se termine comanda de acum."))
			return
		self.operatie = HdsModuleAcces.Operatie(cerere, fel=fel, sufix=sufix, la_pas=self.laPas, la_final=self.laFinal)
		self.operatie.porneste()

	def laPas(self, actiune, nume):
		self["stare"].setText(text_pas(actiune, nume))

	def laFinal(self, rezultat):
		self.operatie = None
		self["stare"].setText(text_rezultat(rezultat))
		self.reimprospateaza()

	def deschideCiclu(self):
		from Screens.Setup import Setup
		from Components.config import config
		dlg = self.session.open(Setup, "hds_acces_ordine")
		if dlg is not None:
			for item in dlg["config"].list:
				if len(item) > 1 and item[1] is config.misc.hds_acces_ciclu_0b00:
					dlg.moveToItem(item)
					break

	def ok(self):
		"""on a running module: short list with what can be done (without colored keys); otherwise like Green"""
		rand = self.randCurent()
		if rand is not None and rand[0] == RAND_CI:
			self.deschideCi()
			return
		if rand is not None and rand[0] == RAND_CHEI:
			self.aduChei()
			return
		if rand is not None and rand[0] == RAND_PROPRIU:
			self.cautaPropriu()
			return
		if rand is not None and rand[0] == RAND_CICLU:
			self.deschideCiclu()
			return
		if rand is not None and rand[0] == RAND_SERVERE:
			self.informatii()
			return
		if rand is not None and rand[0] == RAND_FEED:
			self.puneDinFeed()
			return
		if rand is not None and rand[0] == RAND_ALT:
			self.informatii()
			return
		st = self.stare(rand[0]) if rand is not None else None
		e = st.emulator(rand[1]) if st is not None and rand[1] is not None else None
		if e is not None and not e.pids and _nepornit(rand[0], e.sufix):
			# 0.7.7: module cannot start; first choice puts our package of the same module
			from Components import HdsModulNepornit
			alegeri = [(HdsModulNepornit.textOferta(e.sufix), "inlocuieste"), (_("Pornește") if e.ales else _("Alege"), "alege")]
			self.session.openWithCallback(self.dupaAlegere, _alegere(), title=_eticheta(rand[0], e.sufix, self.felPrincipal()),
				list=alegeri)
			return
		if e is None or not e.pids:
			self.verde()
			return
		alegeri = []
		if not e.ales and rand != self.randExtern:
			alegeri.append((_("Alege"), "alege"))
		alegeri += [(_("Oprește"), "opreste"), (_("Repornește"), "reporneste"), (_("Interfața web"), "interfata"),
			(_("Despre decriptare"), "informatii")]
		if e.sufix.lower().startswith(("ncam", "oscam")):
			alegeri.append((_("Adaugă o linie de pe telefon"), "linie"))
		self.session.openWithCallback(self.dupaAlegere, _alegere(), title=_eticheta(rand[0], e.sufix, self.felPrincipal()),
			list=alegeri)

	def dupaAlegere(self, alegere):
		if not alegere:
			return
		cerere = alegere[1]
		if cerere == "alege":
			self.verde()
		elif cerere == "opreste":
			self.rosu()
		elif cerere == "reporneste":
			self.galben()
		elif cerere == "interfata":
			self.albastru()
		elif cerere == "linie":
			from Screens.HdsWebTelefon import HdsWebTelefon
			self.session.open(HdsWebTelefon, "/conditional-access#linie")
		elif cerere == "informatii":
			self.informatii()
		elif cerere == "inlocuieste":
			self.inlocuieste()

	def inlocuieste(self):
		"""0.7.7: "Install <module> from HD feed Satelit" (Components/HdsModulNepornit.start): our package of the module from the current
		row, installed on a thread, then chosen and started; progress comes in laInlocuire."""
		rand = self.randCurent()
		if rand is None or rand[1] is None or rand[0] in RANDURI_SPECIALE:
			return
		from Components import HdsModulNepornit
		if (self.operatie is not None and not self.operatie.gata) or not HdsModulNepornit.porneste(rand[0], rand[1]):
			self["stare"].setText(_("Așteaptă să se termine comanda de acum."))

	def puneDinFeed(self):
		"""0.7.7: OK (or Green) on the row of a module from the feed that is not installed: its package, installed on a thread, then chosen and
		started (Components/HdsModulNepornit.start with the package); progress comes in laInlocuire."""
		rand = self.randCurent()
		x = self.feed(rand[1]) if rand is not None and rand[0] == RAND_FEED else None
		if x is None:
			return
		from Components import HdsModulNepornit
		if (self.operatie is not None and not self.operatie.gata) or 				not HdsModulNepornit.porneste(x["fel"], x["nume"], pachet=x["pachet"]):
			self["stare"].setText(_("Așteaptă să se termine comanda de acum."))

	def laInlocuire(self, text, ok, gata):
		self["stare"].setText(text)
		if gata:
			self.reimprospateaza()

	# ------------------------------------------------ public keys (Components/HdsCheiPublice.py)
	def adaugaRandChei(self, randuri, texte):
		"""row at the end of the list, with the date of the last fetch (from memory: no read on refresh)"""
		if getattr(self, "chei", None) is not None:
			randuri.append((RAND_CHEI, None))
			texte.append(self.chei.textRand())

	def arataDetaliiChei(self, rand):
		verde, galben = self.chei.tasteRand() if self.chei is not None else ("", "")
		self["key_red"].setText("")
		self["key_green"].setText(verde)
		self["key_yellow"].setText(galben)
		self.scrieDetalii("\n".join(self.chei.randuriDetalii()) if self.chei is not None else "", rand)

	def aduChei(self):
		"""OK or Green on the keys row: fetching on a thread; progress comes in laChei"""
		if self.chei is None or not self.chei.porneste():
			self["stare"].setText(_("Așteaptă să se termine comanda de acum."))

	def laChei(self, text, ok, gata):
		self["stare"].setText(text)
		if gata:
			self.reimprospateaza()

	def lasaChei(self):
		if self.chei is not None:
			self.chei.lasa(self.laChei)

	def schimbaSursaChei(self):
		"""Yellow on the keys row: keyboard with the place from where they are fetched now (title and text are given by HdsCheiPublice); empty
		= factory default"""
		if self.chei is None:
			return
		from .VirtualKeyBoard import VirtualKeyBoard
		titlu, text = self.chei.tastatura()
		self.session.openWithCallback(self.dupaTastaturaChei, VirtualKeyBoard, title=titlu, text=text)

	def dupaTastaturaChei(self, text):
		if text is None or self.chei is None:
			return
		_ok, mesaj = self.chei.dinTastatura(text)
		self["stare"].setText(mesaj)
		self.textDetalii = None
		self.arataDetalii()

	# ------------------------------------------------ the person's own program (Components/HdsModulPropriu.py)
	def _firPropriu(self):
		if getattr(self, "firPropriu", None) is None:
			self.firPropriu = HdsModuleAcces.CitirePeFir()
			self.onClose.append(self.firPropriu.opreste)
		return self.firPropriu

	def cautaPropriu(self):
		"""OK or Green on the last row: the program files are searched on a thread, then a list to choose from"""
		MP = _propriu()
		if MP is None:
			return
		fir = self._firPropriu()
		if fir.in_curs() or not fir.porneste(MP.candidati, self.dupaCautarePropriu):
			self["stare"].setText(_("Așteaptă să se termine comanda de acum."))
			return
		self["stare"].setText(_("Caut programul pe stick, pe disc și în /tmp..."))

	def dupaCautarePropriu(self, lista, eroare):
		if eroare is not None:
			print("[CamSetup] programul propriu: %r" % (eroare,))
		MP = _propriu()
		if not lista or MP is None:
			self["stare"].setText(_(MP.TEXT_NIMIC) if MP is not None else "")
			return
		self["stare"].setText("")
		alegeri = [("%s  (%d KB)" % (x["cale"], max(1, x["marime"] // 1024)), x["cale"]) for x in lista]
		self.session.openWithCallback(self.dupaAlegerePropriu, _alegere(), title=_(MP.TEXT_RAND), list=alegeri)

	def dupaAlegerePropriu(self, alegere):
		if not alegere:
			return
		cale = alegere[1]
		MP = _propriu()
		fir = self._firPropriu()
		if MP is None or fir.in_curs() or not fir.porneste(lambda: MP.adauga(cale), self.dupaAdaugarePropriu):
			self["stare"].setText(_("Așteaptă să se termine comanda de acum."))
			return
		self["stare"].setText(_("Adaug %s...") % cale)

	def dupaAdaugarePropriu(self, rez, eroare):
		MP = _propriu()
		if MP is None:
			return
		if eroare is not None or rez is None:
			self["stare"].setText(MP.textRezultat({"motiv": "script", "eroare": str(eroare)}))
			return
		self["stare"].setText(MP.textRezultat(rez))
		if rez.get("ok"):
			self.randDorit = (rez["fel"], rez["sufix"])
			HdsModuleAcces.uita_felurile()
			self.reimprospateaza()

	def deschideCi(self):
		"""Common Interface screen (Conditional Access menu, entry ci_setup from data/menu.xml)."""
		try:
			from .Ci import CiSelection
		except ImportError as e:
			print("[CamSetup] Common Interface: %s" % e)
			return
		self.session.open(CiSelection)

	def randSpecial(self, rand):
		"""True on RAND_ALT / RAND_CI / RAND_FEED: Green opens the CI screen or installs the module from the feed, Red and Yellow send
		no command."""
		if rand is None or rand[0] not in RANDURI_SPECIALE:
			return False
		if rand[0] == RAND_ALT:
			self["stare"].setText(_("L-a pornit alt program: se oprește și se repornește din programul acela."))
		return True

	def verde(self):
		rand = self.randCurent()
		if rand is None:
			return
		if self.randSpecial(rand):
			if rand[0] == RAND_CI:
				self.deschideCi()
			elif rand[0] == RAND_FEED:
				self.puneDinFeed()
			elif rand[0] == RAND_CHEI:
				self.aduChei()
			elif rand[0] == RAND_PROPRIU:
				self.cautaPropriu()
			elif rand[0] == RAND_CICLU:
				self.deschideCiclu()
			elif rand[0] == RAND_SERVERE:
				self.informatii()
			return
		fel, sufix = rand
		st = self.stare(fel)
		if rand == self.randExtern:
			self.pornesteOperatia("porneste", fel, sufix)
			return
		ales = st.ales_emulator() if st is not None else None
		if sufix is not None and ales is not None and ales.sufix == sufix:
			self.pornesteOperatia("porneste", fel, sufix)
		else:
			self.pornesteOperatia("alege", fel, sufix if sufix is not None else HdsModuleAcces.SUFIX_GOL)

	def rosu(self):
		rand = self.randCurent()
		if rand is not None and not self.randSpecial(rand):
			self.pornesteOperatia("opreste", rand[0])

	def galben(self):
		rand = self.randCurent()
		if rand is not None and rand[0] == RAND_CHEI:
			self.schimbaSursaChei()
			return
		if rand is not None and not self.randSpecial(rand):
			self.pornesteOperatia("reporneste", rand[0])

	def panouOprit(self, fel, sufix):
		"""0.8.0 OSC0: the element from fara_panou_web of the module (type, suffix), or None."""
		for x in self.faraPanou:
			if x.get("fel") == fel and x.get("sufix") == sufix:
				return x
		return None

	def pornestePanoul(self, x):
		"""0.8.0 OSC0: [webif] added in configuration on a thread (HdsModuleAcces.porneste_panou_web), then module restarted
		(verificaPanoul)."""
		if self.rezultatPanou is not None:
			return
		rezultat = {"x": x}
		self.rezultatPanou = rezultat

		def scrie():
			try:
				if x.get("tip") == "recuperare":
					from Components import HdsAccesLocal
					rezultat["ok"] = HdsAccesLocal.recupereaza(HdsModuleAcces, x)
					return
				rezultat["ok"] = (HdsModuleAcces.completeaza_dvbapi(x["cale"]) if x.get("tip") == "dvbapi" else
					HdsModuleAcces.porneste_panou_web(x["cale"]))
			except Exception:
				rezultat["ok"] = False
		try:
			fir = threading.Thread(target=scrie)
			fir.daemon = True
			fir.start()
			self.ceasPanou.start(150, False)
		except Exception:
			self.rezultatPanou = None

	def verificaPanoul(self):
		rezultat = self.rezultatPanou
		if rezultat is None or "ok" not in rezultat:
			return
		self.ceasPanou.stop()
		self.rezultatPanou = None
		x = rezultat["x"]
		if x.get("tip") == "recuperare":
			from Components import HdsAccesLocal
			self["stare"].setText(HdsAccesLocal.rezultat_recuperare(rezultat["ok"], _))
			return
		if x.get("tip") == "dvbapi":
			if not rezultat["ok"]:
				self["stare"].setText(_("DVB API could not be enabled in %s.") % x["cale"])
				return
			self.faraPanou = [y for y in self.faraPanou if y is not x]
			if (self.operatie is not None and not self.operatie.gata) or HdsModuleAcces.in_curs() is not None:
				self["stare"].setText(_("DVB API enabled. Restart the module to read the settings."))
			else:
				self.pornesteOperatia("reporneste", x["fel"], x["sufix"])
			return
		if not rezultat["ok"]:
			self["stare"].setText(_("Panoul web nu a putut fi pornit în %s.") % x["cale"])
			return
		self.faraPanou = [y for y in self.faraPanou if y is not x]
		# OSP0412A: the port put in the file (porneste_panou_web returns it; not the one held by OpenWebif)
		ok = rezultat["ok"]
		port = ok if type(ok) is int else (x.get("port") or HdsModuleAcces.PANOU_PORT)
		if (self.operatie is not None and not self.operatie.gata) or HdsModuleAcces.in_curs() is not None:
			# another command is in progress: configuration has the panel, module reads it at restart
			self["stare"].setText(_("Panoul web e pornit pe portul %d. Apasă Repornește ca modulul să-l citească.") % port)
			return
		self.pornesteOperatia("reporneste", x["fel"], x["sufix"])
		self["stare"].setText(_("Panoul web e pornit pe portul %d; modulul repornește.") % port)

	def albastru(self, verificat=False):
		"""Open the running module's panel. Only a direct keypress can enable a disabled panel."""
		if not verificat:
			if getattr(self, "_panouDupaCitire", None) is not None:
				return
			rand = self.randCurent()
			x = self.panouOprit(rand[0], rand[1]) if rand is not None else None
			if x is not None:
				self.pornestePanoul(x)
				return
		if not any(st.pornite() for st in self.stari) and not self.alte:
			# The five-second display snapshot can still be empty after a restart.
			if not verificat:
				self._panouDupaCitire = (HdsModuleAcces.generatie(), self.cititor.in_curs())
				self.reimprospateaza()
				return
			self["stare"].setText(_("Niciun modul nu rulează."))
			return
		try:
			# imported only at press, like the whole browser (nothing from it loads with the screen)
			from Plugins.Extensions.HdsNavigator.plugin import deschideInterfataCam
		except ImportError as e:
			print("[CamSetup] navigatorul: %s" % e)
			self["stare"].setText(_("Interfața web nu a pornit."))
			return
		self["stare"].setText("")
		deschideInterfataCam(self.session)

	def informatii(self):
		"""INFO (and "About decryption" from the list at OK): Screens/CamInfo.py with the chosen module, if running, otherwise with
		the first started"""
		rand = self.randCurent()
		from .CamInfo import CamInfo
		# MDA: on the row of a module started by another program (or when only it is running), with its process
		a = self.alt(rand[1]) if rand is not None and rand[0] == RAND_ALT else None
		if rand is not None and rand[0] in RANDURI_SPECIALE:
			rand = None
		st = self.stare(rand[0]) if rand is not None else (self.stari[0] if self.stari else None)
		pornite = st.pornite() if st is not None else []
		e = st.emulator(rand[1]) if st is not None and rand is not None and rand[1] is not None else None
		if e is None or not e.pids:
			e = pornite[0] if pornite else None
		if a is None and e is None and self.alte:
			a = self.alte[0]
		if a is not None:
			self.session.open(CamInfo, a["nume"], pid_de_aratat(HdsModuleAcces.SistemAcces(), a["pids"]))
		elif e is not None:
			self.session.open(CamInfo, e.sufix, pid_de_aratat(HdsModuleAcces.SistemAcces(), e.pids))
		else:
			self.session.open(CamInfo)
