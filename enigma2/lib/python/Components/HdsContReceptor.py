# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsContReceptor.py: „Contul meu” pe receptor (CNT1112A, 11.12.2026): omul vede si pe receptor, ca pe site
# (https://www.hdsatelit.com/cont/beta-tester/), receptoarele contului lui, mesajele lui cu raspunsurile echipei si
# istoricul cererilor de asistenta la distanta. Ecranul (Screens/HdsBetaCont.py) si pagina web (HdsWebControl,
# betatester_web.py) folosesc aceleasi functii de aici.
#
# - porneste(): cererea `cont-receptor` spre serverul testerilor, pe un fir (Components/HdsBetaTester.Cerere), cu
#   identificatorul si cheia profilului receptorului, ca forum-jeton. Serverul da datele contului legat de profilul
#   acestui receptor; legarea o face numai omul („E al meu” sau identificatorul pe site, codul QR); un receptor doar
#   propus unui cont, sau fara cont, nu primeste nimic din cont.
# - citeste(cerere): (ok, mesaj, date) dupa ce cererea s-a terminat.
# - starea(date): "legat" sau "fara_cont" (omul e trimis sa lege receptorul de contul lui din site).
# - textReceptoare / randuriMesaje / randuriAsistente: textele pentru om, pe receptor si in web.
#
# Datele sunt ale omului; identificatorul intreg nu vine niciodata de la server (numai primele 8 cifre).
# Fisierul nu importa nimic din enigma2 la incarcare: probele de pe PC il folosesc direct.

RUTA = "cont-receptor"
SCURT_RAND = 56


def N_(text):
	"""Marcaj pentru xgettext (po/Makefile.am, --keyword=N_), fara efect: textele se traduc la afisare."""
	return text


def _t(text):
	"""Traducerea enigma2, sau textul insusi (probele de pe PC)."""
	if not text:
		return text or ""
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _beta():
	from Components import HdsBetaTester
	return HdsBetaTester


TEXT_FARA_CONT = N_("Receptorul nu e legat de un cont. Intră în contul tău pe hdsatelit.com, la Beta tester, și apasă „E al meu” lângă acest receptor.")
TEXT_NU_E_INSCRIS = N_("Nu ești înscris în programul de beta testeri.")
TEXT_FARA_RUTA = N_("Serverul nu are încă această pagină. Mai încearcă peste câteva zile.")

TEXT_GOL_MESAJE = N_("Nu ai trimis încă niciun mesaj echipei de pe receptor (Beta tester > Trimite un mesaj).")
TEXT_GOL_ASISTENTE = N_("Nu ai cerut încă asistență (Meniu > Setări > Asistență la distanță).")

FELURI = {
	"greseala": N_("Problemă"),
	"idee": N_("Idee"),
	"intrebare": N_("Întrebare"),
	"echipa": N_("Mesaj de la echipă"),
}


def porneste(b=None):
	"""Porneste cererea pe un fir si o intoarce (ecranul asteapta .gata); None daca receptorul nu e inscris."""
	return _beta().cerereProfil(RUTA, b)


def citeste(cerere):
	"""(ok, mesaj, date) pentru o cerere terminata: la ok, date e dictionarul serverului; la nereusita, mesajul pentru om."""
	if cerere is None:
		return False, _t(TEXT_NU_E_INSCRIS), {}
	ok, mesaj = _beta().mesajRaspunsProfil(cerere)
	if not ok:
		if getattr(cerere, "cod", 0) == 404 or (cerere.raspuns or {}).get("eroare") == "ruta":
			return False, _t(TEXT_FARA_RUTA), {}
		return False, mesaj, {}
	date = cerere.raspuns if isinstance(cerere.raspuns, dict) else {}
	if date.get("ok") is not True:
		return False, _t(TEXT_FARA_RUTA), {}
	return True, "", date


def starea(date):
	return "legat" if date.get("legat") is True else "fara_cont"


def textFaraCont(date):
	return _t(TEXT_FARA_CONT)


def _lista(date, nume):
	x = date.get(nume) if isinstance(date, dict) else None
	return [r for r in x if isinstance(r, dict)] if isinstance(x, list) else []


def _ora(text):
	return _beta().oraLocala(text) if isinstance(text, str) and text else ""


def _sir(valoare, maxim=4000):
	return valoare[:maxim] if isinstance(valoare, str) else ""


def scurt(text, maxim=SCURT_RAND):
	text = " ".join(_sir(text, 400).split())
	return text if len(text) <= maxim else text[:maxim - 1].rstrip() + "…"


def durata(secunde):
	try:
		s = int(secunde)
	except (TypeError, ValueError):
		return ""
	return _t("%d s") % s if s < 90 else _t("%d min") % int(round(s / 60.0))


def numeFel(fel):
	return _t(FELURI.get(fel, N_("Mesaj")))


def _stareAsistenta(a):
	if a.get("stare") == "inchis":
		return _t("încheiată")
	if a.get("stare") == "conectat":
		return _t("în curs")
	return _t("neînceput")


def verificari(a):
	"""Cate verificari si actiuni a facut echipa (fara mesajele si intrebarile)."""
	op = a.get("operatii")
	total = 0
	if isinstance(op, dict):
		for nume, n in op.items():
			if nume not in ("mesaj", "intrebare") and isinstance(n, int):
				total += n
	return total


def titluCont(date):
	nume = _sir(date.get("cont"), 100)
	return (_t("Contul „%s” de pe hdsatelit.com") % nume) if nume else _t("Contul tău de pe hdsatelit.com")


def textReceptoare(date):
	rec = _lista(date, "receptoare")
	if not rec:
		return _t("Contul nu are încă niciun receptor.")
	acest = _sir(date.get("acest"), 8)
	parti = []
	for r in rec:
		cap = _sir(r.get("model"), 60) or _t("Receptor")
		if r.get("nume"):
			cap += " (%s)" % _sir(r.get("nume"), 60)
		if acest and r.get("inceput") == acest:
			cap += "   ·   " + _t("acesta")
		rand = [cap]
		if r.get("versiune"):
			rand.append(_t("Imaginea %s") % _sir(r.get("versiune"), 40))
		if r.get("vazut"):
			rand.append(_t("văzut ultima dată: %s") % _ora(r.get("vazut")))
		rand.append(_t("Identificatorul începe cu %s") % _sir(r.get("inceput"), 8))
		if not r.get("activ", True):
			rand.append(_t("ieșit din program"))
		if r.get("asteapta"):
			rand.append(_t("Intră în contul tău de îndată ce receptorul își face profilul."))
		parti.append("\n".join(("   " if k else "") + x for k, x in enumerate(rand)))
	return "\n\n".join(parti)


def randuriMesaje(date):
	"""[(randul din lista, textul intreg)] cele mai noi primele."""
	rez = []
	for m in _lista(date, "mesaje"):
		rasp = [x for x in (m.get("raspunsuri") or []) if isinstance(x, dict)]
		rand = "%s   ·   %s   ·   %s" % (_ora(m.get("primit")), numeFel(m.get("fel")),
			scurt(m.get("text")) or (scurt(rasp[0].get("text")) if rasp else ""))
		if rasp and m.get("fel") != "echipa":
			rand += "   ·   " + _t("are răspuns")
		cap = "%s   ·   %s   ·   %s" % (numeFel(m.get("fel")), _ora(m.get("primit")), _sir(m.get("model"), 40))
		parti = [cap]
		if _sir(m.get("text")).strip():
			parti.append(_sir(m.get("text")).strip())
		for x in rasp:
			parti.append(_t("Răspunsul echipei") + " (%s):\n%s" % (_ora(x.get("cand")), _sir(x.get("text"))))
		rez.append((rand, "\n\n".join(parti)))
	return rez


def randuriAsistente(date):
	"""[(randul din lista, textul intreg)]: data, durata, ce s-a scris pe ecran."""
	rez = []
	for a in _lista(date, "asistente"):
		rand = "%s   ·   %s" % (_ora(a.get("cand")), _stareAsistenta(a))
		if a.get("secunde"):
			rand += "   ·   " + _t("Durată: %s") % durata(a.get("secunde"))
		rand += "   ·   " + _sir(a.get("model"), 40)
		parti = [rand]
		v = verificari(a)
		if v:
			parti.append(_t("Verificări și acțiuni făcute de echipă pe receptorul tău: %d") % v)
		mesaje = [x for x in (a.get("mesaje") or []) if isinstance(x, dict)]
		if mesaje:
			parti.append(_t("Ce ți-am scris pe ecran") + ":")
			for x in mesaje:
				t = _sir(x.get("t"), 1500)
				if x.get("r"):
					t += "\n   " + _t("Ai răspuns: %s") % _sir(x.get("r"), 200)
				parti.append("- " + t)
		rez.append((rand, "\n\n".join(parti)))
	return rez


def pentruWeb(date):
	"""Dictionarul pentru pagina web (fara HTML; pagina il pune cu textContent)."""
	stare = starea(date)
	rez = {"stare": stare, "titlu": titluCont(date) if stare == "legat" else ""}
	if stare != "legat":
		rez["text"] = textFaraCont(date)
		return rez
	rez.update({"t_receptoare": _t("Receptoarele mele"), "t_mesaje": _t("Mesajele mele și răspunsurile echipei"),
		"t_asistente": _t("Cererile mele de asistență la distanță"),
		"gol_mesaje": _t(TEXT_GOL_MESAJE), "gol_asistente": _t(TEXT_GOL_ASISTENTE)})
	rez["receptoare"] = textReceptoare(date)
	rez["mesaje"] = [{"rand": r, "text": t} for r, t in randuriMesaje(date)]
	rez["asistente"] = [{"rand": r, "text": t} for r, t in randuriAsistente(date)]
	return rez
