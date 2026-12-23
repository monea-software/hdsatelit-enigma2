# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# betatester_web.py: "Beta tester" in the web interface (HdsWebControl).
#
# Any setting on the receiver has a pair in the web
# interface. On TV: Menu > Settings > Beta tester (Screens/HdsBetaTester.py). Here: same agreement (types
# checked by default, each with its row, name and email optional, note checkbox unchecked, "I agree" only with
# it), same tester menu (visible only after enrollment): message, "What I sent", team responses, sent data,
# "What I am sending now", public appearance and account linking, note, exit with deletion. Same logic:
# Components/HdsBetaTester.py.
#
# Routes (common gate of HdsJsonResource; anything that changes something requires, with cookie, POST, same origin
#   and CSRF header): GET /api/beta-tester status, texts, checkboxes, "What I sent", "What I am sending now",
#   responses POST /api/beta-tester-execute?fa=<what> agreement, checkboxes, message, profile, link, link-code,
#                                           profile-status, unlink, responses, exit (two-step exit: step=ask,
#                                           then code=), accept-note (agreement on new note with previous
#                                           choices), note-later (new note bar returns
# tomorrow) As long as the accepted note is older, cadru_web.py puts the announcement bar at the top of any page (bandaNota);
# on /beta-tester, in its place, the new note box with status "Sending is stopped until
#   you accept the new note". GET /api/beta-tester-job?n=<nr> result of a request to the server started by
#   fa (profile, responses) GET /beta-tester page
#
# THREAD: render_GET / render_POST runs on the enigma2 thread; requests to the server run on their thread
# (HdsBetaTester.Request), and the page asks for the result. The file does not import anything from enigma2 upon loading: PC
# tests provide their module (B) and their settings.

import itertools
import json
from html import escape

CAMPURI = ("fa", "nume", "email", "nota", "fel", "text", "ecran", "jurnal", "captura", "nume_public", "cod", "pas",
	"n", "automat", "model_dorit") + ("jurnale", "canale", "sistem", "utilizare", "receptor", "probe")
_LUCRARI = {}
_NUMAR = itertools.count(1)
MAX_LUCRARI = 16


def _t(text):
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _b(B=None):
	if B is not None:
		return B
	from Components import HdsBetaTester
	return HdsBetaTester


def _cont():
	"""My account (Components/HdsContReceptor.py): same texts as on the receiver."""
	from Components import HdsContReceptor
	return HdsContReceptor


def _modulExista(nume):
	"""The page of another image module (tests) is shown only if the module exists."""
	try:
		import importlib.util
		return importlib.util.find_spec(nume) is not None
	except Exception:
		return False


def _mc():
	from . import meniu_comun_web
	return meniu_comun_web


def stare(B=None, b=None):
	"""For GET /api/beta-tester."""
	B = _b(B)
	b = b if b is not None else B.initConfig()
	inscris = B.inscris(b)
	# paused (TODO 1391 b): agreement form with previous choices, and the agreement keeps the identifier
	pauza = not inscris and B.inPauza(b)
	rez = {
		"result": True,
		"inscris": inscris,
		"nota_veche": B.notaVeche(b),
		"pauza": pauza,
		"feluri": [{"fel": f, "eticheta": B.eticheta(f), "rand": B.randScurt(f),
			"bifat": bool(getattr(b, f).value) if (inscris or pauza or B.notaVeche(b)) else True} for f in B.FELURI],
		"antet": _t(B.ANTET_ACORD),
		"bifa_nota": _t(B.BIFA_NOTA),
		"nota_scurta": _t(B.NOTA_SCURTA),
		"adresa_nota": "/beta-tester?nota=1",
		"nume": b.nume.value if (inscris or pauza) else "",
		"email": b.email.value if (inscris or pauza) else "",
		"automat": bool(b.automat.value) if (inscris or pauza or B.notaVeche(b)) else True,
		"automat_eticheta": _t(B.AUTOMAT[0]),
		"automat_rand": _t(B.AUTOMAT[1]),
		"numar": "",
		"randuri": dict((k, _t(v)) for k, v in (B.RANDURI_MENIU if inscris else B.RANDURI_VIZITATOR).items()),
	}
	erori = []

	def sectiune(nume, citeste):
		try:
			rez.update(citeste())
		except Exception as eroare:
			print("[betatester_web] %s: %s" % (nume, eroare))
			erori.append(_t("Secțiunea „%s” nu poate fi încărcată: %s") % (_t(nume), eroare))

	sectiune(N_("Numărul testerilor"), lambda: {"numar": B.randNumar()})

	def server():
		B.ceNumar()
		B.probaServer()
		return {"fara_net": rapoarteQr(B, b) if B.serverFaraRaspuns() else {}}
	sectiune(N_("Starea serverului"), server)
	if B.notaVeche(b):
		rez["nota_noua"] = textNotaNoua(B)
	if pauza:
		rez["pauza_text"] = _t("Beta tester e pe pauză. Cu „Sunt de acord” pornește din nou, cu aceeași înscriere: "
			"numele public și punctele XP rămân.")
	if not inscris:
		rez.update({
			"intrebare": _t(B.INTREBARE),
			"invitatie": _t("Ca beta tester trimiți date anonime care ajută imaginea și poți scrie pe forumul "
				"receptorului."),
		})
		sectiune(N_("Avantajele programului"), lambda: {"avantaje": [[glif, titlu, rand]
			for _cheie, glif, titlu, rand in B.avantaje(existaAvantaje(B))]})
	if inscris:
		rez.update({
			# the saved identifier does not go to the browser, not even with asterisks; it is only set
			"id_pus": bool(b.id.value),
			"id": b.id.value,
			"acord": B.oraLocala(b.acord.value),
			"nota": int(b.nota.value),
			"public": b.public.value,
			# FAF1612P: the model the tester wants to test ("" = this receiver) and the choices of the receiver screen
			"model_dorit": b.model_dorit.value,
			"modele_test": modeleTest(B, b),
			"feluri_mesaj": [[f, _t(B.FELURI_MESAJ_TEXT[f])] for f in B.FELURI_MESAJ],
			"text_id": textIdentificator(B, b),
			"automat_text": _t("(automat în fiecare zi)") if b.automat.value else "",
			"din": _t("Înscris din %s") % dataScurta(B.oraLocala(b.acord.value)),
		})
		sectiune(N_("Ce am trimis"), lambda: {"trimise": [list(r) for r in B.randuriTrimise()],
			"ultima": B.randUltimaTrimitere(), "ultimul": _ultimulDeAfisat(B, b)})

		def raspunsuri():
			noi = B.raspunsuriNoi()
			return {"raspunsuri": B.textRaspunsuri(), "raspunsuri_noi": noi,
				"insigna_raspunsuri": (_t("un răspuns nou") if noi == 1 else _t("%d răspunsuri noi") % noi) if noi else ""}
		sectiune(N_("Răspunsurile echipei"), raspunsuri)
		sectiune(N_("Forumul receptorului"), lambda: {"nume_forum": numeForum(b), "insigna_forum": insignaForum(),
			"forum_verifica": verificaForum(), "legare_forum": B.legareForum(), "email_forum": B.emailForum()})
		sectiune(N_("Probele receptorului"), lambda: {"pagini": [[cale, _t(nume)]
			for cale, nume, modul in PAGINI_ALTE if _paginaArata(cale, modul)]})
		sectiune(N_("Canalul testerilor"), lambda: {"canal_testeri": canalTesteri(B)})
		sectiune(N_("Ecranul curent"), lambda: {"ecran": B.ultimulEcranTitlu()})
	if erori:
		rez["erori_sectiuni"] = erori
	return rez


# pages of other modules, shown in the tester menu only if the module exists (receiver tests; remote
# assistance is for everyone, in Settings: /assistance)
PAGINI_ALTE = (
	("/probe", "Probele receptorului", "Screens.HdsProbe"),
)


def _paginaArata(cale, modul):
	return _modulExista(modul)


def existaAvantaje(B):
	"""Advantages linked to a module, shown only if the module is on the receiver (as on the receiver)."""
	return {
		"canal_testeri": B.modulCanalTesteri() is not None,
		"forum": _modulExista("Screens.HdsForumReceptor"),
	}


def dataScurta(text):
	""""YYYY-MM-DD HH:MM" -> "DD.MM.YYYY"; otherwise the text as is."""
	import re
	m = re.match(r"\A(\d{4})-(\d{2})-(\d{2})", text or "")
	return "%s.%s.%s" % (m.group(3), m.group(2), m.group(1)) if m else (text or "")


def _forum():
	try:
		from Components import HdsForumReceptor
		return HdsForumReceptor
	except Exception:
		return None


def insignaForum():
	"""New forum messages since the last visit (HdsForumReceptor.mesajeNoiCunoscute), as text; "" without them."""
	F = _forum()
	if F is None or not _modulExista("Screens.HdsForumReceptor"):
		return ""
	return F.textMesajeNoi(F.mesajeNoiCunoscute())


def verificaForum():
	"""A background forum read, at most one every few minutes (the page does not wait for it); True when one started
	just now: the page requests its status again after a few seconds to show the number."""
	F = _forum()
	if F is None or not _modulExista("Screens.HdsForumReceptor"):
		return False
	return bool(F.verificaMesajeNoi())


def numeForum(b):
	"""The name the person appears with on the forum (the one given by the forum or the public one), "" when not yet known."""
	try:
		from Components import HdsForumReceptor
		nume = HdsForumReceptor.numePublic()
	except Exception:
		nume = ""
	return nume or b.public.value or ""


def canalTesteri(B):
	"""Tester channel checkbox (Receive tester versions first) for the page, or None without it. Changed via
	POST /api/actualizari-testeri (started=1|0), the tester channel module route."""
	A = B.modulCanalTesteri()
	if A is None:
		return None
	return {"eticheta": _t(A.TEXT_BIFA_TESTERI), "nota": _t(getattr(A, "TEXT_NOTA_TESTERI", "")) if getattr(A,
		"TEXT_NOTA_TESTERI", "") else "", "pornit": B.canalTesteriPornit(A)}


def rapoarteQr(B, b):
	""""No internet?" card (web pair of the Screens/HdsQrRapoarte.py screen): {title, text, reports: [[title,
	link]]}. Each link has the entire report in a single address (CONTRACT-QR, n = 1): the stb.hdsatelit.com/q/ page
	sends it itself when the phone opens it. {} if the module is missing."""
	try:
		from Components import HdsQrRapoarte as R
	except Exception:
		return {}
	rapoarte = []
	for fel in R.FELURI:
		try:
			rapoarte.append([R.titlu(fel), R.legatura(fel, b)])
		except Exception as e:
			print("[betatester_web] raportul %s: %s" % (fel, e))
	return {
		"titlu": _t("Receptorul nu ajunge la serverul nostru"),
		"text": _t("Trimite raportul de pe telefon: atinge raportul potrivit și pleacă singur. Dacă nu știi pe care, "
			"alege primul."),
		"rapoarte": rapoarte,
	}


def textNotaNoua(B):
	"""New note announcement texts (same as on the receiver), for the /beta-tester page and the banner on any page."""
	return {
		"titlu": _t(B.NOTA_ANUNT_TITLU),
		"anunt": _t(B.NOTA_ANUNT),
		"oprita": _t(B.NOTA_OPRITA),
		"ce_e_nou": _t("Ce e nou"),
		"noutati": B.noutatiNota(),
		"accept_rand": _t(B.NOTA_ACCEPT_RAND),
		"citeste": _t(B.NOTA_BUTOANE["citeste"][0]),
		"accept": _t(B.NOTA_BUTOANE["accept"][0]),
		"mai_tarziu": _t(B.NOTA_BUTOANE["mai_tarziu"][0]),
		"adresa": "/beta-tester?nota=1",
	}


def bandaNota(B=None):
	"""New note announcement banner, placed by cadru_web at the top of any page (HTML ready, translated), as long as the accepted
	note is older and "Later" from the web was not pressed today; "" otherwise. Accept and Later go through /api/beta-tester-execute,
	with the token or CSRF header from the frame header (#hdsAntet)."""
	import html as _html
	try:
		B = _b(B)
		if not B.anuntNotaDatorat(cheie="nota_web_zi"):
			return ""
		t = textNotaNoua(B)
	except Exception:
		return ""
	e = _html.escape
	noutati = "".join("<li>%s</li>" % e(x) for x in t["noutati"])
	# the template has no text to translate (the __NAME__ placeholders receive already translated texts); it still goes through translation,
	# like any page template
	banda = _traducePagina(BANDA_NOTA)
	for loc, text in (("__TITLU__", e(t["titlu"])), ("__ANUNT__", e(t["anunt"])), ("__CE_E_NOU__", e(t["ce_e_nou"])),
			("__NOUTATI__", noutati), ("__ACCEPT_RAND__", e(t["accept_rand"])), ("__ADRESA__", e(t["adresa"])),
			("__CITESTE__", e(t["citeste"])), ("__ACCEPT__", e(t["accept"])), ("__MAI_TARZIU__", e(t["mai_tarziu"]))):
		banda = banda.replace(loc, text)
	return banda


BANDA_NOTA = """<section id="hdsNotaNoua" role="alert" style="margin:0 0 16px;padding:14px 18px;border-left:6px solid var(--atentie,#E8B93A);background:var(--panou,#1b2130);border-radius:8px;line-height:1.45;">
<b style="display:block;font-size:1.05rem;margin:0 0 4px;">__TITLU__</b>
<p style="margin:0 0 8px;">__ANUNT__</p>
<b style="display:block;color:var(--atentie,#E8B93A);margin:0 0 2px;">__CE_E_NOU__</b>
<ul style="margin:0 0 8px;padding-left:20px;">__NOUTATI__</ul>
<p style="margin:0 0 10px;font-size:.88rem;opacity:.85;">__ACCEPT_RAND__</p>
<div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
<a href="__ADRESA__" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura,#3a4255);color:inherit;text-decoration:none;">__CITESTE__</a>
<button type="button" data-fa="accepta-nota" style="min-height:44px;padding:8px 18px;border-radius:8px;border:1px solid var(--accent,#3D7BE0);background:var(--accent,#3D7BE0);color:#fff;font:inherit;cursor:pointer;">__ACCEPT__</button>
<button type="button" data-fa="nota-mai-tarziu" style="min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura,#3a4255);background:transparent;color:inherit;font:inherit;cursor:pointer;">__MAI_TARZIU__</button>
<span id="hdsNotaMesaj" role="status"></span>
</div>
<script>
(function(){
  var S = document.getElementById("hdsNotaNoua"), A = document.getElementById("hdsAntet"), M = document.getElementById("hdsNotaMesaj");
  if(!S){ return; }
  var J = A ? (A.getAttribute("data-jeton") || "") : "", K = A ? (A.getAttribute("data-csrf") || "") : "";
  S.querySelectorAll("button[data-fa]").forEach(function(b){
    b.addEventListener("click", function(){
      var q = new URLSearchParams(); q.set("fa", b.getAttribute("data-fa"));
      var h = {"Content-Type": "application/x-www-form-urlencoded"}; if(!J){ h["X-HDS-CSRF"] = K; }
      fetch("/api/beta-tester-execute" + (J ? "?token=" + encodeURIComponent(J) : ""), {method: "POST", cache: "no-store",
        credentials: "same-origin", headers: h, body: q.toString()}).then(function(r){ return r.json(); }).then(function(d){
        M.textContent = d.message || "";
        if(d.result){ setTimeout(function(){ S.remove(); if(window.HDS_NOTA_GATA){ window.HDS_NOTA_GATA(); } }, 2500); }
      }).catch(function(){});
    });
  });
})();
</script>
</section>"""


def modeleTest(B, b):
	"""[[key, name]] of the wanted-model choice, the same as on the receiver (Screens/HdsBetaTester.HdsBetaPublic)."""
	detectat = B._starea.get("nume_model") or ""
	lista = [["", (_t("Acest receptor (%s)") % detectat) if detectat else _t("Acest receptor")]]
	lista += [[k, n] for k, n in B.modeleDeTest()]
	ales = b.model_dorit.value
	if ales and ales not in [r[0] for r in lista] and B.modelDoritValid(ales):
		lista.append([ales, B.numeModelTest(ales)])
	return lista


def textIdentificator(B, b):
	return _t("Identificatorul tău: %s.\nAcordul din %s, nota de confidențialitate versiunea %d.") % (
		b.id.value, B.oraLocala(b.acord.value), int(b.nota.value))


def _ultimulDeAfisat(B, b):
	return B.ultimulPachet()


def _bife(arg, B):
	return dict((f, arg.get(f) == "1") for f in B.FELURI)


def _lucrare(cerere, ruta):
	if cerere is None:
		return {"result": False, "message": _t("Nu ești înscris în programul de beta testeri.")}
	while len(_LUCRARI) >= MAX_LUCRARI:
		_LUCRARI.pop(min(_LUCRARI))
	n = next(_NUMAR)
	_LUCRARI[n] = (ruta, cerere)
	return {"result": True, "lucrare": n, "message": _t("Se trimite...")}


class _MesajCuCaptura(object):
	"""Message with capture (0.7.5 FIR, TODO 15.11 06:15 (TRI, capture in thread)): grab runs on a separate thread
	(B.capturaOsdInFundal), the message enters the queue upon return, on the enigma2 thread, and the page finds out the result via
	/api/beta-tester-job, like for the profile. Previously, the grab ran here, in the web request, on the enigma2 thread."""

	def __init__(self):
		self.gata, self.ok, self.mesaj = False, False, ""

	def termina(self, ok, mesaj):
		self.ok, self.mesaj, self.gata = ok, mesaj, True


def fa(arg, B=None, b=None, mc=None, captura=None):
	"""POST /api/beta-tester-execute."""
	B = _b(B)
	b = b if b is not None else B.initConfig()
	ce = arg.get("fa", "")
	if ce == "acord":
		if arg.get("nota") != "1":
			return {"result": False, "message": _t("Bifează întâi „%s”") % _t(B.BIFA_NOTA)}
		bife = _bife(arg, B)
		if not any(bife.values()):
			return {"result": False, "message": _t("Bifează cel puțin un fel de date sau alege Renunț.")}
		ok, mesaj = B.acceptaAcord(bife, arg.get("nume", ""), arg.get("email", ""), b, de_unde="setari",
			automat=arg.get("automat", "1") == "1")
		return {"result": ok, "message": mesaj}
	if ce == "accepta-nota":
		# agreement on the new note with previous choices (the receiver has them; the page sends nothing personal)
		ok, mesaj = B.acceptaNotaNoua(b)
		return {"result": ok, "message": mesaj}
	if ce == "nota-mai-tarziu":
		if not B.notaVeche(b):
			return {"result": False, "message": _t("Nu ești înscris în programul de beta testeri.")}
		ok, mesaj = B.amanaAnuntNota(cheie="nota_web_zi")
		return {"result": ok, "message": mesaj}
	if not B.inscris(b) and ce != "iesire":
		return {"result": False, "message": _t("Nu ești înscris în programul de beta testeri.")}
	if ce == "bife":
		ok, mesaj = B.schimbaBife(_bife(arg, B), arg.get("nume", ""), arg.get("email", ""), b,
			automat=arg.get("automat") == "1" if "automat" in arg else None)
		return {"result": ok, "message": mesaj}
	if ce == "trimite-acum":
		ok, mesaj = B.trimiteAcum()
		return {"result": ok, "message": mesaj}
	if ce == "pauza":
		ok, mesaj = B.pauza(b)
		return {"result": ok, "message": mesaj}
	if ce == "raport-canal":
		from Components import HdsRaportCanal  # current channel + last lines from the tuner and zap logs
		ok, mesaj = HdsRaportCanal.trimite(None, arg.get("text", ""), B)
		return {"result": ok, "message": mesaj}
	if ce == "mesaj":
		fel, text, ecran, jurnal = arg.get("fel", ""), arg.get("text", ""), arg.get("ecran", ""), arg.get("jurnal") == "1"
		if arg.get("captura") != "1":
			ok, mesaj = B.mesaj(fel, text, ecran, jurnal, None, b)
			return {"result": ok, "message": mesaj}
		lucrare_ = _MesajCuCaptura()
		generatie = getattr(B, "_GENERATIE", 0)

		def trimite(poza):
			if generatie != getattr(B, "_GENERATIE", 0):
				lucrare_.termina(False, _t("Cererea este de dinaintea ștergerii datelor și nu mai este valabilă."))
				return
			ok, mesaj = B.mesaj(fel, text, ecran, jurnal, poza, b)
			if ok and poza is None:
				mesaj += " " + _t("Captura nu s-a putut face; mesajul pleacă fără ea.")
			lucrare_.termina(ok, mesaj)
		# `captura` (probes): the function that performs the capture and calls send(bytes or None)
		(captura or B.capturaOsdInFundal)(trimite)
		return _lucrare(lucrare_, "mesaj")
	if ce in ("leaga", "cod-legare") and not B.legareForum():
		return {"result": False, "message": _t("Legarea cu un cont de pe forum nu e încă gata.")}
	if ce == "profil":
		nume = B.textNume(arg.get("nume_public", ""), B.NUME_PUBLIC_MAX)
		email = B.textNume(arg.get("email", ""), B.EMAIL_MAX) if B.emailForum() else ""
		if nume and not B.numePublicValid(nume):
			return {"result": False, "message": _t("Numele public are 2-40 de semne: litere, cifre, spațiu, punct, "
				"liniuță.")}
		if not B.emailValid(email):
			return {"result": False, "message": _t("Adresa de e-mail nu pare bună.")}
		campuri = {}
		if "nume_public" in arg:
			campuri["nume_public"] = nume or None
		# FAF1612P: sent only when the page changed it (a choice made by the team is not overwritten blindly)
		if "model_dorit" in arg:
			model = arg.get("model_dorit", "").strip()
			if not B.modelDoritValid(model):
				return {"result": False, "message": _t("Modelul ales nu e bun.")}
			campuri["model_dorit"] = model or None
		if B.emailForum() and "email" in arg:
			campuri["email"] = email or None
		return _lucrare(B.cerereProfil("profil", b, **campuri), "profil")
	if ce == "leaga":
		cod = arg.get("cod", "").strip()
		if not B._COD6.match(cod):
			return {"result": False, "message": _t("Codul are 6 cifre. Îl vezi pe site, pe pagina de legare, când ești "
				"conectat.")}
		return _lucrare(B.cerereProfil("leaga", b, cod=cod), "leaga")
	if ce in ("cod-legare", "profil-stare", "dezleaga"):
		return _lucrare(B.cerereProfil(ce, b), ce)
	if ce == "cont":
		# CNT1112A: My account (receivers, messages, and assistance from the account on the site), from the cont-receptor route
		return _lucrare(_cont().porneste(b), "cont-receptor")
	if ce == "raspunsuri":
		c = B.Cerere(B.adresaServer(b), "raspunsuri", B.corpRaspunsuri(b))
		c.marcheaza_raspunsuri_vazute = True
		c.start()
		return _lucrare(c, "raspunsuri")
	if ce == "iesire":
		mc = mc or _mc()
		if not B.inscris(b) and not B.notaVeche(b) and not B.inPauza(b):
			return {"result": False, "message": _t("Nu ești înscris în programul de beta testeri.")}
		if arg.get("pas") == "renunta":
			mc.uita("beta-iesire")
			return {"result": True, "message": _t("Nu s-a făcut nimic.")}
		if arg.get("pas") == "intreaba":
			return mc.raspunsIntrebare("beta-iesire", "", _t("Ieși din programul de beta testeri? Serverul șterge datele "
				"acestei înscrieri. Înscrierile din alte sloturi rămân.") + " " + _t(B.LA_IESIRE) + " " +
				_t(B.NU_E_ASISTENTA), _t("Da, ieși și șterge"))
		if not mc.verifica("beta-iesire", "", arg.get("cod", "")):
			return mc.codGresit()
		return _lucrare(B.iesire(b), "stergere")
	return {"result": False, "message": _t("Cerere necunoscută.")}


def lucrare(arg, B=None, b=None):
	"""GET /api/beta-tester-job?n=: {ready, result, message, profile, address, code}."""
	B = _b(B)
	b = b if b is not None else B.initConfig()
	try:
		n = int(arg.get("n", "0"))
	except ValueError:
		n = 0
	x = _LUCRARI.get(n)
	if x is None:
		return {"result": False, "gata": True, "message": _t("Cererea nu mai există. Încearcă din nou.")}
	ruta, c = x
	if not c.gata:
		return {"result": True, "gata": False}
	_LUCRARI.pop(n, None)
	if ruta in ("mesaj", "stergere"):
		return {"result": c.ok, "gata": True, "message": c.mesaj}
	if ruta == "cont-receptor":
		ok, mesaj, date = _cont().citeste(c)
		rez = {"result": ok, "gata": True, "message": mesaj}
		if ok:
			rez["cont"] = _cont().pentruWeb(date)
		return rez
	ok, mesaj = B.mesajRaspunsProfil(c)
	rez = {"result": ok, "gata": True, "message": mesaj}
	if not ok:
		return rez
	if ruta == "raspunsuri":
		B.tineRaspunsulCererii(c)
		if not getattr(c, "marcheaza_raspunsuri_vazute", False):
			B.marcheazaVazute()
		rez["raspunsuri"] = B.textRaspunsuri()
		rez["message"] = ""
		return rez
	if ruta == "cod-legare":
		adresa = str(c.raspuns.get("adresa") or "")[:200]
		rez["adresa"] = adresa if adresa.startswith("https://") else ""
		rez["message"] = _t("Deschide legătura pe aparatul pe care ești conectat pe forum și apasă „Leagă și arată-mă "
			"ca tester”. E valabilă 10 minute.")
		return rez
	profil = c.raspuns.get("profil")
	vechi, modelVechi = b.public.value, b.model_dorit.value
	b.public.value = (profil or {}).get("nume_public") or ""
	B.aplicaModelDorit(c.raspuns, b)
	if vechi != b.public.value and modelVechi == b.model_dorit.value:
		B.salveaza(b)
	if ruta != "profil-stare" or vechi != b.public.value:
		_uitaJetonulForumului()
	rez["profil"] = B.textProfil(profil, b.model_dorit.value)
	rez["public"] = b.public.value
	rez["model_dorit"] = b.model_dorit.value
	rez["message"] = rez["profil"]
	return rez


def _uitaJetonulForumului():
	"""Public name changed: the forum token (with the old name in it) is checked, so the forum shows the new name."""
	try:
		from Components import HdsForumReceptor
		HdsForumReceptor.uitaJetonul()
	except Exception:
		pass


def rute(baza, resource, B=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py."""

	class StareResource(baza):
		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(B))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class FaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				arg = _mc().argumente(request, CAMPURI, lung=4100)
				if arg.get("fa") == "iesire":
					refuz = _mc().numaiBrowser(request)
					if refuz:
						return self._raspunde(request, {"result": False, "message": refuz})
				return self._raspunde(request, fa(arg, B))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class LucrareResource(baza):
		def render_GET(self, request):
			try:
				return self._raspunde(request, lucrare(_mc().argumente(request, ("n",), 12), B))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class PaginaResource(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			if request.args.get(b"nota") == [b"1"]:
				return _mc().pagina(request, lambda stil, cfg: paginaNota(stil, cfg, B))
			return _mc().pagina(request, pagina_text)

	api = {
		b"beta-tester": StareResource(),
		b"beta-tester-execute": FaResource(),
		b"beta-tester-job": LucrareResource(),
	}
	return api, PaginaResource()


def paginaNota(stil, config_pagina, B=None):
	"""Same copy and language as on the receiver, including without access to the site."""
	B = _b(B)
	nota = B.textNota()
	if nota is None:
		titlu, text = _t("Nota de confidențialitate"), _t("Copia notei lipsește. Citește nota de pe site.")
	else:
		titlu, text = nota
	corp = ('<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" '
		'content="width=device-width,initial-scale=1"><title>%s</title><style>__STIL_COMUN__'
		' main{max-width:60em;margin:auto;padding:1em}pre{white-space:pre-wrap;overflow-wrap:anywhere;'
		'font:inherit;line-height:1.6}</style></head><body><main><a href="/beta-tester">%s</a>'
		'<h1>%s</h1><pre>%s</pre><a href="%s">%s</a></main></body></html>') % (
		escape(titlu), escape(_t("Înapoi")), escape(titlu), escape(text),
		escape(B.adresaNotei(), quote=True), escape(_t("Nota de pe site")))
	return _mc().sablon(corp, stil, config_pagina, {})


def pagina_text(stil, config_pagina):
	return _mc().sablon(_traducePagina(PAGINA), stil, config_pagina, {"__DRUM_MENIU__": _mc().drumHtml(
		"hds_beta_tester")})


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Beta tester</title>
<style>__STIL_COMUN__
__STIL_PAGINI__
  main.beta{max-width:1180px;}
  .cap{margin:0 0 18px;}
  .cap h1{font-size:1.9rem;font-weight:500;margin:0;}
  .cap p{margin:0;color:var(--text-slab);}
  .grila{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:18px;align-items:start;}
  .randuri{display:flex;flex-direction:column;gap:6px;}
  .rm{background:var(--rand,var(--panou));border:1px solid var(--bordura);border-radius:6px;}
  .rm>summary,a.rm{display:grid;grid-template-columns:40px minmax(0,1fr) auto 20px;gap:4px 14px;align-items:center;padding:12px 16px;min-height:44px;cursor:pointer;list-style:none;color:var(--text);text-decoration:none;}
  .rm>summary::-webkit-details-marker{display:none;}
  .rm[open]>summary,.rm>summary:hover,a.rm:hover,.rm>summary:focus-visible,a.rm:focus-visible{background:var(--ales,var(--panou));color:var(--ales-text,var(--text));box-shadow:inset 4px 0 0 var(--chihlimbar,var(--galben));outline:none;}
  .rm svg{width:28px;height:28px;}
  .rm .t{display:flex;flex-direction:column;gap:2px;min-width:0;}
  .rm .t b{font-weight:500;font-size:1.08rem;}
  .rm .t span{color:var(--text-slab);font-size:.86rem;line-height:1.35;}
  .rm .sageata{width:18px;height:18px;transition:transform .15s;}
  .rm[open] .sageata{transform:rotate(90deg);}
  .rm.rosu b,.rm.rosu svg{color:var(--rosu);}
  .rm.ascuns,a.rm.ascuns{display:none;}
  .insigna.ascuns{padding:0;background:none;}
  .rm-bifa{display:grid;grid-template-columns:40px minmax(0,1fr) auto;gap:4px 14px;align-items:center;padding:12px 16px;cursor:pointer;}
  .rm .corp{padding:4px 16px 16px 70px;}
  .insigna{display:inline-block;padding:3px 10px;border-radius:4px;background:var(--chihlimbar,var(--galben));color:#1d1700;font-size:.82rem;font-weight:700;white-space:nowrap;}
  .valoare{color:var(--chihlimbar,var(--galben));font-size:.92rem;white-space:nowrap;}
  .panou-t{background:var(--panou);border:1px solid var(--bordura);border-radius:8px;padding:18px;display:flex;flex-direction:column;gap:14px;}
  .panou-t .titlu{display:flex;gap:12px;align-items:center;}
  .panou-t .titlu svg{width:44px;height:44px;padding:8px;border-radius:6px;background:var(--rand,var(--fundal));color:var(--chihlimbar,var(--galben));}
  .panou-t .titlu b{display:block;font-size:1.3rem;font-weight:600;}
  .panou-t .titlu span{color:var(--text-slab);font-size:.88rem;}
  .camp{display:flex;flex-direction:column;gap:2px;border-top:1px solid var(--bordura);padding:12px 0 0;}
  .camp span{color:var(--text-slab);font-size:.85rem;}
  .camp b{font-size:1.1rem;font-weight:600;}
  .camp b.chihlimbar{color:var(--chihlimbar,var(--galben));}
  .banda{border-left:5px solid var(--chihlimbar,var(--galben));background:var(--rand,var(--panou));color:var(--chihlimbar,var(--galben));padding:12px 16px;border-radius:4px;margin:0;line-height:1.45;}
  button.mare{width:100%;min-height:52px;font-size:1.1rem;font-weight:600;}
  .invitatie h2{font-size:1.6rem;line-height:1.3;margin:0 0 6px;font-weight:600;}
  .invitatie>p{color:var(--text-slab);margin:0 0 14px;}
  .avantaje{display:flex;flex-direction:column;gap:8px;margin:0 0 12px;}
  .avantaj{display:grid;grid-template-columns:44px 1fr;gap:14px;align-items:start;background:var(--rand,var(--panou));border:1px solid var(--bordura);border-radius:6px;padding:12px 16px;}
  .avantaj svg{width:28px;height:28px;margin:6px;color:var(--chihlimbar,var(--galben));}
  .avantaj b{display:block;font-weight:600;}
  .avantaj span{color:var(--text-slab);font-size:.88rem;}
  .fel{display:grid;grid-template-columns:30px 1fr;gap:8px;align-items:start;padding:8px 0;border-bottom:1px solid var(--bordura);}
  .fel:last-child{border-bottom:0;}
  .fel b{display:block;font-weight:600;}
  textarea{width:100%;min-height:120px;}
  input[type=text],input[type=email]{width:100%;}
  a.buton{display:inline-flex;align-items:center;min-height:44px;padding:8px 18px;border-radius:8px;background:var(--accent);color:#fff;text-decoration:none;}
  .nota-bifa{border:2px solid var(--chihlimbar,var(--galben));border-radius:6px;padding:4px 12px;}
  @media (max-width:820px){ .grila{grid-template-columns:1fr;} .rm .corp{padding:4px 12px 14px 12px;} }
</style>
</head>
<body>
<main class="beta">
<header class="cap"><h1>Beta tester</h1></header>
<p class="mesaj" id="incarcare" role="status">Se citește starea...</p>
<section id="starePagina" class="card ascuns" role="alert"><p id="stareDetalii" style="white-space:pre-line"></p></section>
<div class="butoane"><button type="button" id="reincearca" class="ascuns">Reîncearcă</button><button type="button" id="anuleazaCitirea" class="ascuns">Oprește citirea</button></div>
<noscript><p>Pentru formular, activează JavaScript și reîncarcă pagina.</p></noscript>
<section class="card ascuns" id="faraNet">
  <h2 id="faraNetTitlu"></h2>
  <p class="intrebare" id="faraNetText"></p>
  <div class="butoane" id="faraNetLinkuri" style="flex-direction:column;align-items:stretch"></div>
</section>
<div id="notaNoua" class="ascuns">
  <section class="card">
    <p class="banda" id="notaOprita"></p>
    <h2 id="notaTitlu" style="margin-top:14px"></h2>
    <p class="intrebare" id="notaAnunt"></p>
    <b id="notaCeNou"></b>
    <ul id="notaNoutati"></ul>
    <p class="nota" id="notaAcceptRand"></p>
    <div class="butoane"><a class="buton" id="notaCiteste" href="#" target="_blank" rel="noopener"></a><button type="button" class="principal" id="notaAccept"></button></div>
  </section>
  <section class="card"><div class="butoane"><button type="button" class="rosu" id="iesireVeche">Ieși din program și șterge datele</button></div></section>
</div>
<div id="acord" class="ascuns">
  <div class="grila">
    <div>
      <section class="invitatie">
        <h2 id="titluInvitatie"></h2>
        <p id="textInvitatie"></p>
        <div class="avantaje" id="listaAvantaje"></div>
        <p class="banda ascuns" id="numarAcord"></p>
      </section>
      <section class="card ascuns" id="pauzaCard">
        <p class="banda" id="pauzaText"></p>
        <div class="butoane"><button type="button" class="rosu" id="iesirePauza">Ieși din program și șterge datele</button></div>
      </section>
      <section class="card">
        <h2>Devino beta tester</h2>
        <p class="intrebare" id="antet"></p>
        <div id="feluri"></div>
        <div class="fel"><input type="checkbox" id="automat" checked><label for="automat"><b id="automatEticheta"></b><span class="nota" id="automatRand"></span></label></div>
      </section>
      <section class="card">
        <div class="rand"><label for="nume">Numele (opțional)</label><input type="text" id="nume" maxlength="60"></div>
        <div class="rand"><label for="email">E-mailul (opțional)</label><input type="email" id="email" maxlength="120"></div>
      </section>
      <section class="card">
        <div class="fel nota-bifa"><input type="checkbox" id="nota"><label for="nota" id="bifaNota"></label></div>
        <p class="nota"><a id="legaturaNota" href="#" target="_blank" rel="noopener">Nota de confidențialitate</a></p>
        <div class="butoane"><button type="button" class="principal" id="deAcord" disabled>Sunt de acord</button><button type="button" id="renunt">Renunț</button></div>
      </section>
    </div>
    <aside class="randuri">
      <a class="rm" href="/forum-receiver"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5h16v11H9l-5 4z"/></svg><div class="t"><b>Forumul receptorului</b><span data-rand="forum"></span></div><span></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="sageata"><path d="m9 6 6 6-6 6"/></svg></a>
    </aside>
  </div>
</div>
<div id="meniu" class="ascuns">
  <div class="grila">
    <nav class="randuri" id="randuri">
      <a class="rm" href="/forum-receiver" id="r-forum"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5h16v11H9l-5 4z"/></svg><div class="t"><b>Forumul receptorului</b><span data-rand="forum"></span></div><span class="insigna ascuns" id="insignaForum"></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="sageata"><path d="m9 6 6 6-6 6"/></svg></a>
      <details class="rm" id="r-mesaj"><summary><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 3 3 10.5l7 2.5 2.5 7z"/><path d="m10 13 4-4"/></svg><div class="t"><b>Trimite un mesaj</b><span data-rand="mesaj"></span></div><span></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="sageata"><path d="m9 6 6 6-6 6"/></svg></summary>
        <div class="corp">
          <div class="rand"><label for="felMesaj">Felul</label><select id="felMesaj"></select></div>
          <textarea id="textMesaj" maxlength="4000" aria-label="Mesajul"></textarea>
          <div class="rand"><label for="ecranMesaj">Ecranul sau funcția (opțional)</label><input type="text" id="ecranMesaj" maxlength="120"></div>
          <div class="fel"><input type="checkbox" id="jurnalMesaj"><label for="jurnalMesaj">Atașează jurnalul ultimei erori</label></div>
          <div class="fel"><input type="checkbox" id="capturaMesaj"><label for="capturaMesaj">Atașează o captură a ecranului (numai meniurile): se face acum, cu ce arată televizorul</label></div>
          <div class="butoane"><button type="button" class="principal" id="trimiteMesaj">Trimite</button></div>
        </div>
      </details>
      <details class="rm" id="r-raport-canal"><summary><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 18a12 12 0 0 1 16 0"/><path d="M7.5 14.5a7 7 0 0 1 9 0"/><path d="M12 11v9"/></svg><div class="t"><b>Raportează canalul ăsta</b><span data-rand="raport_canal"></span></div><span></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="sageata"><path d="m9 6 6 6-6 6"/></svg></summary>
        <div class="corp">
          <div class="rand"><label for="textRaportCanal">Ce nu merge (opțional)</label><input type="text" id="textRaportCanal" maxlength="300"></div>
          <div class="butoane"><button type="button" class="principal" id="trimiteRaportCanal">Trimite</button></div>
        </div>
      </details>
      <details class="rm" id="r-raspunsuri"><summary><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18v12H3z"/><path d="m3 7 9 6 9-6"/></svg><div class="t"><b id="titluRaspunsuri">Răspunsurile echipei</b><span data-rand="raspunsuri"></span></div><span class="insigna ascuns" id="insignaRaspunsuri"></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="sageata"><path d="m9 6 6 6-6 6"/></svg></summary>
        <div class="corp">
          <pre class="text" id="raspunsuri"></pre>
          <div class="butoane"><button type="button" id="cereRaspunsuri">Caută răspunsuri noi</button></div>
        </div>
      </details>
      <details class="rm" id="r-cont"><summary><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 21h8M12 17v4"/></svg><div class="t"><b>Contul meu</b><span data-rand="cont"></span></div><span></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="sageata"><path d="m9 6 6 6-6 6"/></svg></summary>
        <div class="corp">
          <p class="text" id="contStare"></p>
          <div id="contDate" class="ascuns">
            <h3 id="contTitluReceptoare"></h3><pre class="text" id="contReceptoare"></pre>
            <h3 id="contTitluMesaje"></h3><div id="contMesaje"></div>
            <h3 id="contTitluAsistente"></h3><div id="contAsistente"></div>
          </div>
          <div class="butoane"><button type="button" id="cereCont">Reîncarcă contul</button></div>
        </div>
      </details>
      <details class="rm" id="r-trimise"><summary><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/></svg><div class="t"><b>Ce am trimis</b><span data-rand="trimise"></span></div><span></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="sageata"><path d="m9 6 6 6-6 6"/></svg></summary>
        <div class="corp">
          <table><thead><tr><th>Data</th><th>Felul</th><th>Mărimea</th><th>Starea</th></tr></thead><tbody id="trimise"></tbody></table>
        </div>
      </details>
      <details class="rm" id="r-date"><summary><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 4h16v6H4zM4 14h16v6H4z"/><path d="M8 7h.01M8 17h.01"/></svg><div class="t"><b>Datele pe care le trimit</b><span data-rand="date"></span></div><span></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="sageata"><path d="m9 6 6 6-6 6"/></svg></summary>
        <div class="corp">
          <div id="feluriMeniu"></div>
          <div class="fel"><input type="checkbox" id="automatMeniu"><label for="automatMeniu"><b id="automatEticheta2"></b><span class="nota" id="automatRand2"></span></label></div>
          <div class="rand"><label for="numeMeniu">Numele (opțional)</label><input type="text" id="numeMeniu" maxlength="60"></div>
          <div class="rand"><label for="emailMeniu">E-mailul (opțional)</label><input type="email" id="emailMeniu" maxlength="120"></div>
          <div class="butoane"><button type="button" class="principal" id="salveazaBife">Salvează</button></div>
        </div>
      </details>
      <details class="rm" id="r-acum"><summary><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01"/></svg><div class="t"><b>Ce trimit acum</b><span data-rand="acum"></span></div><span></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="sageata"><path d="m9 6 6 6-6 6"/></svg></summary>
        <div class="corp"><pre class="text" id="ultimul"></pre></div>
      </details>
      <a class="rm ascuns" href="/probe" id="r-probe"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></svg><div class="t"><b>Probele receptorului</b><span data-rand="probe"></span></div><span></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="sageata"><path d="m9 6 6 6-6 6"/></svg></a>
      <div class="rm ascuns" id="canalTesteri"><label class="rm-bifa" for="canalTesteriBifa"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 12a8 8 0 0 1-14 5.3L4 15M4 12a8 8 0 0 1 14-5.3L20 9"/><path d="M20 4v5h-5M4 20v-5h5"/></svg><div class="t"><b id="canalTesteriEticheta"></b><span id="canalTesteriNota"></span></div><input type="checkbox" id="canalTesteriBifa"></label></div>
      <details class="rm" id="r-public"><summary><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg><div class="t"><b>Apariția publică</b><span data-rand="public"></span></div><span class="valoare" id="valoarePublic"></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="sageata"><path d="m9 6 6 6-6 6"/></svg></summary>
        <div class="corp">
          <p class="nota">Opțional: apari cu un nume ales de tine pe pagina testerilor de pe site și la modelul tău. Fără parole pe receptor.</p>
          <p class="nota emailcont ascuns">E-mailul (opțional) îți face un cont pe forum: primești o legătură și îți pui parola acolo, de pe orice aparat.</p>
          <p class="intrebare" id="profil"></p>
          <div class="rand"><label for="numePublic">Numele public</label><input type="text" id="numePublic" maxlength="40"></div>
          <div class="rand"><label for="modelDorit">Modelul pe care îl testezi</label><select id="modelDorit"></select></div>
          <div class="rand emailcont ascuns"><label for="emailCont">E-mailul pentru cont (opțional)</label><input type="email" id="emailCont" maxlength="120"></div>
          <div class="butoane"><button type="button" class="principal" id="salveazaProfil">Salvează</button><button type="button" id="nuPublic">Nu mai apar public</button></div>
          <div class="rand forum ascuns"><label for="cod6">Codul de 6 cifre de pe site</label><input type="text" id="cod6" maxlength="6" inputmode="numeric"></div>
          <div class="butoane forum ascuns"><button type="button" id="leaga">Leagă cu codul</button><button type="button" id="codLegare">Leagă de pe acest aparat</button></div>
          <p class="nota forum ascuns" id="legatura"></p>
        </div>
      </details>
      <details class="rm" id="r-nota"><summary><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3 4 6v6c0 4.5 3.4 8 8 9 4.6-1 8-4.5 8-9V6z"/></svg><div class="t"><b>Nota de confidențialitate</b><span data-rand="nota"></span></div><span></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="sageata"><path d="m9 6 6 6-6 6"/></svg></summary>
        <div class="corp">
          <p class="nota" id="notaScurta"></p>
          <p class="nota"><a id="legaturaNota2" href="#" target="_blank" rel="noopener">Nota întreagă</a></p>
        </div>
      </details>
      <details class="rm" id="r-pauza"><summary><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 5v14M15 5v14"/></svg><div class="t"><b>Pune pe pauză (păstrezi înscrierea)</b><span data-rand="pauza"></span></div><span></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="sageata"><path d="m9 6 6 6-6 6"/></svg></summary>
        <div class="corp">
          <div class="butoane"><button type="button" id="pauza">Pune pe pauză</button></div>
        </div>
      </details>
      <details class="rm rosu" id="r-iesire"><summary><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 4h5v16h-5M10 8l-4 4 4 4M6 12h10"/></svg><div class="t"><b>Ieși din program și șterge datele</b><span data-rand="iesire"></span></div><span></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="sageata"><path d="m9 6 6 6-6 6"/></svg></summary>
        <div class="corp">
          <div class="butoane"><button type="button" class="rosu" id="iesire">Ieși și șterge datele</button></div>
        </div>
      </details>
      <div id="confirmare" class="card ascuns"></div>
    </nav>
    <aside class="panou-t">
      <div class="titlu"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3 6.4 20.2l1.1-6.2L3 9.6l6.2-.9z"/></svg><div><b>Ești beta tester</b><span id="inscrisDin"></span></div></div>
      <div class="camp"><span>Numele tău pe forum</span><b class="chihlimbar" id="numeForum"></b></div>
      <div class="camp"><b id="ultima"></b><span id="automatUltima"></span></div>
      <p class="banda ascuns" id="numarMeniu"></p>
      <button type="button" class="principal mare" id="trimiteAcum">Trimite acum</button>
      <p class="nota" data-rand="trimite_acum"></p>
      <p class="nota" id="identificator" style="white-space:pre-line"></p>
    </aside>
  </div>
</div>
<p class="mesaj" id="mesaj" style="white-space:pre-line"></p>
<p class="nota">Același program e pe televizor, în __DRUM_MENIU__.</p>
</main>
<div hidden><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" id="svg-actualizare"><path d="M12 16V4M6 10l6-6 6 6M4 20h16"/></svg><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" id="svg-traducere"><path d="M4 5h16v11H9l-5 4z"/></svg><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" id="svg-conexiune"><path d="M4 14h16v6H4z"/><path d="M8 17h.01M12 17h.01M8 10a6 6 0 0 1 8 0M5 7a10 10 0 0 1 14 0"/></svg><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" id="svg-noutati"><path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3 6.4 20.2l1.1-6.2L3 9.6l6.2-.9z"/></svg><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" id="svg-informatii"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/></svg></div>
<script>
__SCRIPT_COMUN__
var BETA_TIMEOUT_MS = 15000;
var CITIRE = null, GENERATIE_CITIRE = 0, RECITESTE = false;
function starePagina(text){
  $("stareDetalii").textContent = text || "";
  $("starePagina").classList.toggle("ascuns", !text);
  $("reincearca").classList.toggle("ascuns", !text);
}
function cerereBeta(cale, metoda, date, control){
  var controller = control || new AbortController(), expirat = false;
  var timer = setTimeout(function(){ expirat = true; controller.abort(); }, BETA_TIMEOUT_MS);
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}, signal: controller.signal};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){ optiuni.headers["Content-Type"] = "application/x-www-form-urlencoded"; optiuni.body = date.toString(); }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(!r.ok){ throw new Error("Cererea a fost refuzată (HTTP " + r.status + ")."); }
    return r.json().catch(function(){ throw new Error("Răspunsul receptorului nu este JSON valid."); });
  }).then(function(d){
    if(!d || typeof d !== "object" || typeof d.result !== "boolean"){
      throw new Error("Răspunsul receptorului este incomplet.");
    }
    return d;
  }).catch(function(e){
    if(expirat){ throw new Error("Timpul de așteptare a expirat. Poți reîncerca citirea stării."); }
    if(e.name === "AbortError"){ throw new Error("Citirea stării a fost oprită. Poți reîncerca."); }
    throw e;
  }).finally(function(){ clearTimeout(timer); });
}
function eroareBeta(e){
  starePagina((e && e.message) || "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.");
  mesaj("Cererea nu este confirmată. Datele completate au fost păstrate.", true);
}
// Si confirmarile comune folosesc aceeasi tratare locala a transportului.
cerere = cerereBeta;
nimicNuRaspunde = eroareBeta;
var STARE = null;
var MODEL_DORIT = "";
var NUME_PUBLIC = "";
var LOC_CONFIRMARE = $("confirmare").parentNode;
function feluri(cutie, lista){
  cutie.textContent = "";
  (lista || []).forEach(function(f){
    var d = document.createElement("div"); d.className = "fel";
    var c = document.createElement("input"); c.type = "checkbox"; c.id = cutie.id + "-" + f.fel; c.checked = !!f.bifat; c.setAttribute("data-fel", f.fel);
    var l = document.createElement("label"); l.htmlFor = c.id;
    var b = document.createElement("b"); b.textContent = f.eticheta; l.appendChild(b);
    var s = document.createElement("span"); s.className = "nota"; s.textContent = f.rand; l.appendChild(s);
    d.appendChild(c); d.appendChild(l); cutie.appendChild(d);
  });
}
function bifeDin(cutie, q){
  cutie.querySelectorAll("input[data-fel]").forEach(function(c){ q.set(c.getAttribute("data-fel"), c.checked ? "1" : "0"); });
}
function avantaje(lista){
  var cutie = $("listaAvantaje"); if(cutie.childElementCount){ return; }
  (lista || []).forEach(function(a){
    var d = document.createElement("div"); d.className = "avantaj";
    var i = document.getElementById("svg-" + a[0]); if(i){ d.appendChild(i.cloneNode(true)); } else { d.appendChild(document.createElement("span")); }
    var t = document.createElement("div");
    var b = document.createElement("b"); b.textContent = a[1]; t.appendChild(b);
    var s = document.createElement("span"); s.textContent = a[2]; t.appendChild(s);
    d.appendChild(t); cutie.appendChild(d);
  });
}
function arataProfil(d){
  // Keep edits made while the server was answering. Update the comparison values before the next save.
  var nume = $("numePublic"), model = $("modelDorit"), ales = d.model_dorit || "";
  $("valoarePublic").textContent = d.public || "";
  if(nume.value === NUME_PUBLIC){ nume.value = d.public || ""; }
  NUME_PUBLIC = d.public || "";
  if(model.value === MODEL_DORIT && ales !== MODEL_DORIT){
    if(!Array.prototype.some.call(model.options, function(o){ return o.value === ales; })){
      model.add(new Option(ales, ales));
    }
    model.value = ales;
  }
  MODEL_DORIT = ales;
}
function arata(d){

  var fn = d.fara_net || {};
  $("faraNet").classList.toggle("ascuns", !(fn.rapoarte && fn.rapoarte.length));
  if(fn.rapoarte){
    $("faraNetTitlu").textContent = fn.titlu || ""; $("faraNetText").textContent = fn.text || "";
    var L = $("faraNetLinkuri"); L.textContent = "";
    fn.rapoarte.forEach(function(r, i){ var a = document.createElement("a"); a.className = "buton" + (i ? "" : " principal"); a.href = r[1]; a.target = "_blank"; a.rel = "noopener"; a.textContent = r[0]; L.appendChild(a); });
  }
  $("acord").classList.toggle("ascuns", d.inscris);
  $("meniu").classList.toggle("ascuns", !d.inscris);
  var nv = d.nota_noua;
  $("notaNoua").classList.toggle("ascuns", !nv);
  if(nv){
    // nota acceptata e mai veche: nimic nu pleaca pana la Accept (acordul nou cu alegerile de dinainte)
    $("acord").classList.add("ascuns"); $("meniu").classList.add("ascuns");
    $("notaOprita").textContent = nv.oprita; $("notaTitlu").textContent = nv.titlu; $("notaAnunt").textContent = nv.anunt;
    $("notaCeNou").textContent = nv.ce_e_nou; $("notaAcceptRand").textContent = nv.accept_rand;
    var u = $("notaNoutati"); u.textContent = "";
    (nv.noutati || []).forEach(function(x){ var li = document.createElement("li"); li.textContent = x; u.appendChild(li); });
    $("notaCiteste").textContent = nv.citeste; $("notaCiteste").href = nv.adresa; $("notaAccept").textContent = nv.accept;
    $("notaNoua").appendChild($("confirmare"));
    return;
  }
  LOC_CONFIRMARE.appendChild($("confirmare"));
  $("legaturaNota").href = d.adresa_nota; $("legaturaNota2").href = d.adresa_nota;
  ["numarAcord", "numarMeniu"].forEach(function(id){ $(id).textContent = d.numar || ""; $(id).classList.toggle("ascuns", !d.numar); });
  $("automatEticheta").textContent = d.automat_eticheta; $("automatRand").textContent = d.automat_rand;
  $("automatEticheta2").textContent = d.automat_eticheta; $("automatRand2").textContent = d.automat_rand;
  document.querySelectorAll("[data-rand]").forEach(function(e){ e.textContent = (d.randuri || {})[e.getAttribute("data-rand")] || ""; });
  if(!d.inscris){
    $("pauzaCard").classList.toggle("ascuns", !d.pauza);
    $("pauzaText").textContent = d.pauza_text || "";
    if(d.pauza && !$("feluri").childElementCount){ $("nume").value = d.nume || ""; $("email").value = d.email || ""; $("automat").checked = !!d.automat; }
    $("titluInvitatie").textContent = d.intrebare || "";
    $("textInvitatie").textContent = d.invitatie || "";
    avantaje(d.avantaje);
    $("antet").textContent = d.antet;
    $("bifaNota").textContent = d.bifa_nota;
    if(!$("feluri").childElementCount){ feluri($("feluri"), d.feluri); }
    return;
  }
  if(!$("feluriMeniu").childElementCount){
    feluri($("feluriMeniu"), d.feluri);
    $("numeMeniu").value = d.nume || ""; $("emailMeniu").value = d.email || "";
    $("automatMeniu").checked = !!d.automat;
    $("numePublic").value = NUME_PUBLIC = d.public || "";
    var md = $("modelDorit"); md.textContent = "";
    (d.modele_test || []).forEach(function(m){ var o = document.createElement("option"); o.value = m[0]; o.textContent = m[1]; md.appendChild(o); });
    md.value = d.model_dorit || ""; MODEL_DORIT = d.model_dorit || "";
    var s = $("felMesaj"); s.textContent = "";
    (d.feluri_mesaj || []).forEach(function(f){ var o = document.createElement("option"); o.value = f[0]; o.textContent = f[1]; s.appendChild(o); });
    if(d.ecran){ $("ecranMesaj").value = d.ecran; }
  }
  $("inscrisDin").textContent = d.din || "";
  $("numeForum").textContent = d.nume_forum || "Apari cu numele dat de forum.";
  $("notaScurta").textContent = d.nota_scurta;
  $("ultima").textContent = d.ultima || "";
  $("automatUltima").textContent = d.automat_text || "";
  arataProfil(d);
  document.querySelectorAll(".forum").forEach(function(e){ e.classList.toggle("ascuns", !d.legare_forum); });
  document.querySelectorAll(".emailcont").forEach(function(e){ e.classList.toggle("ascuns", !d.email_forum); });
  var pagini = (d.pagini || []).map(function(p){ return p[0]; });
  $("r-probe").classList.toggle("ascuns", pagini.indexOf("/probe") === -1);
  var ct = d.canal_testeri;
  $("canalTesteri").classList.toggle("ascuns", !ct);
  if(ct){ $("canalTesteriBifa").checked = !!ct.pornit; $("canalTesteriEticheta").textContent = ct.eticheta; $("canalTesteriNota").textContent = ct.nota || (d.randuri || {}).canal_testeri || ""; }
  $("raspunsuri").textContent = d.raspunsuri || "";
  $("insignaRaspunsuri").textContent = d.insigna_raspunsuri || "";
  $("insignaRaspunsuri").classList.toggle("ascuns", !d.insigna_raspunsuri);
  $("insignaForum").textContent = d.insigna_forum || "";
  $("insignaForum").classList.toggle("ascuns", !d.insigna_forum);
  if(d.forum_verifica && !REVENIT){ REVENIT = true; setTimeout(citeste, 5000); }
  var t = $("trimise"); t.textContent = "";
  (d.trimise || []).forEach(function(r){
    var tr = document.createElement("tr");
    r.forEach(function(x){ var td = document.createElement("td"); td.textContent = x; tr.appendChild(td); });
    t.appendChild(tr);
  });
  $("ultimul").textContent = d.ultimul || "Încă nu a plecat niciun pachet.";
  $("identificator").textContent = d.text_id || "";
}
var REVENIT = false;
function citeste(){
  if(CITIRE){ RECITESTE = true; return Promise.resolve(null); }
  var control = new AbortController(), generatie = ++GENERATIE_CITIRE;
  CITIRE = control;
  $("anuleazaCitirea").classList.remove("ascuns");
  return cerereBeta("/api/beta-tester", "GET", null, control).then(function(d){
    if(generatie !== GENERATIE_CITIRE){ return; }
    if(!d.result){ throw new Error(d.message || "Receptorul nu a putut citi starea."); }
    if(typeof d.inscris !== "boolean" || !Array.isArray(d.feluri) || !d.feluri.length || !d.bifa_nota || (d.nota_veche && !d.nota_noua)){
      throw new Error("Răspunsul receptorului este incomplet.");
    }
    try{ arata(d); }catch(e){ throw new Error("Pagina nu a putut fi afișată: " + e.message); }
    STARE = d;
    $("deAcord").disabled = false;
    $("incarcare").classList.add("ascuns");
    starePagina((d.erori_sectiuni || []).join("\\n"));
  }).catch(function(e){
    if(generatie !== GENERATIE_CITIRE){ return; }
    $("incarcare").classList.add("ascuns");
    if(!STARE){ $("deAcord").disabled = true; }
    eroareBeta(e);
  }).finally(function(){
    if(generatie === GENERATIE_CITIRE){
      CITIRE = null; $("anuleazaCitirea").classList.add("ascuns");
      if(RECITESTE){ RECITESTE = false; return citeste(); }
    }
  });
}
$("reincearca").addEventListener("click", citeste);
$("anuleazaCitirea").addEventListener("click", function(){ RECITESTE = false; if(CITIRE){ CITIRE.abort(); } });
function canalTesteri(){
  var q = new URLSearchParams(); q.set("pornit", $("canalTesteriBifa").checked ? "1" : "0");
  mesaj("Se trimite...");
  cerereBeta("/api/actualizari-testeri", "POST", q).then(function(d){ mesaj(d.message, !d.result); citeste(); }).catch(eroareBeta);
}
function fa(q, dupa){
  mesaj("Se trimite...");
  return cerereBeta("/api/beta-tester-execute", "POST", q).then(function(d){
    if(d.lucrare){ return asteapta(d.lucrare, dupa); }
    mesaj(d.message, !d.result); citeste(); return d;
  }).catch(function(e){ eroareBeta(e); return null; });
}
function asteapta(n, dupa, pas){
  pas = pas || 0;
  return new Promise(function(resolve){ setTimeout(resolve, 500); }).then(function(){
    return cerereBeta("/api/beta-tester-job?n=" + n);
  }).then(function(d){
    if(!d.gata){
      if(pas < 60){ return asteapta(n, dupa, pas + 1); }
      throw new Error("Rezultatul încă nu este confirmat. Verifică starea înainte de a trimite din nou.");
    }
    mesaj(d.message, !d.result);
    if(d.profil){ $("profil").textContent = d.profil; arataProfil(d); }
    if(dupa){ dupa(d); }
    citeste(); return d;
  });
}
$("deAcord").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("fa", "acord"); bifeDin($("feluri"), q);
  q.set("nume", $("nume").value); q.set("email", $("email").value); q.set("nota", $("nota").checked ? "1" : "0");
  q.set("automat", $("automat").checked ? "1" : "0");
  fa(q);
});
$("renunt").addEventListener("click", function(){ mesaj("Nu s-a trimis nimic."); });
$("salveazaBife").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("fa", "bife"); bifeDin($("feluriMeniu"), q);
  q.set("nume", $("numeMeniu").value); q.set("email", $("emailMeniu").value);
  q.set("automat", $("automatMeniu").checked ? "1" : "0"); fa(q);
});
$("trimiteMesaj").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("fa", "mesaj"); q.set("fel", $("felMesaj").value); q.set("text", $("textMesaj").value);
  q.set("ecran", $("ecranMesaj").value); q.set("jurnal", $("jurnalMesaj").checked ? "1" : "0"); q.set("captura", $("capturaMesaj").checked ? "1" : "0");
  var text = $("textMesaj").value;
  fa(q).then(function(d){ if(d && d.result && $("textMesaj").value === text){ $("textMesaj").value = ""; } });
});
$("trimiteAcum").addEventListener("click", function(){ var q = new URLSearchParams(); q.set("fa", "trimite-acum"); fa(q); });
$("trimiteRaportCanal").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("fa", "raport-canal"); q.set("text", $("textRaportCanal").value);
  var text = $("textRaportCanal").value;
  fa(q).then(function(d){ if(d && d.result && $("textRaportCanal").value === text){ $("textRaportCanal").value = ""; } });
});
$("canalTesteriBifa").addEventListener("change", canalTesteri);
function listaCont(id, randuri, gol){
  var c = $(id); c.textContent = "";
  if(!randuri.length){ var p = document.createElement("p"); p.className = "text"; p.textContent = gol; c.appendChild(p); return; }
  randuri.forEach(function(r){
    var d = document.createElement("details"), s = document.createElement("summary"), t = document.createElement("pre");
    s.textContent = r.rand; t.className = "text"; t.textContent = r.text; d.appendChild(s); d.appendChild(t); c.appendChild(d);
  });
}
function arataCont(d){
  var x = d && d.cont;
  $("contDate").classList.toggle("ascuns", !(x && x.stare === "legat"));
  if(!x){ $("contStare").textContent = (d && d.message) || ""; return; }
  $("contStare").textContent = x.stare === "legat" ? x.titlu : (x.text || "");
  if(x.stare !== "legat"){ return; }
  $("contTitluReceptoare").textContent = x.t_receptoare; $("contReceptoare").textContent = x.receptoare;
  $("contTitluMesaje").textContent = x.t_mesaje; listaCont("contMesaje", x.mesaje, x.gol_mesaje);
  $("contTitluAsistente").textContent = x.t_asistente; listaCont("contAsistente", x.asistente, x.gol_asistente);
}
function cereCont(){ var q = new URLSearchParams(); q.set("fa", "cont"); $("contStare").textContent = "..."; return fa(q, arataCont); }
$("cereCont").addEventListener("click", cereCont);
$("r-cont").addEventListener("toggle", function(){ if($("r-cont").open && !$("contStare").textContent){ cereCont(); } });
$("cereRaspunsuri").addEventListener("click", function(){ var q = new URLSearchParams(); q.set("fa", "raspunsuri"); fa(q); });
$("r-raspunsuri").addEventListener("toggle", function(){ if($("r-raspunsuri").open && STARE && STARE.insigna_raspunsuri){ var q = new URLSearchParams(); q.set("fa", "raspunsuri"); fa(q); } });
// A profile read can change the local settings revision. Finish it before starting a write.
var profilInCurs = Promise.resolve();
function cereProfil(q){
  profilInCurs = profilInCurs.then(function(){ return fa(q); });
}
$("r-public").addEventListener("toggle", function(){
  // An assignment may have changed on the server since installation. Read it only on demand.
  if(this.open && STARE && STARE.inscris){ cereProfil(new URLSearchParams({fa: "profil-stare"})); }
});
$("salveazaProfil").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("fa", "profil");
  if($("numePublic").value !== NUME_PUBLIC){ q.set("nume_public", $("numePublic").value); }
  if(STARE.email_forum){ q.set("email", $("emailCont").value); }
  if($("modelDorit").value !== MODEL_DORIT){ q.set("model_dorit", $("modelDorit").value); }
  cereProfil(q);
});
$("nuPublic").addEventListener("click", function(){ cereProfil(new URLSearchParams({fa: "dezleaga"})); });
$("leaga").addEventListener("click", function(){ var q = new URLSearchParams(); q.set("fa", "leaga"); q.set("cod", $("cod6").value); fa(q); });
$("codLegare").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("fa", "cod-legare");
  fa(q, function(d){
    var p = $("legatura"); p.textContent = "";
    if(d.adresa){ var a = document.createElement("a"); a.href = d.adresa; a.target = "_blank"; a.rel = "noopener"; a.textContent = d.adresa; p.appendChild(a); }
  });
});
function dupaStergere(d){ if(d.lucrare){ asteapta(d.lucrare).catch(eroareBeta); }else{ citeste(); } }
$("iesire").addEventListener("click", function(){ var q = new URLSearchParams(); q.set("fa", "iesire"); cuConfirmare("/api/beta-tester-execute", q, dupaStergere); });
$("pauza").addEventListener("click", function(){ var q = new URLSearchParams(); q.set("fa", "pauza"); fa(q); });
$("iesirePauza").addEventListener("click", function(){ var q = new URLSearchParams(); q.set("fa", "iesire"); cuConfirmare("/api/beta-tester-execute", q, dupaStergere); });
$("iesireVeche").addEventListener("click", function(){ var q = new URLSearchParams(); q.set("fa", "iesire"); cuConfirmare("/api/beta-tester-execute", q, dupaStergere); });
$("notaAccept").addEventListener("click", function(){ var q = new URLSearchParams(); q.set("fa", "accepta-nota"); fa(q); });
citeste();
setInterval(function(){ if(STARE && STARE.inscris){ citeste(); } }, 30000);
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
		N_("Reîncearcă"),
		N_("Oprește citirea"),
		N_("Pentru formular, activează JavaScript și reîncarcă pagina."),

		N_("Beta tester"),
		N_("Se citește starea..."),
		N_("Devino beta tester"),
		N_("Numele (opțional)"),
		N_("E-mailul (opțional)"),
		N_("Nota de confidențialitate"),
		N_("Sunt de acord"),
		N_("Renunț"),
		N_("Forumul receptorului"),
		N_("Trimite un mesaj"),
		N_("Raportează canalul ăsta"),
		N_("Ce nu merge (opțional)"),
		N_("Felul"),
		N_("Ecranul sau funcția (opțional)"),
		N_("Atașează jurnalul ultimei erori"),
		N_("Atașează o captură a ecranului (numai meniurile): se face acum, cu ce arată televizorul"),
		N_("Trimite"),
		N_("Răspunsurile echipei"),
		N_("Caută răspunsuri noi"),
		N_("Ce am trimis"),
		N_("Data"),
		N_("Mărimea"),
		N_("Starea"),
		N_("Datele pe care le trimit"),
		N_("Salvează"),
		N_("Ce trimit acum"),
		N_("Probele receptorului"),
		N_("Apariția publică"),
		N_("Opțional: apari cu un nume ales de tine pe pagina testerilor de pe site și la modelul tău. Fără "
			"parole pe receptor."),
		N_("E-mailul (opțional) îți face un cont pe forum: primești o legătură și îți pui parola acolo, de "
			"pe orice aparat."),
		N_("Numele public"),
		N_("Modelul pe care îl testezi"),
		N_("E-mailul pentru cont (opțional)"),
		N_("Nu mai apar public"),
		N_("Codul de 6 cifre de pe site"),
		N_("Leagă cu codul"),
		N_("Leagă de pe acest aparat"),
		N_("Nota întreagă"),
		N_("Ieși din program și șterge datele"),
		N_("Ieși și șterge datele"),
		N_("Pune pe pauză (păstrezi înscrierea)"),
		N_("Pune pe pauză"),
		N_("Ești beta tester"),
		N_("Numele tău pe forum"),
		N_("Trimite acum"),
		N_("Același program e pe televizor, în __DRUM_MENIU__."),
		N_("Mesajul"),
		N_("Contul meu"),
		N_("Reîncarcă contul"),
	),
	"js": (
		N_("Cererea a fost refuzată (HTTP "),
		N_("Răspunsul receptorului nu este JSON valid."),
		N_("Răspunsul receptorului este incomplet."),
		N_("Timpul de așteptare a expirat. Poți reîncerca citirea stării."),
		N_("Citirea stării a fost oprită. Poți reîncerca."),
		N_("Cererea nu este confirmată. Datele completate au fost păstrate."),
		N_("Pagina nu a putut fi afișată: "),
		N_("Rezultatul încă nu este confirmat. Verifică starea înainte de a trimite din nou."),

		N_("Apari cu numele dat de forum."),
		N_("Încă nu a plecat niciun pachet."),
		N_("Receptorul nu a putut citi starea."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Se trimite..."),
		N_("Nu s-a trimis nimic."),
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
