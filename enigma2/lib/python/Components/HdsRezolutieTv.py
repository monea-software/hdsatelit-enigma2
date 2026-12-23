# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsRezolutieTv (0.7.5): resolution of the HD Satelit theme interface on TV, 1080p (1920x1080, as before) or 2K
# (2560x1440). Common logic for the "Interface resolution" screen (Menu > Interface and appearance, Screens/HdsRezolutieTv.py),
# the webpage /tema-tv (HdsWebControl/tema_tv_web.py), and startup (skin.py, loadSkinData).
#
# - The theme remains ONE, written on 1920x1080. At 2K, skin.py makes the final screen 2560x1440, and ScaraEcran multiplies
#   by 4/3 the positions, sizes, fonts, thicknesses and images of HDSatelit files when it reads them (same path as under
#   a foreign theme 2K). Any theme change therefore enters 2K alone; there is no second skin to keep up to date.
# - Setting: config.skin.rezolutie_tv ("1080" / "1440"), done in skin.py (read at startup, before screens). Applies
#   on interface restart. Only with HD Satelit theme chosen: a foreign theme states its resolution itself.
# - Shown only when the board can (poate2K): on HiSilicon the interface driver hi_fb.ko must be the one patched by the
#   0.7.5 layer (OE-Alliance class hisi-hifb-wqhd: 1920/1080 limits from hifb_set_par and hifb_disp_setdispsize
#   changed in 2560/1440) and video memory must hold two 2560x1440 pages (28800 KB; V20 has 40500, V10 49152). A limit
#   remembered from a board refusal (HdsTemaExterna.REZOLUTIE_PLACA) hides it, until another driver comes. Other
#   boards (Broadcom: Vu+, Edision...) for now no: untested, and on Vu+ video memory is fixed by the bootloader.
# - Automatic return to 1080p: board refuses 2560x1440 at startup (old driver), driver is no longer the patched one, or
#   interface stops unexpectedly in the first HdsSkinuri.PROBA_S seconds with 2K (probe flag in /tmp, as with chosen
#   themes). Then setting reverts to 1080p, a reason remains in /tmp and the user finds out once, at session startup.
# - 0.7.7 (SK2, Eduard 15.11.2026 23:13: "do 2K and our skin"): third value, "Auto" = 2K only when the tuner can
#   (poate2K), the chosen video output is 2160p (TV 4K; on a 1080p output a 2K interface is only scaled down by the
#   tuner) and there are no user additions in skin_user.xml (those do not scale); otherwise 1080p. A tuner refusal in
#   Auto does not change the setting and shows no message (the limit remains remembered only for this receiver boot:
#   the patched driver loaded by the update loads only at the next boot); only an unexpected shutdown in the first
#   PROBA_S seconds sets the setting to 1080p, with a one-time explanation. Old values ("1080", "1440") remain.
# - 4K (3840x2160) is not offered (measured in tester logs, row [gFBDC]): two 3840x2160 pages request 64800 kB, and the interface
#   video memory is 49152 kB on SF8008 / Viper 4K V10 / Ustym 4K Pro / GigaBlue Trio 4K, 40500 kB on Viper 4K V20/V40, 24300 kB
#   on GigaBlue Quad 4K Pro and Vu+ Duo 4K lite, 21600 kB on Vu+ Uno 4K SE / Solo 4K / Duo 4K / Duo 4K SE / Zero 4K (Ultimo 4K and
#   AX HD51 unmeasured); with a single enigma2 page it would draw directly on the seen screen, and the hi_fb driver (and the
#   patched one) refuses 3840x2160 (tested on Viper 4K V20). The 2160p video output is a different setting (Settings > Video) and works.
#
# The module imports nothing from enigma2 on load (PC tests provide config and paths).

import glob
import json
import os
import time

RAUTO = "auto"
R1080 = "1080"
R1440 = "1440"
# PCX1112B (16:46 requirement): NATIVE 4K on PC (HD Satelit OS, HD Satelit Windows/Linux): theme is drawn at 3840x2160 via the same ScaraEcran (factor
# 2) and fonts/images at scale 2; on receivers it is not offered (video memory, see above), so the value exists only as an identifier.
R2160 = "2160"
VALORI = (RAUTO, R1080, R1440)
VALORI_PC = VALORI + (R2160,)
# default, in one place (skin.py takes it from here): 1080p until HbbTV and speed at 2K are tested on boards with the
# patched driver (second opinion, SK2 15.11.2026), then RAUTO
IMPLICITA = R1080
MARIMI = {R1080: (1920, 1080), R1440: (2560, 1440), R2160: (3840, 2160)}
MARCAJ_OS = "/etc/hdsatelit-os"


def pePC():
	"""True on HD Satelit OS (image flag) and in office programs (HDS_PROGRAM=windows|linux): PC screen decides, not board memory"""
	return os.path.exists(MARCAJ_OS) or os.environ.get("HDS_PROGRAM") in ("windows", "linux") or os.environ.get("HDS_PC") == "1"
# chosen video output (VideoOutput.py: config.av.hds_videomode, e.g., "2160p50"); at theme startup (loadSkinData) setting
# is not yet made (InitAVSwitch comes after), so it is read from settings, then current board mode
SETTINGS = "/etc/enigma2/settings"
CHEIE_MOD_VIDEO = "config.av.hds_videomode="
MOD_VIDEO_PROC = "/proc/stb/video/videomode"
SKIN_USER = "/etc/enigma2/skin_user.xml"

HIFB = "/lib/modules/*/extra/hi_fb.ko"
HIFB_PROC = "/proc/msp/hifb0"
# two 2560x1440 pages x 4 bytes (fb.cpp requires yres_virtual = 2 x yres)
MEMORIE_2K_KB = 2 * 2560 * 1440 * 4 // 1024
# HdsTemaExterna.REZOLUTIE_PLACA (same limit, also written by foreign theme refusal)
LIMITA = "/etc/enigma2/hds-rezolutie-placa.json"
PROBA = "/tmp/hds-rezolutie-proba"
REFUZ = "/tmp/hds-rezolutie-refuz"
CADERI = os.environ.get("HDS_CADERI") or "/tmp/hds-enigma2.caderi"
UPTIME = "/proc/uptime"
SYSTEMINFO = "HdsRezolutie2K"

MOTIV_PLACA = "placa"
MOTIV_DRIVER = "driver"
MOTIV_CADERE = "cadere"

# OE-Alliance class signatures hisi-hifb-wqhd (same as in R2K tool/verifica_hifb_wqhd.py): (old, patched)
SEMNATURI = (
	("383400e31e0d52e3", "a03500e30a0c52e3"),
	("1e0d52e33e0000ca041091e5383400e3", "0a0c52e33e0000ca041091e5a03500e3"),
	("383400e3030058e11e0d5793", "a03500e3030058e10a0c5793"),
)


def N_(text):
	return text


NUME = {RAUTO: N_("Automată"), R1080: N_("1080p (1920x1080)"), R1440: N_("2K (2560x1440)"), R2160: N_("4K (3840x2160)")}
DESCRIERE = {
	# a single row in the choice window on TV (test on test receiver: longer text scrolled)
	RAUTO: N_("2K pe televizoarele 4K (ieșirea 2160p), altfel 1080p."),
	R1080: N_("Rezoluția obișnuită a temei HD Satelit."),
	R1440: N_("Text și poze mai fine pe televizoarele 2K și 4K."),
	R2160: N_("Interfața desenată direct la 4K, nu mărită din 1080p."),
}
# what Automatic uses now, next to "chosen" (screen and page)
TEXT_AUTO_ACUM = N_("aleasă, acum %s")
NUME_SCURT = {R1080: "1080p", R1440: "2K", R2160: "4K"}
TEXT_MOTIV = {
	MOTIV_PLACA: N_("Receptorul n-a primit interfața 2K (%s), așa că a rămas la 1080p."),
	MOTIV_DRIVER: N_("Driverul grafic al receptorului nu poate 2K, așa că interfața a rămas la 1080p."),
	MOTIV_CADERE: N_("Interfața s-a oprit la pornirea în 2K, așa că a revenit singură la 1080p."),
}


def _t(text, traducere=None):
	return traducere(text) if traducere else text


def _jurnal(text):
	print("[HdsRezolutieTv] %s" % text)


def _citesteJson(cale):
	try:
		with open(cale, encoding="utf-8") as f:
			d = json.load(f)
		return d if isinstance(d, dict) else None
	except (IOError, OSError, ValueError):
		return None


def _scrieJson(cale, date):
	try:
		if not os.path.isdir(os.path.dirname(cale)):
			return False
		temp = cale + ".nou"
		with open(temp, "w", encoding="utf-8") as f:
			json.dump(date, f)
		os.replace(temp, cale)
		return True
	except (IOError, OSError) as eroare:
		_jurnal("%s: %s" % (cale, eroare))
		return False


def _sterge(cale):
	try:
		os.unlink(cale)
	except OSError:
		pass


def _uptime(cale=None):
	try:
		with open(cale or UPTIME, encoding="utf-8", errors="replace") as f:
			return int(float(f.read().split()[0]))
	except (IOError, OSError, ValueError, IndexError):
		return 0


def _config(config=None):
	if config is not None:
		return config
	from Components.config import config
	return config


# ------------------------------------------------------------------ what the tuner can do

def caleHifb(tipar=None):
	"""HiSilicon interface driver path (hi_fb.ko), or None on other boards"""
	gasite = sorted(glob.glob(tipar or HIFB))
	return gasite[0] if gasite else None


def hifbPeticit(cale):
	"""True: hi_fb.ko has 2560/1440 limits (0.7.5 layer patch) and no old signature; False: factory
	or unknown driver; None: file cannot be read"""
	try:
		with open(cale, "rb") as f:
			d = f.read()
	except (IOError, OSError):
		return None
	vechi = sum(d.count(bytes.fromhex(v)) for v, _n in SEMNATURI)
	noi = sum(d.count(bytes.fromhex(n)) for _v, n in SEMNATURI)
	return noi > 0 and vechi == 0


def memoriaHifbKb(cale=None):
	"""interface video memory in KB (/proc/msp/hifb0, "Total HD Buffer MemSize : 40500 KB"), or None"""
	try:
		with open(cale or HIFB_PROC, encoding="utf-8", errors="replace") as f:
			for rand in f:
				if "MemSize" in rand and ":" in rand:
					parti = rand.split(":", 1)[1].split()
					if parti and parti[0].isdigit():
						return int(parti[0])
	except (IOError, OSError):
		pass
	return None


def limitaTinuta(cale=None, driver=None):
	"""(width, height) the largest received by the tuner at a previous refusal, or None. With `driver` (poate2K)
	the refusal counts only if it is from this receiver boot and newer than the driver file: the update puts the
	patched hi_fb on disk, but the tuner loads it only at the next boot; a refusal from the previous boot says
	nothing about the driver loaded now."""
	d = _citesteJson(cale or LIMITA)
	if not d:
		return None
	try:
		m = (int(d["maxim"][0]), int(d["maxim"][1]))
	except (KeyError, TypeError, ValueError, IndexError):
		return None
	if driver:
		try:
			cand = int(d.get("ora") or 0)
			pornire = int(time.time()) - _uptime()
			if cand < int(os.path.getmtime(driver)) or cand < pornire:
				return None
		except (OSError, ValueError, TypeError):
			pass
	return m


def poate2K(hifb=None, proc=None, limita=None):
	"""True when 2K choice makes sense on this board (see above). hifb: driver pattern (probes)."""
	if pePC():
		return True
	driver = caleHifb(hifb)
	if driver is None:
		return False
	if not hifbPeticit(driver):
		return False
	mem = memoriaHifbKb(proc)
	if mem is not None and mem < MEMORIE_2K_KB:
		return False
	lim = limitaTinuta(limita, driver)
	if lim and (lim[0] < MARIMI[R1440][0] or lim[1] < MARIMI[R1440][1]):
		return False
	return True


def _cai(cai, *nume):
	return {k: v for k, v in cai.items() if k in nume}


def modVideo(config=None, settings=None, proc=None):
	"""chosen video output ("2160p50", "1080p50"...) or "": setting from memory when made (in session), otherwise
	its row from settings (at theme startup), otherwise current board mode"""
	try:
		el = _config(config).av.content.items.get("hds_videomode")
		if el is not None and el.value:
			return str(el.value)
	except Exception:
		pass
	try:
		with open(settings or SETTINGS, encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith(CHEIE_MOD_VIDEO):
					v = rand[len(CHEIE_MOD_VIDEO):].strip()
					if v:
						return v
	except (IOError, OSError):
		pass
	try:
		with open(proc or MOD_VIDEO_PROC, encoding="utf-8", errors="replace") as f:
			return f.read().strip()
	except (IOError, OSError):
		return ""


def iesire4K(config=None, settings=None, modproc=None):
	"""True when video output is 2160p (4K TV)"""
	return modVideo(config, settings, modproc).startswith("2160")


def autoVrea2K(config=None, skinUser=None, **cai):
	"""Automatic chooses 2K: board can, output is 2160p and there are no user additions in skin_user.xml. skinUser:
	True/False from skin.py (file actually applies over theme), None = checks if file exists."""
	if skinUser is None:
		skinUser = os.path.exists(cai.get("skinuser") or SKIN_USER)
	if skinUser:
		return False
	if not iesire4K(config, cai.get("settings"), cai.get("modproc")):
		return False
	return poate2K(**_cai(cai, "hifb", "proc", "limita"))


def autoAlege(config=None, **cai):
	"""what Automatic would use at interface startup: R1440 or R1080"""
	return R1440 if autoVrea2K(config, **cai) else R1080


# ------------------------------------------------------------------ the choice

def aleasa(config=None):
	try:
		v = _config(config).skin.rezolutie_tv.value
	except AttributeError:
		return IMPLICITA
	if v == R2160:
		return v if pePC() else IMPLICITA
	return v if v in VALORI else IMPLICITA


def peEcran(latime=None):
	"""current interface resolution (R1440 / R1080) by desktop width, or None when unknown (PC)"""
	if latime is None:
		try:
			from enigma import getDesktop
			latime = getDesktop(0).size().width()
		except Exception:
			return None
	if not latime:
		return None
	if latime >= MARIMI[R2160][0]:
		return R2160
	return R1440 if latime >= MARIMI[R1440][0] else R1080


def eticheta(valoare, ales, acum=None, traducere=None):
	"""row of a value in screen and page: name, and for the chosen one "(chosen)"; at Automatic chosen and what
	it uses now ("(chosen, now 2K)")"""
	nume = _t(NUME.get(valoare, valoare), traducere)
	if valoare != ales:
		return nume
	if valoare == RAUTO and acum in NUME_SCURT:
		return "%s  (%s)" % (nume, _t(TEXT_AUTO_ACUM, traducere) % NUME_SCURT[acum])
	return "%s  (%s)" % (nume, _t(N_("aleasă"), traducere))


FEREASTRA_FIZICA = "/tmp/hds-ecran-fizic"


def ecranFizic(cale=None):
	"""(width, height) of PC screen, written by lib/gdi/sdl.cpp (SDL_GetDesktopDisplayMode) at window opening, or None"""
	try:
		with open(cale or FEREASTRA_FIZICA, encoding="utf-8") as f:
			l, i = f.read().strip().lower().split("x")
		return int(l), int(i)
	except (IOError, OSError, ValueError):
		return None


def autoPC(cale=None):
	"""Automatic on PC: native interface at screen size (4K on 4K screen, 2K on 2K, otherwise 1080p); without known screen, 1080p"""
	e = ecranFizic(cale)
	if not e:
		return R1080
	if e[0] >= MARIMI[R2160][0] and e[1] >= MARIMI[R2160][1]:
		return R2160
	if e[0] >= MARIMI[R1440][0] and e[1] >= MARIMI[R1440][1]:
		return R1440
	return R1080


def valoriOferite():
	"""Values in choice window: 4K only on PC (on receivers it remains as before)"""
	return list(VALORI_PC if pePC() else VALORI)


def seAlege(config=None, **cai):
	"""screen and page are shown: board can 2K, or interface is already on 2K (so user can return)"""
	return aleasa(config) in (R1440, R2160) or poate2K(**cai)


def notaScalare(config=None):
	"""Bypassing HiSilicon scaling, without automatically changing HDMI output."""
	if aleasa(config) == R1440 and modVideo(config).startswith("1080"):
		return N_("Dacă meniul 2K are dungi la ieșirea 1080p, alege Automată sau 1080p pentru interfață. Poți păstra 2K cu ieșirea video 2160p, dacă televizorul o acceptă.")
	return ""


def alege(valoare, config=None):
	"""(changed, message). Choice is saved on the spot; seen after interface restart."""
	if valoare not in (VALORI_PC if pePC() else VALORI):
		return False, N_("Alegere necunoscută.")
	c = _config(config).skin.rezolutie_tv
	if c.value == valoare:
		return False, N_("Rezoluția aceasta e deja aleasă.")
	c.value = valoare
	c.save()
	try:
		from Components.config import configfile
		configfile.save()
	except Exception:
		pass
	stergeRefuz()
	return True, N_("Rezoluția aleasă se vede după repornirea interfeței.")


def actualizeazaSystemInfo(config=None, **cai):
	"""SystemInfo["HdsRezolutie2K"]: menu entry (requires=) shown only when selectable"""
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo[SYSTEMINFO] = bool(seAlege(config, **cai))
	except Exception as eroare:
		_jurnal("SystemInfo: %s" % eroare)


# ------------------------------------------------------------------ startup (skin.py)

def _caderiDupa(pornit, caderi=None):
	"""an unexpected shutdown written in /tmp/hds-enigma2.caderi at or after `pornit` (as HdsSkinuri._caderiDupa)"""
	try:
		with open(caderi or CADERI, encoding="utf-8", errors="replace") as f:
			for rand in f:
				p = rand.split()
				if p and p[0].isdigit() and int(p[0]) >= pornit and p[2:3] != ["oprire"]:
					return True
	except (IOError, OSError):
		pass
	return False


def refuza(motiv, detaliu="", config=None, refuz=None, proba=None):
	"""2K fails to boot: selection reverts to 1080p (saved at session start), reason remains for the user"""
	_sterge(proba or PROBA)
	_scrieJson(refuz or REFUZ, {"motiv": motiv, "detaliu": detaliu, "aratat": False})
	try:
		c = _config(config).skin.rezolutie_tv
		c.value = R1080
		c.save()
	except Exception as eroare:
		_jurnal("alegerea nu s-a putut pune pe 1080p: %s" % eroare)
	_jurnal("2K nu porneste (%s %s), interfata ramane 1080p" % (motiv, detaliu))


def deCerutLaPornire(temaHds, config=None, mediu=None, proba=None, caderi=None, uptime=None, refuz=None, **cai):
	"""skin.py, before loadSkinData: resolution to request from the tuner (2560, 1440) or None (keep theme default, 1080p).
	Automatic (SK2): only when autoVrea2K; otherwise nothing requested from the tuner, no message (Vu+ and others do not query at all)."""
	proba = proba or PROBA
	mediu = os.environ if mediu is None else mediu
	ales = aleasa(config)
	if ales not in (R1440, R2160, RAUTO) or not temaHds or mediu.get("HDS_MOD_SIGUR") == "1":
		_sterge(proba)
		return None
	semn = _citesteJson(proba)
	if semn and _caderiDupa(int(semn.get("pornit") or 0), caderi):
		# Unexpected shutdown during 2K test is the only thing that also changes Automatic (to 1080p, with explanation)
		refuza(MOTIV_CADERE, "", config, refuz, proba)
		return None
	tinta = R2160 if ales == R2160 else R1440
	if ales == RAUTO and pePC():
		tinta = autoPC(cai.get("ecran"))
		if tinta == R1080:
			_sterge(proba)
			return None
	elif ales == RAUTO:
		if not autoVrea2K(config, **cai):
			_sterge(proba)
			return None
	driver = caleHifb(cai.get("hifb"))
	if driver is not None and not hifbPeticit(driver):
		refuza(MOTIV_DRIVER, "", config, refuz, proba)
		return None
	acum = _uptime(uptime) if uptime is None or isinstance(uptime, str) else int(uptime)
	_scrieJson(proba, {"pornit": acum})
	return MARIMI[tinta]


def dupaRaspunsPlaca(cerut, primit, config=None, limita=None, refuz=None, proba=None, intreaba=None):
	"""skin.py, after asking the tuner for the size: True = final screen is `cerut`. The refusal (or a tuner that cannot
	be queried) leaves 1080p and remembers the limit, so the choice is not shown again until another driver. query(width,
	height): at boot the tuner stays on the start mode (720x576) after a refusal; it also queries 1920x1080, so the remembered
	limit is what the tuner can do, not the start mode (like HdsTemaExterna.verificaRezolutiaPlacii)."""
	if primit and tuple(int(v) for v in primit) == tuple(cerut):
		lim = limitaTinuta(limita)
		if lim and (cerut[0] > lim[0] or cerut[1] > lim[1]):
			_sterge(limita or LIMITA)
		return True
	auto = aleasa(config) == RAUTO
	if not primit or not primit[0] or not primit[1]:
		if auto:
			_sterge(proba or PROBA)
			_jurnal("Automată: placa nu se poate intreba, interfata ramane 1080p")
			return False
		refuza(MOTIV_PLACA, "%dx%d" % tuple(cerut), config, refuz, proba)
		return False
	baza = MARIMI[R1080]
	if intreaba is not None and (primit[0] < baza[0] or primit[1] < baza[1]):
		try:
			p = intreaba(baza[0], baza[1])
			if p and p[0] and p[1]:
				primit = p
		except Exception:
			pass
	_scrieJson(limita or LIMITA, {"maxim": [int(primit[0]), int(primit[1])], "refuzat": list(cerut), "ora": int(time.time())})
	if auto:
		# Automatic: setting remains, no message; remembered limit stops attempts until next receiver
		# boot (limitaTinuta with driver), when the driver is loaded from disk
		_sterge(proba or PROBA)
		_jurnal("Automată: placa a refuzat %dx%d, interfata ramane 1080p" % tuple(cerut))
		return False
	refuza(MOTIV_PLACA, "%dx%d" % tuple(cerut), config, refuz, proba)
	return False


def pornireReusita(proba=None):
	"""interface ran for HdsSkinuri.PROBA_S seconds: test flag is deleted (SkinSelector, _pornireReusita)"""
	_sterge(proba or PROBA)


# ------------------------------------------------------------------ what the user finds out

def citesteRefuz(refuz=None):
	return _citesteJson(refuz or REFUZ)


def stergeRefuz(refuz=None):
	_sterge(refuz or REFUZ)


def textRefuz(r, traducere=None):
	if not r:
		return ""
	motiv = r.get("motiv")
	text = _t(TEXT_MOTIV.get(motiv, TEXT_MOTIV[MOTIV_PLACA]), traducere)
	return text % (r.get("detaliu") or "2560x1440") if "%s" in text else text


def deAratat(refuz=None):
	"""Refusal not yet told to the user (once, at session start), marked as told"""
	r = citesteRefuz(refuz)
	if not r or r.get("aratat"):
		return None
	r["aratat"] = True
	_scrieJson(refuz or REFUZ, r)
	return r


def laPornireaSesiunii(traducere=None):
	"""SkinSelector, at session start: selection reverted to 1080p is written to settings, user is notified once why"""
	r = deAratat()
	if not r:
		return None
	try:
		from Components.config import configfile
		configfile.save()
	except Exception as eroare:
		_jurnal("settings: %s" % eroare)
	text = textRefuz(r, traducere)
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text, MessageBox.TYPE_INFO, 20, "HdsRezolutieTv")
	except Exception as eroare:
		_jurnal("mesajul: %s" % eroare)
	return text
