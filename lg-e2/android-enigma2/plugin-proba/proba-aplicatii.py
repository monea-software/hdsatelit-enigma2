# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""What a person can start in the application, asked from Enigma2 itself (HDS_PROBA = this file): every row of every menu is opened as with OK and what comes is
written down (the screen, a message, an error), then the cards of Applications and the extensions. One line each, "ROW|...", in RESULT; a row that stops Enigma2 is
written as STOPPED at the next start, which goes on after it, so it is started again until it says ALL DONE.
   PROBA=proba-aplicatii.py TIMP=900 bash sistem/proba-enigma2.sh WORK          (a file /home/root/nav-list in the system: only what is offered, nothing but the menus is opened)"""
import os
import time
import traceback

from enigma import eTimer
from Components.SystemInfo import SystemInfo
from Screens import Menu as M

RESULT, ACUM = "/home/root/nav-result.txt", "/home/root/nav-now.txt"
NUMAI = os.path.exists("/home/root/nav-list")
# not opened: they end or change this run itself, write on disks of the computer, or speak with our server
FARA = {"factory_reset", "restart_enigma", "restart", "standby", "deep_standby", "hds_asistenta", "hds_beta_tester", "harddisk_init", "harddisk_check",
	"hds_swap_manager", "hds_montare_discuri", "hds_sistem_montare_discuri", "hds_actualizari", "hds_imagine_online", "hds_software_update"}


def scrie(*c):
	with open(RESULT, "a", encoding="utf-8") as f:
		f.write("ROW|" + "|".join(str(x).replace("\n", " / ").replace("|", "/") for x in c) + "\n")
	print("[canal] ROW " + " | ".join(str(x).replace("\n", " / ") for x in c)[:230])


def acum(t=None):
	if t is None:
		if os.path.exists(ACUM):
			os.remove(ACUM)
	else:
		with open(ACUM, "w", encoding="utf-8") as f:
			f.write(t)


def fata():
	return session.current_dialog


def texte(d):
	"""what a person reads on that screen, the first words of it"""
	r = [str(getattr(d, "getTitle", lambda: "")() or "")]
	for k in list(d.keys()):
		try:
			t = d[k].getText() if hasattr(d[k], "getText") else getattr(d[k], "text", "")
		except Exception:
			continue
		if isinstance(t, str) and t.strip() and t.strip() not in r and not str(k).startswith("key_"):
			r.append(t.strip())
	try:
		r.append("rows: %d" % len(d["config"].list))
	except Exception:
		pass
	return " ~ ".join(r)[:420]


def randuri(d):
	return list(d._flatlist if d._modDale else d["menu"].list)


def inapoi(d):
	"""closes what is over the screen d"""
	for _i in range(8):
		x = fata()
		if x is d:
			return True
		try:
			x.close()
		except Exception as e:
			print("[canal] close: %r" % (e,))
		yield 0.4
	return fata() is d


def gata():
	r = set()
	if os.path.exists(RESULT):
		with open(RESULT, encoding="utf-8") as f:
			r = {l.split("|")[1] for l in f if l.startswith("ROW|")}
	return r


vazute, facute = set(), gata()


def deschide(d, cheie, titlu, f):
	"""OK on a row: what is in front after it"""
	acum(cheie + "|" + titlu)
	t = time.monotonic()
	try:
		f()
	except Exception as e:
		scrie(cheie, titlu, "ERROR", repr(e), traceback.format_exc().strip().splitlines()[-3].strip())
		acum()
		yield from inapoi(d)
		return
	while fata() is d and time.monotonic() - t < 12:
		yield 0.2
	yield 2.0
	x = fata()
	if x is d:
		scrie(cheie, titlu, "NOTHING", "")
	elif isinstance(x, M.Menu):
		acum()
		return x
	else:
		scrie(cheie, titlu, type(x).__name__, texte(x))
	acum()
	if not (yield from inapoi(d)):
		scrie(cheie + "!", titlu, "DOES NOT CLOSE", type(fata()).__name__)


def submeniu(f):
	"""the function of a row that opens another menu (Menu.deschideMeniu)"""
	return getattr(getattr(f, "fnc", None), "__name__", "") == "deschideMeniu"


def meniu(d, drum):
	for r in randuri(d):
		id_, titlu = str(r[2]), str(r[4] if len(r) > 4 and r[4] else r[0])
		cheie = drum + "/" + id_
		if id_ == "undefined":
			cheie += ":" + titlu
		if cheie in facute or id_ == "hds_cauta_rand":
			continue
		if id_ in FARA:
			scrie(cheie, titlu, "not opened here", "")
			continue
		if NUMAI and not submeniu(r[1]):
			scrie(cheie, titlu, "offered", "")
			continue
		x = yield from deschide(d, cheie, titlu, r[1])
		if x is None:
			continue
		if id_ in vazute:
			scrie(cheie, titlu, "menu", "the same as above")
		else:
			vazute.add(id_)
			print("[canal] MENU %s %s" % (cheie, titlu))
			yield from meniu(x, cheie)
			scrie(cheie, titlu, "menu", "%d rows" % len(randuri(x)))
		yield from inapoi(d)


def aplicatii(d):
	from Components import HdsAplicatii as A
	from Components.PluginComponent import plugins
	from Components import HdsExtensiiLucru as L
	A.catalogAcum()
	for _i in range(60):
		if not A.catalogInLucru():
			break
		yield 0.5
	c = A.catalogAcum()
	for a in A.toate():
		cheie = "app/" + a["id"]
		if cheie in facute:
			continue
		s = A.stareMagazin(a, c)
		if s is None:
			scrie(cheie, a["titlu"], "not in the list", "")
			continue
		if s not in (A.INSTALAT, A.ACTUALIZARE):
			scrie(cheie, a["titlu"], "in the list, " + s, "")
			continue
		if NUMAI:
			scrie(cheie, a["titlu"], "offered", "")
			continue
		greseala = []
		x = yield from deschide(d, cheie, a["titlu"], lambda: greseala.append(A.porneste(session, a)))
		if x is not None:
			yield from inapoi(d)
		if greseala and greseala[0]:
			scrie(cheie + ":says", a["titlu"], "MESSAGE", greseala[0])
	scrie("extensions", "Extensions", "list", ", ".join("%s (%s)" % (p.name, L.idPlugin(p.path)) for p in L.unulPePlugin(L.pluginuriDeDeschis(plugins), plugins)))
	scrie("extensions-blue", "Blue key", "list", ", ".join("%s (%s)" % (p.name, L.idPlugin(p.path)) for p in L.pluginuriAlbastru(plugins)))
	if c is not None:
		scrie("feed", "packages a person can install", "list", ", ".join(sorted(n for n, p in c.pachete.items() if p.se_poate_instala)))


def tot():
	yield 12
	d = fata()
	if os.path.exists(ACUM):
		cheie, titlu = open(ACUM, encoding="utf-8").read().split("|", 1)
		scrie(cheie, titlu, "STOPPED ENIGMA2", "")
		facute.add(cheie)
		acum()
	yield from inapoi(d)
	scrie("systeminfo", "true", ", ".join(sorted(k for k, v in SystemInfo.items() if v is True)))
	yield from aplicatii(d)
	x = yield from deschide(d, "mainmenu", "", lambda: session.open(M.MainMenu, d._hdsMeniuNod()))
	if x is None:
		scrie("mainmenu", "", "ERROR", "the menu does not open: %s" % type(fata()).__name__)
	else:
		yield from meniu(x, "")
		yield from inapoi(d)
	print("[canal] ALL DONE")
	print("[canal] DONE")


pasi = tot()


def urmatorul():
	try:
		s = next(pasi)
	except StopIteration:
		return
	except Exception:
		print("[canal] the test itself: " + traceback.format_exc())
		print("[canal] DONE")
		return
	ceas.start(max(20, int(s * 1000)), True)


ceas = session.hdsProbaCeas = eTimer()
ceas.callback.append(urmatorul)
ceas.start(500, True)
