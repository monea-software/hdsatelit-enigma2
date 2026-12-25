# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# actualizari_web.py: "Software update" via packages in the web interface (HdsWebControl), the pair of the
# Screens/HdsActualizari.py screen. Same state and actions, from Components/HdsActualizari.py (one task at a time:
# what starts on the page is visible on the TV, and vice versa).
#
# Routes (common gateway of HdsJsonResource; those that change something require POST + panel CSRF header, or
#   ?token=): GET /api/updates status: image, channel, search result, progress, short log POST /api/updates-search
#   starts search (stare.json, opkg update, plan) POST /api/updates-install installs
#   plan; actualizare=<N> = internal number of the release shown on the page (with its version), otherwise
#                                         nothing POST /api/updates-daily
#   zilnic=1|0: daily check (notification only) POST /api/updates-auto-restart
#   repornire_singura=1|0: after update, the interface restarts itself, with countdown on TV (1, factory
#                                         default), or asks (0); 0.7.8 RIA POST /api/updates-automatic automat=1|0:
#   Automatic updates (0.8.0, AUT1; 1 factory default): new versions from the feed install themselves in standby
#                                         or at night POST /api/updates-restart restarts the
#   interface on the safe path (TryQuitMainloop 3), only after installation; with corrupted decoder memory
#                                         and no recording, the whole receiver (TryQuitMainloop 2,
#                                         Components/HdsMemorieDriver.py; same for fast update) POST /api/updates-quick
#   fast update: searches, installs what it finds and restarts the interface, all on the receiver
#                                         (Components/HdsActualizari.actualizeazaRapid); the page only tracks steps
#                                         and waits for the interface to return with the new version.
#   POST /api/updates-repair "Repair image" (0.7.8, RPR8): restores deleted image files from the signed feed
#                                         and restarts the interface (Components/HdsActualizari.reparaImaginea),
#                                         like the row with the same name on the TV; no questions, the page tracks
#   the steps GET /updates page (same gateway as /watchdog) The file
# imports nothing from enigma2 on load: PC tests provide their own module (A) and session.

import json
import re

try:
	from html import escape as _escape
except ImportError:  # Python 2 (old tests).
	from cgi import escape as _escape


def _t(text):
	"""Translation of enigma2 (_ function from builtins), or the text itself if it does not exist (on PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _a(A=None):
	if A is not None:
		return A
	from Components import HdsActualizari
	return HdsActualizari


def stare(A=None):
	"""Body of GET /api/updates"""
	A = _a(A)
	rez = A.actualizari.stare_publica()
	r = rez.get("rezultat") or {}
	rez["texte_motive"] = [_t(x) for x in r.get("texte_motive") or []]
	rez["text_imagine_noua"] = ""
	if r.get("stare") == A.IMAGINE_NOUA:
		rez["text_imagine_noua"] = rez["text_stare"] if r.get("punte") else _t(A.TEXT_IMAGINE_NOUA)
		if r.get("lista_rupta"):         # COR2412A
			rez["text_imagine_noua"] += " " + _t(A.TEXT_SETARI_PASTRATE)
	# 0.7.5 (JAK): previous update stuck halfway finishes via this installation, as on the TV
	rez["text_reinstalare"] = _t(getattr(A, "TEXT_REINSTALARE", "")) if r.get("reinstalare") and \
		r.get("stare") == A.DISPONIBILA else ""
	# "What's new" grouped by version (from the installed one to the one on the server), in the receiver's language,
	# as on the TV (Components/HdsActualizari.noutati); an old feed only provides the server version
	rez["noutati"] = [{"versiune": v, "titlu": _t("Ce e nou în %s:") % v, "randuri": randuri}
		for v, randuri in A.noutati(r.get("server") or {})]
	# "One package, 14 MB", "2 packages, 14 MB": plural after the number, with language forms, and size written as on the TV
	# (Screens/HdsActualizari text_pachete, HdsPachete.marime_text); text arrives ready, no %s left (13.11.2026: those reading the response
	# directly saw "3 packages, %s"; the page used to replace %s, now there is nothing to replace)
	n = len(r.get("pachete") or [])
	rez["text_pachete"] = _pachete(n, _marime(r.get("marime"))) if n else ""
	aceeasi = (r.get("server") or {}).get("aceeasi_versiune")
	intrebare = "%s? %s." % (_t("Actualizează acum"), rez["text_pachete"]) if aceeasi else \
		_t("Instalezi versiunea %s (%s)?") % ((r.get("server") or {}).get("versiune", ""), rez["text_pachete"])
	if r.get("nota_dolby") and r.get("poate_instala"):
		rez["intrebare_dolby"] = intrebare + " " + r["nota_dolby"]
	elif aceeasi and r.get("poate_instala"):
		# as on the TV: without the number of the version that is already here
		rez["intrebare_aceeasi"] = intrebare + " " + (_t("La sfârșit receptorul trebuie repornit, ca să încarce driverul nou al plăcii.")
			if r.get("repornire_receptor") else _t("La sfârșit receptorul trebuie repornit.") if getattr(A, "_dream_oaspete", lambda: False)() else
			_t("La sfârșit interfața trebuie repornită."))
	if rez.get("repornire_receptor") and hasattr(A, "text_driver_nou"):
		rez["text_repornire_receptor"] = A.text_driver_nou(A.actualizari.radacina)
	# restart prompt (TryQuitMainloop) is on the TV: the page states it when a quick restart is not performed
	rez["intrebare_pe_tv"] = _intrebare_pe_tv()
	# 0.7.4: a restart (or shutdown) requested while opkg is running waits on the TV for the installation to finish
	# (Screens/Standby.py TryQuitMainloop); the page states it on a row
	rez["asteapta_instalarea"] = _asteapta_instalarea()
	# 0.7.8 (RIA): automatic restart setting after update (paired with the row on the TV); None with an
	# older Components/HdsActualizari in memory (row and button are missing then)
	rez["repornire_singura"] = _repornire_singura(A)
	# 0.7.8 (RPR8): result of the last repair, translated (the page shows it after the interface restarts); no
	# "Repair image" button with an older Components/HdsActualizari in memory
	rez["poate_repara"] = hasattr(A.actualizari, "reparaImaginea")
	ultima = rez.get("reparatie_ultima") or {}
	rez["text_reparatie"] = (A.text_reparatie(ultima.get("puse") or [], ultima.get("nepuse") or []) or
		_t(A.TEXT_REPARA_INTREAGA)) if ultima and hasattr(A, "text_reparatie") else ""
	rez["result"] = True
	return rez


def _repornire_singura(A):
	f = getattr(A, "repornire_singura", None)
	if f is None:
		return None
	try:
		return bool(f())
	except Exception:
		return None


def _intrebare_pe_tv():
	try:
		from Screens import Standby
		return bool(getattr(Standby, "inTryQuitMainloop", False)) and not bool(getattr(Standby, "asteaptaInstalarea",
			False))
	except Exception:
		return False


def _asteapta_instalarea():
	try:
		from Screens import Standby
		return bool(getattr(Standby, "asteaptaInstalarea", False))
	except Exception:
		return False


def _marime(octeti):
	"""size as on the TV ("27.6 MB"), "?" when unknown"""
	try:
		from Components.HdsPachete import marime_text
		return marime_text(octeti) or "?"
	except Exception:
		return "?"


def _pachete(n, marime=None):
	""""3 packages, 27.6 MB"; without size (None) %s remains in its place"""
	try:
		from Components.HdsImportSurse import ngettext
	except ImportError:
		def ngettext(unu, multe, k):
			return unu if k == 1 else multe
	text = ngettext("%d pachet, %s", "%d pachete, %s", n).replace("%d", str(n), 1)
	return text if marime is None else text.replace("%s", marime, 1)


def argumente(request):
	"""Request arguments as text: {key: text}, without token."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie == "token":
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


def cauta(A=None):
	A = _a(A)
	pornit = A.actualizari.cauta()
	rez = stare(A)
	rez["result"] = bool(pornit) or rez["rezultat"].get("stare") in (A.FARA_SURSA, A.FARA_CHEIE)
	rez["message"] = A.actualizari.mesaj if not pornit else ""
	return rez


def anunt(arg, A=None):
	"""Same actions as the TV window, via the common panel gate."""
	A = _a(A)
	actiune = arg.get('actiune')
	if actiune == 'setare' and arg.get('pornit') in ('0', '1'):
		A.seteaza_anunt_important(arg['pornit'] == '1')
		bun = True
	else:
		bun = A.anunturi.raspunde(actiune, arg.get('cheie'))
	if bun:
		fereastra = A.anunturi.fereastra
		sesiune = A.actualizari.sesiunea()
		if fereastra is not None and getattr(sesiune, 'current_dialog', None) is fereastra:
			fereastra.close()
	rez = stare(A)
	rez['result'] = bun
	if not bun:
		rez['message'] = _t('Actualizarea așteaptă să fie liber receptorul. Poți încerca din nou sau alege Mai târziu.')
	return rez


def banda_anunt():
	try:
		return _a().anunturi.public()
	except Exception:
		return {}


def instaleaza(arg, A=None):
	A = _a(A)
	n = arg.get("actualizare", "")
	if not re.match(r"^[0-9]{1,3}\Z", n):
		rez = stare(A)
		rez.update({"result": False, "message": _t("Lipsește numărul actualizării văzute în pagină.")})
		return rez
	pornit = A.actualizari.instaleaza(int(n))
	rez = stare(A)
	rez.update({"result": bool(pornit), "message": "" if pornit else A.actualizari.mesaj})
	return rez


def zilnic(arg, A=None):
	A = _a(A)
	v = arg.get("zilnic")
	if v not in ("0", "1"):
		rez = stare(A)
		rez.update({"result": False, "message": _t("Se alege cu zilnic=1 sau zilnic=0.")})
		return rez
	A.seteaza_zilnic(v == "1")
	rez = stare(A)
	rez["message"] = _t("Verificarea zilnică este pornită.") if v == "1" else _t("Verificarea zilnică este oprită.")
	return rez


def automat(arg, A=None):
	"""POST /api/updates-automatic (0.8.0, AUT1): automatic=1 (default: new versions from the feed install themselves in
	standby or at night, then changes are shown) or 0 (notification only)"""
	A = _a(A)
	v = arg.get("automat")
	f = getattr(A, "seteaza_automat", None)
	if v not in ("0", "1") or f is None:
		rez = stare(A)
		rez.update({"result": False, "message": "" if f is not None else
			_t("Actualizarea s-a instalat. Repornește interfața înainte de altceva.")})
		return rez
	f(v == "1")
	rez = stare(A)
	rez["message"] = "%s: %s" % (_t("Actualizări automate"), _t("Da") if v == "1" else _t("Nu"))
	return rez


def repornire_singura(arg, A=None):
	"""POST /api/updates-auto-restart: repornire_singura=1 (factory default: after update interface
	restarts itself, with countdown on TV) or 0 (asks on TV and button remains on page)"""
	A = _a(A)
	v = arg.get("repornire_singura")
	f = getattr(A, "seteaza_repornire_singura", None)
	if v not in ("0", "1") or f is None:
		rez = stare(A)
		# no new text for a bad request (only scripts can send it); with the old module in memory, what is missing
		rez.update({"result": False, "message": "" if f is not None else
			_t("Actualizarea s-a instalat. Repornește interfața înainte de altceva.")})
		return rez
	f(v == "1")
	rez = stare(A)
	rez["message"] = "%s: %s" % (_t("Repornire singură"), _t("Da") if v == "1" else _t("Nu"))
	return rez


def reporneste(sesiune, A=None):
	A = _a(A)
	if not A.actualizari.repornire:
		rez = stare(A)
		rez.update({"result": False, "message": _t("Repornirea de aici se face numai după o actualizare instalată.")})
		return rez
	s = sesiune() if sesiune else None
	if s is None:
		rez = stare(A)
		rez.update({"result": False, "message": _t("Interfața nu este pornită încă.")})
		return rez
	from Screens.Standby import TryQuitMainloop
	cod = _codRepornire(s)
	s.open(TryQuitMainloop, cod)
	rez = stare(A)
	rez["message"] = _t("Receptorul repornește. Pagina se poate reîncărca după două minute.") if cod == 2 else \
		_t("Interfața repornește. Pagina se poate reîncărca după un minut.")
	return rez


def _codRepornire(s, inregistrari=None):
	"""3 (interface) or 2 (entire receiver: decoder memory fragmented, no recording;
	Components/HdsMemorieDriver.py). Without module (PC tests) or on error: 3, as before."""
	try:
		from Components.HdsMemorieDriver import codRepornireDupaActualizare
	except Exception:
		return 3
	try:
		return codRepornireDupaActualizare(s, inregistrari=inregistrari)
	except Exception:
		return 3


def rapid(sesiune, A=None):
	"""POST /api/updates-quick: searches, installs what it finds, and restarts the interface, on the
	receiver (Components/HdsActualizari.actualizeazaRapid); the page only tracks steps. When a search or installation is
	already in progress (or an installed update is awaiting restart), the response states this and starts nothing."""
	A = _a(A)
	pornit = A.actualizari.actualizeazaRapid(reporneste_rapid(sesiune))
	rez = stare(A)
	rez["result"] = bool(pornit) or rez["rezultat"].get("stare") in (A.FARA_SURSA, A.FARA_CHEIE)
	rez["message"] = A.actualizari.mesaj if not pornit else ""
	return rez


def repara(sesiune, A=None):
	"""POST /api/updates-repair (0.7.8, RPR8): "Repair image", on the receiver (Components/HdsActualizari.reparaImaginea): searches,
	restores deleted image files from the signed feed, states what it restored, and restarts the interface; the page only tracks
	steps. When another operation is in progress, the response states this and starts nothing."""
	A = _a(A)
	f = getattr(A.actualizari, "reparaImaginea", None)
	if f is None:
		rez = stare(A)
		rez.update({"result": False, "message": _t("Actualizarea s-a instalat. Repornește interfața înainte de altceva.")})
		return rez
	pornit = f(reporneste_rapid(sesiune))
	rez = stare(A)
	rez["result"] = bool(pornit) or rez["rezultat"].get("stare") in (A.FARA_SURSA, A.FARA_CHEIE)
	rez["message"] = A.actualizari.mesaj if not pornit else ""
	return rez


def reporneste_rapid(sesiune, Standby=None, stare_receptor=None):
	"""Restart given to the quick module: same path as reporneste() (session, TryQuitMainloop 3), opened with
	openWithCallback (called only when the interface does not restart, i.e., at No on the TV). Only when TryQuitMainloop
	would not prompt: with a restart prompt already on screen, with a recording in progress or starting in less than 6
	minutes, or with a background task, it returns why it is waiting (Components/HdsAlimentare.stareReceptor, same rules
	as Screens/Standby.py), and the quick module tries again later."""
	def reporneste(la_refuz):
		s = sesiune() if sesiune else None
		if s is None:
			return ""
		S = Standby
		if S is None:
			from Screens import Standby as S
		f = stare_receptor
		if f is None:
			from Components.HdsAlimentare import stareReceptor as f
		st = f(s, Standby=S)
		if st.get("intrebare_pe_tv"):
			return "intrebare"
		if st.get("inregistrari") or st.get("curand"):
			return "inregistrare"
		if st.get("lucrari"):
			return "lucrare"
		s.openWithCallback(la_refuz, S.TryQuitMainloop, _codRepornire(s, st.get("inregistrari", 0)))
		return "pornita"
	return reporneste


def rute(baza, resource, sesiune=None, A=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py; `sesiune`
	returns the enigma2 session (for restart)."""

	class StareResource(baza):
		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(A))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class ActiuneResource(baza):
		schimbaCeva = True
		functie = None

		def render_POST(self, request):
			try:
				return self._raspunde(request, self.functie(argumente(request)))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	def actiune(f):
		r = ActiuneResource()
		r.functie = f
		return r

	class PaginaResource(resource.Resource):
		"""GET /updates: "Software update" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"updates": StareResource(),
		b"updates-search": actiune(lambda arg: cauta(A)),
		b"updates-install": actiune(lambda arg: instaleaza(arg, A)),
		b"updates-daily": actiune(lambda arg: zilnic(arg, A)),
		b"updates-auto-restart": actiune(lambda arg: repornire_singura(arg, A)),
		b"updates-automatic": actiune(lambda arg: automat(arg, A)),
		b"updates-announcement": actiune(lambda arg: anunt(arg, A)),
		b"updates-restart": actiune(lambda arg: reporneste(sesiune, A)),
		b"updates-quick": actiune(lambda arg: rapid(sesiune, A)),
		b"updates-repair": actiune(lambda arg: repara(sesiune, A)),
	}
	return api, PaginaResource()


def _limba():
	try:
		from Components.Language import language
		cod = (language.getLanguage() or "").split("_")[0].lower()
	except Exception:
		cod = ""
	cod = "".join(ch for ch in cod if "a" <= ch <= "z")[:3]
	return cod or "ro"


def pagina(request):
	"""Same gate as /watchdog."""
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	if P.PARAM_JETON in request.args and P._jetonValid(request):
		config_pagina = P._configPanou("", P._jetonConfigurat(), "")
	else:
		secret, browser = P._sesiuneDinCerere(request)
		if browser is None:
			return P._PAGINA_ASOCIERE.encode("utf-8")
		config_pagina = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
	return pagina_text(P._STIL_COMUN, config_pagina, _limba()).encode("utf-8", "replace")


def _drumMeniu(id_intrare):
	try:
		from .meniu_web import drumHtml
	except ImportError:
		return "Meniu"
	return drumHtml(id_intrare)


def _e(text):
	return _escape(u"%s" % (text or ""), True)


def texte():
	"""Translated update prompts for the current restart target."""
	text = {
		"citeste": _t("Se citește starea..."),
		"nuRaspunde": _t("Receptorul nu răspunde. Verifică dacă este pornit și în aceeași rețea."),
		"imaginea": _t("Versiunea instalată"),
		"baza": _t("Imaginea de bază"),
		"necunoscuta": _t("necunoscută"),
		"canal": _t("Canalul"),
		"canale": {"proba": _t("Probă (numai receptoarele HD Satelit)"), "public": _t("Public"),
			"proba-fara-cheie": _t("Probă, fără parolă"), "": _t("Fără sursă de actualizări")},
		"peServer": _t("Pe server"),
		"nicio": _t("nicio actualizare"),
		"deInstalat": _t("De instalat"),
		"pachete": _t("%d pachete, %s"),
		"deLaLa": _t("de la %s la %s"),
		"nepotrivite": _t("Lista pachetelor și starea de pe server nu sunt din aceeași publicare. Caută din nou."),
		"zilnic": _t("Verificare zilnică"),
		"pornita": _t("Pornită"),
		"oprita": _t("Oprită"),
		"intrebare": _t("Instalezi versiunea %s? La sfârșit interfața trebuie repornită."),
		"gata": _t("Pachete gata: %d din %d."),
		"repornesteNota": _t("Repornește interfața ca să folosești actualizarea."),
		# 0.7.7 (DRV): update changed the board driver; loads only on receiver startup
		"repornesteReceptorNota": _t("Actualizarea a schimbat driverul plăcii. Receptorul trebuie repornit ca să-l încarce."),
		"repornesteReceptor": _t("Repornește receptorul"),
		"repornesteInterfata": _t("Repornește interfața"),
		"intrebareReceptor": _t("Instalezi versiunea %s? La sfârșit receptorul trebuie repornit, ca să încarce driverul nou al "
			"plăcii."),
		# quick update: prompt, steps, and what is seen after restart
		"rapidIntrebare": _t("Pornești actualizarea rapidă? Dacă există o actualizare, se instalează, apoi interfața se "
			"repornește singură."),
		# 0.7.8 (RIA): on Auto restart = No, the prompt does not promise an automatic restart (when awake it asks on the TV), and
		# the note under the button is hidden
		"rapidIntrebareNu": _t("Pornești actualizarea rapidă? Dacă există o actualizare, se instalează, apoi pe televizor "
			"apare întrebarea de repornire (în standby interfața se repornește singură)."),
		"pasCaut": _t("Caut actualizarea"),
		"pasInstalez": _t("Instalez versiunea %s"),
		"pasInstalezFara": _t("Instalez actualizarea"),
		"pasRepornesc": _t("Repornesc interfața"),
		"asteptReceptor": _t("Receptorul repornește..."),
		"astept": _t("Interfața repornește. Aștept să revină..."),
		"actualizat": _t("Actualizat la %s."),
		"altaVersiune": _t("Interfața a repornit cu versiunea %s, nu cu %s."),
		"nuRevine": _t("Interfața nu a revenit în 4 minute. Verifică receptorul."),
		"intrebareTv": _t("Actualizarea s-a instalat. Pe televizor se așteaptă un răspuns la întrebarea de repornire."),
		"nerepornita": _t("Interfața nu s-a repornit. Apasă Repornește interfața."),
		"asteaptaInstalarea": _t("Se instalează pachete software. Repornirea cerută așteaptă pe televizor sfârșitul "
			"instalării."),
		# 0.7.8 (RIA): row and button for the auto restart setting, as on the TV
		"repornireSingura": _t("Repornire singură"),
		# 0.8.0 (AUT1): row and button for automatic updates, as on the TV
		"automat": _t("Actualizări automate"),
		"anuntImportant": _t("Arată anunțul actualizărilor importante"),
		"da": _t("Da"),
		"nu": _t("Nu"),
		# 0.7.8 (RPR8): steps for "Repair image"
		"pasVerific": _t("Verific fișierele imaginii"),
		"pasPun": _t("Pun la loc fișierele lipsă"),
	}

	if _dreamOaspete():
		text.update(
			intrebare=_t("Instalezi versiunea %s? La sfârșit receptorul trebuie repornit."),
			repornesteReceptorNota=_t("La sfârșit receptorul trebuie repornit."),
			rapidIntrebare=_t("Pornești actualizarea rapidă? Dacă există o actualizare, se instalează, apoi receptorul se repornește singur."),
			rapidIntrebareNu=_t("Pornești actualizarea rapidă? La sfârșit receptorul trebuie repornit."),
			pasRepornesc=_t("Receptorul repornește..."),
			astept=_t("Receptorul repornește. Pagina se poate reîncărca după două minute."),
			nerepornita=_t("Repornește receptorul"))
	return text


def _dreamOaspete():
	try:
		from Components.HdsPlatforma import dreamOaspete
	except ImportError:
		return False
	return dreamOaspete()


def pagina_text(stil, config_pagina, limba="ro"):
	valori = {
		"__STIL_COMUN__": stil,
		"__LIMBA__": _e(limba or "ro"),
		"__CONFIG__": config_pagina,
		"__TEXTE__": json.dumps(texte(), ensure_ascii=False).replace("</", "<\\/"),
		"__T_TITLU__": _e(_t("Actualizare software")),
		"__T_NOTA__": _e(_t("Actualizările vin ca pachete de pe stb.hdsatelit.com. Aceeași pagină pe televizor:")),
		"__DRUM_MENIU__": _drumMeniu("hds_actualizari"),
		"__T_CAUTA__": _e(_t("Caută din nou")),
		"__T_RAPID__": _e(_t("Actualizează rapid")),
		"__T_RAPID_NOTA__": _e(_t("Un singur clic caută actualizarea, o instalează dacă există și repornește interfața.")),
		"__T_INSTALEAZA__": _e(_t("Instalează")),
		"__T_REPARA__": _e(_t("Repară imaginea")),
		"__T_REPARA_NOTA__": _e(_t("Pune la loc fișierele imaginii care au fost șterse. Setările tale rămân cum sunt.")),
		"__T_REPORNESTE__": _e(_t("Repornește interfața")),
		"__T_ZILNIC_PORNESTE__": _e(_t("Pornește verificarea zilnică")),
		"__T_ZILNIC_OPRESTE__": _e(_t("Oprește verificarea zilnică")),
		# 0.8.0 (AUT1): with Automatic updates enabled, the new version from the feed installs itself
		"__T_ZILNIC_NOTA__": _e(_t("Verificarea zilnică anunță pe televizor o actualizare nouă.") + " " +
			_t("Receptorul instalează singur actualizările în standby sau noaptea, apoi arată ce s-a schimbat.")),
		"__T_JURNAL__": _e(_t("Jurnalul operației")),
	}
	if _dreamOaspete():
		valori["__T_RAPID_NOTA__"] = _e(_t("La sfârșit receptorul trebuie repornit."))
		valori["__T_REPORNESTE__"] = _e(_t("Repornește receptorul"))
	return re.sub(r"__[A-Z_]+__", lambda m: valori.get(m.group(0), m.group(0)), _traducePagina(PAGINA))


PAGINA = u"""<!DOCTYPE html>
<html lang="__LIMBA__">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__T_TITLU__</title>
<style>__STIL_COMUN__
  main{max-width:860px;margin:0 auto;}
  h1{font-size:1.3rem;margin:0 0 12px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:14px 16px;margin:0 0 10px;}
  .card.bun{border-color:var(--verde);}
  .card.rau{border-color:#f5b83d;}
  .rand{display:flex;justify-content:space-between;gap:12px;padding:6px 0;border-bottom:1px solid var(--bordura);}
  .rand:last-child{border-bottom:0;}
  .rand .e{color:var(--text-slab);}
  .rand .v{text-align:right;overflow-wrap:anywhere;}
  .rand.pachet .e,.rand.pachet .v{font-size:.88rem;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 10px;line-height:1.45;}
  .text{line-height:1.5;white-space:pre-line;overflow-wrap:anywhere;margin:0;}
  .text:empty{display:none;}
  .text:not(:empty) + #noutati:not(:empty){margin-top:12px;}
  #noutati .versiune{font-weight:600;margin:14px 0 6px;}
  #noutati .versiune:first-child{margin-top:0;}
  #noutati ul{margin:0;padding-left:22px;line-height:1.5;}
  #noutati li{margin:0 0 4px;overflow-wrap:anywhere;}
  .bara{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:0 0 10px;}
  .bara button{min-height:40px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;cursor:pointer;}
  .bara button.principal{background:var(--verde);border-color:var(--verde);}
  .ascuns{display:none;}
  .mesaj{margin:6px 0 10px;line-height:1.45;}
  .pasi{list-style:none;margin:0;padding:0;}
  .pasi:empty{display:none;}
  .pasi li{display:flex;gap:10px;align-items:flex-start;padding:5px 0;color:var(--text-slab);line-height:1.4;}
  .pasi li::before{content:"";flex:0 0 20px;height:20px;box-sizing:border-box;border-radius:50%;border:2px solid var(--bordura);font-size:12px;line-height:16px;text-align:center;color:#fff;}
  .pasi li.acum,.pasi li.facut,.pasi li.rau{color:var(--text);}
  .pasi li.acum{font-weight:600;}
  .pasi li.acum::before{border-color:var(--verde);border-right-color:transparent;animation:roteste 1s linear infinite;}
  .pasi li.facut::before{content:"\\2713";background:var(--verde);border-color:var(--verde);}
  .pasi li.rau::before{content:"\\00d7";background:#c0392b;border-color:#c0392b;font-size:15px;}
  .pasi .detaliu{display:block;font-weight:400;color:var(--text-slab);font-size:.85rem;overflow-wrap:anywhere;}
  .pasi:not(:empty) + #rapidText:not(:empty){margin-top:8px;}
  #rapidText{font-weight:600;}
  @keyframes roteste{to{transform:rotate(360deg);}}
  @media (prefers-reduced-motion:reduce){.pasi li.acum::before{animation:none;}}
  pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.78rem;color:var(--text-slab);margin:0;}
</style>
</head>
<body>
<main>
<h1>__T_TITLU__</h1>
<p class="nota">__T_NOTA__ __DRUM_MENIU__.</p>
<p class="mesaj" id="mesaj"></p>
<section class="card rau ascuns" id="anuntCard" dir="auto" aria-live="polite"><h2 id="anuntTitlu"></h2><p class="text" id="anuntText"></p><div class="bara"><button type="button" class="principal" id="anuntAcum"></button><button type="button" id="anuntAmanare"></button></div></section>
<section class="card ascuns" id="rapidCard" aria-live="polite"><ol class="pasi" id="pasi"></ol><p class="text" id="rapidText"></p></section>
<p class="nota ascuns" id="personalizari" role="status"></p>
<section class="card" id="randuri"></section>
<section class="card ascuns" id="detalii"><p class="text" id="text"></p><div id="noutati"></div></section>
<div class="bara">
  <button id="rapid" type="button" class="principal ascuns">__T_RAPID__</button>
  <button id="cauta" type="button">__T_CAUTA__</button>
  <button id="repara" type="button" class="ascuns">__T_REPARA__</button>
</div>
<p class="nota ascuns" id="rapidNota">__T_RAPID_NOTA__</p>
<p class="nota ascuns" id="reparaNota">__T_REPARA_NOTA__</p>
<div class="bara">
  <button id="instaleaza" type="button" class="principal ascuns">__T_INSTALEAZA__</button>
  <button id="reporneste" type="button" class="principal ascuns">__T_REPORNESTE__</button>
  <button id="zilnic" type="button"></button>
  <button id="repornireSingura" type="button" class="ascuns"></button>
  <button id="automat" type="button" class="ascuns"></button>
  <button id="anuntImportant" type="button" class="ascuns"></button>
</div>
<p class="nota">__T_ZILNIC_NOTA__</p>
<section class="card"><p class="nota">__T_JURNAL__</p><pre id="jurnal"></pre></section>
</main>
<script>
var CFG = __CONFIG__;
var T = __TEXTE__;
var ULTIMA = null;
var CEAS = null;
var RAPID = null;
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda, date){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){
    optiuni.headers["Content-Type"] = "application/x-www-form-urlencoded";
    optiuni.body = date.toString();
  }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json();
  });
}
function element(tip, clasa, text){
  var e = document.createElement(tip); if(clasa){ e.className = clasa; } if(text){ e.textContent = text; } return e;
}
function marime(o){
  if(!o){ return "?"; }
  if(o < 1024 * 1024){ return Math.max(1, Math.round(o / 1024)) + " KB"; }
  return (o / 1048576).toFixed(1).replace(".", ",") + " MB";
}
function rand(r, e, v, clasa){
  var d = element("div", "rand" + (clasa ? " " + clasa : ""));
  d.appendChild(element("span", "e", e)); d.appendChild(element("span", "v", v)); r.appendChild(d);
}
// Actualizarea rapida cum o vede pagina. R tine minte de la apasare versiunea de dinainte (inainte), cea gasita pe
// server (tinta), pasul (1 caut, 2 instalez, 3 repornesc), cand a inceput repornirea si cand a cazut prima cerere.
// d = raspunsul lui /api/updates, sau null cand cererea a cazut (interfata oprita cat reporneste). Intoarce pasul
// (4 = toti trei facuti, 0 = fara pasi), daca el a mers prost (rau), textul de sub pasi, detaliul pasului de acum,
// peste cate ms se citeste din nou (0 = gata) si daca s-a terminat bine (bun).
function pasRapid(R, d, acum){
  // Keep the restart target while the receiver is offline.
  if(d && d.repornire){
    R.receptor = !!d.repornire_receptor;
    R.nota = R.receptor && d.text_repornire_receptor;
  } else if(d && d.faza === "instalez"){
    R.receptor = !!(d.rezultat && d.rezultat.repornire_receptor);
    R.nota = R.receptor && d.rezultat.nota_dolby;
  }
  var astept = R.nota || (R.receptor ? T.asteptReceptor : T.astept);
  var nerepornita = R.nota || (R.receptor ? T.repornesteReceptorNota : T.nerepornita);
  if(!d){
    if(R.pas === 3){
      R.cazut = R.cazut || acum;
      if(acum - R.cazut > 240000){ return {pas: 3, rau: true, text: T.nuRevine, peste: 0}; }
      return {pas: 3, text: astept, peste: 3000};
    }
    R.tacere = R.tacere || acum;
    if(acum - R.tacere > 240000){ return {pas: R.pas, rau: true, text: T.nuRaspunde, peste: 0}; }
    return {pas: R.pas, text: T.nuRaspunde, peste: 3000};
  }
  R.tacere = 0;
  var x = d.rezultat || {}, s = x.server || {};
  // tinta vine din cautarea de acum: cat se cauta, rezultatul e inca al cautarii de dinainte
  if(d.rapid && s.versiune && d.faza !== "caut"){ R.tinta = s.versiune; }
  // interfata pornita din nou: alt proces, fara modul rapid si fara repornirea ceruta
  if(R.pas >= 2 && !d.rapid && !d.repornire && (R.cazut || d.imagine_text !== R.inainte || x.stare === "necautat")){
    var v = d.imagine_text || "";
    // 0.7.8 (RPR8): dupa "Repară imaginea" ce a pus la loc (rezultatul scris pe receptor inainte de repornire)
    if(R.repara && d.reparatie_ultima && d.reparatie_ultima.cand !== R.ultimaVeche){ return {pas: 4, bun: true, text: d.text_reparatie || "", peste: 0}; }
    if(R.tinta && v !== R.tinta){ return {pas: 3, rau: true, text: T.altaVersiune.replace("%s", v || "?").replace("%s", R.tinta), peste: 0}; }
    return {pas: 4, bun: true, text: T.actualizat.replace("%s", v), peste: 0};
  }
  if(d.rapid){
    var p = d.progres || [];
    if(d.faza === "caut"){ R.pas = 1; return {pas: 1, detaliu: d.pas || "", peste: 1500}; }
    if(d.faza === "instalez"){
      R.pas = 2;
      return {pas: 2, detaliu: (p[1] ? T.gata.replace("%d", p[0]).replace("%d", p[1]) + " " : "") + (d.pas || ""), peste: 1500};
    }
    R.pas = 3;
    if(d.rapid_pas === "repornesc"){
      R.repornire = R.repornire || acum;
      // Re-enable the matching restart button if the server is still up after a minute.
      if(acum - R.repornire > 60000){ return {pas: 3, text: d.intrebare_pe_tv ? T.intrebareTv : nerepornita, peste: 5000, reporneste: true}; }
      return {pas: 3, text: astept, peste: 1500};
    }
    // asteapta inregistrarea, lucrarea din fundal sau raspunsul de pe televizor: textul vine de pe receptor
    R.repornire = 0;
    return {pas: 3, text: d.mesaj || "", peste: 5000};
  }
  // modul rapid s-a oprit pe receptor; "Repară imaginea" fara nimic de pus la loc: textul receptorului
  if(R.repara && R.pas <= 1 && (d.rapid_pas === "intreaga" || d.rapid_pas === "nepusa")){ return {pas: 0, bun: d.rapid_pas === "intreaga", rau: d.rapid_pas !== "intreaga", text: d.mesaj || "", peste: 0}; }
  if(R.pas <= 1 && x.stare === "la-zi"){ return {pas: 0, bun: true, text: d.text_stare || "", peste: 0}; }
  if(R.pas === 3 || x.stare === "instalata"){
    return {pas: 3, rau: true, text: d.rapid_pas === "refuzata" ? (d.mesaj || "") : nerepornita, peste: 0};
  }
  var instalare = R.pas === 2 || ["disponibila", "imagine-noua", "nesemnata", "eroare-instalare"].indexOf(x.stare) !== -1;
  return {pas: instalare ? 2 : 1, rau: true, text: "", peste: 0};
}
function arataRapid(r){
  var l = $("pasi"); l.textContent = "";
  if(r.pas){
    var pasi = RAPID.repara ? [T.pasVerific, T.pasPun, T.pasRepornesc] :
      [T.pasCaut, RAPID.tinta && RAPID.tinta !== RAPID.inainte ? T.pasInstalez.replace("%s", RAPID.tinta) : T.pasInstalezFara, T.pasRepornesc];
    if(RAPID.receptor){ pasi[2] = T.repornesteReceptor; }
    pasi.forEach(function(t, i){
      var n = i + 1;
      var li = element("li", n < r.pas ? "facut" : (n === r.pas ? (r.rau ? "rau" : "acum") : ""));
      var e = element("div", "", t);
      if(n === r.pas && r.detaliu){ e.appendChild(element("span", "detaliu", r.detaliu)); }
      li.appendChild(e); l.appendChild(li);
    });
  }
  $("rapidText").textContent = r.text || "";
  $("rapidCard").className = "card" + (r.bun ? " bun" : (r.rau ? " rau" : ""));
}
function arata(d){
  ULTIMA = d;
  var an = d.anunt || {};
  $("anuntCard").className = an.text ? "card rau" : "card ascuns";
  $("anuntTitlu").textContent = an.titlu || "";
  $("anuntText").textContent = an.text || "";
  $("anuntAcum").textContent = an.acum || "";
  $("anuntAmanare").textContent = an.amanare || "";
  var areAnunt = typeof d.anunt_important === "boolean";
  $("anuntImportant").className = areAnunt ? "" : "ascuns";
  $("anuntImportant").textContent = T.anuntImportant + ": " + (d.anunt_important ? T.da : T.nu);
  if(d.rapid && !RAPID){ RAPID = {inainte: d.imagine_text || "", pas: 1, repara: !!d.repara, ultimaVeche: -1}; }
  var rr = RAPID ? pasRapid(RAPID, d, Date.now()) : null;
  $("personalizari").textContent = d.personalizari || "";
  $("personalizari").className = d.personalizari ? "nota" : "nota ascuns";
  var r = $("randuri"); r.textContent = "";
  var i = d.imagine || {}, x = d.rezultat || {}, s = x.server || {};
  // omul vede numai versiunea; imaginea de baza (de pe stick) numai la avertizarea de imagine noua
  rand(r, T.imaginea, d.imagine_text || T.necunoscuta);
  if(x.stare === "imagine-noua" && i.baza){ rand(r, T.baza, i.baza, "pachet"); }
  rand(r, T.canal, T.canale[d.canal || ""] || T.canale[""]);
  if(["la-zi", "disponibila", "imagine-noua", "instalata", "eroare-instalare"].indexOf(x.stare) !== -1){
    // "actualizare" e numarul intern; 0 = feedul bazei fara pachete
    rand(r, T.peServer, s.actualizare ? (s.versiune || "?") + " (" + (s.data || "?") + ")" : T.nicio);
  }
  var p = x.pachete || [];
  if(p.length && (x.stare === "disponibila" || x.stare === "imagine-noua")){
    rand(r, T.deInstalat, (d.text_pachete || T.pachete.replace("%d", p.length)).replace("%s", marime(x.marime)));
    p.forEach(function(q){ rand(r, q.titlu, q.de_la_scurt === q.la_scurt ? q.la_scurt : T.deLaLa.replace("%s", q.de_la_scurt).replace("%s", q.la_scurt), "pachet"); });
  }
  rand(r, T.zilnic, d.zilnic ? T.pornita : T.oprita);
  if(d.repornire_singura === true || d.repornire_singura === false){ rand(r, T.repornireSingura, d.repornire_singura ? T.da : T.nu); }
  if(d.automat === true || d.automat === false){ rand(r, T.automat, d.automat ? T.da : T.nu); }
  var jos = [];
  if(d.mesaj){ jos.push(d.mesaj); }
  if(d.text_conflicte_pluginuri){ jos.push(d.text_conflicte_pluginuri); }
  if(d.asteapta_instalarea){ jos.push(T.asteaptaInstalarea); }
  if(x.stare === "imagine-noua"){ jos = jos.concat(d.texte_motive || []); jos.push(d.text_imagine_noua); }
  else if(x.stare === "disponibila" || x.stare === "instalata"){
    if((x.nepotrivite || []).length){ jos.push(T.nepotrivite); }
    if(d.text_reinstalare){ jos.push(d.text_reinstalare); }
  } else if(d.text_stare){ jos.push(d.text_stare); if(x.eroare){ jos.push(x.eroare); } }
  // ce spune cardul actualizarii rapide nu se mai scrie si aici (nici mesajul receptorului cat merge, nici starea
  // "necautat" dupa repornire)
  if(rr){ jos = jos.filter(function(t){ return t !== rr.text && !(d.rapid && t === d.mesaj) && !(x.stare === "necautat" && t === d.text_stare); }); }
  $("text").textContent = jos.filter(Boolean).join("\\n");
  // ce e nou, grupat pe versiuni: de la cea instalata pana la cea de pe server, ca pe televizor
  var n = $("noutati"); n.textContent = "";
  if(x.stare === "disponibila" || x.stare === "instalata"){
    (d.noutati || []).forEach(function(g){
      n.appendChild(element("p", "versiune", g.titlu));
      var l = element("ul");
      (g.randuri || []).forEach(function(t){ l.appendChild(element("li", "", t)); });
      n.appendChild(l);
    });
  }
  $("detalii").className = "card" + (jos.length || n.childNodes.length ? "" : " ascuns") + (x.stare === "imagine-noua" ? " rau" : (x.stare === "disponibila" ? " bun" : ""));
  var lucreaza = d.faza !== "liber";
  var stareText = "";
  if(lucreaza){
    stareText = d.pas || "";
    if(d.faza === "instalez" && d.progres && d.progres[1]){ stareText = T.gata.replace("%d", d.progres[0]).replace("%d", d.progres[1]) + " " + stareText; }
  } else if(d.repornire){ stareText = d.text_repornire_receptor || (d.repornire_receptor ? T.repornesteReceptorNota : T.repornesteNota); }
  $("mesaj").textContent = rr ? "" : stareText;
  if(rr){ arataRapid(rr); } else { $("rapidCard").className = "card ascuns"; }
  // butonul de actualizare rapida si nota lui, numai cand se poate porni
  var rapid = !lucreaza && !d.repornire && !d.rapid;
  $("rapid").className = "principal" + (rapid ? "" : " ascuns");
  $("rapidNota").className = "nota" + (rapid ? "" : " ascuns");
  // 0.7.8 (RPR8): "Repară imaginea", cand se poate porni (si numai cu modulul nou in memorie)
  $("repara").className = rapid && d.poate_repara ? "" : "ascuns";
  $("reparaNota").className = "nota" + (rapid && d.poate_repara ? "" : " ascuns");
  // 0.7.8 (RIA): pe Repornire singura = Nu nota, care promite repornirea singura, se ascunde (treaz se intreaba pe televizor)
  if(d.repornire_singura === false || x.repornire_receptor){ $("rapidNota").className = "nota ascuns"; }
  $("instaleaza").className = "principal" + (!lucreaza && !d.repornire && x.poate_instala ? "" : " ascuns");
  // cat interfata se reporneste singura, nu; cat asteapta o inregistrare, da (repornirea de acum, cu intrebarea de pe
  // televizor)
  $("reporneste").textContent = d.repornire_receptor ? T.repornesteReceptor : T.repornesteInterfata;
  $("reporneste").className = "principal" + (d.repornire && !lucreaza && !(d.rapid && d.rapid_pas === "repornesc" && !(rr && rr.reporneste)) ? "" : " ascuns");
  $("cauta").disabled = lucreaza || d.repornire;
  $("zilnic").textContent = d.zilnic ? "__T_ZILNIC_OPRESTE__" : "__T_ZILNIC_PORNESTE__";
  var singura = d.repornire_singura === true || d.repornire_singura === false;
  $("repornireSingura").textContent = singura ? T.repornireSingura + ": " + (d.repornire_singura ? T.da : T.nu) : "";
  $("repornireSingura").className = singura ? "" : "ascuns";
  var auto = d.automat === true || d.automat === false;
  $("automat").textContent = auto ? T.automat + ": " + (d.automat ? T.da : T.nu) : "";
  $("automat").className = auto ? "" : "ascuns";
  $("jurnal").textContent = (d.jurnal || []).join("\\n");
  if(CEAS){ clearTimeout(CEAS); CEAS = null; }
  var peste = rr && rr.peste ? rr.peste : (lucreaza ? 1500 : 30000);
  if(peste){ CEAS = setTimeout(citeste, peste); }
}
function citeste(){
  cerere("/api/updates").then(function(d){
    if(!d.result){ $("mesaj").textContent = d.message || T.nuRaspunde; return; }
    arata(d);
  }).catch(function(){
    if(!RAPID){ $("mesaj").textContent = T.nuRaspunde; return; }
    // cat reporneste interfata cererile cad: se incearca din nou, cel mult 4 minute
    var r = pasRapid(RAPID, null, Date.now());
    arataRapid(r);
    if(CEAS){ clearTimeout(CEAS); CEAS = null; }
    if(r.peste){ CEAS = setTimeout(citeste, r.peste); }
  });
}
function trimite(cale, date){
  cerere(cale, "POST", date).then(function(d){
    if(d.rezultat){ arata(d); }
    if(d.message){ $("mesaj").textContent = d.message; }
  }).catch(function(){ $("mesaj").textContent = T.nuRaspunde; });
}
$("rapid").addEventListener("click", function(){
  // 0.7.8 (RIA): pe Repornire singura = Nu intrebarea spune ca repornirea se intreaba pe televizor
  var nu = !!(ULTIMA && ULTIMA.repornire_singura === false);
  var plan = ULTIMA && ULTIMA.rezultat;
  if(plan && plan.repornire_receptor){
    if(!confirm(ULTIMA.intrebare_dolby || ULTIMA.intrebare_aceeasi || T.intrebareReceptor.replace("%s", (plan.server || {}).versiune || ""))){ return; }
  } else if(nu ? !confirm(T.rapidIntrebareNu) : !confirm(T.rapidIntrebare)){ return; }
  var inainte = (ULTIMA && ULTIMA.imagine_text) || "";
  cerere("/api/updates-quick", "POST", new URLSearchParams()).then(function(d){
    RAPID = d.result ? {inainte: d.imagine_text || inainte, pas: 1} : null;
    if(d.rezultat){ arata(d); }
    if(d.message){ $("mesaj").textContent = d.message; }
  }).catch(function(){ $("mesaj").textContent = T.nuRaspunde; });
});
$("cauta").addEventListener("click", function(){ RAPID = null; trimite("/api/updates-search", new URLSearchParams()); });
// 0.7.8 (RPR8): "Repară imaginea", un singur pas, fara intrebare
$("repara").addEventListener("click", function(){
  var inainte = (ULTIMA && ULTIMA.imagine_text) || "";
  var veche = (ULTIMA && ULTIMA.reparatie_ultima && ULTIMA.reparatie_ultima.cand) || 0;
  cerere("/api/updates-repair", "POST", new URLSearchParams()).then(function(d){
    RAPID = d.result ? {inainte: d.imagine_text || inainte, pas: 1, repara: true, ultimaVeche: veche} : null;
    if(d.rezultat){ arata(d); }
    if(d.message){ $("mesaj").textContent = d.message; }
  }).catch(function(){ $("mesaj").textContent = T.nuRaspunde; });
});
$("instaleaza").addEventListener("click", function(){
  var s = (ULTIMA && ULTIMA.rezultat && ULTIMA.rezultat.server) || {};
  var cuReceptor = !!(ULTIMA && ULTIMA.rezultat && ULTIMA.rezultat.repornire_receptor);
  if(!confirm((ULTIMA && (ULTIMA.intrebare_dolby || ULTIMA.intrebare_aceeasi)) || (cuReceptor ? T.intrebareReceptor : T.intrebare).replace("%s", s.versiune || ""))){ return; }
  RAPID = null;
  var q = new URLSearchParams(); q.set("actualizare", String(s.actualizare));
  trimite("/api/updates-install", q);
});
$("reporneste").addEventListener("click", function(){ trimite("/api/updates-restart", new URLSearchParams()); });
$("repornireSingura").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("repornire_singura", ULTIMA && ULTIMA.repornire_singura ? "0" : "1");
  trimite("/api/updates-auto-restart", q);
});
$("automat").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("automat", ULTIMA && ULTIMA.automat ? "0" : "1");
  trimite("/api/updates-automatic", q);
});
$("anuntImportant").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("actiune", "setare"); q.set("pornit", ULTIMA && ULTIMA.anunt_important ? "0" : "1");
  trimite("/api/updates-announcement", q);
});
function raspundeAnunt(actiune){
  var q = new URLSearchParams(); q.set("actiune", actiune); q.set("cheie", (ULTIMA && ULTIMA.anunt || {}).cheie || "");
  trimite("/api/updates-announcement", q);
}
$("anuntAcum").addEventListener("click", function(){ raspundeAnunt("instaleaza"); });
$("anuntAmanare").addEventListener("click", function(){ raspundeAnunt("amanare"); });
$("zilnic").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("zilnic", ULTIMA && ULTIMA.zilnic ? "0" : "1");
  trimite("/api/updates-daily", q);
});
$("mesaj").textContent = T.citeste;
citeste();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use."""
	return text


TEXTE_PAGINA = {
	"html": (
	),
	"js": (
		N_("browser deconectat"),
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
