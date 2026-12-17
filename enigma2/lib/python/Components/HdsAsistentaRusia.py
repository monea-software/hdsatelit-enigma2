# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAsistentaRusia.py: sfatul cu VPN pentru receptoarele din Rusia, la pornirea asistentei de la distanta (RUA1312A,
# Eduard 13.12.2026 04:37). Unii furnizori de internet din Rusia pot bloca sau incetini legatura cu serverul nostru de
# asistenta (forum 3085: asistenta nu pornea fara VPN). Omul afla de la inceput ce poate face.
#
# Cand e „Rusia” (inRusia), numai din ce stie deja receptorul, fara nicio cerere noua:
#   - tara aflata deja dupa adresa de internet (Components/HdsCeas.taraNtp: raspunsurile primite de HdsLimbaTara si
#     HdsFusTara, numai din memorie) este RU;
#   - sau fusul orar al receptorului este unul al Rusiei (FUSURI_RU, din zone.tab). Fusul se citeste din legatura
#     /etc/localtime (ce e aplicat acum), altfel din config.timezone.val prin lista Components/Timezones.
#   Europe/Simferopol nu e in lista, cu buna stiinta: zone.tab il da la Ucraina, iar un om din Ucraina nu trebuie sa
#   primeasca mesajul „din Rusia” la fiecare pornire. Europe/Minsk (tot +3) nu e Rusia.
#   Tara aflata dupa internet vine de la serverul nostru; la cine are blocajul, cererea aceea cade si ea si tara ramane
#   goala, iar fusul automat ramane cel din fabrica. De aceea, la pornirea care nu ajunge la server (pentruEsec), sfatul
#   se da si cand limba meniului e rusa.
#
# Unde se vede:
#   - pe televizor: Screens/HdsAsistenta.HdsAsistentaAlege, la Start, o fereastra de informare (fara Da/Nu), care se
#     inchide cu OK sau singura dupa FEREASTRA_S, apoi asistenta porneste ca de obicei. Fereastra se arata inainte de
#     pornire, nu dupa: dupa pornire vine indata intrebarea „Cu ce te ajut?” (Screens/HdsAsistentaSemn.pornesteInceput),
#     iar doua ferestre modale una peste alta s-ar fi inchis in ordinea gresita;
#   - din pagina web: pagina /assistance il arata sub butonul Start si cat asistenta inca nu s-a conectat (campul
#     vpn_rusia din asistenta_web.stare). Anuntul de pe televizor la pornirea din web ramane scurt: dupa el vine indata
#     intrebarea „Cu ce te ajut?”, iar un anunt lung ar acoperi-o;
#   - cand pornirea nu ajunge la server: un rand in jurnalul asistentei la prima asteptare (serverul nu raspunde /
#     internetul lipseste: reincercarile tin pana la 10 minute) si in eroarea de pornire de la capat (ecran si web).
#
# Textul: in rusa (TEXT_VPN_RU, scris aici, ca sa nu depinda de catalogul limbii de acum), iar sub el, cand meniul nu e
# in rusa, in limba meniului (TEXT_VPN, tradus prin _()). Textul e conditional („Dacă ești în Rusia”),
# deci nu strica la un om care vorbeste rusa din alta tara.
#
# Fisierul nu importa nimic din enigma la incarcare: probele de pe PC il folosesc direct (fusul, tara si limba se dau).

import os


def N_(text):
	"""Marcaj pentru xgettext (--keyword=N_): textele se traduc la folosire."""
	return text


def _t(text):
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


# fusurile orare ale Rusiei din zone.tab (tzdata), plus vechiul nume al Moscovei
FUSURI_RU = frozenset((
	"Europe/Kaliningrad", "Europe/Moscow", "W-SU", "Europe/Kirov", "Europe/Volgograd", "Europe/Astrakhan",
	"Europe/Saratov", "Europe/Ulyanovsk", "Europe/Samara", "Asia/Yekaterinburg", "Asia/Omsk", "Asia/Novosibirsk",
	"Asia/Barnaul", "Asia/Tomsk", "Asia/Novokuznetsk", "Asia/Krasnoyarsk", "Asia/Irkutsk", "Asia/Chita",
	"Asia/Yakutsk", "Asia/Khandyga", "Asia/Vladivostok", "Asia/Ust-Nera", "Asia/Magadan", "Asia/Sakhalin",
	"Asia/Srednekolymsk", "Asia/Kamchatka", "Asia/Anadyr",
))

# cat sta fereastra de pe televizor daca omul nu apasa OK
FEREASTRA_S = 20
# motivele de pornire cazuta dupa care sfatul are rost (nu „cablu”, „wifi”, „retea”: acolo lipseste reteaua de acasa)
MOTIVE_ESEC = ("server", "internet", "https", "dns")

# VPN-ul pe router sau pe calculator, nu pe receptor: programele VPN ale receptorului (Components/HdsVpn: openvpn, wg) se
# instaleaza din feedul de pe stb.hdsatelit.com, adica tocmai de pe serverul la care furnizorul limiteaza legatura
# scurt: limba meniului si rusa incap amandoua pe o singura pagina a ferestrei (captura RUA1312A/emulator-ro)
TEXT_VPN = N_("Dacă ești în Rusia: unii furnizori de internet pot bloca serverul nostru de asistență. Dacă asistența "
	"nu se conectează, pornește un VPN pe router sau pe calculatorul prin care receptorul iese în internet și încearcă "
	"din nou.")
# aceeasi fraza in rusa, aratata sub limba meniului; termenii ca in po/ru.po („ресивер”, „Удалённая помощь”, „ты”).
# Proba test_rua1312a_* cere ca traducerea din ru.po sa fie chiar textul acesta.
TEXT_VPN_RU = ("Если ты в России: некоторые провайдеры могут блокировать наш сервер удалённой помощи. Если помощь "
	"не подключается, включи VPN на роутере или на компьютере, через который ресивер выходит в интернет, и попробуй "
	"снова.")
# titlul ferestrei de pe televizor (acelasi ca al ecranului asistentei)
TEXT_TITLU = N_("Asistență de la distanță")


def _fusDinLegatura(cale="/etc/localtime"):
	try:
		tinta = os.readlink(cale)
	except OSError:
		return ""
	parte = tinta.split("zoneinfo/", 1)
	return parte[1] if len(parte) == 2 else ""


def _fusDinSetari():
	try:
		from Components.config import config
		from Components.Timezones import timezones
		nume = config.timezone.val.value
		return next((z for (n, z) in timezones.timezones if n == nume), "")
	except Exception:
		return ""


def fusulReceptorului():
	"""Zona orara aplicata acum ("Europe/Moscow"); "" cand nu se stie."""
	return _fusDinLegatura() or _fusDinSetari()


def taraAflata():
	"""Codul tarii aflat deja dupa adresa de internet ("RU"), numai din memorie; "" cand nu se stie."""
	try:
		from Components import HdsCeas
		return (HdsCeas.taraNtp() or "").strip().upper()
	except Exception:
		return ""


def limbaMeniului():
	try:
		from Components.Language import language
		return (language.getLanguage() or "")[:2].lower()
	except Exception:
		return ""


def inRusia(fus=None, tara=None):
	"""True cand tara aflata e RU sau fusul orar e al Rusiei. fus/tara: pentru probe."""
	tara = taraAflata() if tara is None else (tara or "").strip().upper()
	if tara == "RU":
		return True
	fus = fusulReceptorului() if fus is None else (fus or "")
	return fus in FUSURI_RU


def pentruEsec(motiv, fus=None, tara=None, limba=None):
	"""Sfatul are rost dupa o pornire cazuta cu motivul acesta: legatura cu serverul (MOTIVE_ESEC) si receptorul pare in
	Rusia sau meniul e in rusa (tara aflata dupa internet lipseste tocmai la cine are blocajul)."""
	if motiv not in MOTIVE_ESEC:
		return False
	if inRusia(fus=fus, tara=tara):
		return True
	limba = limbaMeniului() if limba is None else (limba or "")[:2].lower()
	return limba == "ru"


def textVpn(limba=None):
	"""Sfatul in rusa, iar dedesubt in limba meniului (cand meniul nu e in rusa). Rusa prima: e obligatorie si asa
	ramane mereu pe prima pagina a ferestrei; in germana sau greaca, cu limba meniului sus, rusa trecea pe pagina 2
	(capturi RUA1312A/emulator-de, emulator-el)."""
	limba = limbaMeniului() if limba is None else (limba or "")[:2].lower()
	if limba == "ru":
		return TEXT_VPN_RU
	return "%s\n\n%s" % (TEXT_VPN_RU, _t(TEXT_VPN))
