# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFundalPro: thematic backgrounds placed OVER the Pro theme (Eduard 04.11 21:15 and 08.11 10:42: not a third theme, but
# cropped pictures for window headers and legends, cards, info bar, selection and keys; "Pro, as it is now, without background"
# remains; some themes in the image, the rest downloaded from our server, each separately). Common logic for the "Pro theme
# background" screen (Screens/HdsFundalPro.py) and the section on the web page /tema-tv (HdsWebControl/tema_tv_web.py).
#
# - Setting: config.skin.fundal_pro (ConfigText, "" = Pro without background), made in skin.py (read at startup).
# - A theme = a folder <id>/ with tema.json (id, name by language, version), previzualizare.jpg and parts with fixed names in PARTS
#   (PNG with transparency, at exact size). Themes in the image: DOSAR_IMAGINE (hdsatelit-skin package); downloaded ones:
#   DOSAR_DESCARCATE (remain at updates).
# - Applying makes the folder active (DOSAR_ACTIV): copies of parts, selection colored with the palette color ("mask" parts),
#   stare.json; everything written in a new folder and moved all at once. skin.py loads HDSatelit/skin_pro_fundal.xml (written
#   by receiver/skin/tools/fa_skin_pro_fundal.py from skin_pro.xml, with paths to DOSAR_ACTIV) before skin_pro.xml only when
#   fundalDeIncarcat() finds all parts; otherwise it remains clean Pro. The change is visible after restarting the interface.
# - Server: CATALOG (+ .sig, signed with HD Satelit keys from Components/HdsSemnatura.py, SCOP_CATALOG scope). The
#   catalog has for each piece a relative url, size, and sha256; pieces are downloaded one by one, verified (size, sha256,
#   true PNG or JPEG, pixel size), and the theme folder is moved all at once. No archives.
#
# The module does not import anything from enigma2 on load (PC tests provide config, paths, and requests):
# tests/test_tpr_fundaluri_tema_075.py.

import hashlib
import json
import os
import re
import shutil
import struct
import tempfile
import time

DOSAR_SKIN = "/usr/share/enigma2/HDSatelit"
DOSAR_IMAGINE = DOSAR_SKIN + "/fundaluri-pro"
DOSAR_DESCARCATE = "/etc/enigma2/hdsatelit/fundaluri-pro"
DOSAR_ACTIV = "/etc/enigma2/hdsatelit/fundal-pro/activ"
FISIER_FUNDAL = "skin_pro_fundal.xml"
TEMA_FUNDAL_FISIER = "HDSatelit/" + FISIER_FUNDAL
CATALOG = "https://stb.hdsatelit.com/feed/fundaluri-pro/catalog.json"
SCOP_CATALOG = "fundaluri-pro.json"
FARA = ""
FORMAT = 1

# parts: name -> (width, height, type). "blend": picture as is (blending with window background); "mask": white-gray picture
# colored on application with palette selection color, with alpha cut at 0/255 (engine puts it with BT_ALPHATEST); "fix":
# colored picture as is (colored keys). Their places in screens: tools/fa_skin_pro_fundal.py from skin layer.
PIESE = {
	"cap_1776": (1776, 88, "blend"), "jos_1776": (1776, 76, "blend"),
	"cap_1240": (1240, 88, "blend"), "jos_1240": (1240, 76, "blend"),
	"cap_1000": (1000, 88, "blend"), "jos_1000": (1000, 76, "blend"),
	"card_stanga": (1088, 816, "blend"), "card_dreapta": (640, 816, "blend"),
	"bara_stare": (880, 84, "blend"), "bara_ceas": (536, 84, "blend"), "bara_jos": (1728, 254, "blend"),
	"selectie_meniu": (1056, 66, "masca"), "selectie_setari": (1056, 60, "masca"),
	"tasta_red": (24, 24, "fix"), "tasta_green": (24, 24, "fix"), "tasta_yellow": (24, 24, "fix"), "tasta_blue": (24, 24, "fix"),
}
PREVIZUALIZARE = "previzualizare.jpg"
MARIME_PREVIZUALIZARE = (640, 360)
# selection color when palette cannot be read (hdsBrand from skin default palette)
CULOARE_IMPLICITA = (0x37, 0x4E, 0xA1)

MAX_CATALOG = 512 * 1024
MAX_SEMNATURA = 8 * 1024
MAX_PIESA = 3 * 1024 * 1024
MAX_PREVIZUALIZARE = 256 * 1024
MAX_TEME = 200
LOC_MINIM = 8 * 1024 * 1024
TIMP = 15

_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}\Z")
_SHA = re.compile(r"^[0-9a-f]{64}\Z")
# part paths in catalog: relative, under catalog folder, without .. and without other host
_URL = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}/[a-z0-9_]{1,32}\.(png|jpg)\Z")
_PNG = b"\x89PNG\r\n\x1a\n"


def N_(text):
	return text


TEXT_FARA = N_("De fabrică")  # Eduard 11.12 17:23: „cum e acum” confusing; only „de fabrica”
TEXT_DESCRIERE = N_("Poze peste tema Pro: capul și legenda ferestrelor, meniul, setările, bara de informații, selecția și tastele colorate. Culorile alese în Setări skin rămân.")
TEXT_NU_PRO = N_("Fundalurile se pun peste tema Pro: alegerea unui fundal pune și tema Pro.")
TEXT_ALT_SKIN = N_("Fundalurile sunt ale temei Pro din skinul HDSatelit; skinul ales acum este altul.")
TEXT_FARA_RETEA = N_("Lista de pe server nu se poate citi acum. Temele din receptor se pot alege.")
TEXT_NESEMNAT = N_("Lista de pe server nu e semnată de HD Satelit; nu se descarcă nimic.")
TEXT_DESCARCARE_GRESITA = N_("Tema nu s-a putut descărca întreagă; nu s-a schimbat nimic.")
TEXT_LOC = N_("Nu e destul loc în memoria receptorului pentru tema aleasă.")
TEXT_APLICATA = N_("Fundalul se vede după repornirea interfeței.")
TEXT_DEJA = N_("Fundalul este deja aplicat.")
TEXT_PIESE_LIPSA = N_("Tema aleasă nu are toate pozele; rămâne tema Pro fără fundal.")


def _t(traducere, text):
	try:
		return traducere(text) if traducere else text
	except Exception:
		return text


def _config(config=None):
	if config is not None:
		return config
	from Components.config import config as c
	return c


def valid(id_):
	return bool(id_) and bool(_ID.match(id_))


# ---------------------------------------------------------------- images
def marimePng(date):
	"""(width, height) from a PNG (IHDR header), None if not PNG"""
	if len(date) < 24 or date[:8] != _PNG or date[12:16] != b"IHDR":
		return None
	return struct.unpack(">II", date[16:24])


def esteJpeg(date):
	return len(date) > 4 and date[:3] == b"\xff\xd8\xff"


def _citeste(cale, limita):
	with open(cale, "rb") as f:
		return f.read(limita + 1)


def piesaBuna(nume, date):
	"""Real PNG at exact part size"""
	w, h, _fel = PIESE[nume]
	return marimePng(date) == (w, h)


# ---------------------------------------------------------------- themes on receiver
def citesteTema(dosar):
	"""tema.json and parts of a folder; None if something is missing or a part lacks its size"""
	try:
		with open(os.path.join(dosar, "tema.json"), "rb") as f:
			d = json.loads(f.read(64 * 1024).decode("utf-8"))
	except (OSError, IOError, ValueError):
		return None
	if not isinstance(d, dict):
		return None
	id_ = d.get("id")
	if not valid(id_) or os.path.basename(os.path.normpath(dosar)) != id_:
		return None
	for nume in PIESE:
		try:
			if not piesaBuna(nume, _citeste(os.path.join(dosar, nume + ".png"), 32)):
				return None
		except (OSError, IOError):
			return None
	nume = d.get("nume") if isinstance(d.get("nume"), dict) else {}
	prev = os.path.join(dosar, PREVIZUALIZARE)
	return {"id": id_, "nume": dict((k, v) for k, v in nume.items() if isinstance(v, str)),
		"versiune": str(d.get("versiune", "1"))[:16], "dosar": dosar,
		"previzualizare": prev if os.path.isfile(prev) else ""}


def temeLocale(dosare=None):
	"""themes in image, then downloaded ones (downloaded theme with same id replaces image one)"""
	gasite = {}
	ordine = []
	for sursa, dosar in (dosare or (("imagine", DOSAR_IMAGINE), ("descarcata", DOSAR_DESCARCATE))):
		try:
			nume = sorted(os.listdir(dosar))
		except OSError:
			continue
		for n in nume:
			t = citesteTema(os.path.join(dosar, n))
			if t is None:
				continue
			t["sursa"] = sursa
			if t["id"] not in gasite:
				ordine.append(t["id"])
			gasite[t["id"]] = t
	return [gasite[i] for i in ordine]


def numeTema(tema, limba="ro"):
	n = tema.get("nume") or {}
	return n.get(limba) or n.get((limba or "")[:2]) or n.get("en") or n.get("ro") or tema.get("id", "")


def limbaInterfetei():
	try:
		from Components.Language import language
		return language.getLanguage()[:2]
	except Exception:
		return "ro"


# ---------------------------------------------------------------- catalog on server
def _cere(url, limita, timp=TIMP):
	"""bytes from url (only https, at most `limita`); OSError on any failure"""
	if not url.startswith("https://stb.hdsatelit.com/"):
		raise OSError("adresa nepermisa")
	from urllib.request import HTTPRedirectHandler, Request, build_opener

	class _FaraRedirectionare(HTTPRedirectHandler):
		def redirect_request(self, *a, **k):
			return None
	r = build_opener(_FaraRedirectionare).open(Request(url, headers={"User-Agent": "hdsatelit-receptor/1"}), timeout=timp)
	try:
		date = r.read(limita + 1)
	finally:
		r.close()
	if len(date) > limita:
		raise OSError("prea mare")
	return date


def _verificaSemnatura(date, sig):
	from Components import HdsSemnatura
	return HdsSemnatura.verifica(date, sig, SCOP_CATALOG)


def _fisierCatalog(d):
	"""catalog entry (url, size, sha256) or None"""
	if not isinstance(d, dict):
		return None
	url, marime, sha = d.get("url"), d.get("marime"), d.get("sha256")
	if not isinstance(url, str) or not _URL.match(url) or not isinstance(marime, int) or not isinstance(sha, str):
		return None
	if marime <= 0 or marime > MAX_PIESA or not _SHA.match(sha):
		return None
	return {"url": url, "marime": marime, "sha256": sha}


def citesteCatalog(date):
	"""valid themes from already verified catalog (list of dicts); corrupted entries are skipped"""
	d = json.loads(date.decode("utf-8"))
	if not isinstance(d, dict) or d.get("format") != FORMAT or not isinstance(d.get("teme"), list):
		raise ValueError("forma catalogului")
	teme = []
	for t in d["teme"][:MAX_TEME]:
		if not isinstance(t, dict) or not valid(t.get("id")):
			continue
		piese = t.get("piese")
		if not isinstance(piese, dict) or set(piese) != set(PIESE):
			continue
		f = dict((n, _fisierCatalog(piese[n])) for n in PIESE)
		if None in f.values() or any(not v["url"].startswith(t["id"] + "/") for v in f.values()):
			continue
		prev = _fisierCatalog(t.get("previzualizare"))
		if prev is not None and (prev["marime"] > MAX_PREVIZUALIZARE or not prev["url"].endswith(".jpg")):
			prev = None
		nume = t.get("nume") if isinstance(t.get("nume"), dict) else {}
		teme.append({"id": t["id"], "versiune": str(t.get("versiune", "1"))[:16],
			"nume": dict((k, v[:60]) for k, v in nume.items() if isinstance(k, str) and isinstance(v, str)),
			"piese": f, "previzualizare": prev, "sursa": "server"})
	return teme


def catalog(cere=None, verifica=None, adresa=CATALOG):
	"""(themes, reason): themes from server; reason "" when list is signed and read, "network" or "unsigned" otherwise"""
	cere = cere or _cere
	verifica = verifica or _verificaSemnatura
	try:
		date = cere(adresa, MAX_CATALOG)
		sig = cere(adresa + ".sig", MAX_SEMNATURA).decode("ascii", "replace")
	except Exception as e:
		print("[HdsFundalPro] catalogul: %s" % e)
		return [], "retea"
	try:
		bun = verifica(date, sig)[0]
	except Exception as e:
		print("[HdsFundalPro] semnatura catalogului: %s" % e)
		bun = False
	if not bun:
		return [], "nesemnat"
	try:
		return citesteCatalog(date), ""
	except (ValueError, UnicodeError) as e:
		print("[HdsFundalPro] catalogul stricat: %s" % e)
		return [], "nesemnat"


def locLiber(dosar):
	try:
		s = os.statvfs(dosar)
		return s.f_bavail * s.f_frsize
	except OSError:
		return 0


def descarca(tema, cere=None, dosar=DOSAR_DESCARCATE, adresa=CATALOG, liber=None):
	"""(good, reason): catalog theme parts, verified, in a new folder moved at once to folder/<id>.
	reason: "", "loc", "download"."""
	cere = cere or _cere
	baza = adresa.rsplit("/", 1)[0] + "/"
	id_ = tema["id"]
	try:
		os.makedirs(dosar)
	except OSError:
		pass
	nevoie = sum(f["marime"] for f in tema["piese"].values()) + LOC_MINIM
	if (liber or locLiber)(dosar) < nevoie:
		return False, "loc"
	lucru = tempfile.mkdtemp(prefix=".%s-" % id_, dir=dosar)
	try:
		for nume, f in sorted(tema["piese"].items()):
			date = cere(baza + f["url"], f["marime"])
			if len(date) != f["marime"] or hashlib.sha256(date).hexdigest() != f["sha256"] or not piesaBuna(nume, date):
				raise ValueError("piesa %s nu se potriveste" % nume)
			with open(os.path.join(lucru, nume + ".png"), "wb") as o:
				o.write(date)
		p = tema.get("previzualizare")
		if p:
			try:
				date = cere(baza + p["url"], p["marime"])
				if hashlib.sha256(date).hexdigest() == p["sha256"] and esteJpeg(date):
					with open(os.path.join(lucru, PREVIZUALIZARE), "wb") as o:
						o.write(date)
			except Exception as e:
				print("[HdsFundalPro] previzualizarea %s: %s" % (id_, e))
		with open(os.path.join(lucru, "tema.json"), "w") as o:
			json.dump({"id": id_, "nume": tema.get("nume", {}), "versiune": tema.get("versiune", "1")}, o, ensure_ascii=False)
		tinta = os.path.join(dosar, id_)
		vechi = None
		if os.path.isdir(tinta):
			vechi = tinta + ".vechi"
			shutil.rmtree(vechi, ignore_errors=True)
			os.rename(tinta, vechi)
		os.rename(lucru, tinta)
		lucru = None
		if vechi:
			shutil.rmtree(vechi, ignore_errors=True)
		return True, ""
	except Exception as e:
		print("[HdsFundalPro] descarcarea %s: %s" % (id_, e))
		return False, "descarcare"
	finally:
		if lucru:
			shutil.rmtree(lucru, ignore_errors=True)


# ---------------------------------------------------------------- applying
def culoareSelectie():
	"""(r, g, b) of hdsBrand color from loaded skin palette (background of chosen row from lists)"""
	try:
		import skin
		c = skin.colors.get("hdsBrand")
		v = c.argb() if c is not None else None
		if v is not None:
			return ((v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF)
	except Exception:
		pass
	return CULOARE_IMPLICITA


def coloreaza(sursa, tinta, culoare):
	"""white-gray mask -> palette color (brightness multiplies color), alpha cut at 0/255 (BT_ALPHATEST)"""
	from PIL import Image
	im = Image.open(sursa).convert("RGBA")
	r, g, b, a = im.split()
	lum = Image.merge("RGB", (r, g, b)).convert("L")
	canale = [lum.point(lambda v, c=c: v * c // 255) for c in culoare]
	alfa = a.point(lambda v: 255 if v >= 128 else 0)
	Image.merge("RGBA", canale + [alfa]).save(tinta, "PNG")


def faActiv(tema, culoare, activ=DOSAR_ACTIV):
	"""active theme folder: copies of parts (colored masks), stare.json; moved at once"""
	parinte = os.path.dirname(activ)
	try:
		os.makedirs(parinte)
	except OSError:
		pass
	lucru = tempfile.mkdtemp(prefix=".activ-", dir=parinte)
	try:
		for nume, (_w, _h, fel) in PIESE.items():
			src = os.path.join(tema["dosar"], nume + ".png")
			dst = os.path.join(lucru, nume + ".png")
			if fel == "masca":
				coloreaza(src, dst, culoare)
			else:
				shutil.copyfile(src, dst)
		with open(os.path.join(lucru, "stare.json"), "w") as o:
			json.dump({"tema": tema["id"], "versiune": tema.get("versiune", "1"), "culoare": "#%02X%02X%02X" % tuple(culoare),
				"cand": int(time.time())}, o)
		vechi = activ + ".vechi"
		shutil.rmtree(vechi, ignore_errors=True)
		if os.path.isdir(activ):
			os.rename(activ, vechi)
		os.rename(lucru, activ)
		lucru = None
		shutil.rmtree(vechi, ignore_errors=True)
	finally:
		if lucru:
			shutil.rmtree(lucru, ignore_errors=True)


def stareActiv(activ=DOSAR_ACTIV):
	try:
		with open(os.path.join(activ, "stare.json")) as f:
			d = json.load(f)
		return d if isinstance(d, dict) else {}
	except (OSError, IOError, ValueError):
		return {}


def fundalDeIncarcat(ales, mediu=None, activ=DOSAR_ACTIV):
	"""True when skin.py loads skin_pro_fundal.xml: chosen background, not safe mode, active folder is its own and has all parts
	(missing picture would stop screen on construction)"""
	mediu = os.environ if mediu is None else mediu
	if not valid(ales) or mediu.get("HDS_MOD_SIGUR") == "1":
		return False
	if stareActiv(activ).get("tema") != ales:
		return False
	return all(os.path.isfile(os.path.join(activ, n + ".png")) for n in PIESE)


def _hex(culoare):
	return "#%02X%02X%02X" % tuple(culoare)


def _dinHex(text):
	"""'#RRGGBB' -> (r, g, b); None when not a color"""
	t = str(text or "").lstrip("#")
	if len(t) != 6:
		return None
	try:
		return (int(t[0:2], 16), int(t[2:4], 16), int(t[4:6], 16))
	except ValueError:
		return None


def pieseCerute(cale_xml):
	"""names of pictures from active folder requested by skin_pro_fundal.xml (comes with skin package, so can change
	on an update); None when file cannot be read"""
	try:
		with open(cale_xml, "rb") as f:
			text = f.read(4 * 1024 * 1024).decode("utf-8", "replace")
	except (OSError, IOError):
		return None
	return set(re.findall(re.escape(DOSAR_ACTIV) + r"/([A-Za-z0-9_]+)\.png", text))


def pozeleFisierului(cale_xml, activ=DOSAR_ACTIV):
	"""TDN0112S: all pictures requested by skin_pro_fundal.xml are in active folder (file comes with skin package and
	may request a new part that folder and theme lack). skin.py loads background only then; unread file = False."""
	cerute = pieseCerute(cale_xml)
	if cerute is None:
		return False
	return all(os.path.isfile(os.path.join(activ, n + ".png")) for n in cerute)


def _temaAleasa(ales_, teme=None):
	teme = temeLocale() if teme is None else teme
	tema = next((t for t in teme if t["id"] == ales_ and t.get("dosar")), None)
	if tema is None or citesteTema(tema["dosar"]) is None:
		return None
	return tema


# TDN0112S (TODO 15.11 12:45 TPR): active folder is made once, on background choice. Two things can leave it behind:
# updated skin package (skin_pro_fundal.xml requests a picture folder lacks; missing picture would stop screen on
# construction) and palette changed in Skin Settings, on receiver or from web (selection masks keep old color, and
# re-choosing same background replied "is already applied"). Both fix themselves at startup, from chosen theme.
def pregatesteActiv(ales_, cale_xml, mediu=None, activ=DOSAR_ACTIV, teme=None):
	"""at startup (skin.py), before skin_pro_fundal.xml: when file or PARTS list requests a picture chosen background's
	active folder lacks, folder is remade from theme, with color it was colored with. Does not throw; does nothing in
	safe mode. True when folder was remade."""
	try:
		mediu = os.environ if mediu is None else mediu
		if not valid(ales_) or mediu.get("HDS_MOD_SIGUR") == "1":
			return False
		st = stareActiv(activ)
		if st and st.get("tema") != ales_:
			return False
		cerute = set(PIESE) | (pieseCerute(cale_xml) or set())
		lipsa = [n for n in cerute if not os.path.isfile(os.path.join(activ, n + ".png"))]
		# only parts from PARTS can be made from the theme; a picture requested by a file that the theme does not have is not remade at
		# every boot (fundalDeIncarcat with cale_xml then leaves clean Pro)
		if not any(n in PIESE for n in lipsa):
			return False
		tema = _temaAleasa(ales_, teme)
		if tema is None:
			return False
		faActiv(tema, _dinHex(st.get("culoare")) or CULOARE_IMPLICITA, activ)
		return True
	except Exception as e:
		print("[HdsFundalPro] dosarul activ nu s-a refacut: %s" % e)
		return False


def recoloreaza(ales_, culoare=None, activ=DOSAR_ACTIV, teme=None):
	"""after skin has read its palette (skin.loadSkinData), before first screen: when palette selection color
	(hdsBrand) is not the one masks were colored with, masks are colored again. Does not throw. True when remade."""
	try:
		if not valid(ales_):
			return False
		st = stareActiv(activ)
		if st.get("tema") != ales_:
			return False
		culoare = tuple(culoare or culoareSelectie())
		if str(st.get("culoare", "")).upper() == _hex(culoare):
			return False
		tema = _temaAleasa(ales_, teme)
		if tema is None:
			return False
		faActiv(tema, culoare, activ)
		return True
	except Exception as e:
		print("[HdsFundalPro] recolorarea %s: %s" % (ales_, e))
		return False


def curataActiv(ales, activ=DOSAR_ACTIV):
	"""at startup (skin.py, before theme load): without chosen background, active folder left from "Pro without background" is deleted.
	True when something deleted."""
	if valid(ales) or not os.path.isdir(activ):
		return False
	shutil.rmtree(activ, ignore_errors=True)
	return True


def ales(config=None):
	try:
		v = _config(config).skin.fundal_pro.value
	except Exception:
		return FARA
	return v if valid(v) else FARA


def _salveaza(config, configfile):
	c = _config(config)
	c.skin.fundal_pro.save()
	if configfile is None:
		from Components.config import configfile as cf
		configfile = cf
	configfile.save()


def aplica(id_, config=None, configfile=None, teme=None, culoare=None, activ=DOSAR_ACTIV, traducere=None, temaTv=None):
	"""(good, message, reboot): sets background `id_` ("" = Pro without background). Choosing a background also sets Pro
	theme (HdsTemaTv.seteaza) when chosen theme is different. reboot = interface must be rebooted to be seen."""
	c = _config(config)
	from Components import HdsTemaTv as T
	temaTv = temaTv or T
	if not temaTv.skinImaginii(c):
		return False, _t(traducere, TEXT_ALT_SKIN), False
	if id_ == FARA:
		if ales(c) == FARA:
			return True, _t(traducere, TEXT_DEJA), False
		# the active folder is NOT deleted now: skin_pro_fundal.xml is still loaded and a screen opened before restart would
		# request its pictures (SkinError); curataActiv deletes it at the next boot, when the setting is empty
		c.skin.fundal_pro.value = FARA
		_salveaza(c, configfile)
		return True, _t(traducere, TEXT_APLICATA), True
	teme = temeLocale() if teme is None else teme
	tema = next((t for t in teme if t["id"] == id_ and t.get("dosar")), None)
	if tema is None or citesteTema(tema["dosar"]) is None:
		return False, _t(traducere, TEXT_PIESE_LIPSA), False
	culoare = culoare or culoareSelectie()
	if ales(c) == id_ and temaTv.aleasa(c) == "pro" and fundalDeIncarcat(id_, {}, activ) \
			and stareActiv(activ).get("versiune") == tema.get("versiune", "1") \
			and str(stareActiv(activ).get("culoare", "")).upper() == _hex(culoare):
		return True, _t(traducere, TEXT_DEJA), False
	try:
		faActiv(tema, culoare, activ)
	except Exception as e:
		print("[HdsFundalPro] aplicarea %s: %s" % (id_, e))
		return False, _t(traducere, TEXT_PIESE_LIPSA), False
	if temaTv.aleasa(c) != "pro":
		bun, mesaj, _schimbata = temaTv.seteaza("pro", config=c, configfile=configfile, traducere=traducere)
		if not bun:
			return False, mesaj, False
	c.skin.fundal_pro.value = id_
	_salveaza(c, configfile)
	return True, _t(traducere, TEXT_APLICATA), True


def stare(config=None, teme=None, server=None, motiv="", limba=None, traducere=None):
	"""List for screen and web: first row "Pro without background", then themes from the receiver, then those from the server that are not
	downloaded (or have a different version)."""
	c = _config(config)
	limba = limba or limbaInterfetei()
	teme = temeLocale() if teme is None else teme
	a = ales(c)
	randuri = [{"id": FARA, "nume": _t(traducere, TEXT_FARA), "sursa": "imagine", "aleasa": a == FARA, "previzualizare": ""}]
	locale = dict((t["id"], t) for t in teme)
	for t in teme:
		randuri.append({"id": t["id"], "nume": numeTema(t, limba), "sursa": t["sursa"], "aleasa": a == t["id"],
			"previzualizare": t.get("previzualizare", "")})
	for t in server or []:
		l = locale.get(t["id"])
		if l is not None and l.get("versiune") == t.get("versiune"):
			continue
		randuri.append({"id": t["id"], "nume": numeTema(t, limba), "sursa": "server", "aleasa": False,
			"previzualizare": t.get("previzualizare_locala", ""), "tema_server": t})
	try:
		tema_tv = c.skin.tema_tv.value
	except Exception:
		tema_tv = "clasic"
	nota = _t(traducere, TEXT_NU_PRO) if tema_tv != "pro" else ""
	if motiv == "retea":
		nota = _t(traducere, TEXT_FARA_RETEA)
	elif motiv == "nesemnat":
		nota = _t(traducere, TEXT_NESEMNAT)
	return {"ales": a, "randuri": randuri, "nota": nota, "descriere": _t(traducere, TEXT_DESCRIERE)}


def alege(rand, config=None, configfile=None, cere=None, traducere=None, dosar=DOSAR_DESCARCATE, activ=DOSAR_ACTIV,
		culoare=None, temaTv=None, liber=None):
	"""User step: one row from state()["rows"]. The theme from the server is downloaded first, then applied.
	(good, message, reboot). Called on a worker thread (downloading may take time)."""
	if rand.get("sursa") == "server":
		bun, motiv = descarca(rand["tema_server"], cere=cere, dosar=dosar, liber=liber)
		if not bun:
			return False, _t(traducere, TEXT_LOC if motiv == "loc" else TEXT_DESCARCARE_GRESITA), False
		teme = temeLocale((("descarcata", dosar),))
	else:
		teme = None
	return aplica(rand["id"], config=config, configfile=configfile, teme=teme, culoare=culoare, activ=activ,
		traducere=traducere, temaTv=temaTv)


# ---------------------------------------------------------------- work on thread (screen and web page) The
# server catalog is remembered for TIMP_CATALOG seconds and read on a thread (the interface thread does not wait for the network);
# theme previews from the server are downloaded next to it, in DOSAR_PREV_SERVER (verified with sha256 from the catalog).
# Choosing a row: download on thread, then applying and restarting the interface on the main thread (config and screens are
# not touched from another thread). Threads are started with _thread (as in HdsPython2Traducere/FRD: without threading.Thread.start,
# which can wait for an interpreter lock) and do not hold interface start or stop.
import threading

DOSAR_PREV_SERVER = "/tmp/hds-fundaluri-pro"
# /tmp is in RAM: at most this many previews (40 x 256 KB = 10 MB in the worst case).
MAX_PREV_SERVER = 40
TIMP_CATALOG = 600
_LACAT = threading.Lock()
_SERVER = {"teme": [], "motiv": "", "cand": 0, "citeste": False}
_LUCRU = {"id": None, "lucreaza": False, "bun": None, "mesaj": "", "repornire": False}


def _fir(functie):
	import _thread
	_thread.start_new_thread(functie, ())


def _peFirPrincipal(functie):
	try:
		from twisted.internet import reactor
		reactor.callFromThread(functie)
	except Exception as e:
		print("[HdsFundalPro] firul principal: %s" % e)


def previzualizariServer(teme, cere=None, dosar=DOSAR_PREV_SERVER, adresa=CATALOG):
	"""theme previews from the server, in folder/<id>.jpg (t["previzualizare_locala"])"""
	cere = cere or _cere
	baza = adresa.rsplit("/", 1)[0] + "/"
	try:
		os.makedirs(dosar)
	except OSError:
		pass
	for t in teme[:MAX_PREV_SERVER]:
		p = t.get("previzualizare")
		if not p:
			continue
		cale = os.path.join(dosar, t["id"] + ".jpg")
		try:
			if not os.path.isfile(cale) or hashlib.sha256(_citeste(cale, MAX_PREVIZUALIZARE)).hexdigest() != p["sha256"]:
				date = cere(baza + p["url"], p["marime"])
				if hashlib.sha256(date).hexdigest() != p["sha256"] or not esteJpeg(date):
					continue
				with open(cale + ".tmp", "wb") as o:
					o.write(date)
				os.rename(cale + ".tmp", cale)
			t["previzualizare_locala"] = cale
		except Exception as e:
			print("[HdsFundalPro] previzualizarea %s: %s" % (t["id"], e))


def server():
	"""(themes, motive, se_citeste) from memory"""
	with _LACAT:
		return list(_SERVER["teme"]), _SERVER["motiv"], _SERVER["citeste"]


def citesteServer(forteaza=False, cere=None, verifica=None, fir=None, cand=None):
	"""Starts reading the catalog on a thread, if not fresh or already in progress; True when started."""
	acum = time.time() if cand is None else cand
	with _LACAT:
		if _SERVER["citeste"] or (not forteaza and _SERVER["cand"] and acum - _SERVER["cand"] < TIMP_CATALOG):
			return False
		_SERVER["citeste"] = True

	def lucreaza():
		teme, motiv = [], "retea"
		try:
			teme, motiv = catalog(cere=cere, verifica=verifica)
			previzualizariServer(teme, cere=cere)
		finally:
			with _LACAT:
				_SERVER.update(teme=teme, motiv=motiv, cand=time.time(), citeste=False)
	(fir or _fir)(lucreaza)
	return True


def stareLucru():
	with _LACAT:
		return dict(_LUCRU)


def porneste(id_, sesiune=None, config=None, configfile=None, traducere=None, fir=None, peFirPrincipal=None, **cai):
	"""User step, from screen or web: choose row `id_` ("" = no background). The theme from the server is downloaded on a thread;
	applying and restarting the interface (TryQuitMainloop 3, when needed) are done on the main thread. False if another task is in
	progress or the row does not exist."""
	teme, motiv, _c = server()
	rand = next((r for r in stare(config=config, server=teme, motiv=motiv, traducere=traducere,
		teme=cai.get("teme"))["randuri"] if r["id"] == id_), None)
	if rand is None:
		return False
	with _LACAT:
		if _LUCRU["lucreaza"]:
			return False
		_LUCRU.update(id=id_, lucreaza=True, bun=None, mesaj="", repornire=False)

	def termina(bun, mesaj, repornire):
		with _LACAT:
			_LUCRU.update(lucreaza=False, bun=bun, mesaj=mesaj, repornire=repornire)
		if bun and repornire and sesiune is not None:
			try:
				from Screens.Standby import TryQuitMainloop
				sesiune.open(TryQuitMainloop, 3)
			except Exception as e:
				print("[HdsFundalPro] repornirea: %s" % e)

	def aplicaPrincipal(teme_aplicare):
		try:
			bun, mesaj, rep = aplica(id_, config=config, configfile=configfile, teme=teme_aplicare, traducere=traducere,
				activ=cai.get("activ", DOSAR_ACTIV), culoare=cai.get("culoare"), temaTv=cai.get("temaTv"))
		except Exception as e:
			print("[HdsFundalPro] aplicarea: %s" % e)
			bun, mesaj, rep = False, _t(traducere, TEXT_PIESE_LIPSA), False
		termina(bun, mesaj, rep)

	def lucreaza():
		teme_aplicare = cai.get("teme")
		try:
			if rand.get("sursa") == "server":
				dosar = cai.get("dosar", DOSAR_DESCARCATE)
				bun, m = descarca(rand["tema_server"], cere=cai.get("cere"), dosar=dosar, liber=cai.get("liber"))
				if not bun:
					termina(False, _t(traducere, TEXT_LOC if m == "loc" else TEXT_DESCARCARE_GRESITA), False)
					return
				teme_aplicare = temeLocale((("descarcata", dosar),))
		except Exception as e:
			print("[HdsFundalPro] lucrul: %s" % e)
			termina(False, _t(traducere, TEXT_DESCARCARE_GRESITA), False)
			return
		(peFirPrincipal or _peFirPrincipal)(lambda: aplicaPrincipal(teme_aplicare))
	(fir or _fir)(lucreaza)
	return True
