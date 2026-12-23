# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""PRIM2212: a restart the image has decided by itself and has announced (the network of the restored copy, the plugins that came
back, the antenna brought from another image).

The canary of 22.12.2026 (ZGEMMA H8SE and H8.2H Plus, 3 times out of 3): "The receiver restarts once now" closed by itself after 15 s,
"What's new" opened over the channel in the same moment, and the session gives the answer of a window only when its parent is in front
again. So the receiver restarted only when the user closed "What's new"; until then the Wi-Fi of the copy was off.

From the decision until the restart:
- the notification queue shows only the announcement; the windows of the first contact stay in the queue and come back at the next
  boot, by their own rule. The few that mark themselves as seen when they are queued are kept on disk (_pastreaza, reia);
- the restart has its own clock. It does not wait for the answer of a window, nor for the user to come back to the channel;
- it still waits for what it would break: a recording, a scan, a copy, an image being written, opkg (_asteapta). Meanwhile everything
  else is shown as usual, only the windows of the first contact (PRIM_CONTACT) keep waiting."""
import json
import os
import sys
from time import monotonic, time

PAS_MS = 1000
# a screen opened by the user keeps the announcement away until no key was pressed for so long; then it opens over that screen
ECRAN_DESCHIS_S = 60
# tine(): if the restart does not come in this time, the first-contact windows open
TINE_S = 600
# the restart is asked again if the interface is still running after this time
INCA_AICI_S = 120
FISIER = "ferestre-dupa-repornire.json"     # in HdsCopieSetari.dosar_restaurare()

# Screens that open by themselves at the first boots and are not urgent (class names, as in the queue).
PRIM_CONTACT = ("HdsJurnalVersiuni", "HdsCautaSetariAnunt", "HdsBucheteOrfane", "ListaGoala", "HdsImagineOnline", "HdsCompletari",
	"MainMenu")
# Messages that are marked as seen when they are queued, not when they are closed.
O_SINGURA_DATA = ("HdsSunetVolum", "HdsPersonalizari", "HdsActualizariPornire", "HdsActualizari", "HdsRezolutieTv", "HdsTraducereChei",
	"HdsSatelitiScosi", "HdsImagineOnline", "HdsTasteRestaurate")

_GOL = {"cod": None, "session": None, "raspuns": None, "secunde": 0, "gata_la": None, "aratat_la": None, "acum": False, "motiv": "",
	"cerut_la": None, "ceas": None, "tasta": None, "tinut_la": None}
_STARE = dict(_GOL)


def _jurnal(text):
	print("[HdsRepornireHotarata] %s" % text)


def hotarata():
	"""True from the decision until the restart: the windows of the first contact wait for the next boot."""
	return _STARE["cod"] is not None


def vine():
	"""mytest.py, before the first screen: the restored copy asks for a restart, so the first setup wizard also waits for the next
	boot; the announcement comes over the channel (HdsCopieSetari._arata_rezultatul)."""
	from Components import HdsCopieSetari as C
	rez = C.citeste_rezultat()
	if not rez or rez.get("repornire") != "ceruta":
		return False
	tine("reteaua din copie intra la repornire")
	return True


def tine(motiv):
	"""The restart is certain, but someone else does it (or announces it later): the windows of the first contact wait from now."""
	if not hotarata():
		_STARE.update(cod=0, tinut_la=monotonic())
		_pornesteCeasul()
		_jurnal("ferestrele primului contact asteapta: %s" % motiv)


def elibereaza():
	"""The restart is not done any more: what was waiting opens."""
	if hotarata():
		_opreste()
		_trezesteCoada()


def _opreste():
	if _STARE["ceas"] is not None:
		_STARE["ceas"].stop()
	_STARE.update(_GOL)


def _hotaraste(session, cod):
	# a full reboot (2) also does what an interface restart (3) would have done
	_STARE.update(session=session, cod=2 if 2 in (cod, _STARE["cod"]) else cod)
	_pornesteCeasul()


def _pornesteCeasul():
	if _STARE["ceas"] is None:
		try:
			from enigma import eTimer
		except ImportError:  # probes on PC
			return
		_STARE["ceas"] = eTimer()
		try:
			_STARE["legatura"] = _STARE["ceas"].timeout.connect(pas)
		except AttributeError:
			_STARE["ceas"].callback.append(pas)
		_STARE["ceas"].start(PAS_MS, False)


def anunta(session, cod, fereastra, secunde=15):
	"""Decides the restart (cod of TryQuitMainloop) and announces it: `fereastra` = what MessageBox receives, with "text". It is done
	when the user closes the announcement or by itself after `secunde`."""
	from Tools import Notifications
	from Screens.MessageBox import MessageBox

	def raspuns(*_a):
		_STARE["acum"] = True
		pas()
	_hotaraste(session, cod)
	_STARE.update(raspuns=raspuns, secunde=secunde, gata_la=None, aratat_la=None, acum=False)
	_jurnal("repornire hotarata (cod %d), anuntata pentru %d s" % (_STARE["cod"], secunde))
	fereastra = dict(fereastra)
	Notifications.AddNotificationWithCallback(raspuns, MessageBox, fereastra.pop("text"), type=MessageBox.TYPE_INFO, timeout=secunde,
		**fereastra)


def reporneste(session, cod):
	"""The same without an announcement of its own (it was said already): as soon as nothing important is running."""
	_hotaraste(session, cod)
	_STARE["acum"] = True
	_jurnal("repornire hotarata (cod %d)" % _STARE["cod"])
	pas()


def urmatoarea(coada):
	"""For InfoBarNotifications: which entry of the queue may open now; None = all of them wait."""
	if not hotarata():
		return coada[0] if coada else None
	if _STARE["raspuns"] is not None:
		for x in coada:
			if x[0] is _STARE["raspuns"]:
				return x
		if not _STARE["motiv"]:
			return None
	return next((x for x in coada if getattr(x[1], "__name__", "") not in PRIM_CONTACT), None)


def _trezesteCoada():
	from Tools import Notifications
	for apel in list(Notifications.notificationAdded):
		apel()


def _interfataPornita(session):
	return bool((getattr(session, "hdsPornireStare", None) or {"interfata": True}).get("interfata"))


def _poateDeschide(session):
	"""A screen is in execution and none is just closing: otherwise Session.open refuses."""
	if not getattr(session, "in_exec", True):
		return False
	ceas = getattr(session, "delay_timer", None)
	return not (ceas is not None and ceas.isActive())


# Long tasks that are neither a job, nor opkg, nor in HdsMemorieDriver.lucrariImagine. Writing an image from the stick
# (Screens/HdsSoftwareUpdate) reserves imagine_online too. A module that is not loaded has nothing running.
_LUCRARI = (("HdsImagineOnline", lambda m: m.imagine_online.ocupat()), ("HdsCopieImagine", lambda m: m.ocupat()),
	("HdsImportSurse", lambda m: m.ocupat()))


def _asteapta(session):
	"""What the restart would break now, in words for the log; '' = nothing."""
	motive = []
	try:
		from Components.HdsActualizari import motiv_asteptare
		from Components.HdsMemorieDriver import lucrariImagine
		motive = [m for m in [motiv_asteptare(session)] + lucrariImagine() if m]
		for nume, ruleaza in _LUCRARI:
			modul = sys.modules.get("Components." + nume)
			if modul is not None and ruleaza(modul):
				motive.append(nume)
	except Exception as e:
		_jurnal("ce ruleaza acum: %r" % (e,))
	return ", ".join(motive)


def pas():
	"""Every second, on the interface thread, from the decision until the restart."""
	session = _STARE["session"]
	if _STARE["cod"] == 0 and monotonic() - _STARE["tinut_la"] > TINE_S:
		_jurnal("repornirea asteptata nu a venit")
		return elibereaza()
	if not _STARE["cod"] or session is None or not _interfataPornita(session):
		return
	acum = monotonic()
	if not _STARE["acum"]:
		_anuntul(session, acum)
	if _STARE["acum"] and (_STARE["cerut_la"] is None or acum - _STARE["cerut_la"] > INCA_AICI_S):
		_reporneste(session, acum)


def _anuntul(session, acum):
	from Tools import Notifications
	from Components import HdsTaste
	tasta = HdsTaste.ultimele()[-1:]
	if _STARE["gata_la"] is None or tasta != _STARE["tasta"]:
		_STARE.update(gata_la=acum, tasta=tasta)
	in_coada = next((x for x in Notifications.notifications if x[0] is _STARE["raspuns"]), None)
	if _STARE["aratat_la"] is None:
		if in_coada is None:
			_STARE["aratat_la"] = acum
		elif acum - _STARE["gata_la"] >= ECRAN_DESCHIS_S and not _asteapta(session):
			if _inStandby():
				_STARE["acum"] = True
			elif _poateDeschide(session):
				# The user left a screen open: the announcement comes over it.
				Notifications.notifications.remove(in_coada)
				_STARE["aratat_la"] = acum
				session.openWithCallback(_STARE["raspuns"], in_coada[1], *in_coada[2], **in_coada[3])
	elif acum - _STARE["aratat_la"] >= _STARE["secunde"] + 3:
		# The announcement is over, but its answer waits behind another window.
		_STARE["acum"] = True


def _reporneste(session, acum):
	motiv = _asteapta(session)
	if motiv != _STARE["motiv"]:
		_STARE["motiv"] = motiv
		_jurnal("repornirea asteapta: %s" % motiv if motiv else "repornirea nu mai are ce astepta")
		if motiv:
			_trezesteCoada()
	if motiv or not _poateDeschide(session):
		return
	_STARE["cerut_la"] = acum
	_pastreaza()
	_jurnal("repornesc (cod %d)" % _STARE["cod"])
	if _inStandby():
		return _dinStandby()
	from Screens.Standby import TryQuitMainloop
	session.open(TryQuitMainloop, _STARE["cod"])


def _inStandby():
	from Screens import Standby
	return getattr(Standby, "inStandby", None) is not None


def _dinStandby():
	"""Nobody is watching: the receiver restarts and goes back to standby, without waking the TV."""
	if _STARE["cod"] == 3:
		from Components.HdsActualizari import reporneste_din_standby
		return reporneste_din_standby()
	from Components import HdsMemorieDriver as M
	M.scrieNoaptea({"ora": int(time()), "boot": M.bootId(), "standby": 1, "motiv": "restaurare"})
	M._repornesteReceptorul()


# ---------------------------------------------------------------- messages that would be lost

def _cale():
	from Components import HdsCopieSetari as C
	return os.path.join(C.dosar_restaurare(), FISIER)


def _pastreaza():
	"""The queue disappears with the process; a message already marked as seen would never be shown."""
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		randuri = []
		for functie, ecran, argumente, optiuni, ident in Notifications.notifications:
			if functie is None and ecran is MessageBox and not argumente and ident in O_SINGURA_DATA:
				randuri.append([ident, optiuni])
		if randuri:
			from Components import HdsCopieSetari as C
			C._scrie_atomic(_cale(), json.dumps({"ferestre": randuri}).encode("utf-8"), 0o600)
			_jurnal("pastrate pentru dupa repornire: %s" % ", ".join(r[0] for r in randuri))
	except Exception as e:
		_jurnal("mesajele de dupa repornire: %r" % (e,))


def reia():
	"""mytest.py, at session start: the messages kept by the restart; the same one queued again by its own rule replaces it."""
	try:
		cale = _cale()
		if not os.path.isfile(cale):
			return 0
		with open(cale, encoding="utf-8") as f:
			d = json.load(f)
		os.remove(cale)
		from Tools.Notifications import AddNotificationWithID
		from Screens.MessageBox import MessageBox
		for ident, optiuni in d["ferestre"]:
			AddNotificationWithID(ident, MessageBox, **optiuni)
		return len(d["ferestre"])
	except Exception as e:
		_jurnal("mesajele pastrate: %r" % (e,))
		return 0
