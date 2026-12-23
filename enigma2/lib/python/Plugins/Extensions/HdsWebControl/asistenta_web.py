# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# asistenta_web.py: Remote assistance in the web interface (HdsWebControl), the pair of the screen on the receiver
# (Screens/HdsAsistenta.py), for anyone. Same state, same texts, and same log, from Components/HdsAsistenta.py;
# in the web menu, it is the /assistance row in Settings (data/menu.xml). The home page has the "How
# long" list (the five durations, A.alegeriDurata, 2 hours selected at opening), the short row (A.TEXT_SCURT), the "Terms and
# conditions" link (full text, A.textTermeni, in a window over the page), and the Start button, which starts with the chosen
# duration. Once started, the page shows until it is turned off, the "Change duration" list (the same five; choosing one
# changes it on the spot, calculated from now, pair of the Green button on the receiver), the Stop button, and the log; below
# the "until", always, the phrase that the page can be closed and the receiver used as usual (iesireNota, pair of the EXIT
# row on the receiver), and the log remains scrolled to the last line as long as the user does not scroll up to read. Stop
# asks first, on the page, "Stop assistance?" (No with focus / "Yes, stop"), pair of the question from the Red button on the
# receiver (RCF, 15-16.11.2026: on TV, Red "Stop" stays after Start instead of "Back" and stopped three sessions by
# mistake); the Stop link in the top bar of other pages leads here, with the question open (/assistance#opreste). The session code
# is not sent to the browser: it remains internal, between the receiver, server, and team. When the team has sent conclusions (op
# "conclusions"), the page shows them below the log, and after stopping: "What I found and what I did", the text and thanks
# (A.stareConcluzii). As long as the copy of the settings made when the team entered exists (A.stareCopie, even after stopping),
# the page shows its date and time and the "Restore previous settings" button, pair of the Blue button on the receiver: a
# in-page question (same as "Copy settings", with No / Yes, restore; without browser window, like the rest of the page), then
# the request and interface restart, like /api/settings-backup-set; the session does not stop. Start runs immediately
# from any browser accepted by the local gate, with terms checked. Does not require pairing
# with the code on the TV. HdsAsistentaSemn.pornesteWeb notifies the receiver that it started from
# the web, without requiring a press there. The outside remains rejected by the common gate. Stopping
# works from any accepted browser. As long as assistance is active, web pages have a bar at
# the top (bandaWeb, placed by meniu_comun_web.page), with the Stop link to the in-page question and, below, the team's last
# message from the last few minutes (A.ultimulMesaj); the /assistance page has it in the log, in full.
#
# Routes (common gateway meniu_comun_web; anything that changes requires, with cookie, POST
#   and CSRF header): GET /api/assistance state, until it is running, last lines from log (no code), team's
#                                  latest conclusions
#   GET /api/assistance-catalog list of operations in receiver language
#   POST /api/assistance-submit?accept=1&durata=M Start, with chosen duration (minutes, one of A.DURATE_MIN; missing:
#                                       2 hours); running assistance is always complete
#   (level B) POST /api/assistance-duration?durata=M "Change duration": current session duration, calculated now
#   (A.schimbaDurata) POST /api/assistance-stop
#   stops POST /api/assistance-restore "Put back as it was": requests restoration of assistance copy and
#                                       restarts interface
#   (A.cerePunereaInapoi) POST /api/assistance-reply?id=N&varianta=I human's answer to team's question (op "question",
#                                       0.7.7), TV window pair: same question, same variants, as buttons in page;
#                                       first answer (TV or web) closes it everywhere (A.raspundeIntrebare) POST
#   /api/assistance-wake FAJ1612L (AS1032): wakes the receiver from standby (the button under the note "the
#                                       assistance is shown on the TV; turn the receiver on"); the click is the consent
#   POST /api/assistance-reply?id=N&text=T written answer (0.7.8, question with "*"): field and "Submit" in page
#                                       TV keyboard pair (A.raspundeIntrebareText) GET
#   /assistance page File imports
# nothing from enigma2 on load: PC probes provide their module (A)

def N_(text):
	"""Marker for xgettext (--keyword=N_): texts are translated upon use."""
	return text


def _t(text):
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _a(A=None):
	if A is not None:
		return A
	from Components import HdsAsistenta
	return HdsAsistenta


def _internetDisponibil(A):
	return callable(getattr(A, "asteaptaInternet", None)) and \
		callable(getattr(A, "salveazaAsteaptaInternet", None)) and hasattr(A, "TEXT_OPTIUNE_INTERNET")


def stare(request=None, A=None, B=None):
	"""Status for the page (and for the bar): without the session code, which remains internal."""
	A = _a(A)
	s = A.stare()
	return {"result": True, "stare": s.get("stare"), "disponibil": s.get("disponibil"),
		"eroare_pornire": s.get("eroare_pornire") or "",
		"incheiere": s.get("incheiere") or "",
		"setari_internet": "/network" if s.get("eroare_pornire") else "",
		"ramas_s": s.get("ramas_s", 0),
		"jurnal": [s[k] for k in ("text_actualizari", "diagnostic_retea") if s.get(k)] + s.get("jurnal", []),
		"nivel": s.get("nivel"),
		"durata_implicita": s.get("durata_implicita"),
		"internet_disponibil": _internetDisponibil(A),
		"asteapta_internet": A.asteaptaInternet() if _internetDisponibil(A) else False,
		# session duration from now (minutes, 0 = permanent; None when stopped) and the five choices, with their text
		"durata": s.get("durata"),
		"alegeri_durata": [{"min": m, "text": t} for m, t in (s.get("alegeri_durata") or [])],
		# until time, translated ("Started until DD.MM, HH:MM." / "Started, without end; ...")
		"permanent": bool(s.get("permanent")), "pana_text": s.get("pana_text") or "",
		# what the team is doing now, like on the TV bar ("working now" / "finished..." / "")
		"activitate": s.get("activitate") or "",
		"concluzii": _concluzii(A),
		# backup for "Restore previous settings" ({"data_text", "text", "intrebare"}) or None
		"copie": s.get("copie"),
		# team's question awaiting response ({"id", "text", "variante", "ramas_s", "scris"}) or None (op
		# "intrebare"; "scris": can also be answered with text, 0.7.8)
		"intrebare": s.get("intrebare"),
		# AST8: while running, like on TV at EXIT: works in the background, user can watch TV ("" when stopped)
		"fundal": _fundal(s),
		# RUA1312A: receiver in Russia: VPN advice, already translated (menu language + Russian), below Start and while running; "" otherwise
		"vpn_rusia": _vpnRusia(),
		# FAJ1612L (AS1032): receiver in standby: the page says the assistance is shown on the TV and offers to wake it
		"standby": _inStandby()}


def _inStandby(Standby=None):
	"""The receiver is in standby (Screens.Standby.inStandby); False on any error."""
	try:
		if Standby is None:
			from Screens import Standby
		return Standby.inStandby is not None
	except Exception:
		return False


TEXT_APRINS = N_("Receptorul se aprinde; asistența apare pe televizor.")
TEXT_DEJA_APRINS = N_("Receptorul e deja aprins.")


def aprinde(A=None, Standby=None):
	"""POST /api/assistance-wake (FAJ1612L): leaves standby, like the Power key; the web request runs on the enigma2
	thread (e2reactor), as in aplicatii_web.iesiStandby."""
	try:
		if Standby is None:
			from Screens import Standby
		ecran = Standby.inStandby
	except Exception:
		ecran = None
	if ecran is None:
		rez = stare(None, A)
		rez.update({"result": True, "message": _t(TEXT_DEJA_APRINS)})
		return rez
	ecran.Power()
	rez = stare(None, A)
	rez.update({"result": True, "message": _t(TEXT_APRINS), "standby": False})
	return rez


def _vpnRusia():
	"""VPN advice (Components/HdsAsistentaRusia.textVpn) when the receiver appears to be in Russia, otherwise ""."""
	try:
		from Components import HdsAsistentaRusia as Rusia
		return Rusia.textVpn() if Rusia.inRusia() else ""
	except Exception:
		return ""


def _fundal(s):
	"""Row "Assistance is working..." (Screens/HdsAsistentaSemn.textIesire) while assistance is running, otherwise ""."""
	if s.get("stare") in (None, "", "oprit") or not s.get("disponibil", True):
		return ""
	try:
		from Screens import HdsAsistentaSemn as Semn
		return Semn.textIesire()
	except Exception:
		return ""


def _concluzii(A):
	"""Team's last conclusions ({"text", "ora_text"}) or None; an old module without them returns None."""
	try:
		return A.stareConcluzii()
	except Exception:
		return None


def catalog(A=None):
	A = _a(A)
	try:
		from Components import HdsAsistentaCatalog as C
		return {"result": True, "operatii": [{"op": op, "grup": _t(grup), "fel": fel, "text": _t(text)}
			for (op, grup, fel, text) in C.pentru_afisare()]}
	except Exception as e:
		return {"result": False, "message": _t("Nu pot citi catalogul: %s") % e}


def cere(argumente, A=None, B=None, de_incredere=False):
	"""Start from the page, with chosen duration (duration argument, minutes; missing: 2 hours). Trusted browser: starts immediately;
	otherwise opens the home page on the receiver, with the same duration on the "How long" row."""
	A = _a(A)
	kw = {"durata_min": argumente["durata"]} if (argumente or {}).get("durata") else {}
	try:
		from Screens import HdsAsistentaSemn as Semn
		from .meniu_comun_web import sesiune
		if de_incredere:
			if "asteapta_internet" in (argumente or {}) and _internetDisponibil(A):
				A.salveazaAsteaptaInternet(argumente["asteapta_internet"] == "1")
			reusit, mesaj = Semn.pornesteWeb(sesiune(), **kw)
		else:
			reusit, mesaj = Semn.cerereWeb(sesiune(), **kw)
	except Exception as e:
		reusit, mesaj = False, _t("Eroare pe receptor: %s") % e
	rez = stare(None, A)
	rez.update({"result": bool(reusit) and not bool(rez["eroare_pornire"]),
		"message": rez["eroare_pornire"] or mesaj})
	return rez


def opreste(A=None):
	A = _a(A)
	reusit, mesaj = A.opreste("de om (web)")
	rez = stare(None, A)
	rez.update({"result": bool(reusit), "message": mesaj})
	return rez


def schimbaDurata(argumente, A=None):
	"""POST /api/assistance-duration: "Change duration" from the page (Green pair on the started assistance screen), immediately, without
	question; the message is the new "Started until ..."."""
	A = _a(A)
	reusit, mesaj = A.schimbaDurata((argumente or {}).get("durata"), "web")
	rez = stare(None, A)
	rez.update({"result": bool(reusit), "message": mesaj})
	return rez


def raspunde(argumente, A=None):
	"""POST /api/assistance-reply: user's response to the team's question, from the page: variant index or (0.7.8,
	question with "*") written text; an already closed question (response from TV, time passed) no longer receives
	anything."""
	A = _a(A)
	try:
		ordine = int(argumente["ciorna_seq"]) if "ciorna_seq" in argumente else None
		if argumente.get("scrie") == "1":
			ok = A.incepeScrisul(int(argumente.get("id", "")), "web", argumente.get("text"), ordine)
		elif argumente.get("scrie") == "0":
			if "text" in argumente and hasattr(A, "retineTextInceput"):
				if A.retineTextInceput(int(argumente.get("id", "")), argumente["text"], "web"):
					ses = A.sesiune()
					if callable(getattr(ses, "_scrie_stare", None)):
						ses._scrie_stare()
			ok = A.gataScrisul(int(argumente.get("id", "")), "web", ordine)
		elif "text" in argumente:
			ok = A.raspundeIntrebareText(int(argumente.get("id", "")), argumente.get("text", ""), "web")
			A.gataScrisul(int(argumente.get("id", "")), "web")
		else:
			ok = A.raspundeIntrebare(int(argumente.get("id", "")), int(argumente.get("varianta", "")), "web")
	except (TypeError, ValueError, AttributeError):
		ok = False
	rez = stare(None, A)
	rez.update({"result": bool(ok), "message": "" if ok else _t(getattr(A, "TEXT_INTREBARE_INCHISA", ""))})
	return rez


# how many bytes of the written text sent by the page are read (200 characters, at most 4 bytes each in UTF-8)
RASPUNS_TEXT_OCTETI = 800


def _argumenteRaspuns(request):
	"""Response arguments: id and variant, digits only; written text (0.7.8), from UTF-8,
	full (A.raspundeIntrebareText cleans it: one line, at most 200 characters)."""
	args = getattr(request, "args", None) or {}
	rez = {}
	for nume in ("id", "varianta", "scrie", "ciorna_seq"):
		valori = args.get(nume.encode("ascii"))
		if valori:
			v = valori[0]
			if isinstance(v, bytes):
				v = v.decode("ascii", "replace")
			rez[nume] = v if str(v).isdigit() else ""
	valori = args.get(b"text")
	if valori:
		v = valori[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "ignore")
		rez["text"] = str(v)
	return rez


def scriereSecret(C=None):
	"""Writing on the receiver is available even with assistance started."""
	return {"result": True, "permisa": True, "message": ""}


def protejeazaScrierea(text):
	"""The page does not add write stops due to assistance."""
	return text


SCRIPT_SCRIERE_SECRET = ""


def _sesiuneEnigma():
	try:
		from .meniu_comun_web import sesiune
		return sesiune()
	except Exception:
		return None


def puneInapoi(A=None, sesiune=None):
	"""POST /api/assistance-restore ("Restore previous settings"): request to restore the backup made when the team
	entered (A.cerePunereaInapoi), then interface restart, like /api/settings-backup-set; enigma2.sh restores the backup
	before the interface starts. The assistance session does not stop. session: enigma2 session (tests provide one)."""
	A = _a(A)
	if sesiune is None:
		sesiune = _sesiuneEnigma()
	if sesiune is None:
		rez = stare(None, A)
		rez.update({"result": False, "message": _t("Interfața nu este gata pentru repornire.")})
		return rez
	ok, mesaj = A.cerePunereaInapoi()
	rez = stare(None, A)
	if not ok:
		rez.update({"result": False, "message": mesaj})
		return rez
	from Screens.Standby import TryQuitMainloop
	sesiune.open(TryQuitMainloop, 3)
	rez.update({"result": True,
		"message": _t("Interfața repornește și pune la loc copia. Pagina se reîncarcă singură.")})
	return rez


# web bar "Stop" link: no longer stops immediately (RCF, 15-16.11.2026), leads to /assistance with the "Stop assistance?"
# question open (#opreste; No with focus, "Yes, stop"), like on the receiver; page token (CFG.jeton), when it
# exists, continues
_OPRESTE_BANDA = ("var c=window.CFG||{};"
	"location.href='/assistance'+(c.jeton?'?token='+encodeURIComponent(c.jeton):'')+'#opreste';return false;")


def bandaWeb(A=None):
	"""Bar placed at the top of web pages while assistance is active (HTML ready, translated), or "" when not: that it is started
	and until when ("until DD.MM, HH:MM" / "without end") and the Stop link, to the assistance page question."""
	import html as _html
	try:
		A = _a(A)
		ses = A.sesiune()
		if ses is None or not ses.activa():
			return ""
		text = A.textPana(ses, banda=True)
		try:
			# what the team is doing now, like on the TV bar (an old module without textActivitate: only until)
			text = A.textActivitate(ses) or text
		except Exception:
			pass
		mesaj = ""
		try:
			# team's last message (op "mesaj", from the last few minutes), like its TV window: on any page
			m = A.ultimulMesaj()
			if m and m.get("text"):
				# MSG1412A: from 0.8.2 the message has up to 2000 characters, with lines: its box scrolls (at
				# most ~6 lines on the bar), lines remain, and Arabic is written right-to-left (dir=auto)
				mesaj = ('<div dir="auto" style="font-weight:400;margin-top:4px;white-space:pre-wrap;'
					'word-break:break-word;max-height:9em;overflow-y:auto;text-align:start;">%s</div>') % _html.escape(
					"%s %s" % (_t("Mesaj de la HD Satelit:"), m["text"]))
		except Exception:
			pass
	except Exception:
		return ""
	return ('<div role="status" style="background:#c0392b;color:#fff;padding:8px 14px;text-align:center;'
		'font:600 .95rem system-ui,sans-serif;">%s · <a href="/assistance#opreste" onclick="%s" style="color:#fff;">%s</a>'
		'%s</div>' % (_html.escape(text), _html.escape(_OPRESTE_BANDA, quote=True), _html.escape(_t("Oprește")), mesaj))


def _argumente(request):
	"""Start and "Change duration" arguments: accept and duration (minutes)."""
	args = getattr(request, "args", None) or {}
	rez = {}
	for nume in ("accept", "durata"):
		valori = args.get(nume.encode("ascii"))
		if valori:
			v = valori[0]
			if isinstance(v, bytes):
				v = v.decode("utf-8", "replace")
			rez[nume] = v
	return rez


def rute(baza, resource, A=None):
	class StareResource(baza):
		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(request, A))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class CatalogResource(baza):
		def render_GET(self, request):
			try:
				return self._raspunde(request, catalog(A))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class CereResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				# Common gateway checked the local network and request; Start no longer asks for the TV code.
				return self._raspunde(request, cere(_argumente(request), A, de_incredere=True))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)

	class OpresteResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, opreste(A))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)

	class DurataResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, schimbaDurata(_argumente(request), A))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class PuneInapoiResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, puneInapoi(A))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class AprindeResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, aprinde(A))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class RaspundeResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, raspunde(_argumenteRaspuns(request), A))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class PaginaResource(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			from .meniu_comun_web import pagina as poarta
			return poarta(request, pagina_text)

	api = {
		b"assistance": StareResource(),
		b"assistance-catalog": CatalogResource(),
		b"assistance-submit": CereResource(),
		b"assistance-stop": OpresteResource(),
		b"assistance-duration": DurataResource(),
		b"assistance-restore": PuneInapoiResource(),
		b"assistance-reply": RaspundeResource(),
		b"assistance-wake": AprindeResource(),
	}
	return api, {b"assistance": PaginaResource()}


def _drumMeniu(A=None):
	try:
		return _a(A).drumMeniu()
	except Exception:
		return "Meniu > Setări > Asistență de la distanță"


def _termeni(A=None):
	"""Full terms and conditions (A.textTermeni), as HTML paragraphs for the window over the page."""
	import html as _html
	try:
		text = _a(A).textTermeni()
	except Exception:
		return ""
	return "".join("<p>%s</p>" % _html.escape(p) for p in text.split("\n\n") if p.strip())


def pagina_text(stil, config_pagina, A=None):
	return (_traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__", config_pagina)
		.replace("__TERMENI__", _termeni(A)))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Asistență de la distanță</title>
<style>__STIL_COMUN__
  main{max-width:820px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .scurt{line-height:1.5;margin:0 0 14px;}
  .bifa{display:flex;gap:10px;align-items:center;margin:0 0 16px;cursor:pointer;line-height:1.4;}
  .bifa input{width:22px;height:22px;margin:0;flex:none;accent-color:#46B06A;}
  .bifa a{color:inherit;text-decoration:underline;}
  .jurnal{font-family:monospace;font-size:.82rem;line-height:1.45;white-space:pre-wrap;word-break:break-word;color:var(--text-slab);margin:0;max-height:360px;overflow:auto;}
  button{min-height:44px;padding:8px 22px;border-radius:8px;border:0;color:#fff;font:inherit;font-weight:600;cursor:pointer;}
  .verde{background:#2e8b4e;}
  .rosu{background:#c0392b;}
  .gri{background:#3a4255;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.2em;white-space:pre-wrap;}
  .eroare{color:#ffb4a8;}
  .nota{color:var(--text-slab);font-size:.85rem;line-height:1.45;}
  .pana{font-weight:600;margin:0 0 12px;}
  .durata{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:0 0 14px;}
  .durata select{min-width:180px;}
  .fereastra{position:fixed;inset:0;background:rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center;padding:16px;z-index:50;}
  .fereastra .card{max-width:760px;width:100%;max-height:86vh;display:flex;flex-direction:column;margin:0;}
  .fereastra h2{font-size:1.1rem;margin:0 0 10px;}
  .fereastra .termeni{overflow:auto;flex:1;margin:0 0 12px;}
  .fereastra .termeni p{font-size:.9rem;line-height:1.5;margin:0 0 8px;}
  .intrebare{background:#1b2130;border:1px solid var(--bordura);border-radius:8px;padding:10px;margin-top:10px;line-height:1.45;}
  .intrebare p{margin:0 0 10px;}
  .intrebare button{margin:0 8px 0 0;}
  .scris{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 8px;}
  .scris input{flex:1 1 220px;min-width:0;}
  .concluzii h2{font-size:1.1rem;margin:0 0 6px;}
  .concluzii .text{white-space:pre-wrap;word-break:break-word;line-height:1.5;margin:0 0 10px;}
  .echipa{border-color:#e0a030;}
  .echipa h2{font-size:1.1rem;margin:0 0 8px;}
  .echipa .text{white-space:pre-wrap;word-break:break-word;line-height:1.5;margin:0 0 12px;}
  /* MSG1412A: intrebarea lunga (pana la 2000 de semne) se deruleaza in caseta ei; variantele raman sub ea */
  #intrebareEchipaText{max-height:50vh;overflow-y:auto;text-align:start;}
  #intrebareCiteste{margin:0 0 8px;}
  .echipa button{margin:0 8px 8px 0;}
  .vpn{white-space:pre-wrap;border-left:3px solid #e0a030;padding:6px 0 6px 10px;}
  .ascuns{display:none;}
</style>
</head>
<body>
<main>
<h1>Asistență de la distanță</h1>
<p class="mesaj" id="incarcare">Se citește starea...</p>
<section class="card ascuns" id="indisponibil">
  <p>Funcția nu e disponibilă pe această imagine.</p>
</section>
<section class="card ascuns" id="pornire">
  <p class="mesaj ascuns" id="incheiere" role="status"></p>
  <p class="durata"><label for="durata">Cât timp</label><select id="durata"></select></p>
  <label class="bifa" id="optiuneInternet"><input type="checkbox" id="asteaptaInternet">Wait up to five minutes for internet when starting assistance</label>
  <p class="scurt">Echipa HD Satelit vede ecranele, setările și imaginea canalului și poate controla receptorul prin toate meniurile. Poți opri oricând.</p>
  <p><a href="#" id="termeni">Termenii și condițiile</a></p>
  <p class="nota vpn ascuns" id="vpnPornire"></p>
  <button class="verde" id="porneste">Start</button>
  <p class="mesaj" id="mesaj"></p>
  <p class="ascuns" id="internet"><a id="setariInternet" href="/network">Setările de internet</a></p>
</section>
<section class="card ascuns" id="standby" role="status">
  <p class="pana">Asistența se vede pe televizor: aprinde receptorul. Până atunci, întrebările și mesajele echipei apar și aici.</p>
  <button class="verde" type="button" id="aprinde">Aprinde receptorul</button>
  <p class="mesaj" id="mesajStandby"></p>
</section>
<section class="card echipa ascuns" id="intrebareEchipa" role="alertdialog" aria-labelledby="intrebareTitlu">
  <h2 id="intrebareTitlu">Întrebare de la HD Satelit</h2>
  <p class="text" id="intrebareEchipaText" dir="auto" tabindex="0"></p>
  <p class="nota ascuns" id="intrebareCiteste">Citește tot textul (derulează până jos), apoi alege răspunsul.</p>
  <div id="intrebareVariante"></div>
  <div class="scris ascuns" id="intrebareScris"><input type="text" id="raspunsScris" maxlength="200" autocomplete="off" placeholder="Scrie răspunsul" aria-label="Scrie răspunsul"><button class="verde" type="button" id="trimiteRaspuns">Trimite</button></div>
  <p class="mesaj" id="mesajIntrebare"></p>
</section>
<section class="card ascuns" id="pornita">
  <p class="pana" id="activitate" role="status"></p>
  <p class="pana" id="stare"></p>
  <p class="nota" id="iesireNota">Poți închide pagina și folosi receptorul ca de obicei; asistența rămâne pornită. Pe receptor o găsești în __DRUM_MENIU__.</p>
  <p class="nota ascuns" id="conectatNota">Echipa se uită imediat ce poate.</p>
  <p class="nota ascuns" id="fundal"></p>
  <p class="nota vpn ascuns" id="vpnPornita"></p>
  <p class="durata ascuns" id="randDurata"><label for="durataNoua">Schimbă durata</label><select id="durataNoua"></select></p>
  <p class="mesaj" id="mesajDurata"></p>
  <button class="rosu" id="opreste">Oprește</button>
  <div class="intrebare ascuns" id="intrebareOprire"><p>Oprești asistența?</p>
    <button class="gri" id="oprireNu">Nu</button>
    <button class="rosu" id="oprireDa">Da, opresc</button>
  </div>
  <p class="mesaj" id="mesajOprire"></p>
  <p class="nota ascuns" id="asteptare">Te anunțăm când intrăm. Poți folosi receptorul între timp.</p>
  <p class="nota ascuns" id="asteptareNuOpri">Dacă nu intrăm imediat, las-o pornită măcar 30 de minute: poate ajutăm pe altcineva chiar acum.</p>
  <p class="nota">Jurnalul asistenței</p>
  <pre class="jurnal" id="jurnal"></pre>
</section>
<section class="card ascuns" id="copie">
  <p class="pana" id="copieText"></p>
  <p class="nota">Copia se face singură când intră echipa, înainte de orice schimbare. Butonul pune la loc canalele, setările și rețeaua de atunci; interfața repornește.</p>
  <button class="gri" id="puneInapoi">Pune înapoi cum era</button>
  <div class="intrebare ascuns" id="intrebareCopie"><p id="intrebareText"></p>
    <button class="gri" id="copieNu">Nu</button>
    <button class="rosu" id="copieDa">Da, pune la loc</button>
  </div>
  <p class="mesaj" id="mesajCopie"></p>
</section>
<section class="card concluzii ascuns" id="concluzii">
  <h2>Ce am găsit și ce am făcut</h2>
  <p class="nota" id="concluziiOra"></p>
  <p class="text" id="concluziiText"></p>
  <p class="nota">Mulțumim că ne-ai lăsat să te ajutăm.</p>
</section>
</main>
<div class="fereastra ascuns" id="fereastra" role="dialog" aria-modal="true" aria-labelledby="titluTermeni">
  <div class="card">
    <h2 id="titluTermeni">Termenii și condițiile</h2>
    <div class="termeni">__TERMENI__</div>
    <div><button class="gri" id="inchide">Închide</button></div>
  </div>
</div>
<script>
var CFG = __CONFIG__;
function $(id){ return document.getElementById(id); }
function adresa(cale){ if(!CFG.jeton){ return cale; } return cale + (cale.indexOf("?")===-1?"?":"&") + "token=" + encodeURIComponent(CFG.jeton); }
function cerere(cale, metoda, date){
  var o = {method: metoda||"GET", cache:"no-store", credentials:"same-origin", headers:{}};
  if(CFG.csrf){ o.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){ o.headers["Content-Type"]="application/x-www-form-urlencoded"; o.body = date.toString(); }
  return fetch(adresa(cale), o).then(function(r){ return r.json().catch(function(){ return {result:false, message:"HTTP "+r.status}; }); });
}
function mesaj(id,t,e){ var m=$(id); m.textContent=t||""; m.classList.toggle("eroare",!!e); }
function nuRaspunde(){ return "Receptorul nu răspunde."; }
var copiaInapoi = null;
// "Cât timp" (pornire) si "Schimbă durata" (pornita): cele cinci durate, puse o data din stare (textele vin traduse de pe
// receptor); lista de pornire are 2 ore aleasa la deschidere, cea de schimbare urmeaza durata sesiunii cand se schimba
var durateFacute = false, durataVazuta;
function puneDurate(d){
  var lista = d.alegeri_durata || [];
  if(durateFacute || !lista.length){ return; }
  durateFacute = true;
  ["durata","durataNoua"].forEach(function(id){ var s=$(id);
    lista.forEach(function(a){ var o=document.createElement("option"); o.value=String(a.min); o.textContent=a.text; s.appendChild(o); }); });
  $("durata").value = String(d.durata_implicita || lista[0].min);
}
function arataDurata(d, activa){
  $("randDurata").classList.toggle("ascuns", !activa || d.stare==="se-opreste" || !durateFacute);
  if(!activa){ durataVazuta = undefined; return; }
  if(d.durata === durataVazuta){ return; }
  durataVazuta = d.durata;
  var s = $("durataNoua"); s.value = String(d.durata);
  if(s.value !== String(d.durata)){ s.selectedIndex = -1; }
}
var eroarePornireVazuta = "";
var startCuFocus = false;
// deschisa din banda de sus a altei pagini (/assistance#opreste): intrebarea opririi se arata singura, cand starea spune
// ca asistenta merge
var cereOprirea = location.hash === "#opreste";
function intreabaOprirea(){ $("intrebareOprire").classList.remove("ascuns"); $("oprireNu").focus(); }
// banda de sus e si pe pagina asta: linkul ei schimba numai #opreste, fara reincarcare
window.addEventListener("hashchange", function(){ if(location.hash === "#opreste"){ cereOprirea = true; citeste(); } });
var internetSetareVazuta=false;
function arata(d){
  $("optiuneInternet").classList.toggle("ascuns", d.internet_disponibil===false);
  if(!internetSetareVazuta && typeof d.asteapta_internet==="boolean"){ $("asteaptaInternet").checked=d.asteapta_internet; internetSetareVazuta=true; }
  var activa = !!d.stare && d.stare!=="oprit";
  $("indisponibil").classList.toggle("ascuns", !!d.disponibil || activa);
  $("pornire").classList.toggle("ascuns", activa || !d.disponibil);
  if($("incheiere").textContent !== (d.incheiere || "")){ $("incheiere").textContent = d.incheiere || ""; }
  $("incheiere").classList.toggle("ascuns", !d.incheiere);
  // randul 170 (perechea OK-ului de pe receptor): prima data cand se vede pagina de pornire, Start primeste focusul,
  // deci Enter (sau OK din telecomanda navigatorului) porneste asistenta dintr-un pas; nu fura focusul altui camp
  if(!activa && d.disponibil && !d.incheiere && !startCuFocus){ startCuFocus = true;
    if(!document.activeElement || document.activeElement===document.body){ $("porneste").focus(); } }
  $("pornita").classList.toggle("ascuns", !activa);
  puneDurate(d); arataDurata(d, activa);
  if(!activa){ $("intrebareOprire").classList.add("ascuns"); }
  if(cereOprirea){ cereOprirea = false;
    try{ history.replaceState(null, "", location.pathname + location.search); }catch(e){}
    if(activa){ intreabaOprirea(); } }
  if(d.eroare_pornire){ mesaj("mesaj", d.eroare_pornire, true); }
  else if(eroarePornireVazuta){ mesaj("mesaj", ""); }
  eroarePornireVazuta = d.eroare_pornire || "";
  $("internet").classList.toggle("ascuns", !d.eroare_pornire);
  $("setariInternet").href = adresa("/network");
  $("stare").textContent = d.pana_text || "";
  $("activitate").textContent = d.activitate || "";
  $("activitate").classList.toggle("ascuns", !d.activitate);
  $("fundal").textContent = d.fundal || ""; $("fundal").classList.toggle("ascuns", !d.fundal);
  // RUA1312A: sfatul cu VPN pentru Rusia (textul vine gata tradus de pe receptor)
  // (sub Start nu se repeta cand eroarea de pornire il are deja)
  var vpnInEroare = !!d.vpn_rusia && (d.eroare_pornire || "").indexOf(d.vpn_rusia) >= 0;
  ["vpnPornire","vpnPornita"].forEach(function(id){ $(id).textContent = d.vpn_rusia || "";
    $(id).classList.toggle("ascuns", !d.vpn_rusia || (id === "vpnPornire" && vpnInEroare) ||
      (id === "vpnPornita" && d.stare === "conectat")); });
  // conectata si echipa nu lucreaza acum: ca vine (pe receptor randul de stare); ca pagina se poate inchide spune
  // iesireNota, mereu la vedere cat asistenta merge
  $("conectatNota").classList.toggle("ascuns", d.stare!=="conectat" || !!d.activitate);
  $("asteptare").classList.toggle("ascuns", d.stare!=="asteapta");
  $("asteptareNuOpri").classList.toggle("ascuns", d.stare!=="asteapta");
  puneJurnal((d.jurnal||[]).join("\\n") || "Jurnalul e gol.");
  var c = d.concluzii;
  $("concluzii").classList.toggle("ascuns", !(c && c.text));
  if(c && c.text){ $("concluziiText").textContent = c.text; $("concluziiOra").textContent = c.ora_text || ""; }
  arataIntrebarea(activa ? d.intrebare : null);
  // FAJ1612L (AS1032): receiver in standby while the assistance runs: the note and the wake-up button
  $("standby").classList.toggle("ascuns", !(activa && d.standby));
  copiaInapoi = d.copie || null;
  $("copie").classList.toggle("ascuns", !copiaInapoi);
  $("copieText").textContent = copiaInapoi ? (copiaInapoi.text || "") : "";
}
// jurnalul (caseta cu derulare): scris numai cand se schimba; ultimul rand ramane la vedere cat omul e la capat (si la
// deschidere), iar daca a urcat ca sa citeasca, ramane unde citeste pana coboara iar la capat (perechea ecranului de pe
// receptor)
function puneJurnal(text){
  var j = $("jurnal");
  if(j.textContent === text){ return; }
  var laCapat = !j.textContent || j.scrollHeight - j.scrollTop - j.clientHeight < 8;
  j.textContent = text;
  if(laCapat){ j.scrollTop = j.scrollHeight; }
}
// intrebarea echipei (op "intrebare"): aceleasi variante ca pe receptor, ca butoane; primul raspuns o inchide peste tot;
// din 0.7.8 si raspunsul scris (q.scris): campul si Trimite (Enter), ca tastatura de pe receptor; citirea starii la 3 s nu
// atinge campul cat e aceeasi intrebare
var intrebareVazuta = null, intrebareRaspunsLa = 0, intrebareTasteDupa = 0;
var TEXT_SCRIE = $("raspunsScris").placeholder;
function arataIntrebarea(q){
  var are = !!(q && ((q.variante && q.variante.length) || q.scris));
  // dupa un raspuns, randul "Răspunsul a plecat la echipă." ramane cateva secunde, apoi intrebarea pleaca
  if(!are && Date.now() - intrebareRaspunsLa < 4000){ return; }
  $("intrebareEchipa").classList.toggle("ascuns", !are);
  if(!are){ intrebareVazuta = null; return; }
  if(intrebareVazuta === q.id){ return; }
  intrebareVazuta = q.id;
  intrebareTasteDupa = Date.now() + 1500;
  $("intrebareEchipaText").textContent = q.text || "";
  mesaj("mesajIntrebare", "");
  var loc = $("intrebareVariante"); loc.textContent = "";
  (q.variante || []).forEach(function(v, i){
    var b = document.createElement("button"); b.className = "gri"; b.type = "button"; b.textContent = v;
    b.addEventListener("click", function(){ raspundeIntrebarea(q.id, i); });
    loc.appendChild(b);
  });
  $("intrebareScris").classList.toggle("ascuns", !q.scris);
  // intrebarea de inceput (AST8) are eticheta ei pentru campul scris ("Altceva, scriu eu")
  $("raspunsScris").placeholder = q.eticheta_scris || TEXT_SCRIE;
  $("raspunsScris").value = q.text_initial || ""; $("raspunsScris").dir = "auto";
  $("raspunsScris").disabled = false; $("trimiteRaspuns").disabled = false;
  // MSG1412A: textul lung se citeste intai: variantele se aleg dupa ce caseta lui a ajuns jos (tastele deruleaza caseta)
  $("intrebareEchipaText").scrollTop = 0;
  verificaCitirea();
  if(!textCitit()){ $("intrebareEchipaText").focus(); }
  else if(loc.firstChild){ loc.firstChild.focus(); }
  else if(q.scris){ $("raspunsScris").focus(); }
}
function blocheazaRaspunsul(da){
  Array.prototype.forEach.call($("intrebareVariante").children, function(b){ b.disabled = da; });
  $("raspunsScris").disabled = da; $("trimiteRaspuns").disabled = da;
  if(!da){ verificaCitirea(); }
}
// MSG1412A: caseta intrebarii lungi a ajuns jos (sau textul incape): variantele se pot alege
function textCitit(){
  var t = $("intrebareEchipaText");
  return t.scrollHeight - t.scrollTop - t.clientHeight <= 4;
}
function verificaCitirea(){
  if(intrebareVazuta === null || $("raspunsScris").disabled){ return; }
  var gata = textCitit();
  Array.prototype.forEach.call($("intrebareVariante").children, function(b){ b.disabled = !gata; });
  $("intrebareCiteste").classList.toggle("ascuns", gata);
}
$("intrebareEchipaText").addEventListener("scroll", verificaCitirea);
window.addEventListener("resize", verificaCitirea);
function trimiteRaspunsul(q){
  if(Date.now() < intrebareTasteDupa){ return; }
  gataScrisulWeb();
  blocheazaRaspunsul(true);
  cerere("/api/assistance-reply","POST",q).then(function(d){
    intrebareRaspunsLa = Date.now();
    mesaj("mesajIntrebare", d.result ? "Răspunsul a plecat la echipă." : (d.message || nuRaspunde()), !d.result);
  }).catch(function(){ mesaj("mesajIntrebare", nuRaspunde(), true); blocheazaRaspunsul(false); });
}
function raspundeIntrebarea(id, i){
  var q=new URLSearchParams(); q.set("id", String(id)); q.set("varianta", String(i));
  trimiteRaspunsul(q);
}
function raspundeScris(){
  var t = ($("raspunsScris").value || "").trim();
  if(!t || intrebareVazuta === null){ $("raspunsScris").focus(); return; }
  var q=new URLSearchParams(); q.set("id", String(intrebareVazuta)); q.set("text", t);
  trimiteRaspunsul(q);
}
$("trimiteRaspuns").addEventListener("click", raspundeScris);
var ultimaTastaScris = 0;
var scrisActiv = false;
var scrisInCurs = Promise.resolve();
var ordineCiorna = 0;
function gataScrisulWeb(){
  if(!scrisActiv || intrebareVazuta === null){ return scrisInCurs; }
  scrisActiv = false; ultimaTastaScris = 0;
  var q=new URLSearchParams(); q.set("id", String(intrebareVazuta)); q.set("scrie", "0");
  q.set("text", $("raspunsScris").value || "");
  q.set("ciorna_seq", String(++ordineCiorna));
  var o = {method: "POST", credentials: "same-origin", keepalive: true,
    headers: {"Content-Type": "application/x-www-form-urlencoded"}, body: q.toString()};
  if(CFG.csrf){ o.headers["X-HDS-CSRF"] = CFG.csrf; }
  scrisInCurs = fetch(adresa("/api/assistance-reply"), o).catch(function(){});
  return scrisInCurs;
}
window.addEventListener("pagehide", gataScrisulWeb);
window.addEventListener("beforeunload", gataScrisulWeb);
function prelungesteScrisul(e){
  if(intrebareVazuta === null || (scrisActiv && Date.now() - ultimaTastaScris < 10000 && !(e && e.type === "input"))){ return; }
  scrisActiv = true;
  ultimaTastaScris = Date.now();
  var q=new URLSearchParams(); q.set("id", String(intrebareVazuta)); q.set("scrie", "1");
  q.set("text", $("raspunsScris").value);
  q.set("ciorna_seq", String(++ordineCiorna));
  cerere("/api/assistance-reply","POST",q).catch(function(){});
}
$("raspunsScris").addEventListener("input", prelungesteScrisul);
$("raspunsScris").addEventListener("keydown", prelungesteScrisul);
$("raspunsScris").addEventListener("keydown", function(e){ if(e.key==="Enter"){ e.preventDefault(); raspundeScris(); } });
function citeste(){
  return cerere("/api/assistance").then(function(d){
    if(d.result===false){ $("incarcare").textContent = d.message||nuRaspunde(); return; }
    $("incarcare").classList.add("ascuns"); arata(d);
  }).catch(function(){ $("incarcare").textContent=nuRaspunde(); });
}
$("termeni").addEventListener("click", function(e){ e.preventDefault(); e.stopPropagation(); $("fereastra").classList.remove("ascuns"); $("inchide").focus(); });
$("inchide").addEventListener("click", function(){ $("fereastra").classList.add("ascuns"); });
$("fereastra").addEventListener("click", function(e){ if(e.target===$("fereastra")){ $("fereastra").classList.add("ascuns"); } });
document.addEventListener("keydown", function(e){ if(e.key==="Escape"){ $("fereastra").classList.add("ascuns"); } });
$("durataNoua").addEventListener("change", function(){
  var q=new URLSearchParams(); q.set("durata", this.value);
  cerere("/api/assistance-duration","POST",q).then(function(d){ mesaj("mesajDurata", d.message, !d.result); durataVazuta = undefined; arata(d); }).catch(function(){ mesaj("mesajDurata", nuRaspunde(), true); }); });
$("porneste").addEventListener("click", function(){
  var q=new URLSearchParams(); q.set("asteapta_internet", $("asteaptaInternet").checked ? "1" : "0"); q.set("accept","1"); if($("durata").value){ q.set("durata", $("durata").value); }
  mesaj("mesaj", "Se pornește...");
  cerere("/api/assistance-submit","POST",q).then(function(d){ var activa=!!d.stare && d.stare!=="oprit"; mesaj("mesaj", activa ? "" : d.message, !d.result); arata(d); }).catch(function(){ mesaj("mesaj", nuRaspunde(), true); }); });
$("opreste").addEventListener("click", intreabaOprirea);
$("oprireNu").addEventListener("click", function(){ $("intrebareOprire").classList.add("ascuns"); });
$("oprireDa").addEventListener("click", function(){ $("intrebareOprire").classList.add("ascuns");
  mesaj("mesajOprire", "Se oprește...");
  Promise.resolve(gataScrisulWeb()).then(function(){ return cerere("/api/assistance-stop","POST", new URLSearchParams()); }).then(function(d){ mesaj("mesajOprire", d.result ? "" : d.message, !d.result); if(d.result){ mesaj("mesaj", d.message); } arata(d); }).catch(function(){ mesaj("mesajOprire", nuRaspunde(), true); }); });
$("puneInapoi").addEventListener("click", function(){
  if(!copiaInapoi){ return; }
  $("intrebareText").textContent = copiaInapoi.intrebare || "";
  $("intrebareCopie").classList.remove("ascuns"); $("copieNu").focus(); });
$("copieNu").addEventListener("click", function(){ $("intrebareCopie").classList.add("ascuns"); });
$("copieDa").addEventListener("click", function(){
  $("intrebareCopie").classList.add("ascuns");
  mesaj("mesajCopie", "Se cere punerea la loc...");
  cerere("/api/assistance-restore","POST", new URLSearchParams()).then(function(d){ mesaj("mesajCopie", d.message, !d.result); if(d.result){ setTimeout(function(){ location.reload(); }, 20000); } }).catch(function(){ mesaj("mesajCopie", nuRaspunde(), true); }); });
$("aprinde").addEventListener("click", function(){ $("aprinde").disabled = true; mesaj("mesajStandby", "");
  cerere("/api/assistance-wake","POST", new URLSearchParams()).then(function(d){ $("aprinde").disabled = false;
    mesaj("mesajStandby", d.message, !d.result); if(d.result){ arata(d); } })
  .catch(function(){ $("aprinde").disabled = false; mesaj("mesajStandby", nuRaspunde(), true); }); });
citeste(); setInterval(citeste, 3000);
</script>
</body>
</html>
"""


# page screen texts (template and script), as directly written lists: xgettext and tests read them
TEXTE_PAGINA = {
	"html": (
		N_("Asistență de la distanță"),
		N_("Se citește starea..."),
		N_("Funcția nu e disponibilă pe această imagine."),
		N_("Echipa HD Satelit vede ecranele, setările și imaginea canalului și poate controla receptorul prin toate "
			"meniurile. Poți opri oricând."),
		N_("Accept <a href=\"#\" id=\"termeni\">termenii și condițiile</a>"),
		N_("Wait up to five minutes for internet when starting assistance"),
		N_("Cât timp"),
		N_("Schimbă durata"),
		N_("Start"),
		N_("Setările de internet"),
		N_("Oprește"),
		N_("Oprești asistența?"),
		N_("Da, opresc"),
		N_("Poți închide pagina și folosi receptorul ca de obicei; asistența rămâne pornită. Pe receptor o găsești în "
			"__DRUM_MENIU__."),
		N_("Echipa se uită imediat ce poate."),
		N_("Te anunțăm când intrăm. Poți folosi receptorul între timp."),
		N_("Dacă nu intrăm imediat, las-o pornită măcar 30 de minute: poate ajutăm pe altcineva chiar acum."),
		N_("Jurnalul asistenței"),
		N_("Termenii și condițiile"),
		N_("Închide"),
		N_("Copia se face singură când intră echipa, înainte de orice schimbare. Butonul pune la loc canalele, "
			"setările și rețeaua de atunci; interfața repornește."),
		N_("Pune înapoi cum era"),
		N_("Nu"),
		N_("Da, pune la loc"),
		N_("Ce am găsit și ce am făcut"),
		N_("Mulțumim că ne-ai lăsat să te ajutăm."),
		N_("Întrebare de la HD Satelit"),
		N_("Scrie răspunsul"),
		N_("Trimite"),
		N_("Asistența se vede pe televizor: aprinde receptorul. Până atunci, întrebările și mesajele echipei apar și aici."),
		N_("Aprinde receptorul"),
	),
	"js": (
		N_("Receptorul nu răspunde."),
		N_("Jurnalul e gol."),
		N_("Fără bifă, asistența nu pornește."),
		N_("Se pornește..."),
		N_("Se oprește..."),
		N_("Se cere punerea la loc..."),
		N_("Răspunsul a plecat la echipă."),
	),
}


def _traducePagina(sablon, fel="pagina"):
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon.replace("__DRUM_MENIU__", _drumMeniu())
	return traduce(sablon, TEXTE_PAGINA, fel).replace("__DRUM_MENIU__", _drumMeniu())
