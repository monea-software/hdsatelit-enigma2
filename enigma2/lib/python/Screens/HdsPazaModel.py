# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPazaModel.py (screen): boot diagnosis on TV (Components/HdsDiagnostic.py). Appears automatically, instead of the
# interface, only when boot fails: image runs on a different receiver than the one it is built for, or receiver fingerprint
# cannot be read (Components/HdsPazaModel.py). The guard from enigma2.sh has already stopped the kit hook; showiframe
# (it provides the image on HDMI and remote control key path) started it only if it knows it writes nothing to the
# receiver (with label's UPD_PATH set in /proc/stb/info/upd_path, see guard). When showiframe hasn't started, on a
# real receiver it is possible the screen is not visible; same data remains in web interface (/protection-model), and code
# on the front display. When
# the receiver boots normally, the screen does not appear; the same screen opens from Menu > System Information
# > Boot diagnosis (HdsDiagnosticPornire), where OK and EXIT close it.
#
# Designed for a photo taken of the TV with a phone: from top to bottom title and software, main code large in the top
# right box, what the code means, table with what the receiver read versus what the software requires (one row per key,
# value colored by status and row code), then the request (photo to forum or to contact@hdsatelit.com),
# web page address, what the user can do, and QR code (web page address; without network address, an email to us with
# the code in the subject). Partition lists (only number and first difference) and logs do not enter the TV screen: they
# are on the web page. The address is found without sending anything to the network; while the network doesn't have
# an address yet, it tries again at 5 s, and the QR code is redrawn when the address arrives.
#
# Boot window does not close: OK and EXIT do nothing (interface does not proceed on a different receiver). Power button
# goes through global actions in mytest.py (PowerKey), which require ALLOW_SUSPEND: short press leads to standby
# (or off, depending on setting), and long press does what its setting says, on the same path as on InfoBar.
#
# Skin: resized at opening based on screen size (layout designed for 1920x1080) and rows (color of each value),
# using only the "Regular" font and hardcoded colors to ensure consistency across any skin. The screen searches for the
# name NUME_SKIN, which no skin contains: previous skins (and the skin used to build an alpha archive) use an old form
# <screen name="HdsPazaModel">, containing only the title and a phrase, which would otherwise take precedence. Values are 36 px at 1920x1080, code is 112 px; lengths are measured based on the 13 languages.
#
# HdsPazaModelRefuz: package refusal window during menu update (Screens/HdsSoftwareUpdate.py); plain text at the
# top, technical rows smaller below, and OK or EXIT closes it. HdsPazaModelIntrebare: questions on the same screen
# (package verification, final confirmation), with "Yes" / "No" selected via arrow keys and OK. The skin
# message window HDSatelit only has room for three rows, and these texts have more.

from enigma import eTimer, getDesktop

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Sources.StaticText import StaticText
try:
	from Components.Sources.CanvasSource import CanvasSource
except ImportError:  # tests on PC without Canvas
	CanvasSource = None


def _(text):
	from Components.HdsDiagnostic import traduce
	return traduce(text)


PAGINA_WEB = "/protection-model"
PORT_WEB_IMPLICIT = 80
# port the web interface listens on, written by HdsWebControl at boot (8080 when 80 was occupied)
CALE_PORT_ACUM = "/var/run/hdswebcontrol.port"
INTERVAL_ADRESA_MS = 5000
INCERCARI_ADRESA = 36

# colors (0x00RRGGBB in skin): background, code box amber, labels, values by status
FUNDAL = "#00101828"
CHIHLIMBAR = "#00f5b83d"
TEXT = "#00f2f4f8"
SLAB = "#00aab4c4"
CULORI_STARE = {
	"bun": "#00a8e6b4",
	"rau": "#00ff8a7a",
	"necitit": "#00ff8a7a",
	"avertisment": "#00f5b83d",
	"info": "#00f2f4f8",
}
# how many characters fit in value columns (36 px, skin Regular font HDSatelit: ~19,5 px per character)
MAX_CITIT = 32
MAX_CERUT = 29
RANDURI_MAX = 9
# name searched in skins: no skin has it, so enigma2 always takes the skin made here (the old form
# <screen name="HdsPazaModel"> from previous skins, with title and a phrase, is no longer used)
NUME_SKIN = "HdsDiagnosticPornireEcran"


def _scara(latime, inaltime):
	def x(v):
		return int(round(v * latime / 1920.0))

	def y(v):
		return int(round(v * inaltime / 1080.0))
	return x, y


def skinEcran(latime, inaltime, stari=None, cu_cod=True, cu_qr=True):
	"""Full-screen skin, calculated for `latime` x `inaltime` (layout designed on 1920x1080). `stari`: status
	of each table row (color of read value; at most RANDURI_MAX); cu_cod: code box; cu_qr: QR code
	location (only when CanvasSource exists)."""
	x, y = _scara(latime, inaltime)
	stari = list(stari or [])[:RANDURI_MAX]
	stari += ["info"] * (RANDURI_MAX - len(stari))
	v = {"l": latime, "h": inaltime, "fundal": FUNDAL, "chihlimbar": CHIHLIMBAR, "text": TEXT, "slab": SLAB,
		"mx": x(80), "cl": x(1760), "linie": max(2, y(4))}
	bucati = ["""
	<screen name="%(nume)s" position="0,0" size="%(l)d,%(h)d" flags="wfNoBorder" backgroundColor="%(fundal)s" title="Diagnosticul pornirii">""" % dict(v, nume=NUME_SKIN)]

	def eticheta(sursa, px, py, pl, ph, font, culoare, halign="left", valign="center", z=1):
		bucati.append('\n\t\t<widget source="%s" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" '
			'halign="%s" valign="%s" foregroundColor="%s" backgroundColor="%s" transparent="1" zPosition="%d" />' % (
				sursa, x(px), y(py), x(pl), y(ph), y(font), halign, valign, culoare, FUNDAL, z))
	lat_titlu = 1320 if cu_cod else 1760
	eticheta("titlu", 80, 34, lat_titlu, 76, 54, "#00ffffff")
	eticheta("software", 80, 112, lat_titlu, 44, 30, SLAB)
	if cu_cod:
		bucati.append('\n\t\t<eLabel position="%d,%d" size="%d,%d" backgroundColor="%s" zPosition="1" />' % (
			x(1440), y(28), x(400), y(168), CHIHLIMBAR))
		bucati.append('\n\t\t<widget source="cod_eticheta" render="Label" position="%d,%d" size="%d,%d" '
			'font="Regular;%d" halign="center" valign="center" foregroundColor="%s" backgroundColor="%s" '
			'transparent="1" zPosition="2" />' % (x(1440), y(34), x(400), y(34), y(28), FUNDAL, CHIHLIMBAR))
		bucati.append('\n\t\t<widget source="cod" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" '
			'halign="center" valign="center" foregroundColor="%s" backgroundColor="%s" transparent="1" '
			'zPosition="2" />' % (x(1440), y(66), x(400), y(124), y(112), FUNDAL, CHIHLIMBAR))
	bucati.append('\n\t\t<eLabel position="%(mx)d,%(ly)d" size="%(cl)d,%(linie)d" backgroundColor="%(chihlimbar)s" '
		'zPosition="1" />' % dict(v, ly=y(206)))
	eticheta("mesaj", 80, 222, 1760, 96, 33, TEXT, valign="top")
	eticheta("h_citit", 500, 318, 640, 36, 26, SLAB)
	eticheta("h_cerut", 1160, 318, 580, 36, 26, SLAB)
	eticheta("h_cod", 1750, 318, 90, 36, 26, SLAB)
	for i, stare in enumerate(stari):
		ry = 356 + 48 * i
		eticheta("r%d_e" % i, 80, ry, 410, 46, 34, SLAB)
		eticheta("r%d_g" % i, 500, ry, 640, 46, 36, CULORI_STARE.get(stare, TEXT))
		eticheta("r%d_a" % i, 1160, ry, 580, 46, 36, TEXT)
		eticheta("r%d_c" % i, 1750, ry, 90, 46, 28, CULORI_STARE["rau"])
	lat_jos = 1480 if (cu_qr and CanvasSource is not None) else 1760
	eticheta("rugaminte", 80, 786, lat_jos, 96, 33, "#00ffffff", valign="top")
	eticheta("nota", 80, 886, lat_jos, 46, 34, TEXT)
	eticheta("cefaci", 80, 936, lat_jos, 112, 28, SLAB, valign="top")
	if cu_qr and CanvasSource is not None:
		bucati.append('\n\t\t<widget source="qr" render="Canvas" position="%d,%d" size="%d,%d" zPosition="2" />' % (
			x(1600), y(800), min(x(240), y(240)), min(x(240), y(240))))
	bucati.append("\n\t</screen>")
	return "".join(bucati)


def portWeb():
	"""Port the web interface listens on (CALE_PORT_ACUM), then the HdsWebControl plugin setting, then the default one"""
	try:
		with open(CALE_PORT_ACUM, encoding="ascii") as f:
			port = int(f.read(16).strip())
		if 0 < port < 65536:
			return port
	except (IOError, OSError, ValueError):
		pass
	try:
		from Components.config import config
		return int(config.plugins.hdswebcontrol.port.value)
	except Exception:
		return PORT_WEB_IMPLICIT


def adresaIp():
	"""IPv4 address of the receiver on the local network, or "". First the default route interface (a UDP connect only
	chooses the route, sends nothing), then eth0 and wlan0 read from the kernel (SIOCGIFADDR)."""
	import socket
	ip = ""
	try:
		s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
		try:
			s.connect(("192.0.2.1", 9))
			ip = s.getsockname()[0]
		finally:
			s.close()
	except (OSError, socket.error, ValueError):
		ip = ""
	if not ip or ip.startswith("0.") or ip.startswith("127."):
		ip = ""
		try:
			import fcntl
			import struct
			s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
			try:
				for nume in ("eth0", "wlan0"):
					try:
						date = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", nume.encode("ascii")))
						ip = socket.inet_ntoa(date[20:24])
						break
					except (OSError, IOError):
						continue
			finally:
				s.close()
		except (ImportError, OSError, socket.error):
			ip = ""
	return ip if ip and not ip.startswith("0.") and not ip.startswith("127.") else ""


def adresaWeb(ip=None, port=None):
	"""http://<ip>[:port]/protection-model, or "" while the receiver has no network address"""
	ip = adresaIp() if ip is None else ip
	if not ip:
		return ""
	port = portWeb() if port is None else port
	return "http://%s%s%s" % (ip, "" if port == 80 else ":%d" % port, PAGINA_WEB)


def textNota(adresa):
	"""Row with web page address (Components/HdsDiagnostic.textAdresa)"""
	from Components import HdsDiagnostic
	return HdsDiagnostic.textAdresa(adresa)


def texte(verdict, adresa="", din_meniu=False, limba=None, cale_setari=None, dosar_po=None):
	"""Screen texts from Components.HdsPazaModel.verdict(): {title, software, code, message, request,
	note, whattodo, codes, rows (for TV)}"""
	from Components import HdsDiagnostic as D
	from Components import HdsPazaModel as M
	D.pregatesteLimba(limba, cale_setari, dosar_po)
	coduri = D.coduri(verdict)
	cod = coduri[0] if coduri else ""
	nota_model = ""
	if not cod and verdict.get("stare") == M.STARE_POTRIVIT:
		nota_model = M.avertizareTrio(verdict.get("reguli"), verdict.get("amprenta"))
	if din_meniu:
		titlu = _(D.TITLU_MENIU)
	else:
		titlu = D.titluCod(cod) if cod else M.mesajStare(verdict)[0]
	if cod:
		mesaj = D.textCod(cod)
		if len(coduri) > 1:
			mesaj += " " + _("Alte coduri: %s.") % ", ".join(coduri[1:])
	elif nota_model:
		mesaj = nota_model
	elif verdict.get("stare") == M.STARE_POTRIVIT and verdict.get("avertismente"):
		mesaj = _("Pornirea a reușit. Câteva valori diferă de cele așteptate: modelul nu este încă confirmat.")
	elif verdict.get("stare") == M.STARE_POTRIVIT:
		mesaj = _("Pornirea a reușit: receptorul se potrivește cu software-ul.")
	else:
		mesaj = M.mesajStare(verdict)[1][0]
	if din_meniu:
		cefaci = _("OK sau EXIT închide fereastra.")
	else:
		cefaci = D.ceFaci()
		if verdict.get("stare") == M.STARE_NEPOTRIVIT:
			# the read model has its own page (Components/HdsPazaModel.MODELE_PLACI): after the diagnostic code, the message
			# names the receiver, and whattodo leads to its image
			a = verdict.get("amprenta_verdict") or verdict.get("amprenta") or {}
			pagina = M.paginaModel(a)
			if pagina:
				mesaj += " " + M.textAlTau(a, verdict.get("reguli"), verdict.get("nepotriviri"))
				cefaci = _("Imaginea pentru receptorul tău și pașii de instalare: %s") % pagina
			elif not M.marcaRecuperare(a, verdict.get("reguli")):
				cefaci = M.mesajFaraScriere() + " " + M.recuperareGenerica()
	if D.notaSlot(verdict):
		cefaci = D.notaSlot(verdict) + " " + cefaci
	return {"titlu": titlu, "software": D.software(verdict), "cod": cod, "coduri": coduri, "mesaj": mesaj,
		"rugaminte": D.rugaminte() if cod else "", "nota": D.textAdresa(adresa), "cefaci": cefaci,
		"randuri": D.randuri(verdict, tv=True)[:RANDURI_MAX]}


def textePornire(verdict, radacina=None):
	"""PMA6 (GRA, TODO 18.11 05:25): boot sentences with another location's kernel, same as on web page /protection-model
	(Components/HdsDiagnostic.pornireAmestecata and textePornireAmestecata, called like paza_model_web); []
	when boot is suitable or verification doesn't apply. Reads boot files: only on separate thread."""
	from Components import HdsDiagnostic as D
	from Components import HdsPazaModel as M
	stare = (verdict or {}).get("stare")
	if stare == getattr(M, "STARE_NU_SE_APLICA", "nu-se-aplica"):
		return []
	# menu path to the right place only when guard has passed, like on the web page
	return D.textePornireAmestecata(D.pornireAmestecata(radacina), interfata=stare == getattr(M, "STARE_POTRIVIT", "potrivit"))


def puneTextePornire(texte_ecran, propozitii):
	"""(field, text) for mixed boot sentences: after the code phrase, instead of the request (photo no longer
	required), like on the backup page (tools/hds-rezerva-ecran.py); None without sentences. Measured with
	skin font: in Romanian, boot sentences (mix and foreign kernel, or mix and menu path) take 2 rows out of the
	2 field rows."""
	if not propozitii:
		return None
	return "rugaminte", " ".join(propozitii)


def textePazaVechi(verdict, adresa="", din_meniu=False):
	"""Backup for texts(), if diagnostic fails (unexpected verdict): model guard message as before, without code and
	without table, so the screen is visible anyway"""
	titlu, fraze, tehnice = "", [], []
	try:
		from Components import HdsPazaModel as M
		titlu, fraze, tehnice = M.mesajStare(verdict or {})
	except Exception as eroare:
		print("[HdsPazaModel] mesajul pazei: %s" % eroare)
	adresa_text = ""
	try:
		adresa_text = textNota(adresa)
	except Exception:
		adresa_text = adresa
	return {"titlu": titlu or "HD Satelit", "software": "", "cod": "", "coduri": [], "mesaj": " ".join(fraze[:2]),
		"rugaminte": "\n".join(tehnice[:2]), "nota": adresa_text,
		"cefaci": _("OK sau EXIT închide fereastra.") if din_meniu else " ".join(fraze[2:]), "randuri": []}


def deseneazaQr(ecran, sursa, text):
	"""QR code of the text on CanvasSource's `sursa` (size from widget), or empty space. -> True if drawn"""
	try:
		c = ecran[sursa]
	except (KeyError, TypeError):
		return False
	latime = inaltime = 0
	for r in getattr(ecran, "renderer", []) or []:
		if getattr(r, "source", None) is c and getattr(r, "instance", None) is not None:
			latime, inaltime = r.instance.size().width(), r.instance.size().height()
	if not latime:
		return False
	try:
		if text:
			from Components.HdsQr import deseneaza
			deseneaza(c, text, latime, inaltime)
		else:
			c.clear()
			c.fill(0, 0, latime, inaltime, 0x00101828)
		c.flush()
		return True
	except Exception as eroare:
		print("[HdsPazaModel] codul QR: %s" % eroare)
		return False


def skinRefuz(latime, inaltime):
	"""Refusal window, in the middle of the screen, calculated for `latime` x `inaltime` (layout on 1920x1080)."""
	x, y = _scara(latime, inaltime)
	fl, fh = x(1400), y(800)
	return """
	<screen name="HdsPazaModelRefuz" position="center,center" size="%(fl)d,%(fh)d" flags="wfNoBorder" backgroundColor="#00101828" title="Software-ul nu se poate instala">
		<eLabel position="0,0" size="%(fl)d,%(linie)d" backgroundColor="#00f5b83d" zPosition="1" />
		<widget source="titlu" render="Label" position="%(mx)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(tf)d" halign="left" valign="center" foregroundColor="#00ffffff" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="mesaj" render="Label" position="%(mx)d,%(my)d" size="%(cl)d,%(mh)d" font="Regular;%(mf)d" halign="left" valign="top" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="tehnic" render="Label" position="%(mx)d,%(ey)d" size="%(cl)d,%(eh)d" font="Regular;%(ef)d" halign="left" valign="top" foregroundColor="#00aab4c4" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="nota" render="Label" position="%(mx)d,%(ny)d" size="%(cl)d,%(nh)d" font="Regular;%(ef)d" halign="left" valign="center" foregroundColor="#00aab4c4" backgroundColor="#00101828" transparent="1" zPosition="1" />
	</screen>""" % {
		"fl": fl, "fh": fh, "linie": max(2, y(4)), "mx": x(50), "cl": fl - 2 * x(50),
		"ty": y(25), "th": y(65), "tf": y(44),
		"my": y(105), "mh": y(330), "mf": y(30),
		"ey": y(445), "eh": y(275), "ef": y(24),
		"ny": y(735), "nh": y(45),
	}


def texteRefuz(text):
	"""(message, technical) from Components.HdsPazaModel.textRefuz text: technical rows come after an empty row"""
	parti = (text or "").split("\n\n", 1)
	return parti[0], (parti[1] if len(parti) > 1 else "")


def skinIntrebare(latime, inaltime, randuri_mesaj=9, randuri_tehnic=6):
	"""Window for a "Yes" / "No" question, in the middle of the screen: title, text (at most `randuri_mesaj`
	rows), smaller technical rows (at most `randuri_tehnic`), the two choices and key note. Window
	height follows the number of rows (layout on 1920x1080)."""
	x, y = _scara(latime, inaltime)
	fl = x(1400)
	ty, th = 25, 65
	my = ty + th + 15
	mh = randuri_mesaj * 41
	ey = my + mh + 10
	eh = max(1, randuri_tehnic) * 33 if randuri_tehnic else 1
	ly = ey + eh + 15
	lh = 2 * 56
	ny = ly + lh + 15
	nh = 45
	fh = ny + nh + 20
	return """
	<screen name="HdsPazaModelIntrebare" position="center,center" size="%(fl)d,%(fh)d" flags="wfNoBorder" backgroundColor="#00101828" title="Întrebare">
		<eLabel position="0,0" size="%(fl)d,%(linie)d" backgroundColor="#00f5b83d" zPosition="1" />
		<widget source="titlu" render="Label" position="%(mx)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(tf)d" halign="left" valign="center" foregroundColor="#00ffffff" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="mesaj" render="Label" position="%(mx)d,%(my)d" size="%(cl)d,%(mh)d" font="Regular;%(mf)d" halign="left" valign="top" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="tehnic" render="Label" position="%(mx)d,%(ey)d" size="%(cl)d,%(eh)d" font="Regular;%(ef)d" halign="left" valign="top" foregroundColor="#00aab4c4" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget name="alegeri" position="%(mx)d,%(ly)d" size="%(ll)d,%(lh)d" font="Regular;%(lf)d" itemHeight="%(ih)d" foregroundColor="#00f2f4f8" backgroundColor="#00101828" foregroundColorSelected="#00101828" backgroundColorSelected="#00f5b83d" transparent="0" zPosition="1" />
		<widget source="nota" render="Label" position="%(mx)d,%(ny)d" size="%(cl)d,%(nh)d" font="Regular;%(ef)d" halign="left" valign="center" foregroundColor="#00aab4c4" backgroundColor="#00101828" transparent="1" zPosition="1" />
	</screen>""" % {
		"fl": fl, "fh": y(fh), "linie": max(2, y(4)), "mx": x(50), "cl": fl - 2 * x(50),
		"ty": y(ty), "th": y(th), "tf": y(44),
		"my": y(my), "mh": y(mh), "mf": y(30),
		"ey": y(ey), "eh": max(1, y(eh)), "ef": y(24),
		"ly": y(ly), "lh": y(lh), "ll": x(600), "lf": y(32), "ih": y(56),
		"ny": y(ny), "nh": y(nh),
	}


class _FereastraAsezata(object):
	"""Large windows in the theme (HdsPazaModelRefuz, HdsPazaModelIntrebare; design-web-stitch/skin-pro/messages): height based on text, so
	no large gaps remain. The skin requests them using the cardTehnic widget; skinRefuz and skinIntrebare remain fixed."""

	def _puneDecor(self):
		try:
			from Components.Label import Label
		except ImportError:  # tests on PC, without Label
			return
		for nume in ("felBara", "ramaDr", "ramaJos", "cardTehnic", "linieJos"):
			self[nume] = Label("")
		self["eticheta_tehnic"] = Label(_("Detalii"))
		self.onLayoutFinish.append(self._aseaza)

	def _instantaSursei(self, nume):
		for r in getattr(self, "renderer", []) or []:
			if getattr(r, "source", None) is self[nume] and getattr(r, "instance", None) is not None:
				return r.instance
		return None

	def _aseaza(self):
		try:
			# every component has an instance; only those in the skin have attributes
			if self["cardTehnic"].skinAttributes is not None:
				self._aseazaDupaText()
		except Exception as eroare:
			print("[HdsPazaModel] asezarea ferestrei: %s" % eroare)

	def _aseazaDupaText(self):
		from enigma import eSize, ePoint, fontRenderClass
		ecran = getDesktop(0).size().height()

		def px(v):
			return int(round(v * ecran / 1080.0))
		randare = fontRenderClass.getInstance()

		def inaltimeText(w, maxima):
			rand = int(randare.getLineHeight(w.getFont()) or 0) or px(40)
			nevoie = max(1, -(-(w.calculateSize().height() - 2) // rand)) * rand
			return min(nevoie, max(rand, (maxima // rand) * rand))
		mesaj, tehnic, nota = self._instantaSursei("mesaj"), self._instantaSursei("tehnic"), self._instantaSursei("nota")
		card, eticheta, linie = self["cardTehnic"].instance, self["eticheta_tehnic"].instance, self["linieJos"].instance
		alegeri = self["alegeri"].instance if "alegeri" in self else None
		spatiu = px(16)
		inaltimeAlegeri = (spatiu + alegeri.size().height()) if alegeri is not None else 0
		jos = spatiu + 1 + px(12) + nota.size().height() + px(14)
		loc = ecran - 2 * px(20) - mesaj.position().y() - inaltimeAlegeri - jos
		cuTehnic = bool(self["tehnic"].text)
		# technical rows are entitled to at least 4 rows, simple text to the rest
		inaltimeEticheta = eticheta.size().height()
		rezervaTehnic = (spatiu + px(10) + inaltimeEticheta + px(10) + 4 * px(36)) if cuTehnic else 0
		hMesaj = inaltimeText(mesaj, loc - rezervaTehnic)
		mesaj.resize(eSize(mesaj.size().width(), hMesaj))
		y = mesaj.position().y() + hMesaj
		if cuTehnic:
			y += spatiu
			card.move(ePoint(card.position().x(), y))
			eticheta.move(ePoint(eticheta.position().x(), y + px(10)))
			ty = y + px(10) + inaltimeEticheta
			hTehnic = inaltimeText(tehnic, loc - hMesaj - spatiu - px(10) - inaltimeEticheta - px(10))
			tehnic.move(ePoint(tehnic.position().x(), ty))
			tehnic.resize(eSize(tehnic.size().width(), hTehnic))
			hCard = px(10) + inaltimeEticheta + hTehnic + px(10)
			card.resize(eSize(card.size().width(), hCard))
			y += hCard
		else:
			for w in (card, eticheta, tehnic):
				w.hide()
		if alegeri is not None:
			y += spatiu
			alegeri.move(ePoint(alegeri.position().x(), y))
			y += alegeri.size().height()
		y += spatiu
		linie.move(ePoint(linie.position().x(), y))
		y += 1 + px(12)
		nota.move(ePoint(nota.position().x(), y))
		y += nota.size().height() + px(14)
		for nume in ("felBara", "ramaDr"):
			w = self[nume].instance
			w.resize(eSize(w.size().width(), y))
		self["ramaJos"].instance.move(ePoint(0, y - 1))
		latime = self.instance.size().width()
		self.instance.resize(eSize(latime, y))
		self.instance.move(ePoint(self.instance.position().x(), max(0, (ecran - y) // 2)))


class HdsPazaModelRefuz(Screen, _FereastraAsezata):
	"""text: guard refusal for a package (Components.HdsPazaModel.textRefuz); OK or EXIT closes."""

	def __init__(self, session, text, titlu=None):
		marime = getDesktop(0).size()
		self.skin = skinRefuz(marime.width(), marime.height())
		Screen.__init__(self, session)
		titlu = titlu or _("Software-ul nu se poate instala")
		mesaj, tehnic = texteRefuz(text)
		self.setTitle(titlu)
		self["titlu"] = StaticText(titlu)
		self["mesaj"] = StaticText(mesaj)
		self["tehnic"] = StaticText(tehnic)
		self["nota"] = StaticText(_("OK sau EXIT închide fereastra."))
		self._puneDecor()
		self["actiuni"] = ActionMap(["OkCancelActions"], {
			"ok": self.close,
			"cancel": self.close,
		}, -1)


class HdsPazaModelIntrebare(Screen, _FereastraAsezata):
	"""A two-choice question; close(True) for the first ("Yes ..."), close(False) for "No" or EXIT.
	text: simple text, then, after an empty row, technical rows (like texteRefuz). implicit_da: choice at
	opening."""

	def __init__(self, session, text, titlu, da=None, nu=None, implicit_da=False, randuri_mesaj=9, randuri_tehnic=6):
		marime = getDesktop(0).size()
		self.skin = skinIntrebare(marime.width(), marime.height(), randuri_mesaj, randuri_tehnic)
		Screen.__init__(self, session)
		mesaj, tehnic = texteRefuz(text)
		self.setTitle(titlu)
		self._implicit = 0 if implicit_da else 1
		self["titlu"] = StaticText(titlu)
		self["mesaj"] = StaticText(mesaj)
		self["tehnic"] = StaticText(tehnic)
		self["alegeri"] = MenuList([da or _("Da"), nu or _("Nu")])
		self["nota"] = StaticText(_("Săgețile sus și jos aleg, OK confirmă, EXIT înseamnă Nu."))
		self._puneDecor()
		self["actiuni"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"ok": self._ok,
			"cancel": self._nu,
			"up": self._sus,
			"down": self._jos,
		}, -1)
		self.onLayoutFinish.append(self._laInceput)

	def _laInceput(self):
		self["alegeri"].moveToIndex(self._implicit)

	def _sus(self):
		self["alegeri"].up()

	def _jos(self):
		self["alegeri"].down()

	def _ok(self):
		self.close(self["alegeri"].getSelectionIndex() == 0)

	def _nu(self):
		self.close(False)


class HdsPazaModel(Screen):
	"""Boot diagnostic. verdict: Components.HdsPazaModel.verdict() dict; without it, it reads now.
	din_meniu=False: boot screen (doesn't close); True: opened from menu (OK and EXIT close it)."""

	# standby stops the channel (none running here); mytest.py PowerKey requests the attribute for standby and power off
	ALLOW_SUSPEND = Screen.SUSPEND_STOPS
	DIN_MENIU = False

	def __init__(self, session, verdict=None, din_meniu=None):
		self.din_meniu = self.DIN_MENIU if din_meniu is None else bool(din_meniu)
		if verdict is None:
			from Components import HdsPazaModel
			verdict = HdsPazaModel.verdict()
		self._verdict = verdict
		adresa = adresaWeb()
		try:
			t = texte(verdict, adresa, self.din_meniu)
		except Exception as eroare:
			# screen must be visible even when diagnostic doesn't work: guard message, without code and without table
			print("[HdsPazaModel] diagnosticul: %s" % eroare)
			t = textePazaVechi(verdict, adresa, self.din_meniu)
		self._texte = t
		marime = getDesktop(0).size()
		self.skin = skinEcran(marime.width(), marime.height(), [r["stare"] for r in t["randuri"]], bool(t["cod"]))
		Screen.__init__(self, session)
		# same name as NUME_SKIN, written directly (skin form test reads name with ast)
		self.skinName = ["HdsDiagnosticPornireEcran"]
		self.setTitle(t["titlu"])
		self["titlu"] = StaticText(t["titlu"])
		self["software"] = StaticText(t["software"])
		self["cod_eticheta"] = StaticText(_("Cod") if t["cod"] else "")
		self["cod"] = StaticText(t["cod"])
		self["mesaj"] = StaticText(t["mesaj"])
		self["h_citit"] = StaticText(_("Citit pe receptor"))
		self["h_cerut"] = StaticText(_("Cerut de software"))
		# code column has header only when any row has a code
		self["h_cod"] = StaticText(_("Cod") if any(r.get("cod") for r in t["randuri"]) else "")
		for i in range(RANDURI_MAX):
			r = t["randuri"][i] if i < len(t["randuri"]) else {}
			self["r%d_e" % i] = StaticText(r.get("eticheta", ""))
			self["r%d_g" % i] = StaticText(r.get("citit", ""))
			self["r%d_a" % i] = StaticText(r.get("cerut", ""))
			self["r%d_c" % i] = StaticText(r.get("cod", ""))
		self["rugaminte"] = StaticText(t["rugaminte"])
		self["nota"] = StaticText(t["nota"])
		self["cefaci"] = StaticText(t["cefaci"])
		self._qr_text = self._textQr(adresa)
		if CanvasSource is not None:
			self["qr"] = CanvasSource()
			self.onLayoutFinish.append(self._deseneazaQr)
		if self.din_meniu:
			self["actiuni"] = ActionMap(["OkCancelActions"], {
				"ok": self.close,
				"cancel": self.close,
			}, -1)
		else:
			# OK and EXIT are caught here so they don't close the window
			self["actiuni"] = ActionMap(["OkCancelActions"], {
				"ok": self.nimic,
				"cancel": self.nimic,
			}, -1)
		self._incercari = 0
		self._ceas = None
		if not adresa:
			self._ceas = eTimer()
			try:
				self._legatura = self._ceas.timeout.connect(self._cautaAdresa)
			except AttributeError:
				self._ceas.callback.append(self._cautaAdresa)
			self._ceas.start(INTERVAL_ADRESA_MS, False)
		self.onClose.append(self._laInchidere)
		# PMA6: boot with another location's kernel, on a separate thread (boot files are not read on the interface thread)
		self._lucrarePornire = None
		try:
			from Components.HdsPazaModel import LucrareFundal
			self._lucrarePornire = LucrareFundal(lambda: textePornire(verdict), self._dupaPornire)
		except Exception as eroare:
			print("[HdsPazaModel] pornirea amestecata: %s" % eroare)
		if not self.din_meniu:
			print("[HdsPazaModel] pornirea nu a reusit: %s | %s" % (" ".join(t["coduri"]) or "-", " | ".join(
				"%s=%s" % (r["cheie"], r["citit"]) for r in t["randuri"])))

	def _textQr(self, adresa):
		from Components import HdsDiagnostic
		try:
			return HdsDiagnostic.textQr(adresa, self._verdict)
		except Exception as eroare:
			print("[HdsPazaModel] textul codului QR: %s" % eroare)
			return ""

	def _deseneazaQr(self):
		deseneazaQr(self, "qr", self._qr_text)

	def _cautaAdresa(self):
		self._incercari += 1
		adresa = adresaWeb()
		if adresa:
			self["nota"].setText(textNota(adresa))
			self._qr_text = self._textQr(adresa)
			self._deseneazaQr()
		if adresa or self._incercari >= INCERCARI_ADRESA:
			self._ceas.stop()

	def _dupaPornire(self, propozitii, eroare):
		self._lucrarePornire = None
		if eroare:
			print("[HdsPazaModel] pornirea amestecata: %s" % eroare)
			return
		camp = puneTextePornire(self._texte, propozitii)
		if camp:
			self[camp[0]].setText(camp[1])

	def _laInchidere(self):
		if self._ceas is not None:
			self._ceas.stop()
		if getattr(self, "_lucrarePornire", None) is not None:
			self._lucrarePornire.opreste()
			self._lucrarePornire = None

	def nimic(self):
		pass


class HdsDiagnosticPornire(HdsPazaModel):
	"""Boot diagnostic opened from Menu > System Information: same data, OK or EXIT close it."""

	DIN_MENIU = True
