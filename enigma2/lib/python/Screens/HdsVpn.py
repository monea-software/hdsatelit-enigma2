# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsVpn.py: ecranul "VPN" (Setari > Retea & Internet > VPN): VPN-ul receptorului prin HMA (HideMyAss) sau alt
# furnizor OpenVPN, prin WireGuard, IKEv2/IPsec, OpenConnect (Cisco AnyConnect si altele), Shadowsocks sau L2TP/IPsec.
#
# "Adauga VPN" (un singur rand): de pe stick sau disc (dosarul hdsatelit/vpn sau, fara el, radacina si dosarele ei;
# toate fisierele furnizorului deodata, cu o singura intrebare "Am gasit N servere VPN..."; felul recunoscut singur
# dupa continut) sau datele scrise de mana (felul, serverul, apoi numele, parola, cheia comuna). Dupa adaugare serverul e ales si, daca lipseste
# ceva, tastatura se deschide singura pentru el. Din telefon (fisier sau text lipit) merge in interfata web.
#
# Sus: titlul si starea mare (Conectat, Oprit, Se conecteaza..., Fara legatura cu internetul oprit), cu culoarea ei;
# dedesubt serverul, ce trece prin VPN si adresa vazuta pe internet (sau motivul unei erori). Apoi randurile, toate cu
# sagetile si OK: pornirea/oprirea, furnizorul, serverul (STANGA/DREAPTA trec la serverul de alaturi, OK deschide
# lista), numele si parola (tastatura de pe ecran; dupa salvare nu se mai arata), importul de pe stick, ce trece prin
# VPN, oprirea totala la caderea VPN-ului, pornirea odata cu receptorul, adresa vazuta pe internet, instalarea
# programelor cand lipsesc, stergerile (cu "Nu" ales dinainte) si "Inchide".
# Cu servere din mai multe tari (tara se afla singura din numele fisierului sau adresa serverului, HdsVpn.taraProfil),
# deasupra serverului e randul "Tara": STANGA/DREAPTA trec la tara de alaturi (primul ei server), OK deschide lista
# tarilor; OK pe "Serverul" arata atunci numai serverele tarii alese, iar STANGA/DREAPTA pe el merg prin toate
# serverele, in ordinea tarilor. Cu o singura tara ecranul ramane ca inainte.
# "Reporneste VPN-ul" (numai cu VPN-ul pornit) face legatura din nou, cu acelasi server; "Testeaza viteza" descarca cel
# mult 10 secunde de la un server public de test (prin VPN, cand e pornit) si arata rezultatul. "Test DNS" (VPN0112A,
# BernhardC) arata pe ce interfata pleaca cererile DNS (prin tunel sau pe langa el) si cate nume gasesc serverele; cand
# ocolesc tunelul cu VPN-ul pornit, intreaba daca sa foloseasca DNS-ul tunelului (randul "Foloseste DNS-ul tunelului",
# Da/Nu, Nu din fabrica; lipseste in modul navigator, unde DNS-ul navigatorului e mereu al tunelului). Sub lista,
# explicatia randului ales si rezultatul ultimei comenzi. VERDE porneste sau opreste VPN-ul, GALBEN afla adresa vazuta
# pe internet.
#
# Toata logica e in Components/HdsVpn.py (aceeasi in pagina web /vpn): ecranul citeste stare() la fiecare CITIRE_MS si
# porneste lucrarile (pornire, oprire, stick, adresa, instalare) pe firul lor; rezultatul il ia din stare() la citirea
# urmatoare. O lucrare pornita din web se vede si aici.
#
# Skinul: facut la deschidere dupa marimea ecranului si marimea literelor aleasa de om, ca la "Acces SSH"
# (Screens/HdsAccesSsh.py), cu aceleasi culori si fonturi; un bloc <screen name="HdsVpn"> din skin are intaietate.

from time import time

from enigma import eTimer, getDesktop

from .Screen import Screen
from .MessageBox import MessageBox
from .ChoiceBox import ChoiceBox
from .VirtualKeyBoard import VirtualKeyBoard
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Sources.StaticText import StaticText
from Components import HdsVpn as V

CITIRE_MS = 1000
MESAJ_S = 15

# asezarea la 1920x1080 si litere 100 %: (nume, inaltime, font, spatiu dupa, creste), ca la Acces SSH
LATIME = 1400
MARGINE = 40
CONTINUT = 1320
SUS = 16
JOS = 12
BLOCURI = (
	("titlu", 56, 42, 4, False),
	("stare", 76, 52, 4, False),
	("detalii", 116, 28, 10, True),
	("list", None, 30, 12, True),
	("rand", 108, 26, 4, True),
	("mesaj", 72, 26, 8, True),
	("butoane", 40, 24, 0, True),
)
LISTA_RAND = 44
LISTA_MAX = 9
LISTA_MIN = 3
LISTA_TEXT = 16
INALTIME_MAX = 1046
BUTON_LATIME = 230
CULORI_STARE = {"bun": "#007ddc8a", "chihlimbar": "#00f5b83d", "rau": "#00ff8a7a", "slab": "#009aa6bb"}


def _procentLitere():
	try:
		import skin
		return int(skin.getFontScalePercent())
	except Exception:
		return 100


def asezare(latime, inaltime, procent=None):
	"""Pozitiile si marimile ecranului: {nume: (x, y, l, h, font)}, "fereastra", "randuri", "rand_lista"."""
	if procent is None:
		procent = _procentLitere()
	f = min(inaltime / 1080.0, (latime - 40) / float(LATIME))
	m = procent / 100.0

	def px(x):
		return max(1, int(round(x * f)))

	def text(x):
		return max(1, int(round(x * f * m)))

	def inalt(h, creste):
		return text(h) if creste else px(h)

	def font(x, creste):
		return px(x) if creste else max(1, int(round(x * f / m)))

	rand_lista = text(LISTA_RAND)
	fix = px(SUS) + px(JOS)
	for _nume, h, _font, dupa, creste in BLOCURI:
		fix += px(dupa) + (inalt(h, creste) if h is not None else 0)
	loc = px(INALTIME_MAX) - fix
	randuri = max(LISTA_MIN, min(LISTA_MAX, loc // rand_lista))
	a = {"randuri": randuri, "rand_lista": rand_lista}
	x, l = px(MARGINE), px(CONTINUT)
	y = px(SUS)
	for nume, h, fnt, dupa, creste in BLOCURI:
		h = rand_lista * randuri if h is None else inalt(h, creste)
		a[nume] = (x, y, l, h, font(fnt, creste))
		y += h + px(dupa)
	a["fereastra"] = (px(LATIME), y + px(JOS))
	return a


def skinRezerva(latime, inaltime, procent=None):
	a = asezare(latime, inaltime, procent)
	v = {"pl": a["fereastra"][0], "ph": a["fereastra"][1], "linie": max(1, a["detalii"][4] // 14)}
	for nume in ("titlu", "stare", "detalii", "list", "rand", "mesaj", "butoane"):
		x, y, l, h, font = a[nume]
		v[nume] = "%d,%d" % (x, y)
		v[nume + "_m"] = "%d,%d" % (l, h)
		v[nume + "_f"] = font
	v["li"] = a["rand_lista"]
	v["lo"] = max(1, LISTA_TEXT * a["detalii"][4] // 28)
	x, y, l, h, font = a["butoane"]
	bw = max(1, BUTON_LATIME * a["detalii"][4] // 28)
	v["verde"] = "%d,%d" % (x + l - 2 * bw - font, y)
	v["galben"] = "%d,%d" % (x + l - bw, y)
	v["buton_m"] = "%d,%d" % (bw, h)
	v["ajutor_m"] = "%d,%d" % (max(1, l - 2 * bw - 2 * font), h)
	for k, c in CULORI_STARE.items():
		v["c_" + k] = c
	return """
	<screen name="HdsVpn" position="center,center" size="%(pl)d,%(ph)d" flags="wfNoBorder" backgroundColor="#00101828" title="VPN">
		<eLabel position="0,0" size="%(pl)d,%(linie)d" backgroundColor="#00ffffff" zPosition="1" />
		<widget source="titlu" render="Label" position="%(titlu)s" size="%(titlu_m)s" font="Regular;%(titlu_f)d" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="stare_bun" render="RunningText" options="movetype=swimming,direction=left,step=1,steptime=40,startdelay=2000" position="%(stare)s" size="%(stare_m)s" font="Regular;%(stare_f)d" valign="center" foregroundColor="%(c_bun)s" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="stare_chihlimbar" render="RunningText" options="movetype=swimming,direction=left,step=1,steptime=40,startdelay=2000" position="%(stare)s" size="%(stare_m)s" font="Regular;%(stare_f)d" valign="center" foregroundColor="%(c_chihlimbar)s" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="stare_rau" render="RunningText" options="movetype=swimming,direction=left,step=1,steptime=40,startdelay=2000" position="%(stare)s" size="%(stare_m)s" font="Regular;%(stare_f)d" valign="center" foregroundColor="%(c_rau)s" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="stare_slab" render="RunningText" options="movetype=swimming,direction=left,step=1,steptime=40,startdelay=2000" position="%(stare)s" size="%(stare_m)s" font="Regular;%(stare_f)d" valign="center" foregroundColor="%(c_slab)s" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="detalii" render="RunningText" options="movetype=swimming,direction=top,wrap=1,step=1,steptime=40,startdelay=2000" position="%(detalii)s" size="%(detalii_m)s" font="Regular;%(detalii_f)d" valign="top" foregroundColor="#00c9d2e3" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget name="list" position="%(list)s" size="%(list_m)s" itemHeight="%(li)d" font="Regular;%(list_f)d" foregroundColor="#00f2f4f8" backgroundColor="#00101828" backgroundColorSelected="#00374ea1" foregroundColorSelected="#00ffffff" transparent="1" scrollbarMode="showOnDemand" textOffset="%(lo)d,0" zPosition="2" />
		<widget source="rand" render="Label" position="%(rand)s" size="%(rand_m)s" font="Regular;%(rand_f)d" valign="top" foregroundColor="#00f5b83d" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="mesaj" render="Label" position="%(mesaj)s" size="%(mesaj_m)s" font="Regular;%(mesaj_f)d" valign="top" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="ajutor" render="Label" position="%(butoane)s" size="%(ajutor_m)s" font="Regular;%(butoane_f)d" valign="center" foregroundColor="#009aa6bb" backgroundColor="#00101828" transparent="1" zPosition="6" />
		<widget source="key_green" render="Label" position="%(verde)s" size="%(buton_m)s" font="Regular;%(butoane_f)d" halign="center" valign="center" foregroundColor="#00ffffff" backgroundColor="#00218a3c" transparent="0" zPosition="6" />
		<widget source="key_yellow" render="Label" position="%(galben)s" size="%(buton_m)s" font="Regular;%(butoane_f)d" halign="center" valign="center" foregroundColor="#00101828" backgroundColor="#00e0b324" transparent="0" zPosition="6" />
	</screen>""" % v


# actiunile randurilor
COMUTA = "comuta"
ADAUGA = "adauga"
FARA_FISIERE = "fara_fisiere"
WARP = "warp"
DATE_ACCES = "date_acces"
CERTIFICAT = "certificat"
INSTALEAZA = "instaleaza"
FURNIZOR = "furnizor"
SERVER = "server"
CONT = "cont"
STICK = "stick"
MOD = "mod"
OPRIRE = "oprire"
LA_PORNIRE = "la_pornire"
ICONITA_BARA = "iconita_bara"
IP = "ip"
TARA = "tara"
REPORNESTE = "reporneste"
VITEZA = "viteza"
DNS_TEST = "dns_test"
DNS_TUNEL = "dns_tunel"
FIXEAZA = "fixeaza_gazde"
REFUZURI = "refuzuri"
STERGE = "sterge"
STERGE_TOATE = "sterge_toate"
STERGE_CONT = "sterge_cont"
INCHIDE = "inchide"
# randurile care pornesc o lucrare (cat merge alta, OK spune intai sa astepti)
CU_LUCRARE = (COMUTA, INSTALEAZA, STICK, IP, ADAUGA, REPORNESTE, VITEZA, WARP, DNS_TEST)
CU_SAGETI = ("program", "program_ora", "program_minute", FURNIZOR, TARA, SERVER, MOD, OPRIRE, LA_PORNIRE, ICONITA_BARA, DNS_TUNEL, FIXEAZA)


def _da(v):
	return _("da") if v else _("nu")


def tariMai(s):
	"""Tarile serverelor, numai cand sunt cel putin doua (altfel randul "Tara" lipseste)."""
	tari = s.get("tari") or []
	return tari if len(tari) > 1 else []


def taraAleasa(s):
	"""Codul tarii serverului ales; fara server ales, prima tara."""
	if s.get("profil"):
		return s["profil"].get("tara") or ""
	tari = s.get("tari") or []
	return tari[0]["cod"] if tari else ""


def serverePeTara(s):
	"""Serverele aratate in lista si la STANGA/DREAPTA: ale tarii alese cand sunt mai multe tari, altfel toate."""
	if not tariMai(s):
		return list(s["profiluri"])
	cod = taraAleasa(s)
	return [p for p in s["profiluri"] if (p.get("tara") or "") == cod]


def culoareStare(s):
	return {"conectat": "bun", "se_conecteaza": "chihlimbar", "blocat": "rau", "eroare": "rau"}.get(s["legatura"], "slab")


def randuri(s):
	"""Randurile listei dupa stare: (text, actiune, explicatie)."""
	r = []
	fel = s["fel"]
	if s["lipsesc"]:
		r.append((_("Instalează programele VPN"), INSTALEAZA, V.textProgrameLipsa(fel)))
	elif s.get("indisponibil"):
		r.append(("%s: %s" % (V.textFel(fel), _("nu merge pe acest receptor")), FURNIZOR, s.get("text_indisponibil", "")))
	if s["pornit"] or s["legatura"] in ("conectat", "se_conecteaza", "blocat"):
		r.append((_("VPN: pornit"), COMUTA, _("OK oprește VPN-ul. Internetul merge apoi direct, prin rețeaua ta.")))
		if s["pornit"]:
			r.append((_("Repornește VPN-ul"), REPORNESTE,
				_("OK face legătura din nou, cu același server. Ajută când VPN-ul s-a blocat sau merge greu.")))
	else:
		r.append((_("VPN: oprit"), COMUTA, _("OK pornește VPN-ul cu serverul ales.")))
	r.append(("%s: %s" % (_("Furnizorul"), V.textFurnizor(s["furnizor"])), FURNIZOR, V.textCumIeiFisierele(s["furnizor"])))
	r.append((_("NordVPN recommended servers"), "nord", _("Countries and server load; refresh in the background.")))
	# ecranul furnizorilor fara fisiere (Screens/HdsVpnFurnizor.py): contul si tara, receptorul face restul
	r.append((_("Alege furnizorul (fără fișiere)"), FARA_FISIERE,
		_("NordVPN, Surfshark, PIA, Mullvad: scrii contul și alegi țara; receptorul face restul.")))
	r.append((_("Create a Cloudflare WARP profile"), WARP,
		_("Create a WireGuard profile after accepting Cloudflare's service terms. The VPN stays off until you start it.")))
	tari = tariMai(s)
	if tari:
		cod = taraAleasa(s)
		t = [x for x in tari if x["cod"] == cod]
		nume = t[0]["nume"] if t else V.numeTara(cod)
		r.append(("%s: %s (%d)" % (_("Țara"), nume, len(serverePeTara(s))), TARA,
			_("STÂNGA/DREAPTA: țara de alături, cu primul ei server. OK: lista țărilor (%d).") % len(tari)))
	if s["profil"]:
		r.append(("%s: %s" % (_("Serverul"), s["profil"]["titlu"]), SERVER,
			_("STÂNGA/DREAPTA: serverul de alături. OK: lista serverelor (%d).") % len(serverePeTara(s))))
		r.append((_("Save this server as a favourite: %s") % _da(s.get("favorit_curent")), "favorit_curent",
			_("OK adds or removes the selected server from favourites. Saved servers are marked with *.")))
	else:
		r.append((_("Serverul: niciunul ales"), SERVER, _("OK: lista serverelor (%d). Fără servere, importă întâi fișierele.")
			% s["nr_profiluri"]))
	if fel == "openvpn":
		r.append(("%s (%s)" % (V.textCont(s["furnizor"]), (" / ".join((s.get("date_acces") or {}).values()) or _("salvate")) if s["cont"] else _("lipsesc")), CONT,
			V.textExplicatieCont(s["furnizor"])))
	elif s["profil"] and s.get("campuri"):
		lipsa = s.get("campuri_lipsa") or []
		r.append(("%s (%s)" % (_("Datele de acces"), " / ".join((s.get("date_acces") or {}).values()) or _("lipsesc")), DATE_ACCES,
			_("OK: scrii %s. Datele se văd și după salvare. Se scriu mai ușor din telefon, în interfața web.")
			% ", ".join(V.textCamp(c) for c in s["campuri"])))
	if s.get("configurare_text"):
		r.append((_("Configurarea serverului"), "configurare", s["configurare_text"]))
	if s.get("pin_propus"):
		r.append((_("Ai încredere în certificatul serverului?"), CERTIFICAT,
			_("Serverul are un certificat pe care receptorul nu îl cunoaște. OK, dacă e serverul tău sau al firmei tale.")))
	r.append((_("Adaugă VPN"), ADAUGA, _("De pe stick sau disc, toate deodată: fișierele furnizorului (.conf, .ovpn, "
		".sswan, .mobileconfig sau arhiva .zip, din rădăcină sau din dosarul lor), ori datele scrise de mână. Felul se "
		"recunoaște singur. Din telefon, în interfața web.") + " " +
		_("Fișierul WireGuard (.conf) are totul înăuntru: nu cere cont, nume, parolă sau token.")))
	r.append(("%s: %s" % (_("Ce trece prin VPN"), V.textMod(s["mod"])), MOD, textExplicatieMod(s)))
	# AS344: numai in modul ales (adresele alese sunt ale lui)
	if s["mod"] == "ales":
		r.append(("%s: %s" % (_("Fixează adresele site-urilor alese"), _da(s.get("fixeaza_gazde"))), FIXEAZA,
			V.textExplicatieFixeaza()))
	# in modul navigator oprirea totala e mereu (navigatorul n-are alta iesire decat tunelul), deci randul lipseste
	if s["mod"] != "navigator":
		r.append(("%s: %s" % (_("Oprire totală la căderea VPN-ului"), _da(s["oprire_totala"])), OPRIRE,
			_("Dacă VPN-ul cade, receptorul nu mai iese în internet până revine. Rețeaua din casă merge.")))
	r.append(("%s: %s" % (_("Pornește odată cu receptorul"), _da(s["la_pornire"])), LA_PORNIRE,
		_("VPN-ul pornește singur după fiecare pornire a receptorului, dacă era pornit.")))
	r.append(("%s: %s" % (_("Program zilnic VPN"), _da(s.get("program", False))), "program", _("Săgețile schimbă alegerea.")))
	if s.get("program"):
		r.append(("%s: %s" % (_("Pornește VPN la ora"), s.get("program_ora", "03:00")), "program_ora", _("Săgețile schimbă ora cu un minut.")))
		r.append(("%s: %s" % (_("Oprește după (minute)"), s.get("program_minute", 60)), "program_minute", _("Săgețile schimbă durata cu un minut.")))
	r.append((_("Verifică adresa văzută pe internet"), IP, _("Află adresa IP și țara pe care le văd site-urile acum.")))
	v = s.get("viteza")
	r.append(("%s: %s" % (_("Testează viteza"), V.textViteza(v, scurt=True)) if v else _("Testează viteza"), VITEZA,
		V.textViteza(v) if v else _("Descarcă cel mult 10 secunde de la un server public de test și arată viteza. "
			"Cu VPN-ul pornit, viteza se măsoară prin VPN.")))
	# AS344: canalele refuzate de sursa si drumul pe care au fost incercate; OK arata lista intreaga
	if s.get("refuzuri"):
		r.append(("%s: %d" % (_("Canale refuzate"), len(s["refuzuri"])), REFUZURI,
			"; ".join(V.textRefuzuri(s["refuzuri"])[:2]) + ". " + V.textSfatRefuzuri()))
	d = s.get("dns")
	r.append(("%s: %s" % (_("Test DNS"), V.textDns(d, scurt=True)) if d else _("Test DNS"), DNS_TEST,
		V.textDns(d) if d else V.textExplicatieTestDns()))
	# in modul navigator DNS-ul navigatorului e mereu al tunelului (NETNS), iar restul receptorului merge direct
	if s["mod"] != "navigator":
		r.append(("%s: %s" % (_("Folosește DNS-ul tunelului"), _da(s.get("dns_tunel"))), DNS_TUNEL,
			V.textExplicatieDnsTunel()))
	if s["profil"]:
		r.append((_("Șterge serverul ales"), STERGE, _("Șterge de pe receptor fișierul serverului %s.") % s["profil"]["titlu"]))
	if s["nr_profiluri"]:
		r.append(("%s (%d)" % (_("Șterge toate serverele acestui furnizor"), s["nr_profiluri"]), STERGE_TOATE,
			_("Șterge de pe receptor toate fișierele importate pentru acest furnizor.")))
	r.append(("%s: %s" % (_("Iconița VPN în bara canalului"), _da(s.get("iconita_bara", False))), ICONITA_BARA,
		_("Verde când VPN-ul este conectat, roșu când nu este conectat. Oprită din fabrică.")))
	r.append((_("Prefer favourite and measured servers: %s") % _da(s.get("recomandate")), "recomandate",
		_("No keeps the current server order. Yes shows favourites first within each country, then lower ping and load.")))
	r.append((_("Refresh server ping and load"), "masoara",
		_("Measures up to 32 servers in the background, starting with the selected country. This does not change the connection.")))
	r.append((_("Keep the WireGuard tunnel: %s") % _da(s.get("pastreaza_tunel")), "pastreaza_tunel",
		_("Switch endpoints only when the key, tunnel addresses and routes match. Otherwise keep the current connection. No uses the current reconnect behaviour.")))
	if fel == "openvpn" and s["cont"]:
		r.append((_("Șterge numele și parola"), STERGE_CONT, _("Șterge de pe receptor numele și parola contului.")))
	r.append((_("Închide"), INCHIDE, ""))
	return r


def textExplicatieMod(s):
	return V.textExplicatieMod(s)


class HdsVpn(Screen):

	def __init__(self, session):
		marime = getDesktop(0).size()
		self.skin = skinRezerva(marime.width(), marime.height())
		Screen.__init__(self, session)
		titlu = _("VPN")
		self.setTitle(titlu)
		self["titlu"] = StaticText(titlu)
		for k in CULORI_STARE:
			self["stare_" + k] = StaticText("")
		self["detalii"] = StaticText("")
		self["list"] = MenuList([])
		self["rand"] = StaticText("")
		self["mesaj"] = StaticText("")
		self["ajutor"] = StaticText(_("OK: alege · STÂNGA/DREAPTA: schimbă"))
		self["key_green"] = StaticText(_("Pornește"))
		self["key_yellow"] = StaticText(_("Adresa IP"))
		self._randuri = []
		from Components import HdsVpnNord
		HdsVpnNord.opened()
		self._citireFundal = None
		self._citireInchisa = False
		self._citireCeruta = False
		self._stare = None
		self._vazuta = None
		self._mesajPana = 0
		# dupa Adauga VPN: la citirea urmatoare, daca lipsesc programele, se alege randul "Instaleaza programele VPN"
		self._dupaAdaugare = False
		self["actiuni"] = ActionMap(["OkCancelActions", "DirectionActions", "ColorActions"], {
			"ok": self.ok,
			"cancel": self.close,
			"up": self.sus,
			"down": self.jos,
			"left": self.stanga,
			"right": self.dreapta,
			"green": self.verde,
			"yellow": self.galben,
		}, -1)
		# The channel bar loses its action maps while this menu is open.
		self._capturaApasata = None
		self._capturaLunga = False
		self["capturaTaste"] = ActionMap(["HdsAlocareTasteActions"], {
			c + "_" + f: (lambda c=c, f=f: self._tastaCaptura(c, f))
			for c in ("red", "green", "yellow", "blue") for f in ("m", "r", "l", "b")}, -2)
		getattr(self, "onExecEnd", []).append(self._anuleazaCaptura)
		self["list"].onSelectionChanged.append(self._randAles)
		self._ceas = eTimer()
		self._ceas.callback.append(self._citeste)
		self.onLayoutFinish.append(self._porneste)
		self.onClose.append(self._opresteCitirea)

	def _anuleazaCaptura(self):
		self._capturaApasata = None
		self._capturaLunga = False

	def _tastaCaptura(self, culoare, faza):
		from Components.HdsTasteRapide import actiune_efectiva
		if self._capturaApasata != culoare and actiune_efectiva(culoare) != "captura":
			return 0
		if faza == "m":
			self._capturaApasata = culoare
			self._capturaLunga = False
		elif self._capturaApasata != culoare:
			return 0
		elif faza == "l" and not self._capturaLunga:
			self._capturaLunga = True
			self.captura()
		elif faza == "b":
			lung = self._capturaLunga
			self._anuleazaCaptura()
			if not lung:
				if culoare == "green":
					self.verde()
				elif culoare == "yellow":
					self.galben()
		return 1

	def captura(self):
		try:
			from Components import HdsCapturi
			return HdsCapturi.captureaza(self.session)
		except Exception as eroare:
			print("[HdsVpn] captura: %s" % type(eroare).__name__)
			return False

	def _porneste(self):
		ultima = V.LUCRARI.stare()["ultima"]
		self._vazuta = ultima["id"] if ultima else None
		self._citeste()

	# ------------------------------------------------------------------ citirea

	def _opresteCitirea(self):
		self._citireInchisa = True
		self._ceas.stop()
		if self._citireFundal is not None:
			self._citireFundal.opreste()

	def _citeste(self):
		self._ceas.stop()
		if self._citireInchisa:
			return
		if self._citireFundal is None:
			from Hds.DabT2.fundal import Fundal
			self._citireFundal = Fundal("vpn-stare")
		if self._citireFundal.in_curs():
			self._citireCeruta = True
			return
		self._citireCeruta = False
		if not self._citireFundal.lanseaza(V.stare, self._citita):
			self._ceas.start(CITIRE_MS * 3, True)

	def _citita(self, ok, s):
		if self._citireInchisa:
			return
		if self._citireCeruta:
			self._citeste()
			return
		if not ok:
			print("[HdsVpn] starea: citire esuata")
			self._ceas.start(CITIRE_MS * 3, True)
			return
		self._stare = s
		culoare = culoareStare(s)
		text = V.textLegatura(s)
		for k in CULORI_STARE:
			self["stare_" + k].setText(text if k == culoare else "")
		self["detalii"].setText("\n".join(V.textDetalii(s)))
		pornit = s["pornit"] or s["legatura"] in ("conectat", "se_conecteaza", "blocat")
		self["key_green"].setText(_("Oprește") if pornit else _("Pornește"))
		self._puneRanduri(randuri(s))
		self._arataLucrarea(s["lucrare"])
		self._ceas.start(CITIRE_MS, True)

	def _puneRanduri(self, noi):
		# randul instalarii apare sus, iar lista ramanea derulata pe "Adauga VPN": omul nu vedea pasul urmator
		instalarea = self._dupaAdaugare and bool(noi) and noi[0][1] == INSTALEAZA
		self._dupaAdaugare = False
		if [r[:2] for r in noi] == [r[:2] for r in self._randuri]:
			self._randuri = noi
			if instalarea:
				self["list"].moveToIndex(0)
			self._randAles()
			return
		ales = self._randAlesAcum()
		self._randuri = noi
		self["list"].setList([r[0] for r in noi])
		index = 0
		if ales is not None and not instalarea:
			for i, r in enumerate(noi):
				if r[1] == ales[1]:
					index = i
					break
		self["list"].moveToIndex(index)
		self._randAles()

	def _randAlesAcum(self):
		index = self["list"].getSelectionIndex()
		if 0 <= index < len(self._randuri):
			return self._randuri[index]
		return None

	def _lucreaza(self):
		return self._stare["lucrare"]["lucreaza"] if self._stare else None

	def _randAles(self):
		r = self._randAlesAcum()
		lucreaza = self._lucreaza()
		self["rand"].setText(V.textLucrare(lucreaza) if lucreaza else (r[2] if r else ""))

	def _arataLucrarea(self, l):
		ultima = l["ultima"]
		if ultima and ultima["id"] != self._vazuta:
			self._vazuta = ultima["id"]
			self._mesaj(ultima["mesaj"])
			if ultima["nume"] == V.LUCRARE_STICK and ultima["reusit"]:
				self._dupaAdaugare = True
			# testul DNS a gasit DNS-ul pe langa tunel: o singura intrebare, Da porneste "Foloseste DNS-ul tunelului"
			# numai dupa un test pornit de pe acest ecran (nu din pagina web) si cu ecranul VPN deasupra
			if ultima["nume"] == V.LUCRARE_DNS and getattr(self, "_asteptDns", False):
				self._asteptDns = False
				if (self._stare or {}).get("dns_propune") and self._deasupra():
					self.session.openWithCallback(lambda da: da and self._schimba(dns_tunel=True), MessageBox,
						_("DNS-ul ocolește tunelul VPN. Folosești DNS-ul tunelului cât VPN-ul e pornit?"),
						MessageBox.TYPE_YESNO, default=True)
			# dupa Adauga VPN de pe stick: daca serverul ales cere nume, parola sau cheie, tastatura vine singura
			if ultima["nume"] == V.LUCRARE_STICK and getattr(self, "_asteptCampuri", False):
				self._asteptCampuri = False
				if ultima["reusit"] and self._stare and self._stare.get("campuri_lipsa"):
					self._cereCampuri(list(self._stare["campuri_lipsa"]))
		elif self._mesajPana and time() > self._mesajPana:
			self._mesajPana = 0
			self["mesaj"].setText("")
		self._randAles()

	def _deasupra(self):
		"""Ecranul VPN e cel de sus (nicio alta fereastra deschisa peste el)."""
		try:
			return self.session.current_dialog is self
		except Exception:
			return True

	def _mesaj(self, text):
		self["mesaj"].setText(text or "")
		self._mesajPana = time() + MESAJ_S

	# ------------------------------------------------------------------ tastele

	def sus(self):
		self["list"].up()

	def jos(self):
		self["list"].down()

	def stanga(self):
		self._sageata(-1)

	def dreapta(self):
		self._sageata(1)

	def _sageata(self, pas):
		r = self._randAlesAcum()
		s = self._stare
		if r is None or s is None or r[1] not in CU_SAGETI:
			self["list"].pageUp() if pas < 0 else self["list"].pageDown()
			return
		a = r[1]
		if a == "program":
			self._schimba(program=not s.get("program", False))
		elif a == "program_ora":
			h, m = map(int, s.get("program_ora", "03:00").split(":"))
			n = (h * 60 + m + pas) % 1440
			self._schimba(program_ora="%02d:%02d" % divmod(n, 60))
		elif a == "program_minute":
			self._schimba(program_minute=max(1, min(1440, s.get("program_minute", 60) + pas)))
		elif a == FURNIZOR:
			lista = s.get("furnizori") or list(V.FURNIZORI)
			i = lista.index(s["furnizor"]) if s["furnizor"] in lista else 0
			self._schimba(furnizor=lista[(i + pas) % len(lista)])
		elif a == TARA:
			tari = tariMai(s)
			coduri = [t["cod"] for t in tari]
			cod = taraAleasa(s)
			i = coduri.index(cod) if cod in coduri else -1
			self._schimba(profil=tari[(i + pas) % len(tari)]["primul"])
		elif a == SERVER:
			# toate serverele, in ordinea tarilor: dupa ultimul server al unei tari vine primul al tarii urmatoare
			lista = s["profiluri"]
			if not lista:
				self._mesaj(_("Nu sunt servere pentru acest furnizor. Importă întâi fișierele."))
				return
			ids = [p["id"] for p in lista]
			i = ids.index(s["profil"]["id"]) if (s["profil"] and s["profil"]["id"] in ids) else -1
			self._schimba(profil=ids[(i + pas) % len(ids)])
		elif a == MOD:
			moduri = s.get("moduri") or list(V.MODURI)
			i = moduri.index(s["mod"]) if s["mod"] in moduri else 0
			self._schimba(mod=moduri[(i + pas) % len(moduri)])
		elif a == OPRIRE:
			self._schimba(oprire_totala=not s["oprire_totala"])
		elif a == LA_PORNIRE:
			self._schimba(la_pornire=not s["la_pornire"])
		elif a == ICONITA_BARA:
			self._schimba(iconita_bara=not s.get("iconita_bara", False))
		elif a == DNS_TUNEL:
			self._schimba(dns_tunel=not s.get("dns_tunel", False))
		elif a == FIXEAZA:
			self._schimba(fixeaza_gazde=not s.get("fixeaza_gazde", False))

	def _schimba(self, **schimbari):
		try:
			_reusit, mesaj, _numar = V.schimba(**schimbari)
		except Exception as eroare:
			mesaj = _("Eroare pe receptor: %s") % eroare
		self._mesaj(mesaj)
		self._citeste()

	def _intreaba(self, text, cand_da):
		self.session.openWithCallback(cand_da, MessageBox, text, MessageBox.TYPE_YESNO, default=False)

	def ok(self):
		r = self._randAlesAcum()
		s = self._stare
		if r is None or s is None:
			return
		a = r[1]
		if a in CU_LUCRARE and self._lucreaza() and not (a == COMUTA and s.get("poate_opri")):
			self._mesaj(_("Așteaptă să se termine ce ai pornit înainte."))
			return
		if a == INCHIDE:
			self.close()
		elif a == COMUTA:
			self.verde()
		elif a == INSTALEAZA:
			self._intreaba(_("Instalezi programele VPN din feedul de extensii HD Satelit? Durează câteva minute."),
				lambda da: da and self._lucrare(lambda: V.pornesteInstalarea(s["fel"])))
		elif a == "nord":
			from Screens.HdsVpnNord import HdsVpnNord
			self.session.open(HdsVpnNord)
		elif a == FURNIZOR:
			chei = s.get("furnizori") or list(V.FURNIZORI)
			lista = [(V.textFurnizor(f), f) for f in chei]
			self.session.openWithCallback(self._furnizorAles, ChoiceBox, title=_("Furnizorul VPN"), list=lista,
				selection=chei.index(s["furnizor"]) if s["furnizor"] in chei else 0)
		elif a == TARA:
			tari = tariMai(s)
			coduri = [t["cod"] for t in tari]
			lista = [("%s (%d)" % (t["nume"], t["nr"]), t["primul"]) for t in tari]
			cod = taraAleasa(s)
			self.session.openWithCallback(self._serverAles, ChoiceBox, title=_("Țara"), list=lista,
				selection=coduri.index(cod) if cod in coduri else 0)
		elif a == REPORNESTE:
			self._lucrare(V.pornesteRepornirea)
		elif a in ("recomandate", "favorit_curent", "pastreaza_tunel"):
			self._schimba(**{a: not s.get(a, False)})
		elif a == "masoara":
			self._schimba(masoara=True)
		elif a == VITEZA:
			self._lucrare(V.pornesteViteza)
		elif a == DNS_TEST:
			self._asteptDns = True
			self._lucrare(V.pornesteDns)
		elif a == SERVER:
			servere = serverePeTara(s)
			if not servere:
				self._mesaj(_("Nu sunt servere pentru acest furnizor. Importă întâi fișierele."))
				return
			lista = [(p.get("eticheta", p["titlu"]), p["id"]) for p in servere]
			ids = [p["id"] for p in servere]
			ales = ids.index(s["profil"]["id"]) if (s["profil"] and s["profil"]["id"] in ids) else 0
			self.session.openWithCallback(self._serverAles, ChoiceBox, title=_("Serverul"), list=lista, selection=ales)
		elif a == REFUZURI:
			from Screens.TextBox import TextBox
			self.session.open(TextBox, text="\n".join(V.textRefuzuri(s.get("refuzuri")) + ["", V.textSfatRefuzuri()]),
				title=_("Canale refuzate"))
		elif a == "configurare":
			from Screens.TextBox import TextBox
			self.session.open(TextBox, text=s.get("configurare_text", ""), title=_("Configurarea serverului"))
		elif a == CONT:
			self.session.openWithCallback(self._numeScris, VirtualKeyBoard, title=_("Numele contului VPN"), text=(s.get("date_acces") or {}).get("nume", ""))
		elif a == STICK:
			self._lucrare(V.pornesteStick)
		elif a == FARA_FISIERE:
			from .HdsVpnFurnizor import HdsVpnFurnizor
			self.session.openWithCallback(lambda *x: self._citeste(), HdsVpnFurnizor, s["furnizor"])
		elif a == WARP:
			from Components import HdsWarp
			self._intreaba(_(HdsWarp.CONSENT), lambda da: da and self._lucrare(
				lambda: V.LUCRARI.porneste(V.LUCRARE_ADAUGA, HdsWarp.prepare, True)))
		elif a == ADAUGA:
			lista = [(_("De pe stick sau disc"), "stick"), (_("Scriu datele de mână"), "mana")]
			self.session.openWithCallback(self._adaugaAles, ChoiceBox, title=_("Adaugă VPN"), list=lista)
		elif a == DATE_ACCES:
			self._cereCampuri(list(s.get("campuri") or []))
		elif a == CERTIFICAT:
			self._intreaba(_("Ai încredere în certificatul serverului? Alege Da numai dacă serverul e al tău sau al "
				"firmei tale."), self._confirmaCertificat)
		elif a in (MOD, OPRIRE, LA_PORNIRE, ICONITA_BARA, DNS_TUNEL, FIXEAZA):
			self._sageata(1)
		elif a == IP:
			self.galben()
		elif a == STERGE:
			self._intreaba(_("Ștergi serverul %s?") % s["profil"]["titlu"], self._confirmaSterge)
		elif a == STERGE_TOATE:
			self._intreaba(_("Ștergi toate serverele acestui furnizor (%s)?") % s["nr_profiluri"], self._confirmaStergeToate)
		elif a == STERGE_CONT:
			self._intreaba(_("Ștergi numele și parola de pe receptor?"), self._confirmaStergeCont)

	# ------------------------------------------------------------------ Adauga VPN

	def _adaugaAles(self, ales):
		if not ales:
			return
		if ales[1] == "stick":
			# toate fisierele furnizorului deodata (tamiciav7, 14.11.2026): o singura intrebare cand sunt mai multe
			try:
				g = V.cautaStick()
			except Exception as eroare:
				print("[HdsVpn] stickul: %r" % (eroare,))
				g = {"servere": 0, "stick": True}
			if g["servere"] > 1:
				self.session.openWithCallback(self._stickConfirmat, MessageBox, V.textIntrebareStick(g),
					MessageBox.TYPE_YESNO, default=True)
			elif g["servere"] == 1:
				self._stickConfirmat(True)
			else:
				self._mesaj(V.textNimicPeStick(g))
			return
		feluri = (self._stare or {}).get("feluri_adauga") or []
		if not feluri:
			self._mesaj(_("Pe acest receptor nu merge niciun VPN care se scrie de mână."))
			return
		self.session.openWithCallback(self._felAles, ChoiceBox, title=_("Felul VPN-ului"), list=[(t, f) for f, t in feluri])

	def _stickConfirmat(self, da):
		if not da:
			V.uitaStick()
			return
		self._asteptCampuri = True
		self._lucrare(V.pornesteStick)

	def _felAles(self, ales):
		if not ales:
			return
		self._manual = {"fel": ales[1]}
		titlu = {"openconnect": _("Adresa serverului (de pildă https://vpn.firma.ro)"),
			"shadowsocks": _("Serverul și portul (de pildă ss.exemplu.ro:8388)")}.get(ales[1],
			_("Adresa serverului (de pildă vpn.exemplu.ro)"))
		self.session.openWithCallback(self._serverScris, VirtualKeyBoard, title=titlu, text="")

	def _serverScris(self, text):
		if text is None or not text.strip():
			return
		self._manual["server"] = text.strip()
		fel = self._manual["fel"]
		if fel == "openconnect":
			lista = [("Cisco AnyConnect, ocserv", "anyconnect"), ("GlobalProtect (Palo Alto)", "gp"),
				("Pulse Secure (Ivanti)", "pulse"), ("Juniper Network Connect", "nc"), ("Fortinet", "fortinet"),
				("F5 BIG-IP", "f5"), ("Array Networks", "array")]
			self.session.openWithCallback(self._protocolAles, ChoiceBox, title=_("Felul serverului"), list=lista)
		elif fel == "shadowsocks":
			lista = [(m, m) for m in V.METODE_SS]
			self.session.openWithCallback(self._metodaAleasa, ChoiceBox, title=_("Metoda (cifrul)"), list=lista,
				selection=V.METODE_SS.index("chacha20-ietf-poly1305"))
		else:
			self._adaugaManual()

	def _protocolAles(self, ales):
		if ales:
			self._manual["protocol"] = ales[1]
			self._adaugaManual()

	def _metodaAleasa(self, ales):
		if ales:
			self._manual["metoda"] = ales[1]
			self._adaugaManual()

	def _adaugaManual(self):
		date = dict(self._manual)
		self._manual = {}
		# IKEv2: certificatul CA al furnizorului (daca il da) se ia de pe stick, din dosarul hdsatelit/vpn
		fisiere = []
		if date.get("fel") == "ikev2":
			try:
				fisiere = [x for x in V.fisiereStick() if x[0].lower().endswith(V.EXT_ALATURI)]
			except Exception as eroare:
				print("[HdsVpn] stickul: %r" % (eroare,))
		try:
			reusit, mesaj, d = V.adaugaVpn(fisiere, campuri=date)
		except Exception as eroare:
			reusit, mesaj, d = False, _("Eroare pe receptor: %s") % eroare, {}
		self._mesaj(mesaj)
		self._dupaAdaugare = bool(reusit)
		self._citeste()
		if reusit and d.get("lipsesc"):
			self._cereCampuri(list(d["lipsesc"]))

	def _cereCampuri(self, campuri):
		"""Tastatura pentru fiecare camp de acces, pe rand; salvarea la urma (nimic pe jumatate)."""
		self._campuri = [c for c in campuri if c in V.CAMPURI]
		self._valori = {}
		self._urmatorulCamp()

	def _urmatorulCamp(self):
		if not self._campuri:
			s = self._stare
			if self._valori and s and s["profil"]:
				_reusit, mesaj = V.salveazaSecrete(s["profil"]["id"], **self._valori)
				self._mesaj(mesaj)
			self._valori = {}
			self._citeste()
			return
		c = self._campuri[0]
		titlu = {"nume": _("Numele contului VPN"), "parola": _("Parola contului VPN"),
			"psk": _("Cheia comună (PSK)")}[c]
		self.session.openWithCallback(self._campScris, VirtualKeyBoard, title=titlu, text=(self._stare.get("date_acces") or {}).get(c, ""), hdsSecret=c != "nume")

	def _campScris(self, text):
		if text is None:
			self._campuri, self._valori = [], {}
			return
		c = self._campuri.pop(0)
		self._valori[c] = text.strip() if c == "nume" else text
		self._urmatorulCamp()

	def _confirmaCertificat(self, da):
		if da:
			self._mesaj(V.pastreazaCertificatul()[1])
			self._citeste()

	def _lucrare(self, porneste):
		if porneste() is None:
			self._mesaj(_("Așteaptă să se termine ce ai pornit înainte."))
		self._citeste()

	def _furnizorAles(self, ales):
		if ales:
			self._schimba(furnizor=ales[1])

	def _serverAles(self, ales):
		if ales:
			self._schimba(profil=ales[1])

	def _numeScris(self, nume):
		if nume is None:
			return
		nume = nume.strip()
		if not nume:
			self._mesaj(_("Numele nu poate fi gol."))
			return
		self._nume = nume
		# hdsSecret: cu asistenta pornita, prima tasta din parola cere oprirea ei (titlul tradus nu se mai cauta)
		self.session.openWithCallback(self._parolaScrisa, VirtualKeyBoard,
			title=_("Parola contului VPN"), text=(self._stare.get("date_acces") or {}).get("parola", ""), hdsSecret=True)

	def _parolaScrisa(self, parola):
		nume = getattr(self, "_nume", "")
		self._nume = ""
		if parola is None or not nume:
			return
		_reusit, mesaj = V.salveazaCont(nume, parola)
		self._mesaj(mesaj)
		self._citeste()

	def _confirmaSterge(self, da):
		if da and self._stare and self._stare["profil"]:
			self._mesaj(V.stergeProfil(self._stare["profil"]["id"])[1])
			self._citeste()

	def _confirmaStergeToate(self, da):
		if da and self._stare:
			self._mesaj(V.stergeGrup(self._stare["furnizor"])[1])
			self._citeste()

	def _confirmaStergeCont(self, da):
		if da:
			self._mesaj(V.stergeCont()[1])
			self._citeste()

	def verde(self):
		s = self._stare
		if s is None:
			return
		if self._lucreaza() and not s.get("poate_opri"):
			self._mesaj(_("Așteaptă să se termine ce ai pornit înainte."))
			return
		pornit = s["pornit"] or s["legatura"] in ("conectat", "se_conecteaza", "blocat")
		self._lucrare(V.opresteVpn if pornit else V.pornesteVpn)

	def galben(self):
		if self._lucreaza():
			self._mesaj(_("Așteaptă să se termine ce ai pornit înainte."))
			return
		self._lucrare(V.pornesteIp)
