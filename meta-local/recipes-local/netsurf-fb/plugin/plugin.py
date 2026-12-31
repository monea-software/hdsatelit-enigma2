# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsNavigatorMic: navigatorul web mic (NetSurf pe framebuffer, /usr/bin/netsurf-fb din pachetul netsurf-fb) pentru
# receptoarele fara navigatorul mare (WPE WebKit): GI S8120 (sh4), Vu+ Solo / Solo2 / Duo2 / Solo SE / Zero, DM800SE,
# ZGEMMA H8 fara stick si orice alt receptor fara WebKit. NSF0512A, 05.12.2026 (Eduard 05.12 13:23: „sa mearga din
# receptoarele lor”, fara server). Cardul „Navigator web mic” din meniul Aplicatii il porneste (porneste(session)); in
# interfata web, /tv-apps porneste acelasi card pe televizor.
#
# Predarea ecranului (ca navigatorul mare in modul aplicatie, Plugins/Extensions/HdsNavigator/lansator.py MOD_APLICATIE):
#   1. netsurf-fb porneste ascuns (HDS_NSF_ASCUNS=1): deseneaza numai in memorie; pe ecran sta fereastra mica
#      „Se porneste navigatorul...”;
#   2. la primul desen (randul „HDS-NSF DESEN” pe iesirea lui) enigma2 pune lacatul pe fb0 (fbClass.lock: enigma2 nu
#      mai deseneaza), stratul grafic trece pe tot ecranul cand omul are margini puse, iar navigatorul primeste „arata”;
#   3. toate tastele ajunse la enigma2 se prind cu o legatura pe toate tastele, cu prioritatea cea mai mare, si pleaca
#      spre navigator pe intrarea standard („tasta <cod> <1|0|2>”); VOL+/VOL-/MUTE raman la enigma2. Merg la fel
#      telecomanda receptorului (si cea de pe sh4, prin lircd), telecomanda din interfata web si o tastatura USB;
#   4. EXIT inchide; la iesirea procesului lacatul se ridica, marginile omului se pun la loc si enigma2 redeseneaza.
#      Canalul merge mai departe sub navigator tot timpul (numai stratul grafic e al navigatorului).
# Tastele in navigator (le traduce suprafata „linux” din netsurf-fb, hds-suprafata.c): sagetile muta sageata (tinute,
# merg tot mai repede; jos la margine deruleaza), OK = clic, P+/P- = o pagina, ROSU / Inapoi = pagina de dinainte (pe
# prima pagina inchide), VERDE / TEXT = adresa (sau cuvinte de cautat) cu tastatura de pe ecran, GALBEN = reincarca,
# ALBASTRU = pagina de start, >> / << = mareste / micsoreaza, cifrele si tastatura USB scriu in campuri.
# Memoria: cu mai putin de MEMORIE_FARA_IMAGINI_KB disponibili (MemAvailable + swap) navigatorul porneste fara imagini.
# Masurat de NSF0512A pe SF8008 (VmHWM, JavaScript oprit, fara miniaturile istoricului): cu imagini 21-43 MB pe cele patru
# pagini de proba (site-ul nostru 30,5, hotnews 42,9), fara imagini 25-31 MB (site 24,9, hotnews 30,5); deci imaginile
# costa ~6-12 MB, iar sub ~48 MB liberi o pagina grea cu imagini nu mai are loc langa enigma2. Pe S8120 (~62 MiB liberi)
# imaginile raman pornite.
#
# Partile fara enigma2 (argumente, harta tastelor, panza) sunt functii simple, ca probele de pe PC sa le cheme direct
# (receptor/imagine-hdsatelit/teste/test_nsf0512a_navigator_mic.py).

import os

PROGRAM = "/usr/bin/netsurf-fb"
ENV = "/usr/bin/env"
DOSAR_PROFIL = "/home/root/.netsurf"
PRIORITATE_TASTE = -0x7FFFFFFF           # aceeasi cu navigatorul mare: inaintea oricarui ecran
TASTE_ENIGMA2 = frozenset((113, 114, 115))   # MUTE, VOL-, VOL+
KEY_EXIT = 174
# steagul enigma2 al tastei -> valoarea trimisa navigatorului (0 apasata, 1 eliberata, 2 repetata; 3 = lunga, nu pleaca)
VALOARE_TASTA = {0: 1, 1: 0, 2: 2}
TERMEN_PORNIRE_S = 45
OPRIRE_MS = 2500
MEMORIE_FARA_IMAGINI_KB = 48 * 1024


def N_(text):
	return text


TITLU = N_("Navigator web mic")
DESCRIERE = N_("Pagini web simple, direct pe receptor: săgețile mută săgeata, OK deschide, VERDE scrii adresa, EXIT ieși.")
# textul din Extensii si din lista pluginurilor (acelasi cu Components/HdsPachete.OWN_PACKAGE_TEXTS; Eduard 05.12 22:09)
TEXT_EXTENSII = N_("Bun pentru pagini simple, știri, forumuri și site-ul nostru: pornește repede și folosește cam 30 MB. YouTube și Netflix merg în navigatorul mare sau în aplicațiile lor.")


def _(text):
	try:
		import builtins
		f = getattr(builtins, "_", None)
		if f is not None and f is not _:
			return f(text)
	except Exception:
		pass
	return text


def panza(latime, inaltime):
	"""Marimea paginii desenate de navigator pentru stratul grafic al receptorului: pe 1920x1080 (receptoarele HD si 4K)
	pagina ramane 1280x720 si suprafata o mareste de 1,5 ori la copiere (textele ca pe un televizor, de 2,25 ori mai
	putine puncte de desenat pe un procesor slab); pe 1280x720 si mai mic, cat stratul."""
	try:
		latime, inaltime = int(latime), int(inaltime)
	except (TypeError, ValueError):
		return 1280, 720
	if latime <= 0 or inaltime <= 0:
		return 1280, 720
	if latime > 1280:
		return latime * 2 // 3, inaltime * 2 // 3
	return latime, inaltime


def limbaAccept(limba):
	"""Limba interfetei (ro_RO, de_DE, ...) -> antetul Accept-Language al navigatorului: limba, apoi engleza."""
	l = (limba or "").split("_")[0].strip().lower()
	if not l.isalpha() or len(l) > 3:
		return "en"
	return l if l == "en" else l + ", en"


def memorieDisponibilaKb(cale="/proc/meminfo"):
	"""MemAvailable + SwapFree, in kB; None cand nu se poate citi."""
	v = {}
	try:
		with open(cale) as f:
			for rand in f:
				p = rand.split()
				if len(p) >= 2 and p[0] in ("MemAvailable:", "SwapFree:"):
					v[p[0]] = int(p[1])
	except (IOError, OSError, ValueError):
		return None
	if "MemAvailable:" not in v:
		return None
	return v["MemAvailable:"] + v.get("SwapFree:", 0)


def argumente(latime, inaltime, limba, memorie_kb=None, adresa=None, profil=DOSAR_PROFIL):
	"""Linia de comanda intreaga (programul, argv[0], restul), fara interpretor de comenzi. Optiunile NetSurf
	(--nume=valoare) trebuie sa fie primele: nsoption_commandline se opreste la primul argument fara --."""
	w, h = panza(latime, inaltime)
	a = [ENV, "env", "HDS_NSF_ASCUNS=1", "HOME=" + os.path.dirname(profil), PROGRAM,
		"--accept_language=" + limbaAccept(limba)]
	if memorie_kb is not None and memorie_kb < MEMORIE_FARA_IMAGINI_KB:
		a += ["--foreground_images=0", "--background_images=0"]
	a += ["-f", "linux", "-w", str(w), "-h", str(h)]
	if adresa:
		a.append(adresa)
	return a


def randTasta(cod, steag):
	"""(consumata, rand): ce face legatura pe toate tastele cu o tasta ajunsa la enigma2 cat navigatorul e pe ecran.
	consumata False = tasta merge mai departe la enigma2 (volumul); rand = ce se trimite navigatorului sau None."""
	if cod in TASTE_ENIGMA2:
		return False, None
	valoare = VALOARE_TASTA.get(steag)
	if valoare is None:
		return True, None
	return True, "tasta %d %d" % (cod, valoare)


class NavigatorMic(object):
	"""Procesul si lacatele; ecranul (HdsNavigatorMicEcran) ii da sesiunea si afla cand s-a terminat."""

	def __init__(self, la_sfarsit, mediu=None):
		self.la_sfarsit = la_sfarsit
		self.m = mediu or Mediu()
		self.c = None
		self.aratat = False
		self.taste_legate = False
		self.fb_blocat = False
		self.osd_plin = False
		self.tampon = ""
		self.oprit_de_noi = False
		self.motiv = None
		self.ceas_pornire = self.m.ceas(self._prea_tarziu)
		self.ceas_oprire = self.m.ceas(self._omoara)

	def porneste(self, adresa=None):
		if not self.m.exista(PROGRAM):
			self.motiv = "lipsa"
			return False
		self.m.cedeaza_navigatorul_mare()
		try:
			os.makedirs(DOSAR_PROFIL, exist_ok=True)
		except OSError:
			pass
		latime, inaltime = self.m.marime_ecran()
		argv = argumente(latime, inaltime, self.m.limba(), self.m.memorie_kb(), adresa)
		c = self.m.container()
		c.stdoutAvail.append(self._date)
		c.appClosed.append(self._inchis)
		self.c = c
		if c.execute(argv[0], *argv) != 0:
			self.c = None
			self.motiv = "pornire"
			return False
		self._legaTaste(True)
		self.ceas_pornire.start(TERMEN_PORNIRE_S * 1000, True)
		return True

	def opreste(self):
		"""EXIT pe ecranul de pornire sau inchiderea ecranului: „iesire”, apoi semnalul daca nu iese."""
		if self.c is None:
			return
		self.oprit_de_noi = True
		self._scrie("iesire")
		self.ceas_oprire.start(OPRIRE_MS, True)

	def _omoara(self):
		if self.c is not None:
			try:
				self.c.kill()
			except Exception:
				pass

	def _prea_tarziu(self):
		if not self.aratat and self.c is not None:
			self.motiv = "termen"
			self.oprit_de_noi = True
			self._omoara()

	def _scrie(self, rand):
		if self.c is not None:
			try:
				self.c.write(rand + "\n")
			except Exception:
				pass

	def _date(self, date):
		if isinstance(date, bytes):
			date = date.decode("utf-8", "replace")
		self.tampon += date
		while "\n" in self.tampon:
			rand, self.tampon = self.tampon.split("\n", 1)
			self._rand(rand.strip())

	def _rand(self, rand):
		if rand == "HDS-NSF DESEN" and not self.aratat:
			self.ceas_pornire.stop()
			if not self.fb_blocat and self.m.blocheaza_fb(True):
				self.fb_blocat = True
			self.osd_plin = self.m.osd_pe_tot_ecranul(True)
			self.aratat = True
			self._scrie("arata")
			self.la_sfarsit(None, aratat=True)

	def _inchis(self, cod):
		self.ceas_pornire.stop()
		self.ceas_oprire.stop()
		self._legaTaste(False)
		self.c = None
		if self.osd_plin:
			self.m.osd_pe_tot_ecranul(False)
			self.osd_plin = False
		if self.fb_blocat:
			self.m.blocheaza_fb(False)
			self.fb_blocat = False
		if self.motiv is None and not self.oprit_de_noi and cod not in (0, None):
			self.motiv = "cazut"
		self.la_sfarsit(self.motiv)

	def _legaTaste(self, da):
		if da == self.taste_legate:
			return
		try:
			h = self.m.harta_taste()
			if da:
				h.bindAction("", PRIORITATE_TASTE, self._tasta)
			else:
				h.unbindAction("", self._tasta)
			self.taste_legate = da
		except Exception as e:
			print("[HdsNavigatorMic] legarea tastelor: %s" % e)

	def _tasta(self, cod, steag):
		if not self.aratat:
			# fereastra de pornire: EXIT renunta, restul tastelor nu ajung nicaieri
			if cod == KEY_EXIT and steag == 0:
				self.opreste()
			return 0 if cod in TASTE_ENIGMA2 else 1
		if cod == KEY_EXIT and steag == 3:
			self.oprit_de_noi = True      # EXIT tinut lung: siguranta cand navigatorul nu mai raspunde
			self._omoara()
			return 1
		consumata, rand = randTasta(cod, steag)
		if rand is not None:
			self._scrie(rand)
		return 1 if consumata else 0


class Mediu(object):
	"""Legatura cu enigma2 (la probele de pe PC se inlocuieste)."""

	def exista(self, cale):
		return os.access(cale, os.X_OK)

	def container(self):
		from enigma import eConsoleAppContainer
		return eConsoleAppContainer()

	def ceas(self, functie):
		from enigma import eTimer
		t = eTimer()
		t.callback.append(functie)
		return t

	def harta_taste(self):
		from enigma import eActionMap
		return eActionMap.getInstance()

	def marime_ecran(self):
		try:
			from enigma import getDesktop
			s = getDesktop(0).size()
			return s.width(), s.height()
		except Exception:
			return 1280, 720

	def limba(self):
		try:
			from Components.Language import language
			return language.getLanguage()
		except Exception:
			return "en_EN"

	def memorie_kb(self):
		return memorieDisponibilaKb()

	def blocheaza_fb(self, da):
		try:
			from enigma import fbClass
			fb = fbClass.getInstance()
		except Exception:
			fb = None
		if fb is None:
			return False
		if da:
			fb.lock()
		else:
			fb.unlock()
		return True

	def _mediu_mare(self):
		try:
			from Plugins.Extensions.HdsNavigator.lansator import Mediu as MediuMare
			return MediuMare()
		except Exception:
			return None

	def osd_pe_tot_ecranul(self, da):
		"""Marginile ecranului puse de om micsoreaza stratul grafic in driver: cat navigatorul are ecranul, stratul e pe tot
		ecranul (aceeasi functie ca la navigatorul mare); fara margini nu se scrie nimic."""
		m = self._mediu_mare()
		if m is None:
			return False
		try:
			if da and not any((m.margini_ecran() or {}).values()):
				return False
			return bool(m.osd_pe_tot_ecranul(da))
		except Exception:
			return False

	def cedeaza_navigatorul_mare(self):
		"""O aplicatie HbbTV pornita singura (navigatorul mare, unde exista) lasa locul."""
		try:
			from Plugins.Extensions.HdsNavigator import lansator
			if lansator.activ() is not None:
				lansator.cedeaza()
		except Exception:
			pass


try:
	from Screens.Screen import Screen
except ImportError:          # probele de pe PC
	Screen = object


class HdsNavigatorMicEcran(Screen):
	skin = """<screen name="HdsNavigatorMicEcran" position="center,center" size="720,120" flags="wfNoBorder" backgroundColor="#20101820">
		<widget name="text" position="20,20" size="680,80" font="Regular;30" halign="center" valign="center" transparent="1" />
	</screen>"""

	def __init__(self, session, adresa=None):
		Screen.__init__(self, session)
		from Components.Label import Label
		self["text"] = Label(_("Se pornește navigatorul..."))
		self.adresa = adresa
		self.nav = NavigatorMic(self._sfarsit)
		self.onLayoutFinish.append(self._porneste)
		self.onClose.append(self.nav.opreste)

	def _porneste(self):
		if not self.nav.porneste(self.adresa):
			self._sfarsit(self.nav.motiv or "pornire")

	def _sfarsit(self, motiv, aratat=False):
		if aratat:
			return
		if motiv is None:
			self.close()
			return
		from Screens.MessageBox import MessageBox
		texte = {
			"lipsa": _("Navigatorul lipsește din această imagine."),
			"termen": _("Navigatorul nu a pornit în %d de secunde.") % TERMEN_PORNIRE_S,
			"cazut": _("Navigatorul s-a oprit singur."),
		}
		text = texte.get(motiv) or _("Navigatorul nu a pornit.")
		self.session.openWithCallback(lambda *a: self.close(), MessageBox, text, type=MessageBox.TYPE_INFO, timeout=10)


def porneste(session, adresa=None, **kwargs):
	"""Cardul „Navigator web mic” din Aplicatii (si /tv-apps din interfata web): navigatorul pe tot ecranul."""
	session.open(HdsNavigatorMicEcran, adresa)


def Plugins(**kwargs):
	from Plugins.Plugin import PluginDescriptor
	return [PluginDescriptor(name=_(TITLU), description=_(TEXT_EXTENSII), where=PluginDescriptor.WHERE_PLUGINMENU,
		fnc=porneste)]
