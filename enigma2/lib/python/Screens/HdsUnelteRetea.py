# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsUnelteRetea.py: network utilities on the receiver (from 0.4.4), Menu > Settings > Network and Internet:
#   - HdsWifiCanaleScreen: "How crowded is the Wi-Fi" (Components/HdsWifiCanale.py): chart of 1-13 channels, recommended
#     channel for the router and why, strongest networks; Yellow: all networks found;
#   - HdsAparateReteaScreen: "What devices are on the network" (Components/HdsAparateRetea.py): name, address, manufacturer
#     and physical address of each device; Yellow: order by address or by name; OK: web page of the device in the
#     receiver's browser (http://address/, or https:// when it only responds there; HdsAparateRetea.adresa_web). Same
# data in the web interface: HdsWebControl/unelte_retea_web.py (/wifi-channels, /network-devices). Design:
# Stitch screen "What devices are on the network" (HD Satelit project, HD Satelit Control system) and the colors of the
# same system for the chart. The skin is in the code, with resolution="1920,1080" (works in any skin). Cards (eLabel)
# are made after the named widgets, so widgets have zPosition="1", so they are not covered.

import threading

from enigma import eListboxPythonMultiContent, eTimer, getDesktop, gRGB, RT_HALIGN_LEFT, RT_VALIGN_CENTER

from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryText
from Components.ProgressBar import ProgressBar
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Components import HdsAparateRetea as A
from Components import HdsWifiCanale as W
from Components import HdsMarireText as MT
from Screens.Screen import Screen

CULOARE_NIVEL = {W.LIBER: 0x4FD18B, W.AGLOMERAT: 0xF1C40F, W.FOARTE: 0xFF6B5E}
CITIRE_MS = 500


def _factor():
	try:
		return getDesktop(0).size().width() / 1920.0
	except Exception:
		return 1.0


def _fontHds(nume):
	"""HD font Satelit with role `nume` under a foreign skin (skin.fontHds); with HDSatelit chosen, `nume`"""
	try:
		import skin
		return skin.fontHds(nume)
	except Exception:
		return nume


# The heights below are for text size 130% (config.osd.fontscale; skin.py multiplies the font, not
# the box): one HdsRegular row has ~1,36 x size, so keys (28 -> 36) require 50 px, title (44 -> 57) 78, channel digits
# (34 -> 44) 61, number of networks (24 -> 31) 44. Before, at 130%, the title, digits, "recommended" labels (ru "рекомендуется"
# has 171 px at 23) and the last network at the bottom were cut off.
_TASTE = """
		<widget zPosition="1" source="key_red" render="Label" position="80,998" size="300,54" font="Regular;28" halign="center" valign="center" foregroundColor="#00FFFFFF" backgroundColor="#00B3261E" />
		<widget zPosition="1" source="key_green" render="Label" position="400,998" size="300,54" font="Regular;28" halign="center" valign="center" foregroundColor="#00FFFFFF" backgroundColor="#00137A44" />
		<widget zPosition="1" source="key_yellow" render="Label" position="720,998" size="360,54" font="Regular;28" halign="center" valign="center" foregroundColor="#000B1020" backgroundColor="#00E0B000" />"""


def _bare():
	rez = []
	for i in range(13):
		x = 90 + i * 90
		rez.append('<widget zPosition="1" name="tag%d" position="%d,180" size="176,38" font="Regular;18" halign="center" valign="center" noWrap="1" '
			'foregroundColor="#00B7C4FF" backgroundColor="#0010162A" transparent="1" />' % (i + 1, x - 60))
		rez.append('<widget zPosition="1" name="bara%d" position="%d,222" size="56,374" orientation="orBottomToTop" borderWidth="0" '
			'foregroundColor="#004FD18B" backgroundColor="#00161F3B" />' % (i + 1, x))
		rez.append('<widget zPosition="1" name="canal%d" position="%d,600" size="90,62" font="Regular;34" halign="center" valign="center" '
			'foregroundColor="#00F2F4F8" backgroundColor="#0010162A" transparent="1" />' % (i + 1, x - 17))
		rez.append('<widget zPosition="1" name="numar%d" position="%d,664" size="90,46" font="Regular;24" halign="center" valign="center" '
			'foregroundColor="#00AEB9CC" backgroundColor="#0010162A" transparent="1" />' % (i + 1, x - 17))
	return "\n\t\t".join(rez)


class HdsWifiCanaleScreen(Screen):
	# Recommendation: the right box holds the full height (160-984), and the text is a ScrollLabel of 640
	# px (pages with Up / Down, bar only when it doesn't fit): the 4 phrases have ~470 px at text size 100% and 560-640 at 115% (what
	# the old box had, 430 px, so they were cut), at 130% up to ~870 in German. The networks at the bottom stay under the chart.
	skin = """
	<screen name="HdsWifiCanaleScreen" resolution="1920,1080" position="0,0" size="1920,1080" flags="wfNoBorder" backgroundColor="#000E1323" title="Cât de aglomerat e Wi-Fi-ul">
		<widget zPosition="1" name="titlu" position="80,20" size="1760,80" font="Regular;44" valign="center" noWrap="1" foregroundColor="#00F2F4F8" backgroundColor="#000E1323" transparent="1" />
		<widget zPosition="1" name="subtitlu" position="80,100" size="1760,54" font="Regular;28" valign="center" foregroundColor="#00AEB9CC" backgroundColor="#000E1323" transparent="1" />
		<eLabel position="60,160" size="1240,570" backgroundColor="#0010162A" />
		<eLabel position="60,744" size="1240,240" backgroundColor="#0010162A" />
		""" + _bare() + """
		<eLabel position="1320,160" size="520,824" backgroundColor="#0010162A" />
		<eLabel position="1320,160" size="520,3" backgroundColor="#00374EA1" />
		<widget zPosition="1" name="rec_titlu" position="1350,174" size="460,50" font="Regular;28" foregroundColor="#00AEB9CC" backgroundColor="#0010162A" transparent="1" />
		<widget zPosition="1" name="rec_canal" position="1350,226" size="460,96" font="Regular;64" foregroundColor="#004FD18B" backgroundColor="#0010162A" transparent="1" />
		<widget zPosition="1" name="rec_text" position="1340,330" size="490,640" font="Regular;26" foregroundColor="#00F2F4F8" backgroundColor="#0010162A" transparent="1" scrollbarMode="showOnDemand" />
		<widget zPosition="1" name="retele" position="90,750" size="1190,232" font="Regular;26" foregroundColor="#00C9D2E3" backgroundColor="#0010162A" transparent="1" />
		<widget zPosition="5" name="lista" position="80,160" size="1760,820" font="Regular;28" foregroundColor="#00F2F4F8" backgroundColor="#000E1323" />
		""" + _TASTE + """
	</screen>"""

	def __init__(self, session, placa=None):
		Screen.__init__(self, session)
		self.placa = placa
		self.cautare = None
		self.rez = None
		self.toate = False
		self["titlu"] = Label(_("Cât de aglomerat e Wi-Fi-ul"))
		self["subtitlu"] = Label(_("Se caută rețelele Wi-Fi..."))
		for i in range(1, 14):
			self["tag%d" % i] = Label("")
			self["bara%d" % i] = ProgressBar()
			self["canal%d" % i] = Label(str(i))
			self["numar%d" % i] = Label("")
		self["rec_titlu"] = Label(_("Recomandare"))
		self["rec_canal"] = Label("")
		self["rec_text"] = ScrollLabel("")
		self["retele"] = Label("")
		self["lista"] = ScrollLabel("")
		self["key_red"] = StaticText(_("Închide"))
		self["key_green"] = StaticText(_("Caută din nou"))
		self["key_yellow"] = StaticText(_("Toate rețelele"))
		# arrows page the viewed text: list of all networks (Yellow) or the recommendation (chart)
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"ok": self.close,
			"cancel": self.close,
			"red": self.close,
			"green": self.cauta,
			"yellow": self.comuta,
			"up": self.paginaSus,
			"down": self.paginaJos,
			"left": self.paginaSus,
			"right": self.paginaJos,
			"upRepeated": self.paginaSus,
			"downRepeated": self.paginaJos,
			"leftRepeated": self.paginaSus,
			"rightRepeated": self.paginaJos,
			# releasing the arrow: no effect, so the log doesn't write "unknown action" at every press
			"upUp": self._nimic,
			"downUp": self._nimic,
			"leftUp": self._nimic,
			"rightUp": self._nimic,
		}, -1)
		self.onLayoutFinish.append(self.pornit)
		self.onClose.append(self.inchis)

	def pornit(self):
		self.setTitle(_("Cât de aglomerat e Wi-Fi-ul"))
		self["lista"].hide()
		# chart (bars, digits, recommendation) hidden until the first result: without a Wi-Fi card or when the search fails,
		# the bars have no values and would be seen randomly under the message
		for i in range(1, 14):
			self["bara%d" % i].setValue(0)
		self._grafic(False)
		if self.placa is None:
			placi = W.placi_wifi()
			self.placa = placi[0] if placi else None
		if self.placa is None:
			self["subtitlu"].setText(_("Receptorul nu are o placă Wi-Fi. Pune una în portul USB și deschide din nou."))
			return
		vechi = W.ultima()
		if vechi is not None and vechi.get("placa") == self.placa:
			self.arata(vechi)
		self.cauta()

	def inchis(self):
		if self.cautare is not None:
			self.cautare.opreste()

	def cauta(self):
		if self.placa is None:
			return
		if self.cautare is not None:
			self.cautare.opreste()
		self["subtitlu"].setText(_("Se caută rețelele Wi-Fi..."))
		self.cautare = W.Cautare(self.placa, self.gata)
		self.cautare.porneste()

	def gata(self, rez):
		if rez.get("stare") != "gata":
			self["subtitlu"].setText(rez.get("mesaj") or _("Căutarea rețelelor n-a reușit. Încearcă din nou."))
			return
		self.arata(rez)

	def _grafic(self, vizibil):
		nume = ["retele", "rec_titlu", "rec_canal", "rec_text"]
		nume += ["%s%d" % (x, i) for i in range(1, 14) for x in ("tag", "bara", "canal", "numar")]
		for n in nume:
			if vizibil:
				self[n].show()
			else:
				self[n].hide()

	def arata(self, rez):
		self.rez = rez
		if not self.toate:
			self._grafic(True)
		sub = _("Rețele găsite pe 2,4 GHz: %d") % rez["numar"]
		self["subtitlu"].setText(sub)
		for c in rez["canale"]:
			i = c["canal"]
			b = self["bara%d" % i]
			b.setValue(max(2, c["procent"]))
			try:
				b.instance.setForegroundColor(gRGB(CULOARE_NIVEL.get(c["nivel"], 0x4FD18B)))
			except Exception:
				pass
			self["numar%d" % i].setText(str(c["retele"]))
			try:
				# recommended channel with green digit, the others white
				self["canal%d" % i].instance.setForegroundColor(gRGB(0x4FD18B if c["recomandat"] else 0xF2F4F8))
			except Exception:
				pass
			tag = ""
			if c["recomandat"]:
				tag = _("recomandat")
			elif c["al_meu"]:
				tag = _("routerul tău")
			self["tag%d" % i].setText(tag)
			try:
				self["tag%d" % i].instance.setForegroundColor(gRGB(0x4FD18B if c["recomandat"] else 0xB7C4FF))
			except Exception:
				pass
		self["rec_canal"].setText(_("Canalul %d") % rez["recomandat"])
		self["rec_text"].setText("\n".join(rez["explicatie"]))
		randuri = []
		for r in rez["retele"][:5]:
			randuri.append("%s   ·   %s   ·   %s%s" % (r["nume"], (_("canalul %d") % r["canal"]) if r["canal"] else
				r["banda"] + " GHz", r["semnal"], ("   ·   " + _("a ta")) if r["a_mea"] else ""))
		self["retele"].setText("\n".join(randuri))
		self["lista"].setText(self.text_toate(rez))

	def text_toate(self, rez):
		randuri = [_("Toate rețelele găsite (%d)") % len(rez["retele"]), ""]
		for r in rez["retele"]:
			loc = (_("canalul %d") % r["canal"]) if r["canal"] else (r["banda"] + " GHz" if r["banda"] else "")
			d = ("%d dBm" % r["dbm"]) if r["dbm"] is not None else ""
			randuri.append("%s   ·   %s   ·   %s %s%s" % (r["nume"], loc, r["semnal"], d,
				("   ·   " + _("a ta")) if r["a_mea"] else ""))
		return "\n".join(randuri)

	def _nimic(self):
		pass

	def _textVazut(self):
		return self["lista"] if self.toate else self["rec_text"]

	def paginaSus(self):
		self._textVazut().pageUp()

	def paginaJos(self):
		self._textVazut().pageDown()

	def comuta(self):
		# list of all networks (ScrollLabel) shrinks to full rows, so a strip remains under it: the bottom networks and the recommendation
		# are hidden while the list is visible, otherwise a row of them would be seen under it. Same for the chart: the 1
		# channel label ("recommended", "your router") starts at x=30, before the list (x=80), and its end remained uncovered
		# next to the list (with enlarged text "re" was visible)
		self.toate = not self.toate
		grafic = ["retele", "rec_text"] + ["%s%d" % (n, i) for i in range(1, 14) for n in ("tag", "bara", "canal", "numar")]
		if self.toate:
			self["lista"].show()
			for n in grafic:
				self[n].hide()
			self["key_yellow"].setText(_("Graficul"))
		else:
			self["lista"].hide()
			if getattr(self, "rez", None) is not None:
				for n in grafic:
					self[n].show()
			self["key_yellow"].setText(_("Toate rețelele"))


class HdsAparateReteaScreen(Screen):
	skin = """
	<screen name="HdsAparateReteaScreen" resolution="1920,1080" position="0,0" size="1920,1080" flags="wfNoBorder" backgroundColor="#000E1323" title="Ce aparate sunt în rețea">
		<widget zPosition="1" name="titlu" position="80,40" size="1760,60" font="Regular;44" foregroundColor="#00F2F4F8" backgroundColor="#000E1323" transparent="1" />
		<widget zPosition="1" name="subtitlu" position="80,104" size="1760,40" font="Regular;28" foregroundColor="#00AEB9CC" backgroundColor="#000E1323" transparent="1" />
		<eLabel position="80,160" size="1240,2" backgroundColor="#00374EA1" />
		<widget zPosition="1" name="lista" position="80,170" size="1240,810" scrollbarMode="showOnDemand" backgroundColor="#000E1323" foregroundColor="#00F2F4F8" backgroundColorSelected="#00374EA1" foregroundColorSelected="#00FFFFFF" transparent="1" />
		<eLabel position="1360,160" size="480,560" backgroundColor="#0010162A" />
		<eLabel position="1360,160" size="480,3" backgroundColor="#00374EA1" />
		<widget zPosition="1" name="cum_titlu" position="1384,180" size="432,40" font="Regular;28" foregroundColor="#00AEB9CC" backgroundColor="#0010162A" transparent="1" />
		<widget zPosition="1" name="cum" position="1384,226" size="432,480" font="Regular;24" foregroundColor="#00F2F4F8" backgroundColor="#0010162A" transparent="1" />
		<widget zPosition="1" name="detalii" position="1360,740" size="480,240" font="Regular;24" foregroundColor="#00C9D2E3" backgroundColor="#000E1323" transparent="1" />
		""" + _TASTE + """
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.dupa_nume = False
		self.aparate = []
		self.ceas = eTimer()
		self.ceas.callback.append(self.citeste)
		self["titlu"] = Label(_("Ce aparate sunt în rețea"))
		self["subtitlu"] = Label(_("Se caută aparatele din rețea..."))
		self["lista"] = MenuList([], content=eListboxPythonMultiContent)
		self["cum_titlu"] = Label(_("Cum se află"))
		self["cum"] = Label(_("Din tabela de vecini a receptorului și o întrebare scurtă trimisă fiecărei adrese din "
			"rețeaua ta (fără căutări de porturi). Numele vin din răspunsurile aparatelor și de la router, producătorul "
			"din lista publică a adreselor MAC. Nimic nu pleacă în afara rețelei tale.\nTelefoanele adormite pot lipsi: "
			"caută din nou peste un minut."))
		self["detalii"] = Label("")
		self["key_red"] = StaticText(_("Închide"))
		self["key_green"] = StaticText(_("Caută din nou"))
		self["key_yellow"] = StaticText(_("Ordinea: după nume"))
		self.textSub = ""
		self.rezWeb = None
		self.cautWeb = False
		self.ceasWeb = eTimer()
		self.ceasWeb.callback.append(self.webGata)
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"ok": self.deschide,
			"cancel": self.close,
			"red": self.close,
			"green": self.cauta,
			"yellow": self.ordine,
			"up": self.sus,
			"down": self.jos,
			"left": self["lista"].pageUp,
			"right": self["lista"].pageDown,
		}, -1)
		self.onLayoutFinish.append(self.pornit)
		self.onClose.append(self.ceas.stop)
		self.onClose.append(self.ceasWeb.stop)

	def pornit(self):
		self.setTitle(_("Ce aparate sunt în rețea"))
		f = _factor()
		self.f = f
		l = self["lista"].l
		# row fonts are set from code: Text Size follows (Components/HdsMarireText), and with enlarged text the
		# row and its boxes grow with them (_y; at 100 % the same numbers)
		l.setFont(0, MT.fontCod(_fontHds("Regular"), int(30 * f)))
		l.setFont(1, MT.fontCod(_fontHds("Regular"), int(22 * f)))
		l.setItemHeight(self._y(78))
		MT.randuriCod(self["lista"], self._y(78))
		self._textMarit()
		self.cauta()

	def _y(self, v):
		"""a list row height (written on 1920), on the current screen and increased with enlarged text"""
		return MT.inaltimeCod(int(v * self.f))

	def _textMarit(self):
		"""Enlarged text (Text size over 100 %, Components/HdsMarireText): title goes up and grows as much as the font row
		(letter tails were cut from 110 %), subtitle the same below it; "How it's found" box grows downwards as much as
		the text requires (from 125 % the last row was lost), with its panel, and the details below go down and shorten.
		At 100 % nothing changes."""
		try:
			from Components import HdsMarireText as MT
			if not MT.marit():
				return
			a = MT.Asezare(self)
			t, s = self["titlu"].instance, self["subtitlu"].instance
			skT, skS = a.dinSkin(t), a.dinSkin(s)
			if skT and skS:
				nT, nS = MT.marimeFont(t) * 140 // 100, MT.marimeFont(s) * 140 // 100
				sus = min(20, max(0, nT - skT[3]))
				a.pune(t, skT[0], skT[1] - sus, skT[2], max(skT[3], nT))
				yS = max(skS[1], skT[1] - sus + max(skT[3], nT) + 4)
				a.pune(s, skS[0], yS, skS[2], max(skS[3], nS))
			cum, det = self["cum"].instance, self["detalii"].instance
			skC, skD, panou = a.dinSkin(cum), a.dinSkin(det), a.cuprinde(cum)
			if skC and skD:
				d = a.creste(cum, MT.inaltimeText(cum), skD[1] + skD[3], maxim=skD[3] // 2)
				if d and panou:
					for e in a.elemente:
						if e[1:5] == panou:
							a.pune(e[0], panou[0], panou[1], panou[2], panou[3] + d)
		except Exception as e:
			print("[HdsAparateRetea] textul marit: %s" % e)

	def cauta(self):
		ok, motiv = A.porneste()
		if not ok and motiv and not A.cautare().lucreaza():
			self["subtitlu"].setText(motiv)
		self.ceas.start(CITIRE_MS, False)
		self.citeste()

	def citeste(self):
		st = A.rezultat()
		if st["stare"] == "lucreaza":
			self["subtitlu"].setText(st.get("faza") or _("Se caută aparatele din rețea..."))
			return
		self.ceas.stop()
		if st["stare"] == "eroare":
			self["subtitlu"].setText(st.get("mesaj", ""))
			return
		if st["stare"] != "gata":
			return
		self.aparate = st["aparate"]
		sub = _("Rețeaua %s · %d aparate găsite · nimic nu pleacă în afara rețelei tale") % (st["retea"], len(self.aparate))
		if st.get("mesaj"):
			sub = st["mesaj"]
		self.textSub = sub
		self["subtitlu"].setText(sub)
		self.umple()

	def umple(self):
		ap = list(self.aparate)
		if self.dupa_nume:
			ap.sort(key=lambda a: ((a["nume"] or "~").lower(), A.ip_num(a["ip"])))
		f = self.f
		try:
			w = self["lista"].instance.size().width()
		except Exception:
			w = int(1240 * f)
		h, y = self._y(78), self._y
		randuri = []
		for a in ap:
			nume = a["nume"] or _("fără nume")
			eticheta = A.text_eticheta(a["eticheta"])
			randuri.append([a,
				MultiContentEntryText(pos=(int(12 * f), 0), size=(int(420 * f), y(44)), font=0,
					flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=nume),
				MultiContentEntryText(pos=(int(12 * f), y(44)), size=(int(420 * f), y(30)), font=1,
					flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=eticheta, color=0xB7C4FF),
				MultiContentEntryText(pos=(int(440 * f), 0), size=(int(240 * f), h), font=0,
					flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=a["ip"]),
				# in the list, short random address (full text is in the details on the right)
				MultiContentEntryText(pos=(int(690 * f), 0), size=(w - int(700 * f), y(44)), font=0,
					flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=_("Adresă aleatoare") if A.mac_aleatoare(a["mac"]) and
					a["producator"] == A.text_producator(a["mac"], None) else a["producator"]),
				MultiContentEntryText(pos=(int(690 * f), y(44)), size=(w - int(700 * f), y(30)), font=1,
					flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=a["mac"].upper(), color=0xAEB9CC),
			])
		self["lista"].setList(randuri)
		self.detalii()

	def detalii(self):
		c = self["lista"].getCurrent()
		if not c:
			self["detalii"].setText("")
			return
		a = c[0]
		linii = [a["nume"] or _("fără nume"), a["ip"], a["mac"].upper(), a["producator"]]
		sursa = {"mdns": _("numele dat de aparat (mDNS)"), "netbios": _("numele de calculator (NetBIOS)"),
			"dns": _("numele știut de router"), "receptor": _("numele receptorului")}.get(a["sursa_nume"], "")
		if sursa:
			linii.append(sursa)
		linii.append(_("OK: pagina web a aparatului, în navigator."))
		self["detalii"].setText("\n".join(linii))

	def deschide(self):
		"""OK on a device: its web page in the receiver's browser. Ports 80 / 443 are tried on a thread (at most two connections
		with timeout), the response is read on the enigma2 thread (ceasWeb)."""
		c = self["lista"].getCurrent()
		if not c or self.cautWeb:
			return
		ip = c[0]["ip"]
		self.cautWeb = True
		self.rezWeb = None
		self["subtitlu"].setText(_("Caut pagina web a aparatului %s...") % ip)

		def merge():
			try:
				adresa = A.adresa_web(ip)
			except Exception as e:
				print("[HdsAparateRetea] pagina web: %r" % (e,))
				adresa = ""
			self.rezWeb = (ip, adresa)
		fir = threading.Thread(target=merge)
		fir.daemon = True
		fir.start()
		self.ceasWeb.start(200, False)

	def webGata(self):
		if self.rezWeb is None:
			return
		self.ceasWeb.stop()
		ip, adresa = self.rezWeb
		self.rezWeb = None
		self.cautWeb = False
		self["subtitlu"].setText(self.textSub)
		from Screens.MessageBox import MessageBox
		if not adresa:
			self.session.open(MessageBox, _("Aparatul %s nu are o pagină web (nu răspunde pe portul 80 și nici pe 443).") % ip,
				MessageBox.TYPE_INFO, timeout=8)
			return
		try:
			from Plugins.Extensions.HdsNavigator.plugin import deschideNavigator
			deschideNavigator(self.session, adresa)
		except Exception as e:
			print("[HdsAparateRetea] navigatorul: %r" % (e,))
			self.session.open(MessageBox, _("Navigatorul web nu se poate deschide acum."), MessageBox.TYPE_ERROR, timeout=8)

	def sus(self):
		self["lista"].up()
		self.detalii()

	def jos(self):
		self["lista"].down()
		self.detalii()

	def ordine(self):
		self.dupa_nume = not self.dupa_nume
		self["key_yellow"].setText(_("Ordinea: după adresă") if self.dupa_nume else _("Ordinea: după nume"))
		self.umple()


def wifi_canale(session, **kwargs):
	session.open(HdsWifiCanaleScreen)


def aparate_retea(session, **kwargs):
	session.open(HdsAparateReteaScreen)
