# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsImportAltaImagine.py: at the first startup of the image, when there is no HD Satelit copy to restore, channels and
# settings from another image's copy Enigma2, only after a question.
#
# The path:
#   1. tools/enigma2.sh.in runs Components/HdsCopieSetari.py startup before enigma2. At the first startup of a freshly
#      written image (without settings and without the kit's "ready" marker), when after waiting for the stick there is
#      no HD Satelit copy of this model, startup() writes here the SEARCH state (marcheaza_cautarea), without further
#      searching: receiver startup does not lengthen.
#   2. After session startup (HdsCopieSetari.startup -> startup): searching for sources of existing import
#      (HdsImportSurse.porneste_cautarea, on its thread; same state as "Import channels and settings" screen and /import
#      web page). The first good source is chosen (alege_sursa): on a stick or disk, with channel list, not an HD Satelit
#      copy (under hdsatelit/: it puts that one back, startup(), when it is of this model). Without such: NOTHING state,
#      nothing on screen.
#   3. With a source: QUESTION state and question on TV, via notification queue (opens when InfoBar is in
#      front, so after the setup wizard and after the menu it opens), with "Yes" chosen; same question in web
#      (/import page and banner on the home page). Response given in one side closes the question in the other.
#      No (and EXIT, which for message box means No) = NO state: no more asking, import remains in menu.
#      Without response (interface restarted before), at the next interface boot it searches and asks again.
#   4. Yes = existing import (HdsImportSurse.porneste_importul) with first startup choices (ALEGERI_PRIMA):
#      channels and bouquets, antenna settings, scheduled recordings, picons and general safe settings
#      (Components/HdsImportExtra.CHEI_SIGURE; language remains the one from the assistant), those that the copy has;
#      network and Wi-Fi only when the receiver does not already have a working network (retea_merge: network from
#      assistant is not broken); access modules (their files copied as is, packages installed again,
#      chosen module); plugins only with offer. Skin is not brought. Backup, archives, limits and whitelist are those of
#      the import.
#   5. At the end: READY state with summary (what was brought, with numbers, and what not), shown once on TV and in
#      web; then, on TV, plugin offer (one by one, with the question from Extensions) and, when settings
#      await interface restart, the question if it restarts now. In web, the offer is in the summary.
#   6. 0.7.7: the NOTHING state is not final as long as the user has no channels (are_canale): a stick or disk mounted
#      later (harddiskmanager, "add") and every interface boot restarts the same search (reia_cautarea), so the copy from
#      the stick inserted after the first boot, or with the receiver off, triggers the prompt; without a copy: NOTHING,
#      no message. The search also sees locations of other images in the receiver memory (HdsImportSurse.surse_memorie,
# "memory" medium). The state resides in /home/root/hds-restaurare/alta-imagine.json (HD restoration folder Satelit,
# outside /etc/enigma2: a factory reset does not bring it back), written atomically: state, numbers and copy path,
# without settings values. Variable HDS_RADACINA is for testing only, like
# HdsCopieSetari. The file imports nothing from enigma2 on load: PC tests use it directly.

import json
import os
import re
import time

# same folder as HdsCopieSetari.DOSAR_RESTAURARE (a test compares them)
DOSAR_RESTAURARE = "home/root/hds-restaurare"
FISIER_STARE = "alta-imagine.json"
MAX_STARE = 64 * 1024
CALE_ETC = "/etc/enigma2"

CAUTA = "cauta"            # first boot without HD Satelit copy: to be searched after session boot.
INTREBARE = "intrebare"    # source found, question opened on TV and in web.
DA = "da"                  # response was Yes, import is working.
GATA = "gata"              # import finished; summary is in status
NU = "nu"                  # response was No: no more asking.
NIMIC = "nimic"            # search found no copy of another image.
STARI = (CAUTA, INTREBARE, DA, GATA, NU, NIMIC)
DESCHISE = (CAUTA, INTREBARE)

# "memory": location of another image in receiver memory (multiboot), found without a stick (HdsImportSurse)
MEDII_BUNE = ("stick", "disc", "memorie")
# HD copies Satelit reside on media under HdsCopieSetari.DOSAR_PE_MEDIU ("hdsatelit/copies-settings")
PREFIX_COPII_HDS = "hdsatelit/"
# network only when the receiver does not already have a working one (retea_merge); plugins only with offer;
# access modules: files copied as-is and packages reinstalled (HdsImportExtra.importa_acces, rule from 31.10.2026)
ALEGERI_PRIMA = {"canale": True, "tunere": True, "temporizatoare": True, "retea": True, "picon": True,
	"generale": True, "acces": True, "pachete": True}
MAX_TEXT_SURSA = 70
# radio service types from lamedb (fifth field of service row): 2 = radio, 10 = AAC radio.
TIPURI_RADIO = (2, 10)
TIPAR_BUCHET_INDEX = re.compile(r'^#SERVICE\s+1:7:\d+:.*FROM BOUQUET "', re.I)
TIPAR_TIMER = re.compile(r"<timer[\s>/]")
PREFIX_BUCHET_IMAGINE = "userbouquet.hds_"   # same as HdsImportSurse.PREFIX_BUCHET_IMAGINE (a test compares them) The
# user "has channels" (are_canale): services in lamedb added by him (scan, lists, import), not by the image. The image only
# writes the relay carriers itself (Hds/DabT2/lamedb.py: PROVIDER, PROVIDERS, FURNIZOR_ABERTIS) and its bouquets
# (userbouquet.hds*: DAB+, DVB-T2, IPTV, DVB-I).
FURNIZORI_IMAGINE = ("HDSatelit T2-MI", "HDSatelit ETI", u"Abertis 30\u00b0W")
PREFIX_BUCHETE_IMAGINE = "userbouquet.hds"
TIPAR_SERVICIU_BUCHET = re.compile(r"^#SERVICE\s+(?!1:64:)(?!1:7:)\S")   # without tags and without references to bouquets.
LINISTE_DISC_MS = 5000   # after the last stick mounted announcement (a stick has multiple partitions), then search.


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsImportAltaImagine] %s" % text)


# ---------------------------------------------------------------- disk state

def radacina(rad=None):
	if rad:
		return rad
	return os.environ.get("HDS_RADACINA") or "/"


def cale_stare(rad=None):
	return os.path.join(radacina(rad), *(DOSAR_RESTAURARE.split("/") + [FISIER_STARE]))


def citeste_starea(rad=None):
	"""State from file ({"state", "when", "source", "summary", ...}); {} when missing or unreadable."""
	try:
		with open(cale_stare(rad), "rb") as f:
			date = f.read(MAX_STARE + 1)
	except (OSError, IOError):
		return {}
	if len(date) > MAX_STARE:
		return {}
	try:
		st = json.loads(date.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		return {}
	if not isinstance(st, dict) or st.get("stare") not in STARI:
		return {}
	return st


def scrie_starea(st, rad=None):
	"""Writes state atomically (.new, fsync, os.replace), permissions 0600. True if it worked."""
	cale = cale_stare(rad)
	nou = cale + ".nou"
	try:
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		date = json.dumps(st, ensure_ascii=True, sort_keys=True).encode("ascii")
		fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
		with os.fdopen(fd, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
		return True
	except (OSError, IOError, TypeError, ValueError) as eroare:
		_jurnal("starea nu s-a putut scrie: %s" % eroare.__class__.__name__)
		try:
			os.remove(nou)
		except OSError:
			pass
		return False


def _schimba(rad=None, **campuri):
	st = citeste_starea(rad)
	st.update(campuri)
	st["cand"] = int(time.time())
	scrie_starea(st, rad)
	return st


def marcheaza_cautarea(rad=None):
	"""From HdsCopieSetari.boot(), at first boot without HD copy Satelit: state SEARCHING, only if not yet answered
	(No, Yes, or a search without result do not return). True if written."""
	st = citeste_starea(rad)
	if st and st.get("stare") not in DESCHISE:
		return False
	return scrie_starea({"stare": CAUTA, "cand": int(time.time())}, rad)


# ---------------------------------------------------------------- source selection

def _rel(s):
	return (s.get("rel") or "").replace("\\", "/").lstrip("/")


def sursa_potrivita(s):
	"""A source for the first boot prompt: on a stick, a disk or another memory location (MEDII_BUNE), with channel
	list (lamedb4 or lamedb5 convertible on import), not an HD copy Satelit."""
	if not isinstance(s, dict) or s.get("mediu") not in MEDII_BUNE or not s.get("canale"):
		return False
	if not s.get("lamedb", True) and not s.get("lamedb5"):
		return False
	return not _rel(s).lower().startswith(PREFIX_COPII_HDS)


def sursa_exista(s):
	"""The copy is still there. The location of another image in memory (HdsImportSurse, "memory") is mounted only for the duration of
	the search and import, so the partition is enough for it; the import mounts it again."""
	mem = s.get("memorie")
	if isinstance(mem, dict):
		return os.path.exists(mem.get("dispozitiv") or "")
	return os.path.exists(s.get("cale", ""))


def alege_sursa(surse):
	"""Keep the existing full import priority. Fall back to a slot with satellite settings."""
	for s in surse or []:
		if sursa_potrivita(s):
			return s
	return next((s for s in surse or [] if isinstance(s, dict) and s.get("tunere_slot")), None)


def _numai_antena(s):
	return bool(isinstance(s, dict) and s.get("tunere_slot")) and not sursa_potrivita(s)


def alegeri_prima(sursa, numai_antena=False):
	"""The antenna offer never enables any other import category."""
	from Components import HdsImportSurse
	if numai_antena or _numai_antena(sursa):
		return HdsImportSurse.alegeri_efective({"tunere": sursa["tunere_slot"]}, sursa)
	return HdsImportSurse.alegeri_efective(ALEGERI_PRIMA, sursa)


# ---------------------------------------------------------------- summary numbers

def numara_canale(cale):
	"""(TV channels, radio stations) from lamedb (format 4: after "services", three rows per service, fifth field
	of the first row is the type). (0, 0) when file is missing or bad."""
	tv = radio = 0
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			if not f.readline().startswith("eDVB services /"):
				return 0, 0
			in_servicii = False
			rand_serviciu = 0
			for rand in f:
				rand = rand.rstrip("\r\n")
				if not in_servicii:
					if rand == "services":
						in_servicii = True
					continue
				if rand == "end":
					break
				if rand_serviciu == 0:
					parti = rand.split(":")
					try:
						tip = int(parti[4])
					except (IndexError, ValueError):
						continue
					if tip in TIPURI_RADIO:
						radio += 1
					else:
						tv += 1
				rand_serviciu = (rand_serviciu + 1) % 3
	except (OSError, IOError):
		return 0, 0
	return tv, radio


def numara_buchete(dosar, pastrate=()):
	"""Channel lists from bouquets.tv and bouquets.radio ("FROM BOUQUET" rows), as seen by the user, excluding
	image lists (userbouquet.hds_*: DAB+ and DVB-T2 from satellite) and `preserved` (import result,
	"buchete_pastrate": IPTV, online Radio, DVB-I, user streams), which the import keeps but does not fetch."""
	fara = ['"%s"' % p for p in (pastrate if isinstance(pastrate, (list, tuple)) else ()) if isinstance(p, str)]
	n = 0
	for nume in ("bouquets.tv", "bouquets.radio"):
		try:
			with open(os.path.join(dosar, nume), "r", encoding="utf-8", errors="replace") as f:
				n += sum(1 for rand in f if TIPAR_BUCHET_INDEX.match(rand.strip())
					and '"' + PREFIX_BUCHET_IMAGINE not in rand and not any(p in rand for p in fara))
		except (OSError, IOError):
			continue
	return n


def numara_temporizatoare(cale):
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			return len(TIPAR_TIMER.findall(f.read(8 * 1024 * 1024)))
	except (OSError, IOError):
		return 0


def are_canale(dosar_etc=None):
	"""The user already has channels: a service in lamedb not belonging to the image (provider not in FURNIZORI_IMAGINE), or
	a service in a custom bouquet (not userbouquet.hds*). Reading stops at the first match (on the enigma2 thread)."""
	dosar_etc = dosar_etc or CALE_ETC
	try:
		with open(os.path.join(dosar_etc, "lamedb"), "r", encoding="utf-8", errors="replace") as f:
			if f.readline().startswith("eDVB services /"):
				in_servicii = False
				rand_serviciu = 0
				for rand in f:
					rand = rand.rstrip("\r\n")
					if not in_servicii:
						in_servicii = rand == "services"
						continue
					if rand == "end":
						break
					if rand_serviciu == 2:
						furnizor = rand[2:].split(",", 1)[0] if rand.startswith("p:") else ""
						if furnizor not in FURNIZORI_IMAGINE:
							return True
					rand_serviciu = (rand_serviciu + 1) % 3
	except (OSError, IOError):
		pass
	try:
		nume = sorted(os.listdir(dosar_etc))
	except OSError:
		return False
	for n in nume:
		if not n.startswith("userbouquet.") or n.startswith(PREFIX_BUCHETE_IMAGINE) or not n.endswith((".tv", ".radio")):
			continue
		try:
			with open(os.path.join(dosar_etc, n), "r", encoding="utf-8", errors="replace") as f:
				if any(TIPAR_SERVICIU_BUCHET.match(rand.strip()) for rand in f):
					return True
		except (OSError, IOError):
			continue
	return False


def fa_rezumatul(rez, alegeri, sursa, dosar_etc=None):
	"""Summary kept in state (only numbers and log texts), from the import result and written files."""
	dosar_etc = dosar_etc or CALE_ETC
	rez = rez if isinstance(rez, dict) else {}
	setari = int(rez.get("setari") or 0)
	retea = rez.get("retea") if isinstance(rez.get("retea"), dict) else {}
	pachete = rez.get("pachete") if isinstance(rez.get("pachete"), dict) else {}
	acces = rez.get("acces") if isinstance(rez.get("acces"), dict) else {}

	def _nume(lista):
		return [str(n)[:80] for n in (lista or [])][:20]
	r = {
		"ok": bool(rez.get("ok")),
		"tv": 0, "radio": 0, "buchete": 0, "temporizatoare": 0,
		"setari": setari,
		"setari_antena": int(rez.get("setari_antena", setari) or 0) if setari else 0,
		"setari_generale": int(rez.get("setari_generale") or 0) if setari else 0,
		"note_tunere": [str(m)[:300] for m in (rez.get("note_tunere") or [])][:16] if setari else [],
		"canale_aplicate": rez.get("canale_aplicate"),
		"reincarcat": bool(rez.get("reincarcat")),
		"picon": int(rez.get("picon") or 0),
		"retea": bool(retea.get("adus")),
		"retea_intoarsa": bool(retea.get("intors")),
		"retea_lasata": bool(alegeri.get("retea_lasata")),
		"pachete_total": int(pachete.get("total") or 0),
		"pachete_oferite": [list(p)[:2] for p in (pachete.get("oferite") or [])][:60],
		"pachete_fara_lista": bool(pachete.get("fara_lista")),
		"copia_setari": bool(sursa and sursa.get("setari")),
		"copia_temporizatoare": bool(sursa and sursa.get("temporizatoare")),
		"copia_retea": bool(sursa and sursa.get("retea")),
		"copia_picon": bool(sursa and sursa.get("picon")),
		"copia_pachete": bool(sursa and sursa.get("pachete")),
		# Access modules: only numbers and package names (HdsImportExtra.importa_acces).
		"acces_copiate": int(acces.get("copiate") or 0),
		"acces_puse": _nume(acces.get("puse")),
		"acces_deja": _nume(acces.get("deja")),
		"acces_lipsa": _nume(acces.get("lipsa")),
		"acces_amanate": _nume(acces.get("amanate")),
		"acces_ales": str(acces.get("ales") or "")[:80],
		"copia_acces": bool(sursa and sursa.get("acces")),
		"mesaje": [str(m)[:300] for m in (rez.get("mesaje") or [])][:16],
	}
	if rez.get("canale") and rez.get("canale_aplicate") is not False:
		if rez.get("baza_canale") != "neschimbata":
			r["tv"], r["radio"] = numara_canale(os.path.join(dosar_etc, "lamedb"))
		r["buchete"] = numara_buchete(dosar_etc, rez.get("buchete_pastrate"))
	if rez.get("temporizatoare") and alegeri.get("temporizatoare"):
		r["temporizatoare"] = numara_temporizatoare(os.path.join(dosar_etc, "timers.xml"))
	r["repornire"] = r["setari"] > 0 and r["ok"] and rez.get("canale_aplicate") is not False
	return r


# ---------------------------------------------------------------- texts

def text_sursa_scurt(s):
	"""Environment and copy path (e.g., USB Stick "X": backup/enigma2settingsbackup.tar.gz), with the path truncated
	on the left if too long."""
	from Components import HdsImportSurse
	text = HdsImportSurse.text_sursa(s)
	if len(text) > MAX_TEXT_SURSA:
		text = "…" + text[-(MAX_TEXT_SURSA - 1):]
	return "%s: %s" % (s.get("mediu_nume", ""), text)


def _intrebare(s):
	if _numai_antena(s):
		return _("Am găsit setările antenei în altă imagine. Le aduc?")
	return _("Am găsit canalele și setările din altă imagine. Le aduc?")


def text_intrebare(s):
	return _intrebare(s) + ("" if _numai_antena(s) else "\n" + text_sursa_scurt(s))


def _etichete_antene(antene):
	from Components import HdsImportSurse
	rez = []
	for s in antene:
		loc = s["loc_antena"]
		if HdsImportSurse.TIPAR_LOC_MEMORIE.fullmatch(loc):
			loc = _("locul %s") % loc[len("linuxrootfs"):]
		if s.get("imagine"):
			loc += " (%s)" % s["imagine"]
		rez.append(_("Doar setările antenei din %s") % loc)
	return rez


def parti_rezumat(r):
	"""(what was fetched, what was not): two lists of short texts, identical on the TV and in the web interface."""
	adus = []
	if r.get("tv"):
		adus.append(_("canale TV: %d") % r["tv"])
	if r.get("radio"):
		adus.append(_("posturi de radio: %d") % r["radio"])
	if r.get("buchete"):
		adus.append(_("liste de canale: %d") % r["buchete"])
	if r.get("temporizatoare"):
		adus.append(_("înregistrări programate: %d") % r["temporizatoare"])
	antena = r.get("setari_antena", r.get("setari"))
	if antena:
		adus.append(_("setările antenei (intră după repornirea interfeței)"))
	if r.get("numai_antena"):
		return adus, [_("canalele și celelalte setări (rămân cele de acum)")]
	if r.get("setari_generale"):
		adus.append(_("setări generale: %d (intră după repornirea interfeței)") % r["setari_generale"])
	if r.get("retea"):
		adus.append(_("rețeaua și Wi-Fi"))
	if r.get("picon"):
		adus.append(_("piconuri: %d") % r["picon"])
	if r.get("acces_copiate"):
		adus.append(_("fișierele modulelor de acces: %d, copiate așa cum erau") % r["acces_copiate"])
	if r.get("acces_puse"):
		adus.append(_("modulele de acces, instalate din nou: %s") % ", ".join(_scurt(n) for n in r["acces_puse"]))
	if r.get("acces_ales"):
		adus.append(_("modulul ales: %s, pornit") % r["acces_ales"])
	neadus = []
	if not antena:
		neadus.append(_("setările antenei (nu sunt în copie pentru un tuner de satelit)"))
	neadus.append(_("limba (rămâne cea aleasă la pornire)"))
	if not r.get("retea"):
		if r.get("retea_lasata"):
			neadus.append(_("rețeaua și Wi-Fi (receptorul avea deja o rețea care merge)"))
		elif r.get("retea_intoarsa"):
			neadus.append(_("rețeaua și Wi-Fi (cu ele receptorul nu avea legătură; a rămas rețeaua de dinainte)"))
		elif r.get("copia_retea"):
			# Network is in the copy, but was not selected (Network and Wi-Fi: No): without the "not in copy" text (integrare-0604).
			neadus.append(_("rețeaua și Wi-Fi"))
		else:
			neadus.append(_("rețeaua și Wi-Fi (nu sunt în copie)"))
	if not r.get("picon"):
		neadus.append(_("piconurile (nu sunt în copie; cele din dosarul picon de pe disc le arată imaginea direct de "
			"acolo)"))
	oferite = len(r.get("pachete_oferite") or ())
	if r.get("pachete_total"):
		neadus.append(_("pluginurile (în copie: %d; se pot instala acum: %d, din Meniu, Extensii)")
			% (r["pachete_total"], oferite))
	else:
		neadus.append(_("pluginurile (le pui din nou din Meniu, Extensii, din listă sau din fișier .ipk)"))
	neadus.append(_("skinul (skinurile altor imagini nu se potrivesc pe ecranele acestei imagini)"))
	if r.get("acces_lipsa"):
		neadus.append(_("modulele de acces %s (nu există în sursele de pachete ale imaginii; fișierele lor sunt "
			"copiate)") % ", ".join(_scurt(n) for n in r["acces_lipsa"]))
	if r.get("acces_amanate"):
		neadus.append(_("modulele de acces %s (se instalează singure la următoarea pornire a receptorului)")
			% ", ".join(_scurt(n) for n in r["acces_amanate"]))
	if not r.get("copia_acces") and not r.get("acces_copiate"):
		neadus.append(_("modulele de acces condiționat (nu sunt în copie)"))
	elif not r.get("acces_copiate"):
		neadus.append(_("fișierele modulelor de acces (nu s-au putut copia)"))
	return adus, neadus


def _scurt(nume):
	"""Display name of a package: without enigma2-plugin-<category>- (HdsImportExtra.nume_scurt)."""
	try:
		from Components.HdsImportExtra import nume_scurt
	except ImportError:
		return nume
	return nume_scurt(nume)


def text_rezumat(r):
	"""Text on the TV after import."""
	if r.get("intrerupt"):
		return _("Aducerea canalelor din altă imagine s-a oprit la o repornire a interfeței. Canalele se pot aduce "
			"oricând din Meniu, Scanare, Import canale și setări.")
	adus, neadus = parti_rezumat(r)
	if not r.get("ok") or not adus:
		randuri = [_("Fișierele copiei sunt pregătite, dar canalele nu au intrat în memoria receptorului.")
			if r.get("canale_aplicate") is False else _("Nu am adus nimic din copia altei imagini.")]
		randuri += [m for m in r.get("mesaje") or [] if m][-2:]
		randuri.append(_("Canalele se pot aduce oricând din Meniu, Scanare, Import canale și setări."))
		return "\n".join(randuri)
	return "\n".join([_("Am adus: %s.") % ", ".join(adus), _("Nu am adus: %s.") % ", ".join(neadus)]
		+ (r.get("note_tunere") or []))


def fereastra_rezumat(r):
	"""What MessageBox receives for the post-import summary: what was fetched in rows, with a sign, and what was not fetched in a note. The sentence above
	the list comes from the translation of the full text, truncated at the list's position."""
	adus, neadus = parti_rezumat(r)
	titlu = _("Setările antenei") if r.get("numai_antena") else _("Canalele din altă imagine")
	if r.get("intrerupt") or not r.get("ok") or not adus:
		return {"text": text_rezumat(r), "titlu": titlu, "fel": "avertisment"}
	semn = "\x01"
	fraza = _("Am adus: %s.") % semn
	sus = fraza.split(semn)[0].rstrip() or fraza.replace(semn, "").strip()
	nota = "\n".join([_("Nu am adus: %s.") % ", ".join(neadus)] + (r.get("note_tunere") or []))
	puncte = [t[:1].upper() + t[1:] for t in adus] + [("nota", nota)]
	return {"text": sus, "titlu": titlu, "fel": "succes", "puncte": puncte}


def text_repornire():
	"""old question text (until ANT0712A); nothing sets it anymore."""
	return _("Setările antenei intră după repornirea interfeței. Repornesc acum?")


def text_repornire_acum():
	"""ANT0712A (request, without questions): the user requested settings import, so the interface restarts automatically;
	this row states what is happening (same text as the button on the web page)."""
	return _("Interfața repornește acum, ca să intre setările antenei.")


def banda_panou(rad=None):
	"""Banner text on the web interface homepage while the question is open, otherwise empty text."""
	try:
		st = citeste_starea(rad)
	except Exception:
		return ""
	if st.get("stare") != INTREBARE:
		return ""
	if _numai_antena(st.get("sursa")):
		return _("Am găsit setările antenei în altă imagine. Alege pe pagina Import canale și setări dacă le aduc.")
	return _("Am găsit canalele și setările din altă imagine. Alege pe pagina Import canale și setări dacă le aduc.")


def stare_publica(rad=None):
	"""What the /import web page sees: status, question and source (texts only), summary (texts)."""
	st = citeste_starea(rad)
	stare = st.get("stare") or ""
	rez = {"stare": stare}
	s = st.get("sursa")
	if stare in (INTREBARE, DA, GATA) and isinstance(s, dict):
		try:
			from Components import HdsImportSurse
			rez["sursa"] = {"text": HdsImportSurse.text_sursa(s), "mediu_nume": s.get("mediu_nume", ""),
				"descriere": HdsImportSurse.descriere_sursa(s)}
		except Exception:
			rez["sursa"] = {"text": "", "mediu_nume": "", "descriere": ""}
	if stare == INTREBARE:
		rez["intrebare"] = _intrebare(s)
		rez["antene"] = _etichete_antene(st.get("antene") or [])
		rez["numai_antena"] = _numai_antena(s)
		rez["ce_se_aduce"] = "" if rez["numai_antena"] else text_ce_se_aduce()
	if st.get("numai_antena") or rez.get("numai_antena"):
		rez["titlu"] = _("Setările antenei")
		rez["progres"] = _("Se aduc setările antenei...")
	if stare == GATA and isinstance(st.get("rezumat"), dict) and not st.get("vazut_web"):
		r = st["rezumat"]
		adus, neadus = parti_rezumat(r)
		rez["rezumat"] = {"ok": bool(r.get("ok")) and bool(adus), "adus": adus, "neadus": neadus,
			"text": text_rezumat(r), "repornire": bool(r.get("repornire")),
			"note": r.get("note_tunere") or [],
			"pachete": {"oferite": r.get("pachete_oferite") or [], "fara_lista": bool(r.get("pachete_fara_lista"))}}
	return rez


def text_ce_se_aduce():
	return _("Se aduc canalele și buchetele, setările antenei, înregistrările programate, piconurile, setările "
		"generale sigure și modulele de acces (fișierele lor, copiate așa cum sunt, și modulele, instalate din nou); "
		"rețeaua și Wi-Fi numai dacă receptorul nu are deja o rețea care merge. Pluginurile copiei care sunt în "
		"sursele receptorului ți le ofer apoi. Limba rămâne cea de acum, iar skinul nu se aduce.")


def text_oferta(r):
	n = len(r.get("pachete_oferite") or ())
	return _("Pluginuri din copie care se pot instala acum: %d. Le instalez? Fiecare are întrebarea lui, ca la "
		"Extensii.") % n


def retea_merge(R=None):
	"""The receiver now has an active interface (linked and with an address) through which the default route passes: the startup
	wizard has already created a working network, and the first boot does not change it. Kernel files only, no traffic."""
	try:
		from Components import HdsRetea
		for placa in HdsRetea.adaptoare(R):
			st = HdsRetea.stareAdaptor(placa)
			if st.get("activa") and st.get("internet"):
				return True
	except Exception as eroare:
		_jurnal("starea retelei: %s" % eroare.__class__.__name__)
	return False


# ---------------------------------------------------------------- on receiver (enigma2 thread)

_SESIUNE = []    # enigma2 session, for restarting the interface from the TV response.
_VII = []        # search clock and import in progress, kept alive until the end.
_CLASA = []


def _clasa_intrebare():
	"""Question box: MessageBox with Yes/No, "Yes" selected, which closes itself (without response) when the question is
	closed from the web. The class is created at first use: nothing from enigma2 is imported when loading the file."""
	if _CLASA:
		return _CLASA[0]
	from enigma import eTimer
	from Screens.MessageBox import MessageBox

	class IntrebareAltaImagine(MessageBox):
		def __init__(self, session, sursa, antene=()):
			# Build the translated labels at display time, after the language wizard.
			complet = not _numai_antena(sursa)
			alegeri = None
			if antene:
				alegeri = [(_("Da, adu-le"), True)] if complet else [(_("Nu"), False)]
				alegeri.extend((text, "antena-%d" % i) for i, text in enumerate(_etichete_antene(antene)))
				if complet:
					alegeri.append((_("Nu"), False))
			# A custom list starts on its first row. Passing False would select the second.
			MessageBox.__init__(self, session, text_intrebare(sursa), type=MessageBox.TYPE_YESNO, list=alegeri)
			self.skinName = "MessageBox"
			self.setTitle(_("Canalele din altă imagine") if complet else _("Setările antenei"))
			self._ceas = eTimer()
			try:
				self._legatura = self._ceas.timeout.connect(self._verifica)
			except AttributeError:
				self._ceas.callback.append(self._verifica)
			self._ceas.start(1000, False)
			self.onClose.append(self._ceas.stop)

		def _verifica(self):
			if citeste_starea().get("stare") != INTREBARE:
				self._ceas.stop()
				self.close(None)

	_CLASA.append(IntrebareAltaImagine)
	return IntrebareAltaImagine


def _scoate_din_coada():
	"""Question placed in the notification queue and not yet appeared no longer appears (answered from the web). With an empty _CLASS there
	is nothing to remove: placing in the queue (_pune_intrebarea) creates the class first."""
	try:
		from Tools import Notifications
	except ImportError:
		return
	if not _CLASA:
		return
	for n in list(Notifications.notifications):
		if n[1] is _CLASA[0]:
			try:
				Notifications.notifications.remove(n)
			except ValueError:
				pass


def _pune_intrebarea(sursa, antene=()):
	from Tools import Notifications
	_scoate_din_coada()
	Notifications.AddNotificationWithCallback(_raspuns_tv, _clasa_intrebare(), sursa, antene)


def _raspuns_tv(da=None):
	if da is None:
		return    # closed from the web or upon a new search.
	ok, mesaj = raspunde(da, "televizor")
	if not ok and mesaj:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(mesaj, MessageBox.TYPE_INFO, 10, "HdsImportAltaImagine")


def _dupa_cautare(rad=None):
	"""On the enigma2 thread, at the end of the source search: choice and question, or NOTHING without a message."""
	from Components import HdsImportSurse
	st = citeste_starea(rad)
	if st.get("stare") not in DESCHISE:
		return
	# The open question remains for the chosen copy, even if another search finishes.
	sursa = st.get("sursa") if st.get("stare") == INTREBARE else None
	if not isinstance(sursa, dict):
		surse = HdsImportSurse.stare().get("surse") or []
		sursa = alege_sursa(surse)
		# Freeze the choices so a later manual scan cannot change what an answer selects.
		st["antene"] = [s for s in surse if isinstance(s, dict) and s.get("tunere_slot")]
	if sursa is None:
		_schimba(rad, stare=NIMIC, sursa=None)
		_jurnal("nicio copie a altei imagini pe stick-uri, discuri sau in alt loc al memoriei; nimic de intrebat")
		_leaga_discurile(rad)
		return
	if not scrie_starea(dict(st, stare=INTREBARE, sursa=sursa, cand=int(time.time())), rad):
		return
	_jurnal("copie a altei imagini gasita: %s (%s); intreb" % (_rel(sursa), sursa.get("mediu")))
	_pune_intrebarea(sursa, st.get("antene") or [])


def _porneste_cautarea(rad=None):
	"""Common import search and a clock waiting for its end (the search can also be started by the web page
	or the import screen: then its result is used the same way)."""
	from enigma import eTimer
	from Components import HdsImportSurse
	inceput = time.time()
	HdsImportSurse.porneste_cautarea()
	ceas = eTimer()
	pastrat = [ceas]

	def verifica():
		st = HdsImportSurse.stare()
		if st.get("cauta") or not st.get("cand"):
			if time.time() - inceput < 120:
				return
		ceas.stop()
		if pastrat[0] in _VII:
			_VII.remove(pastrat[0])
		try:
			_dupa_cautare(rad)
		except Exception as eroare:
			_jurnal("dupa cautare: %s" % eroare)

	try:
		pastrat.append(ceas.timeout.connect(verifica))
	except AttributeError:
		ceas.callback.append(verifica)
	_VII.append(ceas)
	ceas.start(500, False)


# ---------------------------------------------------------------- resumed search (state NONE, user without channels)

_DISC = {"legat": False, "ceas": None, "legatura": None, "rad": None}


def reia_cautarea(rad=None, motiv=""):
	"""In status NOTHING, as long as the user has no channels (are_canale): same search as at first boot, again (one source found =
	question; otherwise NOTHING, no message). marcheaza_cautarea does not reopen NOTHING; here it does. True if it started."""
	if citeste_starea(rad).get("stare") != NIMIC or are_canale():
		return False
	_schimba(rad, stare=CAUTA)
	_jurnal("caut din nou copia altei imagini (%s)" % motiv)
	_porneste_cautarea(rad)
	return True


def _leaga_discurile(rad=None):
	"""Status NOTHING: a stick or disk mounted later resumes the search (_la_disc). One link per process."""
	_DISC["rad"] = rad
	if _DISC["legat"]:
		return
	try:
		from Components.Harddisk import harddiskmanager
		harddiskmanager.on_partition_list_change.append(_la_disc)
		_DISC["legat"] = True
	except Exception as eroare:
		_jurnal("legatura la stickuri: %s" % eroare.__class__.__name__)


def _la_disc(actiune, partitie=None):
	"""harddiskmanager.on_partition_list_change: on a stick or disk mounted ("add"), in status NOTHING, the search starts after
	LINISTE_DISC_MS without other announcement (each stick partition has its own announcement). Do not discard."""
	if actiune != "add":
		return
	try:
		if citeste_starea(_DISC["rad"]).get("stare") != NIMIC:
			return
		if _DISC["ceas"] is None:
			from enigma import eTimer
			ceas = eTimer()
			try:
				_DISC["legatura"] = ceas.timeout.connect(_dupa_liniste)
			except AttributeError:
				ceas.callback.append(_dupa_liniste)
			_DISC["ceas"] = ceas
		_DISC["ceas"].start(LINISTE_DISC_MS, True)
	except Exception as eroare:
		_jurnal("stick montat: %s" % eroare)


def _dupa_liniste():
	try:
		from Components import HdsImportSurse
		if HdsImportSurse.stare().get("cauta"):
			# a search started before mounting the stick does not see it: after it ends, another one.
			_DISC["ceas"].start(LINISTE_DISC_MS, True)
			return
		reia_cautarea(_DISC["rad"], "stick sau disc montat")
	except Exception as eroare:
		_jurnal("cautarea la stick: %s" % eroare)


def raspunde(da, de_unde="web", rad=None):
	"""Resolve the answer against the saved offer on the main thread."""
	st = citeste_starea(rad)
	if st.get("stare") != INTREBARE:
		return False, _("Întrebarea nu mai este deschisă.")
	sursa = st.get("sursa")
	numai_antena = _numai_antena(sursa)
	if type(da) is not bool:
		sursa = next((s for i, s in enumerate(st.get("antene") or []) if da == "antena-%d" % i), None)
		if not sursa:
			return False, _("Alege Da sau Nu pentru transferul setărilor.")
		numai_antena = True
	if not da:
		if not scrie_starea(dict(st, stare=NU, cand=int(time.time())), rad):
			return False, _("Răspunsul nu s-a putut salva. Încearcă din nou.")
		_scoate_din_coada()
		_jurnal("raspunsul: nu (%s)" % de_unde)
		return True, _("Bine. Canalele se pot aduce oricând din Meniu, Scanare, Import canale și setări.")
	from Components import HdsImportSurse
	if not isinstance(sursa, dict) or not sursa_exista(sursa):
		r = {"ok": False, "mesaje": [_("Copia nu mai este pe stick sau pe disc.")]}
		_schimba(rad, stare=GATA, rezumat=fa_rezumatul(r, {}, sursa if isinstance(sursa, dict) else {}))
		_scoate_din_coada()
		_arata_rezumatul(rad)
		return False, _("Copia nu mai este pe stick sau pe disc.")
	if HdsImportSurse.ocupat():
		return False, _("Un import e deja în curs. Așteaptă să se termine.")
	alegeri = alegeri_prima(sursa, numai_antena)
	if alegeri.get("retea") and retea_merge():
		alegeri["retea"] = False
		alegeri["retea_lasata"] = True

	def la_sfarsit(rezultat):
		try:
			_dupa_import(rezultat, alegeri, sursa, rad)
		except Exception as eroare:
			_jurnal("dupa import: %s" % eroare)

	if not scrie_starea(dict(st, stare=DA, sursa=sursa, antene=[], numai_antena=numai_antena, cand=int(time.time())), rad):
		return False, _("Răspunsul nu s-a putut salva. Încearcă din nou.")
	try:
		lucrare = HdsImportSurse.porneste_importul(sursa, alegeri, la_sfarsit)
	except Exception as eroare:
		_jurnal("pornirea importului: %s" % eroare.__class__.__name__)
		scrie_starea(st, rad)
		return False, _("Transferul nu a pornit. Încearcă din nou.")
	if lucrare is None:
		scrie_starea(st, rad)
		return False, _("Un import e deja în curs. Așteaptă să se termine.")
	_scoate_din_coada()
	_jurnal("raspunsul: da (%s); importul a pornit, alegeri %s" % (de_unde,
		",".join(sorted(k for k, v in alegeri.items() if v))))
	return True, _("Se aduc setările antenei...") if numai_antena else _("Se aduc canalele și setările...")


def _dupa_import(rezultat, alegeri, sursa, rad=None, dosar_etc=None):
	r = fa_rezumatul(rezultat, alegeri, sursa, dosar_etc or CALE_ETC)
	r["numai_antena"] = isinstance(alegeri.get("tunere"), list)
	_schimba(rad, stare=GATA, rezumat=r, vazut_tv=False, vazut_web=False)
	_jurnal("importul s-a terminat: ok=%s tv=%d radio=%d buchete=%d temporizatoare=%d setari=%d" % (r["ok"], r["tv"],
		r["radio"], r["buchete"], r["temporizatoare"], r["setari"]))
	if r.get("ok") and r.get("buchete", 0) > 1:
		porneste_lista_buchetelor()
	_arata_rezumatul(rad)


def porneste_lista_buchetelor():
	"""Multiple bouquets fetched: blue button (Bouquets) opens their list, Favorites first, even
	if the "multiple bouquets" setting had been turned off manually. True if the setting changed now."""
	try:
		from Components.config import config, configfile
		if config.usage.multibouquet.value:
			return False
		config.usage.multibouquet.value = True
		config.usage.multibouquet.save()
		configfile.save()
		_jurnal("mai multe buchete aduse: lista buchetelor pornita")
		return True
	except Exception as eroare:
		_jurnal("lista buchetelor: %s" % eroare.__class__.__name__)
		return False


def _arata_rezumatul(rad=None):
	"""Summary on the TV, once; then, when antenna settings are waiting, the restart question."""
	st = citeste_starea(rad)
	r = st.get("rezumat")
	if st.get("stare") != GATA or not isinstance(r, dict) or st.get("vazut_tv"):
		return
	_schimba(rad, vazut_tv=True)
	from Tools import Notifications
	from Screens.MessageBox import MessageBox

	def repornire(*_a):
		# ANT0712A: without the "Restart now?" question: a row for a few seconds, then the interface restarts itself.
		if r.get("repornire") and r.get("ok") and _SESIUNE:
			HdsRepornireHotarata.anunta(_SESIUNE[0], 3, {"text": text_repornire_acum()}, 5)

	def dupa_oferta(da=False):
		if da and _SESIUNE:
			try:
				from Plugins.Extensions.HdsImportSetari.plugin import instaleaza_pluginuri
				instaleaza_pluginuri(_SESIUNE[0], [p[0] for p in r.get("pachete_oferite") or []], repornire)
				return
			except Exception as eroare:
				_jurnal("pluginurile: %s" % eroare.__class__.__name__)
		repornire()

	def dupa(*_a):
		if r.get("ok") and r.get("pachete_oferite"):
			Notifications.AddNotificationWithCallback(dupa_oferta, MessageBox, text_oferta(r),
				type=MessageBox.TYPE_YESNO, default=True)
		else:
			repornire()

	from Components import HdsRepornireHotarata
	if r.get("repornire") and r.get("ok"):
		HdsRepornireHotarata.tine("antena din copia altei imagini intra la repornirea interfetei")
	f = fereastra_rezumat(r)
	Notifications.AddNotificationWithCallback(dupa, MessageBox, f.pop("text"), type=MessageBox.TYPE_INFO, **f)


def ascunde_rezumatul_web(rad=None):
	st = citeste_starea(rad)
	if st.get("stare") == GATA:
		_schimba(rad, vazut_web=True)
	return True, ""


def porneste(session, rad=None):
	"""From HdsCopieSetari.porneste (after session start, from mytest.py). Do not discard."""
	try:
		del _SESIUNE[:]
		_SESIUNE.append(session)
		st = citeste_starea(rad)
		stare = st.get("stare")
		if stare in DESCHISE:
			_porneste_cautarea(rad)
		elif stare == DA:
			# interface stopped during import: written files remain, backup is in /etc/enigma2.
			_schimba(rad, stare=GATA, rezumat={"ok": False, "intrerupt": True}, vazut_tv=False, vazut_web=False)
			_arata_rezumatul(rad)
		elif stare == GATA:
			_arata_rezumatul(rad)
		elif stare == NIMIC and not are_canale():
			# stick with the copy inserted while the receiver is off has no mount announcement: a search at interface startup.
			_leaga_discurile(rad)
			reia_cautarea(rad, "pornirea interfetei")
	except Exception as eroare:
		_jurnal("pornirea: %s" % eroare)
