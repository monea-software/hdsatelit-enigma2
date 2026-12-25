# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPredare.py (PNT2212A, 22.12.2026): an update from the menu that does not fit in the memory is left to the start program.
#
# WHY (H8.2H Plus, 334 MB, ~120 MB free with the interface running): the menu kept in RAM every package of the update (123 MB) and the
# ones opkg fetched after them (~40 MB): MemoryError, nothing installed, the receiver stayed on the old version.
#
# WHAT: when the packages do not fit, nothing is fetched. A question tells how long it takes and that the TV shows another screen; after
# Yes the plan goes in the mark of an update in progress (the one an update cut by a power loss leaves) and the interface restarts, on
# the way every update restarts it (it waits for a recording). In standby, for the automatic updates, there is nobody to ask.
# tools/hds-actualizare-intrerupta.py, which enigma2.sh runs before the interface, installs it from the signed lists: without the
# interface there is ~100 MB more, and opkg holds only the package it works on.
#
# The same file is in the small update of 0.8.0 (Plugins/SystemPlugins/HdsPredare), where leaga() puts it in the older HdsActualizari.

import json
import os
import re
import shutil
import subprocess
import threading
import time

try:
	from . import HdsPredareTexte as T
except ImportError:  # PC tests: module loaded alone
	import HdsPredareTexte as T

REZERVA = 64 * 1024 * 1024        # opkg, the scripts of the packages, the interface itself while it works
DEPENDINTE = 1.4                  # what opkg fetches besides the plan (measured: 163 MB for a plan of 123)
PROGRAM = "/usr/bin/hds-actualizare-intrerupta.py"
SEMN_PROGRAM = b"hds-predare.tine"      # the start program that holds one package at a time and lets the interface go
COPIA_PROGRAMULUI = "/usr/share/hdsatelit/predare/hds-actualizare-intrerupta.py"      # only in the small update
# The models whose packages of 0.8.2 are on the feed of the base 0.8.2 (conf/distro/hdsatelit.conf, PUB2112A): their 0.8.0 receivers could
# not hold that update, so the public feed of 0.8.0 sends everybody to 0.8.1, where these are not. A list, because the same machine
# (hd51, et1x000) also has models that do go to 0.8.1.
MODELE_082 = ("ax51", "dm500hd", "dm520", "dm800", "dm800se", "dm800sev2", "gi11000", "gis8120", "mutant51", "vuduo4k", "vusolo",
	"zgemmah17combo", "zgemmah7", "zgemmah82hplus")


def memorie(cale="/proc/meminfo"):
	"""MemAvailable in bytes, None when unknown. Swap does not count: an update through it takes 13 minutes instead of 4."""
	try:
		with open(cale, "r", encoding="ascii", errors="replace") as f:
			for rand in f:
				if rand.startswith("MemAvailable:"):
					return int(rand.split()[1]) * 1024
	except (IOError, OSError, ValueError, IndexError):
		pass
	return None


def nu_incape(intrari, plan=(), liber=None):
	"""True when the packages (pachete_semnate) do not fit in the memory of now. Never for a reinstall (Repair image): the start program
	installs only what has another version than the one in the opkg status."""
	liber = memorie() if liber is None else liber
	if liber is None or any(p.get("reinstaleaza") or p.get("de_la") == p.get("la") for p in plan):
		return False
	return liber < sum(int(x.get("marime") or 0) for x in intrari) * DEPENDINTE + REZERVA


def minute(intrari):
	"""How long it takes, in steps of 5 minutes: 1 MB/s for the packages and 4 s for each of the plan (it brings about four)"""
	octeti = sum(int(x.get("marime") or 0) for x in intrari) * DEPENDINTE
	return max(5, int(-(-(octeti / 1048576 + 4 * len(intrari)) // 300)) * 5)


# Between the move to the feed of 0.8.2 and the update itself, a package from that feed that needs the new interface (youtube) would bring it
# along with the interface running: on .132 the kernel then killed opkg half way and nothing started any more (23.12.2026). Until the
# update, opkg keeps enigma2-hdsatelit where it is ("hold") and refuses such a package whole. The note says the hold is ours (an image in
# squashfs holds everything by itself); it is written before the flag and removed after it, next to the opkg status. Every search and
# every start of the interface puts the two in agreement with the feed, and the start program takes the hold away before the update.
TINERE = "/var/lib/opkg/hds-predare.tine"
OPKG = ("opkg",)
LISTA = "/usr/share/hdsatelit/predare/HdsListaAlaturata.py"		# with the small update; from 0.8.3 the image has it
_lacat = threading.Lock()


def _principalul(radacina):
	"""(version, held) of enigma2-hdsatelit in the opkg status"""
	with open(os.path.join(radacina, "var/lib/opkg/status"), "r", encoding="utf-8", errors="replace") as f:
		m = re.search(r"(?ms)^Package: enigma2-hdsatelit\n(.*?)(?:\n\n|\Z)", f.read())
	c = dict(re.findall(r"(?m)^(Version|Status): (.*)$", m.group(1))) if m else {}
	return c.get("Version", ""), c.get("Status", "").split()[1:2] == ["hold"]


def de_tinut(A, radacina, versiune):
	try:
		with open(os.path.join(radacina, "etc/opkg/hdsatelit-feed.conf"), "r", encoding="utf-8", errors="replace") as f:
			pe_082 = "/0.8.2/" in f.read()
	except (IOError, OSError):
		return False
	return pe_082 and versiune.startswith("0.8.0") and machinebuild(radacina) in MODELE_082 and programul_bun(radacina)


def _lista(radacina):
	"""opkg writes its list beside the good one (HdsListaAlaturata.py): a power cut while it does cannot leave it empty"""
	try:
		from Components.HdsListaAlaturata import ListaAlaturata
	except ImportError:
		import importlib.util
		try:
			spec = importlib.util.spec_from_file_location("HdsListaAlaturata", LISTA)
			modul = importlib.util.module_from_spec(spec)
			spec.loader.exec_module(modul)
			ListaAlaturata = modul.ListaAlaturata
		except Exception as e:
			print("[HdsPredare] fara lista alaturata: %r" % (e,))
			return None
	return ListaAlaturata(radacina, jurnal=lambda rand: print("[HdsPredare] %s" % rand))


def potriveste_tinerea(A, tine=None):
	"""tine: None = as the feed says; False = the update starts now. True when the hold is as it should be"""
	r = A.actualizari.radacina or "/"
	nota = os.path.join(r, TINERE.lstrip("/"))
	with _lacat:
		try:
			versiune, tinut = _principalul(r)
			a_noastra = os.path.exists(nota)
			tine = de_tinut(A, r, versiune) if tine is None else tine
			if tine == tinut or tinut and not a_noastra:
				if a_noastra and not tine:
					os.remove(nota)
				return True
			if tine:
				with open(nota, "w") as f:
					f.write("%s\n" % versiune)
			lista = _lista(r)
			cod = subprocess.call(list(OPKG) + (lista.incepe() if lista else []) + ["flag", "hold" if tine else "ok", "enigma2-hdsatelit"],
				stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
			if lista and not lista.incheie(cod):
				cod = cod or 1
			if cod == 0 and not tine:
				os.remove(nota)
			print("[HdsPredare] interfata %s pe loc pana la actualizare: cod %d" % ("tinuta" if tine else "nu mai e tinuta", cod))
			return cod == 0		# another opkg works now: the next search or start does it
		except Exception as e:
			print("[HdsPredare] tinerea pe loc: %r" % (e,))
			return False


def programul_bun(radacina="/"):
	"""The start program holds one package at a time; in the small update of 0.8.0 its copy is put in place now, so a main package
	installed again in the meantime does not matter."""
	cale, copia = [os.path.join(radacina, c.lstrip("/")) for c in (PROGRAM, COPIA_PROGRAMULUI)]
	try:
		with open(cale, "rb") as f:
			if SEMN_PROGRAM in f.read():
				return True
	except (IOError, OSError):
		pass
	try:
		shutil.copyfile(copia, cale + ".hds-nou")
		os.chmod(cale + ".hds-nou", 0o755)
		os.replace(cale + ".hds-nou", cale)
		return True
	except (IOError, OSError):
		return False


def pregateste(a, intrari=()):
	"""On the thread of the menu, before the hand-over: what the menu itself keeps before the packages are written."""
	a._predare_minute = minute(intrari)
	try:
		from Components import HdsPersonalizari
		HdsPersonalizari.pregateste(a.radacina)
	except Exception as e:
		if not isinstance(e, ImportError):
			a._jurnal("personalizari: %s" % type(e).__name__)
	try:
		from Components import HdsLimbaRestaurare
		HdsLimbaRestaurare.pastreaza(a.radacina, HdsLimbaRestaurare._aleasa())
	except Exception as e:
		if not isinstance(e, (ImportError, AttributeError)):
			a._jurnal("limba: %s" % type(e).__name__)


def scrie_semnul(g, a):
	"""The plan in the mark, atomic and on the disk; -> True when it is there."""
	cale = os.path.join(a.radacina, g["SEMN_IN_CURS"].lstrip("/"))
	r = a.rezultat
	d = {"versiune": str((r.get("server") or {}).get("versiune") or ""), "ora": int(time.time()), "predare": 1,
		"pachete": dict((p["nume"], p["la"]) for p in a._de_instalat if g["P"].nume_valid(p.get("nume", "")) and p.get("la"))}
	if r.get("repornire_receptor") or any(p.get("driver_placii") for p in a._de_instalat):
		d["receptor"] = 1
	if r.get("conflicte_pluginuri"):
		d["ignorate"] = sorted(r["conflicte_pluginuri"])
	if not d["pachete"]:
		return False
	try:
		with open(cale + ".nou", "w", encoding="utf-8") as f:
			json.dump(d, f, sort_keys=True)
			f.flush()
			os.fsync(f.fileno())
		os.replace(cale + ".nou", cale)
		return True
	except (IOError, OSError, TypeError, ValueError) as e:
		a._jurnal("predarea: semnul nu se poate scrie: %s" % e)
		return False


def de_pe_web(a):
	"""The buttons of the web page (actualizari_web.py): who pressed there may not be in front of the TV"""
	a._predare_web = time.monotonic()


def preda(g, a, nume):
	"""g = globals() of HdsActualizari, a = its Actualizari. From the main thread, with nothing fetched or changed: asks, and only Yes starts."""
	a._jurnal("pachetele nu incap in memorie (%s MB disponibili): actualizarea se instaleaza inainte de pornirea interfetei" %
		((memorie() or 0) // 1048576))
	a.faza, a.pas, a.progres = "liber", "", (0, 0)
	g["goleste_dosarul"]()		# what an update before left in RAM (60 MB on .132) would be missing during this one
	if not programul_bun(a.radacina):
		return a._descarcare_cazuta(("loc", None), nume)
	sesiune = a.sesiunea()
	if sesiune is None or g["e_in_standby"]():
		return porneste(g, a, nume)

	def raspuns(da=None, *_a):
		if da:
			return porneste(g, a, nume)
		a._jurnal("predarea: amanata pe televizor")
		a.mesaj = ""
		if a.rapid:
			a._sfarsit_rapid("actualizarea amanata pe televizor")
			a.rapid_pas = "refuzata"
		a._schimbat()
	intrebare = a.mesaj = T.text(0, getattr(a, "_predare_minute", 10))
	altele = {}
	if time.monotonic() - getattr(a, "_predare_web", -1000) < 300:
		# already pressed on the web page, which shows the text without the question: the TV gives a minute to say No
		a.mesaj, altele = intrebare.rsplit("\n", 1)[0], {"timeout": 60}
	if a.rapid:
		a.rapid_pas = "intrebare"
	from Screens.MessageBox import MessageBox
	sesiune.openWithCallback(raspuns, MessageBox, intrebare, type=MessageBox.TYPE_YESNO, default=True, title=g["_t"]("Actualizare software"), **altele)
	a._schimbat()
	return True


def porneste(g, a, nume):
	"""The mark, then the restart. The mark stays also when the restart waits (a recording) or is refused: the next one installs the update."""
	if not scrie_semnul(g, a):
		return a._descarcare_cazuta(("loc", None), nume)
	try:
		from Components.HdsPluginPolicy import remember
		remember(a.radacina)
	except Exception as e:
		a._jurnal("optional plugin choices: %s" % e)
	a._predata = True
	for texte in (g["TEXTE_ASTEPTARE"], g.get("TEXTE_ASTEPTARE_RECEPTOR") or {}):
		for motiv in texte:		# they say the update is installed
			texte[motiv] = T.text(1)
	if a.rapid:
		a.rapid_pas = "repornesc"
		a.repornire = True
		a._programeaza_repornirea(g["REPORNIRE_RAPIDA_MS"])
	elif not a.porneste_repornirea("predare"):
		a.repornire = True
	a.mesaj = g["_t"](g["TEXT_INSTALARE"])
	if a.rapid and a.sesiunea() is not None and not g["e_in_standby"]():
		# the question was just answered: no countdown after it
		if a._ceas_rapid is not None:
			a._ceas_rapid.stop()
		a._incearca_repornirea(fara_fereastra=True)
	a._schimbat()
	return True


def text_dupa_pornire(g, rez):
	"""What the interface says after an update stopped by the internet ("retea <installed>/<all>" from the start program) or by a package
	that found no room for it ("loc <free>/<needed>" MB in the internal memory, "loc" for RAM); None otherwise"""
	detaliu = (rez or {}).get("detaliu") or ""
	if detaliu == "loc":
		return g["text_eroare_instalare"](g["_text_refuz_loc"]("loc"))
	m = re.match(r"(retea|loc) ([0-9]+)/([0-9]+)$", detaliu)
	return T.text(2 if m.group(1) == "retea" else 3, int(m.group(2)), int(m.group(3))) if m else None


def machinebuild(radacina="/"):
	try:
		with open(os.path.join(radacina, "etc/hdsatelit-model"), "r", encoding="utf-8", errors="replace") as f:
			return next((r[13:].strip() for r in f if r.startswith("machinebuild=")), "")
	except (IOError, OSError):
		return ""


def leaga(A):
	"""0.8.0: the hand-over in an HdsActualizari that does not have it. Nothing in one that has it (0.8.2 with its first update)."""
	threading.Thread(target=potriveste_tinerea, args=(A,), daemon=True).start()		# also in an image that has the hand-over: ours must not stay
	if getattr(A, "HdsPredare", None) is not None:
		return False
	A.HdsPredare = True
	descarca, cazuta, text = A.descarca_pachete, A.Actualizari._descarcare_cazuta, A._text_repornire

	def descarca_pachete(intrari, adresa_baza, credentiale=None, dosar=None, *rest, **altele):
		# with a folder of its own it is not the update of the menu (languages, the second part on the stick)
		if dosar is None and nu_incape(intrari, A.actualizari._de_instalat):
			pregateste(A.actualizari, intrari)
			return None, ("predare", None)
		actualizarea = dosar is None and any(x.get("nume") == "enigma2-hdsatelit" for x in intrari)
		if actualizarea:
			potriveste_tinerea(A, False)
		rez = descarca(intrari, adresa_baza, credentiale, dosar, *rest, **altele)
		if actualizarea and rez[1]:
			potriveste_tinerea(A)
		return rez

	def _descarcare_cazuta(self, problema, nume):
		if problema[0] == "predare":
			return preda(vars(A), self, nume)
		return cazuta(self, problema, nume)

	def _text_repornire(cod):
		return A._t(A.TEXT_INSTALARE) if getattr(A.actualizari, "_predata", False) else text(cod)
	stare_semnata = A.descarca_stare

	def descarca_stare(*argumente, **altele):
		"""The signed state of the base 0.8.0 names 0.8.2 as the feed to move to; the receiver's own code then does everything: the
		signature of the other feed, the architectures (missing until the wave of the model: it stays), the smallest image, the sources."""
		stare, cod = stare_semnata(*argumente, **altele)
		r = A.actualizari.radacina
		if cod is None and stare.get("baza") == "0.8.0" and machinebuild(r) in MODELE_082 and A.baza_receptorului(r) == "0.8.0":
			stare = dict(stare, unic=True, feed_unic="0.8.2")
		return stare, cod
	A.descarca_pachete, A.Actualizari._descarcare_cazuta, A._text_repornire = descarca_pachete, _descarcare_cazuta, _text_repornire
	A.descarca_stare = descarca_stare
	cu_feedul_unic = A.stare_cu_feedul_unic

	def stare_cu_feedul_unic(*argumente, **altele):
		try:
			return cu_feedul_unic(*argumente, **altele)
		finally:
			potriveste_tinerea(A)		# moved to 0.8.2, or sent back
	A.stare_cu_feedul_unic = stare_cu_feedul_unic
	rezultatul = A.text_rezultat_pornire
	A.text_rezultat_pornire = lambda rez: text_dupa_pornire(vars(A), rez) or rezultatul(rez)
	try:
		# the web page gave up after 4 minutes without the interface and said it does not come back
		from Plugins.Extensions.HdsWebControl import actualizari_web as W
		W.PAGINA = W.PAGINA.replace("R.cazut > 240000", "R.cazut > 1800000")

		def cu_semn(f):
			return lambda arg, A=None: (de_pe_web(W._a(A).actualizari), f(arg, A))[1]
		W.instaleaza, W.rapid = cu_semn(W.instaleaza), cu_semn(W.rapid)
	except Exception as e:
		print("[HdsPredare] pagina web: %r" % (e,))
	return True
