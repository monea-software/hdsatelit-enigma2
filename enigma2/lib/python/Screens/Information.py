# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Screens in "System Information": About image, Receiver and processor, Tuners, Memory, Disks and storage, Network.
# Each populate() writes the screen text to self["text"] (the only thing it touches, so the /information web page
# can call it on a dummy object); the text has the form from Components/HdsInformatiiTabel.py (sections, label /
# value rows), and the TV screen shows it as a two-column table, like HDMI Information. The BLUE key shows the
# raw text, the same text. Up, Down, Left, Right, CH+ and CH- change the page, in the table and in the raw text, and
# the bottom row says the page. Table rows start with the row itself, not with None: the list from C++
# (lib/gui/elistbox.cpp, lib/gui/elistboxcontent.cpp) moves the page only on selectable rows and counts a row starting
# with None as unselectable, so the table stayed on the first page (e.g., "About image"). Texts too long for their
# cell break into multiple lines (HdsInformatiiTabel.broken), as in the raw text, instead of being shortened.

import os
import re
import socket
import struct
import sys
from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.ScrollLabel import ScrollLabel
from Components.About import about
from Components import HdsRecuperare
from Components.NimManager import nimmanager
from Components.Harddisk import harddiskmanager


def _get_iface_ip(ifname):
	try:
		import fcntl
		s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
		return socket.inet_ntoa(fcntl.ioctl(
			s.fileno(),
			0x8915, # SIOCGIFADDR
			struct.pack('256s', ifname[:15].encode('utf-8'))
		)[20:24])
	except Exception:
		return ""

def _get_iface_netmask(ifname):
	try:
		import fcntl
		s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
		return socket.inet_ntoa(fcntl.ioctl(
			s.fileno(),
			0x891b, # SIOCGIFNETMASK
			struct.pack('256s', ifname[:15].encode('utf-8'))
		)[20:24])
	except Exception:
		return ""

def _get_default_gateway():
	try:
		with open("/proc/net/route", "r") as f:
			for line in f.readlines()[1:]:
				fields = line.strip().split()
				if len(fields) >= 3 and fields[1] == "00000000":
					iface = fields[0]
					gw_int = int(fields[2], 16)
					gw_ip = socket.inet_ntoa(struct.pack("<L", gw_int))
					return iface, gw_ip
	except Exception:
		pass
	return "", ""

def _get_dns_servers():
	import ipaddress
	ns = []
	try:
		with open("/etc/resolv.conf", "r") as f:
			for line in f:
				line = line.strip()
				parts = line.split()
				if len(parts) >= 2 and parts[0] == "nameserver":
					try:
						address = ipaddress.ip_address(parts[1])
					except ValueError:
						continue
					if not address.is_unspecified and str(address) not in ns:
						ns.append(str(address))
	except Exception:
		pass
	return ns


def _interfaceName(iface):
	if iface.startswith(("eth", "en")):
		return _("Wired (%s)") % iface
	if iface.startswith(("wlan", "wl")):
		return _("Wi-Fi (%s)") % iface
	return iface


def _interfataWeb():
	"""(address, name) of the web interface, for the Network screen and its web page /information/network: http://<IP>[:port]
	after the default route (HdsWebControl.adresaWeb) and http://<name .local>[:port] only when avahi actually publishes it
	now (HdsComutareRetea.nume_local_stiut: last name read by the switch thread, without file reading on the interface
	thread). ("", "") without network or with web interface off. The IP address also works on phones that do not find the
	.local name (old Android, VPN), so it is written first; the QR code (yellow
	key, Screens/HdsWebTelefon.py) uses it."""
	try:
		from Plugins.Extensions.HdsWebControl.plugin import adresaWeb, initConfigHdsWebControl
		from Components.config import config
		initConfigHdsWebControl()
		if not config.plugins.hdswebcontrol.activ.value:
			return "", ""
		adresa = adresaWeb() or ""
	except Exception as e:
		print("[Information] adresa interfetei web: %r" % (e,))
		return "", ""
	if not adresa:
		return "", ""
	try:
		from Components.HdsComutareRetea import nume_local_stiut
		nume = nume_local_stiut()
	except Exception as e:
		print("[Information] numele .local: %r" % (e,))
		nume = ""
	gazda = adresa.split("//", 1)[-1]
	port = gazda[gazda.index(":"):] if ":" in gazda else ""
	return adresa, ("http://%s%s" % (nume, port) if nume else "")


def _rand(eticheta, valoare, prefix="  "):
	"""A label / value row in the form read by Components/HdsInformatiiTabel.py (and aligned in the raw text); a
	label longer than the column (a translation) still gets two spaces after ":", so it does not stick to the value."""
	return "%s%s%s" % (prefix, (eticheta + ":").ljust(max(26, len(eticheta) + 3)), valoare)


def _mb(mb):
	"""Whole MB under 1 GB, over in GB with one decimal and comma, as in the rest of the image."""
	if mb < 1024:
		return _("%d MB") % mb
	return (_("%.1f GB") % (mb / 1024.0)).replace(".", ",")


def _dinTotal(folosit, total):
	""""1,2 GB of 3,6 GB (33%)"."""
	if total <= 0:
		return _mb(folosit)
	return _("%(folosit)s din %(total)s (%(procent)d%%)") % {"folosit": _mb(folosit), "total": _mb(total),
		"procent": int(folosit * 100 / total)}


# table colors: from the HDSatelit skin, otherwise the same as numbers (0xRRGGBB) "blue"
# and "albastru_fond": label with the names of beta testers who sent their own receiver to HD Satelit and the one in their legend
# (About image): blue text on white background, as on the site, on the forum and in the web page (#0A5BC4 on FFFFFF, contrast
# #6,4:1; the white background remains white on the dark theme)
_CULORI = {"titlu": ("hdsBrandLight", 0x9FB4FF), "eticheta": ("hdsLabel", 0xAEB9CC), "valoare": ("hdsText", 0xF2F4F8),
	"sina": ("hdsTrack", 0x2A3350), "umplere": ("hdsBrandLight", 0x9FB4FF), "linie": ("hdsTrack", 0x2A3350),
	"albastru": ("hdsTesterTrimis", 0x0A5BC4), "albastru_fond": ("hdsTesterTrimisFond", 0xFFFFFF),
	"caseta": ("hdsCell", 0x282D3F), "caseta_linie": ("hdsPanelSolid", 0x10162A),
	# TAB1412A: table rows with a problem (red) or to track (yellow); scrollbar on the right
	"rau": ("hdsBad", 0xFF6B5E), "atentie": ("hdsWarn", 0xF1C40F)}


def _detaliiPublicate():
	try:
		return about.detaliiPublicate()
	except Exception as e:
		print("[Information] detaliile hardware: %r" % (e,))
		return {}


def _cpuDinText(text):
	prefix = _("Procesor") + ":"
	for line in text.splitlines():
		line = line.strip()
		if line.startswith(prefix):
			return line[len(prefix):].strip()
	return ""


def _randuriDetalii(d, cpu_model=""):
	"""The "Hardware details" section of "Receiver and processor" from the memory of Components/About.py
	(about.detaliiHardware); [] while it is being read. Pure formatting, no file access: the screen adds it when the data
	arrives and the web page (same populate) shows the same rows. What the board does not show is said, not guessed."""
	if d is None:
		return []
	l = ["", _("Detalii hardware:")]
	if d.get("placa"):
		l.append(_rand(_("Placa (numele din driver)"), d["placa"]))
	if "serie" in d:
		l.append(_rand(_("Numărul de serie"), d["serie"] or _("Indisponibil")))
	if d.get("nucleu_cpu") and d["nucleu_cpu"].strip().casefold() != cpu_model.strip().casefold():
		l.append(_rand(_("Nucleul procesorului"), d["nucleu_cpu"]))
	if d.get("mhz"):
		l.append(_rand(_("Frecvența maximă"), "%d MHz" % d["mhz"]))
	if d.get("flash_tip"):
		flash = "%s (%s)" % (d["flash_tip"], d.get("flash_fs", ""))
		if d.get("flash_mb"):
			flash += ", " + _mb(d["flash_mb"])
		elif d.get("flash_mtd_mb"):
			flash += ", " + _("%s în partițiile MTD") % _mb(d["flash_mtd_mb"])
		l.append(_rand(_("Memoria flash"), flash))
	if d.get("fp"):
		l.append(_rand(_("Procesorul panoului frontal"), _("versiunea %s") % d["fp"]))
	if d.get("drivere"):
		drivere = "%s (%s)" % (d["drivere"], d.get("drivere_pachet", ""))
		l.append(_rand(_("Driverele receptorului"), drivere))
	if len(l) == 2:
		# TAB1412A: section row (without spaces in front the table made it a section title)
		l.append("  • " + _("The receiver provides no additional hardware details."))
	return l


def _culoare(cheie):
	nume, implicit = _CULORI[cheie]
	try:
		import skin
		c = skin.colorNames.get(nume)
		if c is not None:
			v = c.argb()
			return v & 0xFFFFFF if (v >> 24) == 0 else v
	except Exception:
		pass
	return implicit


class _TextBrut(ScrollLabel):
	"""Raw text of the screen (BLUE); each setText (and live processor refresh) redraws the table."""

	def __init__(self, laSchimbare):
		ScrollLabel.__init__(self, "")
		self.laSchimbare = laSchimbare
		self.ultim = ""

	def setText(self, text):
		self.ultim = text
		ScrollLabel.setText(self, text)
		try:
			self.laSchimbare(text)
		except Exception as e:
			print("[Information] tabelul: %r" % (e,))


class InformationBase(Screen):
	MUTARE_SPATIU = False
	COLOANE = 2     # 1: table across the full width (long rows, like functions in About)
	# reserves on 1280 (dimensions of 1920 x 2/3), skin colors HDSatelit written as numbers
	SKIN_REZERVA = """
	<screen name="HdsInformatiiTabel" position="48,27" size="1184,666" backgroundColor="#0D10162A" flags="wfNoBorder" title="Informații despre sistem">
		<eLabel position="0,0" size="1184,1" backgroundColor="#99FFFFFF" zPosition="1" />
		<widget source="Title" render="Label" position="21,12" size="1024,37" font="Bold;27" foregroundColor="#00F2F4F8" backgroundColor="#0D10162A" transparent="1" valign="center" noWrap="1" zPosition="1" />
		<widget source="global.CurrentTime" render="Label" position="1056,12" size="107,37" font="Bold;27" foregroundColor="#00F2F4F8" backgroundColor="#0D10162A" transparent="1" halign="right" valign="center" zPosition="1">
			<convert type="ClockToText">Format:%H:%M</convert>
		</widget>
		<eLabel position="21,59" size="1141,1" backgroundColor="#D9FFFFFF" zPosition="1" />
		<widget name="coloana1" position="21,69" size="560,504" itemHeight="28" foregroundColor="#00F2F4F8" backgroundColor="#0D10162A" transparent="1" selectionDisabled="1" scrollbarMode="showNever" zPosition="2" />
		<widget name="despartitor" position="591,69" size="1,504" backgroundColor="#D9FFFFFF" zPosition="1" />
		<widget name="coloana2" position="603,69" size="560,504" itemHeight="28" foregroundColor="#00F2F4F8" backgroundColor="#0D10162A" transparent="1" selectionDisabled="1" scrollbarMode="showNever" zPosition="2" />
		<widget name="derulare" conditional="derulare" position="1169,69" size="4,504" backgroundColor="#002A3350" zPosition="2" />
		<widget name="derulare_cursor" conditional="derulare_cursor" position="1169,69" size="4,67" backgroundColor="#009FB4FF" zPosition="3" />
		<widget name="text" position="21,69" size="1141,504" font="Regular;19" foregroundColor="#00F2F4F8" backgroundColor="#0D10162A" transparent="1" scrollbarMode="showOnDemand" zPosition="3" />
		<widget source="qr" render="Canvas" conditional="qr" position="21,69" size="140,140" zPosition="4" />
		<widget name="HintText" position="21,579" size="1141,29" font="Regular;17" foregroundColor="#00AEB9CC" backgroundColor="#0D10162A" transparent="1" valign="center" noWrap="1" zPosition="2" />
		<eLabel position="21,616" size="1141,1" backgroundColor="#D9FFFFFF" zPosition="1" />
		<eLabel position="21,629" size="4,21" backgroundColor="#00E5484D" zPosition="1" />
		<widget name="key_red" position="32,624" size="269,32" font="Regular;19" foregroundColor="#00F2F4F8" backgroundColor="#0D10162A" transparent="1" valign="center" noWrap="1" zPosition="1" />
		<eLabel position="877,629" size="4,21" backgroundColor="#003D7BE0" zPosition="1" />
		<widget name="key_blue" position="888,624" size="269,32" font="Regular;19" foregroundColor="#00F2F4F8" backgroundColor="#0D10162A" transparent="1" valign="center" noWrap="1" zPosition="1" />
	</screen>"""

	def __init__(self, session, title=None):
		from Tools.ScaledSkin import scaledSkin
		from Components.MenuList import MenuList
		from enigma import eListboxPythonMultiContent
		self.skin = scaledSkin(self.SKIN_REZERVA)
		Screen.__init__(self, session)
		self.skinName = [self.__class__.__name__, "HdsInformatiiTabel"]
		self.setTitle(title or _("Informații"))
		self.brutVizibil = False
		self.latimi = [0, 0]
		self.perPagina = 0
		self.randuriDesenate = [None, None]
		self.masura = {}
		self.bucati = {}
		self["coloana1"] = MenuList([], content=eListboxPythonMultiContent)
		self["coloana2"] = MenuList([], content=eListboxPythonMultiContent)
		self["despartitor"] = Label("")
		# TAB1412A (Eduard 14.12.2026): scrollbar on the right of the table: rail and cursor (how much of the total is visible
		# and where), as in menu lists; only when the table has more pages (a skin without them: only the bottom text)
		self["derulare"] = Label("")
		self["derulare_cursor"] = Label("")
		self["text"] = _TextBrut(self._deseneaza)
		self["key_red"] = Label(_("Închide"))
		self["key_blue"] = Label(_("Text brut"))
		self["HintText"] = Label(_("Albastru: textul brut, apoi înapoi la tabel."))
		directii = {"up": self.sus, "down": self.jos, "left": self.sus, "right": self.jos}
		for s in ("up", "down", "left", "right"):
			directii[s + "Repeated"] = directii[s]
			directii[s + "Up"] = self._nimic
		self["actions"] = ActionMap(["OkCancelActions", "DirectionActions", "ColorActions"], dict(directii, **{
			"cancel": self.close,
			"ok": self.close,
			"red": self.close,
			"blue": self.comuta,
		}), -1)
		# CH+ and CH- (and |<< >>|) also change the page: channel list context, as in Software Update; colored
		# keys in it go to the same functions (otherwise the log writes "unknown action" at each)
		self["pagini"] = ActionMap(["ChannelSelectBaseActions"], {
			"nextBouquet": self.sus,
			"prevBouquet": self.jos,
			"prevMarker": self.sus,
			"nextMarker": self.jos,
			"showAllServices": self.close,
			"showSatellites": self._nimic,
			"showProviders": self._nimic,
			"showFavourites": self.comuta,
		}, -1)
		# PAGE+ and PAGE-, HOME and END reached only the lists from C++
		# (ListboxActions, native context, lib/gui/elistbox.cpp): they moved only the first visible column, not the raw text,
		# and the bottom row remained on the old page. Caught here, with the Python context HdsPaginiActions (data/keymap.xml),
		# before the lists.
		self["listaTaste"] = ActionMap(["HdsPaginiActions"], {
			"pageUp": self.sus,
			"pageDown": self.jos,
			"moveTop": self.inceput,
			"moveEnd": self.sfarsit,
		}, -1)
		if self.MUTARE_SPATIU:
			self["mutareSpatiu"] = ActionMap(["ColorActions"], {"green": self._mutareSpatiu}, -2)
		self.onLayoutFinish.append(self._pregateste)

	def _ofertaSpatiu(self):
		"""Latest worker sample only (no disk access here); tests that fake Components may lack the module."""
		import sys
		status = sys.modules.get("Components.HdsJurnalSistem")
		oferta = getattr(status, "ofertaSpatiu", None)
		return oferta() if oferta is not None else None

	def _mutareSpatiu(self):
		oferta = self._ofertaSpatiu()
		if not oferta:
			self._arataPagina()
			return
		from Components.config import config, configfile
		from Screens.Setup import Setup

		def gata(*args):
			# Setup may also have saved other rows on this page.
			getattr(configfile, "saveInBackground", configfile.save)()
			self._arataPagina()

		dialog = self.session.openWithCallback(gata, Setup, oferta[1])
		if dialog:
			for row in dialog["config"].list:
				if len(row) > 1 and row[1] is config.usage.hds_spatiu_automat:
					dialog.moveToItem(row)
					break

	def _nimic(self):
		pass

	def _pregateste(self):
		from enigma import getDesktop
		try:
			f = getDesktop(0).size().width() / 1920.0
		except Exception:
			f = 1.0

		def font(alias, nume, marime, inaltime):
			try:
				import skin
				if alias in skin.fonts:
					v = skin.fonts[alias]
					return skin.parseFont(alias, ((1, 1), (1, 1))), v[2] or int(inaltime * f)
			except Exception:
				pass
			# without alias (other skin): font set from code, with Text size and HD font Satelit
			from Components import HdsMarireText as MT
			return MT.fontCod(nume, int(marime * f)), MT.inaltimeCod(int(inaltime * f))

		self.fontTitlu, self.inaltime = font("HdsHdmiTitlu", "Bold", 28, 42)
		self.fontEticheta, _h = font("HdsHdmiEticheta", "Regular", 26, 42)
		self.fontValoare, _h = font("HdsHdmiValoare", "Regular", 28, 42)
		# current font and size (with text size applied by skin.parseFont) of each list font, for text
		# measurement (HdsInformatiiTabel.shortened); without them, the largest size (130%), so nothing is cut
		for i, (g, nume, marime) in enumerate(((self.fontTitlu, "HdsBold", 28), (self.fontEticheta, "HdsCond", 26),
				(self.fontValoare, "HdsCond", 28))):
			try:
				self.masura[i] = (g.family, int(g.pointSize))
			except Exception:
				self.masura[i] = (nume, int(marime * f * 1.3))
		self.c = dict((k, _culoare(k)) for k in _CULORI)
		# DSG2: boxes (HdsInformatiiTabel.stil_caseta): Pro with background, Classic only with square and lines, other skin as
		# before; in Pro the boxes of the two columns are separated by the gap between them, without the middle line
		self.stilCaseta = None
		try:
			from Components import HdsTemaTv, HdsInformatiiTabel as T
			if HdsTemaTv.skinImaginii():
				self.stilCaseta = T.stil_caseta(HdsTemaTv.activa())
		except Exception as e:
			print("[Information] casetele: %r" % (e,))
		if self.stilCaseta and self.stilCaseta.get("fond"):
			self["despartitor"].hide()
		for i in range(2):
			lista = self["coloana%d" % (i + 1)]
			lista.l.setFont(0, self.fontTitlu)
			lista.l.setFont(1, self.fontEticheta)
			lista.l.setFont(2, self.fontValoare)
			lista.l.setItemHeight(self.inaltime)
			lista.selectionEnabled(False)
			# page by page, not row by row: MenuList sets the scrolling chosen in settings (default row by row, last page stuck at
			# the bottom), and then the screen pages no longer fall on the boundaries calculated by pe_pagini and the repeated
			# section title comes out in the middle of the screen (12.11.2026, en/de/ar)
			try:
				lista.instance.setScrollMargin(0)
			except Exception:
				pass
			try:
				self.latimi[i] = lista.instance.size().width()
			except Exception:
				self.latimi[i] = int(840 * f)
		# page rows: list height / row height (that many eListbox moves per page)
		try:
			self.perPagina = max(1, self["coloana1"].instance.size().height() // self.inaltime)
		except Exception:
			self.perPagina = max(1, int(756 * f) // self.inaltime)
		if self.COLOANE == 1:
			try:
				from enigma import eSize
				c1, c2 = self["coloana1"].instance, self["coloana2"].instance
				lat = c2.position().x() + c2.size().width() - c1.position().x()
				c1.resize(eSize(lat, c1.size().height()))
				self.latimi[0] = lat
			except Exception as e:
				print("[Information] o coloana: %r" % (e,))
			self["coloana2"].hide()
			self["despartitor"].hide()
		self["text"].hide()
		self.populate()
		self._arataPagina()

	def populate(self):
		pass

	def _albastre(self):
		"""{text: [(piece, blue)]}: rows without value that are drawn in pieces, with some blue pieces
		(About image: names of testers who sent their receiver and their legend). Here none."""
		return {}

	def _coloane(self, coloane):
		"""Table columns before breaking and pages; a screen can put rows here that are not in the text
		(Network: "loc" rows for QR code). Here unchanged."""
		return coloane

	def _deseneaza(self, text):
		if not self.latimi[0]:
			return
		from Components import HdsInformatiiTabel as T
		try:
			self.bucati = self._albastre() or {}
		except Exception as e:
			self.bucati = {}
			print("[Information] albastrul: %r" % (e,))
		# DSG2: in the box, texts break at the width inside (without box margins); lines between rows
		stil = getattr(self, "stilCaseta", None)
		margine = T.margine_caseta(stil, self.inaltime)
		coloane = self._alegeColoane(T.sectiuni(text), margine)
		coloane = self._coloane(coloane)
		for i in range(2):
			col = self._incapute(coloane[i] if i < len(coloane) else [], self.latimi[i] - 2 * margine)
			# by pages: section title at the top on a page that starts in the middle of it, no title alone at the bottom
			col = T.pe_pagini(col, self.perPagina)
			if col == self.randuriDesenate[i]:
				continue
			self.randuriDesenate[i] = col
			lista = self["coloana%d" % (i + 1)]
			try:
				idx = lista.getSelectionIndex() or 0
			except Exception:
				idx = 0
			linii = T.linii_caseta(col, self.perPagina) if stil and stil.get("linii") else set()
			lista.setList([self._intrare(r, self.latimi[i], j in linii) for j, r in enumerate(col)])
			if idx and col:
				lista.moveToIndex(min(idx, len(col) - 1))
		self._arataPagina()

	def _alegeColoane(self, sect, margine):
		"""TAB1412A: section division into columns: the one until now (HdsInformatiiTabel.columns), unless another,
		at the border of another section, has fewer pages after text breaking, so a page does not remain almost empty
		(Memory: flash notes alone on page 2). The choice is remembered for the same sections with the same number of rows: live refresh (Receiver, at 2 s)
		no longer breaks texts so many times."""
		from Components import HdsInformatiiTabel as T
		if self.COLOANE != 2 or not self.perPagina:
			return T.coloane(sect, self.COLOANE)
		variante = T.variante_coloane(sect)
		cheie = (tuple((s["titlu"], len(s["randuri"])) for s in sect), tuple(self.latimi), self.perPagina)
		tinut = getattr(self, "taieturaTinuta", None)
		if tinut and tinut[0] == cheie and tinut[1] < len(variante):
			return variante[tinut[1]]
		n = self.perPagina

		def pagini(k):
			lung = [len(T.pe_pagini(self._incapute(c, self.latimi[i] - 2 * margine), n)) for i, c in enumerate(variante[k])]
			return max((x + n - 1) // n for x in lung), abs(lung[0] - lung[1])
		ales = 0
		try:
			# the division until now remains, unless another gets rid of a page (at equal pages, the most balanced
			# among those with fewer pages); nothing is searched for on a page anymore
			vechi = pagini(0)
			if vechi[0] > 1 and len(variante) > 1:
				cel = min(range(1, len(variante)), key=lambda k: pagini(k) + (k,))
				if pagini(cel)[0] < vechi[0]:
					ales = cel
		except Exception as e:
			print("[Information] impartirea pe coloane: %r" % (e,))
			ales = 0
		self.taieturaTinuta = (cheie, ales)
		return variante[ales]

	def _intrare(self, r, w, linie=False):
		# first element is the row itself, not None: eListbox moves the page only on selectable rows (file header); selection
		# is not visible (selectionEnabled(False)) DSG2:
		# with boxes (stilCaseta, HdsInformatiiTabel.stil_caseta) the row has the box background across the full width
		# and texts inside (margin m), the title has a colored square, values stay to the right, and `linie` puts a thin
		# line above (HdsInformatiiTabel.linii_caseta); without boxes (other skin) the drawing is the one from before
		import enigma
		from Components.MultiContent import MultiContentEntryText
		from Components import HdsInformatiiTabel as T
		from enigma import RT_HALIGN_LEFT, RT_VALIGN_CENTER
		c, h = self.c, self.inaltime
		if r[0] == "gol":
			return [r]
		stil = getattr(self, "stilCaseta", None) or {}
		m = T.margine_caseta(stil, h)
		fond = stil.get("fond")
		cul_linie = c.get("caseta_linie", c["linie"]) if fond else c["linie"]
		al_valoare = getattr(enigma, "RT_HALIGN_RIGHT", 2) if stil.get("dreapta") else RT_HALIGN_LEFT
		intrare = [r]
		if fond:
			intrare.append(MultiContentEntryText(pos=(0, 0), size=(w, h), font=0, text="", backcolor=c["caseta"],
				backcolor_sel=c["caseta"]))
		w = w - 2 * m
		if r[0] == "loc":
			# place of a drawing put over the list (QR code from Network): only the box background
			return intrare
		if linie:
			gros = max(1, h // 28)
			intrare.append(MultiContentEntryText(pos=(m, 0), size=(w, gros), font=0, text="", backcolor=cul_linie,
				backcolor_sel=cul_linie))
		if r[0] in ("titlu", "titlu_sus", "subtitlu"):
			# "titlu_sus": rows above a broken title (_fitted), without the line under the title
			culoare = c["valoare"] if r[0] == "subtitlu" else c["titlu"]
			x = 0
			if stil.get("patrat") and r[0] == "titlu":
				latura, gol = T.patrat_caseta(h)
				intrare.append(MultiContentEntryText(pos=(m, (h - latura) // 2), size=(latura, latura), font=0, text="",
					backcolor=c["titlu"], backcolor_sel=c["titlu"]))
				x = latura + gol
			elif stil.get("patrat") and r[0] == "titlu_sus":
				x = sum(T.patrat_caseta(h))
			# TAB1412A: subtitle (group in section: a disk, a group of functions) with the bold font of the title, white,
			# to distinguish from rows; the title remains with a square, brand color and the line under it
			intrare.append(MultiContentEntryText(pos=(m + x, 0), size=(w - x, h), font=0,
				flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=self._s(r[1], w - x, 0), color=culoare,
				color_sel=culoare))
			if r[0] == "titlu":
				gros = max(2, h // 20)
				intrare.append(MultiContentEntryText(pos=(m, h - 2 * gros), size=(w, gros), font=0, text="",
					backcolor=cul_linie, backcolor_sel=cul_linie))
			return intrare
		if r[0] in ("rand_bucati", "urmare_bucati"):
			# a row without value drawn in pieces (_blue): each piece in its place, after the measured width of the previous
			# ones (HdsLatimeText, with the font and size of the value; the sum comes out at most a few pixels larger, so
			# the pieces do not overlap). A blue piece is a label: blue text on white background, with margins and a gap after it
			# (HdsInformatiiTabel.eticheta_margini). Continuation, as in "follow", a little to the right.
			from enigma import RT_HALIGN_CENTER
			x = T.retras(h) if r[0] == "urmare_bucati" else 0
			nume, marime = self.masura.get(2, ("HdsCond", 36))
			margine, gol, sus = T.eticheta_margini(h)
			for i, (bucata, albastru) in enumerate(r[1]):
				lat = T.latime_text(bucata, nume, marime)
				if albastru:
					cat = max(1, min(w - x, lat + 2 * margine))
					intrare.append(MultiContentEntryText(pos=(m + x, sus), size=(cat, max(1, h - 2 * sus)), font=2,
						flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, text=bucata, color=c["albastru"], color_sel=c["albastru"],
						backcolor=c["albastru_fond"], backcolor_sel=c["albastru_fond"]))
					x += cat + gol
					continue
				cat = (w - x) if i == len(r[1]) - 1 else min(w - x, lat + max(4, h // 4))
				intrare.append(MultiContentEntryText(pos=(m + x, 0), size=(max(1, cat), h), font=2,
					flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=bucata, color=c["valoare"], color_sel=c["valoare"]))
				x += lat
			return intrare
		if r[0] in ("cap", "tr"):
			# TAB1412A: a table row: first cell (name) on the left, others (numbers) on the right, each with its own gap;
			# header with label font and color; one row with the issue in red, one to watch in yellow
			culoare = c["eticheta"] if r[0] == "cap" else c.get(r[2], c["valoare"])
			font = 1 if r[0] == "cap" else 2
			x = 0
			g = T.gol_celula(h)
			latimi = r[5] if len(r) > 5 and len(r[5]) == len(r[1]) else T.latimi_tabel(w, len(r[1]))
			for i, (text, lat) in enumerate(zip(r[1], latimi)):
				if i == 0:
					pos, marime, aliniere = (m + x, 0), (max(1, lat - g), h), RT_HALIGN_LEFT
				else:
					pos, marime, aliniere = (m + x + g, 0), (max(1, lat - g), h), al_valoare
				if text:
					intrare.append(MultiContentEntryText(pos=pos, size=marime, font=font, flags=aliniere | RT_VALIGN_CENTER,
						text=text, color=culoare, color_sel=culoare))
				x += lat
			if r[0] == "cap" and len(r) > 4 and r[4]:
				# a thin line under the header (rows have their own line above, linii_caseta)
				gros = max(1, h // 28)
				intrare.append(MultiContentEntryText(pos=(m, h - gros), size=(w, gros), font=0, text="", backcolor=cul_linie,
					backcolor_sel=cul_linie))
			return intrare
		if r[0] == "urmare":
			# continuation of a broken text (_incapute), slightly to the right
			x = T.retras(h)
			intrare.append(MultiContentEntryText(pos=(m + x, 0), size=(w - x, h), font=2, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER,
				text=self._s(r[1], w - x, 2), color=c["valoare"], color_sel=c["valoare"]))
			return intrare
		# label: 44% of the column; full width (one column, over 1100 dots at 1920) 30%
		le = T.latime_eticheta(w, h)
		if r[0] == "bara":
			procent = max(0, min(100, int(r[1])))
			gros = max(6, h // 5)
			y = (h - gros) // 2
			plin = int((w - le) * procent / 100)
			intrare.append(MultiContentEntryText(pos=(m + le, y), size=(w - le, gros), font=0, text="", backcolor=c["sina"],
				backcolor_sel=c["sina"]))
			intrare.append(MultiContentEntryText(pos=(m + le, y), size=(max(1, plin), gros), font=0, text="",
				backcolor=c["umplere"], backcolor_sel=c["umplere"]))
			return intrare
		_t, eticheta, valoare = r
		if not valoare:
			intrare.append(MultiContentEntryText(pos=(m, 0), size=(w, h), font=2, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER,
				text=self._s(eticheta, w, 2), color=c["valoare"], color_sel=c["valoare"]))
			return intrare
		intrare.append(MultiContentEntryText(pos=(m, 0), size=(le - 8, h), font=1, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER,
			text=self._s(eticheta, le - 8, 1), color=c["eticheta"], color_sel=c["eticheta"]))
		intrare.append(MultiContentEntryText(pos=(m + le, 0), size=(w - le, h), font=2, flags=al_valoare | RT_VALIGN_CENTER,
			text=self._s(valoare, w - le, 2), color=c["valoare"], color_sel=c["valoare"]))
		return intrare

	def _s(self, text, latime, font):
		"""Text of a cell, whole: titles, labels and values too long are broken into multiple rows by _unfitted,
		so there is nothing left to shorten with "..."."""
		return text

	def _incapute(self, col, w):
		"""Rows of a column with text too long broken into multiple lines, as in raw text: a row without a value continues
		below, slightly to the right ("continuation"); label and value each continue below themselves (space remains
		empty under the shorter one); a title continues on the next line (the line remains under the last row). Each
		text with its own font measurements (0 title, 1 label, 2 value), as in _intrare."""
		from Components import HdsInformatiiTabel as T
		if w <= 0:
			return col
		nume, marime = self.masura.get(2, ("HdsCond", 36))
		f_titlu = self.masura.get(0, ("HdsCond", 36))
		f_eticheta = self.masura.get(1, ("HdsCond", 36))
		x = T.retras(self.inaltime)
		le = T.latime_eticheta(w, self.inaltime)
		rez = []
		# DSG2: box title starts after the square, so it breaks at the remaining width
		patrat = sum(T.patrat_caseta(self.inaltime)) if (getattr(self, "stilCaseta", None) or {}).get("patrat") else 0
		latimi_tab = None
		for j, r in enumerate(col):
			if r[0] not in ("cap", "tr"):
				latimi_tab = None
			if r[0] in ("titlu", "subtitlu") and len(r) == 2 and r[1]:
				rez.extend(T.rupt_titlu(r[0], r[1], w - (patrat if r[0] == "titlu" else 0), f_titlu))
				continue
			if r[0] in ("cap", "tr") and len(r) == 3:
				# TAB1412A: table row cells, each broken into its own lines; header with label font. Widths are calculated
				# once per table (first column as wide as the longest name) and carry over into the row, so _intrare draws the same
				if latimi_tab is None or len(latimi_tab) != len(r[1]):
					latimi_tab = tuple(T.latimi_tabel(w, len(r[1]), T.latime_prima(col, j, (nume, marime), self.inaltime)))
				bucati = T.rupt_celule(r[1], latimi_tab, f_eticheta if r[0] == "cap" else (nume, marime), self.inaltime)
				for i, celule in enumerate(bucati):
					# (style, cells, color, continuation, last header row: line under header, column widths)
					rez.append((r[0], celule, r[2], 1 if i else 0, 1 if i == len(bucati) - 1 else 0, latimi_tab))
				continue
			if r[0] != "rand":
				rez.append(r)
				continue
			_t, eticheta, valoare = r
			if not valoare and eticheta in getattr(self, "bucati", {}):
				# row with blue names (_albastre): broken like plain text, with label space subtracted so they fit too;
				# each row with its own pieces
				loc = T.loc_etichete(self.bucati[eticheta], self.inaltime)
				randuri = T.rupt_bucati(self.bucati[eticheta], w - loc, nume, marime, w - x - loc)
				rez.append(("rand_bucati", tuple(randuri[0])))
				rez.extend(("urmare_bucati", tuple(b)) for b in randuri[1:])
				continue
			if not valoare:
				bucati = T.rupt(eticheta, w, nume, marime, w - x)
				rez.append(("rand", bucati[0], ""))
				rez.extend(("urmare", b) for b in bucati[1:])
				continue
			for e, v in T.rupt_pereche(eticheta, valoare, le - 8, w - le, f_eticheta, (nume, marime)):
				rez.append(("rand", e, v))
		return rez

	def _pagina(self):
		"""(page, pages) of what is visible. In table: Up and Down move the list cursor by one full page,
		so page is the cursor / rows of a page (longest column). In raw text: text position."""
		if self.brutVizibil:
			t = self["text"]
			try:
				if t.pages and t.pageHeight > 0:
					return min(t.pages, int(-t.long_text.position().y() // t.pageHeight) + 1), t.pages
			except Exception:
				pass
			return 1, 1
		n = max(1, self.perPagina)
		pagina, pagini = 1, 1
		for i in range(max(1, self.COLOANE)):
			randuri = len(self.randuriDesenate[i] or [])
			pagini = max(pagini, (randuri + n - 1) // n)
			try:
				pagina = max(pagina, (self["coloana%d" % (i + 1)].getSelectionIndex() or 0) // n + 1)
			except Exception:
				pass
		return min(pagina, pagini), pagini

	def _bara(self, pagina, pagini):
		"""Right scrollbar (TAB1412A, HdsInformatiiTabel.arata_bara); hidden in raw text (where the bar belongs to the
		text) and when everything fits on one page."""
		try:
			sina, cursor = self["derulare"], self["derulare_cursor"]
		except Exception:
			return       # a screen without a bar (PC tests, a successor screen that doesn't have one)
		from Components import HdsInformatiiTabel as T
		T.arata_bara(sina, cursor, pagina, pagini, self.brutVizibil)

	def _arataPagina(self):
		pagina, pagini = self._pagina()
		# getattr: PC tests copy only table methods to a fake screen, without a bar
		bara = getattr(self, "_bara", None)
		if bara is not None:
			bara(pagina, pagini)
		if pagini > 1:
			text = _("Sus, Jos, CH+ și CH-: altă pagină (%s). Albastru: textul brut, apoi înapoi la tabel.") % (
				_("page %d of %d") % (pagina, pagini))
		else:
			text = _("Albastru: textul brut, apoi înapoi la tabel.")
		if getattr(self, "MUTARE_SPATIU", False):
			oferta = self._ofertaSpatiu()
			if oferta:
				text = oferta[0] + " " + _("Apasă verde pentru setările de mutare pe stick sau disc.")
				if pagini > 1:
					text += " (%d/%d)" % (pagina, pagini)
		self["HintText"].setText(text)

	def comuta(self):
		self.brutVizibil = not self.brutVizibil
		if self.brutVizibil:
			self["coloana1"].hide()
			self["coloana2"].hide()
			self["text"].show()
			self["key_blue"].setText(_("Tabel"))
		else:
			self["text"].hide()
			self["coloana1"].show()
			if self.COLOANE > 1:
				self["coloana2"].show()
			self["key_blue"].setText(_("Text brut"))
		self._arataPagina()

	def hdsGestMouse(self, fel, x=None, y=None, pasi=0, **optiuni):
		"""MOU1512A: table has two lists scrolling together, paginated. Wheel = page up/down (like
		arrows), not just column under mouse; row click does nothing (OK closes screen on second click).
		Bottom buttons (Close, Raw text) and right-click stay in common engine."""
		if fel == "rotita":
			pas = max(-3, min(3, int(pasi or 0)))
			for _i in range(abs(pas)):
				(self.jos if pas > 0 else self.sus)()
			return {"facut": "derulare", "ecran": type(self).__name__}
		if fel in ("clic", "dublu"):
			from Components.HdsMouseEcran import punctInWidget
			if any(punctInWidget(self[n], x, y) is not None for n in ("coloana1", "coloana2")):
				return {"facut": "nimic", "ecran": type(self).__name__}
		return None

	def sus(self):
		if self.brutVizibil:
			self["text"].pageUp()
		else:
			self["coloana1"].pageUp()
			self["coloana2"].pageUp()
		self._arataPagina()

	def jos(self):
		if self.brutVizibil:
			self["text"].pageDown()
		else:
			self["coloana1"].pageDown()
			self["coloana2"].pageDown()
		self._arataPagina()

	def inceput(self):
		"""HOME: first page, in table (both columns) and in raw text."""
		if self.brutVizibil:
			self["text"].firstPage()
		else:
			for i in range(2):
				self["coloana%d" % (i + 1)].moveToIndex(0)
		self._arataPagina()

	def sfarsit(self):
		"""END: last page; in table each column at its last row (page belongs to the longest one)."""
		if self.brutVizibil:
			self["text"].lastPage()
		else:
			for i in range(2):
				randuri = len(self.randuriDesenate[i] or [])
				if randuri:
					self["coloana%d" % (i + 1)].moveToIndex(randuri - 1)
		self._arataPagina()


class HdsAbout(InformationBase):
	COLOANE = 1

	def __init__(self, session):
		InformationBase.__init__(self, session, _("Despre imagine"))
		if session is not None:
			self["readerInfo"] = ActionMap(["InfobarEPGActions"], {"showEventInfo": self._readerInfo}, -1)
		from enigma import eTimer
		self.ceasCarduri = eTimer()
		self.ceasCarduri.callback.append(self._actualizeazaCarduri)
		self.onClose.append(self.ceasCarduri.stop)
		self.ceasCarduri.start(1000, False)
		try:
			from Components import HdsProcesor
			self.procesorVii = HdsProcesor.InformatiiVii(self, numai_temperaturi=True)
		except Exception as e:
			print("[Information] temperaturile: %r" % (e,))

	def _readerInfo(self):
		from Screens.CamInfo import CamInfo
		self.session.open(CamInfo)

	def _actualizeazaCarduri(self):
		# Only our row: other sections are not re-read every second.
		from Components import HdsDiagnosticAcces as D
		eticheta = _("Starea modulului de acces")
		prefix = " • " + (eticheta + ":").ljust(max(28, len(eticheta) + 3))
		rand = prefix + D.text_carduri(D.stare_carduri(), _)
		vechi = self["text"].ultim
		nou = "\n".join(rand if r.startswith(prefix) else r for r in vechi.split("\n"))
		if nou != vechi:
			self["text"].setText(nou)

	def _albastre(self):
		"""Thank you row with labels (blue text on white background) for testers who sent their own receiver to HD
		Satelit and its legend, with the same label as an example (Components/HdsMultumiri.bucati_albastre); {} without
		any."""
		from Components import HdsMultumiri
		return HdsMultumiri.bucati_albastre(traducere=_)

	def populate(self):
		def rand(eticheta, valoare):
			# label column has 25 signs; a longer one (in another language) gets at least two spaces after ":"
			return " • %s%s" % ((eticheta + ":").ljust(max(25, len(eticheta) + 3)), valoare)
		l = []
		l.append(_("Imaginea HD Satelit") + ":")
		l.append(rand(_("Versiune HD Satelit"), about.getImageVersionString()))
		# an image built by someone else from our public source says so (nothing at ours); getattr: an older
		# Components/About.py still in memory after an update leaves the screen as before
		neoficiala = getattr(about, "textConstructie", lambda: None)()
		if neoficiala:
			l.append(rand(*neoficiala))
		# the top version (from /etc/image-version) is also for package updates (0.3.2); base image, written from
		# stick (Components/HdsActualizari.py, /etc/hdsatelit-model), appears as a detail only when it differs
		try:
			from Components import HdsActualizari
			baza = HdsActualizari.baza_pentru_despre()
			if baza:
				l.append(" • %s%s" % ((_("Imaginea de bază") + ":").ljust(24), baza))
		except Exception as e:
			print("[Information] imaginea de baza: %r" % (e,))
		# 0.7.8 (RIA): top version comes from disk, so it shows the new version and how long the interface waits for reboot
		# after update; the row then says the update finishes on reboot (and why it waits). getattr: with an older
		# Components/HdsActualizari in memory, without a row
		try:
			from Components import HdsActualizari
			text_repornire = getattr(HdsActualizari, "text_pana_la_repornire", lambda: "")()
			if text_repornire:
				l.append(" • " + text_repornire)
		except Exception as e:
			print("[Information] repornirea dupa actualizare: %r" % (e,))
		l.append(rand(_("Nucleu Enigma2"), about.getEnigmaVersionString()))
		try:
			from Components import HdsDiagnosticAcces as D
			eticheta = _("Starea modulului de acces")
			l.append(" • " + (eticheta + ":").ljust(max(28, len(eticheta) + 3)) + D.text_carduri(D.stare_carduri(), _))
			if getattr(self, "session", None) is not None:
				l.append(rand("INFO", _("Starea serverelor")))
		except Exception:
			pass
		# the Python the image runs on, from the running interpreter (Components/About.py, no file read)
		# (try: an about object without it, an older Components/About.py in memory, leaves the screen as before)
		try:
			l.append(rand(_("Versiunea Python"), about.getPythonVersionString()))
		except Exception as e:
			print("[Information] versiunea Python: %r" % (e,))
		# software decryption of CSA-ALT channels (ICAM): libdvbcsa and access module linked with protocol 3
		# (Components/HdsSoftCsa.py); an error here does not clear the screen
		try:
			from Components import HdsSoftCsa
			eticheta = _("Descifrare software (CSA-ALT)")
			stare_csa = HdsSoftCsa.stare()
			text_csa = HdsSoftCsa.textStare(_, s=stare_csa)
			if sys.platform == 'win32' and stare_csa.get('biblioteca'):
				text_csa = _("Disponibilă") + ' (libdvbcsa %s); ' % stare_csa.get('versiune', '') + text_csa
			l.append(" • %s%s" % ((eticheta + ":").ljust(max(25, len(eticheta) + 3)), text_csa))
		except Exception as e:
			print("[Information] SoftCSA: %r" % (e,))
		l.append(rand(_("Sistem de operare") if sys.platform == 'win32' else _("Nucleu Linux"), about.getKernelVersionString()))
		l.append(rand(_("Timp funcționare"), about.getUptimeString()))
		# channel boot base (Components/HdsBazaPornire.py): version that came with the image and, when newer, the one
		# taken from stb.hdsatelit.com; web page /information/about takes this text. An error here does not clear the screen.
		try:
			from Components import HdsBazaPornire
			# rand_baza, not row: name of the row() function above, also used after the loop (with row overwritten by text, row(...)
			# gave TypeError and the whole screen remained empty)
			for rand_baza in HdsBazaPornire.texte_despre(_):
				eticheta, sep, valoare = rand_baza.partition(": ")
				# label is longer than the column (27 signs): at least two spaces after ":", otherwise the row comes out stuck
				# and the table (HdsInformatiiTabel) does not split it into label / value (0.2.9 integration, seen in emulator)
				l.append(" • %s%s" % ((eticheta + ":").ljust(max(24, len(eticheta) + 3)), valoare) if sep else " • " + rand_baza)
		except Exception as e:
			print("[Information] baza de pornire: %r" % (e,))
		l.append(" • %s%s" % ((_("Făcută de") + ":").ljust(24), "Monea Software, HD Satelit (https://hdsatelit.com)"))
		l.append("")
		l.append(_("Receptor și procesor:"))
		l.append(rand(_("Dispozitiv"), about.getReceiverName()))
		chipset = about.getChipset()
		if chipset:
			l.append(" • %s%s" % ((_("Cip principal") + ":").ljust(24), chipset))
		l.append(rand(_("Arhitectură"), os.uname().machine))
		inainte, l = l, []
		l.append("")
		# main receiver functions, same list as on the assistant's 2 page (Components/HdsFunctii.py), and HD Satelit
		# contact; like the rest of the screen, an error here does not clear the whole screen
		try:
			from Components import HdsFunctii
			l.append(HdsFunctii.titlu(_) + ":")
			# groups with a space in front, functions with " • "; no empty rows between groups
			functii = HdsFunctii.text(rand="  • ", titluri_mari=False, intre="", traducere=_)
			l.append(" " + functii.replace("\n", "\n "))
			l.append("")
			l.append(_(HdsFunctii.CONTACT_TITLU) + ":")
			for rand_contact in HdsFunctii.randuriContact(_):
				l.append(" • " + rand_contact)
		except Exception as e:
			print("[Information] functiile receptorului: %r" % (e,))
		l.append("")
		# initial transponder list comes from the tuxbox-common package (open source, not compiled by us); source is written
		# here visibly, without names of foreign communities or sites; package license is in the Licenses screen
		l.append(_("Sursa listei de canale:"))
		# labels here have 25 and 26 signs with ":", more than the column (24): at least two spaces after ":", otherwise
		# the row comes out stuck ("Starting transponders:package...") and the table does not split it (seen in emulator)
		# 0.7.8: satellite list from SatBase, when the image list header says so; cable and terrestrial remain from tuxbox-common
		try:
			from Components.HdsSatbaseContributii import sursa_listei, TEXT_LISTA
			lista_satbase = sursa_listei()
		except Exception:
			lista_satbase = None
		tuxbox = _("pachetul tuxbox-common (cod deschis, date tehnice publice); licența e la Licențe")
		randuri_sursa = (((_(TEXT_LISTA), lista_satbase), (_("Listele de cablu și terestru"), tuxbox)) if lista_satbase
			else ((_("Transponderele de pornire"), tuxbox),))
		for eticheta, valoare in randuri_sursa + ((_("Codul sursă și licențele"), "https://hdsatelit.com/codul-sursa/"),):
			l.append(" • %s%s" % ((eticheta + ":").ljust(max(24, len(eticheta) + 3)), valoare))
		l.append("")
		# code origin and trademark note, as in the image's README.md; web page /information/about takes this text
		l.append(_("Originea codului:"))
		for rand_text in (_("Pornește din codul enigma2 publicat de Dream Multimedia (starea din 14 septembrie 2011), "
				"derivat sub licența GPLv2."),
				_("„Enigma” și „Dreambox” sunt mărci ale Dream Property GmbH; celelalte nume de produse aparțin "
				"deținătorilor lor."),
				_("Imaginea HD Satelit e un proiect independent, fără legătură cu Dream Multimedia, cu fabricantul "
				"receptorului sau cu alte echipe de imagini.")):
			l.append(" • " + rand_text)
		# bottom, thanks to all beta testers (Components/HdsMultumiri.py): names from the copy on the receiver or from the
		# image, in server order; list refreshes on a separate thread, at most once a day, and is seen at the next opening.
		# A row with "•" without aligned value, so the table breaks it into rows, whole; without any name it does not
		# appear. An error here does not clear the screen. Below it, the blue legend, only when there is at least one
		# tester who sent their own receiver to HD Satelit, as on the site; the table (_albastre) draws
		# them colored, while populate() remains text only (web page calls it on a fake object). Before,
		# "Thanks" section with manufacturers who help us (data/multumiri-producatori.json,
		# HdsMultumiri.producatori): one row per company, label = company, value = reasons; tester row remains last,
		# under its subtitle. Without manufacturer list, the screen remains as before. Below
		# manufacturers, open source taken from others (HdsMultumiri.surse: project and what we took, cited in files); an error
		# at manufacturers does not remove sources, and vice
		# versa. Between manufacturers and sources, contributors (HdsMultumiri.contributori: people who sent us code, fixes,
		# plugins or graphics, same list as on the site's /dezvoltatori/ page): label = public name, value
		# = what they contributed, in receiver language (from file, not translations), broken into rows in the table.
		producatori = []
		contributori = []
		surse = []
		try:
			from Components import HdsMultumiri
			producatori = HdsMultumiri.producatori(traducere=_)
		except Exception as e:
			producatori = []
			print("[Information] producatorii: %r" % (e,))
		try:
			from Components import HdsMultumiri
			try:
				from Components.Language import language
				limba = language.getLanguage()
			except Exception:
				limba = None
			contributori = HdsMultumiri.contributori(limba)
		except Exception as e:
			contributori = []
			print("[Information] contributorii: %r" % (e,))
		try:
			from Components import HdsMultumiri
			surse = HdsMultumiri.surse(traducere=_)
		except Exception as e:
			surse = []
			print("[Information] sursele: %r" % (e,))
		try:
			if producatori or contributori or surse:
				titlu_m, sub_producatori, sub_testeri = HdsMultumiri.titluri(traducere=_)
				l.append("")
				l.append(titlu_m + ":")
				if producatori:
					l.append(" " + sub_producatori)
					for firma, motive in producatori:
						l.append(rand(firma, motive))
				if contributori:
					l.append(" " + HdsMultumiri.subtitluContributori(traducere=_))
					for nume, ce in contributori:
						l.append(rand(nume, ce))
				if surse:
					l.append(" " + HdsMultumiri.subtitluSurse(traducere=_))
					for nume, ce in surse:
						l.append(rand(nume, ce))
		except Exception as e:
			producatori = contributori = surse = []
			print("[Information] multumirile: %r" % (e,))
		try:
			from Components import HdsMultumiri
			HdsMultumiri.porneste()
			nume_multumiri, trimisi, fara_nume = HdsMultumiri.lista_cu_total()
			text_multumiri = HdsMultumiri.text(nume_multumiri, traducere=_)
			if text_multumiri:
				if producatori or contributori or surse:
					l.append(" " + sub_testeri)
				l.append("")
				l.append(" • " + text_multumiri)
				# MUL1412A: also those on the list without a chosen name, so it does not look shorter than it is (759 testers, 51 with a name)
				rand_fara_nume = HdsMultumiri.text_fara_nume(fara_nume, traducere=_)
				if rand_fara_nume:
					l.append(" • " + rand_fara_nume)
				legenda = HdsMultumiri.legenda(trimisi, traducere=_)
				if legenda:
					l.append(" • " + legenda)
		except Exception as e:
			print("[Information] multumirile: %r" % (e,))
		try:
			from Components import HdsProcesor
			text = HdsProcesor.textEcranInformatii(self, inainte, l, numai_temperaturi=True)
		except Exception as e:
			print("[Information] temperaturile: %r" % (e,))
			text = "\n".join(inainte + l)
		self["text"].setText(text)


class HdsReceiverInfo(InformationBase):
	def __init__(self, session):
		InformationBase.__init__(self, session, _("Receptor și procesor"))
		# processor rows, rewritten at 2 and only while the screen is visible (Components/HdsProcesor.py)
		try:
			from Components import HdsProcesor
			self.procesorVii = HdsProcesor.InformatiiVii(self)
		except Exception as e:
			print("[Information] procesorul: %r" % (e,))
		self._pornesteDetalii()

	def _pornesteDetalii(self):
		"""The "Detalii hardware" section is read once on a background thread (Components/About.py). After populate(),
		if the data was not in memory yet, a short eTimer looks at the memory only (UI thread) and adds the section when
		it arrives; onClose stops it and changes the generation, so late data is never written to a closed screen."""
		self.generatieDetalii = 0
		self.ceasDetalii = None
		self.detaliiAfisate = False
		self.onLayoutFinish.append(self._dupaPopulate)
		self.onClose.append(self._inchideDetalii)

	def _dupaPopulate(self):
		import sys
		if sys.platform == 'win32':
			return
		# populate() has just published and used what is in memory; nothing to wait for if it was there
		if self.detaliiAfisate or self.generatieDetalii < 0 or self.ceasDetalii is not None:
			return
		# Check this screen's output, not the cache another page may have published in the meantime.
		if _("Detalii hardware:") in self["text"].ultim.splitlines():
			self.detaliiAfisate = True
			return
		try:
			from enigma import eTimer
			self.ceasDetalii = eTimer()
			gen = self.generatieDetalii
			self.ceasDetalii.callback.append(lambda: self._sosireDetalii(gen))
			self.ceasDetalii.start(200, False)
		except Exception as e:
			print("[Information] detaliile hardware: %r" % (e,))

	def _inchideDetalii(self):
		self.generatieDetalii = -1
		if self.ceasDetalii is not None:
			self.ceasDetalii.stop()

	def _sosireDetalii(self, gen):
		if gen != self.generatieDetalii:
			if self.ceasDetalii is not None:
				self.ceasDetalii.stop()
			return
		if self.detaliiAfisate:
			if self.ceasDetalii is not None:
				self.ceasDetalii.stop()
			return
		try:
			d = about.detaliiHardware()
		except Exception as e:
			print("[Information] detaliile hardware: %r" % (e,))
			self.ceasDetalii.stop()
			return
		if d is None:
			# Keep waiting in memory until arrival or close, including reads longer than 30 seconds.
			return
		self.ceasDetalii.stop()
		self.detaliiAfisate = True
		if _("Detalii hardware:") in self["text"].ultim.splitlines():
			return
		try:
			randuri = _randuriDetalii(d, _cpuDinText(self["text"].ultim))
			# the section is the last part of the text: added at the end of the text and of the rows kept by the live
			# processor refresh (HdsProcesor.InformatiiVii), so its next refresh keeps it; no file is read again
			vii = getattr(self, "procesorVii", None)
			if vii is not None and getattr(vii, "gata", False):
				vii.dupa = list(vii.dupa) + randuri
			text = self["text"].ultim + "\n" + "\n".join(randuri)
			# only the module already in memory (no import attempt, which could look on the disk)
			textFaraSalt = getattr(sys.modules.get("Components.HdsProcesor"), "textFaraSalt", None)
			if textFaraSalt is not None:
				textFaraSalt(self["text"], text)
			else:
				self["text"].setText(text)
		except Exception as e:
			print("[Information] detaliile hardware: %r" % (e,))

	def populate(self):
		import sys
		if sys.platform == 'win32':
			from Components.HdsWindowsInfo import textPagina
			self["text"].setText(textPagina('receptor', _))
			return
		cpu_model, cpu_cores = about.getCPUInfo()
		ram_total, ram_avail = about.getRAMInfo()
		ram_used = max(ram_total - ram_avail, 0)

		l = []
		l.append(_("Receptorul:"))
		l.append(_rand(_("Model"), about.getReceiverName()))
		chipset = about.getChipset()
		if chipset:
			l.append(_rand(_("Cip principal"), chipset))
		l.append(_rand(_("Arhitectură"), os.uname().machine))
		l.append(_rand(_("Procesor"), cpu_model))
		l.append(_rand(_("Nuclee"), "%d" % cpu_cores))

		# current frequency, only if the processor module is missing (otherwise it writes it, live)
		freq_str = ""
		for freq_path in (
			"/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq",
			"/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_cur_freq"
		):
			if os.path.isfile(freq_path):
				try:
					with open(freq_path, "r") as f:
						khz = int(f.read().strip())
						freq_str = "%d MHz" % (khz // 1000)
						break
				except Exception:
					pass
		try:
			from Components import HdsProcesor as procesor
		except Exception as e:
			procesor = None
			print("[Information] procesorul: %r" % (e,))
		if procesor is None and freq_str:
			l.append(_rand(_("Frecvența de acum"), freq_str))
		l.append("")
		l.append(_("Procesorul acum:"))
		inainte, l = l, []

		l.append("")
		l.append(_("Memoria RAM:"))
		l.append(_rand(_("Folosită"), _dinTotal(ram_used, ram_total)))
		l.append(_rand(_("Disponibilă"), _mb(ram_avail)))
		l.append("")
		l.append(_("Sistemul:"))
		l.append(_rand(_("Nucleu Linux"), about.getKernelVersionString()))
		try:
			l.append(_rand(_("Versiunea Python"), about.getPythonVersionString()))
		except Exception as e:
			print("[Information] versiunea Python: %r" % (e,))
		l.append(_rand(_("Timp de funcționare"), about.getUptimeString()))

		try:
			with open("/proc/loadavg", "r") as f:
				load_parts = f.read().strip().split()
			if len(load_parts) >= 4:
				active, _sep, totale = load_parts[3].partition("/")
				l.append(_rand(_("Procese"), _("%(active)s active din %(totale)s") % {"active": active, "totale": totale}))
		except Exception:
			pass

		# Transcoding to phone or tablet (Components/HdsTranscodareInfo.py): only what the model profile and
		# encoder driver say; same section also in web (informatii_web reads screen text). An error skips it.
		try:
			from Components import HdsTranscodareInfo
			tr = HdsTranscodareInfo.randuri()
			if tr:
				l.append("")
				l.append(_("Transcodarea spre telefon sau tabletă:"))
				for eticheta, valoare in tr:
					l.append(_rand(eticheta, valoare))
		except Exception as e:
			print("[Information] transcodarea: %r" % (e,))

		# Model recovery, without reading internal memory. An error does not clear the screen.
		try:
			recuperare = HdsRecuperare.randuriEcran()
			if recuperare:
				l.append("")
				l.extend(recuperare)
		except Exception:
			pass

		# hardware details from memory only (Components/About.py reads them on a background thread); while they are
		# read the text is the one from before and the screen adds them when they arrive (_sosireDetalii)
		try:
			l.extend(_randuriDetalii(about.detaliiHardware(), cpu_model))
		except Exception as e:
			print("[Information] detaliile hardware: %r" % (e,))

		text = None
		if procesor is not None:
			try:
				text = procesor.textEcranInformatii(self, inainte, l)
			except Exception as e:
				print("[Information] procesorul: %r" % (e,))
		self["text"].setText(text if text is not None else "\n".join(inainte + l))


def _modTuner(nim_obj):
	"""How the tuner is used, with the choice name from Tuner settings (ConfigSelection.getText, translated: "simple",
	"enabled"...), not internal value; without setting, the value, and without that "unconfigured"."""
	try:
		from Components.config import config
		text = config.Nims[nim_obj.slot].configMode.getText()
		if text:
			return text
	except Exception:
		pass
	return str(getattr(nim_obj, "config_mode", "") or _("neconfigurat"))


def primesteTuner(nim_obj):
	"""Row "Can receive" in Tuners (and web page /information/tuners, from the same populate): what signals the tuner
	receives, only after it knows NimManager: type (DVB-S2, DVB-C/T ...), "Type: DVB-S2X" and multistream from
	/proc/bus/nim_sockets, "T2" from the cable and terrestrial tuner name, modes of a multi-type tuner. None for an empty
	or unsupported tuner. Before, the row looked for a function that didn't exist (canBeCompatibleWith), so it never
	appeared; T2-MI is not the tuner's (the receiver extracts it from the satellite stream), so it is not written here."""
	tip = getattr(nim_obj, "type", None)
	try:
		if not tip or not nim_obj.isSupported():
			return None
	except Exception:
		return None
	t2 = "T2" in str(getattr(nim_obj, "description", "") or "")
	if not t2 and tip in ("DVB-T", "DVB-C/T"):
		# name doesn't say T2 (ZGEMMA H8.2H Plus: "m88dm6000"): systems given by the kernel (SYS_DVBT2 = 16)
		try:
			from Components.NimManager import hdsSistemeNucleu
			fe = getattr(nim_obj, "frontend_id", None)
			t2 = fe is not None and 16 in hdsSistemeNucleu(fe)
		except Exception:
			pass
	tipuri = [tip]
	try:
		if nim_obj.isMultiType():
			tipuri += [t for t in nim_obj.getMultiTypeList().values() if t]
	except Exception:
		pass
	semnale = []
	for t in tipuri:
		if t in ("DVB-S", "DVB-S2"):
			bucati = ["DVB-S"]
			if t == "DVB-S2":
				bucati.append("DVB-S2")
				if getattr(nim_obj, "s2x", False):
					bucati.append("DVB-S2X")
		elif t in ("DVB-T", "DVB-T2"):
			bucati = ["DVB-T"] + (["DVB-T2"] if t2 or t == "DVB-T2" else [])
		elif t in ("DVB-C/T", "DVB-C/T2"):
			bucati = ["DVB-C", "DVB-T"] + (["DVB-T2"] if t2 or t == "DVB-C/T2" else [])
		elif t == "DVB-C":
			bucati = ["DVB-C"]
		else:
			bucati = [str(t)]
		for b in bucati:
			if b not in semnale:
				semnale.append(b)
	try:
		if nim_obj.isMultistream():
			semnale.append("multistream")
	except Exception:
		pass
	return ", ".join(semnale) or None


class HdsTunerInfo(InformationBase):
	def __init__(self, session):
		InformationBase.__init__(self, session, _("Tunere"))

	def populate(self):
		l = []
		nims = nimmanager.nimList()
		if not nims:
			l.append(_("Tunere:"))
			l.append("  • " + _("Niciun tuner găsit pe acest receptor."))
		for idx, nim_desc in enumerate(nims):
			l.append(_("Tunerul %s:") % chr(65 + idx))
			descriere = nim_desc.split(": ", 1)[-1] if ": " in nim_desc else nim_desc
			l.append(_rand(_("Model"), descriere))
			nim_obj = nimmanager.nim_slots[idx] if idx < len(nimmanager.nim_slots) else None
			if nim_obj:
				l.append(_rand(_("Semnal"), getattr(nim_obj, "friendly_type", "DVB")))
				l.append(_rand(_("Folosit ca"), _modTuner(nim_obj)))
				primeste = primesteTuner(nim_obj)
				if primeste:
					l.append(_rand(_("Poate primi"), primeste))
			l.append("")
		l.append(_("Antena:"))
		# screen doesn't say where it is in the menu, so a move in menu.xml doesn't make it wrong
		l.append("  • " + _("Configurarea antenei (DiSEqC, USALS, Unicable) se face în ecranul „Setări tuner”."))
		self["text"].setText("\n".join(l))


def _cacheManualPornit():
	try:
		from Components.config import config
		el = getattr(config.usage, "hds_cache_manual", None)
		return el is not None and bool(el.value)
	except (ImportError, AttributeError):
		return False


class HdsMemoryInfo(InformationBase):
	MUTARE_SPATIU = True

	def __init__(self, session):
		InformationBase.__init__(self, session, _("Memorie"))
		from enigma import eTimer
		self.ceasCache = eTimer()
		self.ceasCache.callback.append(self._dupaCache)
		self.onClose.append(self.ceasCache.stop)
		if _cacheManualPornit():
			self["HintText"].setText(_("Yellow: clear memory cache. Blue: plain text."))
			self["cacheManual"] = ActionMap(["ColorActions"], {"yellow": self._golesteCache}, -2)
		# FAS1612G: yellow cleans the internal memory while this page offers it (a row of the table, no dialog);
		# otherwise the key goes on to the optional cache clearing above.
		self.inchis = False
		self.onClose.append(self._laInchidere)
		self["curatareIntern"] = ActionMap(["ColorActions"], {"yellow": self._curataIntern}, -3)

	def _laInchidere(self):
		self.inchis = True

	def _curataIntern(self):
		import sys
		status = sys.modules.get("Components.HdsJurnalSistem")
		if status is None or not getattr(status, "intrebareCuratenie", lambda: "")():
			return 0  # not handled: the next action map (cacheManual) gets the key
		if not status.curatareInCurs():
			from twisted.internet.threads import deferToThread
			deferToThread(status.curataMemoria).addBoth(self._dupaCuratare)
		self.populate()

	def _dupaCuratare(self, rezultat=None):
		# The worker stores the message (HdsJurnalSistem.mesajCuratenie) for this page and the web page.
		if not self.inchis:
			self.populate()

	def _golesteCache(self):
		from Components import HdsCacheMemorie as C
		C.porneste()
		self.populate()
		self.ceasCache.start(500, False)

	def _dupaCache(self):
		from Components import HdsCacheMemorie as C
		if not C.stare()["ocupat"]:
			self.ceasCache.stop()
			self.populate()

	def populate(self):
		import sys
		if sys.platform == 'win32':
			from Components.HdsWindowsInfo import textPagina
			self["text"].setText(textPagina('memorie', _))
			return
		l = []
		mem = {}
		try:
			with open("/proc/meminfo", "r") as f:
				for line in f:
					parts = line.strip().split(":")
					if len(parts) == 2:
						k = parts[0].strip()
						v_parts = parts[1].strip().split()
						if v_parts and v_parts[0].isdigit():
							mem[k] = int(v_parts[0]) // 1024 # MB
		except Exception as e:
			l.append(_("Memoria:"))
			l.append("  • " + _("Memoria nu s-a putut citi: %s") % str(e))

		if mem:
			total = mem.get("MemTotal", 0)
			free = mem.get("MemFree", 0)
			buffers = mem.get("Buffers", 0)
			cached = mem.get("Cached", 0)
			available = mem.get("MemAvailable", free + buffers + cached)
			used = max(total - available, 0)

			l.append(_("Memoria RAM:"))
			l.append(_rand(_("Folosită"), _dinTotal(used, total)))
			l.append(_rand(_("Disponibilă"), _mb(available)))
			l.append(_rand(_("Liberă de tot"), _mb(free)))
			l.append(_rand(_("Tampoane și cache"), _mb(buffers + cached)))
			l.append("  • " + _("Cache-ul se golește singur când un program are nevoie de memorie."))
			l.append("")

			swap_total = mem.get("SwapTotal", 0)
			swap_free = mem.get("SwapFree", 0)
			swap_used = max(swap_total - swap_free, 0)

			l.append(_("Fișierul de swap:"))
			if swap_total > 0:
				l.append(_rand(_("Folosit"), _dinTotal(swap_used, swap_total)))
				l.append(_rand(_("Liber"), _mb(swap_free)))
			else:
				l.append("  • " + _("Fără swap: memoria RAM ajunge."))

		import sys
		status = sys.modules.get("Components.HdsJurnalSistem")
		notice = status.anuntSpatiu() if status is not None else ""
		if notice:
			l.append("  • " + notice.split(". ")[0])
		# FAS1612G: the cleanup offer, its progress and its last result; the web page shows the same state next to its
		# own button (informatii_web.py), so these rows are for the TV only.
		if not getattr(self, "WEB", False):
			if getattr(status, "curatareInCurs", lambda: False)():
				l.append("  • " + _("Curățarea este deja în curs."))
			else:
				intrebare = getattr(status, "intrebareCuratenie", lambda: "")()
				if intrebare:
					l.append("  • " + intrebare + " " + _("Galben: curăță acum."))
			mesaj = getattr(status, "mesajCuratenie", lambda: "")()
			if mesaj:
				l.append("  • " + mesaj)

		# decoder memory (the largest free chunk in vmalloc, Components/HdsMemorieDriver.py): information only,
		# same value as in the watchdog screen and page; receiver frees it itself, in standby
		try:
			from Components import HdsMemorieDriver
			dec = HdsMemorieDriver.stare()
		except Exception as e:
			print("[HdsMemoryInfo] memoria decodorului: %r" % (e,))
			dec = None
		if dec and dec.get("liber_kb", -1) >= 0:
			if l:
				l.append("")
			l.append(_("Memoria decodorului:"))
			l.append(_rand(_("Cea mai mare bucată liberă"), _mb(dec["liber_kb"] // 1024)))
			l.append(_rand(_("Prag"), _mb(dec["prag_kb"] // 1024)))
			# 0.6.1: last reboot done by the receiver for this memory (in standby or for a movie that wouldn't
			# start): diagnostic stays here, not in a TV message
			try:
				ultima = HdsMemorieDriver.textUltimaEliberare()
			except Exception as e:
				print("[HdsMemoryInfo] ultima eliberare: %r" % (e,))
				ultima = ""
			if ultima:
				l.append(_rand(_("Ultima eliberare"), ultima))
			if dec.get("eliberare"):
				l.append("  • " + dec["eliberare"])

		if _cacheManualPornit():
			from Components import HdsCacheMemorie as C
			if C.stare()["mesaj"]:
				l.append("")
				# TAB1412A: with spaces in front, as a row of the section above (without them the table made it a title)
				l.append("  • " + _(C.stare()["mesaj"]))
		try:
			from Components import HdsFlashDiagnostic
			l.extend([""] + HdsFlashDiagnostic.randuri())
		except Exception as e:
			print("[HdsMemoryInfo] flash: %r" % (e,))
		self["text"].setText("\n".join(l))


# File systems that stay in memory or are only mount points: they are not disks and do not enter the list (on
# Viper 4K V20 /media is a tmpfs of 64 KB).
_FS_FARA_DISC = ("tmpfs", "ramfs", "devtmpfs", "autofs", "overlay", "squashfs", "proc", "sysfs", "devpts", "cgroup",
	"cgroup2", "debugfs", "configfs", "securityfs", "pstore", "fusectl", "tracefs", "bpf", "mqueue", "hugetlbfs")


# type of file system from /proc/mounts in human terms: an NTFS stick is mounted by ntfs-3g via FUSE and
# appears as "fuseblk"
_NUME_FS = {"fuseblk": "NTFS", "ntfs": "NTFS", "ntfs3": "NTFS", "vfat": "FAT", "exfat": "exFAT"}


def _numeSistemFisiere(fs):
	return _NUME_FS.get(fs, fs)


def _marime(mb):
	"""Whole MB under 1 GB, over in GB with one decimal and comma, as in the rest of the image."""
	if mb is None or mb < 0:
		return _("necunoscut")
	if mb < 1024:
		return _("%d MB") % mb
	return (_("%.1f GB") % (mb / 1024.0)).replace(".", ",")


def _marimeDisc(mb_zecimal):
	"""Capacity written on disk (1 GB = 1000 MB, as Harddisk.diskSize)."""
	if mb_zecimal < 1000:
		return _("%d MB") % mb_zecimal
	return (_("%.1f GB") % (mb_zecimal / 1000.0)).replace(".", ",")


def _ocupare(total, folosit):
	"""“1,2 GB of 3,6 GB (33%)”; without known total, only what was used."""
	if not total or total <= 0:
		return _marime(folosit)
	return _("%(folosit)s din %(total)s (%(procent)d%%)") % {"folosit": _marime(folosit), "total": _marime(total),
		"procent": int(folosit * 100 / total)}


def _numeDisc(hdd):
	"""“SanDisk Ultra” from “SanDisk(Ultra)” (Harddisk.model sticks manufacturer to model); “ATA” says nothing."""
	try:
		text = hdd.model().strip()
	except Exception:
		text = ""
	m = re.match(r"^(.*?)\s*\((.*)\)$", text)
	if m:
		text = " ".join(x for x in (m.group(1).strip(), m.group(2).strip()) if x and x.upper() != "ATA")
	return text or hdd.device


# where disks and sticks are mounted: also /run/media (stick put by system, for example "/run/media/HD SATELIT-sda1",
# with link /media/hdd to it)
_LOCURI_MONTARE = ("/media/", "/mnt/", "/storage/", "/run/media/")


def _legaturiMedia(dosar="/media"):
	"""{real path: link} for links in /media (for example /run/media/HD SATELIT-sda1 -> /media/hdd)"""
	rez = {}
	try:
		for nume in sorted(os.listdir(dosar)):
			cale = os.path.join(dosar, nume)
			if os.path.islink(cale):
				rez.setdefault(os.path.realpath(cale), cale)
	except OSError:
		pass
	return rez


def _monturiDiscuri(mounts="/proc/mounts", media="/media"):
	"""(mount point, device, file system) for disks and sticks mounted under /media, /mnt, /storage and /run/media,
	without duplicates; a place from /run/media with a link in /media is shown with the link (path the user sees
	elsewhere). /proc/mounts writes spaces in the path as \040: decoded (unescapeMountPath), otherwise statvfs works
	on a path that doesn't exist."""
	try:
		from Components.Harddisk import unescapeMountPath
	except ImportError:
		def unescapeMountPath(t):
			return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), t)
	legaturi = _legaturiMedia(media)
	gasite = []
	vazute = set()
	try:
		with open(mounts, "r", encoding="utf-8", errors="surrogateescape") as f:
			for linie in f:
				parti = linie.split()
				if len(parti) < 3:
					continue
				dev, mnt, fs = parti[0], unescapeMountPath(parti[1]), parti[2]
				if fs in _FS_FARA_DISC or mnt in vazute:
					continue
				if mnt.startswith(_LOCURI_MONTARE):
					vazute.add(mnt)
					gasite.append((legaturi.get(mnt, mnt), dev, fs))
	except (IOError, OSError):
		pass
	# same device mounted twice (ZGEMMA H8.2H Plus: /run/media/HDSATELIT-sda1 system and /media/hdd interface)
	# was written as two disks: a single row, with the place outside of /run/media
	unice = []
	for loc, dev, fs in gasite:
		la = next((i for i, g in enumerate(unice) if dev.startswith("/dev/") and g[1] == dev), None)
		if la is None:
			unice.append((loc, dev, fs))
		elif unice[la][0].startswith("/run/") and not loc.startswith("/run/"):
			unice[la] = (loc, dev, fs)
	return unice


def _discuriSys(sys_block="/sys/block"):
	"""[(device, name, size in decimal MB, is stick)] for USB and SATA disks from /sys/block (sd*), when harddiskmanager
	doesn't have them (stick mounted by system, not by enigma2)"""
	rez = []
	try:
		nume_dispozitive = sorted(os.listdir(sys_block))
	except OSError:
		return rez
	for d in nume_dispozitive:
		if not re.match(r"^sd[a-z]+$", d):
			continue
		baza = os.path.join(sys_block, d)

		def citeste(rel):
			try:
				with open(os.path.join(baza, rel), encoding="utf-8", errors="replace") as f:
					return f.read().strip()
			except (IOError, OSError):
				return ""
		try:
			mb = int(citeste("size") or 0) * 512 // 1000000
		except ValueError:
			mb = 0
		nume = " ".join(x for x in (citeste("device/vendor"), citeste("device/model")) if x) or d
		rez.append(("/dev/" + d, nume, mb, citeste("removable") == "1"))
	return rez


def _ocupareLocuriPornita():
	from Components.config import config
	el = getattr(config.usage, "hds_ocupare_locuri", None)
	return bool(el is not None and el.value)


class HdsStorageInfo(InformationBase):
	"""Internal memory, mounted disks and connected disks. populate() writes only self["text"]: web page
	/information/storage (informatii_web.py) calls it on an object that has only the "text" key."""
	MUTARE_SPATIU = True

	def __init__(self, session):
		from enigma import eTimer
		InformationBase.__init__(self, session, _("Discuri și stocare"))
		self.ceasLocuri = eTimer()
		self.ceasLocuri.callback.append(self._dupaLocuri)
		self.onLayoutFinish.append(lambda: self.ceasLocuri.start(1000, False))
		self.onClose.append(self.ceasLocuri.stop)

	def _dupaLocuri(self):
		if not _ocupareLocuriPornita():
			self.ceasLocuri.stop()
			return
		from Components import HdsOcupareLocuri
		if not HdsOcupareLocuri.stare().get("ocupat"):
			self.ceasLocuri.stop()
			self.populate()

	def populate(self):
		import sys
		if sys.platform == 'win32':
			from Components.HdsWindowsInfo import textPagina
			self["text"].setText(textPagina('stocare', _))
			return
		l = []
		tot, free, used = about.getStorageInfo("/")
		l.append(_("Memoria internă a receptorului"))
		from Components.HdsJurnalSistem import anuntSpatiuPartajat
		partajat = anuntSpatiuPartajat()
		if partajat:
			l.append('  ' + partajat)
		if tot > 0:
			l.append("  " + _("Ocupat: %s") % _ocupare(tot, used))
			l.append("  " + _("Liber: %s") % _marime(free))
		else:
			l.append("  " + _("Spațiul nu s-a putut citi."))
		if _ocupareLocuriPornita():
			from Components import HdsOcupareLocuri
			d = HdsOcupareLocuri.stare()
			if d.get("comuna"):
				l.append("  " + _("This percentage includes all boot slots sharing the internal partition."))
				for loc in d.get("locuri", []):
					valoare = _marime(loc["octeti"] / (1024.0 * 1024)) if loc["octeti"] is not None else _("Unavailable")
					l.append("  " + _("Boot slot %d: %s") % (loc["loc"], valoare))
			if d.get("ocupat"):
				l.append("  " + _("Measuring space used by boot slots..."))
			elif d.get("eroare"):
				l.append("  " + _("Space used by boot slots could not be measured."))
		l.append("")

		l.append(_("Discuri și stickuri montate"))
		monturi = _monturiDiscuri()
		randuri_montate, nume_cunoscute = [], {}
		if not monturi:
			l.append("  " + _("Niciun disc sau stick montat."))
		for mnt, dev, fs in monturi:
			randuri_montate.append((len(l), mnt, dev, fs))
			# TAB1412A: disk name is a subtitle (one space in front), so its group (Used, free) can be seen where it starts
			l.append(" %s  (%s, %s)" % (mnt, dev, _numeSistemFisiere(fs)))
			m_tot, m_free, m_used = about.getStorageInfo(mnt)
			if m_tot > 0:
				l.append("    " + _("Ocupat: %s") % _ocupare(m_tot, m_used))
				l.append("    " + _("liber: %s") % _marime(m_free).replace(" ", "\u00a0"))
			else:
				l.append("    " + _("Spațiul nu s-a putut citi."))
		l.append("")

		l.append(_("Discuri și stickuri conectate"))
		discuri = list(getattr(harddiskmanager, "hdd", []))
		# no disks in harddiskmanager (stick mounted by system, in /run/media): those from /sys/block, with their place
		sys_discuri = [] if discuri else _discuriSys()
		if not discuri and not sys_discuri:
			l.append("  " + _("Niciun disc sau stick conectat."))
		for dev, nume, marime, _stick in sys_discuri:
			nume_cunoscute[dev] = (nume, marime * 1000000)
			l.append((" %s · %s" % (nume, _marimeDisc(marime))) if marime > 0 else (" %s" % nume))
			puncte = sorted(set(mnt for mnt, d, _fs in monturi if d.startswith(dev)))
			l.append("    " + (_("Montat în: %s") % ", ".join(puncte) if puncte else _("Nemontat.")))
		try:
			partitii = harddiskmanager.getMountedPartitions()
		except Exception:
			partitii = []
		for hdd in discuri:
			nume = _numeDisc(hdd)
			marime = hdd.diskSize()
			nume_cunoscute["/dev/" + hdd.device] = (nume, marime * 1000000)
			l.append((" %s · %s" % (nume, _marimeDisc(marime))) if marime > 0 else (" %s" % nume))
			puncte = sorted(set(p.mountpoint.rstrip("/") for p in partitii
				if p.device and p.mountpoint and p.device.startswith(hdd.device)))
			if puncte:
				l.append("    " + _("Montat în: %s") % ", ".join(puncte))
			else:
				l.append("    " + _("Nemontat."))

		# Label the first rendering from the metadata this screen already read.
		# TV and web share this method; formatting adds no disk reads or timers.
		from Components.Harddisk import storagePathName
		for index, mnt, dev, fs in randuri_montate:
			base = next((d for d in sorted(nume_cunoscute, key=len, reverse=True)
				if dev == d or re.fullmatch(re.escape(d) + (r"p[0-9]+" if d.startswith(("/dev/mmcblk", "/dev/nvme")) else r"[0-9]+"), dev)), None)
			text = storagePathName(mnt, detalii=nume_cunoscute[base]) if base else storagePathName(mnt)
			l[index] = " %s  (%s, %s)" % (text, dev, _numeSistemFisiere(fs))
		self["text"].setText("\n".join(l))


class HdsNetworkInfo(InformationBase):
	# Web interface QR code stays right in the Web Interface box, under the address, without any key: RANDURI_QR "loc" rows
	# (only box background) placed after box rows (_coloane), and the drawing (Canvas widget "qr" from skin, conditional="qr":
	# only this screen has it) moved over them (_puneQr), as long as their page is visible in the table. In raw text, on
	# another page or without address, the code is hidden. The code has a simple address (Screens/HdsWebTelefon.textCod), like the big
	# screen. A skin without the "qr" widget (a foreign theme) does not receive the rows, and the yellow key opens the big
	# screen (Screens/HdsWebTelefon.py), as before; when the code is in the box, the key is no longer written at the bottom (StaticText
	# empty: theme frame hides it), but yellow opens the whole big screen.
	RANDURI_QR = 5

	def __init__(self, session):
		from Components.Sources.CanvasSource import CanvasSource
		from Components.Sources.StaticText import StaticText
		InformationBase.__init__(self, session, _("Rețea"))
		self["qr"] = CanvasSource()
		# yellow key: big code screen (Screens/HdsWebTelefon.py). Priority -2: before the "pages" map from
		# InformationBase (-1), which links yellow (showProviders) to _nothing
		self["key_yellow"] = StaticText(_("Cod QR pentru telefon"))
		self["telefon"] = ActionMap(["ColorActions"], {"yellow": self.codTelefon}, -2)
		self.qrDesenat = None      # (text, x, y, side) drawn now

	def codTelefon(self):
		from Screens.HdsWebTelefon import HdsWebTelefon
		self.session.open(HdsWebTelefon)

	def _rendererQr(self):
		for r in getattr(self, "renderer", []) or []:
			if getattr(r, "source", None) is self["qr"] and r.instance is not None:
				return r
		return None

	def _pagini(self, col):
		"""How many pages the column has, broken and arranged as in _deseneaza."""
		from Components import HdsInformatiiTabel as T
		n = max(1, self.perPagina)
		latime = self.latimi[0] - 2 * T.margine_caseta(getattr(self, "stilCaseta", None), self.inaltime)
		return (len(T.pe_pagini(self._incapute(list(col), latime), n)) + n - 1) // n

	def _coloane(self, coloane):
		"""Code "loc" rows after Web Interface box rows (first section of the first column), only when the skin has the
		code drawing, web interface has the address and the screen doesn't get an extra page because of them (large text
		size, many interfaces); otherwise the code remains on the yellow key."""
		self.qrText = ""
		if not coloane or not coloane[0] or self._rendererQr() is None:
			return coloane
		col = coloane[0]
		if col[0] != ("titlu", _("Interfața web")):
			return coloane
		adresa, _nume = _interfataWeb()
		if not adresa:
			return coloane
		capat = 1
		while capat < len(col) and col[capat][0] != "gol":
			capat += 1
		nou = list(col[:capat]) + [("loc",)] * self.RANDURI_QR + list(col[capat:])
		try:
			pagini = max([self._pagini(c) for c in coloane if c] or [1])
			if self._pagini(nou) > pagini:
				return coloane
		except Exception as e:
			print("[Information] locul codului QR: %r" % (e,))
			return coloane
		from Screens.HdsWebTelefon import textCod
		self.qrText = textCod(adresa)
		coloane = list(coloane)
		coloane[0] = nou
		return coloane

	def _arataPagina(self):
		InformationBase._arataPagina(self)
		self._puneQr()

	def _puneQr(self):
		"""Code over "loc" rows, as long as their page is visible in the table; otherwise hidden. Yellow key is written at the bottom only when
		the code cannot fit in the box."""
		r = self._rendererQr()
		text = getattr(self, "qrText", "")
		self["key_yellow"].setText("" if (r is not None and text) else _("Cod QR pentru telefon"))
		if r is None:
			return
		loc = None
		col = self.randuriDesenate[0] or []
		if text and not self.brutVizibil and ("loc",) in col:
			j = col.index(("loc",))
			k = 0
			while j + k < len(col) and col[j + k] == ("loc",):
				k += 1
			n = max(1, self.perPagina)
			try:
				pagina = (self["coloana1"].getSelectionIndex() or 0) // n
			except Exception:
				pagina = 0
			if j // n == pagina and (j + k - 1) // n == pagina:
				from Components import HdsInformatiiTabel as T
				h = self.inaltime
				lista = self["coloana1"].instance
				stil = getattr(self, "stilCaseta", None) or {}
				m = T.margine_caseta(stil, h)
				pad = max(4, h // 6)
				latura = k * h - 2 * pad
				w = self.latimi[0]
				if stil.get("dreapta"):
					# values stay on the right (image themes): code under address, to the right of the box
					x = w - m - latura
				else:
					x = m + T.latime_eticheta(w - 2 * m, h)
				loc = (text, lista.position().x() + x, lista.position().y() + (j % n) * h + pad, latura)
		if loc is None:
			r.instance.hide()
			return
		if loc != self.qrDesenat:
			from enigma import ePoint, eSize
			from Screens.HdsWebTelefon import deseneazaQr
			text, x, y, latura = loc
			r.instance.move(ePoint(x, y))
			r.instance.resize(eSize(latura, latura))
			try:
				r.instance.setSize(eSize(latura, latura))
			except Exception as e:
				# without a new canvas the drawing remains at the size from the skin (cut when the side is larger)
				print("[Information] marimea codului QR: %r" % (e,))
			if not deseneazaQr(self, "qr", text):
				r.instance.hide()
				return
			self.qrDesenat = loc
		r.instance.show()

	def populate(self):
		import sys
		if sys.platform == 'win32':
			from Components.HdsWindowsInfo import textPagina
			self["text"].setText(textPagina('retea', _))
			return
		l = []
		# top, before the plates: address to write in browser (same rows also in /information/network)
		adresa, nume = _interfataWeb()
		if adresa:
			# section title: already translated text of the menu entry, with a colon like the other sections
			l.append(_("Interfața web") + ":")
			l.append(_rand(_("Adresa"), adresa))
			if nume:
				l.append(_rand(_("Numele"), nume))
			l.append("")
		gw_iface, gw_ip = _get_default_gateway()
		dns_servers = _get_dns_servers()

		net_dir = "/sys/class/net"
		if os.path.isdir(net_dir):
			for iface in sorted(os.listdir(net_dir)):
				if iface == "lo":
					continue
				if iface == gw_iface:
					l.append(_("%s (in use):") % _interfaceName(iface))
				else:
					l.append("%s:" % _interfaceName(iface))

				state_path = os.path.join(net_dir, iface, "operstate")
				if os.path.isfile(state_path):
					try:
						with open(state_path, "r") as f:
							state = f.read().strip()
						l.append(_rand(_("Legătura"), _("conectată") if state == "up" else _("deconectată")))
					except Exception:
						pass

				speed_path = os.path.join(net_dir, iface, "speed")
				if os.path.isfile(speed_path):
					try:
						with open(speed_path, "r") as f:
							speed_val = f.read().strip()
						if speed_val and speed_val != "-1":
							l.append(_rand(_("Viteza"), _("%s Mbit/s") % speed_val))
					except Exception:
						pass

				ip_addr = _get_iface_ip(iface)
				netmask = _get_iface_netmask(iface)
				if ip_addr:
					l.append(_rand(_("Adresa IPv4"), ip_addr))
				if netmask:
					l.append(_rand(_("Masca de rețea"), netmask))

				mac_path = os.path.join(net_dir, iface, "address")
				if os.path.isfile(mac_path):
					try:
						with open(mac_path, "r") as f:
							l.append(_rand(_("Adresa MAC"), f.read().strip().upper()))
					except Exception:
						pass
				l.append("")

		l.append(_("Ieșirea spre internet:"))
		from Components import HdsStareRetea
		if HdsStareRetea.diagnostic():
			l.append(HdsStareRetea.diagnostic())
		if gw_ip:
			l.append(_rand(_("Poarta (routerul)"), _("%(adresa)s, prin %(interfata)s") % {"adresa": gw_ip, "interfata": gw_iface}))
		else:
			l.append(_rand(_("Poarta (routerul)"), _("nu e setată")))
		if dns_servers:
			l.append(_rand(_("Servere DNS"), ", ".join(dns_servers)))
		else:
			l.append(_rand(_("Servere DNS"), _("niciunul setat")))

		self["text"].setText("\n".join(l))
