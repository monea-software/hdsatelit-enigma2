# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""The models of the speech recognised on the receiver (HdsVorbireLocala): one file for each language, brought when it is
first needed, only on a stick or hard disk, never in the internal memory. A download cut by the network goes on from where
it stopped; the file is used only when its SHA-256 is right.

The files are made with teste/prp2112a/impacheteaza_modele.py (tools repository), which also prints the table below."""
import hashlib
import os
import shutil
import tarfile
import threading
import time

# the only place with the address: the folder that holds the files of MODELE
ADRESA = "https://github.com/monea-software/hdsatelit-enigma2/releases/download/speech-models-1"
DOSAR = "hds-vorbire"			# on the stick or disk
REZERVA_OCTETI = 100 << 20		# stays free on it
INCERCARI = 8				# connections of one download, each goes on from the last byte
REINCERCARE_S = 600.0			# after a failure

# language -> (file, bytes, SHA-256)
MODELE = {
	"de": ("hds-vorbire-de-1.tar", 71546880, "3e356d8ea5a835273e33d0e3534011d97e39300da998025190dc4469b8e176df"),
	"en": ("hds-vorbire-en-1.tar", 72519680, "817ffe6f46a1f5f1239972504be16947257fcb1c240e6d0e7a618039d58fbeab"),
	"es": ("hds-vorbire-es-1.tar", 157020160, "cde5f79cd292ba08a5eb1d3550fb70829e8d4a49611015a5685df3b688f5572d"),
	"fr": ("hds-vorbire-fr-1.tar", 72519680, "c68b6f085203a178abab722fb5ab886d21e47c5fc0d48b2f91d45707d39e1913"),
	"it": ("hds-vorbire-it-1.tar", 157020160, "b0661d3762035f93750e310e53f62531be56a63a244188b8a0783b0786a9f655"),
	"nl": ("hds-vorbire-nl-1.tar", 157020160, "cf32bd0e4378a325ce6dc36ab85602a32f05c1b1dbcd23a508d7e11c47f65534"),
	"tr": ("hds-vorbire-tr-1.tar", 157020160, "c8183da4b3dd759a449c3d5f7dcb5978ae2f49f971b3a234371dee6bd656b9e2"),
}

_t0 = {"limba": "", "procent": 0, "motiv": "", "la": None}
_zavor = threading.Lock()


def _jurnal(text):
	print("[HdsVorbireModele] %s" % text)


def stare():
	return dict(_t0)


def discuri():
	"""the mounted sticks and disks, the usual place (/media/hdd) first; the internal memory never"""
	try:
		from Components.HdsSwap import discuriMontate
		puncte = [p.mountpoint for p in discuriMontate()]
	except Exception as e:
		_jurnal("disks: %s" % e.__class__.__name__)
		puncte = []
	rez, vazute = [], set()
	for p in sorted(puncte, key=lambda x: (x.rstrip("/") != "/media/hdd", x)):
		try:
			d = os.stat(p).st_dev
		except OSError:
			continue
		if d not in vazute and os.access(p, os.W_OK):
			vazute.add(d)
			rez.append(p)
	return rez


def dosar(limba, puncte=None):
	"""the folder with the model of this language, "" when it is on no disk"""
	for p in discuri() if puncte is None else puncte:
		d = os.path.join(p, DOSAR, limba)
		if os.path.isfile(os.path.join(d, "tokens.txt")):		# written last
			return d
	return ""


def _liber(punct):
	v = os.statvfs(punct)
	return v.f_bavail * v.f_frsize


def locul(limba, puncte=None):
	"""(folder for the models, "") or ("", "stick" no disk / "loc" no room on it)"""
	nevoie = 2 * MODELE[limba][1] + REZERVA_OCTETI		# the file and what comes out of it
	puncte = discuri() if puncte is None else puncte
	for p in puncte:
		try:
			if _liber(p) >= nevoie:
				return os.path.join(p, DOSAR), ""
		except OSError:
			continue
	return "", "loc" if puncte else "stick"


def cere(limba):
	"""Main loop: brings the model of this language, on a thread; "" while it comes, else why it cannot: "adresa", "stick",
	"loc", "retea" (tried again by itself after REINCERCARE_S)"""
	if limba not in MODELE or not ADRESA:
		return "adresa"
	if _t0["limba"]:
		return ""			# one at a time
	if _t0["la"] is not None and _t0["motiv"] == "retea" and time.monotonic() - _t0["la"] < REINCERCARE_S:
		return "retea"
	unde, motiv = locul(limba)
	_t0["motiv"] = motiv
	if motiv:
		return motiv
	_t0.update(limba=limba, procent=0)
	threading.Thread(target=_aduce, args=(limba, unde), name="HdsVorbireModele", daemon=True).start()
	return ""


def _aduce(limba, unde):
	motiv = ""
	try:
		aduce(limba, unde)
		_jurnal("the model for %s is on %s" % (limba, unde))
	except Exception as e:
		motiv = "retea"
		_jurnal("the model for %s did not come: %s %s" % (limba, e.__class__.__name__, str(e)[:120]))
	finally:
		_t0.update(limba="", motiv=motiv, la=time.monotonic())


def aduce(limba, unde, deschide=None):
	"""one model into `unde`; raises when it cannot be brought or is not the right one"""
	fisier, marime, sha = MODELE[limba]
	os.makedirs(unde, exist_ok=True)
	parte = os.path.join(unde, fisier + ".part")
	for i in range(INCERCARI):
		try:
			_descarca(ADRESA.rstrip("/") + "/" + fisier, parte, marime, deschide)
		except OSError as e:
			if i + 1 == INCERCARI:
				raise
			_jurnal("%s stopped (%s), goes on from %d%%" % (fisier, e.__class__.__name__, _t0["procent"]))
			time.sleep(min(30, 2 * (i + 1)))
			continue
		break
	h = hashlib.sha256()
	with open(parte, "rb") as f:
		for b in iter(lambda: f.read(1 << 20), b""):
			h.update(b)
	if h.hexdigest() != sha:
		os.remove(parte)
		raise ValueError("SHA-256")
	nou = os.path.join(unde, limba + ".nou")
	shutil.rmtree(nou, ignore_errors=True)
	os.makedirs(nou)
	with tarfile.open(parte) as t:
		for m in t:
			if m.isfile() and "/" not in m.name:
				with t.extractfile(m) as s, open(os.path.join(nou, m.name), "wb") as d:
					shutil.copyfileobj(s, d, 1 << 20)
	tinta = os.path.join(unde, limba)
	shutil.rmtree(tinta, ignore_errors=True)
	os.rename(nou, tinta)
	os.remove(parte)


def _descarca(adresa, parte, marime, deschide=None):
	from urllib.request import Request, urlopen
	are = os.path.getsize(parte) if os.path.exists(parte) else 0
	if are > marime:
		os.remove(parte)
		are = 0
	if are == marime:
		return
	cerere = Request(adresa, headers={"User-Agent": "HDSatelit", **({"Range": "bytes=%d-" % are} if are else {})})
	with (deschide or urlopen)(cerere, timeout=30) as r:
		if are and r.status != 206:
			are = 0				# the server sends it from the start
		with open(parte, "ab" if are else "wb") as f:
			for b in iter(lambda: r.read(1 << 16), b""):
				f.write(b)
				are += len(b)
				_t0["procent"] = 100 * are // marime
	if are < marime:
		raise OSError("cut at %d of %d" % (are, marime))


def mesaj(motiv):
	from Components.HdsVorbire import _t
	if _t0["limba"]:
		return _t("Se descarcă recunoașterea vorbirii pentru această limbă: %d%%. Până atunci ascultă serviciul de pe internet.") % _t0["procent"]
	return {"stick": _t("Pentru recunoașterea pe receptor pune un stick USB sau un hard: modelul limbii (70-150 MB) nu încape în memoria receptorului. "
			"Până atunci ascultă serviciul de pe internet."),
		"loc": _t("Pe stick sau pe hard nu mai este loc pentru modelul limbii. Eliberează 400 MB. Până atunci ascultă serviciul de pe internet."),
		"retea": _t("Modelul limbii nu s-a putut descărca. Reîncerc singur; până atunci ascultă serviciul de pe internet.")}.get(motiv, "")
