# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# CamInfo.py: "Decryption information" screen (Conditional Access menu; and blue button in "Conditional Access
# Modules", Screens/CamSetup.py).
#
# Shows the running module (script name <type>.<x>, of a module or card server), the working process (the one holding the
# decryption socket, CamSetup.pid_de_aratat), its memory and threads from /proc/<pid>/status, stated
# simply (CamSetup.randuri_proces), and what the module wrote in /tmp/ecm.info about the current channel; without any module running, ecm.info is not
# shown (a file left over from a stopped module says nothing about the current channel). Opened from the menu, without
# arguments, it finds the running module itself (Components/HdsModuleAcces), on opening and every read. Reads are small
# files, once every 3 s, on thread enigma2; page scrolled with arrows remains at each read. Keys are all
# handled (WizardActions + ColorActions), so the log does not write "unknown action". 0.7.7 (MGR/PLAN-078
# point 3): under what it currently decrypts, readers and module clients (status, channel, response time) and the last
# lines of its log, from the module's web interface, on the receiver, without password on the home network
# (Components/HdsJurnalModul.py); the screen also opens from OK > About decryption on the running module, so everything the module
# page shows is seen on the TV at a glance, without a browser. The interface port is found once, on a thread
# (HdsJurnalModul.interfata_pentru); the interface is read also on a thread, one request at a time, at each read; after the
# interface requested a password and the one in the module settings does not work, it is not tried again until the screen is
# reopened. The same lines are on the Conditional Access web page (HdsWebControl/acces_conditionat_web.py).
import io
import threading
import time

from enigma import eTimer

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText

FISIER_ECM = "/tmp/ecm.info"
ECM_MAXIM = 4096           # bytes read from FISIER_ECM
CITIRE = 3000              # ms between two reads


def emulatorulPornit(sistem=None):
	"""0.7.7: (name, pid) of the running module (standard modules, then card servers; in each, first the chosen one; the
	process is the one that works, CamSetup.pid_de_aratat), or (None, None). Without widgets and without enigma, so good
	to run on a thread; each path is read only once (HdsModuleAcces.SistemCuMemorie)."""
	from Components import HdsModuleAcces
	from .CamSetup import pid_de_aratat
	sistem = HdsModuleAcces.SistemCuMemorie(sistem or HdsModuleAcces.SistemAcces())
	for st in HdsModuleAcces.feluri_de_aratat(sistem, pregateste=False):
		pornite = st.pornite()
		ales = st.ales_emulator()
		if ales is not None and ales.pids:
			pornite = [ales] + [e for e in pornite if e is not ales]
		if pornite:
			return pornite[0].sufix, pid_de_aratat(sistem, pornite[0].pids)
	return None, None


class CamInfo(Screen):
	skin = """
	<screen position="center,center" size="960,600" title="Informații despre decriptare">
		<widget name="text" position="40,30" size="880,480" font="Regular;22" />
		<widget source="key_red" render="Label" position="40,540" size="200,35" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget source="key_green" render="Label" position="260,540" size="200,35" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
		<widget source="key_yellow" render="Label" position="480,540" size="200,35" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#a08000" transparent="0" />
		<widget source="key_blue" render="Label" position="700,540" size="220,35" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#174988" transparent="0" />
	</screen>
	"""

	def __init__(self, session, daemon_name=None, pid=None):
		Screen.__init__(self, session)
		# without name (opened from menu): running module is found at opening and at each read
		self.automat = daemon_name is None
		self.daemon_name = daemon_name
		self.daemon_pid = pid
		self.cititor = None        # 0.7.7: reading the running module on a thread (HdsModuleAcces.CitirePeFir)
		self.citit = not self.automat
		self.aratat = False
		if self.automat:
			self.aflaEmulatorul()
		try:
			from Components import HdsJurnalModul
			self.servere = HdsJurnalModul.servere_direct()
		except (ImportError, AttributeError):
			self.servere = False

		self["text"] = ScrollLabel("")
		self["key_red"] = StaticText(_("Închide"))
		self["key_green"] = StaticText(_("Actualizează"))
		self["key_yellow"] = StaticText(_("Repornește"))
		self["key_blue"] = StaticText("")
		self.titluFila()

		self["actions"] = ActionMap(["WizardActions", "ColorActions"],
		{
			"ok": self.close,
			"back": self.close,
			"red": self.close,
			"green": self.refresh,
			"yellow": self.repornesteModulul,
			"blue": self.schimbaFila,
			"up": self.paginaSus,
			"down": self.paginaJos,
			"left": self.paginaSus,
			"right": self.paginaJos,
		}, -1)

		self.pagina = 0            # how many pages have been scrolled, reset after each read (setText moves text up)
		# 0.7.7: web interface of the shown module (HdsJurnalModul): key (name, pid), interface found, last result
		self.web = {"cheie": None, "cautata": False, "interfata": None, "rezultat": None, "oprit": False}
		self.lucruWeb = None       # reading from thread, in progress
		self.ceasWeb = eTimer()
		self.ceasWeb.callback.append(self.verificaWeb)

		self.timer = eTimer()
		self.timer.callback.append(self.refresh)
		self.onShown.append(self.startTimer)
		self.onClose.append(self.stopTimer)

	def titluFila(self):
		if self.servere:
			self.setTitle(_("Servere"))
			self["key_blue"].setText(_("Detalii"))
		else:
			self.setTitle(_("Informații despre decriptare"))
			self["key_blue"].setText(_("Servere"))

	def schimbaFila(self):
		self.servere = not self.servere
		self.pagina = 0
		self.titluFila()
		self.scrie()

	def randuriServere(self):
		if self.daemon_name is None:
			return self.randuriProces()
		if self.web["cheie"] != (self.daemon_name, self.daemon_pid) or not self.web["cautata"]:
			return [_("citesc lista...")]
		from Components import HdsJurnalModul
		return HdsJurnalModul.randuri_servere(self.web["rezultat"], _)

	def repornesteModulul(self):
		from Components.HdsRepornireModul import deschide
		deschide(self)

	def paginaSus(self):
		self.pagina = max(0, self.pagina - 1)
		self["text"].pageUp()

	def paginaJos(self):
		self.pagina = self._limita(self.pagina + 1)
		self["text"].pageDown()

	def _limita(self, pagina):
		"""at most the last page of text (ScrollLabel.pages: None = a single page)"""
		w = self["text"]
		if not hasattr(w, "pages"):
			return pagina
		return max(0, min(pagina, (w.pages or 1) - 1))

	def startTimer(self):
		self.aratat = True
		self.refresh()
		self.timer.start(CITIRE)

	def stopTimer(self):
		self.timer.stop()
		self.ceasWeb.stop()
		self.lucruWeb = None
		if self.cititor is not None:
			self.cititor.opreste()

	def aflaEmulatorul(self):
		"""name and process of the running module (emulatorulPornit). None running: name and process None. 0.7.7: on the receiver,
		reading runs on a thread (in the minutes after interface boot, while another Python thread calculates, reading on
		thread enigma2 held it 2,6-10 s every 3 s), and the result comes in laEmulator; True when found on the spot (test
		system), False when reading runs on thread."""
		try:
			from Components import HdsModuleAcces
			sistem = HdsModuleAcces.SistemAcces()
			HdsModuleAcces.pregateste_la_schimbare(sistem)   # on thread enigma2 (emulatorulPornit does not prepare)
			if HdsModuleAcces.citire_pe_fir(sistem):
				if self.cititor is None:
					self.cititor = HdsModuleAcces.CitirePeFir()
				if not self.cititor.in_curs():
					self.cititor.porneste(lambda: emulatorulPornit(sistem), self.laEmulator)
				return False
			nume, pid = emulatorulPornit(sistem)
		except Exception as e:
			print("[CamInfo] modulul pornit nu s-a putut afla: %s" % e)
			nume, pid = None, None
		self.daemon_name, self.daemon_pid = nume, pid
		self.citit = True
		return True

	def laEmulator(self, rezultat, eroare):
		"""0.7.7: result of reading from thread (aflaEmulatorul), on thread enigma2"""
		if eroare is not None:
			print("[CamInfo] modulul pornit nu s-a putut afla: %r" % (eroare,))
		self.daemon_name, self.daemon_pid = rezultat if rezultat is not None else (None, None)
		self.citit = True
		if self.aratat:
			self.citesteWeb()
			self.scrie()

	def randuriProces(self):
		lines = []
		if self.daemon_name is None:
			# 0.7.7: until the first read from thread (aflaEmulatorul) comes, it is not yet known
			lines.append(_("Niciun modul nu rulează.") if self.citit else _("citesc lista..."))
			return lines
		lines.append(_("Modulul: %s") % self.daemon_name)
		if self.daemon_pid:
			lines.append(_("Numărul procesului (PID): %s") % self.daemon_pid)
			try:
				with io.open("/proc/%d/status" % int(self.daemon_pid), "r", encoding="utf-8", errors="replace") as f:
					stare = f.read(4096).splitlines()
			except (IOError, OSError, ValueError):
				lines.append("  " + _("Procesul s-a oprit."))
			else:
				from .CamSetup import randuri_proces
				lines += ["  " + r for r in randuri_proces(stare)]
		return lines

	def randuriEcm(self):
		lines = [_("Ce decriptează acum (din %s):") % FISIER_ECM]
		try:
			with io.open(FISIER_ECM, "r", encoding="utf-8", errors="replace") as f:
				content = f.read(ECM_MAXIM).strip()
		except (IOError, OSError) as e:
			if getattr(e, "errno", None) == 2:
				lines.append("  " + _("Canalul de acum nu este criptat sau nu se decriptează."))
			else:
				lines.append("  " + _("Datele nu s-au putut citi: %s") % (getattr(e, "strerror", None) or e))
			return lines
		if content:
			for l in content.splitlines():
				lines.append("  " + l.strip())
		else:
			lines.append("  " + _("Modulul nu a scris încă nimic despre canalul de acum."))
		return lines

	def citesteWeb(self):
		"""0.7.7: on a thread, the web interface port of the shown module (once per module) and its status from the interface
		(Components/HdsJurnalModul.read); only one read at a time. The result is taken by verificaWeb, on thread enigma2."""
		w = self.web
		if self.lucruWeb is not None or self.daemon_name is None:
			return
		cheie = (self.daemon_name, self.daemon_pid)
		if cheie != w["cheie"]:
			w.update(cheie=cheie, cautata=False, interfata=None, rezultat=None, oprit=False, dvbapi=[])
		numai_local = w["oprit"]
		if numai_local and "cititoare_locale" not in (w["rezultat"] or {}):
			return
		if w["cautata"] and not w["interfata"]:
			return
		lucru = {"cheie": cheie, "cautata": w["cautata"], "interfata": w["interfata"], "rezultat": None, "gata": False}

		def citeste():
			try:
				from Components import HdsModuleAcces
				lucru["dvbapi"] = w.get("dvbapi", []) if numai_local else [x["mesaj"] for x in HdsModuleAcces.fara_dvbapi()
					if x["sufix"] == cheie[0]]
				from Components import HdsJurnalModul
				if not lucru["cautata"]:
					i = HdsJurnalModul.interfata_pentru(cheie[0], cheie[1])
					if cheie[0].lower().startswith("oscam_"):
						i = HdsJurnalModul.sursa_adaptor(i, cheie[0], cheie[1], HdsModuleAcces)
					lucru["interfata"] = i
				i = lucru["interfata"]
				if i and i.get("adaptor"):
					lucru["rezultat"] = HdsJurnalModul.citeste_adaptor(i, cheie[0])
				elif numai_local:
					lucru["rezultat"] = {"ok": False, "eroare": HdsJurnalModul.PAROLA}
				elif i:
					lucru["rezultat"] = HdsJurnalModul.citeste(i["port"], i.get("protocol") or "http", cheie[0])
				rez = lucru["rezultat"]
				if rez and rez.get("eroare") == "parola" and hasattr(HdsJurnalModul, "completeaza_401"):
					HdsJurnalModul.completeaza_401(rez, *cheie)
			except Exception as e:
				print("[CamInfo] interfata web a modulului: %s" % e.__class__.__name__)
			lucru["gata"] = True
		try:
			fir = threading.Thread(target=citeste)
			fir.daemon = True
			fir.start()
		except Exception:
			return
		self.lucruWeb = lucru
		self.ceasWeb.start(200, False)

	def verificaWeb(self):
		lucru = self.lucruWeb
		if lucru is None:
			self.ceasWeb.stop()
			return
		if not lucru["gata"]:
			return
		self.ceasWeb.stop()
		self.lucruWeb = None
		w = self.web
		if lucru["cheie"] != w["cheie"]:
			return
		rez = lucru["rezultat"]
		w["dvbapi"] = lucru.get("dvbapi", [])
		w.update(cautata=True, interfata=lucru["interfata"], rezultat=rez)
		if rez and rez.get("eroare") == "parola":
			w["oprit"] = True    # No more HTTP attempts until the screen is reopened.
		self.scrie()

	def randuriWeb(self):
		"""0.7.7: readers, clients, and module log (HdsJurnalModul.randuri_text), [] until the first read"""
		rez = self.web["rezultat"]
		if not rez or self.web["cheie"] != (self.daemon_name, self.daemon_pid):
			return []
		try:
			from Components import HdsJurnalModul
			return HdsJurnalModul.randuri_text(rez, _)
		except Exception:
			return []

	def refresh(self):
		if self.automat and not self.aflaEmulatorul():
			self.scrie()   # what was read last time; the new read comes in laEmulator
			return
		self.citesteWeb()
		self.scrie()

	def scrie(self):
		lines = self.randuriServere() if self.servere else self.randuriProces()
		if not self.servere and self.daemon_name is not None:
			lines += self.web.get("dvbapi", [])
			lines.append("")
			lines += self.randuriEcm()
			web = self.randuriWeb()
			if web:
				# Keep the translated network summary above potentially long process
				# and channel details. Individual reader rows start with two spaces.
				if self.web["rezultat"].get("retea"):
					first = next((i for i, row in enumerate(web) if row.startswith("  ")), len(web))
					lines[1:1] = web[:first]
					web = [_("Cititoarele:")] + web[first:]
				lines.append("")
				lines += web
		lines.append("")
		lines.append(_("Citit la: %s") % time.strftime("%H:%M:%S", time.localtime()))
		w = self["text"]
		w.setText("\n".join(lines))
		self.pagina = self._limita(self.pagina)
		for _i in range(self.pagina):
			w.pageDown()
