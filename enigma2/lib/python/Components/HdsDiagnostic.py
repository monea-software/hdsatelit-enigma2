# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDiagnostic.py: startup diagnostic. Error codes, what is shown on the TV screen (Screens/HdsPazaModel.py),
# on the web page /protection-model (paza_model_web.py) and in the text to copy, and a command for the fallback
# path in enigma2.sh, when the interface does not start.
#
# The screen appears by itself only when startup fails (model guard: different receiver or unread fingerprint). When
# the receiver starts normally, nothing extra is shown; data remains to be read anytime in the menu (System Information
# > Startup Diagnostic) and in the web interface (/protection-model).
#
# CODES (CODES): stable, a number does not change and is not reused; a new case receives a new number. Format: E and
# three digits (fits on the four-digit front display). The last two digits tell the model guard key
# (Components/HdsPazaModel.CHEI_AMPRENTA): 01 chip, 02 boxtype, 03 label, 04 hw, 05 partitions, 06 kernel, 07
# emmc. E1xx = value was read and is different from the requested one; E2xx = value could not be read (E203 and
# E207 do not exist: a missing label and an unlisted disk decide nothing). E199 = a key the table does not know yet.
# E290 = broken image rules; E291 = startup guard did not leave a verdict (status file missing). E3xx = interface
# does not start (safe mode from enigma2.sh and fallback path); E306-E308 are reserved for the fallback
# path. Main code (only one, large on screen and display): E290, then keys in order ORDINE_CHEI, then E199,
# E291 and E3xx codes. The same order is in the shell fragment from enigma2.sh, which reads the same status file.
#
# No personal data: guard fingerprint does not keep the MAC address; logs on the page pass through faraDatePersonale
# (without rows with passwords, keys or web token, masked MAC addresses, no serial numbers).
#
# File imports nothing from enigma2 on load: PC tests provide their guard module (M) and their root. Run as
# a program (python3 HdsDiagnostic.py --reserve [--lang] [--root /]) it writes diagnostic text, in the
# receiver's language, for the reserve path (on-screen image and web page without enigma2).

import os
import re
import json
import sys

def _t(text):
	return traduce(text)


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: table texts are translated upon use."""
	return text


# ------------------------------------------------------------------ codes

GRUPA_ALT_RECEPTOR = "alt-receptor"
GRUPA_NECITIT = "necitit"
GRUPA_INTERFATA = "interfata"

# (code, group, meaning); text is translated upon use.
CODURI = (
	("E101", GRUPA_ALT_RECEPTOR, N_("Procesorul receptorului nu este cel pentru care e făcut software-ul.")),
	("E102", GRUPA_ALT_RECEPTOR, N_("Driverul spune alt tip de placă decât cel pentru care e făcut software-ul.")),
	("E103", GRUPA_ALT_RECEPTOR, N_("Eticheta din memoria receptorului spune alt tip de placă.")),
	("E104", GRUPA_ALT_RECEPTOR, N_("Placa receptorului (antetul de fabrică) este alta.")),
	("E105", GRUPA_ALT_RECEPTOR, N_("Partițiile din memoria receptorului sunt așezate altfel.")),
	("E106", GRUPA_ALT_RECEPTOR, N_("Partiția nucleului sau a sistemului e în alt loc sau are altă mărime.")),
	("E107", GRUPA_ALT_RECEPTOR, N_("Memoria internă are altă mărime decât la modelul pentru care e software-ul.")),
	("E108", GRUPA_ALT_RECEPTOR, N_("The device tree identifies another receiver model.")),
	("E199", GRUPA_ALT_RECEPTOR, N_("O altă valoare a receptorului nu se potrivește.")),
	("E201", GRUPA_NECITIT, N_("Procesorul nu s-a putut citi: driverul procesorului nu s-a încărcat.")),
	("E202", GRUPA_NECITIT, N_("Tipul plăcii nu s-a putut citi: driverul plăcii nu s-a încărcat.")),
	("E204", GRUPA_NECITIT, N_("Placa nu s-a putut citi din antetul de fabrică.")),
	("E205", GRUPA_NECITIT, N_("Partițiile nu s-au putut citi din linia de pornire.")),
	("E206", GRUPA_NECITIT, N_("Partiția nucleului sau a sistemului nu s-a găsit.")),
	("E208", GRUPA_NECITIT, N_("Modelul plăcii nu s-a putut citi.")),
	("E290", GRUPA_NECITIT, N_("Semnul receptorului din software este stricat.")),
	("E291", GRUPA_NECITIT, N_("Verificarea de la pornire nu a dat niciun rezultat.")),
	("E301", GRUPA_INTERFATA, N_("Interfața a căzut de mai multe ori la pornire și a pornit în modul sigur.")),
	("E302", GRUPA_INTERFATA, N_("Interfața cade și în modul sigur.")),
	("E303", GRUPA_INTERFATA, N_("Interfața nu pornește deloc.")),
	("E304", GRUPA_INTERFATA, N_("Driverele receptorului lipsesc sau nu s-au încărcat.")),
	("E305", GRUPA_INTERFATA, N_("Interfața nu a apărut în 5 minute: s-a blocat la pornire.")),
	("E309", GRUPA_INTERFATA, N_("Interfața s-a oprit la pornire din alt motiv.")),
)
_GRUPE = dict((c, g) for c, g, _x in CODURI)
_TEXTE = dict((c, t) for c, _g, t in CODURI)

COD_ALTA_CHEIE = "E199"
COD_REGULI_STRICATE = "E290"
COD_FARA_VERDICT = "E291"
COD_MOD_SIGUR = "E301"
COD_MOD_SIGUR_CADE = "E302"

# Model guard keys in order of main code and their last two digits.
ORDINE_CHEI = ("cip", "boxtype", "model_id", "eticheta", "emmc", "hw", "partitii", "kernel")
CIFRE_CHEI = {"cip": "01", "boxtype": "02", "eticheta": "03", "hw": "04", "partitii": "05", "kernel": "06",
	"emmc": "07", "model_id": "08"}
# Keys without unread value code (missing value is inconclusive): remain E1xx. Missing board model (empty model_id) can only
# stop rules with model_id= (E208); otherwise, it is decided only after a model is read (E108).
FARA_NECITIT = ("eticheta", "emmc")

# group titles (same texts as the model guard message, Components/HdsPazaModel.mesajPornire)
TITLURI = {
	GRUPA_ALT_RECEPTOR: N_("Software pentru alt receptor"),
	GRUPA_NECITIT: N_("Receptorul nu poate fi recunoscut"),
	GRUPA_INTERFATA: N_("Interfața nu pornește"),
}
TITLU_MENIU = "Diagnosticul pornirii"

FORUM = "https://stb.hdsatelit.com/forum/"
FORUM_SCURT = "stb.hdsatelit.com/forum"
EMAIL = "contact@hdsatelit.com"
PAGINA_WEB = "/protection-model"

# Safe mode (enigma2.sh, Components/HdsModSigur.py): flag in RAM and second-stage threshold.
SEMN_MOD_SIGUR = "/tmp/hds-mod-sigur"
PRAG_MOD_SIGUR_CADE = 3
# codes left by the fallback path (tools/hds-rezerva.sh, window data in $HDS_REZERVA_DOSAR/date.txt,
# line "codes=E304 E309"), for screen and web page
FISIER_CODURI_REZERVA = "/tmp/hds-rezerva/date.txt"
# driver nodes that were missing before enigma2 ("missing=/dev/fb0" lines), written by tools/hds-rezerva.sh in
# $HDS_REZERVA_DOSAR/drivers: E304
FISIER_DRIVERE_LIPSA = "/tmp/hds-rezerva/drivere"

# QR code text size (Components/HdsQr: max 213 bytes).
MAX_QR = 200


def textCod(cod):
	"""Meaning of a code, translated ("" for unknown code)."""
	return _t(_TEXTE.get(cod, ""))


def grupaCod(cod):
	return _GRUPE.get(cod, GRUPA_ALT_RECEPTOR if (cod or "").startswith("E1") else GRUPA_NECITIT)


def titluCod(cod):
	"""Screen title for main code."""
	return _t(TITLURI[grupaCod(cod)])


def codCheie(cheie, gasit):
	"""Guard mismatch code: E1xx (read and different) or E2xx (unread); E199 for unknown key."""
	cifre = CIFRE_CHEI.get(cheie)
	if cifre is None:
		return COD_ALTA_CHEIE
	if not gasit and cheie not in FARA_NECITIT:
		return "E2" + cifre
	return "E1" + cifre


# ------------------------------------------------------------------ guard module and sources

def _m(M=None):
	if M is not None:
		return M
	from Components import HdsPazaModel
	return HdsPazaModel


def _citesteText(cale, maxim=4096):
	try:
		with open(cale, "rb") as f:
			return f.read(maxim).decode("utf-8", "replace")
	except (IOError, OSError, ValueError):
		return None


def reguliStricate(v, M=None):
	"""True when rules file exists, but is not understood (citesteReguli gives {}), or guard wrote
	rules=corrupted"""
	M = _m(M)
	reguli = v.get("reguli")
	if reguli is None or v.get("stare") == M.STARE_NU_SE_APLICA:
		return False
	return not M.reguliValide(reguli)


def coduriPaza(v, M=None):
	"""Model guard codes for a verdict (Components/HdsPazaModel.verdict()), in order of main code; []
	when receiver matches or guard does not apply."""
	M = _m(M)
	if v.get("stare") != M.STARE_NEPOTRIVIT:
		return []
	if reguliStricate(v, M):
		return [COD_REGULI_STRICATE]
	nep = dict((c, g) for c, _a, g in (v.get("nepotriviri") or []))
	rez = [codCheie(c, nep[c]) for c in ORDINE_CHEI if c in nep]
	if [c for c in nep if c not in CIFRE_CHEI]:
		rez.append(COD_ALTA_CHEIE)
	return rez or [COD_ALTA_CHEIE]


def driverePierdute(cale=None):
	"""Driver nodes that were missing before enigma2 (FISIER_DRIVERE_LIPSA), as list; [] without file"""
	text = _citesteText(cale or FISIER_DRIVERE_LIPSA, 1024) or ""
	return [r[6:].strip()[:40] for r in text.split("\n") if r.startswith("lipsa=") and r[6:].strip()][:8]


def coduriInterfata(cale_semn=None, cale_rezerva=None, mediu=None, cale_drivere=None):
	"""E3xx codes, in order of numbers: safe mode (sign in RAM or HDS_MOD_SIGUR=1 of this process), drivers
	missing before enigma2 (E304) and those left by the fallback path from enigma2.sh"""
	rez = []
	if driverePierdute(cale_drivere):
		rez.append("E304")
	mediu = os.environ if mediu is None else mediu
	semn = _citesteText(cale_semn or SEMN_MOD_SIGUR)
	if semn is not None or mediu.get("HDS_MOD_SIGUR") == "1":
		rez.append(COD_MOD_SIGUR)
		randuri = (semn or "").split("\n")
		if sum(1 for r in randuri if r.startswith("oprire=")) >= PRAG_MOD_SIGUR_CADE or \
				any(r.startswith("automat=") for r in randuri):
			rez.append(COD_MOD_SIGUR_CADE)
	text = _citesteText(cale_rezerva or FISIER_CODURI_REZERVA, 4096) or ""
	# In window data, only the codes= line (other fields are not codes); a file with a single line of codes is
	# read entirely.
	randuri = [r for r in text.split("\n") if r.startswith("coduri=")]
	if randuri:
		text = randuri[0]
	for cod in re.findall(r"\bE3[0-9]{2}\b", text):
		if cod in _TEXTE and cod not in rez:
			rez.append(cod)
	return sorted(rez)


def coduri(v, M=None, cale_semn=None, cale_rezerva=None, mediu=None, cale_drivere=None):
	"""All codes, in order of main code: model guard, guard without verdict (E291), interface (E3xx)."""
	M = _m(M)
	rez = coduriPaza(v, M)
	if v.get("stare") != M.STARE_NU_SE_APLICA and v.get("sursa") == "acum" and not reguliStricate(v, M):
		rez.append(COD_FARA_VERDICT)
	interfata = coduriInterfata(cale_semn, cale_rezerva, mediu, cale_drivere)
	# The early loader can refuse a guest before the guard writes its verdict.
	# Suppress only the secondary missing GX evidence, never a hardware mismatch.
	if "E304" in interfata and (v.get("reguli") or {}).get("machinebuild") == "spiderx4k" and \
			all(k == "model_id" and found in ("", None, "no-gx1133") for k, expected, found in v.get("nepotriviri") or ()) and \
			not reguliStricate(v, M) and "\nspx_pas=" in (_citesteText(cale_rezerva or FISIER_CODURI_REZERVA) or ""):
		rez = ["E304"]
	for cod in interfata:
		if cod not in rez:
			rez.append(cod)
	return rez


def codPrincipal(v, M=None, **k):
	"""First code (large on screen and display), or "". """
	c = coduri(v, M, **k)
	return c[0] if c else ""


# ------------------------------------------------------------------ rows

STARE_BUN = "bun"
STARE_RAU = "rau"
STARE_NECITIT = "necitit"
STARE_AVERTISMENT = "avertisment"
STARE_INFO = "info"

# Short names for TV (left column of table).
ETICHETE_TV = {
	"cip": N_("Procesor"),
	"boxtype": N_("Tip placă (driver)"),
	"model_id": N_("Modelul plăcii"),
	"eticheta": N_("Etichetă"),
	"hw": N_("Placă (HW)"),
	"emmc": N_("Memorie internă"),
	"kernel": N_("Nucleu și sistem"),
	"partitii": N_("Partiții"),
	"tunere": N_("Tunere"),
	"pornire": N_("Bootloader information"),
}
ORDINE_TV = ("cip", "boxtype", "model_id", "eticheta", "hw", "emmc", "kernel", "partitii")
# informative-only values from fingerprint (Components/HdsPazaModel.informatiiPornire, when exists): what the
# receiver loader says in /proc/cmdline and the driver
CHEI_INFORMATIVE = ("pornire_masina", "pornire_oem", "pornire_model", "ram", "tip_tunere", "chipset",
	"versiune_drivere")
MAX_VALOARE_TV = 34


def scurt(text, maxim=MAX_VALOARE_TV):
	"""Text truncated to `maxim` signs, with three dots at the end when longer"""
	text = text or ""
	return text if len(text) <= maxim else text[:maxim - 3].rstrip() + "..."


def _faraDisc(text):
	"""'mmcblk0p12 16384 KiB, mmcblk0p16' -> 'p12 16384 KiB, p16' (on TV)."""
	return re.sub(r"\bmmcblk0(p[0-9]+)", r"\1", text or "")


def _stari(v):
	nep = dict((c, g) for c, _a, g in (v.get("nepotriviri") or []))
	avert = dict((c, g) for c, _a, g in (v.get("avertismente") or []))
	return nep, avert


def pozitiiDinTabela(a):
	"""Show unique eMMC table entries, never infer which slot is running."""
	names = [name for name, size in a.get("partitii_lista") or []]
	if a.get("nand") or names.count("kernel") != 1 or names.count("system") != 1:
		return ""
	return "blkdevparts: kernel=p%d,system=p%d" % (names.index("kernel") + 1, names.index("system") + 1)


def randuri(v, M=None, tv=False):
	"""[{key, label, read, required, status, code}] for each guard key and tuner. Values are those used for
	the verdict (at boot, by guard). tv=True: short names, partitions as number and first difference
	only, kernel without disk name, truncated values."""
	M = _m(M)
	reguli = v.get("reguli") or {}
	a = v.get("amprenta") or {}
	a_v = v.get("amprenta_verdict") or a
	nep, avert = _stari(v)
	nu_se_aplica = v.get("stare") == M.STARE_NU_SE_APLICA
	etichete = M.eticheteAmprenta()
	liber = locLiber() if not nu_se_aplica else None
	rez = []
	for cheie in (ORDINE_TV if tv else tuple(M.CHEI_AMPRENTA)):
		if cheie == "emmc" and not a_v.get("emmc_kib") and M.limiteEmmc(reguli) is None:
			continue
		cerut = "" if nu_se_aplica else M.asteptat_text(reguli, cheie)
		if cheie == "emmc" and M.limiteEmmc(reguli) is None:
			cerut = ""
		citit = M.valoareGasita(a_v, cheie) if cheie in M.CHEI_AMPRENTA else ""
		if cheie in nep:
			citit = nep[cheie] or citit
		elif cheie in avert:
			citit = avert[cheie] or citit
		if cheie == "eticheta":
			cale = M.caleDinEticheta(a_v.get("eticheta"))
			if citit and cale:
				citit = "%s (%s)" % (citit, cale)
		if cheie in nep:
			stare = STARE_RAU if (nep[cheie] or cheie in FARA_NECITIT) else STARE_NECITIT
			cod = codCheie(cheie, nep[cheie])
		elif cheie in avert:
			stare, cod = STARE_AVERTISMENT, ""
		elif nu_se_aplica or (cheie in ("eticheta", "model_id", "hw") and not citit and not cerut):
			# Unread board model decides only with model_id= in rules (then it is in mismatches, E208).
			stare, cod = STARE_INFO, ""
		elif not citit:
			# Unread, but inconclusive (second stage): not shown as matching.
			stare, cod = STARE_AVERTISMENT, ""
		else:
			stare, cod = STARE_BUN, ""
		if v.get("partitii_informative") and cheie in ("kernel", "partitii"):
			cerut, stare, cod = "", STARE_INFO, ""
			if cheie == "kernel" and not citit:
				citit = pozitiiDinTabela(a_v)
		if not citit:
			citit = _t("lipsește (nu se verifică)") if cheie in ("eticheta", "model_id", "hw") and not cerut else _t("nu s-a putut citi")
		if cheie == "emmc" and liber:
			citit = _t("%(marime)s, liber %(liber)d MiB") % {"marime": citit, "liber": liber[0]}
		if tv:
			if cheie == "partitii":
				citit, cerut = _partitiiTv(M, a_v, {} if v.get("partitii_informative") else reguli,
					cheie in nep or cheie in avert, citit, cerut)
			elif cheie == "kernel":
				citit, cerut = _faraDisc(citit), _faraDisc(cerut)
			citit, cerut = scurt(citit), scurt(cerut)
		rez.append({"cheie": cheie, "eticheta": _t(ETICHETE_TV[cheie]) if tv else etichete.get(cheie, cheie),
			"citit": citit, "cerut": cerut, "stare": stare, "cod": cod})
	tunere = [M.curat(t, 40) for t in (a.get("tunere") or [])]
	if tv:
		text_tunere = scurt("%d: %s" % (len(tunere), ", ".join(tunere))) if tunere else _t("niciunul găsit")
	else:
		text_tunere = ", ".join(tunere) if tunere else _t("niciunul găsit")
	if a.get("tip_tunere") and tunere:
		text_tunere = "%s (%s)" % (text_tunere, a.get("tip_tunere"))
		if tv:
			text_tunere = scurt(text_tunere)
	rez.append({"cheie": "tunere", "eticheta": _t(ETICHETE_TV["tunere"]) if tv else _t("Tunere"),
		"citit": text_tunere, "cerut": "", "stare": STARE_INFO, "cod": ""})
	# What the receiver bootloader says (MODEL=, OEM=, mem= from /proc/cmdline), if exists.
	pornire = ", ".join(x for x in (a.get("pornire_model") or a.get("pornire_masina"), a.get("pornire_oem"),
		a.get("ram")) if x)
	if pornire:
		# Informative only: bootloader info is not compared (on Viper 4K V20 MODEL=1G, not the model name).
		rez.append({"cheie": "pornire", "eticheta": _t(ETICHETE_TV["pornire"]), "citit": scurt(pornire) if tv else
			pornire, "cerut": "", "stare": STARE_INFO, "cod": ""})
	return rez


def _partitiiTv(M, a, reguli, diferit, citit, cerut):
	"""Partitions on TV: their number and, when different, the first entry that does not match."""
	lista = a.get("partitii_lista") or []
	if not lista:
		return citit, cerut
	ceruta = M.partitiiDinReguli(reguli.get("partitions")) or [] if reguli else []
	n_citit = _t("%d partiții") % len(lista)
	n_cerut = (_t("%d partiții") % len(ceruta)) if ceruta else cerut
	# Guard requires only the first partitions (HdsPazaModel._differences): an extra one is not a mismatch.
	if ceruta and not diferit and len(lista) > len(ceruta):
		n_cerut = _t("cel puțin %s") % n_cerut
	if not diferit or not cerut:
		return n_citit, n_cerut
	try:
		loc, asteptat, gasit = M.primaDiferenta(cerut, a.get("partitii") or "")
	except Exception:
		return n_citit, n_cerut
	return (_t("locul %(loc)d: %(intrare)s") % {"loc": loc, "intrare": gasit},
		_t("locul %(loc)d: %(intrare)s") % {"loc": loc, "intrare": asteptat})


def software(v):
	"""„HD Satelit 0.6.8 for Octagon SF8008 4K UHD (sf8008)”; "" without rules."""
	reguli = v.get("reguli") or {}
	if not reguli:
		return ""
	versiune = v.get("versiune") or reguli.get("version") or "?"
	model = reguli.get("model") or "?"
	mb = reguli.get("machinebuild") or ""
	text = _t("HD Satelit %(versiune)s pentru %(model)s") % {"versiune": versiune, "model": model}
	return "%s (%s)" % (text, mb) if mb else text


# ------------------------------------------------------------------ free space and USB devices

DOSAR_USB = "/sys/bus/usb/devices"
# USB bridge of internal M.2 disk of Octagon SF8008 Supreme (same signature as OE-A layer for Supreme).
LOC_PUNTE_M2 = "1-1.4"


def locLiber(cale="/"):
	"""(free, total) in MiB for the running system, or None."""
	try:
		st = os.statvfs(cale)
	except (OSError, AttributeError):
		return None
	return (st.f_bavail * st.f_frsize // (1024 * 1024), st.f_blocks * st.f_frsize // (1024 * 1024))


def _citesteUsb(dosar, nume):
	t = _citesteText(os.path.join(dosar, nume), 64)
	return re.sub(r"[^A-Za-z0-9 ._-]", "", (t or "").strip())[:32]


def aparateUsb(dosar=None):
	"""USB devices as idVendor:idProduct (no serial numbers), max 12."""
	dosar = dosar or DOSAR_USB
	rez = []
	try:
		nume = sorted(os.listdir(dosar))
	except OSError:
		return rez
	for n in nume:
		if ":" in n:
			continue
		v, p = _citesteUsb(os.path.join(dosar, n), "idVendor"), _citesteUsb(os.path.join(dosar, n), "idProduct")
		if re.match(r"^[0-9a-fA-F]{4}$", v) and re.match(r"^[0-9a-fA-F]{4}$", p):
			rez.append("%s:%s" % (v.lower(), p.lower()))
	return rez[:12]


def discInternM2(dosar=None):
	"""True when internal M.2 disk bridge (JMicron, at USB 1-1.4) exists."""
	return "jmicron" in _citesteUsb(os.path.join(dosar or DOSAR_USB, LOC_PUNTE_M2), "manufacturer").lower()


# ------------------------------------------------------------------ texts

def rugaminte():
	return _t("Fă o poză acestui ecran și trimite-o pe forumul unde ai găsit software-ul sau la %s.") % EMAIL


def ceFaci():
	return _t("Software-ul nu scrie nimic în memoria receptorului. Pune la loc software-ul potrivit cu un stick USB, "
		"cum arată producătorul receptorului.")


def notaSlot(v):
	"""Boot slot note, only on a past multiboot boot (Components/HdsPazaModel: nota_slot)"""
	text = v.get("nota_slot")
	return _t(text) if text else ""


# ------------------------------------------------------------------ mixed startup Another
# image's tool can leave in STARTUP the kernel of one location and the system of another (Octagon SF8008 with 11 locations
# on stick, startup reports 761249 and 486541: STARTUP_6's kernel with STARTUP_9's system). With another image's
# kernel, modules don't load (without /dev/fb0 and /dev/dvb), interface doesn't start, and codes only say drivers are
# missing. pornireAmestecata says what happened, from the same data as image write guard (HdsPornireMultipla.
# startupuriCitite and locPornit): read-only, without any mounting (startup partition unmounted = nothing to say about
# locations), plus started kernel (/proc/sys/kernel/osrelease) versus folders in /lib/modules of the image. It
# is said only on proof: kernel of one location with system of another, or a kernel started without its modules
# in the image. An unclear startup (which write guard stops) gives nothing here. I use the backup page
# (tools/hds-rezerva-ecran.py), failed startup report (textComplet via --backup) and web page /protection-model.
TEXT_AMESTEC = N_("Receptorul a pornit cu nucleul locului %(nucleu)s și cu sistemul locului %(sistem)s; locul acestui software este %(sistem)s.")
TEXT_NUCLEU_STRAIN = N_("Nucleul pornit (%(pornit)s) nu este al acestui software (%(imagine)s), deci driverele nu se încarcă.")
# Only where interface works (web page /protection-model); menu cannot be opened on fallback page.
TEXT_ALEGE_LOCUL = N_("Ca să pornească normal, alege locul %(sistem)s la Meniu > Standby și repornire > Repornește în altă imagine.")
# E305 with enigma2 stopped during a read from the system USB stick (hds-rezerva.sh: root and e2_stare; TODO 24.11
# 09:02 and 16:35, E305 on Vu+ Zero 4K booted from sda1): what the user can do, on the backup page
TEXT_STICK_LENT = N_("The interface is waiting for a read from the USB stick %(disc)s: the stick is slow or has errors. Start another image or move the image to another stick.")


def _refuzaMontarea(*_a, **_k):
	"""For startupuriCitite: the unmounted boot partition is not mounted from here."""
	return None, None


def _nucleePornire(radacina=None):
	"""(running kernel, [folders in lib/modules]); ("", []) when unreadable. PC WSL kernel (emulator and
	chroot tests) belongs to no receiver: there ("", [])."""
	baza = radacina or "/"
	pornit = (_citesteText(os.path.join(baza, "proc", "sys", "kernel", "osrelease"), 256) or "").strip()
	try:
		dosar = os.path.join(baza, "lib", "modules")
		module = sorted(n for n in os.listdir(dosar) if os.path.isdir(os.path.join(dosar, n)))
	except OSError:
		module = []
	if "microsoft" in pornit.lower():
		return "", []
	return pornit[:60], _aleImaginii(baza, dosar, module)


def _aleImaginii(baza, dosar, module):
	"""The folders of lib/modules that have the drivers of the board, named by the image in etc/modules-load.d/_<board>.conf: a kernel of another
	image can have a folder there without them (H8.2H SE, reports 861172 and 491051: 4.4.35 from the internal memory, our drivers only for
	4.4.176, and the page said only that the drivers are missing). All of them when the names are not known or found nowhere."""
	try:
		conf = os.path.join(baza, "etc", "modules-load.d")
		nume = [r.strip() for f in sorted(os.listdir(conf)) if f.startswith("_") and f.endswith(".conf")
			for r in (_citesteText(os.path.join(conf, f), 4096) or "").split("\n") if r.strip() and not r.strip().startswith("#")]
		if not nume or len(module) < 2:
			return module
		primul = nume[0].replace("-", "_") + ".ko"
		au = [m for m in module if any(x.replace("-", "_").startswith(primul) for _d, _s, fis in os.walk(os.path.join(dosar, m)) for x in fis)]
		return au or module
	except OSError:
		return module


def pornireAmestecata(radacina=None, P=None):
	"""What happened at a boot with a kernel from another location, or None if nothing to report. Keys: "kernel" and
	"system" (locations, when kernel is from one location and system from another), "booted" and "image" (booted kernel
	and kernels for which image has modules, when booted kernel is not among them). Read-only, no mounting."""
	rez = {}
	pornit, module = _nucleePornire(radacina)
	try:
		with open(os.path.join(radacina or '/', 'var/run/hds-module-actualizare.json'), encoding='utf-8') as f:
			avertismente = json.loads(f.read(65536))
		if isinstance(avertismente, list):
			rez['module_actualizare'] = [x for x in avertismente[:64] if isinstance(x, dict)
				and x.get('pornit') == pornit and isinstance(x.get('cerut'), list)
				and all(isinstance(n, str) and re.match(r'^[0-9][A-Za-z0-9+._-]*$', n) for n in x['cerut'])
				and pornit not in x['cerut'] and re.match(r'^kernel-module-[a-z0-9+._-]+$', x.get('modul', ''))]
			if not rez['module_actualizare']:
				del rez['module_actualizare']
	except (OSError, ValueError, TypeError):
		pass
	if pornit and module and pornit not in module:
		rez["pornit"], rez["imagine"] = pornit, " ".join(module)[:60]
	try:
		if P is None:
			try:
				from Components import HdsPornireMultipla as P
			except ImportError:
				# PC tests with fake Components package; on receiver, module is always in image.
				return rez or None
		fisiere = P.startupuriCitite(radacina, monteaza=_refuzaMontarea)
		if fisiere:
			loc = P.locPornit(P.parametri(P.linieComanda(radacina)), fisiere)
			if loc.get("amestec"):
				rez["nucleu"], rez["sistem"] = str(loc["nucleu"][0]), str(loc["sistem"][0])
	except Exception as e:
		print("[HdsDiagnostic] pornirea amestecata nu s-a putut citi: %r" % (e,))
	return rez or None


def _formateaza(text, valori):
	try:
		return text % valori
	except (KeyError, TypeError, ValueError):
		return ""


def textePornireAmestecata(pa, interfata=True):
	"""Sentences for user (translated): what happened and location of this software, kernel without modules and, only
	when interface works, menu path to correct location; [] if no mixed boot."""
	if not pa:
		return []
	rez = []
	if pa.get("nucleu") and pa.get("sistem"):
		rez.append(_formateaza(_t(TEXT_AMESTEC), pa))
	if pa.get("pornit") and pa.get("imagine"):
		rez.append(_formateaza(_t(TEXT_NUCLEU_STRAIN), pa))
	if interfata and pa.get("sistem"):
		rez.append(_formateaza(_t(TEXT_ALEGE_LOCUL), pa))
	return [x for x in rez if x]


def datePornireAmestecata(pa):
	"""Key=value rows for us (same in any language)."""
	if not pa:
		return []
	rez = []
	if pa.get("nucleu") and pa.get("sistem"):
		rez.append("pornire_amestecata=nucleul locului %s, sistemul locului %s" % (pa["nucleu"], pa["sistem"]))
	if pa.get("pornit") and pa.get("imagine"):
		rez.append("nucleu_pornit=%s | module_imagine=%s" % (pa["pornit"], pa["imagine"]))
	for x in pa.get('module_actualizare', ()):
		rez.append('modul_actualizare=%s | nucleu_cerut=%s | nucleu_pornit=%s' %
			(x['modul'], ','.join(x['cerut']), x['pornit']))
	return rez


def textAdresa(adresa):
	if adresa:
		return _t("Toate datele, în interfața web: %s") % adresa
	return _t("Toate datele, în interfața web a receptorului, la pagina %s") % PAGINA_WEB


def textQr(adresa, v=None, M=None):
	"""QR code text: web page address (when receiver has network address), otherwise an email to us with code in
	subject; "" if it doesn't fit."""
	if adresa:
		return adresa if len(adresa.encode("utf-8")) <= MAX_QR else ""
	if v is None:
		return ""
	t = adresaMail(v, M, cu_corp=False)
	return t if len(t.encode("utf-8")) <= MAX_QR else ""


def subiect(v, M=None):
	"""“HD Satelit E102 sf8008 0.6.8” (email subject)"""
	reguli = v.get("reguli") or {}
	parti = ["HD Satelit"]
	cod = codPrincipal(v, M)
	if cod:
		parti.append(cod)
	for x in (reguli.get("machinebuild"), v.get("versiune") or reguli.get("version")):
		if x:
			parti.append(x)
	return " ".join(parti)


def _url(text):
	try:
		from urllib.parse import quote
	except ImportError:  # Python 2 (old tests).
		from urllib import quote
	return quote(text.encode("utf-8"), safe="")


def adresaMail(v, M=None, cu_corp=True, maxim=1800):
	"""mailto: to contact@hdsatelit.com with the subject and (cu_corp) basic diagnostic data"""
	t = "mailto:%s?subject=%s" % (EMAIL, _url(subiect(v, M)))
	if cu_corp:
		corp = _url("\n".join(dateCheie(v, M)) + "\n")
		while len(t) + 6 + len(corp) > maxim and "%0A" in corp:
			corp = corp[:corp.rfind("%0A", 0, len(corp) - 3) + 3]
		t += "&body=" + corp
	return t


def dateCheie(v, M=None, adresa="", radacina=None):
	"""Diagnostic "key=value" rows (same in any language, for us): codes, software,
	verdict, and read vs required values."""
	M = _m(M)
	reguli = v.get("reguli") or {}
	a = v.get("amprenta") or {}
	a_v = v.get("amprenta_verdict") or a
	toate = coduri(v, M)
	r = ["cod=%s" % (toate[0] if toate else "-"), "coduri=%s" % (" ".join(toate) or "-")]
	r.append("software=HD Satelit %s" % (v.get("versiune") or reguli.get("version") or "?"))
	if v.get("versiune_baza"):
		r.append("imagine_baza=HD Satelit %s" % v["versiune_baza"])
	r.append("model=%s" % (reguli.get("model") or "-"))
	r.append("machinebuild=%s" % (reguli.get("machinebuild") or "-"))
	r.append("stare=%s" % v.get("stare", ""))
	r.append("treapta=%s" % v.get("treapta", 1))
	r.append("sursa=%s" % v.get("sursa", ""))
	nep, avert = _stari(v)
	for cheie in M.CHEI_AMPRENTA:
		gasit = nep.get(cheie) if cheie in nep else avert.get(cheie) if cheie in avert else M.valoareGasita(a_v, cheie)
		semn = "NU" if cheie in nep else "avertisment" if cheie in avert else "da"
		r.append("%s=%s | cerut=%s | potrivit=%s" % (cheie, gasit or "-", M.asteptat_text(reguli, cheie) or "-", semn))
		# BTS1212N (forum 829 #6287, H9.2H SE from slot 4): on multiboot the kernel row shows the booted slot, and requested=
		# remains the base slot kernel of the model (the partition by which the receiver is recognized, intentional); the verdict
		# is taken from the partition table, not the booted slot. The row below states this, so the two do not appear as a mistake.
		# On the real path (boot guard verdict) kernel= comes from the guard's kernel_text, so the sign is the multiboot boot
		# (partitii_informative or multiboot fingerprint), not the equality of the texts.
		if cheie == "kernel" and (v.get("partitii_informative") or a_v.get("multiboot")):
			layout = pozitiiDinTabela(a_v) if not gasit and v.get("partitii_informative") else ""
			if layout:
				r.append("kernel_tabela=" + layout)
			else:
				r.append("kernel_nota=citit = slotul pornit; cerut = slotul de baza al modelului (verdictul din tabela de partitii)")
	if a_v.get("partitii"):
		r.append("partitii_citite=%s" % a_v.get("partitii"))
	if reguli.get("partitions"):
		r.append("partitii_cerute=%s" % reguli.get("partitions"))
	gpt = a.get("gpt_runtime") or {}
	if gpt:
		r.append("gpt_runtime=%s" % ("confirmat" if gpt.get("runtime_verified") else "neconfirmat"))
		for key in ("error", "disk", "kernel", "root", "subdir"):
			if gpt.get(key):
				r.append("gpt_%s=%s" % (key, M.curat(str(gpt[key]), 80)))
		for part in gpt.get("partitions", []):
			r.append("gpt_partitie=%s start=%s sectoare=%s eticheta=%s" % (
				part["device"], part["start_sectors"], part["size_sectors"], part["label"] or "-"))
	for cheie, nume in (("eticheta", "eticheta_bruta"), ("board_revision", "board_revision"), ("dt", "dt")):
		if a.get(cheie):
			r.append("%s=%s" % (nume, M.curat(a.get(cheie), 120)))
	r.append("tunere=%s" % (", ".join(a.get("tunere") or []) or "-"))
	for cheie in CHEI_INFORMATIVE:
		if a.get(cheie):
			r.append("%s=%s" % (cheie, M.curat(str(a.get(cheie)), 80)))
	lipsa = driverePierdute()
	if lipsa:
		r.append("drivere_lipsa=%s" % " ".join(lipsa))
	liber = locLiber()
	if liber:
		r.append("loc_liber=%d MiB din %d MiB (/)" % liber)
	usb = aparateUsb()
	if usb:
		r.append("usb=%s" % " ".join(usb))
		r.append("disc_intern_m2=%s" % ("da" if discInternM2() else "nu"))
	try:
		r.append("nucleu=%s" % M.curat(os.uname()[2], 60))
	except Exception:
		pass
	if adresa:
		r.append("adresa=%s" % adresa)
	if reguli.get("machinebuild") in ("zgemmah82hplus", "zgemmah8se", "viper4k"):
		try:
			from Components.HdsAfisajDetectie import diagnostic
			panou = diagnostic(radacina or "/")
			r.append("panou_noduri=%s" % (" ".join(panou["nodes"]) or "-"))
			for fb in panou["framebuffers"]:
				r.append("panou_fb%d=bpp:%s stride:%s virtual:%s driver:%s" % (
					fb["fb"], fb["bpp"], fb["stride"], fb.get("virtual", "-"), fb.get("driver", "-")))
			r.append("panou_abi=neconfirmat")
		except (ImportError, OSError) as e:
			r.append("panou_diagnostic=%s" % type(e).__name__)
	return r


def textComplet(v, M=None, adresa="", jurnale_=None, radacina=None, interfata=True):
	"""Text to copy (Copy all button, /protection-model/text): title, codes with their meaning, mixed boot
	(pornireAmestecata; menu path only with `interfata`), request, then key=value rows and, if data
	exists, logs"""
	M = _m(M)
	toate = coduri(v, M)
	titlu = titluCod(toate[0]) if toate else _t(TITLU_MENIU)
	r = ["HD Satelit: %s" % _t(TITLU_MENIU), titlu]
	for cod in toate:
		r.append("%s: %s" % (cod, textCod(cod)))
	pa = pornireAmestecata(radacina) if v.get("stare") != getattr(M, "STARE_NU_SE_APLICA", "nu-se-aplica") else None
	r.extend(textePornireAmestecata(pa, interfata))
	if v.get("stare") == M.STARE_NEPOTRIVIT and toate[:1] != ["E304"]:
		a = v.get("amprenta_verdict") or v.get("amprenta") or {}
		r.append(M.textPentru(v.get("reguli") or {}, v.get("versiune")))
		r.append(M.textAlTau(a, v.get("reguli"), v.get("nepotriviri")))
		pagina = M.paginaModel(a)
		if pagina:
			r.append(pagina)
	if toate:
		r.append(rugaminte())
		r.append(_t("Forumul: %s") % FORUM)
	if notaSlot(v):
		r.append(notaSlot(v))
	r.append("")
	r.extend(dateCheie(v, M, adresa, radacina))
	r.extend(datePornireAmestecata(pa))
	for titlu_j, text_j in jurnale_ or []:
		r.append("")
		r.append("----- %s -----" % titlu_j)
		r.append(text_j.rstrip("\n"))
	return "\n".join(r) + "\n"


# ------------------------------------------------------------------ logs (only on receiver stopped by guard)

MAX_RANDURI_JURNAL = 40
MAX_RANDURI_RAPORT = 30
MAX_OCTETI_JURNAL = 64 * 1024
MAX_OCTETI_RAPORT = 512 * 1024
JURNAL_CADERI = "/home/root/logs/hds-caderi.log"
DOSAR_CADERI = "/home/root/logs"
ASCUNS = "<ascuns>"
ADRESA_ASCUNSA = "<adresa ascunsa>"
# Any address with scheme (http://, rtsp://, and encoded form http%3a// from service references), full.
_URL = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*(?:://|%3[Aa]//|%3[Aa]%2[Ff]%2[Ff])[^\s\"'<>]*")
# user:password@host without scheme.
_CU_PAROLA = re.compile(r"[^\s/:@\"'<>]+:[^\s/@\"'<>]*@[^\s/\"'<>]+")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# MAC addresses: with separators, and 12 hex digits near mac/ether/hwaddr/bdaddr.
_MAC = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{2}([:-])[0-9A-Fa-f]{2}(?:\1[0-9A-Fa-f]{2}){4}(?![0-9A-Fa-f])")
_MAC_LIPIT = re.compile(r"((?:mac|ether|hwaddr|bdaddr|address)[^0-9A-Za-z]{0,3})[0-9A-Fa-f]{12}(?![0-9A-Fa-f])", re.I)
# IPv6 (full, or shortened with ::; fe80:: addresses contain MAC inside).
_IPV6 = re.compile(r"(?<![0-9A-Za-z:])(?:(?:[0-9A-Fa-f]{1,4}:){5,7}[0-9A-Fa-f]{1,4}|"
	r"[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,6}::(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,6})?|"
	r"::[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,6})(?![0-9A-Za-z:])")
# Long strings of hex digits (keys, control words, serials, checksums).
_HEXA_LUNG = re.compile(r"(?<![0-9A-Za-z])[0-9A-Fa-f]{16,}(?![0-9A-Za-z])")
# Rows removed entirely: passwords, keys, token, users, Wi-Fi networks, serials, CAM keys.
_RAND_SCOS = re.compile(r"pass(word|wd)?|parol|token|jeton|secret|\bkey|cheie|psk|\bpin\b|auth|user|login|"
	r"utilizator|ssid|wpa|wifi|wlan.*(essid|network)|serial|\bS/N\b|\bsn\s*[=:]|cpuid|chipid|chip_id|die.?id|\buuid\b|"
	r"\bcid\b|\bcw\b|control.?word|\bbiss|\becm\b|\bemm\b|cookie|session", re.I)
# UUID=<value> and PARTUUID=<value> (hex digits and hyphens, with or without quotes): only the value is hidden, the row remains
# (root on stick stays as root=UUID=... in the kernel line, in STARTUP and in blkid); _RAND_SCOS then looks at the rest of
# the row, so any other kind of uuid is removed as before, same for a value that continues after the hex digits (only part of
# it would have been hidden). Same rule in tools/hds-raport.sh.in (rp_filtru).
_UUID_VALOARE = re.compile(r"uuid=\"?[0-9a-f][0-9a-f-]*\"?", re.I)
_UUID_ASCUNS = "UUID=" + ASCUNS
_UUID_LIPIT = re.compile(re.escape(_UUID_ASCUNS) + r"[a-z0-9_.-]", re.I)
_NUCLEU = re.compile(r"error|fail|unknown symbol|disagrees|version magic|invalid|not found|hi_|hi-|dvb|frontend|"
	r"tuner|insmod|modprobe|oops|panic|segfault|enigma2|demod|\blnb\b|\bi2c(?:[-_ ]?\d+)?\b", re.I)
# Drivers may log just the chip ID during early probing. A match does not imply a successful attach.
CIP_TUNER = re.compile(r"(?<![a-z0-9])(?:avl\d{2}[\dx]{2}|tps65235|mxl\d{3}|si21\d{2}|rda5815|av2018)(?![a-z0-9])", re.I)


def faraDatePersonale(text):
	"""Text suitable for a public forum: exclude lines with passwords, keys, web tokens, usernames, Wi-Fi networks,
	serial numbers, or CAM keys; mask all URLs, user:password@ strings, e-mails, and full IPv6 addresses; mask MAC
	addresses; mask long hexadecimal strings."""
	randuri_ = []
	for rand in (text or "").split("\n"):
		rand = _UUID_VALOARE.sub(_UUID_ASCUNS, rand)
		if _UUID_LIPIT.search(rand) or _RAND_SCOS.search(rand.replace(_UUID_ASCUNS, "")):
			continue
		rand = _URL.sub(ADRESA_ASCUNSA, rand)
		rand = _CU_PAROLA.sub(ADRESA_ASCUNSA, rand)
		rand = _EMAIL.sub(ASCUNS, rand)
		rand = _MAC.sub("xx:xx:xx:xx:xx:xx", rand)
		rand = _MAC_LIPIT.sub(lambda m: m.group(1) + "xxxxxxxxxxxx", rand)
		rand = _IPV6.sub(ASCUNS, rand)
		rand = _HEXA_LUNG.sub(ASCUNS, rand)
		randuri_.append(rand)
	text = "\n".join(randuri_)
	try:
		from Components.HdsModSigur import _faraSecrete
		text = _faraSecrete(text)
	except Exception:
		pass
	return text


def _citesteCoada(cale, octeti):
	try:
		if os.path.islink(cale):
			return None
		marime = os.path.getsize(cale)
		with open(cale, "rb") as f:
			if marime > octeti:
				f.seek(marime - octeti)
			date = f.read(octeti)
	except (IOError, OSError):
		return None
	return date.decode("utf-8", "replace").replace("\r", "")


def _citesteInceput(cale, octeti):
	try:
		if os.path.islink(cale):
			return None
		with open(cale, "rb") as f:
			date = f.read(octeti)
	except (IOError, OSError):
		return None
	return date.decode("utf-8", "replace").replace("\r", "")


def _coada(cale, n=MAX_RANDURI_JURNAL):
	text = _citesteCoada(cale, MAX_OCTETI_JURNAL)
	if text is None:
		return None
	return "\n".join(text.rstrip("\n").split("\n")[-n:])


def _ultimaCadere(dosar):
	try:
		nume = [n for n in os.listdir(dosar) if n.startswith("enigma2_crash_") and n.endswith(".log")]
	except OSError:
		return None
	cai = [os.path.join(dosar, n) for n in nume if not os.path.islink(os.path.join(dosar, n))]
	if not cai:
		return None
	return max(cai, key=lambda c: (os.path.getmtime(c), c))


def ultimaEroare(text, n=MAX_RANDURI_RAPORT):
	"""From the error report: only the enigma2 log (excluding file checksums and package lists from bsod.cpp reports,
	Components/HdsModSigur.textBrutRaport), followed by the last Traceback leading to the error; exclude Traceback, use
	the last lines of the log. Maximum n lines."""
	if "<enigma2crashlog>" in (text or ""):
		try:
			from Components.HdsModSigur import textBrutRaport
			text = textBrutRaport(text)
		except Exception:
			return ""
	randuri_ = (text or "").rstrip("\n").split("\n")
	inceput = None
	for i, rand in enumerate(randuri_):
		if "Traceback (most recent call last)" in rand:
			inceput = i
	if inceput is None:
		return "\n".join(randuri_[-n:])
	bloc = [randuri_[inceput]]
	for rand in randuri_[inceput + 1:]:
		bloc.append(rand)
		if re.match(r"^[ <0-9.>]*[A-Za-z_][A-Za-z0-9_.]*(Error|Exception|Exit|Interrupt|Warning)\b", rand):
			break
	return "\n".join(bloc[-n:])


def _nucleu(n=MAX_RANDURI_JURNAL):
	"""Keep early tuner clues alongside recent errors within the existing line budget."""
	try:
		import subprocess
		p = subprocess.Popen(["dmesg"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
		iesire, _e = p.communicate()
	except Exception:
		return None
	randuri_ = []
	primele = {}
	for rand in iesire.decode("utf-8", "replace").splitlines():
		cip = CIP_TUNER.search(rand)
		if cip:
			primele.setdefault(cip.group().upper(), len(randuri_))
		elif not _NUCLEU.search(rand):
			continue
		randuri_.append(rand)
	# Reserve up to four lines without duplicating matches already present in the tail.
	inceput = []
	for i in primele.values():
		if len(inceput) >= min(4, n // 2) or i >= len(randuri_) - n + len(inceput):
			break
		inceput.append(i)
	coada = randuri_[-(n - len(inceput)):] if n > 0 else []
	return "\n".join([randuri_[i] for i in inceput] + coada)


def jurnale(dosar=None, cale_caderi=None, cu_nucleu=True):
	"""[(title, text)]: interface stops (hds-caderi.log), last error from the last error report and kernel
	rows about drivers, each only the end and passed through faraDatePersonale. Only for the receiver stopped
	by the guard (no browser can be associated there, so /logs-* cannot be opened)."""
	rez = []
	t = _coada(cale_caderi or JURNAL_CADERI)
	if t:
		rez.append((_t("Opririle interfeței"), faraDatePersonale(t)))
	c = _ultimaCadere(dosar or DOSAR_CADERI)
	if c:
		t = ultimaEroare(_citesteInceput(c, MAX_OCTETI_RAPORT) or "")
		if t:
			rez.append((_t("Ultima eroare a interfeței") + " (%s)" % os.path.basename(c), faraDatePersonale(t)))
	if cu_nucleu:
		t = _nucleu()
		if t:
			rez.append((_t("Nucleul: driverele și erorile"), faraDatePersonale(t)))
	return rez


# ------------------------------------------------------------------ backup path (without enigma2)

CALE_SETARI = "/etc/enigma2/settings"
DOSAR_PO = "/usr/share/enigma2/po"
LIMBI = ('ar', 'bg', 'ca', 'cs', 'da', 'de', 'el', 'en', 'es', 'et', 'fi', 'fr', 'fy', 'hr', 'hu', 'is', 'it', 'ka', 'lt', 'lv', 'nl', 'no', 'pl', 'pt', 'ro', 'ru', 'sk', 'sl', 'sq', 'sr', 'sv', 'tr', 'uk', 'uz', 'zh')


def _codLimba(valoare):
	valoare = str(valoare or "").strip()
	if not re.fullmatch(r"[A-Za-z]{2,3}(?:[_-][A-Za-z0-9-]+)?", valoare):
		return "en"
	limba = re.split("[_-]", valoare, maxsplit=1)[0].lower()
	return limba if limba in LIMBI else "en"


def _limbaSetari(cale=None):
	text = _citesteText(CALE_SETARI if cale is None else cale, 1 << 20) or ""
	valoare = ""
	for rand in text.splitlines():
		if rand.startswith("config.osd.language="):
			valoare = rand.split("=", 1)[1]
	return _codLimba(valoare)


# English texts remain available even without .mo files.
TEXTE_ENGLEZA = {
	"%(ce)s: așteptat %(asteptat)s, dar nu s-a putut citi.": "%(ce)s: expected %(asteptat)s, but it could not be read.",
	"%(ce)s: așteptat %(asteptat)s, găsit %(gasit)s.": "%(ce)s: expected %(asteptat)s, found %(gasit)s.",
	"%(ce)s: pe locul %(loc)d așteptat %(asteptat)s, găsit %(gasit)s.": "%(ce)s: at position %(loc)d expected %(asteptat)s, found %(gasit)s.",
	"%(marime)s, liber %(liber)d MiB": "%(marime)s, %(liber)d MiB free",
	"%d partiții": "%d partitions",
	"Acest software (HD Satelit %(versiune)s) este pentru receptorul %(model)s (placa %(hw)s, procesor %(cip)s).": "This software (HD Satelit %(versiune)s) is for the %(model)s receiver (board %(hw)s, processor %(cip)s).",
	"Acest software este pentru receptorul %(model)s (placa %(hw)s, procesor %(cip)s).": "This software is for the %(model)s receiver (board %(hw)s, processor %(cip)s).",
	"Acest software nu spune pentru ce receptor este făcut, deci poate fi pentru alt tip de receptor. Software-ul HD Satelit spune asta de la versiunea 0.1.6; o versiune mai veche sau o imagine de la altcineva se instalează numai cu un stick USB, cum arată producătorul receptorului.": "This software does not say which receiver it is made for, so it may be for a different type of receiver. HD Satelit software includes this information from version 0.1.6 onwards; an older version or an image from someone else can only be installed using a USB stick, following the receiver manufacturer's instructions.",
	"Acum toate valorile se potrivesc.": "All values match now.",
	"Alte coduri: %s.": "Other codes: %s.",
	"Urmează instrucțiunile producătorului pentru recuperarea receptorului.": "Follow the manufacturer's instructions for receiver recovery.",
	"Ca să nu strice receptorul, software-ul nu scrie nimic în memoria lui și nu pornește mai departe.": "So as not to damage the receiver, the software writes nothing to its memory and does not start any further.",
	"Cerut de software": "Required by the software",
	"Citit pe receptor": "Read on the receiver",
	"Cod": "Code",
	"Coduri:": "Codes:",
	"Da": "Yes",
	"Dacă nu se schimbă nimic, aici apare în curând codul de diagnostic.": "If nothing changes, the diagnostic code appears here soon.",
	"Se termină actualizarea software…": "Finishing the software update…",
	"Receptorul a pornit cu nucleul locului %(nucleu)s și cu sistemul locului %(sistem)s; locul acestui software este %(sistem)s.":
		"The receiver started with the kernel of slot %(nucleu)s and the system of slot %(sistem)s; the slot of this software is %(sistem)s.",
	"Nucleul pornit (%(pornit)s) nu este al acestui software (%(imagine)s), deci driverele nu se încarcă.":
		"The running kernel (%(pornit)s) is not the one of this software (%(imagine)s), so the drivers do not load.",
	"Ca să pornească normal, alege locul %(sistem)s la Meniu > Standby și repornire > Repornește în altă imagine.":
		"To start normally, choose slot %(sistem)s in Menu > Standby and restart > Restart into another image.",
	"Nu opri receptorul. Pe un stick USB poate dura câteva minute; interfața pornește singură la sfârșit.":
		"Do not turn the receiver off. On a USB stick this can take a few minutes; the interface starts by itself at the end.",
	"Datele despre receptor din acest software sunt stricate sau de altă versiune, deci nu se poate verifica pentru ce receptor este.": "The receiver data in this software is damaged or from another version, so we cannot check which receiver it is for.",
	"De obicei pornirea durează sub un minut.": "The start usually takes less than a minute.",
	"Detalii": "Details",
	"Diagnosticul pornirii": "Startup diagnostics",
	"Driverele receptorului lipsesc sau nu s-au încărcat.": "The receiver's drivers are missing or did not load.",
	"Driverul plăcii nu s-a încărcat, deci tipul plăcii nu s-a putut citi și nu se poate dovedi că acest software este pentru el.": "The board driver was not loaded, so the board type could not be read and it cannot be proven that this software is for it.",
	"Driverul spune alt tip de placă decât cel pentru care e făcut software-ul.": "The driver reports a different board type from the one the software is made for.",
	"Eticheta din memoria receptorului spune alt tip de placă.": "The label in the receiver's memory names another board type.",
	"Eticheta din memoria receptorului: %s": "Label in the receiver's memory: %s",
	"Etichetă": "Label",
	"Fișierele software-ului s-au schimbat după verificare. Verifică-l din nou.": "The software files changed after the check. Check it again.",
	"Forumul: %s": "Forum: %s",
	"Fă o poză acestui ecran și trimite-o pe forumul unde ai găsit software-ul sau la %s.": "Take a photo of this screen and send it to the forum where you found the software or to %s.",
	"Fă o poză acestui ecran și trimite-o pe forumul unde ai găsit software-ul sau la contact@hdsatelit.com.": "Take a photo of this screen and send it to the forum where you found the software or to contact@hdsatelit.com.",
	"HD Satelit %(versiune)s pentru %(model)s": "HD Satelit %(versiune)s for %(model)s",
	"HD Satelit pornește…": "HD Satelit is starting…",
	"Imaginea pentru receptorul tău și pașii de instalare: %s": "The image for your receiver and installation steps: %s",
	"Interfața a căzut de mai multe ori la pornire și a pornit în modul sigur.": "The interface crashed several times at startup and started in safe mode.",
	"Interfața cade și în modul sigur.": "The interface crashes in safe mode too.",
	"Interfața nu a apărut în 5 minute: s-a blocat la pornire.": "The interface did not appear within 5 minutes: it got stuck at startup.",
	"Interfața nu pornește": "The interface does not start",
	"Interfața nu pornește deloc.": "The interface does not start at all.",
	"Interfața s-a oprit la pornire din alt motiv.": "The interface stopped at startup for another reason.",
	"Interfața se încearcă din nou peste %d minute.": "The interface is tried again in %d minutes.",
	"Memoria internă (eMMC)": "Internal memory (eMMC)",
	"Memoria internă are altă mărime decât la modelul pentru care e software-ul.": "The internal memory has a different size from the model the software is for.",
	"Memorie internă": "Internal memory",
	"Model (încărcător)": "Model (bootloader)",
	"Modelul plăcii": "Board model",
	"Modelul plăcii nu s-a putut citi.": "The board model could not be read.",
	"Model neconfirmat: software pentru testeri": "Unconfirmed model: software for testers",
	"Modelul acesta nu este încă confirmat pe un receptor adevărat. Software-ul pornește, dar e numai pentru testeri: trimite-ne valorile de mai jos sau fișa receptorului, ca să îl putem confirma.": "This model is not yet confirmed on a real receiver. The software starts, but it is only for testers: send us the values below or the receiver sheet, so we can confirm it.",
	"Nu": "No",
	"Nu am putut citi procesorul sau partițiile receptorului, deci nu se poate dovedi că acest software este pentru el.": "The processor or the partitions of the receiver could not be read, so it cannot be proven that this software is for it.",
	"Nu s-a instalat nimic pe receptor.": "Nothing has been installed on the receiver.",
	"Nucleu și sistem": "Kernel and system",
	"Nucleul: driverele și erorile": "Kernel: drivers and errors",
	"O altă valoare a receptorului nu se potrivește.": "Another value of the receiver does not match.",
	"OK sau EXIT închide fereastra.": "OK or EXIT closes the window.",
	"Opririle interfeței": "Interface stops",
	"Partiția nucleului sau a sistemului e în alt loc sau are altă mărime.": "The kernel or system partition is in another place or has another size.",
	"Partiția nucleului sau a sistemului nu s-a găsit.": "The kernel or system partition was not found.",
	"Partiții": "Partitions",
	"Partițiile din memoria receptorului sunt așezate altfel.": "The partitions in the receiver's memory are laid out differently.",
	"Pagina receptorului tău": "Your receiver's page",
	"Partițiile din memorie": "Partitions in memory",
	"Partițiile nu s-au putut citi din linia de pornire.": "The partitions could not be read from the boot command line.",
	"Partițiile nucleului și ale sistemului": "Kernel and system partitions",
	"Pasul pornirii: %s": "Start step: %s",
	"Paza de model nu se aplică aici": "The model guard does not apply here",
	"Placa (antetul partiției deviceinfo)": "Board (header of the deviceinfo partition)",
	"Placa nu s-a putut citi din antetul de fabrică.": "The board could not be read from the factory header.",
	"Placa receptorului (antetul de fabrică) este alta.": "The receiver's board (factory header) is a different one.",
	"Placă (HW)": "Board (HW)",
	"Pornirea a reușit. Câteva valori diferă de cele așteptate: modelul nu este încă confirmat.": "The start succeeded. Some values differ from the expected ones: the model is not confirmed yet.",
	"Pornirea a reușit: receptorul se potrivește cu software-ul.": "The start succeeded: the receiver matches the software.",
	"Pornirea durează mai mult decât de obicei…": "The start takes longer than usual…",
	"Pornirea s-a oprit înainte de interfață, la pasul arătat pe afișaj.": "The start stopped before the interface, at the step shown on the display.",
	"Procesor": "Processor",
	"Procesorul": "Processor",
	"Procesorul nu s-a putut citi: driverul procesorului nu s-a încărcat.": "The processor could not be read: the processor driver did not load.",
	"Procesorul receptorului nu este cel pentru care e făcut software-ul.": "The receiver's processor is not the one the software is made for.",
	"Pune la loc software-ul potrivit cu un stick USB, cum arată producătorul receptorului (la Amiko: Maintenance Mode).": "Put the right software back with a USB stick, as the receiver's manufacturer describes (on Amiko: Maintenance Mode).",
	"Pune la loc software-ul potrivit cu un stick USB, cum arată producătorul receptorului (la Octagon: ține apăsat Standby pe receptor la pornire, apoi Recovery From USB).": "Put the right software back with a USB stick, as the receiver's manufacturer describes (on Octagon: hold Standby on the receiver while switching on, then Recovery From USB).",
	"Pune la loc software-ul potrivit cu un stick USB, cum arată producătorul receptorului (la Uclan Ustym 4K PRO: butonul RECOVERY din spate).": "Put the right software back with a USB stick, as the receiver manufacturer describes (on Uclan Ustym 4K PRO: the rear RECOVERY button).",
	"Receptorul acesta se potrivește: procesorul, placa și partițiile sunt cele cerute de software.": "This receiver matches: the processor, the board and the partitions are the ones the software requires.",
	"Receptorul este cel potrivit": "This is the right receiver",
	"Verifică modelul GigaBlue": "Check the GigaBlue model",
	"La pornire apare %s. Imaginea pentru %s folosește alt driver de satelit. Alege imaginea pentru modelul de pe etichetă.":
		"The receiver reports %s at startup. The image for %s uses a different satellite driver. Choose the image for the model on the label.",
	"Receptorul nu poate fi recunoscut": "The receiver cannot be recognized",
	"Receptorul tău: %(model)s, placa %(hw)s, procesor %(cip)s.": "Your receiver: %(model)s, board %(hw)s, processor %(cip)s.",
	"Semnul receptorului din software este stricat.": "The receiver mark in the software is damaged.",
	"Software pentru alt receptor": "Software for another receiver",
	"Software-ul care rulează nu are semnul receptorului (de exemplu în emulatorul de pe calculator), deci paza de model nu verifică nimic.": "The running software has no receiver mark (for example in the emulator on the computer), so the model guard checks nothing.",
	"Software-ul este stricat sau schimbat: %s nu are suma de control așteptată. Copiază-l din nou pe stick.": "The software is damaged or changed: %s does not have the expected checksum. Copy it to the stick again.",
	"Software-ul este stricat sau schimbat: %s nu au suma de control așteptată. Copiază-l din nou pe stick.": "The software is damaged or changed: %s do not have the expected checksum. Copy it to the stick again.",
	"Software-ul nu scrie nimic în memoria receptorului. Pune la loc software-ul potrivit cu un stick USB, cum arată producătorul receptorului.": "The software writes nothing to the receiver's memory. Put the right software back with a USB stick, as the receiver's manufacturer describes.",
	"Software-ul nu se poate instala": "The software cannot be installed",
	"Săgețile sus și jos aleg, OK confirmă, EXIT înseamnă Nu.": "Use the up and down arrows to choose, OK to confirm, EXIT means No.",
	"Tip placă (driver)": "Board type (driver)",
	"Tipul plăcii din eticheta receptorului": "Board type in the receiver label",
	"Tipul plăcii nu s-a putut citi: driverul plăcii nu s-a încărcat.": "The board type could not be read: the board driver did not load.",
	"Tipul plăcii spus de driver": "Board type reported by the driver",
	"Toate datele, de copiat, din calculator sau telefon:": "All the data, to copy, from a computer or phone:",
	"Toate datele, în interfața web a receptorului, la pagina %s": "All the data, in the receiver's web interface, on the page %s",
	"Toate datele, în interfața web: %s": "All the data, in the web interface: %s",
	"Tunere": "Tuners",
	"Ultima eroare a interfeței": "Last interface error",
	"Verificarea de la pornire nu a dat niciun rezultat.": "The check at startup gave no result.",
	"cel mult %s": "at most %s",
	"cel puțin %s": "at least %s",
	"lipsește (nu se verifică)": "missing (not checked)",
	"locul %(loc)d: %(intrare)s": "place %(loc)d: %(intrare)s",
	"model necunoscut": "unknown model",
	"necunoscut": "unknown",
	"necunoscută": "unknown",
	"niciunul găsit": "none found",
	"nimic": "nothing",
	"nu s-a putut citi": "could not be read",
	"nu se poate instala: este pentru alt tip de receptor": "cannot be installed: it is for another type of receiver",
	"nu se poate instala: fișierele sunt stricate": "cannot be installed: the files are damaged",
	"nu se poate instala: fișierele sunt stricate sau schimbate": "cannot be installed: the files are damaged or changed",
	"nu se poate instala: poate fi pentru alt tip de receptor": "cannot be installed: it may be for another type of receiver",
	"nu se poate instala: receptorul nu se poate verifica": "cannot be installed: the receiver cannot be checked",
	"pentru acest receptor, se verifică la OK": "for this receiver, checked at OK",
	"un receptor %(tip)s (de exemplu %(model)s)": "a %(tip)s receiver (for example %(model)s)",
	"un receptor %s": "a %s receiver",
	"un receptor cu memoria internă mai mare": "a receiver with a larger internal memory",
	"un receptor cu memoria internă mai mare (de exemplu %s)": "a receiver with a larger internal memory (for example %s)",
	"un receptor cu memoria internă mai mică": "a receiver with a smaller internal memory",
	"un receptor cu memoria internă mai mică (de exemplu %s)": "a receiver with a smaller internal memory (for example %s)",
}

TEXT_SLOT_NECITIT = N_("The boot slot could not be read; partitions do not block startup.")
TEXT_SLOT_CITIT = N_("Boot partitions read from the running slot; they do not identify the receiver.")
TEXTE_ROMANA = {
	TEXT_SLOT_NECITIT: "Slotul de pornire nu s-a putut citi; partițiile nu opresc pornirea.",
	TEXT_SLOT_CITIT: "Partițiile sunt citite din slotul pornit; ele nu identifică receptorul.",
	TEXT_STICK_LENT: "Interfața așteaptă o citire de pe stickul USB %(disc)s: stickul e lent sau are erori. Pornește altă imagine sau mută imaginea pe alt stick.",
	"The device tree identifies another receiver model.": "Arborele dispozitivelor arată alt model de receptor.",
	"This receiver matches the hardware required by the software.": "Receptorul acesta are componentele cerute de software.",
}


def _traducator(limba, dosar_po=DOSAR_PO):
	"""Catalog of the chosen language, with English as a fallback for missing or untranslated text."""
	limba = _codLimba(limba)
	if limba == "ro":
		return lambda text: TEXTE_ROMANA.get(text, text)
	catalog = None
	try:
		import gettext
		catalog = gettext.translation("enigma2", dosar_po, languages=[limba]).gettext
	except Exception:
		pass

	def tr(text):
		tradus = catalog(text) if catalog else text
		return tradus if tradus and tradus != text else TEXTE_ENGLEZA.get(text, text)
	return tr


def limbaDiagnostic(limba=None, cale_setari=None, dosar_po=None):
	"""Saved language and its translator, without changing the global interface language."""
	limba = _limbaSetari(cale_setari) if limba is None else _codLimba(limba)
	return limba, _traducator(limba, DOSAR_PO if dosar_po is None else dosar_po)


_LIMBA_DIAGNOSTIC = None
_TRADUCATOR_DIAGNOSTIC = None


def pregatesteLimba(limba=None, cale_setari=None, dosar_po=None):
	global _LIMBA_DIAGNOSTIC, _TRADUCATOR_DIAGNOSTIC
	_LIMBA_DIAGNOSTIC, _TRADUCATOR_DIAGNOSTIC = limbaDiagnostic(limba, cale_setari, dosar_po)
	return _LIMBA_DIAGNOSTIC


def traduce(text):
	if not text:
		return text or ""
	if _TRADUCATOR_DIAGNOSTIC is None:
		pregatesteLimba()
	return _TRADUCATOR_DIAGNOSTIC(text)


def _instaleazaLimba(limba, dosar=DOSAR_PO):
	pregatesteLimba(limba, dosar_po=dosar)


TEXT_PAGINA_REZERVA = N_("Toate datele, de copiat, din calculator sau telefon:")
TEXT_REINCERCARE = N_("Interfața se încearcă din nou peste %d minute.")
TEXT_CODURI = N_("Coduri:")
TEXTE_PORNIRE = {
	"porneste": N_("HD Satelit pornește…"),
	"pasul": N_("Pasul pornirii: %s"),
	"obisnuit": N_("De obicei pornirea durează sub un minut."),
	"lent": N_("Pornirea durează mai mult decât de obicei…"),
	"lent2": N_("Dacă nu se schimbă nimic, aici apare în curând codul de diagnostic."),
	"E306": N_("Pornirea s-a oprit înainte de interfață, la pasul arătat pe afișaj."),
	# MI6 0.7.5: screen from tools/hds-actualizare-intrerupta.py (hds-rezerva-ecran.py, update phase).
	"actualizare": N_("Se termină actualizarea software…"),
	"actualizare2": N_("Nu opri receptorul. Pe un stick USB poate dura câteva minute; interfața pornește singură la sfârșit."),
}


def texteRezervaLimba(limba, dosar_po=DOSAR_PO):
	"""Fallback texts from the same catalog as the screen, with English base."""
	tr = _traducator(limba, dosar_po)
	rez = {"titlu_E1": tr(TITLURI[GRUPA_ALT_RECEPTOR]), "titlu_E2": tr(TITLURI[GRUPA_NECITIT]),
		"titlu_E3": tr(TITLURI[GRUPA_INTERFATA]),
		"rugaminte": tr("Fă o poză acestui ecran și trimite-o pe forumul unde ai găsit software-ul sau la %s.") % EMAIL,
		"pagina": tr(TEXT_PAGINA_REZERVA), "reincercare": tr(TEXT_REINCERCARE), "coduri": tr(TEXT_CODURI),
		"forum": FORUM, "email": EMAIL}
	for cod, _g, text in CODURI:
		rez[cod] = tr(text)
	rez.update((cheie, tr(text)) for cheie, text in TEXTE_PORNIRE.items())
	# Mixed boot (pornireAmestecata), without menu path: interface does not work on the fallback page.
	rez["amestec"], rez["nucleu_strain"] = tr(TEXT_AMESTEC), tr(TEXT_NUCLEU_STRAIN)
	rez["stick_lent"] = tr(TEXT_STICK_LENT)
	return rez


class _TexteRezerva(dict):
	"""TEXTE_REZERVA["de"] or .get("de"): texteRezervaLimba, read at the first language request (a single source: po)"""

	def __missing__(self, limba):
		if limba not in LIMBI:
			raise KeyError(limba)
		v = texteRezervaLimba(limba)
		self[limba] = v
		return v

	def get(self, limba, implicit=None):
		try:
			return self[limba]
		except KeyError:
			return implicit

	def __contains__(self, limba):
		return limba in LIMBI

	def keys(self):
		return list(LIMBI)


TEXTE_REZERVA = _TexteRezerva()


def texteRezerva(cod, limba=None, dosar_po=DOSAR_PO, cale_setari=None):
	"""Texts for a code in the saved language, or in the one explicitly requested for testing."""
	_limba, tr = limbaDiagnostic(limba, cale_setari, dosar_po)
	return {"titlu": tr(TITLURI[grupaCod(cod)]), "cod": cod, "text": tr(_TEXTE.get(cod, "")),
		"rugaminte": tr("Fă o poză acestui ecran și trimite-o pe forumul unde ai găsit software-ul sau la %s.") % EMAIL,
		"forum": FORUM, "email": EMAIL, "pagina": tr("Toate datele, în interfața web: %s")}


def main(argv=None):
	argv = list(sys.argv[1:] if argv is None else argv)

	def optiune(nume, implicit):
		if nume in argv:
			i = argv.index(nume)
			if i + 1 < len(argv):
				return argv[i + 1]
		return implicit
	if "--texte" in argv:
		t = texteRezerva(optiune("--texte", ""), optiune("--limba", "") or None)
		for cheie in ("titlu", "cod", "text", "rugaminte", "forum", "email", "pagina"):
			sys.stdout.write("%s=%s\n" % (cheie, t[cheie].replace("\n", " ")))
		return 0
	if "--rezerva" not in argv and "--cod" not in argv:
		sys.stdout.write("folosire: HdsDiagnostic.py --rezerva [--limba ro] [--radacina /] | --cod | --texte E305\n")
		return 2
	aici = os.path.dirname(os.path.abspath(__file__))
	sys.path.insert(0, os.path.dirname(aici))
	limba = optiune("--limba", "") or _limbaSetari()
	pregatesteLimba(limba)
	from Components import HdsPazaModel as M
	radacina = optiune("--radacina", None)
	v = M.verdict(radacina)
	if "--cod" in argv:
		sys.stdout.write(codPrincipal(v, M) + "\n")
		return 0
	# Fallback path and failed boot report: interface does not work, so no menu path.
	sys.stdout.write(textComplet(v, M, radacina=radacina, interfata=False))
	return 0


if __name__ == "__main__":
	sys.exit(main())
