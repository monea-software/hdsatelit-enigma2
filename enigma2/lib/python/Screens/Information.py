# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Ecranele din "Informatii despre sistem": Despre imagine, Receptor si procesor, Tunere, Memorie, Discuri si stocare,
# Retea. Fiecare populate() scrie textul ecranului in self["text"] (singurul lucru pe care il atinge, ca pagina web
# /information sa-l poata chema pe un obiect fals); textul are forma din Components/HdsInformatiiTabel.py (sectiuni,
# randuri eticheta / valoare), iar ecranul de pe televizor il arata ca tabel pe doua coloane, ca Informatii HDMI.
# Tasta ALBASTRU arata textul brut, acelasi text. Sus, Jos, Stanga, Dreapta, CH+ si CH- dau pagina, in tabel si in textul
# brut, iar randul de jos spune pagina. Randurile tabelului incep cu randul insusi, nu cu None: lista din C++
# (lib/gui/elistbox.cpp, lib/gui/elistboxcontent.cpp) muta pagina numai pe randuri selectabile si socoteste neselectabil
# un rand care incepe cu None, deci tabelul ramanea pe prima pagina (de exemplu „Despre imagine”). Textele prea lungi
# pentru celula lor se rup pe mai multe randuri (HdsInformatiiTabel.rupt), ca in textul brut, in loc sa fie scurtate.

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
	"""(adresa, nume) ale interfetei web, pentru ecranul Retea si pagina lui web /information/network: http://<IP>[:port]
	dupa ruta implicita (HdsWebControl.adresaWeb) si http://<nume .local>[:port] numai cand avahi chiar il publica acum
	(HdsComutareRetea.nume_local_stiut: ultimul nume citit de firul comutatorului, fara citire de fisier pe firul
	interfetei). ("", "") fara retea sau cu interfata web oprita. Adresa IP merge si pe telefoanele care nu afla numele
	.local (Android vechi, VPN), deci e scrisa intai; codul QR (tasta galbena,
	Screens/HdsWebTelefon.py) o foloseste pe ea."""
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
	"""Un rand eticheta / valoare in forma citita de Components/HdsInformatiiTabel.py (si aliniat in textul brut); o
	eticheta mai lunga decat coloana (o traducere) primeste tot doua spatii dupa „:”, ca sa nu se lipeasca de valoare."""
	return "%s%s%s" % (prefix, (eticheta + ":").ljust(max(26, len(eticheta) + 3)), valoare)


def _mb(mb):
	"""MB intregi sub 1 GB, peste in GB cu o zecimala si virgula, ca in restul imaginii."""
	if mb < 1024:
		return _("%d MB") % mb
	return (_("%.1f GB") % (mb / 1024.0)).replace(".", ",")


def _dinTotal(folosit, total):
	"""„1,2 GB din 3,6 GB (33%)”."""
	if total <= 0:
		return _mb(folosit)
	return _("%(folosit)s din %(total)s (%(procent)d%%)") % {"folosit": _mb(folosit), "total": _mb(total),
		"procent": int(folosit * 100 / total)}


# culorile tabelului: din skinul HDSatelit, altfel aceleasi ca numere (0xRRGGBB)
# „albastru” si „albastru_fond”: eticheta cu numele beta testerilor care si-au trimis propriul receptor la HD Satelit si
# cea din legenda lor (Despre imagine): text albastru pe fundal alb, ca pe site, pe forum si in pagina web (#0A5BC4 pe
# #FFFFFF, contrast 6,4:1; fundalul alb ramane alb pe tema inchisa)
_CULORI = {"titlu": ("hdsBrandLight", 0x9FB4FF), "eticheta": ("hdsLabel", 0xAEB9CC), "valoare": ("hdsText", 0xF2F4F8),
	"sina": ("hdsTrack", 0x2A3350), "umplere": ("hdsBrandLight", 0x9FB4FF), "linie": ("hdsTrack", 0x2A3350),
	"albastru": ("hdsTesterTrimis", 0x0A5BC4), "albastru_fond": ("hdsTesterTrimisFond", 0xFFFFFF),
	"caseta": ("hdsCell", 0x282D3F), "caseta_linie": ("hdsPanelSolid", 0x10162A),
	# TAB1412A: randurile de tabel cu o problema (rosu) sau de urmarit (galben); bara de derulare din dreapta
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
	"""The "Detalii hardware" section of "Receptor si procesor" from the memory of Components/About.py
	(about.detaliiHardware); [] while it is being read. Pure formatting, no file access: the screen adds it when the data
	arrives and the web page (same populate) shows the same rows. What the board does not show is said, not guessed."""
	if d is None:
		return []
	l = ["", _("Detalii hardware:")]
	if d.get("placa"):
		l.append(_rand(_("Placa (numele din driver)"), d["placa"]))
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
		# TAB1412A: rand al sectiunii (fara spatii in fata tabelul il facea titlu de sectiune)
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
	"""Textul brut al ecranului (ALBASTRU); fiecare setText (si improspatarea vie a procesorului) redeseneaza tabelul."""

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
	COLOANE = 2     # 1: tabelul pe toata latimea (randurile lungi, ca functiile din Despre)
	# rezerva pe 1280 (cotele de 1920 x 2/3), culorile skinului HDSatelit scrise ca numere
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
		# TAB1412A (Eduard 14.12.2026): bara de derulare din dreapta tabelului: sina si cursorul (cat din total se vede si
		# unde), ca la listele de meniu; numai cand tabelul are mai multe pagini (un skin fara ele: numai textul de jos)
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
		# CH+ si CH- (si |<< >>|) dau si ele pagina: contextul listei de canale, ca la Actualizare software; tastele
		# colorate din el merg la aceleasi functii (altfel jurnalul scrie "unknown action" la fiecare)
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
		# PAGE+ si PAGE-, HOME si END ajungeau numai la listele din C++
		# (ListboxActions, context nativ, lib/gui/elistbox.cpp): mutau numai prima coloana vazuta, nu textul brut, iar
		# randul de jos ramanea pe pagina veche. Prinse aici, cu contextul Python HdsPaginiActions (data/keymap.xml),
		# inaintea listelor.
		self["listaTaste"] = ActionMap(["HdsPaginiActions"], {
			"pageUp": self.sus,
			"pageDown": self.jos,
			"moveTop": self.inceput,
			"moveEnd": self.sfarsit,
		}, -1)
		self.onLayoutFinish.append(self._pregateste)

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
			# fara alias (alt skin): fontul pus din cod, cu Marimea textului si fontul HD Satelit
			from Components import HdsMarireText as MT
			return MT.fontCod(nume, int(marime * f)), MT.inaltimeCod(int(inaltime * f))

		self.fontTitlu, self.inaltime = font("HdsHdmiTitlu", "Bold", 28, 42)
		self.fontEticheta, _h = font("HdsHdmiEticheta", "Regular", 26, 42)
		self.fontValoare, _h = font("HdsHdmiValoare", "Regular", 28, 42)
		# fontul si marimea de acum (cu marimea textului aplicata de skin.parseFont) ale fiecarui font al listei, pentru
		# masurarea textelor (HdsInformatiiTabel.scurtat); fara ele, marimea cea mai mare (130%), ca nimic sa nu fie taiat
		for i, (g, nume, marime) in enumerate(((self.fontTitlu, "HdsBold", 28), (self.fontEticheta, "HdsCond", 26),
				(self.fontValoare, "HdsCond", 28))):
			try:
				self.masura[i] = (g.family, int(g.pointSize))
			except Exception:
				self.masura[i] = (nume, int(marime * f * 1.3))
		self.c = dict((k, _culoare(k)) for k in _CULORI)
		# DSG2: casetele (HdsInformatiiTabel.stil_caseta): Pro cu fundal, Clasic numai cu patratel si linii, alt skin ca
		# inainte; in Pro casetele celor doua coloane sunt despartite de golul dintre ele, fara linia din mijloc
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
			# pagina cu pagina, nu rand cu rand: MenuList pune derularea aleasa in setari (implicit rand cu rand, ultima
			# pagina lipita jos), iar atunci paginile ecranului nu mai cad pe granitele socotite de pe_pagini si titlul
			# repetat al sectiunii iese in mijlocul ecranului (12.11.2026, en/de/ar)
			try:
				lista.instance.setScrollMargin(0)
			except Exception:
				pass
			try:
				self.latimi[i] = lista.instance.size().width()
			except Exception:
				self.latimi[i] = int(840 * f)
		# randurile unei pagini: inaltimea listei / inaltimea randului (atatea muta eListbox la o pagina)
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
		"""{text: [(bucata, albastru)]}: randurile fara valoare care se deseneaza pe bucati, cu unele bucati albastre
		(Despre imagine: numele testerilor care si-au trimis receptorul si legenda lor). Aici niciunul."""
		return {}

	def _coloane(self, coloane):
		"""Coloanele tabelului inainte de rupere si de pagini; un ecran isi poate pune aici randuri care nu sunt in text
		(Retea: randurile "loc" pentru codul QR). Aici neschimbate."""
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
		# DSG2: in caseta textele se rup la latimea dinauntru (fara marginile casetei); liniile dintre randuri
		stil = getattr(self, "stilCaseta", None)
		margine = T.margine_caseta(stil, self.inaltime)
		coloane = self._alegeColoane(T.sectiuni(text), margine)
		coloane = self._coloane(coloane)
		for i in range(2):
			col = self._incapute(coloane[i] if i < len(coloane) else [], self.latimi[i] - 2 * margine)
			# pe pagini: titlul sectiunii sus pe o pagina care incepe in mijlocul ei, niciun titlu singur jos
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
		"""TAB1412A: impartirea sectiunilor pe coloane: cea de pana acum (HdsInformatiiTabel.coloane), afara de cazul in
		care alta, la granita altei sectiuni, are mai putine pagini dupa ruperea textelor, ca o pagina sa nu ramana aproape
		goala (Memorie: notele flash singure pe pagina 2). Alegerea se tine minte pentru aceleasi sectiuni cu acelasi numar de randuri: improspatarea vie (Receptor,
		la 2 s) nu mai rupe textele de atatea ori."""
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
			# impartirea de pana acum ramane, afara de cazul in care alta scapa de o pagina (la egalitate de pagini, cea
			# mai echilibrata dintre cele cu mai putine pagini); pe o pagina nu se mai cauta nimic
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
		# primul element e randul insusi, nu None: eListbox muta pagina numai pe randuri selectabile (antetul fisierului);
		# selectia nu se vede (selectionEnabled(False))
		# DSG2: cu casete (stilCaseta, HdsInformatiiTabel.stil_caseta) randul are fundalul casetei pe toata latimea si
		# textele in interior (marginea m), titlul are un patratel colorat, valorile stau la dreapta, iar `linie` pune o
		# linie subtire deasupra (HdsInformatiiTabel.linii_caseta); fara casete (alt skin) desenul e cel de dinainte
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
			# locul unui desen pus peste lista (codul QR din Retea): numai fundalul casetei
			return intrare
		if linie:
			gros = max(1, h // 28)
			intrare.append(MultiContentEntryText(pos=(m, 0), size=(w, gros), font=0, text="", backcolor=cul_linie,
				backcolor_sel=cul_linie))
		if r[0] in ("titlu", "titlu_sus", "subtitlu"):
			# "titlu_sus": randurile de deasupra ale unui titlu rupt (_incapute), fara linia de sub titlu
			culoare = c["valoare"] if r[0] == "subtitlu" else c["titlu"]
			x = 0
			if stil.get("patrat") and r[0] == "titlu":
				latura, gol = T.patrat_caseta(h)
				intrare.append(MultiContentEntryText(pos=(m, (h - latura) // 2), size=(latura, latura), font=0, text="",
					backcolor=c["titlu"], backcolor_sel=c["titlu"]))
				x = latura + gol
			elif stil.get("patrat") and r[0] == "titlu_sus":
				x = sum(T.patrat_caseta(h))
			# TAB1412A: subtitlul (grupul din sectiune: un disc, o grupa de functii) cu fontul ingrosat al titlului, alb,
			# ca sa se deosebeasca de randuri; titlul ramane cu patratel, culoarea marcii si linia de sub el
			intrare.append(MultiContentEntryText(pos=(m + x, 0), size=(w - x, h), font=0,
				flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=self._s(r[1], w - x, 0), color=culoare,
				color_sel=culoare))
			if r[0] == "titlu":
				gros = max(2, h // 20)
				intrare.append(MultiContentEntryText(pos=(m, h - 2 * gros), size=(w, gros), font=0, text="",
					backcolor=cul_linie, backcolor_sel=cul_linie))
			return intrare
		if r[0] in ("rand_bucati", "urmare_bucati"):
			# un rand fara valoare desenat pe bucati (_albastre): fiecare bucata la locul ei, dupa latimea masurata a celor
			# dinainte (HdsLatimeText, cu fontul si marimea valorii; suma iese cel mult cu cativa pixeli mai mare, deci
			# bucatile nu se suprapun). O bucata albastra e o eticheta: text albastru pe fundal alb, cu margini si un gol dupa
			# ea (HdsInformatiiTabel.eticheta_margini). Continuarea, ca la "urmare", putin mai la dreapta.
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
			# TAB1412A: un rand de tabel: prima celula (numele) la stanga, celelalte (numere) la dreapta, fiecare cu golul
			# ei; capul cu fontul si culoarea etichetelor; un rand cu problema rosu, unul de urmarit galben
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
				# o linie subtire sub cap (randurile au linia lor deasupra, linii_caseta)
				gros = max(1, h // 28)
				intrare.append(MultiContentEntryText(pos=(m, h - gros), size=(w, gros), font=0, text="", backcolor=cul_linie,
					backcolor_sel=cul_linie))
			return intrare
		if r[0] == "urmare":
			# continuarea unui text rupt (_incapute), putin mai la dreapta
			x = T.retras(h)
			intrare.append(MultiContentEntryText(pos=(m + x, 0), size=(w - x, h), font=2, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER,
				text=self._s(r[1], w - x, 2), color=c["valoare"], color_sel=c["valoare"]))
			return intrare
		# eticheta: 44% din coloana; pe toata latimea (o coloana, peste 1100 de puncte la 1920) 30%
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
		"""Textul unei celule, intreg: titlurile, etichetele si valorile prea lungi sunt rupte pe mai multe randuri de
		_incapute, deci nu mai e nimic de scurtat cu "..."."""
		return text

	def _incapute(self, col, w):
		"""Randurile unei coloane cu textele prea lungi rupte pe mai multe randuri, ca in textul brut: un rand fara
		valoare continua dedesubt, putin mai la dreapta ("urmare"); eticheta si valoarea continua fiecare sub ea (sub
		cea mai scurta locul ramane gol); un titlu continua pe randul urmator (linia ramane sub ultimul rand). Fiecare
		text cu masurile fontului lui (0 titlu, 1 eticheta, 2 valoare), ca in _intrare."""
		from Components import HdsInformatiiTabel as T
		if w <= 0:
			return col
		nume, marime = self.masura.get(2, ("HdsCond", 36))
		f_titlu = self.masura.get(0, ("HdsCond", 36))
		f_eticheta = self.masura.get(1, ("HdsCond", 36))
		x = T.retras(self.inaltime)
		le = T.latime_eticheta(w, self.inaltime)
		rez = []
		# DSG2: titlul casetei incepe dupa patratel, deci se rupe la latimea ramasa
		patrat = sum(T.patrat_caseta(self.inaltime)) if (getattr(self, "stilCaseta", None) or {}).get("patrat") else 0
		latimi_tab = None
		for j, r in enumerate(col):
			if r[0] not in ("cap", "tr"):
				latimi_tab = None
			if r[0] in ("titlu", "subtitlu") and len(r) == 2 and r[1]:
				rez.extend(T.rupt_titlu(r[0], r[1], w - (patrat if r[0] == "titlu" else 0), f_titlu))
				continue
			if r[0] in ("cap", "tr") and len(r) == 3:
				# TAB1412A: celulele unui rand de tabel, fiecare rupta pe randurile ei; capul cu fontul etichetei. Latimile
				# se socotesc o data pe tabel (prima coloana cat cel mai lung nume) si merg in rand, ca _intrare sa deseneze la fel
				if latimi_tab is None or len(latimi_tab) != len(r[1]):
					latimi_tab = tuple(T.latimi_tabel(w, len(r[1]), T.latime_prima(col, j, (nume, marime), self.inaltime)))
				bucati = T.rupt_celule(r[1], latimi_tab, f_eticheta if r[0] == "cap" else (nume, marime), self.inaltime)
				for i, celule in enumerate(bucati):
					# (fel, celule, culoare, continuare, ultimul rand al capului: linia de sub cap, latimile coloanelor)
					rez.append((r[0], celule, r[2], 1 if i else 0, 1 if i == len(bucati) - 1 else 0, latimi_tab))
				continue
			if r[0] != "rand":
				rez.append(r)
				continue
			_t, eticheta, valoare = r
			if not valoare and eticheta in getattr(self, "bucati", {}):
				# randul cu nume albastre (_albastre): rupt ca textul simplu, cu locul etichetelor scazut, ca sa incapa si ele;
				# fiecare rand cu bucatile lui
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
		"""(pagina, pagini) a ce se vede. In tabel: Sus si Jos muta cursorul listelor cu cate o pagina intreaga, deci
		pagina e cursorul / randurile unei pagini (coloana cea mai lunga). In textul brut: locul textului."""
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
		"""Bara de derulare din dreapta (TAB1412A, HdsInformatiiTabel.arata_bara); ascunsa in textul brut (acolo bara e
		a textului) si cand totul incape pe o pagina."""
		try:
			sina, cursor = self["derulare"], self["derulare_cursor"]
		except Exception:
			return       # un ecran fara bara (probele de pe PC, un ecran urmas care n-o are)
		from Components import HdsInformatiiTabel as T
		T.arata_bara(sina, cursor, pagina, pagini, self.brutVizibil)

	def _arataPagina(self):
		pagina, pagini = self._pagina()
		# getattr: probele de pe PC copiaza numai metodele tabelului pe un ecran fals, fara bara
		bara = getattr(self, "_bara", None)
		if bara is not None:
			bara(pagina, pagini)
		if pagini > 1:
			text = _("Sus, Jos, CH+ și CH-: altă pagină (%s). Albastru: textul brut, apoi înapoi la tabel.") % (
				_("page %d of %d") % (pagina, pagini))
		else:
			text = _("Albastru: textul brut, apoi înapoi la tabel.")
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
		"""HOME: prima pagina, in tabel (amandoua coloanele) si in textul brut."""
		if self.brutVizibil:
			self["text"].firstPage()
		else:
			for i in range(2):
				self["coloana%d" % (i + 1)].moveToIndex(0)
		self._arataPagina()

	def sfarsit(self):
		"""END: ultima pagina; in tabel fiecare coloana la ultimul ei rand (pagina e a celei mai lungi)."""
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

	def _actualizeazaCarduri(self):
		# Numai randul nostru: celelalte sectiuni nu se recitesc la fiecare secunda.
		from Components import HdsDiagnosticAcces as D
		eticheta = _("Starea modulului de acces")
		prefix = " • " + (eticheta + ":").ljust(max(28, len(eticheta) + 3))
		rand = prefix + D.text_carduri(D.stare_carduri(), _)
		vechi = self["text"].ultim
		nou = "\n".join(rand if r.startswith(prefix) else r for r in vechi.split("\n"))
		if nou != vechi:
			self["text"].setText(nou)

	def _albastre(self):
		"""Randul de multumiri cu etichetele (text albastru pe fundal alb) testerilor care si-au trimis propriul receptor
		la HD Satelit si legenda lui, cu aceeasi eticheta ca exemplu (Components/HdsMultumiri.bucati_albastre); {} fara
		niciunul."""
		from Components import HdsMultumiri
		return HdsMultumiri.bucati_albastre(traducere=_)

	def populate(self):
		def rand(eticheta, valoare):
			# coloana etichetei are 25 de semne; una mai lunga (in alta limba) primeste cel putin doua spatii dupa ":"
			return " • %s%s" % ((eticheta + ":").ljust(max(25, len(eticheta) + 3)), valoare)
		l = []
		l.append(_("Imaginea HD Satelit") + ":")
		l.append(rand(_("Versiune HD Satelit"), about.getImageVersionString()))
		# versiunea de sus (din /etc/image-version) e si a actualizarilor prin pachete (0.3.2); imaginea de baza, scrisa
		# de pe stick (Components/HdsActualizari.py, /etc/hdsatelit-model), apare ca detaliu numai cand difera de ea
		try:
			from Components import HdsActualizari
			baza = HdsActualizari.baza_pentru_despre()
			if baza:
				l.append(" • %s%s" % ((_("Imaginea de bază") + ":").ljust(24), baza))
		except Exception as e:
			print("[Information] imaginea de baza: %r" % (e,))
		# 0.7.8 (RIA): versiunea de sus vine de pe disc, deci arata versiunea noua si cat interfata asteapta repornirea dupa
		# actualizare; randul spune atunci ca actualizarea se termina la repornire (si de ce asteapta). getattr: cu un
		# Components/HdsActualizari mai vechi in memorie, fara rand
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
		except Exception:
			pass
		# the Python the image runs on, from the running interpreter (Components/About.py, no file read)
		# (try: an about object without it, an older Components/About.py in memory, leaves the screen as before)
		try:
			l.append(rand(_("Versiunea Python"), about.getPythonVersionString()))
		except Exception as e:
			print("[Information] versiunea Python: %r" % (e,))
		# descifrarea in software a canalelor CSA-ALT (ICAM): libdvbcsa si modulul de acces legat cu protocolul 3
		# (Components/HdsSoftCsa.py); o eroare aici nu goleste ecranul
		try:
			from Components import HdsSoftCsa
			eticheta = _("Descifrare software (CSA-ALT)")
			l.append(" • %s%s" % ((eticheta + ":").ljust(max(25, len(eticheta) + 3)), HdsSoftCsa.textStare(_)))
		except Exception as e:
			print("[Information] SoftCSA: %r" % (e,))
		l.append(rand(_("Nucleu Linux"), about.getKernelVersionString()))
		l.append(rand(_("Timp funcționare"), about.getUptimeString()))
		# baza de pornire a canalelor (Components/HdsBazaPornire.py): versiunea venita cu imaginea si, cand e mai noua,
		# cea luata de pe stb.hdsatelit.com; pagina web /information/about ia acest text. O eroare aici nu goleste ecranul.
		try:
			from Components import HdsBazaPornire
			# rand_baza, nu rand: numele functiei rand() de mai sus, folosita si dupa bucla (cu rand suprascris de un text,
			# rand(...) dadea TypeError si tot ecranul ramanea gol)
			for rand_baza in HdsBazaPornire.texte_despre(_):
				eticheta, sep, valoare = rand_baza.partition(": ")
				# eticheta e mai lunga decat coloana (27 de semne): cel putin doua spatii dupa ":", altfel randul iese lipit
				# si tabelul (HdsInformatiiTabel) nu-l desparte in eticheta / valoare (integrarea 0.2.9, vazut in emulator)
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
		# functiile principale ale receptorului, aceeasi lista ca pe pagina 2 a asistentului (Components/HdsFunctii.py),
		# si contactul HD Satelit; ca restul ecranului, o eroare aici nu goleste tot ecranul
		try:
			from Components import HdsFunctii
			l.append(HdsFunctii.titlu(_) + ":")
			# grupele cu un spatiu in fata, functiile cu "  • "; fara randuri goale intre grupe
			functii = HdsFunctii.text(rand="  • ", titluri_mari=False, intre="", traducere=_)
			l.append(" " + functii.replace("\n", "\n "))
			l.append("")
			l.append(_(HdsFunctii.CONTACT_TITLU) + ":")
			for rand_contact in HdsFunctii.randuriContact(_):
				l.append(" • " + rand_contact)
		except Exception as e:
			print("[Information] functiile receptorului: %r" % (e,))
		l.append("")
		# lista initiala de transpondere vine din pachetul tuxbox-common (cod deschis, nu e compilata de noi); sursa e
		# scrisa aici vizibil, fara nume de comunitati sau situri straine; licenta pachetului e in ecranul Licente
		l.append(_("Sursa listei de canale:"))
		# etichetele de aici au 25 si 26 de semne cu „:”, mai mult decat coloana (24): cel putin doua spatii dupa „:”,
		# altfel randul iese lipit („Transponderele de pornire:pachetul...”) si tabelul nu-l desparte (vazut in emulator)
		# 0.7.8: lista de sateliti din SatBase, cand capul listei imaginii o spune; cablul si terestrul raman din tuxbox-common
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
		# originea codului si nota despre marci, ca in README.md al imaginii; pagina web /information/about ia acest text
		l.append(_("Originea codului:"))
		for rand_text in (_("Pornește din codul enigma2 publicat de Dream Multimedia (starea din 14 septembrie 2011), "
				"derivat sub licența GPLv2."),
				_("„Enigma” și „Dreambox” sunt mărci ale Dream Property GmbH; celelalte nume de produse aparțin "
				"deținătorilor lor."),
				_("Imaginea HD Satelit e un proiect independent, fără legătură cu Dream Multimedia, cu fabricantul "
				"receptorului sau cu alte echipe de imagini.")):
			l.append(" • " + rand_text)
		# jos, multumirile pentru toti beta testerii (Components/HdsMultumiri.py): numele din copia de pe receptor sau din
		# imagine, in ordinea de pe server; lista se improspateaza pe un fir separat, cel mult o data pe zi, si se vede la
		# urmatoarea deschidere. Un rand cu "•" fara valoare aliniata, deci tabelul il rupe pe randuri, intreg; fara
		# niciun nume nu apare. O eroare aici nu goleste ecranul. Sub el, legenda albastrului, numai cand e macar un
		# tester care si-a trimis propriul receptor la HD Satelit, ca pe site; tabelul (_albastre) le
		# deseneaza colorate, iar populate() ramane numai text (pagina web il cheama pe un obiect fals).
		# Inainte, sectiunea „Mulțumiri” cu producatorii care ne ajuta (data/multumiri-producatori.json,
		# HdsMultumiri.producatori): un rand pe firma, eticheta = firma, valoarea = motivele; randul testerilor ramane
		# ultimul, sub subtitlul lui. Fara lista producatorilor, ecranul ramane ca inainte.
		# Sub producatori, codul deschis luat de la altii (HdsMultumiri.surse: proiectul si ce am luat, citat si in fisiere);
		# o eroare la producatori nu scoate sursele, si invers.
		# Intre producatori si surse, contributorii (HdsMultumiri.contributori: oamenii care ne-au trimis cod, corecturi,
		# pluginuri sau grafica, aceeasi lista ca pe pagina /dezvoltatori/ a site-ului): eticheta = numele
		# public, valoarea = ce a adus, in limba receptorului (din fisier, nu din traduceri), rupta pe randuri in tabel.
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
			nume_multumiri, trimisi = HdsMultumiri.lista()
			text_multumiri = HdsMultumiri.text(nume_multumiri, traducere=_)
			if text_multumiri:
				if producatori or contributori or surse:
					l.append(" " + sub_testeri)
				l.append("")
				l.append(" • " + text_multumiri)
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
		# randurile procesorului, rescrise la 2 s numai cat ecranul se vede (Components/HdsProcesor.py)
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

		# frecventa de acum, numai daca modulul procesorului lipseste (altfel o scrie el, vie)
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

		# Transcodarea spre telefon sau tableta (Components/HdsTranscodareInfo.py): numai ce spun profilul modelului si
		# driverul codorului; aceeasi sectiune si in web (informatii_web citeste textul ecranului). O eroare o sare.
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

		# Recuperarea modelului, fara citirea memoriei interne. O eroare nu goleste ecranul.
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
	"""Cum e folosit tunerul, cu numele alegerii din Setari tuner (ConfigSelection.getText, tradus: "simplu",
	"activat"...), nu valoarea interna; fara setare, valoarea, iar fara ea "neconfigurat"."""
	try:
		from Components.config import config
		text = config.Nims[nim_obj.slot].configMode.getText()
		if text:
			return text
	except Exception:
		pass
	return str(getattr(nim_obj, "config_mode", "") or _("neconfigurat"))


def primesteTuner(nim_obj):
	"""Randul "Poate primi" din Tunere (si pagina web /information/tuners, din acelasi populate): ce semnale primeste
	tunerul, numai dupa ce stie NimManager: tipul (DVB-S2, DVB-C/T ...), "Type: DVB-S2X" si multistream din
	/proc/bus/nim_sockets, "T2" din numele tunerului de cablu si terestru, modurile unui tuner cu mai multe feluri. None
	pentru un tuner gol sau nesuportat. Inainte randul cauta o functie care nu exista (canBeCompatibleWith), deci nu
	aparea niciodata; T2-MI nu e al tunerului (il desface receptorul din fluxul de satelit), deci nu se scrie aici."""
	tip = getattr(nim_obj, "type", None)
	try:
		if not tip or not nim_obj.isSupported():
			return None
	except Exception:
		return None
	t2 = "T2" in str(getattr(nim_obj, "description", "") or "")
	if not t2 and tip in ("DVB-T", "DVB-C/T"):
		# numele nu spune T2 (ZGEMMA H8.2H Plus: "m88dm6000"): sistemele date de nucleu (SYS_DVBT2 = 16)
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
		# ecranul nu spune unde sta in meniu, ca o mutare in menu.xml sa nu-l faca gresit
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
	def __init__(self, session):
		InformationBase.__init__(self, session, _("Memorie"))
		from enigma import eTimer
		self.ceasCache = eTimer()
		self.ceasCache.callback.append(self._dupaCache)
		self.onClose.append(self.ceasCache.stop)
		if _cacheManualPornit():
			self["HintText"].setText(_("Yellow: clear memory cache. Blue: plain text."))
			self["cacheManual"] = ActionMap(["ColorActions"], {"yellow": self._golesteCache}, -2)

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

		# memoria decodorului (cea mai mare bucata libera din vmalloc, Components/HdsMemorieDriver.py): numai informatie,
		# aceeasi valoare ca in ecranul si pagina paznicului; receptorul o elibereaza singur, in standby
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
			# 0.6.1: ultima repornire facuta de receptor pentru aceasta memorie (in standby sau pentru un film care nu
			# pornea): diagnosticul sta aici, nu intr-un mesaj pe televizor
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
				# TAB1412A: cu spatii in fata, ca rand al sectiunii de deasupra (fara ele tabelul il facea titlu)
				l.append("  • " + _(C.stare()["mesaj"]))
		try:
			from Components import HdsFlashDiagnostic
			l.extend([""] + HdsFlashDiagnostic.randuri())
		except Exception as e:
			print("[HdsMemoryInfo] flash: %r" % (e,))
		self["text"].setText("\n".join(l))


# Sisteme de fisiere care stau in memorie sau sunt numai puncte de legatura: nu sunt discuri si nu intra in lista
# (pe Viper 4K V20 /media e un tmpfs de 64 KB).
_FS_FARA_DISC = ("tmpfs", "ramfs", "devtmpfs", "autofs", "overlay", "squashfs", "proc", "sysfs", "devpts", "cgroup",
	"cgroup2", "debugfs", "configfs", "securityfs", "pstore", "fusectl", "tracefs", "bpf", "mqueue", "hugetlbfs")


# felul sistemului de fisiere din /proc/mounts pe intelesul omului: un stick NTFS e montat de ntfs-3g prin FUSE si
# apare ca „fuseblk”
_NUME_FS = {"fuseblk": "NTFS", "ntfs": "NTFS", "ntfs3": "NTFS", "vfat": "FAT", "exfat": "exFAT"}


def _numeSistemFisiere(fs):
	return _NUME_FS.get(fs, fs)


def _marime(mb):
	"""MB intregi sub 1 GB, peste in GB cu o zecimala si virgula, ca in restul imaginii."""
	if mb is None or mb < 0:
		return _("necunoscut")
	if mb < 1024:
		return _("%d MB") % mb
	return (_("%.1f GB") % (mb / 1024.0)).replace(".", ",")


def _marimeDisc(mb_zecimal):
	"""Capacitatea scrisa pe disc (1 GB = 1000 MB, ca Harddisk.diskSize)."""
	if mb_zecimal < 1000:
		return _("%d MB") % mb_zecimal
	return (_("%.1f GB") % (mb_zecimal / 1000.0)).replace(".", ",")


def _ocupare(total, folosit):
	"""„1,2 GB din 3,6 GB (33%)”; fara total cunoscut, numai ce s-a folosit."""
	if not total or total <= 0:
		return _marime(folosit)
	return _("%(folosit)s din %(total)s (%(procent)d%%)") % {"folosit": _marime(folosit), "total": _marime(total),
		"procent": int(folosit * 100 / total)}


def _numeDisc(hdd):
	"""„SanDisk Ultra” din „SanDisk(Ultra)” (Harddisk.model lipeste producatorul de model); „ATA” nu spune nimic."""
	try:
		text = hdd.model().strip()
	except Exception:
		text = ""
	m = re.match(r"^(.*?)\s*\((.*)\)$", text)
	if m:
		text = " ".join(x for x in (m.group(1).strip(), m.group(2).strip()) if x and x.upper() != "ATA")
	return text or hdd.device


# unde se monteaza discurile si stickurile: si /run/media (stickul pus de sistem, de pilda "/run/media/HD SATELIT-sda1",
# cu legatura /media/hdd spre el)
_LOCURI_MONTARE = ("/media/", "/mnt/", "/storage/", "/run/media/")


def _legaturiMedia(dosar="/media"):
	"""{calea reala: legatura} pentru legaturile din /media (de pilda /run/media/HD SATELIT-sda1 -> /media/hdd)"""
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
	"""(punct de montare, dispozitiv, sistem de fisiere) pentru discurile si stickurile montate sub /media, /mnt,
	/storage si /run/media, fara dublete; un loc din /run/media cu legatura in /media se arata cu legatura (calea pe
	care o vede omul in rest). /proc/mounts scrie spatiile din cale ca \040: decodate (unescapeMountPath), altfel statvfs
	lucreaza pe o cale care nu exista."""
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
	# acelasi dispozitiv montat de doua ori (ZGEMMA H8.2H Plus: /run/media/HDSATELIT-sda1 de sistem si /media/hdd de
	# interfata) era scris ca doua discuri: un singur rand, cu locul din afara lui /run/media
	unice = []
	for loc, dev, fs in gasite:
		la = next((i for i, g in enumerate(unice) if dev.startswith("/dev/") and g[1] == dev), None)
		if la is None:
			unice.append((loc, dev, fs))
		elif unice[la][0].startswith("/run/") and not loc.startswith("/run/"):
			unice[la] = (loc, dev, fs)
	return unice


def _discuriSys(sys_block="/sys/block"):
	"""[(dispozitiv, nume, marime in MB zecimali, e stick)] pentru discurile USB si SATA din /sys/block (sd*), cand
	harddiskmanager nu le are (stickul montat de sistem, nu de enigma2)"""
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
	"""Memoria interna, discurile montate si discurile conectate. populate() scrie numai self["text"]: pagina web
	/information/storage (informatii_web.py) o cheama pe un obiect care are numai cheia "text"."""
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
			# TAB1412A: numele discului e subtitlu (un spatiu in fata), ca grupul lui (Ocupat, liber) sa se vada de unde incepe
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
		# fara discuri in harddiskmanager (stickul montat de sistem, in /run/media): cele din /sys/block, cu locul lor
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
	# Codul QR al interfetei web sta chiar in caseta Interfata web, sub adresa, fara nicio tasta: RANDURI_QR randuri
	# "loc" (numai fundalul casetei) puse dupa randurile casetei (_coloane), iar desenul (widgetul Canvas "qr" din skin,
	# conditional="qr": numai ecranul acesta il are) mutat peste ele (_puneQr), cat se vede pagina lor in tabel. In
	# textul brut, pe alta pagina sau fara adresa, codul e ascuns. Codul are adresa simpla (Screens/HdsWebTelefon.textCod),
	# ca ecranul mare. Un skin fara widgetul "qr" (o tema straina) nu primeste randurile, iar tasta galbena deschide
	# ecranul mare (Screens/HdsWebTelefon.py), ca inainte; cand codul e in caseta, tasta nu se mai scrie jos (StaticText
	# gol: cadrul temei o ascunde), dar galbenul deschide tot ecranul mare.
	RANDURI_QR = 5

	def __init__(self, session):
		from Components.Sources.CanvasSource import CanvasSource
		from Components.Sources.StaticText import StaticText
		InformationBase.__init__(self, session, _("Rețea"))
		self["qr"] = CanvasSource()
		# tasta galbena: ecranul mare al codului (Screens/HdsWebTelefon.py). Prioritatea -2: inaintea hartii "pagini" din
		# InformationBase (-1), care leaga galbenul (showProviders) de _nimic
		self["key_yellow"] = StaticText(_("Cod QR pentru telefon"))
		self["telefon"] = ActionMap(["ColorActions"], {"yellow": self.codTelefon}, -2)
		self.qrDesenat = None      # (textul, x, y, latura) desenat acum

	def codTelefon(self):
		from Screens.HdsWebTelefon import HdsWebTelefon
		self.session.open(HdsWebTelefon)

	def _rendererQr(self):
		for r in getattr(self, "renderer", []) or []:
			if getattr(r, "source", None) is self["qr"] and r.instance is not None:
				return r
		return None

	def _pagini(self, col):
		"""Cate pagini are coloana, rupta si asezata ca in _deseneaza."""
		from Components import HdsInformatiiTabel as T
		n = max(1, self.perPagina)
		latime = self.latimi[0] - 2 * T.margine_caseta(getattr(self, "stilCaseta", None), self.inaltime)
		return (len(T.pe_pagini(self._incapute(list(col), latime), n)) + n - 1) // n

	def _coloane(self, coloane):
		"""Randurile "loc" ale codului dupa randurile casetei Interfata web (prima sectiune a primei coloane), numai cand
		skinul are desenul codului, interfata web are adresa si ecranul nu primeste din cauza lor o pagina in plus (marimea
		textului mare, multe interfete); altfel codul ramane pe tasta galbena."""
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
		"""Codul peste randurile "loc", cat pagina lor se vede in tabel; altfel ascuns. Tasta galbena se scrie jos numai cand
		codul nu poate sta in caseta."""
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
					# valorile stau la dreapta (temele imaginii): codul sub adresa, la dreapta casetei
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
				# fara panza noua desenul ramane pe marimea din skin (taiat cand latura e mai mare)
				print("[Information] marimea codului QR: %r" % (e,))
			if not deseneazaQr(self, "qr", text):
				r.instance.hide()
				return
			self.qrDesenat = loc
		r.instance.show()

	def populate(self):
		l = []
		# sus, inaintea placilor: adresa de scris in browser (aceleasi randuri si in /information/network)
		adresa, nume = _interfataWeb()
		if adresa:
			# titlul sectiunii: textul deja tradus al intrarii din meniu, cu doua puncte ca la celelalte sectiuni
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
