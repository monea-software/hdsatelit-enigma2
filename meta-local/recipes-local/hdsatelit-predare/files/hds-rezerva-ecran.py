#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# hds-rezerva-ecran.py: imaginea de pe televizor si pagina web ale caii de rezerva (tools/hds-rezerva.sh), cand
# enigma2 nu ajunge la interfata. Ruleaza numai in fereastra de rezerva, cu enigma2 oprit, cu python3 -I -S -B: numai
# modulele de baza (os, sys, struct, zlib, binascii, fcntl), fara Pillow, fara FreeType, fara enigma2.
#
# Fazele (faza= in date.txt): pornire (pasul pornirii, cat urmarirea din hds-rezerva.sh vede pornirea inainte de enigma2:
# titlul "HD Satelit porneste...", pasul, cat dureaza de obicei), lent (pornirea dureaza mai mult decat de obicei) si cod
# (diagnosticul), plus actualizare (MI6 0.7.5: tools/hds-actualizare-intrerupta.py termina o actualizare oprita la
# jumatate). La pornire, lent si actualizare nu se scrie pagina, iar la pornire imaginea nu se scrie daca enigma2 a pornit
# intre timp (ecranul e al lui).
# Intrarea: --date <date.txt> (randurile cheie=valoare scrise de hds-rezerva.sh), --dosar <dosarul din RAM>,
# --python <dosarul Python al enigma2> (pentru textele din Components/HdsDiagnostic.py, TEXTE_REZERVA, in cele 13
# limbi), --fb <dispozitivul fb>, --jurnal <hds-caderi.log>, optional --geometrie LxIxBPP (cand fb nu raspunde la
# ioctl, de pilda un fisier in probe) si --fara-fb.
# Iesirea: <dosar>/index.html si <dosar>/diagnostic.txt (pagina si textul de copiat; peste cele simple ale scriptului)
# si imaginea pe fb: fundal inchis, titlul, codul mare, fraza codului, rugamintea de poza, forumul si adresa de e-mail,
# adresa paginii, apoi randurile tehnice (ce a citit receptorul si ce asteapta software-ul).
#
# Literele: tabelul de mai jos, facut pe PC de tools/hds-rezerva-litere.py din DejaVuSansMono-Bold.ttf (licenta in
# /usr/share/fonts/DejaVuSansMono-Bold.license), celule de LITERE_LATIME x LITERE_INALTIME, 4 trepte de acoperire.
# Marite de 2 sau 3 ori pentru cod si adresa. O litera fara desen devine "?".
# Ecranul: geometria din FBIOGET_VSCREENINFO / FBIOGET_FSCREENINFO (si /sys/class/graphics/fb0/stride), pixelii dupa
# pozitiile culorilor date de driver (ARGB8888 pe HiSilicon; 16 biti merge si el), scrisi in pagina vazuta acum
# (yoffset), cu alfa plin. Totul se compune in memorie si se scrie o data.
# Pornirea cu nucleul altui loc (Components/HdsDiagnostic.pornireAmestecata, din --python; numai citire, fara montare):
# in faza cod, ce s-a intamplat si locul acestui software stau imediat dupa fraza codului (pe ecran numai aceasta
# propozitie, in pagina si in diagnostic.txt si nucleul pornit fata de cel al imaginii), iar rugamintea de poza nu se mai
# pune (raportul pornirii ratate are deja toate datele); campurile pornire si nucleu_pornit intra in date (tabelul
# paginii, randurile tehnice, codul QR). --radacina numai pentru probe.
# Nimic personal: numai campurile din date.txt (fara MAC, fara serie, fara jeton) si ultimele randuri din
# hds-caderi.log (texte fixe), curatate la ASCII si trecute prin faraAdrese (ca rz_filtru din hds-rezerva.sh): o
# adresa cu schema (si forma %3a//), un utilizator:parola@ si o adresa MAC devin un text fix.

import binascii
import os
import re
import struct
import sys
import zlib

LIMBI = ('ar', 'bg', 'ca', 'cs', 'da', 'de', 'el', 'en', 'es', 'et', 'fi', 'fr', 'fy', 'hr', 'hu', 'is', 'it', 'ka', 'lt', 'lv', 'nl', 'no', 'pl', 'pt', 'ro', 'ru', 'sk', 'sl', 'sq', 'sr', 'sv', 'tr', 'uk', 'uz', 'zh')
CALE_SETARI = "/etc/enigma2/settings"
FORUM = "https://stb.hdsatelit.com/forum/"
EMAIL = "contact@hdsatelit.com"

# textele de rezerva, cand Components/HdsDiagnostic.py lipseste sau nu are limba (celelalte limbi vin de acolo)
TEXTE = {
	"ro": {
		"titlu_E1": "Software pentru alt receptor",
		"titlu_E2": "Receptorul nu poate fi recunoscut",
		"titlu_E3": "Interfața nu pornește",
		"rugaminte": "Fă o poză acestui ecran și trimite-o pe forumul unde ai găsit software-ul sau la "
			"contact@hdsatelit.com.",
		"qr": "Scanează codul din dreapta cu telefonul: raportul ne ajunge singur.",
		"pagina": "Toate datele, de copiat, din calculator sau telefon:",
		"reincercare": "Interfața se încearcă din nou peste %d minute.",
		"coduri": "Coduri:",
		"porneste": "HD Satelit pornește…",
		"pasul": "Pasul pornirii: %s",
		"obisnuit": "De obicei pornirea durează sub un minut.",
		"lent": "Pornirea durează mai mult decât de obicei…",
		"lent2": "Dacă nu se schimbă nimic, aici apare în curând codul de diagnostic.",
		"actualizare": "Se termină actualizarea software…",
		"actualizare2": "Nu opri receptorul. Pe un stick USB poate dura câteva minute; interfața pornește singură la sfârșit.",
		"E306": "Pornirea s-a oprit înainte de interfață, la pasul arătat pe afișaj.",
		"E101": "Procesorul receptorului nu este cel pentru care e făcut software-ul.",
		"E102": "Driverul spune alt tip de placă decât cel pentru care e făcut software-ul.",
		"E103": "Eticheta din memoria receptorului spune alt tip de placă.",
		"E104": "Placa receptorului (antetul de fabrică) este alta.",
		"E105": "Partițiile din memoria receptorului sunt așezate altfel.",
		"E106": "Partiția nucleului sau a sistemului e în alt loc sau are altă mărime.",
		"E107": "Memoria internă are altă mărime decât la modelul pentru care e software-ul.",
		"E108": "Arborele dispozitivelor arată alt model de receptor.",
		"E208": "Modelul plăcii nu s-a putut citi.",
		"E199": "O altă valoare a receptorului nu se potrivește.",
		"E201": "Procesorul nu s-a putut citi: driverul procesorului nu s-a încărcat.",
		"E202": "Tipul plăcii nu s-a putut citi: driverul plăcii nu s-a încărcat.",
		"E204": "Placa nu s-a putut citi din antetul de fabrică.",
		"E205": "Partițiile nu s-au putut citi din linia de pornire.",
		"E206": "Partiția nucleului sau a sistemului nu s-a găsit.",
		"E290": "Semnul receptorului din software este stricat.",
		"E291": "Verificarea de la pornire nu a dat niciun rezultat.",
		"E301": "Interfața a căzut de mai multe ori la pornire și a pornit în modul sigur.",
		"E303": "Interfața nu pornește deloc.",
		"E304": "Driverele receptorului lipsesc sau nu s-au încărcat.",
		"E305": "Interfața nu a apărut în 5 minute: s-a blocat la pornire.",
		"E302": "Interfața cade și în modul sigur.",
		"E309": "Interfața s-a oprit la pornire din alt motiv.",
		"amestec": "Receptorul a pornit cu nucleul locului %(nucleu)s și cu sistemul locului %(sistem)s; locul acestui "
			"software este %(sistem)s.",
		"nucleu_strain": "Nucleul pornit (%(pornit)s) nu este al acestui software (%(imagine)s), deci driverele nu se "
			"încarcă.",
		"stick_lent": "Interfața așteaptă o citire de pe stickul USB %(disc)s: stickul e lent sau are erori. Pornește altă "
			"imagine sau mută imaginea pe alt stick.",
	},
	"en": {
		"titlu_E1": "Software for another receiver",
		"titlu_E2": "The receiver cannot be recognised",
		"titlu_E3": "The interface does not start",
		"qr": "Scan the code on the right with your phone: the report reaches us by itself.",
		"rugaminte": "Take a photo of this screen and send it to the forum where you found the software or to "
			"contact@hdsatelit.com.",
		"pagina": "All the data, to copy, from a computer or a phone:",
		"reincercare": "The interface is tried again in %d minutes.",
		"coduri": "Codes:",
		"porneste": "HD Satelit is starting…",
		"pasul": "Start step: %s",
		"obisnuit": "The start usually takes less than a minute.",
		"lent": "The start takes longer than usual…",
		"lent2": "If nothing changes, the diagnostic code appears here soon.",
		"actualizare": "Finishing the software update…",
		"actualizare2": "Do not turn the receiver off. On a USB stick this can take a few minutes; the interface starts by itself at the end.",
		"E306": "The start stopped before the interface, at the step shown on the display.",
		"E101": "The processor of the receiver is not the one the software is made for.",
		"E102": "The driver reports another board type than the one the software is made for.",
		"E103": "The label in the memory of the receiver names another board type.",
		"E104": "The board of the receiver (the factory header) is another one.",
		"E105": "The partitions in the memory of the receiver are laid out differently.",
		"E106": "The kernel or system partition is in another place or has another size.",
		"E107": "The internal memory has another size than on the model the software is made for.",
		"E108": "The device tree identifies another receiver model.",
		"E208": "The board model could not be read.",
		"E199": "Another value of the receiver does not match.",
		"E201": "The processor could not be read: the processor driver did not load.",
		"E202": "The board type could not be read: the board driver did not load.",
		"E204": "The board could not be read from the factory header.",
		"E205": "The partitions could not be read from the boot line.",
		"E206": "The kernel or system partition was not found.",
		"E290": "The receiver mark in the software is damaged.",
		"E291": "The check at start gave no result.",
		"E301": "The interface crashed several times at start and started in safe mode.",
		"E303": "The interface does not start at all.",
		"E304": "The drivers of the receiver are missing or did not load.",
		"E305": "The interface did not appear in 5 minutes: it got stuck at start.",
		"E302": "The interface also crashes in safe mode.",
		"E309": "The interface stopped at start for another reason.",
		"amestec": "The receiver started with the kernel of slot %(nucleu)s and the system of slot %(sistem)s; the slot "
			"of this software is %(sistem)s.",
		"nucleu_strain": "The running kernel (%(pornit)s) is not the one of this software (%(imagine)s), so the drivers "
			"do not load.",
		"stick_lent": "The interface is waiting for a read from the USB stick %(disc)s: the stick is slow or has errors. "
			"Start another image or move the image to another stick.",
	},
}

# randurile tehnice de pe ecran: (cheia din date.txt, eticheta, cheia valorii asteptate)
# (cele mai importante intai: pe 720p incap mai putine)
RANDURI_TEHNICE = (
	("pornire", "pornire", None),
	("nucleu_pornit", "nucleu pornit", "nucleu_imagine"),
	("model_id", "model placa", "asteptat_model_id"),
	("cip", "cip", "asteptat_cip"),
	("boxtype", "boxtype", "asteptat_boxtype"),
	("hw", "hw", "asteptat_hw"),
	("lipsa", "lipsa", None),
	("module_lipsa", "module lipsa", None),
	("cauza", "cauza", None),
	("kernel", "kernel", None),
	("eticheta", "eticheta", None),
	("emmc", "emmc KiB", None),
	("radacina", "radacina", None),
	("e2_stare", "enigma2", None),
)

CULORI = {
	"fundal": (16, 20, 28),
	"titlu": (255, 210, 90),
	"cod": (255, 112, 90),
	"text": (236, 240, 248),
	"adresa": (120, 200, 255),
	"gri": (150, 160, 176),
	"bara": (56, 66, 84),
}


# ---------------------------------------------------------------- datele si textele

def citesteDate(cale):
	"""date.txt -> dict; cheile repetate (lipsa=) se aduna cu spatiu intre ele"""
	date = {}
	try:
		with open(cale, "rb") as f:
			for rand in f.read(65536).decode("utf-8", "replace").splitlines():
				if "=" not in rand:
					continue
				k, v = rand.split("=", 1)
				k = k.strip()
				if k == "cauza":
					v = textAscii(v)
				if k in date and v:
					date[k] = (date[k] + " " + v).strip()
				else:
					date[k] = v.strip()
	except (IOError, OSError):
		pass
	return date


_ADRESA = re.compile(r'[A-Za-z][A-Za-z0-9+.-]*(?:://|%3[aA]//)[^ "<>]*')
_UTILIZATOR = re.compile(r'[^ /@:"<>]+:[^ /@"<>]*@[^ "<>]+')
_MAC = re.compile(r'(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}')
_MAC_LIPIT = re.compile(r'((?:mac|ether|hwaddr|bdaddr)[ =:]*)[0-9A-Fa-f]{12}', re.I)


def faraAdrese(text):
	text = _ADRESA.sub("<adresa ascunsa>", text)
	text = _UTILIZATOR.sub("<adresa ascunsa>", text)
	text = _MAC.sub("<mac ascuns>", text)
	return _MAC_LIPIT.sub(r"\1<mac ascuns>", text)


def textAscii(text, maxim=200):
	return faraAdrese("".join(c for c in text if " " <= c <= "~"))[:maxim]


def texteDiagnostic(dosar_python):
	"""TEXTE_REZERVA din Components/HdsDiagnostic.py ({limba: {cheie: text}}), sau {} cand nu se poate citi"""
	if not dosar_python or not os.path.isdir(os.path.join(dosar_python, "Components")):
		return {}
	try:
		sys.path.insert(0, dosar_python)
		from Components import HdsDiagnostic
		t = getattr(HdsDiagnostic, "TEXTE_REZERVA", None)
		return t if isinstance(t, dict) else {}
	except BaseException as e:
		print("textele din HdsDiagnostic nu se pot citi: %r" % (e,))
		return {}


def alegeLimba(date, texte_diag, cale_setari=None):
	"""Setarea salvata este citita si cand date.txt vine de la o pornire mai veche."""
	setari = citesteDate(CALE_SETARI if cale_setari is None else cale_setari)
	valoare = setari.get("config.osd.language", "")
	if not re.fullmatch(r"[A-Za-z]{2,3}(?:[_-][A-Za-z0-9-]+)?", valoare):
		return "en"
	limba = re.split("[_-]", valoare, maxsplit=1)[0].lower()
	return limba if limba in LIMBI else "en"


def texte(limba, texte_diag):
	"""textele limbii: ale noastre (romana sau engleza ca baza), peste ele cele din HdsDiagnostic"""
	t = dict(TEXTE["en"])
	t.update(TEXTE.get(limba, {}))
	for k, v in (texte_diag.get(limba) or {}).items():
		if isinstance(k, str) and isinstance(v, str) and v:
			t[k] = v
	return t


def pornireAmestecata(dosar_python, radacina=None):
	"""Components/HdsDiagnostic.pornireAmestecata (nucleul unui loc cu sistemul altuia, nucleul pornit fara module in
	imagine), sau None (fara modul, nimic de spus, orice eroare)"""
	if not dosar_python or not os.path.isdir(os.path.join(dosar_python, "Components")):
		return None
	try:
		if dosar_python not in sys.path:
			sys.path.insert(0, dosar_python)
		from Components import HdsDiagnostic
		f = getattr(HdsDiagnostic, "pornireAmestecata", None)
		return f(radacina or None) if f else None
	except BaseException as e:
		print("pornirea nu s-a putut citi: %r" % (e,))
		return None


def punePornirea(date, pa):
	"""Campurile pornirii amestecate in date (numai litere, cifre si semne simple)"""
	if not pa:
		return
	if pa.get("nucleu") and pa.get("sistem"):
		date["pornire_nucleu"], date["pornire_sistem"] = textAscii(str(pa["nucleu"]), 8), textAscii(str(pa["sistem"]), 8)
		date["pornire"] = "nucleul locului %s, sistemul locului %s" % (date["pornire_nucleu"], date["pornire_sistem"])
	if pa.get("pornit") and pa.get("imagine"):
		date["nucleu_pornit"], date["nucleu_imagine"] = textAscii(pa["pornit"], 60), textAscii(pa["imagine"], 60)


def frazePornire(date, t):
	"""Propozitiile pornirii amestecate, in limba ecranului; [] fara ea"""
	rez = []
	for cheie, valori in (("amestec", {"nucleu": date.get("pornire_nucleu"), "sistem": date.get("pornire_sistem")}),
			("nucleu_strain", {"pornit": date.get("nucleu_pornit"), "imagine": date.get("nucleu_imagine")})):
		if not all(valori.values()):
			continue
		try:
			rez.append(t.get(cheie, "") % valori)
		except (KeyError, TypeError, ValueError):
			rez.append((TEXTE["en"].get(cheie) or "") % valori)
	return [x for x in rez if x]


# E305 cu enigma2 oprit intr-o citire de pe disc (starea D si o functie de I/O a nucleului in wchan) si cu sistemul pe un
# disc USB (/dev/sd*): stickul de pe care porneste imaginea e lent sau are erori (rapoartele E305 de pe Vu+ Zero 4K pornit
# de pe sda1, 24.11). Fara wchan citit sau cu sistemul in memoria interna nu se spune nimic in plus: raman randurile tehnice.
_ASTEPTARE_DISC = re.compile(r"^D +\S*(lock_page|wait_on_page|folio_wait|io_schedule|bit_wait_io|wait_on_buffer|blk|jbd2|"
	r"ext4|fat_|squashfs|filemap|sync_page|mpage|usb)", re.I)


def frazeCauza(date, t):
	"""Ce poate face utilizatorul cand cauza se vede din date (E305 pe un stick USB lent), in limba ecranului; [] altfel"""
	coduri = (date.get("coduri") or date.get("cod") or "").split()
	disc = (date.get("radacina") or "").split(" ")[0]
	if "E305" not in coduri or not re.match(r"^sd[a-z]+[0-9]*$", disc) or not _ASTEPTARE_DISC.match(date.get("e2_stare") or ""):
		return []
	try:
		return [t.get("stick_lent", "") % {"disc": disc}]
	except (KeyError, TypeError, ValueError):
		return [TEXTE["en"]["stick_lent"] % {"disc": disc}]


def grupa(cod):
	if cod.startswith("E1"):
		return "titlu_E1"
	if cod.startswith("E2"):
		return "titlu_E2"
	return "titlu_E3"


def frazaCod(cod, t):
	"""fraza codului; un cod necunoscut aici primeste fraza generala a grupei lui"""
	if t.get(cod):
		return t[cod]
	return t.get({"titlu_E1": "E199", "titlu_E2": "E291"}.get(grupa(cod), "E309"), "")


def reincercare(t, date):
	try:
		minute = max(1, (int(date.get("durata") or 300) + 59) // 60)
	except ValueError:
		minute = 5
	try:
		return t.get("reincercare", "") % minute
	except (TypeError, ValueError):
		return t.get("reincercare", "")


def adresa(date):
	ip = date.get("ip") or ""
	port = date.get("port") or "80"
	if not ip:
		return ""
	return "http://%s/" % ip if port == "80" else "http://%s:%s/" % (ip, port)


def randuriTehnice(date):
	r = []
	for k, eticheta, asteptat in RANDURI_TEHNICE:
		v = date.get(k)
		if not v:
			continue
		rand = "%s: %s" % (eticheta, v)
		if asteptat and date.get(asteptat) and date.get(asteptat) != v:
			rand += " (%s)" % date.get(asteptat)
		r.append(textAscii(rand, 160))
	if date.get("nepotriviri"):
		r.append("nepotriviri: " + textAscii(date["nepotriviri"], 120))
	model = date.get("model") or ""
	if model:
		r.append(textAscii("%s (%s) %s" % (model, date.get("masina", ""), date.get("imagine") or date.get("versiune", "")),
			160))
	return r


# ---------------------------------------------------------------- pagina

def _esc(text):
	return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def jurnalCaderi(cale, randuri=15):
	try:
		with open(cale, "rb") as f:
			f.seek(0, 2)
			marime = f.tell()
			f.seek(max(0, marime - 8192))
			text = f.read().decode("utf-8", "replace")
	except (IOError, OSError):
		return []
	return [textAscii(r, 200) for r in text.splitlines()[-randuri:]]


def textComplet(date, t, t_en, jurnal):
	cod = date.get("cod", "")
	coduri = (date.get("coduri") or cod).split()
	r = ["HD Satelit " + cod, t.get(grupa(cod), ""), ""]
	for c in coduri:
		r.append("%s: %s" % (c, frazaCod(c, t)))
	pornire, pornire_en = frazePornire(date, t), frazePornire(date, t_en)
	r += pornire + frazeCauza(date, t)
	# cu pornirea amestecata nu se cere poza: raportul are datele
	r += ["", t.get("rugaminte", "")] if not pornire else []
	if t is not t_en:
		r += ["", t_en.get(grupa(cod), "")] + ["%s: %s" % (c, frazaCod(c, t_en)) for c in coduri] + pornire_en + \
			frazeCauza(date, t_en) + ([t_en.get("rugaminte", "")] if not pornire else [])
	r += ["", FORUM, EMAIL, ""]
	for k in sorted(date):
		r.append("%s=%s" % (k, date[k]))
	if jurnal:
		r += ["", "hds-caderi.log:"] + jurnal
	return "\n".join(r) + "\n"


def scriePagina(dosar, date, t, t_en, jurnal):
	cod = date.get("cod", "")
	coduri = (date.get("coduri") or cod).split()
	text = textComplet(date, t, t_en, jurnal)
	h = ['<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">',
		"<title>HD Satelit %s</title>" % _esc(cod),
		"<style>body{font-family:sans-serif;background:#10141c;color:#eef0f8;margin:16px;max-width:60em}"
		"h1{color:#ffd25a;font-size:1.4em}.cod{color:#ff705a;font-size:3em;font-weight:bold;margin:.2em 0}"
		"a{color:#78c8ff}td{padding:2px 8px;vertical-align:top;word-break:break-all}"
		".pornire{color:#ffd25a;font-weight:bold}"
		"textarea{width:100%;height:16em;background:#0a0d12;color:#eef0f8}</style></head><body>",
		"<h1>%s</h1>" % _esc(t.get(grupa(cod), "")),
		'<p class="cod">%s</p>' % _esc(cod)]
	for c in coduri:
		h.append("<p><b>%s</b>: %s</p>" % (_esc(c), _esc(frazaCod(c, t))))
	pornire = frazePornire(date, t)
	for fraza in pornire + frazeCauza(date, t):
		h.append('<p class="pornire">%s</p>' % _esc(fraza))
	if not pornire:
		h.append("<p>%s</p>" % _esc(t.get("rugaminte", "")))
	h.append('<p><a href="%s">%s</a> &nbsp; <a href="mailto:%s?subject=HD%%20Satelit%%20%s">%s</a></p>'
		% (FORUM, FORUM, EMAIL, _esc(cod), EMAIL))
	h.append("<p>%s</p>" % _esc(reincercare(t, date)))
	h.append("<table>")
	for k in sorted(date):
		h.append("<tr><td>%s</td><td>%s</td></tr>" % (_esc(k), _esc(date[k])))
	h.append("</table>")
	if jurnal:
		h.append("<h2>hds-caderi.log</h2><pre>%s</pre>" % _esc("\n".join(jurnal)))
	h.append("<p>%s</p><textarea readonly>%s</textarea>" % (_esc(t.get("pagina", "")), _esc(text)))
	h.append('<p><a href="/diagnostic.txt">diagnostic.txt</a></p></body></html>')
	for nume, continut in (("diagnostic.txt", text), ("index.html", "\n".join(h) + "\n")):
		cale = os.path.join(dosar, nume)
		with open(cale + ".nou", "w", encoding="utf-8") as f:
			f.write(continut)
		os.replace(cale + ".nou", cale)


# ---------------------------------------------------------------- literele

# LITERE-INCEPUT (facut de tools/hds-rezerva-litere.py din DejaVuSansMono-Bold.ttf; nu se scrie de mana)
LITERE_LATIME = 18
LITERE_INALTIME = 36
LITERE_INTERVALE = [(0x0020, 0x007E), (0x00A0, 0x00FF), (0x0100, 0x017F), (0x0218, 0x021B), (0x0370, 0x03FF), (0x0400, 0x045F), (0x2013, 0x2014), (0x2018, 0x201E), (0x2026, 0x2026)]
LITERE_DATE = (
	"eNrtfU2s5NaVHn+sx0CVDL2wlBk14NJCi8gBzE0WEyAyqx1gZuGFetE9iziAvHCAIOPBm6UDOM2SvNDCC9VMEi+yiLzQIlGCdBZaKIC6WW0tBEQLsdsY"
	"zFLU6MnW2ItmW2w132uSN+c7916yql5VPdZ7rCpSeQT6Q78ieXl5eO6555x7zrmG8ZU7pv75YezNQYOWWznG/tRrAl2l+DC3jMjNTSMeFIaROHcI7MBI"
	"hRBuDUYxHRpGGbmGEcYDwwiSgUG/C7MGaslES8ZMSym11NoxnIMjcWBQFzxjCoiCV75txMPhCwDqgUcQhQR01sJ19N9U4KOLkOAVgVaEMQHEV94MjViI"
	"ADA0Rie4Y+FpEjY9Jnj7FM3lnziG8R+mRLmbU1f9j3+jsxObrjs2qcNX6PLbBghoGKObeMkDOvXC2U2oR7VyHIXUlVIMjJEgGIurTxtTND4G4cYgnMEE"
	"Kh38ST2Jif5G+iCI3fx1Qd/eEn9HUDwmyIVT2Kmw80EszMw7EkZCrGLRRxG2cXyYuzuWG105EqKdkdsEhQl60r9RqDsZAWJIjARcl4BI6dnA1/EdfG9U"
	"vTS3zM+QT+Pncg82OepbU0c/LR5WwrfikJGonibMOSit078JfQffy3zG7cX1m8+TavNjNFQwGQ1/YCTfG5ZGHD4Iwd4sFEwJ/CefSP50WMiL63u7coz9"
	"NZBjWNWw/uJ+HFGwAmbGx0BzSWbtqFeQjovQ7yMKV0BbR47Bewf/CzQDQqMwIlcLoxRjPMcnLAx9baXX8bWYFuW1ma2bLHSTo+pablJea1+gxzFevxCO"
	"lAzTMPZJppKEij2SVYlHUisZAl4hZSJ50xdmyvDKUJjEl4DqElzMt3ED3JSUPmhePqid41iwxqPhv1TitRWIMHfX0E6XR+UtA1qBAxgayT9OfeMHcoxP"
	"wwp4yAMSfOEc3FAOoH9Yik9T/F4MlHIyRZcTn7UvUvhqaKnPJ6QjxVCPCHxSII8C6jP3tJ7Hjnw8fVBNMTyZ+fqNZqdJ+ecLUK7SgyPWvX3AwLhWhmZr"
	"zJGBagUArDcWrB0PQXzMg48J8t9DySfuHQUEU58gHhKkA4LMBuDD16BF8BJoRSqxal8DC4xlgC8bgWDyuoO0Yp/xKTZ+HieSA/oUkuHAeqPysL0pWpAa"
	"n8HWKAXG+cFL4Ifnjcir9Jo3yHbRDw8I7pGM8CEofMgNzyglxAz4LcLZqbjHWosPucF6d1vzHZTyGVCkk+PN14MrAwPnGGEFRHBpq7E2rm6QE7OvR2k6"
	"rO6au6FtO2XMVmBI3Y0gY+PhSAH9qaStAROWPoot5W4UUFdjFs2uMQf4LQ5IokyF0EL6qL0xeAQygeGmrG0GYMIhcUfiUsdTFwJgHugsOpQKFr7oEFH7"
	"2KsMBnrBMVT9qUOje4oRwAbvqPS6rThsXd/YUZ/jmuXnLZbMbrHDY4yaYxtDnji4pA+ciUNjIogxM2gQGY9PBvzJJ/gSeTHfJhuQTe36wFxh17DR2Z0d"
	"/4T7cgAIuVdXQEmQ7wiUJJnLws5WcEx/HvFX4M9xRd92oJtq82BRX5LIGEMsjYckvsbmuNI3olozGsxK5dqTwPNODTMtD9edbeeYwFVXkJAeQQWLwqs0"
	"v7lkrdEYSezcLL60C3ov+w6JOPtmMixsP7FT20/thMBK1P/wG5+9jety3JFbxWObhxu/5FQcHEG8CgyLc0nBRGhgpS1jvxu+dn5CUHxJjyofEYkF9X8k"
	"iFjjkJ48DiCB/akPIc1exFDNpphTUgIzGxilRdNgYec2TYeFLb9UCwfpiQcAT2m5boRHjtRz1f+isLrEUf+T1/ElNDVrKKr/CYKJsOD9rRTSg7Y4gr9M"
	"grmsAIjBMTGsGUONGCkj39eCNa6Z2Jv7jS/RhsJINsBNyUa5+fYmwgRCYMZOGfLcTYRNhmOpOGizj8bfWjDVxXwbNzCni/KD2hIbRIMZWKBpDYptNay8"
	"7tRts823pvOTvltD/aUXgGVJDSuvWwvt6vwCQhpamnMMEzQGd45mNGLWEdIZSGmAARIGzygsuriw6LbCogYKi5oqLTSKOYZEEj+oHX6u3RPrYd42aHzb"
	"PLTGz+EMKH9xa7DYfEueL+HPQvPRdQq+Bgn4AljpHTBQ6hSudBPErKactCY3MAc4mDosOXW4ZAWmLlkYqVvS/PEyPS39KFQrailJDHSDwTTSkObL1Ccb"
	"MXVz6p+bYrKJfTULScuGW5bzTFvzYK0NbQegmtbQkl7skSqZ+VMNQUQQxlCEE4InD0s7e/xlYWdfnOQEguDTkOBXAcH7vgZSJppAS7wBpwRNWAQBIAQI"
	"BgtgEzxxCH43IPjQJfjZkOB7PsGA4Q6gAOSkfgwyQAKIARFgChiLtgzvJb6C2IcbCLIpHUotSFjZWuBL0sq1yw1wU9yoXAVoz1cQi9DCwPaURPIi+JBp"
	"4JAMYChtDfiTT0SiEl+easCbV55Wwbbo7C+js7kpncU8nV2YZAM9qbIdPuKXePpceh31WWtfUOniUHpdKr1O/49/O4K/jrqRQORKfW1IYpgmcA/3sk4Y"
	"6IuVTgjHaeEQtLbejeAH9gSymyoOJniu8ceA55Ungh0T0NjH7A0oQLCIJ6CUXdTSG2o+D/hLQGLhLQ/jUHolI/Z9HbfGz4tWfstz9yK00+ezhUJT0KaW"
	"ZmoS9dJalD7Gz1tzjEojk8xNm21O+cj6uXIVqlqKCshoZfOVDdmRAO/AuDXEI1fZusWJo41gANvEbB0nbal1WAFJXIZSA00eBAXpE4Pirp86+S8B94PU"
	"zu+HGc2DIsOMCDg5tlKaJa2U5kszoZmTgGaShCZSSec4mCpxzW/ezkEKTuHwp+XlvUjNBnAaP8QqyhMXBHMUwZhW0mMY1t4FW60AihOXhmkCiRkpiZlC"
	"ePBnpAflTjt9LuF2QKN1x005jcEhzj1QHx7Sov7c3Ps43MsYhNVh1wDJxY5QMCA73PxqVWugXHNRs5OpWh8Udg1t9HcwB3VozpZh/rmb99vWq+a8fs4R"
	"i7ymzqvrcp2dV9yzKnyIr+aV+XF99Z36akuv6vPVstmhXv2Xzd6pmt08BmMOjF3B4nM3d3AE2sfIA0xG2j3CohQvBNFD8va09a/KgQhTt4bVViBzVclc"
	"xZxXsejI7z0RTkidm6qQV5q7n51opjxG+C28ZRCRsMtIxcb8kbkMMKaCI3U2EgFJwHLQgm0lfVpnQHlgJA+kwqyXugNomz5PQKShLAKf4Ev4Yr6NG/BK"
	"Zzd0Vt68EIMTK+7OW1JdXuaYnnFCS42aLubbZAOTdvx1Z8fmHH9PQNNX68QJVozTIek+GRwu2WAJsCcGlyTV8jI3wE3t5FDWoqusmBC+cE+tSEBrLq0F"
	"oyGtQ1xD4zPcpjyuZBB9v40eIX5qXMVPLfneiy7v+GIevR0tv34fPulQSIJxNEHiTVWEAWTEIsjQA28h9IB54/t1xC7xy8GRipTgeAbjpJm12Ig2pPbG"
	"ofR+EG+IT0Ko8QTQ4DeH7bgW548pu6Qr2NzJeErVvdCMaa2ABcGCddIK1tzWGHRsd8RrcPxafnOltBFvjIUV+xE+beqBVQbEGwLeshAjVHryDekVjwMy"
	"nmKfpEnsJ7gYkT/UAJpCK0YLk0omg4s0NAnWbwqzvhwtls6reG7sSTh+PSAd9YHgwHIr/9sgt/L3/czOXzsX7KLPnZIbG3tN1TwIF5w31pEDyoVUVqCc"
	"SXwJT5p8W9v+57NUPxo3F9TrwkqvOzhDi2zpaF1HWq+WteOy+Wv6ouUJzQYlpoTycGIj8tmS4ZScUrMR7ISfpXe6Ss0bvahSksCcU3GLdSx4FsG2kzLQ"
	"rjF4JZ+NeEHfl/7n0bFot9OrBO1imPhm8tkz1FTHgchGuRu5EXuQa5sDZs4oTFluhPQpHlB3iw930+cZn7RyR8N1ijBdX3uiR/BESyd0+dBF1BV8kU+0"
	"/zmVDslW/c/rDygVM45pzm2tfNJ2fj+AOzrMrPTTMLfSL05yM3n8qDCSJ0lJE1ASSonOMcfTYBrspM+ph3CooPZJPxqqNSD2Os+4o4WhnLzznugoiOQs"
	"ZOaIBduJvsGLFq6OklK8Ib3TvECBOG4MuPJLsMWTQeVg5zey1MtElZ+6Dn9EFLryjdrK+9vOwVNCDXPJKC7mAXZYm0qHk3krzmzeSvsxVBmeBCV4zMAy"
	"t8qrXAaRDvGPYMNF3DWpx87nka4GTunCW/Ij+eGyG00NLK+LcMaH12SKhDfnDGpAJpmEzvHC+B//tv4bzScG8yPVw7c/qYOFrFQcxtIJ8+6oFOY/MI46"
	"W9KgF0eD7PQFdrxIbYxzHO+chon0iwZwx2O58P/8kFjyHbAkYPgO1CEN/Cef4Ev4Yr5NNiD9okuecR61/lA57dhETr0jyPsR6xoqIJ7XTyvgKg81LJxd"
	"AKwKWjXshDcOjOeNsWvkNPJCdnDS58/voeYDUtFfMjwF/CefwCV88XRIt3EDbR967Vgveg8X1o5ZaSMtoxAnwimIVhLkUjfWjuvf5IkdrB1faHbZclOr"
	"1foqXEfw0uDVp+WqlirjwAnSrF9wODByHr2M9DVXprRB0TSg1b8WKM5JBSscnJRUV4fwjNGVI09Gn4zwOc4b6lNiiW0Benaw04TzAg8ngZFYRma+F4Wx"
	"/VIm7jrfLF+9OnBJiLquVwH+/GZ59eqAL+GL+TZuQCYbbsUTcyRz0kmp/KMIdB5DTRsjRxGCDAlCRkh/jnwseQax/i19U6f1lNV1HTlG1jXiRuvHqN4A"
	"jr3n0/hPB2RsFZaR2qhGhP/xb3yWrrup7uB7936cTl/LVkEXj47Uslg2BklW0RgMp843M/HdgftuYrluJkyCgMbguxmNwXeT7w5eejd63+GLtz0Ge1vy"
	"IzrUVv7tmET9d1A7yoPwYOA/+QRfEh128RVW1bFZHH4N691sJ+mU5XOJ5p5LOZSqrliCeRvRThxYxTmLsvQT+HRdRMtuRh47f/6IA7oA7LKYsq4hg7xc"
	"Bc/FrkxgJ+vV3D0bs6PV1eK0qv0yHRo9P9SS5OaANXoOdIVOTVA6cXiYOS0FHRyzg5jTWd3bqGFyG0uct418Hvg3viQCGCUgAowvADvhqH3WIdjb8RLg"
	"PRaD9O8Pc+2MyjYxVo44thbwF8xTZwNXLSn2KesmMvgacdefUDfusJoME80faeA/+QRfwhdPQqOj+vPE+IZShiM3q9VkuFkQQR8PclP+D7/xWb6O7+B7"
	"25xI8I1zwI8aMwSvSgyPTFgwsp7CW0h/LqCC/Mgc1+5pwE8AQ4LxAKFYtozHMiWcesCe+nzsKW/U+KCw9MRfVT9jdwCbyJj9OSaVC7ZMN/Atsc+XI03+"
	"7VSXQBoh02fERj5XRBrpgOx/jTkzlylT1v7o3NweDE/D+rPTqgQL1xqSyyvm7BIQwQsk1UfflgvSpL9cWW4b8AdLayJW79fluhCZ5qYFVajDfY5DbY4U"
	"UI698bD7fc4s+FlfIRii8pxbFZvsZp/Xu+W62efJoe5QHlM3fjJlcNSfdc5Zb2qzIHDOllBw9A5yEkJAQDDyc5irBFMvFxZDNCSIXfqNIcFdKSBj4B5a"
	"BIUpQTglFsGFXAlvRwLvtjZLjHGEj0yzDf27x9anXiJfJGdVeVgWVL+p5UmX65xwnBAno9zRE3PX+yxz5HhsYXXppu50R/vMnVyAeq7pMJ1X6RudrnOy"
	"Qt/ocp9X6Rsd7fPaubuPNXA2qp1Fl83CtmtnrdLrulznZKWd0uU6J6vslA73eaWd0uE+r7RTutnn9XZKD+v2rFnpNv4QC0I3ZXJHhB6MxImuAs9xzXVx"
	"CFl4ns7ydfIO3MuttNwxvP49B5q5M+LtWRCvzEsLJGOJxEMILTcDOQtASPCGT/DxEHXABwAbYArISSSBcDFrfChE7Wagc4lQlZug89dbkXWdrs2yQtZ1"
	"uc+rZF1H+7xWbvSRN/pYm2Wxkth2S5Zd/MAiFwe7RbL8eoTssxF0US6glQGQjDaEi+KVsAKU+hoS2ZNhgUtSWQ0MCmmJ2l451/aykzcP6M83SYASYI4q"
	"L5b737iWRafqQjRco+9Sn+WOU9XUmz+kjt+k2XZUK3zdozPzswl58HKl66WnhVHn+twgXnT/fV7uibZnPdGTw27TucmMHx9yarfJ+d0/igMasVOfZv8x"
	"wUQQZFW4dnmXIMRIYSjviasWn8jEl8KJg8lu+tx+bZbU0E7oiD7tD2JbVdtvEAUiFvRTVy/wVo7pOSumG3VO5HIpl5/m1Agdl7Ywp3Spz3JPJc4jQBpo"
	"+ndQgCCab86vQHeunkx+f3gKFgMQutPnpvpGt+qcNNM3OtXnhvpGt+jcbO7uXp8L+58Ta3wcoOkrMkJ3xMWdvNIyxiYvKaZcuoWzYQKZFY8J7VTB4oEy"
	"Cs3Z+htxoKJKWvQjna3XdanOiZQbPBnybFJXe1w+p3SjzklDO6VLfW5qp3SunkwDO6VzfW5gp/Snbs/KbXRnI1Xm9g7e5N6tHpFFxHno8B4oHIqu6JyA"
	"zhnoXBKdXw5KuKNL6Y5OhYX6z5rOcbWfZgE6/3gHOlK3arM0k3Wd6nNDWde9Gjhny40+8kbnarM0qz3bsRplZ/PGfum8Mr+xZ/viNcjT3Je/bjhypSCT"
	"9FvY+7s/dF7/Hl33i+6azv8CD/02083QMaCcB3XcVjJU63Qes2Zja+dozEYd6DRasuQpdyEdauOvKujfp30e+aWD6j0Ghsrdub1d//NmzgyuKeZjdkZl"
	"BDs1e0fn0lKJStMHqF/1M3TcvolMxLwTdF5bNLNv+5Yu28TC6A4/J1ZmGpHLterwvuWgd3TOkEebIEWOWZmZWubhzXPOnug88pC1fydlFdFcVPt6t6ft"
	"SHwN8A8B/wjwBxUw3Z/u5j4IXY5/XkFnBVMhl6YUdGS/Cc5nraG2rHu233HO5ecqWHbsa33wJWiq701cVT9sMuef7BGduVDee6+iCBZMwZVhCvui89pt"
	"JfrGz+uTt7u5Rr8POnO6I5tViclqkLZGx62VtG6dzsv7bC7t823EZWSIdohZ09cWY4/4mWuB3IbylD2kV0ieWHJHk8Xo2f3ys9zVEHT+HnbitvJ5bbMH"
	"+9Gzriv3agR1CywN+rFjjIfTOdfIvvYw+gncNnk1fyykavWHzk39dfui8/oNNPpD53rxan0J5q7tydUFOvOKaqFL5TSuLsNCj0MYg9PE3iudV+XUqF3F"
	"zwa2rWpoets8bGaq8j4FkHJ3sHXrEBKjb/u11S8zT4h6/9D903mpGjpPU44OYegKnVfllvYtJ/3seKT9xjGuWr/sG53PXofdG53X6kM9onNDva57cbn7"
	"oPNL1QqsrpsuHcdGceZi+N72AP2xoTvuVUpRiZ5nw8YqZx9rhpyhYXeSn4W4CwVDA43K6fnBjAgOAH8QE9xMB1BdbCEKrAzcu2AEpo94hWWwoFv7mXBr"
	"WH3bKhDCmwVD1cPK1KjjbFy1/+zhEnOEA5pocKbvD+FW+k7lOPdn4QI7MH8Nq4YvwKx5B8ZM6hSuDBXl3WONk4uupzSMY+zcPrx8wInlpGQVWakbhfRn"
	"gk9Kgid1S8dIX6YHpR9ht0S0nGJfn5S34IGFl4YoXQd1NXVzoqmbegQxGuCmOE6aWzZKOMXm45G49+xD9rWk3lh/3vXewbzgK7QdOm5tf6w973c8X6+g"
	"+hTjcLsAWVfDhfvc2z2a90fnip+NDfh5v3TmYObY1XFoqbURnQtrjCpfAPwZAhB0O/L2zc9L6Zw7AJsAW+W4Bch0B3Cz1/xc2itgX3RuwM88wS2DTtJ5"
	"AqCxMQ5LGzEYKvyK9wjjNa6s2sWYlev/ugM6p7xPVQWKOMN/BkCo4wNWYDgqzNELRp4yhXjf0ozrsn9B8C7u/XpSt8JCgeOspOsZysXxxrHEK+q4drlO"
	"4KnFtqr6POd6lFq/WsgD6qQvd290HlerCpzTGre28dMW6SwrJlSfdlmfuahvdt9VI2qq37lH/PwdeEO4EASXhEhQHIJLFy9E0XSNnyvT7BRoZcvwi/8Y"
	"GsPiibDdghMXh2SXFgNS6wsyyIzC3hRaOTKYfdnHRMkMcRlZiIA/j1fOVMar2WLptUUj1shDQ23W0VqB9lO8ce+ivCGHXqinHHZP8IyGHTqa+sd7Vvey"
	"Qb7VvnKl1/vH+0PnpvEb+6JzjJp56QcQyNg2KZg3vfpD56kbqmiqBC7HDPsRvJcQxV9KzS7Qef3xOc0VKOE6QNjCIPFIXU2xj0Q2ADickyZBOHNQn1DA"
	"F/Nt3AA3hUZdNO/iQTvZxmsS3gvIIngia5TZxf0wdcpxEA/uMIz8eBBSjyTcYYC+VkIKF/fF1adx2yAVj8VgEo43Lta5wveVCPpkOuoeofz4+kOulzuu"
	"IgLGQv92hORjmYZsqTh9TOfJkHQtupdzAQJ9scoFQF3JgutKXpTObLIIYy65rdqRshbhf02vVJ5gkxLeqeRwYiMdx0Jd0uVJUeuhnfiNvdG51OqY9D+3"
	"5svdIp0LW/c7XBE9NeZoHo7ryTn3NegfPzfNt9ovP6/wFRhHpASOVMyYjyJToJXxx4Dn5/xBB/CwVBvBR6xFprIMHq8Wmc8D/hKQWPgyh3Eoyxxwadvz"
	"bua+sa9Av5Enk4+jYPSi2mA+5B1kbxlyj3p6D7p5UrIIUmpy9CwKWoAQ3OfRcWs1q3tE58Y1nfZJ55XHjuncyr6ljd6oPTpv0mf+5szKWbUbQL/4WbKt"
	"tFMe6lK5cXgqIqWb/Ly4KXjLcTKnarC3x8+rFhlSBOTUsOEakGeo0IFIVCsCY14/dnVA0p942r8xt7A84o3lbyfL8453Tedzq86Onsa5sOGaFbb26bxH"
	"fp5WkkZaqTvdU+Cc/Dzl96tgO3ReFf/c6f0mlr3H2fVF91qjbJU/sW90Ptsvujc6r/Un9ojODf2i++Vn9rxI/f4TvactIBOx4PxQK3sj6CKdN94HYW90"
	"Xut/7hE/N/Q/d6/u5R7oPKpLlDGsLVF2zvXB9ulc14JzjdW14Fa6NgzpmExchlLDoDQJCtNIB8VdP3XyXwLuB6md3w8zO/tUEHzBcHJspY+/LKz0ycPS"
	"TESC4m8x6uXGis5xMFXLK9GF17sb+jfA9DMvU8BHXb0HvUKAVwgzK/00zK30i5PcTB4/KozkSVKS1ZuoqsARtsqaBpsoo2vp3KM9uSSdxVl03lt90bWl"
	"TztN5xW+3FMJJFPWPypjNwNhCl7457oBOjbl7JMpO224VkQFu/DlcqpzDeorp7hX1h20VZiQzBHWNv+42i3nvPU31ub+94nO1UBcm/u/Nzqv9TH2h85N"
	"fYz7pfPS41iwX1MF+y6p/ReLObhAYpOCXvr5l0iv8wX179DP30af9+sXvQidd+d/XoylNFSdsfGSxckziS2N7x/TjbuD+rnnc+he9vmyz+oIKvC1Ssf6"
	"Kav8YzYvnzIuD0/TZTTUxOHiYgzRpmS65OfLPn+V+rzjY/RcNRorkBFr37jkjcs+b5OfWYFfBpvfxrkdsiAea6qsuDrawXLJG5d9vuxz9/vccA/QvR2r"
	"etVgb8oOHbX3Of8ClUXhtffhtBt2fR+xnU0xrZk5MjDv097U2WaW5sDBh92tibpw+BWdfwNO/KSHddV6IZ8z8AUnX4VIkfOw+PczeGvf73o+bL/obPVw"
	"vbuetDnjKcDDh4VwjO/BJT+Tk+mj1jOSkNIl2elpnZjJHKFWwwM57RjlwwG93yN44zVse+6+8Qx82sEcbCY35BIML8WdrhJ5IZL3aw9QQy46HgA8tQTh"
	"RrLonKGii/h/UVhd4qj/yevULg62hqL6H3ZxmGCbaXqPVG0ufdCWBiE3Yqyg3hBsG9BWmFTYnDeMkHhjpHjDU7zhjwMMPyXRZ3gDMqzaltwphBAt8Ubf"
	"9tbpYywE97k3ep06nmJKWDP1CiJxEiAyTqf46+nEyl5+huAjfw5efm5e3xjptH9MRdzUWFV2d9VIGT3TDj/3rsbv/uqL7krWiWWybrpC1tXzoNPuPJgR"
	"/9kZ8Z+CICIIY+g0CcGTh6WdPf6yQGxojijRHMGWBL8KCN73NVCHmkBLvNGjumqz8nkRlh5vva05p4ZrN9po+RyRMP2qNbSMGuebK3Y4p7B8DlGxV1aa"
	"Qpg4Aq3JwLJIODCUtgb8ySciUYlcTzVQ73O7Fv5/s2GXdLcOpLISvwrf4tY4VZUD/uQZoQPUOIqNTSbkxXEaAZ/ky5a0bLdH4j7kw84ePYqNrw85T88D"
	"N39M9tu4GpzpxwFNxx8GhZV9ICG3+E8+wTJnpn4Th3FmS1pu5SAFp6hJrIL1Eac/Eg8Rp//ErUL0NXXlCmVYayjQS3CJOHHll5mGZP3x12L9lLMCCkfm"
	"O7fBz0QrO/8wKFdDxvBRUFrpR4GYIWyEDzBd0JCjig+2RucZ5a6QexJ0wo+01l3UUZ2/v7keG68Pfv7cdXMkwtKClW+yQyhz85BGEmmtuU36a25jPzwu"
	"f8RmiE3TS27nHlGh8I3sUITM93YkyKAZCe/YNq6bW+2z1PrgsCpJ4EkLN7z64oxXaMqaGpeiznTEOg9BuW9pYPwb6c0bA+iSK9um87VnPsfWBjQkVZlO"
	"eGLC6NxlOmdrda7e2efGxei8X1/uufzP12+MnqExR6+fCzJLASbJshKh+qVNUMwD/8ZnhTUSI+yU+OtQbVpXos9HO4hI694YZPof8q4uXI/CJWYtPSPx"
	"ZG00wDTQVdL4N66cJlBDDUXYhgIn/n6mfJolAbZBEuA38Vs1X8qKbW+SsEyG16u66afh2kUjgb9BHG0WFvWgGBBbFMqnBcE9VamDI04dlNL7ZKCUjlqE"
	"szYilxGqGKr17ukGnrEjSJ86kSM0XpRDk3OBxrypUEndUI48yI1A16VrVKszVtqIzDtuz1935mt1SD7LZYlZN/jkbaTEjGSSj6VKCUrnsqN2SWaDKqrj"
	"5DxjdvdYWZS/ssum2Pt6pDJu6NRE1LHt81u7TvnjQmiNLvZGHZxT5jRQVn+n4sQnIs55DOvUeMm7lZ0s4ZUbpxTSpE7zDT/TrMz6FQ/JLfNzh9c013+J"
	"/e67tMTt9eeGSsLmPOtflO7cQJK0CrVDQy4LSblrKxuRs/LKx3BM/36IVVrsbIMFWuYwMDAbmbU7eld0PhdMWT7LFTaHoHTi8DBztpwQed28RjoSnpIP"
	"iNpy02j2fHrySyuIaJ62puEUGhQN6pHAApzAfiVCVgRCzQEua99Gtxbl84n4dzqddX4sSS/YFZ4/XHAJ8vwF/AK3DuSC4IK4lkJa/CudEYlJyfjF9uXz"
	"gne6U3W2V4o6Okxs0+gwlIDIj7DosxmIAxLXwo18uT/pfz/YYqcn/wsFIwQzJusMwgDbQtVAhQjlnYbyOQd+rYv+Dauh9GUeQBf1oIt61+em/Hm4sC5q"
	"jE4O1IpgITC2QhRZsd5S4i84Peyl8hRoR+8Y+oYciPmMvsFT9G3N1HLAtMbPI+IN41jAwiDAfvR2HBSeLLes9qPvmC56jfj51LJTx+fuXtqw35gcGCOP"
	"mCHyMI5ukSGbfSRKdj3b+furgJ2oH5NOgi9jxrLWEPgZ/uwzvsxFOec67MEcpmAO7syhQkwFF5Bhx/SJO1s7prb95OicX0TPZ1zUA2lGYvXQhBC0oZLI"
	"+CuSG6MLyfDrV5+5buYfwDvdFODKZmc1+6lrF/XO6EwvfWMmSiCFWka6WVGHCtj5T78FjvBPA9gn+11YcqwaSeoTrFxgleuZi2YG9zGOsW++r6a+3C7p"
	"SGf2uY907ugY7OMafSQLrrF/Y6hiTsQTFJWZQncEuFOO4iK4ReZSCj/ITBDvUAXnWomrdVFpb4lfCxNaFdQjVgyHyo1mXFRHmoQ8Rw0kw3EhnLF4gjmA"
	"lMlxSDowcbMwR+BTQ/w5QQGSEGGst34OCg2ulRyINlPRMFHhgHMqHdvnRxyO1IZeVx4Yx2ZJ49wpg0i4pUiwf88jekhePkb50e+aMxNzXGcsBcbsmusO"
	"1trsrvd5/Zpmb+gsj6m/rnnuXz2d8KB7EHJARGlJpUhroM6MLooT2ayOFFQ6krNtHQl291Owtgc1sHzOavn8ei2fqz4jwDH/XVhwdLmKFRJfYjhPWi5o"
	"vkSomMaYVGcjtfOQOvk/aX6zv1a+SnKjuEu8UnwSKl84T8xITpiKE8dIAnqnzCfIh6lrFoNEWIUdC+s96XaXGVMo8ffzsFK/PBXR1OTYJP65SUzg2fHP"
	"2+UNWaG4aHkNqJ0+T0oyfLI5lwAvp3AcGrtKUlZ+3XWQ1rWyqiKgU3j4RkL6GB3l5jM+q+rfMPCNsuYW5O8P2/BvYOKDC8mKeDBVFfdm+jyooO697Dhs"
	"KfjWed2U5kFcFFeVeuL6bnQ328g52iynBrJuBvaWU/P502pP7khuef1tzQj89s4SAK1m4PvmiuvWArYQ+zOQnrfIljXXvA08X9lzhtrvQ4U126rMoiHB"
	"mpAGbx6Tuj8hvUkc87AKZC09FeP6+yGxMvFkilH4goyAR7VGYizWwUz1gEkbMdtJVW+OCcuh60W1P1hVi1Rt6fr227KQpM5hC4xfvH1SffXYW9KgM99g"
	"G/7nazxSeFqg9uBgpg9Fo1u4mWf83o0D6kRK/XMLknAvw+B4AwPxI5qdJ/+XZj+a/KlbU28D4CBE/SJzbyPrtV5MQP83U0VLaKYZot2qYj6nOI3B1FPh"
	"qj3gs8dE8eIhXRPS3Dn1S/ooryAX78NAmPmnbr2jcrkEbmzWv8v6G5d9vuzzZZ8v+3zZ58s+X/b5ss9fjT5v1ydjF2TJ2++1uBXN7uM3ZDqhDM8UcG/D"
	"4igAZOq30HEOQ8pgZpYcxOG8NRM0Gq2N3+CL+TbZwOTCMa78nZbBvI8DrFbDmtsag7ZVELTHxc4TeMeSxnUuNvHXITZ0MV701tt7qVewxo9U6tiekvd7"
	"uoW4AuuHymWuimt4szDLGyPqrvPv5VggZg2UtWzc2Grw1/Fz7D0y0SHHiB/QaPyF3MZVd26s8toU1M7/r8P7FR8U/DIuwCZ2xhXX21geXMwO3m4a8sVd"
	"Ml4DKB2IKk86YRJxj8QXCzJf5kislXX3almHjAzitfVP24Bt2VUnwHUCRVaO4ZCPEZI2WirSZki3TMyFzMrUADclG+Xm+UHtLBvTOLdkNQguBCG+1GnI"
	"T0SpCkH8CoUgfuo1L/+w5boQTV6Li1zU9S3Eydxr/UYUdva3WK16/VsEWCFaB2v8pRdOEtre3J0eSme8LeE4fNtqHnt5HT2TnmcSaQlEWnKLZNP/hkj7"
	"ukqar6KJp3WKg5iD+qxMTvFlA8n/QI4TYi8TzKER5+i0I543G4M5SVuvAl/D7sbgxnQeidcYxBz8clt0Zt8v+7Q5Cta4qeeUbtbOyu+5p6CeB/tV74sL"
	"ndXw6PDGUytm3f90YMSHcnbmEFBhx+LnCC02Ck5ScOi6RjC7YMGrNqXUKvUq0IK0W7EvXi/r1zWVGyt5o9ofStUSMSE3LMiNK1uau/e7J9c5ddEe1ivo"
	"Y1010ij8WbjADnJfg5h5AarDO1iCTp2Cg/EGMuvNODlsq8vTalu8GfDKZfAUwAMIE2ATFIPpkD4cQexGgBiQuGU6KAdl6SAZxxJWGRqHRtlWDsIdhIqW"
	"CLY5A94WT2G91gMIE2CXN6jPJZiNAHvfzkCK30qnhAQuse1Z2Uqf9zOnbHKsmFO6XCdwlY7EZeVUgbmoKjqXVIXouCRdUZWp83Xpug+HupwdF7bjEndc"
	"7E6WvatK4QVVeTxPLms3O4YjV++dybVD50QOSg46RACukqBqs0TItSSbBHonJkHxe3rN4vEQDfAGf3rHXw5c4v00a+U/0qmEESaSSM4/dqsl8bdY/G1Z"
	"zb1l27uOv7Vxp/tXS3lRf15Zfq4VB1M7x2X9593oz9N53+Y0mLYFXLSAqz7PAG9yvwQuxM99qP9cvuong+I1P3Pyn/q5nf7ML8zkDZ+e8WaA2g6hLxcA"
	"OE51NJNfoa2EqFI0k4+D0kg/pAay1/3c4vZytFy86pP6MfYTtyXT6iRkr/hAldm4chQYP5jxGbEmfOSrmYTFYcrBqqmvZxFZg7MC+vMFzDHpATWlh9/A"
	"uFa2Zqf0ce7uaJ/PUvd6V/+ZfbQzEI4awXQZBBqQ508vQyCgeYgBQWi2Vnu2j/Wfe1c3nn0yl7WUL2spf4XWB3tYl7iPNuyMLZlJr64nVbWECxF/AAXt"
	"fT+zi1/6qVPcJSWwrID/5BN8CV/Mt3ED3BQ3OvOMdujcw7rE+YD4bIuAbIwatHNoGWwwBs+eMDLWcw4jmXopM69ICJwzIKkNOpMhYW8R9H5AEnrTZ7cG"
	"Q6WzLYMN7EFhzsL1Ou9lEf6M3b9cKZNrJyB16K+IdMIsAQWDo/+H335LzMCWKwdSteffgKXurDThZ+BZgDgAeICA4K8EzjKUj+YAv/021NeJIUFopm3t"
	"I+ZuAlhrS2F8pyAd2SQz5og5C/xbHKrr5B2t6HXXjSpzsFlcwVhVtJm1bNbFb7jbid8Q5hHU3gLFFKjn4tWgsMVdMj3EJ17miE+G2YAml9QlUgFchsQV"
	"D/E/CTjxCX19CfdwGzdATVloFM0HeNCVtibCI4igmfRdGkI0Cxaq5HAF/NsUZznXV4blpIDMZTctAU12Nurryton8HzNNJUNZQbe9o8TGuxT5TgKjOmz"
	"E+16ORaywgZXHoZLgJQTzNOYgAjgewiO1NlIkA5ilIO29tYxJqUrg6+JO/8p6RKmqiTLkVj5r+nvHDyZwyGUI2VblqXqZJ3A097poPJbsJ86qE641dnZ"
	"yq/409yK//lMT68/C+GcmNgcdtTnc3unWa1d0OtyYrxFaL3TypPg6ppOHMytViQUF88bZzz3yPrPofEZR+xzjjAE1Pd3QueS9JxB/rpPltcbPhmm7JOW"
	"tXK0T7p2R0tP9MehMJIP/RJO6EI6oYvXyJSB/3kn+3dHmHAjjDJOQidiBfM+6SHAUf+TZ3Wo4y/MKNQhyHi3ckdyg4VW4qGChRcDEkAGyAF3AAHBrVcI"
	"HrwMz86fAv4l4CpgJCOmZbXfCx1rfdId7XNTL1PX6j83jPGwZsEszwSSJVy5il60tPIAgCDj/GBH9Z9b805nEnbEGyuqwM/HczWvG7+Do1+1lPUq7XnI"
	"uVc6dzQ/5axlrQ7l4p2LNzrifz7LA0lGnvSaDjnDo9qYAbE9vImKwZuolF/C2nkymK2hy8X848qTOq0/ja6wlFSe7KQpr4/9MyGT6Y5DaQ/CuWxw6EFG"
	"+ppFMOvn4j/5hIxOwMV820ztrPVPa8e28rA0EtQ+6Ue6uqKiZOWOFuoFFzzRkU6fNGFB7mROyQb0HS8Ep/amTJdAu7JuyLuSLAFsVxIH47CqlhzCf9Bg"
	"h5Ttj8FO+p/P8Jre9XLrQgCvcw1g/yXQ1oFKcDSgrFmQ2qSEZw1Vu7eUMw6dL79LlCytQsPP8Sfcl+qSrc8p1OXrT1H3ssFScADiADAEBAT3Q4LXAL8E"
	"/AYgfH1JaGU7sWFXbvklARYuG6hyp7AhKoQNOSaB4ShQJwR7dXeg1/39mbnSepVCw42/mcuV/pNt5UqftXKBlNCrpJYVd+mZxT2vNIuHLo2th4PMpskF"
	"4Gjg3yTgkk9wMd/GDZjZbsxBeKdl4Qb220bwrMMiNTnBdBpy7e2qrEMGyFE+rXRwm4XbcAc8val30QJ2bLYXEACpoyXOeC5ovqO+r/z+8BR03F+3Puz3"
	"s/AGJ6QMKnD02bcOCEpsOSfLYKIGxFUB5wC2NIKbwF8EwaDLAbJfF3sdycL9vA7eIEuoWa37PvqfV9tWswUtbAkRw0zo68FebCudXai3VQxGL0org9dd"
	"puKW3g2qgEtgUlb5j1D4no1C6U7l/MHR8UXDChrqilw6tgZjvCnwHqA1tOARX7tHRvf63NsaOOsOrlW0LrHQBAScTmgBHILUnVZJhCdueTxAUXFH2HRJ"
	"aJSH2x59N1CkdHU6oVSLyahGJqFV3sBWYwb1eS6J8BhJhKJKIjzc55xiEZAooDnF1/WV79LEEsL7UcU/L4MLdrjRnNIpP39DHamPa0Dd832tPa49M7px"
	"MYdz8J9PrQfIb7kAxlPG7g5sTOgugNHxYy99zvU+CsZ8rtL2dha9+FQnlfDTUPeek5QjNjsGxlf7qHdXWYC43oV6oAVttomOuhCUX8O0ig+QgpzZJzO7"
	"QI0CKfUleDkcB8YYuy1N/diX01jip8NF6AI73xWLMBYIVwyx16AfYbvEeGjELn3HeJA4X2l27iM1ig9IXVoGTRv4f3qs16k="
)
# LITERE-SFARSIT
# DESENATE-INCEPUT (made by tools/hds-rezerva-litere.py --desenate; Noto Sans CJK, OFL, for the Chinese characters)
LITERE_IN_PLUS = "\u061b\u10d0\u10d1\u10d2\u10d3\u10d4\u10d5\u10d6\u10d7\u10d8\u10d9\u10da\u10db\u10dc\u10dd\u10de\u10df\u10e0\u10e1\u10e2\u10e3\u10e4\u10e5\u10e6\u10e7\u10e8\u10e9\u10ea\u10eb\u10ec\u10ed\u10ee\u10ef\u10f0\u10f1\u10f2\u10f3\u10f4\u10f5\u10f6\u10f7\u10f8\u10f9\u10fa\u2026\ufe80\ufe83\ufe87\ufe8a\ufe8b\ufe8d\ufe8e\ufe91\ufe92\ufe94\ufe97\ufe98\ufe9a\ufe9e\ufe9f\ufea4\ufea9\ufeaa\ufead\ufeae\ufeaf\ufeb3\ufeb4\ufeb7\ufec0\ufec4\ufeca\ufecb\ufed0\ufed3\ufed4\ufed5\ufed6\ufed7\ufed8\ufedd\ufedf\ufee0\ufee3\ufee7\ufee8\ufeec\ufeee\ufef0\ufef3\ufef4\ufef7\ufefb\ufefc\ue000\ue001\ue002\ue003\ue004\ue005\ue006\ue007\ue008\ue009\ue00a\ue00b\ue00c\ue00d\ue00e\ue00f\ue010\ue011\ue012\ue013\ue014\ue015\ue016\ue017\ue018\ue019\ue01a\ue01b\ue01c\ue01d\ue01e\ue01f\ue020\ue021\ue022\ue023\ue024\ue025\ue026\ue027\ue028\ue029\ue02a\ue02b\ue02c\ue02d\ue02e\ue02f\ue030\ue031\ue032\ue033\ue034\ue035\ue036\ue037\ue038\ue039\ue03a\ue03b\ue03c\ue03d\ue03e\ue03f\ue040\ue041\ue042\ue043\ue044\ue045\ue046\ue047\ue048\ue049\ue04a\ue04b\ue04c\ue04d\ue04e\ue04f\ue050\ue051\ue052\ue053\ue054\ue055"
LITERE_IN_PLUS_DATE = (
	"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"
)
TEXTE_DESENATE = {
	"ar": {
		"actualizare": "\ufead\ufe8e\ufe9f \ufe80\ufe8e\ufeec\ufee7\ufe87 \ufe9a\ufef3\ufeaa\ufea4\ufe97 \u2026\ufe9e\ufee3\ufe8e\ufee7\ufeae\ufe92\ufedf\ufe8d",
		"actualizare2": "\ufefb \ufe8a\ufed4\ufec4\ufe97 \ufeaf\ufe8e\ufeec\ufe9f .\ufedd\ufe8e\ufe92\ufed8\ufe98\ufeb3\ufefb\ufe8d \ufeaa\ufed7 \ufed5\ufeae\ufed0\ufe98\ufeb4\ufef3 \ufeae\ufee3\ufef7\ufe8d \ufeca\ufec0\ufe91 \ufed6\ufe8b\ufe8e\ufed7\ufea9 \ufef0\ufee0\ufecb \ufe94\ufeb7\ufefc\ufed3 \u061bUSB \ufe83\ufeaa\ufe92\ufe98\ufeb3 \ufe94\ufeec\ufe9f\ufe8d\ufeee\ufedf\ufe8d \ufe8e\ufef4\ufe8b\ufe8e\ufed8\ufee0\ufe97 \ufeaa\ufee8\ufecb .\ufe80\ufe8e\ufeec\ufe98\ufee7\ufefb\ufe8d",
	},
	"zh": {
		"actualizare": "\ue000\ue001\ue002\ue003\ue004\ue005\ue006\ue007\ue008\ue009\ue00a\ue00b\ue00c\ue00d\ue00e\ue00f\ue010\ue011\ue010\ue011",
		"actualizare2": "\ue012\ue013\ue014\ue015\ue016\ue017\ue018\ue019\ue01a\ue01b\ue01c\ue01d\ue01e\ue01f\ue020\ue021\ue022\ue023\ue024\ue025\ue026\ue027 USB \ue028\ue029\ue02a\ue02b\ue02c\ue02d\ue02e\ue02f\ue030\ue031\ue032\ue033\ue034\ue035\ue036\ue037\ue038\ue039\ue03a\ue03b\ue03c\ue03d\ue03e\ue03f\ue040\ue041\ue042\ue043\ue044\ue045\ue004\ue005\ue006\ue007\ue046\ue047\ue048\ue049\ue04a\ue04b\ue04c\ue04d\ue04e\ue04f\ue050\ue051\ue052\ue053\ue054\ue055\ue020\ue021",
	},
}
# DESENATE-SFARSIT


class Litere(object):
	def __init__(self):
		self.lat = LITERE_LATIME
		self.inalt = LITERE_INALTIME
		date = zlib.decompress(binascii.a2b_base64("".join(LITERE_DATE)))
		pe_rand = (self.lat + 3) // 4
		pe_litera = pe_rand * self.inalt
		self.index = {}
		i = 0
		for a, b in LITERE_INTERVALE:
			for p in range(a, b + 1):
				self.index[p] = i
				i += 1
		# Apostroful uzbec U+02BB foloseste desenul existent al lui U+2018.
		self.index[0x02BB] = self.index[0x2018]
		for c in LITERE_IN_PLUS:
			self.index[ord(c)] = i
			i += 1
		date += zlib.decompress(binascii.a2b_base64("".join(LITERE_IN_PLUS_DATE)))
		self.date = date
		self.pe_rand = pe_rand
		self.pe_litera = pe_litera
		self.cache = {}

	def randuri(self, c, marire=1):
		"""randurile literei c, marite: o lista de inalt*marire siruri de octeti 0..3, fiecare de lat*marire"""
		cheie = (c, marire)
		r = self.cache.get(cheie)
		if r is not None:
			return r
		i = self.index.get(ord(c))
		if i is None:
			i = self.index.get(ord("?"), 0)
		baza = i * self.pe_litera
		r = []
		for y in range(self.inalt):
			o = self.date[baza + y * self.pe_rand: baza + (y + 1) * self.pe_rand]
			rand = bytes((o[x // 4] >> (2 * (x % 4))) & 3 for x in range(self.lat))
			if marire > 1:
				rand = bytes(v for v in rand for _ in range(marire))
				r.extend([rand] * marire)
			else:
				r.append(rand)
		self.cache[cheie] = r
		return r

	def are(self, c):
		return ord(c) in self.index


def potrivesteText(text, maxim):
	"""textul pe randuri de cel mult maxim semne, rupt la spatii"""
	cuvinte = text.split()
	randuri, rand = [], ""
	for c in cuvinte:
		while len(c) > maxim:
			if rand:
				randuri.append(rand)
				rand = ""
			randuri.append(c[:maxim])
			c = c[maxim:]
		if not rand:
			rand = c
		elif len(rand) + 1 + len(c) <= maxim:
			rand += " " + c
		else:
			randuri.append(rand)
			rand = c
	if rand:
		randuri.append(rand)
	return randuri


# ---------------------------------------------------------------- ecranul

FBIOGET_VSCREENINFO = 0x4600
FBIOGET_FSCREENINFO = 0x4602
FBIOBLANK = 0x4611


class Geometrie(object):
	def __init__(self, xres, yres, bpp, stride=0, xoff=0, yoff=0, culori=None):
		self.xres, self.yres, self.bpp = xres, yres, bpp
		self.octeti = bpp // 8
		self.stride = stride or xres * self.octeti
		self.xoff, self.yoff = xoff, yoff
		# (offset, lungime) pentru rosu, verde, albastru, alfa
		if culori is None:
			culori = ((11, 5), (5, 6), (0, 5), (0, 0)) if bpp == 16 else ((16, 8), (8, 8), (0, 8), (24, 8))
		self.culori = culori

	def pixel(self, rgb):
		v = 0
		for (off, lung), c in zip(self.culori, tuple(rgb) + (255,)):
			if lung:
				v |= (c >> (8 - lung)) << off
		return v

	def text(self):
		return "%dx%d %d biti, rand %d, pagina %d" % (self.xres, self.yres, self.bpp, self.stride, self.yoff)


def citesteGeometrie(fd, cale, rezerva):
	try:
		import fcntl
		var = bytearray(160)
		fcntl.ioctl(fd, FBIOGET_VSCREENINFO, var, True)
		c = struct.unpack_from("40I", bytes(var))
		xres, yres, xvirt, yvirt, xoff, yoff, bpp = c[0:7]
		culori = ((c[8], c[9]), (c[11], c[12]), (c[14], c[15]), (c[17], c[18]))
		stride = 0
		try:
			fix = bytearray(80)
			fcntl.ioctl(fd, FBIOGET_FSCREENINFO, fix, True)
			lung = struct.calcsize("L")
			off = 16 + lung + 4 * 4 + 2 * 3
			off += (-off) % 4
			stride = struct.unpack_from("I", bytes(fix), off)[0]
		except (IOError, OSError):
			pass
		try:
			nume = os.path.basename(os.path.realpath(cale))
			with open("/sys/class/graphics/%s/stride" % nume) as f:
				stride = int(f.read().strip()) or stride
		except (IOError, OSError, ValueError):
			pass
		if xres and yres and bpp in (16, 32):
			return Geometrie(xres, yres, bpp, stride, xoff, yoff, culori)
	except (ImportError, IOError, OSError, struct.error):
		pass
	return rezerva


class Continut(object):
	def __init__(self, geom, setari=None):
		# Aceleasi unitati si limite ca HdsMargini.citeste: pixeli ai desktopului curent,
		# nu valorile hexazecimale din driver (grila 720x576). Setarile nu retin rezolutia
		# la care au fost salvate; nu ghicim o scara dupa model, tema sau modul HDMI.
		valori = []
		for nume in ("left", "top", "width", "height"):
			try:
				valori.append(int((setari or {}).get("config.osd.cal_" + nume, 0)))
			except (TypeError, ValueError):
				valori.append(0)
		stanga, sus, delta_x, delta_y = valori
		mx = geom.xres * 5 // 100 // 2 * 2
		my = geom.yres * 5 // 100 // 2 * 2
		stanga, dreapta = (max(0, min(mx, v)) for v in (stanga, -delta_x - stanga))
		sus, jos = (max(0, min(my, v)) for v in (sus, -delta_y - sus))
		# Fara margini valide, asezarea de rezerva ramane cea existenta.
		marg_x = max(16, geom.xres // 24)
		self.stanga = max(marg_x, stanga)
		self.sus = max(16, geom.yres // 20, sus)
		self.dreapta = geom.xres - max(marg_x, dreapta)
		self.jos = geom.yres - max(8, jos)
		self.latime = max(0, self.dreapta - self.stanga)
		self.inaltime = max(0, self.jos - self.sus)
		self.spatiu_qr = marg_x


# ---------------------------------------------------------------- codul QR (TODO 1860 a; Eduard 29.10.2026 15:52-16:26)
# In faza cod (interfata nu porneste) ecranul are in dreapta codul QR al raportului "p" (CONTRACT-QR.md al lotului
# pornire-poza-eroare, sectiunile 1-2): scanat cu telefonul, stb.hdsatelit.com/q/ trimite singur raportul. Matricea o
# face Components/HdsQr.py (din --python; pur Python, versiunile 1-20); fara el, ecranul ramane ca inainte. Textul T:
# antetul (format, fel, model, masina, imagine, uptime, ora, limba, cheie, cod, cauze, coduri), apoi randurile tehnice si
# ultimele randuri din hds-caderi.log, deja curatate (textAscii/faraAdrese). Fara amprenta (cere setarile testerului).
QR_PREFIX = "https://stb.hdsatelit.com/q/#"
QR_BUCATA = 600
CAUZE_COD = {"E302": "mod-sigur", "E305": "interfata-blocata"}
_SECRET_QR = re.compile(r"pass|parol|token|jeton|secret|key|cheie|psk|wpa|ssid|wifi|auth|cookie|user|login", re.I)


def textRaportQr(date, jurnal, limba, cheie=None, acum=None, sus=None):
	"""Textul T al raportului "p" (CONTRACT-QR 2) din date.txt si jurnalul caderilor."""
	import time
	cod = date.get("cod", "")
	ch = (date.get("cheie") or "").lower()
	if not re.fullmatch(r"[0-9a-f]{12}|[0-9a-f]{24}", ch):
		ch = cheie or binascii.hexlify(os.urandom(6)).decode("ascii")
	if sus is None:
		try:
			with open("/proc/uptime") as f:
				sus = int(float(f.read().split()[0]))
		except (IOError, OSError, ValueError, IndexError):
			sus = 0
	cauza = CAUZE_COD.get(cod, "interfata-cade" if cod.startswith("E3") else "necunoscut")
	r = ["format=1", "fel=p", "model=%s" % textAscii(date.get("model") or "", 60),
		"masina=%s" % textAscii(date.get("masina") or "", 40),
		"imagine=%s" % textAscii(date.get("imagine") or date.get("versiune") or "", 40), "uptime=%d" % sus,
		"ora=%s" % time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() if acum is None else acum)),
		"limba=%s" % limba, "cheie=%s" % ch, "cod=%s" % ch[:6].upper(), "cauze=%s" % cauza,
		"coduri=%s" % ",".join((date.get("coduri") or cod).split()), ""]
	r.append("== diagnostic")
	r.extend(randuriTehnice(date))
	# ce pleaca prin cod nu are randuri cu parole, chei, jetoane sau Wi-Fi (ca rp_filtru din hds-raport.sh)
	jurnal = [x for x in (jurnal or []) if not _SECRET_QR.search(x)]
	if jurnal:
		r.append("== caderi")
		r.extend(jurnal[-10:])
	return "\n".join(r) + "\n"


def adresaQr(text, maxim=QR_BUCATA):
	"""UN cod (n = 1): textul se taie de la coada pana incape in `maxim` semne base64url."""
	randuri = text.rstrip("\n").split("\n")
	while True:
		c = zlib.compressobj(9, zlib.DEFLATED, -15)
		b = c.compress(("\n".join(randuri) + "\n").encode("utf-8")) + c.flush()
		d = binascii.b2a_base64(b, newline=False).decode("ascii").replace("+", "-").replace("/", "_").rstrip("=")
		if len(d) <= maxim or len(randuri) <= 13:
			return "%sp%08x.1.1.%s" % (QR_PREFIX, zlib.crc32(b) & 0xFFFFFFFF, d[:maxim])
		randuri = randuri[:-1]


def matriceQr(dosar_python, date, jurnal, limba):
	"""Matricea codului QR al raportului (Components/HdsQr), sau None (fara modul, orice eroare)."""
	if not dosar_python or not os.path.isfile(os.path.join(dosar_python, "Components", "HdsQr.py")):
		return None
	try:
		if dosar_python not in sys.path:
			sys.path.insert(0, dosar_python)
		from Components import HdsQr
		return HdsQr.matrice(adresaQr(textRaportQr(date, jurnal, limba)))
	except BaseException as e:
		print("codul QR nu s-a facut: %r" % (e,))
		return None


def latimeQr(geom, m, continut=None):
	"""latura codului QR cu marginea alba de 4 module (patrate intregi), 0 fara cod"""
	if not m:
		return 0
	continut = continut or Continut(geom)
	n = len(m) + 8
	return (min(geom.yres * 60 // 100, geom.xres * 32 // 100,
		continut.inaltime, max(0, continut.latime - continut.spatiu_qr - LITERE_LATIME)) // n) * n


def puneQr(img, geom, m, continut=None):
	"""Codul QR in dreapta sus, pe fundal alb, patrate intregi."""
	continut = continut or Continut(geom)
	latura = latimeQr(geom, m, continut)
	if not latura:
		return
	o = geom.octeti
	pas = latura // (len(m) + 8)
	x0 = continut.dreapta - latura
	y0 = continut.sus
	alb = geom.pixel((255, 255, 255)).to_bytes(4, "little")[:o]
	negru = geom.pixel((0, 0, 0)).to_bytes(4, "little")[:o]
	for y in range(latura):
		rand = bytearray(alb * latura)
		my = y // pas - 4
		if 0 <= my < len(m):
			for mx, v in enumerate(m[my]):
				if v:
					x = (mx + 4) * pas
					rand[x * o:(x + pas) * o] = negru * pas
		inceput = (y0 + y) * geom.stride + x0 * o
		img[inceput:inceput + latura * o] = rand


def compune(geom, randuri_ecran, litere, latime_text=None, continut=None):
	"""imaginea intreaga (pagina vazuta), ca bytearray de stride*yres; latime_text: cat loc au randurile (cu codul QR
	in dreapta, mai putin)"""
	o = geom.octeti
	fundal = geom.pixel(CULORI["fundal"]).to_bytes(4, "little")[:o]
	rand_fundal = fundal * geom.xres + b"\0" * (geom.stride - geom.xres * o)
	img = bytearray(rand_fundal) * geom.yres		# not bytearray(... * yres): that holds two of them, 16 MB at 1080
	continut = continut or Continut(geom)
	y = continut.sus
	for text, marire, culoare in randuri_ecran:
		h = litere.inalt * marire
		if text is None:
			y += h // 2
			continue
		if y + h > continut.jos:
			break
		latime = continut.latime if latime_text is None else min(continut.latime, max(0, latime_text))
		if isinstance(text, tuple):
			# ("bara", per cent): a thin bar as wide as the text
			plin = latime * text[1] // 100
			rand = geom.pixel(culoare).to_bytes(4, "little")[:o] * plin + geom.pixel(CULORI["bara"]).to_bytes(4, "little")[:o] * (latime - plin)
			for r in range(h // 4, h * 3 // 4):
				inceput = (y + r) * geom.stride + continut.stanga * o
				img[inceput:inceput + len(rand)] = rand
			y += h + 4
			continue
		maxim = latime // (litere.lat * marire)
		text = text[:maxim]
		# tabelele treptelor 0..3 -> octetul k al pixelului (fundal, doua amestecuri, culoarea)
		pixeli = []
		for v in range(4):
			c = tuple(CULORI["fundal"][i] + (culoare[i] - CULORI["fundal"][i]) * v // 3 for i in range(3))
			pixeli.append(geom.pixel(c).to_bytes(4, "little"))
		tabele = []
		for k in range(o):
			t = bytearray(256)
			for v in range(4):
				t[v] = pixeli[v][k]
			tabele.append(bytes(t))
		glife = [litere.randuri(c, marire) for c in text]
		for r in range(h):
			acoperire = b"".join(g[r] for g in glife)
			px = bytearray(len(acoperire) * o)
			for k in range(o):
				px[k::o] = acoperire.translate(tabele[k])
			inceput = (y + r) * geom.stride + continut.stanga * o
			img[inceput:inceput + len(px)] = px
		y += h + 4 * marire
	return img


def randuriEcran(date, t, litere, coloane, cu_qr=False):
	"""(text, marire, culoare) de sus in jos; None = o jumatate de rand liber"""
	cod = date.get("cod", "")
	coduri = (date.get("coduri") or cod).split()
	# o limba cu litere fara desen (nu e cazul celor 13) trece pe engleza, numai pe ecran
	r = [(t.get(grupa(cod), ""), 1, CULORI["titlu"]), (cod, 3, CULORI["cod"])]
	if cu_qr:
		for rand in potrivesteText(t.get("qr", ""), coloane):
			r.append((rand, 1, CULORI["adresa"]))
	if len(coduri) > 1:
		r.append(("%s %s" % (t.get("coduri", ""), " ".join(coduri)), 1, CULORI["gri"]))
	for rand in potrivesteText(frazaCod(cod, t), coloane):
		r.append((rand, 1, CULORI["text"]))
	# pe televizor numai prima propozitie a pornirii amestecate, in locul rugamintii de poza (aceleasi randuri si la 720p, cu
	# adresa paginii vazuta); nucleul pornit fata de cel al imaginii sta in randurile tehnice, pagina le are pe toate
	pornire = frazePornire(date, t)[:1]
	# E305 pe un stick USB lent: ce poate face utilizatorul, tot in locul rugamintii de poza (codul QR ramane), ca adresa
	# paginii sa se vada si la 720p
	if not pornire:
		pornire = frazeCauza(date, t)[:1]
	for fraza in pornire:
		for rand in potrivesteText(fraza, coloane):
			r.append((rand, 1, CULORI["titlu"]))
	r.append((None, 1, None))
	if not pornire:
		for rand in potrivesteText(t.get("rugaminte", ""), coloane):
			r.append((rand, 1, CULORI["text"]))
	r.append((FORUM + "   " + EMAIL, 1, CULORI["adresa"]))
	a = adresa(date)
	if a:
		r.append((None, 1, None))
		for rand in potrivesteText(t.get("pagina", ""), coloane):
			r.append((rand, 1, CULORI["text"]))
		r.append((a, 2, CULORI["adresa"]))
	r.append((reincercare(t, date), 1, CULORI["gri"]))
	r.append((None, 1, None))
	for rand in randuriTehnice(date):
		r.append((rand, 1, CULORI["gri"]))
	return r


def randuriActualizare(date, t, coloane, mare=1, titlu=2):
	"""PNT2212A: ten minutes without a change on the TV and the plug is pulled out. How many packages of how many, a bar, the time so far
	and the package of now, drawn again every few seconds: no words, so nothing to translate. `mare` = 2 on a 1080 lines OSD."""
	coloane //= mare

	def randurile(cheie, maxim):
		randuri = potrivesteText(t.get(cheie, ""), max(2, maxim // 2 * 2))
		# Arabic: the words are already drawn from left to right; the first one is on the right
		return [" ".join(reversed(x.split())).rjust(maxim) for x in randuri] if t.get("limba") == "ar" else randuri
	r = [(rand, titlu, CULORI["titlu"]) for rand in randurile("actualizare", coloane * mare // titlu)]
	r.append((None, mare, None))
	if re.fullmatch(r"[0-9]+/[0-9]+", date.get("progres") or ""):
		r.append((date["progres"].replace("/", " / "), 2 * mare, CULORI["adresa"]))
		r.append((("bara", max(0, min(100, int(date.get("procent") or 0)))), mare, CULORI["adresa"]))
		r.append(("%d:%02d   %s" % (divmod(int(date.get("secunde") or 0), 60) + (textAscii(date.get("pachet") or "", 60),)), mare, CULORI["gri"]))
		r.append((None, mare, None))
	for rand in randurile("actualizare2", coloane):
		r.append((rand, mare, CULORI["text"]))
	r.append((None, mare, None))
	if date.get("model"):
		r.append((textAscii("%s %s" % (date["model"], date.get("imagine") or ""), 160), mare, CULORI["gri"]))
	return r


def actualizareaIncape(date, t, litere, continut, mare):
	"""the rows with the biggest letters that still leave the last sentence on the screen (some languages need twice the rows)"""
	for m in range(mare, 0, -1):
		for titlu in range(2 * m, m - 1, -1):
			r = randuriActualizare(date, t, continut.latime // litere.lat, m, titlu)
			pana = max([i for i, x in enumerate(r) if x[2] == CULORI["text"]] or [0]) + 1
			inalt = sum(litere.inalt * k // 2 if x is None else litere.inalt * k + (4 if isinstance(x, tuple) else 4 * k) for x, k, _c in r[:pana])
			if inalt <= continut.inaltime:
				return r
	return r


def randuriPornire(date, t, coloane):
	"""ecranul fazelor pornire si lent: titlul, pasul, cat dureaza de obicei sau ca dureaza mai mult, apoi modelul"""
	if date.get("faza") == "actualizare":
		# MI6 0.7.5: tools/hds-actualizare-intrerupta.py termina o actualizare oprita la jumatate inainte de enigma2 (raportul
		# 606060: minute intregi pe un stick USB 2.0, iar omul a taiat curentul); titlul si rugamintea, fara pas si fara cod
		return randuriActualizare(date, t, coloane)
	r = [(t.get("porneste", ""), 2, CULORI["titlu"]), (None, 1, None)]
	if date.get("faza") == "lent":
		for rand in potrivesteText(t.get("lent", ""), coloane):
			r.append((rand, 1, CULORI["cod"]))
		for rand in potrivesteText(t.get("lent2", ""), coloane):
			r.append((rand, 1, CULORI["text"]))
		r.append((None, 1, None))
	pas = textAscii(date.get("pas") or "", 80)
	if pas:
		try:
			r.append((t.get("pasul", "%s") % pas, 1, CULORI["adresa"]))
		except (TypeError, ValueError):
			r.append((pas, 1, CULORI["adresa"]))
	if date.get("faza") != "lent":
		for rand in potrivesteText(t.get("obisnuit", ""), coloane):
			r.append((rand, 1, CULORI["gri"]))
	r.append((None, 1, None))
	model = date.get("model") or ""
	if model:
		r.append((textAscii("%s %s" % (model, date.get("imagine") or date.get("versiune", "")), 160), 1, CULORI["gri"]))
	return r


# fazele fara cod de diagnostic: fara pagina, fara QR, fara randurile tehnice (actualizare: MI6 0.7.5)
FAZE_FARA_COD = ("pornire", "lent", "actualizare")


def ruleazaEnigma2(radacina="/proc"):
	"""enigma2 ruleaza (un proces cu numele enigma2)"""
	try:
		for n in os.listdir(radacina):
			if n.isdigit():
				try:
					with open(os.path.join(radacina, n, "comm")) as f:
						if f.read().strip() == "enigma2":
							return True
				except (IOError, OSError):
					pass
	except OSError:
		pass
	return False


# GAU1312A (Supreme 0.8.1 finala, 13.12 19:23): mytest.py scrie aici pid-ul lui enigma2 chiar inaintea primului ecran
# (Components/HdsBaraPornire.inainteaPrimuluiEcran). Cat traieste acel enigma2, OSD-ul e al lui: nicio faza nu mai
# scrie pe ecran (ecranul E305 desenat la o prima pornire lenta ramanea in marginile asistentului).
CALE_PRIMUL_ECRAN = "/var/run/hds-primul-ecran"


def primulEcranDeschis(cale=None, radacina="/proc"):
	"""enigma2-ul care a deschis primul ecran (pid-ul din semn) inca ruleaza"""
	try:
		with open(cale or CALE_PRIMUL_ECRAN) as f:
			pid = int(f.read().split()[0])
		with open(os.path.join(radacina, str(pid), "comm")) as f:
			return f.read().strip() == "enigma2"
	except (IOError, OSError, ValueError, IndexError):
		return False


def deseneaza(cale_fb, date, t, t_en, geometrie_ceruta, qr=None, cale_setari=CALE_SETARI, litere=None, tinut=None):
	"""tinut: a framebuffer kept open by the caller, or None. The kernel driver may clear or switch off the layer when the last one closes it."""
	litere = litere or Litere()
	if date.get("faza") == "actualizare":
		t = dict((k, t.get(k, "")) for k in ("actualizare", "actualizare2", "limba"))
		t.update(TEXTE_DESENATE.get(t["limba"], {}))
	text_tot = "".join(v for v in t.values() if isinstance(v, str))
	if any(not litere.are(c) for c in text_tot if c >= " "):
		t = t_en
	faza = date.get("faza") or "cod"
	fd = os.open(cale_fb, os.O_RDWR) if tinut is None else tinut
	try:
		geom = citesteGeometrie(fd, cale_fb, geometrie_ceruta)
		if (geom.bpp not in (16, 32) or geom.xres <= 0 or geom.yres <= 0 or
			geom.xoff < 0 or geom.yoff < 0 or geom.stride < (geom.xoff + geom.xres) * geom.octeti):
			raise OSError(22, os.strerror(22))
		try:
			import fcntl
			fcntl.ioctl(fd, FBIOBLANK, 0)
		except (ImportError, IOError, OSError):
			pass
		continut = Continut(geom, citesteDate(cale_setari))
		latura_qr = latimeQr(geom, qr, continut) if faza not in FAZE_FARA_COD else 0
		cu_qr = bool(latura_qr)
		latime_text = continut.latime - (latura_qr + continut.spatiu_qr if cu_qr else 0)
		coloane = latime_text // litere.lat
		if coloane < 1:
			return geom, 0
		if faza == "actualizare":
			randuri = actualizareaIncape(date, t, litere, continut, 2 if geom.yres >= 1000 else 1)
		elif faza in FAZE_FARA_COD:
			randuri = randuriPornire(date, t, coloane)
		else:
			randuri = randuriEcran(date, t, litere, coloane, cu_qr)
		if faza in FAZE_FARA_COD:
			pass
		elif geom.yres < 800:
			# 720p: codul de doua ori, nu de trei, fara randurile goale si fara randul reincercarii, ca sa incapa
			# randurile tehnice
			fara = reincercare(t, date)
			randuri = [(a, 2 if m == 3 else m, c) for a, m, c in randuri if a is not None and a != fara]
		img = compune(geom, randuri, litere, latime_text, continut)
		if cu_qr:
			puneQr(img, geom, qr, continut)
		if faza in ("pornire", "actualizare") and ruleazaEnigma2():
			# enigma2 a pornit cat se desena: ecranul e al lui
			return geom, 0
		if primulEcranDeschis():
			# enigma2 si-a deschis primul ecran (orice faza, si E305/lent cu enigma2 viu): ecranul e al lui
			return geom, 0
		scris = 0
		if tinut is not None:
			# as the start progress bar does, which is seen on the same receivers; write() below when the driver has no mmap
			try:
				import mmap
				inceput, pas = geom.yoff * geom.stride + geom.xoff * geom.octeti, geom.xres * geom.octeti
				with mmap.mmap(fd, (geom.yoff + geom.yres) * geom.stride) as mm:
					for y in range(geom.yres):
						mm[inceput + y * geom.stride:inceput + y * geom.stride + pas] = img[y * geom.stride:y * geom.stride + pas]
				return geom, geom.yres * pas
			except (ImportError, IOError, OSError, ValueError, IndexError):
				pass
		# Numai pixelii ferestrei vazute: paddingul si celelalte pagini raman intacte,
		# inclusiv cand xoffset muta primul pixel in mijlocul unui rand virtual.
		compact = geom.xoff == 0 and geom.stride == geom.xres * geom.octeti
		for y in (range(1) if compact else range(geom.yres)):
			os.lseek(fd, (geom.yoff + y) * geom.stride + geom.xoff * geom.octeti, 0)
			rand = memoryview(img) if compact else memoryview(img)[y * geom.stride:y * geom.stride + geom.xres * geom.octeti]
			while rand:
				n = os.write(fd, rand)
				if n <= 0:
					return geom, scris
				scris += n
				rand = rand[n:]
		return geom, scris
	finally:
		if tinut is None:
			os.close(fd)


class Actualizarea(object):
	"""The screen of an update, drawn again and again from inside tools/hds-actualizare-intrerupta.py (no process for each drawing)."""

	def __init__(self, cale_fb, dosar_python, cale_setari=CALE_SETARI, geometrie=None):
		texte_diag = texteDiagnostic(dosar_python)
		limba = alegeLimba({}, texte_diag, cale_setari)
		self.t, self.t_en = dict(texte(limba, texte_diag), limba=limba), texte("en", texte_diag)
		self.fb, self.setari, self.litere = cale_fb, cale_setari, Litere()
		self.rezerva = geometrie or Geometrie(1280, 720, 32)
		self.fd = None		# kept open from the first drawing until this program ends, right before enigma2 (.132, 23.12.2026)

	def arata(self, **date):
		"""-> bytes written; 0 when the interface runs, so the screen is its own"""
		if self.fd is None:
			self.fd = os.open(self.fb, os.O_RDWR)
		geom, scris = deseneaza(self.fb, dict((k, str(v)) for k, v in date.items()), self.t, self.t_en, self.rezerva, None, self.setari, self.litere,
			self.fd)
		self.stare = "%s, %d octeti, din nou cititi: %s" % (geom.text(), scris, self._seVede(geom) if scris else "-")
		return scris

	def _seVede(self, geom):
		"""the middle of the title read back through the same open framebuffer: for the log of a receiver nobody looks at"""
		try:
			os.lseek(self.fd, (geom.yoff + geom.yres // 12) * geom.stride, 0)
			d = os.read(self.fd, geom.stride)
			return "la fel ca desenul" if len(set(d[i:i + geom.octeti] for i in range(0, len(d), geom.octeti))) > 1 else "o singura culoare"
		except (IOError, OSError) as e:
			return str(e)


# ---------------------------------------------------------------- pornirea

def argumente(argv):
	a = {"--date": "", "--dosar": "", "--python": "", "--fb": "", "--jurnal": "", "--geometrie": "", "--setari": CALE_SETARI,
		"--radacina": ""}
	fara_fb = False
	i = 0
	while i < len(argv):
		if argv[i] == "--fara-fb":
			fara_fb = True
		elif argv[i] in a and i + 1 < len(argv):
			a[argv[i]] = argv[i + 1]
			i += 1
		i += 1
	return a, fara_fb


def main(argv):
	a, fara_fb = argumente(argv)
	date = citesteDate(a["--date"])
	faza = date.get("faza") or "cod"
	if faza not in FAZE_FARA_COD and not date.get("cod"):
		print("fara cod in %s" % a["--date"])
		return 1
	texte_diag = texteDiagnostic(a["--python"])
	limba = alegeLimba(date, texte_diag, a["--setari"])
	t = dict(texte(limba, texte_diag), limba=limba)
	t_en = texte("en", texte_diag) if limba != "en" else t
	jurnal = jurnalCaderi(a["--jurnal"]) if a["--jurnal"] else []
	if faza not in FAZE_FARA_COD:
		punePornirea(date, pornireAmestecata(a["--python"], a["--radacina"]))
	if a["--dosar"] and faza not in FAZE_FARA_COD:
		try:
			scriePagina(a["--dosar"], date, t, t_en, jurnal)
			print("pagina scrisa (%s)" % limba)
		except (IOError, OSError) as e:
			print("pagina nu s-a scris: %s" % e)
	if fara_fb or not a["--fb"]:
		return 0
	if not os.path.exists(a["--fb"]):
		print("fara %s" % a["--fb"])
		return 0
	rezerva = Geometrie(1280, 720, 32)
	if a["--geometrie"]:
		try:
			l, i, b = (int(x) for x in a["--geometrie"].lower().split("x"))
			rezerva = Geometrie(l, i, b)
		except ValueError:
			pass
	qr = matriceQr(a["--python"], date, jurnal, limba) if faza not in FAZE_FARA_COD else None
	try:
		geom, scris = deseneaza(a["--fb"], date, t, t_en, rezerva, qr, a["--setari"])
		print("imaginea pe %s: %s, %d octeti" % (a["--fb"], geom.text(), scris))
	except (IOError, OSError) as e:
		print("imaginea nu s-a desenat: %s" % e)
		return 1
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
