# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The tuner menus of Enigma2 in the application while there is no tuner, opened by Enigma2 itself as with the remote control (HDS_PROBA = this file):
the entries are all there, the list of the tuners says when they come, a screen that needs a tuner says the same instead of opening.
   PROBA=proba-meniu.py bash sistem/proba-enigma2.sh WORK"""
import json

from enigma import eTimer
from Components.Language import language
from Components.NimManager import nimmanager
from Screens import Menu as M
from Screens.MessageBox import MessageBox
from Plugins.SystemPlugins.HdsAndroid import plugin as P

rez, texte = [0, 0], json.load(open(P.__file__.rsplit("/", 1)[0] + "/texte.json", encoding="utf-8"))


def spune(t):
	print("[canal] %s" % t)


def e(ce, cond, spus=""):
	rez[0 if cond else 1] += 1
	spune("%s %s %s" % ("   ok" if cond else "WRONG", ce, spus))


def fata(): return session.current_dialog
def inchide(): fata().close()


def deschide(cheie):
	session.open(M.Menu, M.nodMeniu(cheie))


def randuri():
	return [x[2] for x in (fata()._flatlist if fata()._modDale else fata()["menu"].list)]


def alege(intrare):
	"""OK on the entry with this entryID"""
	for x in (fata()._flatlist if fata()._modDale else fata()["menu"].list):
		if x[2] == intrare:
			return x[1]()
	e("the entry %s" % intrare, False, repr(randuri()))


def lista():
	d = fata()
	e("Tuner settings opens", type(d).__name__ == "NimSelection", type(d).__name__)
	r = d["nimlist"].list
	e("one row, with our text", len(r) == 1 and (r[0][1], r[0][2]) == (texte["tunere"]["ro"], texte["tunere_ce"]["ro"]), repr([x[1:3] for x in r]))
	d.okbuttonClick()
	e("OK on it opens nothing", fata() is d)


def mesaj(ce):
	d = fata()
	e(ce + ": the message", isinstance(d, MessageBox) and texte["tunere_lipsa"]["ro"] in str(getattr(d, "text", "")) + str(d["text"].getText() if "text" in d else ""), type(d).__name__)
	if isinstance(d, MessageBox):
		d.close(True)


def limbi():
	v = language.getLanguage
	try:
		language.getLanguage = lambda: "sv_SE"
		e("a language without our text gets the English one", P.T("tunere") == texte["tunere"]["en"], P.T("tunere"))
	finally:
		language.getLanguage = v


fara = P.fara


def cuTuner():
	"""the same screens when there is a tuner: then nothing of ours may be left in them"""
	P.fara = lambda: False
	deschide("hds_tunere_scanare")


def listaCuTuner():
	r = [x[0] for x in fata()["nimlist"].list]
	e("with a tuner: Tuner settings is Enigma2's own", type(fata()).__name__ == "NimSelection" and "hds_tuner_aspect" in r and "hds_android" not in r and fata()["key_green"].getText(), repr(r))


def scanareCuTuner():
	d = type(fata()).__name__
	e("with a tuner: the scan opens its own screen", d == "ScanerSatelit", d)
	if d not in ("Menu", "InfoBar"):
		fata().close()


pasi = [
	(1, lambda: spune("tuners here: %d (this test is for none)" % len(nimmanager.nim_slots))),
	(0, limbi),
	(0, lambda: e("no line of the row is longer than it (75 letters)", all(len(l) <= 75 for t in texte["tunere_ce"].values() for l in t.split("\n")))),
	(15, lambda: deschide("hds_tunere_scanare")),		# the message about the disks of WSL must be gone from the captures
	(3, lambda: e("the entries of Enigma2 are there", {"hds_tunere_setari_tuner", "hds_tunere_scanare_canale", "hds_tunere_antena"} <= set(randuri()), repr(randuri()))),
	(0, lambda: spune("PHOTO meniu")),
	(3, lambda: alege("hds_tunere_setari_tuner")),
	(3, lista),
	(0, lambda: spune("PHOTO tunere")),
	(3, inchide),
	(1, lambda: alege("hds_tunere_tuner_rezerva")),
	(1, lambda: mesaj("the backup tuner")),
	(1, inchide),
]
for meniu, intrari in (("hds_scanare_satelit", ("hds_satelit_transponder", "hds_satelit_mai_multi", "hds_satelit_oarba")), ("hds_scanare_cablu", ("hds_cablu_automat",)),
		("hds_scanare_terestru", ("hds_terestru_automat",)), ("hds_antena", ("hds_antena_lnb", "hds_antena_rotire", "hds_antena_gasire_semnal"))):
	pasi.append((1, lambda m=meniu: deschide(m)))
	for i in intrari:
		pasi += [(1, lambda i=i: alege(i))] + ([(1, lambda: spune("PHOTO mesaj"))] if i == "hds_satelit_transponder" else []) + [(3, lambda i=i: mesaj(i))]
	pasi.append((1, inchide))
pasi += [
	(1, cuTuner),
	(1, lambda: alege("hds_tunere_setari_tuner")),
	(2, listaCuTuner),
	(1, inchide),
	(1, inchide),
	(1, lambda: deschide("hds_scanare_satelit")),
	(1, lambda: alege("hds_satelit_transponder")),
	(4, scanareCuTuner),
	(2, inchide),
	(0, lambda: setattr(P, "fara", fara)),
	(1, lambda: deschide("gui_menu")),
	(1, lambda: alege("hds_android")),
	(1, lambda: e("the setting of the application is seen", fata().getTitle() == texte["meniu"]["ro"] and fata()["config"].instance is not None and fata()["description"].instance is not None, repr(fata().skinName))),
	(1, lambda: spune("PHOTO setarea")),
	(3, inchide),
	(1, inchide),
	(0, lambda: spune("%d of %d" % (rez[0], sum(rez)))),
	(0, lambda: spune("DONE")),
]


def urmatorul():
	if not pasi:
		return
	_s, f = pasi.pop(0)
	try:
		f()
	except Exception as x:
		e("step", False, repr(x))
	if pasi:
		ceas.start(max(50, int(pasi[0][0] * 1000)), True)


ceas = session.hdsProbaCeas = eTimer()
ceas.callback.append(urmatorul)
ceas.start(1000, True)
