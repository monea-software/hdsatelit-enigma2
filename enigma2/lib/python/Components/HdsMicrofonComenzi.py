# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Vocabularul se completează cu traducerile interfeței. Numele rămân date."""
import re
import unicodedata


def simplu(text):
	s = unicodedata.normalize("NFKD", text.casefold())
	s = "".join(c for c in s if not unicodedata.combining(c))
	return " ".join(re.sub(r"[^\w+]+", " ", s).split())


def vocabular():
	# Primele expresii sunt și chei gettext. Păstrăm româna la schimbarea limbii.
	return (
		("da", _("Da"), "da|yes|ja|si|oui|sim"),
		("nu", _("Nu"), "nu|no|nein|non|nao"),
		("sus", _("Mai tare"), "mai tare|volum mai tare|crește volumul|volum plus|volume up|louder|lauter|plus fort|sube el volumen|alza il volume"),
		("jos", _("Mai încet"), "mai încet|volum mai mic|scade volumul|volum minus|volume down|quieter|leiser|moins fort|baja el volumen|abbassa il volume"),
		("mut", _("Fără sunet"), "mut|mute|fără sunet|oprește sunetul|stumm|muet|silencio|muto"),
		("sunet", _("Pornește sunetul"), "pornește sunetul|cu sunet|unmute|ton an|rétablis le son|activa el sonido|attiva audio"),
		("rec", _("Înregistrează"), "înregistrează|înregistrează acum|înregistrează emisiunea|record|record now|aufnehmen|enregistre|graba|registra"),
		("meniu", _("Meniu"), "meniu|meniul|meniu principal|menu|main menu|menü"),
		("epg", _("Ghid TV"), "ghid|ghid tv|ghidul|epg|e p g|guide|tv guide|programmführer|guide tv|guía|guida"),
		("youtube", "YouTube", "youtube|you tube|pornește youtube"),
		("filme", _("Înregistrări"), "filme|înregistrări|recordings|movies|aufnahmen|enregistrements|grabaciones|registrazioni"),
		("acum", _("Ce e acum pe"), "ce e acum pe|ce este acum pe|ce e pe|ce se difuzează pe|ce rulează pe|what s on|what is on|was läuft auf|que passe t il sur|qué hay en|cosa c è su"),
		("cautaCanal", _("Caută canalul"), "caută canalul|caută canal|find channel|search channel|suche sender|cherche la chaîne|buscar canal|cerca canale"),
		("asistent", _("Caută în meniu"), "caută în meniu|search settings|search menu|suche im menü|cherche dans le menu|buscar en el menú|cerca nel menu"),
		("cauta", _("Caută"), "caută filmul|caută film|caută emisiunea|caută emisiune|caută|find movie|search for|search|find|suche|cherche|buscar|busca|cerca"),
		("film", _("Pornește filmul"), "pornește filmul|pornește film|redă filmul|redă|play movie|play|spiele|lance le film|reproduce|riproduci"),
		("volum", _("Volum"), "volum|volumul|setează volumul la|volum la|volume|set volume to|lautstärke|volumen"),
		("canal", _("Canalul"), "comută pe canalul|comută pe|schimbă pe|treci pe|pune pe|pune|canalul|canal|switch to channel|switch to|channel|sender|kanal|chaîne|canale"),
		("deschide", _("Deschide"), "deschide pluginul|deschide extensia|deschide|open plugin|open|öffne|ouvre|abre|apri"),
	)


def comanda(text):
	s = simplu(text)
	if not s or len(s) > 240 or len(text) > 240:
		return "gol", ""
	termeni = {}
	for actiune, tradus, lista in vocabular():
		for v in [tradus] + lista.split("|"):
			termeni[simplu(v)] = actiune
	if s.isdecimal() and len(s) <= 6 and int(s):
		return "numar", int(s)
	if s in termeni:
		return termeni[s], ""
	for prefix in sorted(termeni, key=len, reverse=True):
		fel = termeni[prefix]
		if fel not in ("acum", "cautaCanal", "cauta", "film", "volum", "canal", "deschide", "asistent"):
			continue
		if not s.startswith(prefix + " "):
			continue
		arg = s[len(prefix) + 1:]
		if fel == "deschide" and termeni.get(arg) in ("youtube", "meniu", "epg", "filme"):
			return termeni[arg], ""
		if fel in ("canal", "volum"):
			for cifre in ("zero unu doi trei patru cinci șase șapte opt nouă zece", "zero one two three four five six seven eight nine ten"):
				if arg in simplu(cifre).split():
					arg = str(simplu(cifre).split().index(arg))
			if arg.isdecimal() and len(arg) <= 6:
				n = int(arg)
				if fel == "volum":
					return ("volum", n) if n <= 100 else ("gol", "")
				return ("numar", n) if n else ("gol", "")
			if fel == "volum":
				return "gol", ""
		return fel, arg
	return "liber", text.strip()


def canal(index, nume):
	# Prima trecere exactă, apoi același nume cu sufix HD sau 4K.
	cheie = simplu(nume).replace(" ", "")
	alt = None
	for c in index.canale:
		n = simplu(c.nume).replace(" ", "")
		if n == cheie:
			return c
		if alt is None and n in (cheie + "hd", cheie + "4k"):
			alt = c
	return alt


def film(dosar, nume, stop=None):
	import os
	if not dosar:
		return
	for baza, sub, fisiere in os.walk(dosar):
		if stop and stop.is_set():
			return
		sub[:] = [x for x in sub if not x.startswith(".")]
		for fisier in fisiere:
			titlu, ext = os.path.splitext(fisier)
			if ext.lower() not in (".ts", ".mp4", ".mkv", ".avi", ".mov", ".m4v", ".m2ts", ".webm"):
				continue
			if nume in (simplu(titlu), simplu(titlu.split(" - ")[-1])):
				return os.path.join(baza, fisier)


def volum(fel, arg):
	from Components.VolumeControl import VolumeControl
	v = VolumeControl.instance
	if fel in ("sus", "jos"):
		(v.volUp if fel == "sus" else v.volDown)()
	elif fel in ("mut", "sunet"):
		if bool(v.volctrl.isMuted()) != (fel == "mut"):
			v.volMute()
	else:
		if v.volctrl.isMuted():
			v.volMute()
		v.volctrl.setVolume(arg, arg)
		v.volSave()
		v.anuntaVolum()
	return _("Fără sunet") if v.volctrl.isMuted() else _("Volum %d") % v.volctrl.getVolume()


def deschide(session, arg):
	from Components.PluginComponent import plugins
	from Plugins.Plugin import PluginDescriptor
	from Screens.HdsCautaSetari import HdsCautaSetari
	for p in plugins.getPlugins(PluginDescriptor.WHERE_PLUGINMENU):
		if simplu(p.name) == arg:
			p(session=session)
			return
	session.open(HdsCautaSetari, arg)


def executa(control, text, dialog):
	from Screens.InfoBar import InfoBar
	from Screens.MessageBox import MessageBox
	s, bara = control.session, InfoBar.instance
	fel, arg = comanda(text)
	if fel in ("da", "nu"):
		if isinstance(dialog, MessageBox) and dialog is s.current_dialog and dialog.type == MessageBox.TYPE_YESNO and not dialog.listaDinApel:
			(dialog.yes if fel == "da" else dialog.no)()
			return _("Da") if fel == "da" else _("Nu")
		return _("Nu ai o întrebare deschisă.")
	if fel in ("sus", "jos", "mut", "sunet") or (fel == "volum" and isinstance(arg, int)):
		return volum(fel, arg)
	if fel == "meniu":
		bara.mainMenu()
	elif fel == "epg":
		bara.openMultiServiceEPG()
	elif fel == "rec":
		bara.instantRecord()
	elif fel == "filme" or (fel == "film" and not arg):
		bara.showMovies()
	elif fel == "youtube":
		from Components import HdsAplicatii as apps
		eroare = apps.porneste(s, apps.gaseste("youtube"))
		if eroare:
			return _(eroare)
	elif fel == "numar":
		bara.zapToNumber(arg)
	elif fel == "cauta":
		from Screens.HdsCautaGhid import HdsCautaGhid
		s.open(HdsCautaGhid, arg)
	elif fel == "cautaCanal":
		from Screens.HdsCautareCanale import HdsCautareCanale
		d = s.openWithCallback(lambda c=None: c and bara.servicelist.hdsPornesteGasit(c), HdsCautareCanale)
		d._dinTastatura(arg)
	elif fel == "deschide" and arg:
		deschide(s, arg)
	elif fel == "asistent":
		from Screens.HdsCautaSetari import HdsCautaSetari
		s.open(HdsCautaSetari, arg)
	elif fel == "film":
		from Components.UsageConfig import defaultMoviePath
		from enigma import eServiceReference
		dosar = defaultMoviePath()
		def gata(cale):
			if not cale:
				return _("Nu am găsit filmul pe disc.")
			ref = eServiceReference(1 if cale.lower().endswith(".ts") else 4097, 0, cale)
			bara.movieSelected(ref, False)
			return arg
		token = control.stop
		control.cauta(lambda: film(dosar, arg, token), gata)
		return _("Caut filmul…")
	elif fel in ("liber", "acum", "canal") and arg:
		from Screens.HdsCautareCanale import cere_index
		from Screens.HdsCautaSetari import HdsCautaSetari
		from enigma import eEPGCache, eServiceReference
		def gata(c):
			if c is None:
				if fel == "liber":
					s.open(HdsCautaSetari, arg)
					return _("Caut în meniu…")
				return _("Nu am găsit canalul.")
			if fel == "acum":
				e = eEPGCache.getInstance().lookupEventTime(eServiceReference(c.ref), -1, 0)
				return c.nume + " · " + (e.getEventName() if e else _("Lipsește programul din ghid."))
			bara.servicelist.hdsPornesteGasit(c)
			return c.nume
		token = control.stop
		def indexGata(idx):
			if token is control.stop and not token.is_set() and s.current_dialog is dialog:
				control.cauta(lambda: canal(idx, arg), gata)
		cere_index(indexGata)
		return _("Caut…")
	else:
		return _("Repetă comanda.")
	return text
