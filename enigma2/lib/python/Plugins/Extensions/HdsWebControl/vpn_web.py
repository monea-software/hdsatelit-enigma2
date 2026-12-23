# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# vpn_web.py: "VPN" in the web interface (HdsWebControl), pair of the TV screen (Screens/HdsVpn.py, Settings >
# Network & Internet > VPN). Same data, same texts and same commands, from Components/HdsVpn.py: status and
# address seen on the internet, start and stop, provider (HMA, OpenVPN, WireGuard), server, name and password
# (written here, never shown back; password field is plain text, visible while typing,
# no asterisks, and after saving the page says only "saved" and puts the change prompt in the field), importing files
# from phone or stick, what goes through VPN (all or only IPTV and addresses written here), total stop, start with
# receiver, program installation and deletions. Linked from meniu_pagini_web.MODULE (plugin.py does not change).
# Only with VPN programs in the image (SystemInfo["HdsVpn"], like the menu entry): otherwise the module provides
# no route.
#
# Who is allowed: common gate of HdsJsonResource lets the local network pass with ?token= or the browser
# cookie. Status (GET) is seen by anyone who passes the gate: it has no secrets. Any change (POST) requires a
# browser (the one at home, entered freely or with the user's password), not the key
# for scripts. The code from the TV (former "associated" level only with code) was
#   removed; at home nothing is requested. GET /api/vpn status (no name,
#   password or keys) POST /api/vpn-start, /api/vpn-stop, /api/vpn-ip,
#   /api/vpn-stick POST /api/vpn-stick-search how many VPN servers are on the stick and the prompt "Add them
#                                         all?" (page asks with confirm, then /api/vpn-stick adds the counted
#   ones) POST /api/vpn-restart same connection made again (only with VPN started) POST
#   /api/vpn-speed speed test (at most 10 seconds; through VPN when started) POST /api/vpn-dns DNS
#   test (VPN0112A): on which interface DNS requests leave, through the tunnel or bypassing it; when they bypass
#                                         it, the page shows the "Use tunnel DNS" button With servers from multiple
# countries, the page also shows the country choice (value = first server of the country), and the server
# list only those of the chosen country, like on the TV.
#   POST /api/vpn-settings provider=, profile=, mode=all|chosen, oprire_totala=0|1, la_pornire=0|1, iptv=0|1,
#                                         dns_tunel=0|1, fixeaza_gazde=0|1, addresses= (only given keys are
#                                         POST
#   /api/vpn-account (body: name=, password=) /api/vpn-account-delete?confirmed=1
#   POST /api/vpn-import (body: name=, text=, multiple times: files selected on phone, max 60 KB at once)
#   POST /api/vpn-add (body: nume_fisier= and b64= multiple times, files in base64, and .zip, all from
#                         the provider in one request, max MAX_URCARE (plugin.MAX_CORP_VPN); pasted= pasted
#                         text; or type=, server=, name=, password=, psk=, protocol=, method=, grup_oc=,
#                         id_server=, handwritten) -> Add VPN, type recognized by content; response states what
#   is missing POST /api/vpn-secrets (body: id=, name=, password=, psk=) access data of the chosen server
#   (new protocols) POST /api/vpn-certificate?confirmed=1 keep the unknown certificate of server
#   OpenConnect POST /api/vpn-delete?id=..&confirmed=1, /api/vpn-delete-all?confirmed=1,
#   /api/vpn-install?confirmed=1 GET /vpn page
# Page labels and script messages pass through _t() (LABELS, TEXTE_JS); lang is the receiver language.
#
# THREAD: render_GET / render_POST runs on thread enigma2 and only reads small files (importing a file is verified
# on the spot, it is small text); what starts a program runs on the worker thread in Components/HdsVpn.py. The file
# imports nothing from enigma2 on load: PC tests provide their own module.

MAX_TEXT_FISIER = 61440
# all files of a provider at once (tamiciav7, 14.11.2026): how many files the import receives (HdsVpn.MAX_MEMBRI)
MAX_FISIERE = 2000
# bytes of files in a /api/vpn-add request (.zip archive of the provider, dozens of .conf); the body of this path has
# plugin.MAX_CORP_VPN (base64 increases with 4/3, encoding in body a little more); the page reads the limit from status
MAX_URCARE = 6 * 1024 * 1024
MAX_B64 = MAX_URCARE * 4 // 3 + 4 * MAX_FISIERE
CAMPURI_ADAUGA = ("fel", "server", "nume", "parola", "psk", "protocol", "metoda", "grup_oc", "id_server", "port")
CHEI_SETARI = ("program", "program_ora", "program_minute", "furnizor", "profil", "mod", "oprire_totala", "la_pornire", "iptv", "adrese", "iconita_bara", "recomandate", "favorit_curent", "masoara", "pastreaza_tunel", "dns_tunel", "fixeaza_gazde")


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: text is translated at display time with _t()."""
	return text


def _t(text):
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _v(V=None):
	if V is not None:
		return V
	from Components import HdsVpn
	return HdsVpn


def disponibil(V=None):
	"""True when VPN programs are in the image (SystemInfo["HdsVpn"], same decision as the entry in menu.xml; with the given
	module, V.available()). Without them the page does not exist: neither the status nor the installation."""
	if V is not None:
		return bool(V.disponibil())
	try:
		from Components.SystemInfo import SystemInfo
	except Exception as eroare:
		print("[HdsWebControl] vpn: %r" % (eroare,))
		return False
	return bool(SystemInfo.get("HdsVpn"))


def _lista(request, nume):
	valori = (getattr(request, "args", None) or {}).get(nume.encode("ascii")) or []
	rez = []
	for v in valori:
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez.append(str(v))
	return rez


def _arg(request, nume, maxim=200):
	v = _lista(request, nume)
	return v[0][:maxim] if v else ""


def _cuJeton(request):
	return b"token" in (getattr(request, "args", None) or {})


def _sesiunePlugin(request):
	from . import plugin as P
	return P._sesiuneDinCerere(request)


def nivel(request, sesiune_cerere=None):
	""""token" (?token=) or "associated" (any browser that passed the gateway: from home freely or with the user's password). The name
	remains from history; "free" only without a browser."""
	if _cuJeton(request):
		return "jeton"
	_secret, browser = (sesiune_cerere or _sesiunePlugin)(request)
	if browser is not None:
		return "asociat"
	return "liber"


NEASOCIAT = N_("VPN-ul se schimbă numai din pagina VPN, dintr-un browser (nu cu cheia pentru scripturi).")


def stare(V=None, nivel_cerere="asociat"):
	"""Status for the page: what the TV screen shows, with its texts, without secrets."""
	V = _v(V)
	s = V.stare()
	l = s["lucrare"]
	return dict(s, result=True, nivel=nivel_cerere, asociat=nivel_cerere == "asociat",
		text_legatura=V.textLegatura(s),
		culoare={"conectat": "bun", "se_conecteaza": "chihlimbar", "blocat": "rau", "eroare": "rau"}.get(s["legatura"],
			"slab"),
		detalii=V.textDetalii(s),
		furnizori=[[f, V.textFurnizor(f)] for f in s.get("furnizori", V.FURNIZORI)],
		moduri=[[m, V.textMod(m)] for m in s.get("moduri", V.MODURI)],
		feluri_adauga=[list(x) for x in s.get("feluri_adauga") or []],
		campuri_text=[[c, V.textCamp(c)] for c in s.get("campuri") or []],
		text_fel=V.textFel(s["fel"]),
		cum_iei=V.textCumIeiFisierele(s["furnizor"]),
		explicatie_mod=V.textExplicatieMod(s),
		text_cont=V.textCont(s["furnizor"]),
		text_cont_nota=V.textExplicatieCont(s["furnizor"]),
		text_programe=V.textProgrameLipsa(s["fel"]) if s["lipsesc"] else (s.get("text_indisponibil") or (_t(
			V.TEXT_WG_INDISPONIBIL) if s.get("wg_indisponibil") else "")),
		text_viteza=V.textViteza(s.get("viteza")),
		text_dns=V.textDns(s.get("dns")),
		text_dns_tunel=V.textExplicatieDnsTunel(),
		text_fixeaza=V.textExplicatieFixeaza(),
		text_refuzuri="\n".join(V.textRefuzuri(s.get("refuzuri")) + ([V.textSfatRefuzuri()] if s.get("refuzuri") else [])),
		text_lucreaza=V.textLucrare(l["lucreaza"]) if l["lucreaza"] else "", max_urcare=MAX_URCARE)


def _pornit(numar, mesaj):
	if numar is None:
		return {"result": False, "message": _t("Așteaptă să se termine ce ai pornit înainte (pe televizor sau aici).")}
	return {"result": True, "lucrare": numar, "message": mesaj}


def porneste(request, V=None):
	V = _v(V)
	return _pornit(V.pornesteVpn(), V.textLucrare(V.LUCRARE_PORNESTE))


def opreste(request, V=None):
	V = _v(V)
	return _pornit(V.opresteVpn(), V.textLucrare(V.LUCRARE_OPRESTE))


def ip(request, V=None):
	V = _v(V)
	return _pornit(V.pornesteIp(), V.textLucrare(V.LUCRARE_IP))


def reporneste(request, V=None):
	V = _v(V)
	return _pornit(V.pornesteRepornirea(), V.textLucrare(V.LUCRARE_REPORNESTE_ACUM))


def viteza(request, V=None):
	V = _v(V)
	return _pornit(V.pornesteViteza(), V.textLucrare(V.LUCRARE_VITEZA))


def dns(request, V=None):
	V = _v(V)
	return _pornit(V.pornesteDns(), V.textLucrare(V.LUCRARE_DNS))


def stick(request, V=None):
	V = _v(V)
	return _pornit(V.pornesteStick(), V.textLucrare(V.LUCRARE_STICK))


def stickCauta(request, V=None):
	"""How many VPN servers are on the stick (HdsVpn.cautaStick) and the question; adding is done afterwards by /api/vpn-stick."""
	V = _v(V)
	g = V.cautaStick()
	if not g["servere"]:
		return {"result": False, "message": V.textNimicPeStick(g)}
	return {"result": True, "message": "", "servere": g["servere"], "unde": g["unde"],
		"intrebare": V.textIntrebareStick(g)}


def instaleaza(request, V=None):
	V = _v(V)
	if _arg(request, "confirmat") != "1":
		return {"result": False, "message": _t("Confirmă instalarea programelor VPN.")}
	return _pornit(V.pornesteInstalarea(V.stare()["fel"]), V.textLucrare(V.LUCRARE_INSTALEAZA))


def warp(request, V=None):
	V = _v(V)
	if _arg(request, "agree") != "1":
		return {"result": False, "message": _t("Accept Cloudflare's service terms before creating a WARP profile.")}
	from Components import HdsWarp
	return _pornit(V.LUCRARI.porneste(V.LUCRARE_ADAUGA, HdsWarp.prepare, True), V.textLucrare(V.LUCRARE_ADAUGA))


def setari(request, V=None):
	V = _v(V)
	args = getattr(request, "args", None) or {}
	schimbari = {}
	for k in CHEI_SETARI:
		if k.encode("ascii") not in args:
			continue
		v = _arg(request, k, 4096)
		if k in ("program", "oprire_totala", "la_pornire", "iptv", "iconita_bara", "recomandate", "favorit_curent", "masoara", "pastreaza_tunel", "dns_tunel", "fixeaza_gazde"):
			if v not in ("0", "1"):
				return {"result": False, "message": _t("Alege da sau nu.")}
			schimbari[k] = v == "1"
		elif k == "adrese":
			bune, rele = V.adreseDinText(v)
			if rele:
				return {"result": False, "message": _t("Adrese care nu sunt bune: %s") % ", ".join(rele[:5])}
			schimbari[k] = bune
		else:
			schimbari[k] = v
	if not schimbari:
		return {"result": False, "message": _t("Nimic de schimbat.")}
	reusit, mesaj, numar = V.schimba(**schimbari)
	rez = {"result": reusit, "message": mesaj}
	if numar is not None:
		rez["lucrare"] = numar
	return rez


def cont(request, V=None):
	V = _v(V)
	from .descarcare_subtitrari_web import _cheiDinAdresa
	if {"nume", "parola"}.intersection(_cheiDinAdresa(request)):
		return {"result": False, "message": _t("Datele contului se trimit numai în corpul cererii.")}
	nume = _arg(request, "nume", V.MAX_CAMP_CONT + 1)
	parola = _arg(request, "parola", V.MAX_CAMP_CONT + 1)
	reusit, mesaj = V.salveazaCont(nume, parola)
	return {"result": reusit, "message": mesaj}


def contSterge(request, V=None):
	V = _v(V)
	if _arg(request, "confirmat") != "1":
		return {"result": False, "message": _t("Confirmă ștergerea.")}
	reusit, mesaj = V.stergeCont()
	return {"result": reusit, "message": mesaj}


def importa(request, V=None):
	V = _v(V)
	from .descarcare_subtitrari_web import _cheiDinAdresa
	if "text" in _cheiDinAdresa(request):
		return {"result": False, "message": _t("Fișierele se trimit numai în corpul cererii.")}
	nume = _lista(request, "nume")
	texte = _lista(request, "text")
	if not nume or len(nume) != len(texte):
		return {"result": False, "message": _t("Alege întâi fișierele.")}
	if len(nume) > MAX_FISIERE or sum(len(t) for t in texte) > MAX_TEXT_FISIER:
		return {"result": False, "message": _t("Prea multe fișiere odată.")}
	fisiere = []
	for n, t in zip(nume, texte):
		n = n.replace("\\", "/").rsplit("/", 1)[-1][:120]
		if n.lower().endswith(".zip"):
			return {"result": False, "message": _t("Arhiva .zip se despachetează întâi sau se pune pe stick.")}
		fisiere.append((n, t.encode("utf-8")))
	reusit, mesaj, detalii = V.importa(fisiere, V.setari()["furnizor"])
	return {"result": reusit, "message": mesaj, "detalii": detalii}


def adauga(request, V=None):
	"""Add VPN from page: files (base64, and .zip archives), pasted text, or handwritten data."""
	V = _v(V)
	import base64
	import binascii
	from .descarcare_subtitrari_web import _cheiDinAdresa
	if {"b64", "lipit", "nume", "parola", "psk"}.intersection(_cheiDinAdresa(request)):
		return {"result": False, "message": _t("Fișierele se trimit numai în corpul cererii.")}
	nume = _lista(request, "nume_fisier")
	date = _lista(request, "b64")
	if len(nume) != len(date):
		return {"result": False, "message": _t("Alege întâi fișierele.")}
	if len(nume) > MAX_FISIERE or sum(len(x) for x in date) > MAX_B64:
		return {"result": False, "message": _t("Prea multe fișiere odată.")}
	fisiere = []
	for n, b in zip(nume, date):
		n = n.replace("\\", "/").rsplit("/", 1)[-1][:120]
		try:
			fisiere.append((n, base64.b64decode(b.encode("ascii"), validate=True)))
		except (binascii.Error, ValueError, UnicodeError):
			return {"result": False, "message": _t("Fișierul %s nu se poate citi.") % n[:60]}
	lipit = _arg(request, "lipit", MAX_TEXT_FISIER + 1)
	campuri = {}
	for k in CAMPURI_ADAUGA:
		if k.encode("ascii") in (getattr(request, "args", None) or {}):
			campuri["grup" if k == "grup_oc" else k] = _arg(request, k, 300)
	if not fisiere and not lipit.strip() and not campuri.get("fel"):
		return {"result": False, "message": _t("Alege fișierele, lipește textul sau scrie datele.")}
	reusit, mesaj, detalii = V.adaugaVpn(fisiere, lipit, campuri)
	return {"result": reusit, "message": mesaj, "lipsesc": detalii.get("lipsesc") or [],
		"lipsesc_text": [[c, V.textCamp(c)] for c in detalii.get("lipsesc") or []], "ids": detalii.get("ids") or []}


def secrete(request, V=None):
	"""Access data (name, password, common key) of a server of the new protocols; only from body."""
	V = _v(V)
	from .descarcare_subtitrari_web import _cheiDinAdresa
	if {"nume", "parola", "psk"}.intersection(_cheiDinAdresa(request)):
		return {"result": False, "message": _t("Datele contului se trimit numai în corpul cererii.")}
	args = getattr(request, "args", None) or {}
	campuri = dict((k, _arg(request, k, V.MAX_SECRET + 1)) for k in V.CAMPURI if k.encode("ascii") in args)
	if not campuri:
		return {"result": False, "message": _t("Nimic de schimbat.")}
	reusit, mesaj = V.salveazaSecrete(_arg(request, "id", 16), **campuri)
	return {"result": reusit, "message": mesaj}


def certificat(request, V=None):
	V = _v(V)
	if _arg(request, "confirmat") != "1":
		return {"result": False, "message": _t("Confirmă.")}
	reusit, mesaj = V.pastreazaCertificatul()
	return {"result": reusit, "message": mesaj}


def sterge(request, V=None):
	V = _v(V)
	if _arg(request, "confirmat") != "1":
		return {"result": False, "message": _t("Confirmă ștergerea.")}
	reusit, mesaj = V.stergeProfil(_arg(request, "id", 16))
	return {"result": reusit, "message": mesaj}


def stergeToate(request, V=None):
	V = _v(V)
	if _arg(request, "confirmat") != "1":
		return {"result": False, "message": _t("Confirmă ștergerea.")}
	reusit, mesaj = V.stergeGrup(V.setari()["furnizor"])
	return {"result": reusit, "message": mesaj}


def rute(baza, resource, V=None, sesiune_cerere=None, pe_fir=False):
	"""({name: resource under /api}, {name: page resource}); `baza` is HdsJsonResource from plugin.py. Without
	VPN programs in the image: ({}, {})."""
	if not disponibil(V):
		return {}, {}

	def neasociat(request):
		if nivel(request, sesiune_cerere) == "asociat":
			return None
		return {"result": False, "trebuie_cod": True, "message": _t(NEASOCIAT)}

	class StareResource(baza):
		"""GET /api/vpn: read-only."""

		def render_GET(self, request):
			try:
				nivel_cerere = nivel(request, sesiune_cerere)
				if pe_fir:
					return self._citestePeFir(request, nivel_cerere)
				return self._raspunde(request, stare(V, nivel_cerere))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def _citestePeFir(self, request, nivel_cerere):
			from twisted.internet.threads import deferToThread
			from twisted.web.server import NOT_DONE_YET
			plecat = [False]
			def abandonat(eroare):
				plecat[0] = True
			try:
				request.notifyFinish().addErrback(abandonat)
			except Exception:
				pass
			def gata(corp):
				if not plecat[0] and not getattr(request, "finished", False):
					request.write(self._raspunde(request, corp))
					request.finish()
			def cazut(eroare):
				if not plecat[0] and not getattr(request, "finished", False):
					request.write(self._eroare(request, _t("Eroare pe receptor: %s") % eroare.getErrorMessage(), 500))
					request.finish()
			deferToThread(stare, V, nivel_cerere).addCallback(gata).addErrback(cazut)
			return NOT_DONE_YET

	class _Comanda(baza):
		schimbaCeva = True
		lucru = None

		def render_POST(self, request):
			refuz = neasociat(request)
			if refuz is not None:
				return self._raspunde(request, refuz, 403)
			try:
				return self._raspunde(request, type(self).lucru(request, V))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # The browser must use POST. With ?token= the response is a rejection.

	def comanda(functie):
		return type("Comanda", (_Comanda,), {"lucru": staticmethod(functie)})()

	class PaginaResource(resource.Resource):
		"""GET /vpn: VPN page."""
		isLeaf = True

		def render_GET(self, request):
			from .meniu_comun_web import pagina as poarta
			return poarta(request, pagina_text)

	api = {
		b"vpn": StareResource(),
		b"vpn-start": comanda(porneste),
		b"vpn-stop": comanda(opreste),
		b"vpn-ip": comanda(ip),
		b"vpn-restart": comanda(reporneste),
		b"vpn-speed": comanda(viteza),
		b"vpn-dns": comanda(dns),
		b"vpn-stick": comanda(stick),
		b"vpn-stick-search": comanda(stickCauta),
		b"vpn-settings": comanda(setari),
		b"vpn-account": comanda(cont),
		b"vpn-account-delete": comanda(contSterge),
		b"vpn-import": comanda(importa),
		b"vpn-add": comanda(adauga),
		b"vpn-secrets": comanda(secrete),
		b"vpn-certificate": comanda(certificat),
		b"vpn-delete": comanda(sterge),
		b"vpn-delete-all": comanda(stergeToate),
		b"vpn-install": comanda(instaleaza),
		b"vpn-warp": comanda(warp),
	}
	return api, {b"vpn": PaginaResource()}


def _limba():
	try:
		from Components.Language import language
		cod = (language.getLanguage() or "").split("_")[0].lower()
	except Exception:
		cod = ""
	return cod if (2 <= len(cod) <= 3 and cod.isalpha()) else "ro"


def _json(obiect):
	import json
	return json.dumps(obiect, ensure_ascii=False).replace("</", "<\\/")


ETICHETE = {
	"PASTREAZA_TUNEL": N_("Keep the WireGuard tunnel (compatible endpoints only)"),
	"MASOARA": N_("Refresh server ping and load"),
	"FAVORIT": N_("Save this server as a favourite"),
	"RECOMANDATE": N_("Prefer favourite and measured servers"),
	"TITLU": N_("VPN"),
	"INCARCARE": N_("Se citește starea..."),
	"STARE": N_("Starea"),
	"PORNESTE": N_("Pornește"),
	"VERIFICA_IP": N_("Verifică adresa văzută pe internet"),
	"REPORNESTE": N_("Repornește VPN-ul"),
	"VITEZA": N_("Testează viteza"),
	"DNS_TEST": N_("Test DNS"),
	"DNS_TUNEL": N_("Folosește DNS-ul tunelului"),
	"FIXEAZA": N_("Fixează adresele site-urilor alese"),
	"ETICHETA_TARA": N_("Țara"),
	"PROGRAME": N_("Programele VPN"),
	"INSTALEAZA": N_("Instalează programele VPN"),
	"FURNIZOR": N_("Furnizorul și serverul"),
	"ETICHETA_FURNIZOR": N_("Furnizorul"),
	"ETICHETA_SERVER": N_("Serverul"),
	"FARA_FISIERE": N_("Alege furnizorul fără fișiere: scrii contul și alegi țara"),
	"STERGE_SERVER": N_("Șterge serverul ales"),
	"STERGE_TOATE": N_("Șterge toate serverele acestui furnizor"),
	"ADAUGA": N_("Adaugă VPN"),
	"ADAUGA_NOTA": N_("Un fișier de la furnizor (.ovpn, .conf, .sswan, .mobileconfig, .zip, cu certificatele alături), "
		"un text lipit (ss://, adresa https:// a serverului, fișierul WireGuard) sau datele scrise de mână. Felul se "
		"recunoaște singur; apoi se cere numai ce lipsește."),
	# 0.7.6 (tamiciav7, TODO 13.11 20:39): user is looking for where a token is written; file WireGuard has the key in it
	"CONF_FARA_CONT": N_("Fișierul WireGuard (.conf) are totul înăuntru: nu cere cont, nume, parolă sau token."),
	"ALEGE_FISIERE": N_("Fișierele"),
	"LIPESTE": N_("Sau lipește aici textul"),
	"MANA": N_("Sau scrie datele de mână"),
	"FEL": N_("Felul VPN-ului"),
	"NICIUNUL": N_("(fără)"),
	"SERVER_NOU": N_("Serverul"),
	"PROTOCOL": N_("Felul serverului"),
	"METODA": N_("Metoda (cifrul)"),
	"PSK": N_("Cheia comună (PSK)"),
	"GRUP_OC": N_("Grupul (dacă serverul îl cere)"),
	"ADAUGA_BUTON": N_("Adaugă"),
	"DATE_ACCES": N_("Datele de acces"),
	"DATE_NOTA": N_("Datele salvate se văd și aici, și pe televizor."),
	"CERTIFICAT": N_("Certificatul serverului"),
	"CERTIFICAT_NOTA": N_("Serverul are un certificat pe care receptorul nu îl cunoaște. Ai încredere în el numai dacă "
		"serverul e al tău sau al firmei tale."),
	"CERTIFICAT_DA": N_("Am încredere"),
	"STICK": N_("Importă fișierele de pe stick"),
	"STICK_NOTA": N_("De pe stick, toate deodată: fișierele .conf sau .ovpn ori arhiva .zip a furnizorului, din "
		"rădăcina stickului, din dosarul lor sau din dosarul hdsatelit/vpn."),
	"CONT": N_("Numele și parola contului"),
	"CONFIGURARE": N_("Configurarea serverului"),
	"NUME": N_("Numele"),
	"PAROLA": N_("Parola"),
	"SALVEAZA": N_("Salvează"),
	"STERGE_CONT": N_("Șterge numele și parola"),
	"CONT_NOTA": N_("Sunt cele ale contului la furnizor (la HMA, cele ale contului HMA). Datele se văd și după salvare, aici și pe televizor."),
	"TRAFIC": N_("Ce trece prin VPN"),
	"IPTV": N_("Sursele IPTV din liste"),
	"ADRESE": N_("Alte adrese (nume de site-uri sau adrese IP, câte una pe rând)"),
	"SALVEAZA_ADRESE": N_("Salvează adresele"),
	"OPTIUNI": N_("Opțiuni"),
	"OPRIRE_TOTALA": N_("Oprire totală la căderea VPN-ului"),
	"OPRIRE_NOTA": N_("Dacă VPN-ul cade, receptorul nu mai iese în internet până revine. Rețeaua din casă merge."),
	"LA_PORNIRE": N_("Pornește odată cu receptorul"),
	"PROGRAM": N_("Program zilnic VPN"),
	"PROGRAM_ORA": N_("Pornește VPN la ora"),
	"PROGRAM_MINUTE": N_("Oprește după (minute)"),
	"ICONITA_BARA": N_("Iconița VPN în bara canalului"),
	"ICONITA_NOTA": N_("Verde când VPN-ul este conectat, roșu când nu este conectat. Oprită din fabrică."),
	"WARP": N_("Create a Cloudflare WARP profile"),
	"WARP_TERMS": N_("I accept Cloudflare's service terms"),
	"WARP_BRAND": N_("Cloudflare"),
	"LA_PORNIRE_NOTA": N_("VPN-ul pornește singur după fiecare pornire a receptorului, dacă era pornit."),
}

NOTA_TV = N_("Aceleași lucruri sunt pe televizor, în %s.")

TEXTE_JS = {
	"neasteptat": N_("Receptorul a răspuns neașteptat (HTTP %s)."),
	"necitit": N_("Receptorul nu a putut citi starea."),
	"nuRaspunde": N_("Receptorul nu răspunde."),
	"seTrimite": N_("Se trimite..."),
	"niciunServer": N_("niciunul (importă întâi fișierele)"),
	"alegeFisiere": N_("Alege întâi fișierele."),
	"zip": N_("Arhiva .zip se despachetează întâi sau se pune pe stick."),
	"prea": N_("Fișierul %s este prea mare."),
	"nimicDeAdaugat": N_("Alege fișierele, lipește textul sau scrie datele."),
	"stick": N_("Pune-l pe stick în dosarul hdsatelit/vpn."),
	"preaMulte": N_("Prea multe fișiere odată."),
	"mai": N_("Mai scrie: %s."),
	"intrebareCertificat": N_("Ai încredere în certificatul serverului? Alege Da numai dacă serverul e al tău sau al "
		"firmei tale."),
	"scrieNumele": N_("Scrie întâi numele și parola contului."),
	"intrebareInstaleaza": N_("Instalezi programele VPN din feedul de extensii HD Satelit? Durează câteva minute."),
	"intrebareSterge": N_("Ștergi serverul %s?"),
	"intrebareStergeToate": N_("Ștergi toate serverele acestui furnizor (%s)?"),
	"intrebareStergeCont": N_("Ștergi numele și parola de pe receptor?"),
	"salvate": N_("salvate"),
	"lipsesc": N_("lipsesc"),
	"scrieAlta": N_("Scrie alta ca s-o schimbi"),
	"numaiStarea": N_("Cu cheia pentru scripturi pagina arată numai starea."),
	"porneste": N_("Pornește"),
	"opreste": N_("Oprește"),
}


def pagina_text(stil, config_pagina):
	import html
	from . import meniu_comun_web as MC
	text = _traducePagina(PAGINA)
	for cheie, eticheta in ETICHETE.items():
		text = text.replace("__T_%s__" % cheie, html.escape(_t(eticheta), quote=True))
	nota = html.escape(_t(NOTA_TV), quote=False)
	nota = nota.replace("%s", MC.drumHtml("hds_vpn"), 1) if "%s" in nota else nota
	text = text.replace("__LIMBA__", _limba()).replace("__NOTA_TV__", nota).replace("__TEXTE_JS__",
		_json(dict((k, _t(v)) for k, v in TEXTE_JS.items()))).replace("__NICIUNUL__", _json(_t(ETICHETE["NICIUNUL"])))
	return MC.sablon(text, stil, config_pagina)


PAGINA = """<!DOCTYPE html>
<html lang="__LIMBA__">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="same-origin">
<title>__T_TITLU__</title>
<style>__STIL_COMUN__
__STIL_PAGINI__
  .stare-mare{font-size:1.6rem;font-weight:600;margin:2px 0 8px;}
  .stare-mare.bun{color:#7ddc8a;} .stare-mare.chihlimbar{color:#f5b83d;} .stare-mare.rau{color:#ff8a7a;} .stare-mare.slab{color:var(--text-slab);}
  .detalii p{margin:0 0 4px;line-height:1.45;}
  .rand > *{min-width:0;}
  .rand select, .rand input[type=text], .rand input[type=file]{width:100%;box-sizing:border-box;}
  .rand input[type=file]{max-width:100%;overflow:hidden;}
  textarea{width:100%;box-sizing:border-box;min-height:88px;}
  .bifa{display:flex;gap:10px;align-items:center;padding:8px 0;}
  #cod{width:9em;font:1.1rem ui-monospace,Consolas,monospace;letter-spacing:.1em;}
</style>
</head>
<body>
<main>
<h1>__T_TITLU__</h1>
<p class="mesaj" id="incarcare">__T_INCARCARE__</p>
<div id="continut" class="ascuns">
  <pre id="pwvDateSalvate" style="white-space:pre-wrap;overflow-wrap:anywhere"></pre>
<section class="card">
    <h2>__T_STARE__</h2>
    <p class="stare-mare slab" id="stareMare">-</p>
    <div class="detalii" id="detalii"></div>
    <div class="butoane">
      <button type="button" class="principal" id="comuta">__T_PORNESTE__</button>
      <button type="button" id="verificaIp">__T_VERIFICA_IP__</button>
      <button type="button" class="ascuns" id="reporneste">__T_REPORNESTE__</button>
      <button type="button" id="viteza">__T_VITEZA__</button>
      <button type="button" id="testDns">__T_DNS_TEST__</button>
    </div>
    <p class="nota" id="rezViteza"></p>
    <p class="nota" id="rezDns"></p>
    <p class="nota" id="rezRefuzuri" style="white-space:pre-line"></p>
    <div class="butoane ascuns" id="dnsPropune"><button type="button" class="principal" id="dnsTunelDa">__T_DNS_TUNEL__</button></div>
    <p class="mesaj" id="mesaj"></p>
  </section>
  <section class="card ascuns" id="cardPrograme">
    <h2>__T_PROGRAME__</h2>
    <p class="nota" id="textPrograme"></p>
    <div class="butoane"><button type="button" class="principal" id="instaleaza">__T_INSTALEAZA__</button></div>
  </section>
  <section class="card">
    <h2>__T_FURNIZOR__</h2>
    <div class="rand"><label for="furnizor">__T_ETICHETA_FURNIZOR__</label><select id="furnizor"></select></div>
    <div class="rand ascuns" id="randTara"><label for="tara">__T_ETICHETA_TARA__</label><select id="tara"></select></div>
    <div class="rand"><label for="server">__T_ETICHETA_SERVER__</label><select id="server"></select></div>
	<label class="bifa"><input type="checkbox" id="favoritCurent">__T_FAVORIT__</label>
	<label class="bifa"><input type="checkbox" id="recomandate">__T_RECOMANDATE__</label>
	<label class="bifa"><input type="checkbox" id="pastreazaTunel">__T_PASTREAZA_TUNEL__</label>
	<button type="button" id="masoara">__T_MASOARA__</button>
    <p class="nota" id="cumIei"></p>
    <p><a href="/vpn-provider">__T_FARA_FISIERE__</a> · <a href="/vpn-nord">NordVPN recommended servers</a></p>
    <p id="warpRand"><label><input type="checkbox" id="warpTerms"> __T_WARP_TERMS__</label>
      <a href="https://www.cloudflare.com/application/terms" target="_blank" rel="noopener">__T_WARP_BRAND__</a></p>
    <button type="button" id="warp">__T_WARP__</button>
    <div class="butoane">
      <button type="button" id="stergeServer">__T_STERGE_SERVER__</button>
      <button type="button" class="rosu" id="stergeToate">__T_STERGE_TOATE__</button>
    </div>
  </section>
  <section class="card">
    <h2>__T_ADAUGA__</h2>
    <p class="nota">__T_ADAUGA_NOTA__ __T_CONF_FARA_CONT__</p>
    <div class="rand"><label for="fisiere">__T_ALEGE_FISIERE__</label><input type="file" id="fisiere" multiple accept=".ovpn,.conf,.sswan,.mobileconfig,.json,.txt,.zip,.crt,.cer,.der,.key,.pem"></div>
    <p class="nota"><label for="lipit">__T_LIPESTE__</label></p>
    <textarea id="lipit" spellcheck="false" autocapitalize="off" autocomplete="off"></textarea>
    <details id="mana">
      <summary>__T_MANA__</summary>
      <div class="rand"><label for="felNou">__T_FEL__</label><select id="felNou"></select></div>
      <div class="rand"><label for="serverNou">__T_SERVER_NOU__</label><input type="text" id="serverNou" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="250"></div>
      <div class="rand camp-oc"><label for="protocolNou">__T_PROTOCOL__</label><select id="protocolNou"><option value="anyconnect">Cisco AnyConnect, ocserv</option><option value="gp">GlobalProtect (Palo Alto)</option><option value="pulse">Pulse Secure (Ivanti)</option><option value="nc">Juniper Network Connect</option><option value="fortinet">Fortinet</option><option value="f5">F5 BIG-IP</option><option value="array">Array Networks</option></select></div>
      <div class="rand camp-oc"><label for="grupNou">__T_GRUP_OC__</label><input type="text" id="grupNou" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="100"></div>
      <div class="rand camp-ss"><label for="metodaNoua">__T_METODA__</label><select id="metodaNoua"><option value="chacha20-ietf-poly1305"></option><option value="aes-256-gcm"></option><option value="aes-128-gcm"></option><option value="aes-192-gcm"></option><option value="xchacha20-ietf-poly1305"></option></select></div>
      <div class="rand camp-psk"><label for="pskNou">__T_PSK__</label><input type="text" id="pskNou" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="256"></div>
      <div class="rand camp-nume"><label for="numeNou">__T_NUME__</label><input type="text" id="numeNou" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="128"></div>
      <div class="rand camp-parola"><label for="parolaNoua">__T_PAROLA__</label><input type="text" id="parolaNoua" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="256"></div>
    </details>
    <div class="butoane">
      <button type="button" class="principal" id="adauga">__T_ADAUGA_BUTON__</button>
      <button type="button" id="stick">__T_STICK__</button>
    </div>
    <p class="nota">__T_STICK_NOTA__</p>
  </section>
  <section class="card ascuns" id="cardDate">
    <h2>__T_DATE_ACCES__ <span class="nota" id="dateStare"></span></h2>
    <div id="campuriDate"></div>
    <div class="butoane"><button type="button" class="principal" id="salveazaDate">__T_SALVEAZA__</button></div>
    <p class="nota">__T_DATE_NOTA__</p>
  </section>
  <section class="card ascuns" id="cardCertificat">
    <h2>__T_CERTIFICAT__</h2>
    <p class="nota">__T_CERTIFICAT_NOTA__</p>
    <p class="nota" id="pin"></p>
    <div class="butoane"><button type="button" class="principal" id="certificatDa">__T_CERTIFICAT_DA__</button></div>
  </section>
  <section class="card" id="cardCont">
    <h2><span id="titluCont">__T_CONT__</span> <span class="nota" id="contStare"></span></h2>
    <div class="rand"><label for="nume">__T_NUME__</label><input type="text" id="nume" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="128"></div>
    <div class="rand"><label for="parola">__T_PAROLA__</label><input type="text" id="parola" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="128"></div>
    <div class="butoane">
      <button type="button" class="principal" id="salveazaCont">__T_SALVEAZA__</button>
      <button type="button" id="stergeCont">__T_STERGE_CONT__</button>
    </div>
    <p class="nota" id="contNota">__T_CONT_NOTA__</p>
  </section>
  <section class="card">
    <h2>__T_TRAFIC__</h2>
    <div id="moduri"></div>
    <p class="nota" id="explicatieMod"></p>
    <div id="ales">
      <label class="bifa"><input type="checkbox" id="iptv"> __T_IPTV__</label>
      <p class="nota"><label for="adrese">__T_ADRESE__</label></p>
      <textarea id="adrese" spellcheck="false" autocapitalize="off" placeholder="exemplu.ro"></textarea>
      <div class="butoane"><button type="button" id="salveazaAdrese">__T_SALVEAZA_ADRESE__</button></div>
      <label class="bifa"><input type="checkbox" id="fixeazaGazde"> __T_FIXEAZA__</label>
      <p class="nota" id="fixeazaNota"></p>
    </div>
  </section>
  <section class="card">
    <h2>__T_OPTIUNI__</h2>
    <div id="randOprire">
    <label class="bifa"><input type="checkbox" id="oprireTotala"> __T_OPRIRE_TOTALA__</label>
    <p class="nota">__T_OPRIRE_NOTA__</p>
    </div>
    <div id="randDnsTunel">
    <label class="bifa"><input type="checkbox" id="dnsTunel"> __T_DNS_TUNEL__</label>
    <p class="nota" id="dnsTunelNota"></p>
    </div>
    <label class="bifa"><input type="checkbox" id="iconitaBara"> __T_ICONITA_BARA__</label>
    <p class="nota">__T_ICONITA_NOTA__</p>
    <label class="bifa"><input type="checkbox" id="laPornire"> __T_LA_PORNIRE__</label>
    <label class="bifa"><input type="checkbox" id="programVpn"> __T_PROGRAM__</label>
    <label for="programOra">__T_PROGRAM_ORA__</label><input id="programOra" type="time" value="03:00">
    <label for="programMinute">__T_PROGRAM_MINUTE__</label><input id="programMinute" type="number" min="1" max="1440" value="60">
    <p class="nota">__T_LA_PORNIRE_NOTA__</p>
  </section>
  <p class="nota">__NOTA_TV__</p>
</div>
</main>
<script>__SCRIPT_COMUN__
var TXT = __TEXTE_JS__;
var D = null, ASTEPT = null, VAZUTA = null, ADRESE_ATINSE = false;
function pune(id, text){ $(id).textContent = text || ""; }
function optiuni(sel, lista, ales){
  if(document.activeElement === sel){ return; }
  var vechi = Array.prototype.map.call(sel.options, function(o){ return o.value + "|" + o.textContent; }).join("\\n");
  var nou = lista.map(function(x){ return x[0] + "|" + x[1]; }).join("\\n");
  if(vechi !== nou){
    sel.textContent = "";
    lista.forEach(function(x){ var o = document.createElement("option"); o.value = x[0]; o.textContent = x[1]; sel.appendChild(o); });
  }
  sel.value = ales;
}
function arata(d){
  document.getElementById("pwvDateSalvate").textContent = Object.keys(d.date_acces || {}).map(function(k){return k + ": " + d.date_acces[k];}).join("\\n") + "\\n" + (d.configurare_text || "");
  D = d;
  $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
  var m = $("stareMare"); m.textContent = d.text_legatura; m.className = "stare-mare " + d.culoare;
  var det = $("detalii"); det.textContent = "";
  (d.detalii || []).forEach(function(x){ var p = document.createElement("p"); p.textContent = x; det.appendChild(p); });
  if(d.nivel === "jeton"){ var n = document.createElement("p"); n.className = "nota"; n.textContent = TXT.numaiStarea; det.appendChild(n); }
  var pornit = d.pornit || ["conectat", "se_conecteaza", "blocat"].indexOf(d.legatura) !== -1;
  $("comuta").textContent = pornit ? TXT.opreste : TXT.porneste;
  $("comuta").classList.toggle("rosu", pornit); $("comuta").classList.toggle("principal", !pornit);
  $("cardPrograme").classList.toggle("ascuns", !d.lipsesc && !d.indisponibil && !d.wg_indisponibil); pune("textPrograme", d.text_programe);
  $("instaleaza").classList.toggle("ascuns", !d.lipsesc);
  optiuni($("furnizor"), d.furnizori, d.furnizor);
  var tari = d.tari || [], multe = tari.length > 1;
  var codTara = d.profil ? (d.profil.tara || "") : (tari.length ? tari[0].cod : "");
  $("randTara").classList.toggle("ascuns", !multe);
  if(multe){
    var taraAleasa = tari.filter(function(t){ return t.cod === codTara; })[0];
    optiuni($("tara"), tari.map(function(t){ return [t.primul, t.nume + " (" + t.nr + ")"]; }), taraAleasa ? taraAleasa.primul : "");
  }
  $("reporneste").classList.toggle("ascuns", !d.pornit);
  pune("rezViteza", d.text_viteza);
  // testul DNS: rezultatul si, cand DNS-ul ocoleste tunelul cu VPN-ul pornit, butonul care il trece prin tunel
  pune("rezDns", d.text_dns); $("dnsPropune").classList.toggle("ascuns", !d.dns_propune);
  // AS344: canalele refuzate de sursa si pe ce drum au fost incercate (prin VPN cu tara iesirii, sau direct)
  pune("rezRefuzuri", d.text_refuzuri);
  $("dnsTunel").checked = !!d.dns_tunel; pune("dnsTunelNota", d.text_dns_tunel);
  $("fixeazaGazde").checked = !!d.fixeaza_gazde; pune("fixeazaNota", d.text_fixeaza);
  var servere = (d.profiluri || []).filter(function(p){ return !multe || (p.tara || "") === codTara; }).map(function(p){ return [p.id, p.eticheta || p.titlu]; });
  $("favoritCurent").checked = !!d.favorit_curent; $("favoritCurent").disabled = !d.profil;
  $("recomandate").checked = !!d.recomandate;
  $("pastreazaTunel").checked = !!d.pastreaza_tunel;
  if(!servere.length){ servere = [["", TXT.niciunServer]]; } else if(!d.profil){ servere.unshift(["", "-"]); }
  optiuni($("server"), servere, d.profil ? d.profil.id : "");
  $("stergeServer").disabled = !d.profil; $("stergeToate").disabled = !d.nr_profiluri;
  pune("cumIei", d.cum_iei);
  $("cardCont").classList.toggle("ascuns", d.fel !== "openvpn");
  pune("contStare", "(" + (d.cont ? TXT.salvate : TXT.lipsesc) + ")"); pune("titluCont", d.text_cont); pune("contNota", d.text_cont_nota); $("stergeCont").disabled = !d.cont;
  // parola salvata nu vine niciodata in pagina: campul ramane gol, cu indemnul de schimbare cand contul e salvat
  $("parola").placeholder = d.cont ? TXT.scrieAlta : "";
  var mod = $("moduri");
  var cheieModuri = d.moduri.map(function(x){ return x[0]; }).join(",");
  if(mod.getAttribute("data-moduri") !== cheieModuri){ mod.textContent = ""; mod.setAttribute("data-moduri", cheieModuri); }
  if(!mod.children.length){
    d.moduri.forEach(function(x){
      var l = document.createElement("label"); l.className = "bifa";
      var r = document.createElement("input"); r.type = "radio"; r.name = "mod"; r.value = x[0];
      r.addEventListener("change", function(){ trimite("/api/vpn-settings", {mod: x[0]}); });
      l.appendChild(r); l.appendChild(document.createTextNode(" " + x[1])); mod.appendChild(l);
    });
  }
  Array.prototype.forEach.call(document.querySelectorAll("input[name=mod]"), function(r){ r.checked = r.value === d.mod; });
  $("ales").classList.toggle("ascuns", d.mod !== "ales");
  $("iptv").checked = !!d.iptv;
  if(!ADRESE_ATINSE && document.activeElement !== $("adrese")){ $("adrese").value = (d.adrese || []).join("\\n"); }
  $("iconitaBara").checked = !!d.iconita_bara;
  $("oprireTotala").checked = !!d.oprire_totala; $("laPornire").checked = !!d.la_pornire;
  $("programVpn").checked = !!d.program; $("programOra").value = d.program_ora || "03:00"; $("programMinute").value = d.program_minute || 60;
  // in modul navigator oprirea totala e mereu (navigatorul n-are alta iesire decat tunelul)
  $("randOprire").classList.toggle("ascuns", d.mod === "navigator");
  // in modul navigator DNS-ul navigatorului e mereu al tunelului: alegerea n-ar schimba nimic
  $("randDnsTunel").classList.toggle("ascuns", d.mod === "navigator");
  pune("explicatieMod", d.explicatie_mod);
  // datele de acces ale protocoalelor noi (OpenVPN are cardul lui de cont)
  var cuDate = d.fel !== "openvpn" && d.fel !== "wireguard" && !!d.profil && (d.campuri_text || []).length > 0;
  $("cardDate").classList.toggle("ascuns", !cuDate);
  if(cuDate){
    pune("dateStare", "(" + ((d.campuri_lipsa || []).length ? TXT.lipsesc : TXT.salvate) + ")");
    var cd = $("campuriDate"), cheie = d.profil.id + ":" + d.campuri_text.map(function(x){ return x[0]; }).join(",");
    if(cd.getAttribute("data-cheie") !== cheie){
      cd.textContent = ""; cd.setAttribute("data-cheie", cheie);
      d.campuri_text.forEach(function(x){
        var r = document.createElement("div"); r.className = "rand";
        var l = document.createElement("label"); l.textContent = x[1]; l.htmlFor = "date_" + x[0];
        var i = document.createElement("input"); i.type = "text"; i.id = "date_" + x[0]; i.setAttribute("data-camp", x[0]);
        i.autocomplete = "off"; i.spellcheck = false; i.setAttribute("autocapitalize", "off"); i.maxLength = 256;
        r.appendChild(l); r.appendChild(i); cd.appendChild(r);
      });
    }
    Array.prototype.forEach.call(cd.querySelectorAll("input"), function(i){ i.placeholder = (d.campuri_lipsa || []).indexOf(i.getAttribute("data-camp")) === -1 ? TXT.scrieAlta : ""; });
  }
  $("cardCertificat").classList.toggle("ascuns", !d.pin_propus); pune("pin", d.pin_propus || "");
  var feluri = [["", ETICHETA_NICIUNUL]].concat(d.feluri_adauga || []);
  optiuni($("felNou"), feluri, $("felNou").value || "");
  arataCampuriNoi();
  var schimba = !!d.asociat;
  Array.prototype.forEach.call(document.querySelectorAll("#continut button, #continut select, #continut input, #continut textarea"), function(e){
    if(!schimba){ e.disabled = true; }
  });
  var l = d.lucrare || {};
  if(l.lucreaza){ mesaj(d.text_lucreaza); }
  var areWarp = (d.furnizori || []).some(function(x){ return x[0] === "warp"; });
  $("warp").style.display = $("warpRand").style.display = areWarp ? "" : "none";
  $("warp").disabled = !schimba || !!l.lucreaza || !$("warpTerms").checked;
  if(l.ultima && l.ultima.id !== VAZUTA){
    var noua = VAZUTA !== null || ASTEPT !== null;
    VAZUTA = l.ultima.id;
    if(noua && (ASTEPT === null || l.ultima.id >= ASTEPT)){ mesaj(l.ultima.mesaj, !l.ultima.reusit); ASTEPT = null; }
  }
}
function citeste(){
  return cerere("/api/vpn").then(function(d){
    if(d && d.result){ arata(d); } else { mesaj((d && d.message) || TXT.necitit, true); }
  }).catch(function(){ mesaj(TXT.nuRaspunde, true); });
}
function trimite(cale, campuri){
  var q = new URLSearchParams(); Object.keys(campuri || {}).forEach(function(k){ q.append(k, campuri[k]); });
  mesaj(TXT.seTrimite);
  return cerere(cale, "POST", q).then(function(r){
    mesaj(r.message, !r.result);
    if(r.lucrare){ ASTEPT = r.lucrare; }
    return citeste().then(function(){ return r; });
  }).catch(function(){ mesaj(TXT.nuRaspunde, true); });
}
$("comuta").addEventListener("click", function(){
  if(!D){ return; }
  var pornit = D.pornit || ["conectat", "se_conecteaza", "blocat"].indexOf(D.legatura) !== -1;
  trimite(pornit ? "/api/vpn-stop" : "/api/vpn-start", {});
});
$("verificaIp").addEventListener("click", function(){ trimite("/api/vpn-ip", {}); });
$("reporneste").addEventListener("click", function(){ trimite("/api/vpn-restart", {}); });
$("viteza").addEventListener("click", function(){ trimite("/api/vpn-speed", {}); });
$("testDns").addEventListener("click", function(){ trimite("/api/vpn-dns", {}); });
$("dnsTunelDa").addEventListener("click", function(){ trimite("/api/vpn-settings", {dns_tunel: "1"}); });
$("dnsTunel").addEventListener("change", function(){ trimite("/api/vpn-settings", {dns_tunel: this.checked ? "1" : "0"}); });
$("fixeazaGazde").addEventListener("change", function(){ trimite("/api/vpn-settings", {fixeaza_gazde: this.checked ? "1" : "0"}); });
$("tara").addEventListener("change", function(){ if(this.value){ trimite("/api/vpn-settings", {profil: this.value}); } });
$("instaleaza").addEventListener("click", function(){ if(confirm(TXT.intrebareInstaleaza)){ trimite("/api/vpn-install", {confirmat: "1"}); } });
$("furnizor").addEventListener("change", function(){ trimite("/api/vpn-settings", {furnizor: this.value}); });
$("warpTerms").addEventListener("change", function(){
  $("warp").disabled = !this.checked || !D || !D.asociat || !!(D.lucrare && D.lucrare.lucreaza);
});
$("warp").addEventListener("click", function(){
  if($("warpTerms").checked){ trimite("/api/vpn-warp", {agree: "1"}); }
});
$("server").addEventListener("change", function(){ if(this.value){ trimite("/api/vpn-settings", {profil: this.value}); } });
$("stergeServer").addEventListener("click", function(){
  if(D && D.profil && confirm(TXT.intrebareSterge.replace("%s", D.profil.titlu))){ trimite("/api/vpn-delete", {id: D.profil.id, confirmat: "1"}); }
});
$("stergeToate").addEventListener("click", function(){
  if(D && confirm(TXT.intrebareStergeToate.replace("%s", String(D.nr_profiluri)))){ trimite("/api/vpn-delete-all", {confirmat: "1"}); }
});
// toate fisierele de pe stick deodata: intai cate sunt, o singura intrebare cand sunt mai multe, apoi adaugarea
$("stick").addEventListener("click", function(){
  mesaj(TXT.seTrimite);
  cerere("/api/vpn-stick-search", "POST", new URLSearchParams()).then(function(r){
    if(!r || !r.result){ mesaj((r && r.message) || TXT.necitit, true); return; }
    if(r.servere > 1 && !confirm(r.intrebare)){ mesaj(""); return; }
    return trimite("/api/vpn-stick", {});
  }).catch(function(){ mesaj(TXT.nuRaspunde, true); });
});
var ETICHETA_NICIUNUL = __NICIUNUL__;
function arataCampuriNoi(){
  var f = $("felNou").value;
  function vede(cls, da){ Array.prototype.forEach.call(document.querySelectorAll("." + cls), function(e){ e.classList.toggle("ascuns", !da); }); }
  vede("camp-oc", f === "openconnect"); vede("camp-ss", f === "shadowsocks"); vede("camp-psk", f === "l2tp" || f === "ikev2");
  vede("camp-nume", f !== "shadowsocks" && f !== ""); vede("camp-parola", f !== "");
}
$("felNou").addEventListener("change", arataCampuriNoi);
// metodele Shadowsocks: numele lor tehnice, aceleasi in toate limbile
Array.prototype.forEach.call($("metodaNoua").options, function(o){ o.textContent = o.value; });
function citesteB64(f){
  return new Promise(function(da, nu){ var r = new FileReader(); r.onload = function(){ var s = String(r.result); da([f.name, s.slice(s.indexOf(",") + 1)]); }; r.onerror = nu; r.readAsDataURL(f); });
}
$("adauga").addEventListener("click", function(){
  var alese = Array.prototype.slice.call($("fisiere").files || []);
  // toate fisierele furnizorului (si arhiva lui .zip) intr-o cerere, pana la limita data de receptor in stare
  var maxim = (D && D.max_urcare) || 40000;
  var mare = alese.filter(function(f){ return f.size > maxim; })[0];
  if(mare){ mesaj(TXT.prea.replace("%s", mare.name) + " " + TXT.stick, true); return; }
  if(alese.reduce(function(s, f){ return s + f.size; }, 0) > maxim){ mesaj(TXT.preaMulte + " " + TXT.stick, true); return; }
  var lipit = $("lipit").value, f = $("felNou").value;
  if(!alese.length && !lipit.trim() && !f){ mesaj(TXT.nimicDeAdaugat, true); return; }
  mesaj(TXT.seTrimite);
  Promise.all(alese.map(citesteB64)).then(function(lista){
    var q = new URLSearchParams();
    lista.forEach(function(x){ q.append("nume_fisier", x[0]); q.append("b64", x[1]); });
    if(lipit.trim()){ q.append("lipit", lipit); }
    // datele scrise de mana merg si cu fisiere alaturi (certificatul CA al furnizorului la IKEv2)
    if(f && !lipit.trim()){
      q.append("fel", f); q.append("server", $("serverNou").value.trim());
      if(f === "openconnect"){ q.append("protocol", $("protocolNou").value); if($("grupNou").value.trim()){ q.append("grup_oc", $("grupNou").value.trim()); } }
      if(f === "shadowsocks"){ q.append("metoda", $("metodaNoua").value); }
      if($("pskNou").value && (f === "l2tp" || f === "ikev2")){ q.append("psk", $("pskNou").value); }
      if($("numeNou").value.trim() && f !== "shadowsocks"){ q.append("nume", $("numeNou").value.trim()); }
      if($("parolaNoua").value){ q.append("parola", $("parolaNoua").value); }
    }
    return cerere("/api/vpn-add", "POST", q).then(function(r){
      mesaj(r.message, !r.result);
      if(r.result){
        $("fisiere").value = ""; $("lipit").value = ""; ["serverNou", "grupNou", "pskNou", "numeNou", "parolaNoua"].forEach(function(id){ $(id).value = ""; });
        $("felNou").value = ""; arataCampuriNoi();
      }
      return citeste().then(function(){ if(r.result && (r.lipsesc || []).length){ var i = document.querySelector("#campuriDate input"); if(i){ i.focus(); } } });
    });
  }).catch(function(){ mesaj(TXT.nuRaspunde, true); });
});
$("salveazaDate").addEventListener("click", function(){
  if(!D || !D.profil){ return; }
  var c = {id: D.profil.id}, ceva = false;
  Array.prototype.forEach.call(document.querySelectorAll("#campuriDate input"), function(i){ if(i.value){ c[i.getAttribute("data-camp")] = i.getAttribute("data-camp") === "nume" ? i.value.trim() : i.value; ceva = true; } });
  if(!ceva){ mesaj(TXT.scrieNumele, true); return; }
  trimite("/api/vpn-secrets", c).then(function(r){ if(r && r.result){ Array.prototype.forEach.call(document.querySelectorAll("#campuriDate input"), function(i){ i.value = ""; }); } });
});
$("certificatDa").addEventListener("click", function(){ if(confirm(TXT.intrebareCertificat)){ trimite("/api/vpn-certificate", {confirmat: "1"}); } });
$("salveazaCont").addEventListener("click", function(){
  var n = $("nume").value.trim(), p = $("parola").value;
  if(!n || !p){ mesaj(TXT.scrieNumele, true); return; }
  trimite("/api/vpn-account", {nume: n, parola: p}).then(function(r){ if(r && r.result){ $("nume").value = ""; $("parola").value = ""; } });
});
$("stergeCont").addEventListener("click", function(){ if(confirm(TXT.intrebareStergeCont)){ trimite("/api/vpn-account-delete", {confirmat: "1"}); } });
$("adrese").addEventListener("input", function(){ ADRESE_ATINSE = true; });
$("salveazaAdrese").addEventListener("click", function(){
  trimite("/api/vpn-settings", {adrese: $("adrese").value}).then(function(r){ if(r && r.result){ ADRESE_ATINSE = false; } });
});
$("iptv").addEventListener("change", function(){ trimite("/api/vpn-settings", {iptv: this.checked ? "1" : "0"}); });
$("oprireTotala").addEventListener("change", function(){ trimite("/api/vpn-settings", {oprire_totala: this.checked ? "1" : "0"}); });
$("iconitaBara").addEventListener("change", function(){ trimite("/api/vpn-settings", {iconita_bara: this.checked ? "1" : "0"}); });
$("favoritCurent").addEventListener("change", function(){ trimite("/api/vpn-settings", {favorit_curent: this.checked ? "1" : "0"}); });
$("recomandate").addEventListener("change", function(){ trimite("/api/vpn-settings", {recomandate: this.checked ? "1" : "0"}); });
$("pastreazaTunel").addEventListener("change", function(){ trimite("/api/vpn-settings", {pastreaza_tunel: this.checked ? "1" : "0"}); });
$("masoara").addEventListener("click", function(){ trimite("/api/vpn-settings", {masoara: "1"}); });
$("programVpn").addEventListener("change", function(){ trimite("/api/vpn-settings", {program: this.checked ? "1" : "0"}); });
$("programOra").addEventListener("change", function(){ trimite("/api/vpn-settings", {program_ora: this.value}); });
$("programMinute").addEventListener("change", function(){ trimite("/api/vpn-settings", {program_minute: this.value}); });
$("laPornire").addEventListener("change", function(){ trimite("/api/vpn-settings", {la_pornire: this.checked ? "1" : "0"}); });
// fisierele din telefon: citite ca text in browser; toate odata daca incap (certificatele alaturi se potrivesc), altfel
// cate unul
function citesteFisier(f){
  return new Promise(function(da, nu){ var r = new FileReader(); r.onload = function(){ da([f.name, String(r.result)]); }; r.onerror = nu; r.readAsText(f); });
}
function trimiteFisiere(lista){
  var q = new URLSearchParams(); lista.forEach(function(x){ q.append("nume", x[0]); q.append("text", x[1]); });
  return cerere("/api/vpn-import", "POST", q);
}
function planifica(){ setTimeout(function(){ citeste().then(planifica, planifica); }, (ASTEPT !== null || (D && D.lucrare && D.lucrare.lucreaza)) ? 800 : 2500); }
citeste().then(planifica, planifica);
if(CFG.csrf){ var nordOpen = new URLSearchParams(); nordOpen.set("action", "opened"); cerere("/api/vpn-nord-change", "POST", nordOpen).catch(function(){}); }
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
TEXTE_PAGINA = {
	"html": (
		N_("exemplu.ro"),
		# server types OpenConnect (product names; remain the same in translations)
		N_("Cisco AnyConnect, ocserv"),
		N_("GlobalProtect (Palo Alto)"),
		N_("Pulse Secure (Ivanti)"),
		N_("Juniper Network Connect"),
		N_("Array Networks"),
		N_("Fortinet"),
	),
	"js": (
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Template in the receiver's language; without HdsWebControl package (PC tests), the template as is."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
# ---------------------------------------------------------------- end of page translation
