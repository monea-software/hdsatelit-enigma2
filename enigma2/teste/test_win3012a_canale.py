# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""WIN3012A (30.12.2026): a computer with HD Satelit gets its channels: from a stick (Windows has no /proc/mounts), from a receiver in the home network, from the ready-made lists
without a tuner; the single question after the start. Without enigma2.   py -3.12 test_win3012a_canale.py [root of another image tree, to see it fail there]"""
import os
import sys
import tempfile
import threading
import time
import types

AICI = os.path.dirname(os.path.abspath(__file__))
IMG = sys.argv.pop(1) if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]) else os.path.join(AICI, "..")
sys.path[:0] = [os.path.join(IMG, "lib", "python"), AICI]
import builtins
builtins._ = lambda s: s
import receptor_fals_win3012a as F


def pc(da=True, windows=True):
	os.environ.pop("HDS_PROGRAM", None); os.environ.pop("HDS_PC", None)
	if da:
		os.environ["HDS_PC"], os.environ["HDS_PROGRAM"] = "1", "D:/program" if windows else "linux"


def pune_lista(dosar, fara=("settings", "satellites.xml", "timers.xml")):
	os.makedirs(dosar, exist_ok=True)
	for n, b in F.lista().items():
		if n not in fara:
			with open(os.path.join(dosar, n), "wb") as f:
				f.write(b)


def test_stick_in_windows():
	"""Drives as Windows gives them: a stick with a backup folder and an archive, a backup in Downloads; the inner disks are not searched."""
	from Components import HdsImportSurse as I, HdsWindowsInfo as W
	pc()
	with tempfile.TemporaryDirectory() as t:
		t = t.replace("\\", "/")
		pune_lista(t + "/stick/copie zgemma/etc/enigma2"); pune_lista(t + "/arh/etc/enigma2"); pune_lista(t + "/Downloads/lista mea"); pune_lista(t + "/Downloads/a/b/c/d")
		os.makedirs(t + "/stick/copie zgemma/usr")
		import tarfile
		with tarfile.open(t + "/stick/PLi-AutoBackup.tar.gz", "w:gz") as a:
			a.add(t + "/arh/etc", "etc")
		W.medii = lambda: [(t + "/stick", "stick", "STICK (E:)"), (t + "/Downloads", "dosar", "Downloads")]
		s = I.cauta_surse(dosar_etc=t + "/etc", dosar_calculator=t + "/nimic", memorie=False)
		assert [(x["mediu"], x["rel"]) for x in s if x["mediu"] == "stick"] and len(s) == 3, [(x["mediu"], x["rel"]) for x in s]
		dupa = {x["rel"]: x for x in s}
		assert set(dupa) == {"copie zgemma/etc/enigma2", "PLi-AutoBackup.tar.gz", "lista mea"}, sorted(dupa)
		assert all("\\" not in x["cale"] and x["canale"] and x["buchete"] == 1 for x in s)
		assert dupa["PLi-AutoBackup.tar.gz"]["mediu_nume"].count("STICK (E:)") == 1 and "Downloads" in dupa["lista mea"]["mediu_nume"]
		for x in s:
			dosar, motiv = I.pregateste(x, dest=t + "/lucru")
			assert motiv is None and I.lamedb_valid(os.path.join(dosar, "lamedb")), (x["rel"], motiv)


def test_unitatile_adevarate():
	"""On this computer: a call to Windows that fails nowhere, and no inner disk as a whole."""
	from importlib import reload
	from Components import HdsWindowsInfo as W
	W = reload(W)
	m = W.medii()
	assert all(k in ("stick", "disc", "dosar") and os.path.isdir(p) and "\\" not in p for p, k, _n in m), m
	assert any(k == "dosar" for _p, k, _n in m)
	assert not W._peUsb(os.environ.get("SystemDrive", "C:"))


def test_textele_nu_vorbesc_de_receptor():
	from Components import HdsImportSurse as I
	pc()
	assert "computer" in I.text_fara_surse() and "receptor" not in I.text_fara_surse().lower() and "Downloads" in I.text_fara_surse()
	assert "computer" in I.nume_mediu({"fel": "receptor"}) and "computer" in I.text_confirmare() and "receptor" not in I.text_se_cauta().lower()
	pc(windows=False); inWindows, I._inWindows = I._inWindows, lambda: False
	assert "computer" in I.text_fara_surse() and "Downloads" not in I.text_fara_surse()
	I._inWindows = inWindows; pc(False)
	assert I.text_fara_surse().startswith("Nu am găsit nicio copie a canalelor. Pune în receptor") and "receptor" in I.nume_mediu({"fel": "receptor"})


def test_listele_de_pe_internet_fara_tuner():
	sys.modules.setdefault("Screens.Screen", types.ModuleType("Screens.Screen")).Screen = object
	from Screens import HdsListeImplicite as L
	fara, cu = (lambda tip: False), (lambda tip: tip == "DVB-S")
	pc()
	assert [a["cheie"] for a in L.actiuni(fara)] == ["internet", "import"], L.actiuni(fara)
	assert [a["cheie"] for a in L.actiuni(cu)] == ["internet", "satelit", "import"]
	assert "receiver" in L.texte_actiune("import")[0]
	pc(False)      # a receiver with a cable tuner only: as before
	assert [a["cheie"] for a in L.actiuni(fara)] == ["import"] and [a["cheie"] for a in L.actiuni(cu)] == ["internet", "satelit", "import"]
	assert L.texte_actiune("import")[0] == "Importă canalele de pe un stick"


def test_lista_receptorului_din_retea():
	from Components import HdsImportSurse as I, HdsWindowsInfo as W
	pc(); W.medii = lambda: []
	r, p, g = F.Receptor(), F.Receptor(parola="root:proba"), F.Receptor(fisiere={"settings": b"x"})
	os.environ["HDS_RECEPTOARE_PROBA"] = ";".join("%s:%s" % (x.adresa, n) for x, n in ((r, "Zgemma H11.S"), (p, "Cu parola"), (g, "Fara lista")))
	try:
		with tempfile.TemporaryDirectory() as t:
			necitite = []
			s = I.cauta_surse(dosar_etc=t + "/etc", dosar_calculator=t + "/nimic", memorie=False, necitite=necitite)
			assert [(x["mediu"], x["rel"], x["buchete"], x["setari"]) for x in s] == [("retea", "Zgemma H11.S", 1, False)], s
			assert len(I.text_necitite(necitite)) == 1 and "Cu parola" in I.text_necitite(necitite)[0]
			assert "Zgemma H11.S" in I.descriere_sursa(s[0]) and "canale" in I.descriere_sursa(s[0])
			dosar, motiv = I.pregateste(s[0], dest=t + "/lucru")
			assert motiv is None and sorted(os.listdir(dosar)) == ["bouquets.radio", "bouquets.tv", "lamedb", F.BUCHET], (motiv, dosar and os.listdir(dosar))
			assert len(I.servicii_lamedb(os.path.join(dosar, "lamedb"))) == 5
			assert not [c for c in r.cereri if "settings" in c or "timers" in c], r.cereri      # nothing else is asked for
			r.opreste()
			dosar, motiv = I.pregateste(s[0], dest=t + "/lucru")
			assert dosar is None and motiv == "the receiver does not answer", motiv
	finally:
		os.environ.pop("HDS_RECEPTOARE_PROBA")
		for x in (p, g):
			x.opreste()


def test_parola_din_adresa():
	from Components import HdsCanaleRetea as C
	p = F.Receptor(parola="root:proba")
	ip, web, _f = p.adresa.split(":")
	r = {"nume": "X", "ip": ip, "web": int(web), "url": "", "cont": "", "primeste": True}
	try:
		C.sursa(r); raise SystemExit("fara parola nu avea voie")
	except C.Parola:
		pass
	assert C.sursa(dict(r, cont="root:proba"))["buchete"] == 1
	p.opreste()


def test_numai_fisierele_listei():
	from Components import HdsCanaleRetea as C
	assert all(C.de_adus(n) for n in ("lamedb", "lamedb5", "bouquets.tv", "userbouquet.Türksat 42E.tv"))
	assert not any(C.de_adus(n) for n in ("settings", "timers.xml", "userbouquet./../x", "userbouquet.a\\b.tv", "userbouquet.x.tv.del", ".lamedb"))


class Setari(object):
	"""config.usage as the module sees it: every setting exists, is kept between two starts and counts its saves."""
	def __init__(self, **valori):
		self.__dict__.update((k, types.SimpleNamespace(value=v, save=lambda: None)) for k, v in valori.items())
	def __getattr__(self, nume):
		el = types.SimpleNamespace(value="", save=lambda: None); setattr(self, nume, el)
		return el


def cu_setari(f, **valori):
	"""f(usage) with Components.config replaced by one that has only config.usage."""
	usage, vechi = Setari(**dict({"hds_cauta_tuner_retea": True}, **valori)), sys.modules.get("Components.config")
	sys.modules["Components.config"] = types.SimpleNamespace(config=types.SimpleNamespace(usage=usage))
	try:
		return f(usage)
	finally:
		sys.modules.pop("Components.config") if vechi is None else sys.modules.__setitem__("Components.config", vechi)


def receptoarele(n):
	return [{"receptor": {"nume": "Receiver %d (10.0.0.%d)" % (i, i), "ip": "10.0.0.%d" % i, "url": "http://10.0.0.%d:8001" % i, "primeste": True}} for i in range(1, n + 1)]


def oferta(surse, raspuns=None, rez=None, are=False):
	"""(the question, what it did): raspuns = the number of the receiver chosen, None for No."""
	from Components import HdsCanaleRetea as C
	j = []
	return C.Oferta(surse_=lambda: j.append("cauta") or surse, importa=lambda s, f: (j.append("import " + s["receptor"]["ip"]), f(rez))[0] is None, rezerva=lambda r: j.append("rezerva " + r["ip"]),
		intreaba=lambda *a: (j.append(("intreaba", a[1]) + tuple(a[2:-1])), a[-1](raspuns)), spune=lambda ses, text, er: j.append(("eroare: " if er else "gata: ") + text), are=lambda: are, pe_loc=True), j


def test_intrebarea_de_la_pornire():
	def proba(usage):
		s = receptoarele(1)
		o, j = oferta(s, 0, {"ok": True, "mesaje": ["bun"], "adaugate": ["Hotbird 13E", "Zgemma: Favourites (TV)"], "copie": "31.12.2026 04:04", "copie_canale": True}); assert o.porneste(None)
		assert j[1][1].startswith("Receiver 1 (10.0.0.1) is in your home network.") and j[1][2] == ["Receiver 1 (10.0.0.1)"] and j[2:4] == ["import 10.0.0.1", "rezerva 10.0.0.1"], j
		# told where the channels come from, what was added, and where the list from before is, as the import names it
		assert j[4].startswith("gata: The channels of Receiver 1") and "Added: Hotbird 13E, Zgemma: Favourites (TV)." in j[4] and "backup 31.12.2026 04:04" in j[4] and "“Import canale și setări”" in j[4], j[4]
		o, j = oferta(s, None); assert not o.porneste(None) and j == []            # answered once: not again, and the network is not searched either
		assert o.porneste(None, "10.0.0.1") and len(j) == 2, j                       # chosen by hand as fallback tuner: asked
		assert o.porneste(None, "10.0.0.7") and len(j) == 3 and not o.lucreaza, j   # another one, which gives no list
	cu_setari(proba)
	def nereusit(usage):
		o, j = oferta(receptoarele(1), 0, {"ok": False, "mesaje": ["Importul nu a pornit: x."]}); o.porneste(None); assert j[-1].startswith("eroare: ") and "rezerva" not in str(j), j
	cu_setari(nereusit)
	def are(usage):
		o, j = oferta(receptoarele(1), 0, are=True); assert not o.porneste(None) and j == []
	cu_setari(are)


def test_o_singura_intrebare():
	"""Three receivers in the house, five starts on the same day, always No: one question, with all of them, and one search (0.8.2.2 before the second reading: three questions, five searches)."""
	def proba(usage):
		toate, cautari = [], 0
		for _pornire in range(5):
			o, j = oferta(receptoarele(3)); o.porneste(None)
			toate += [x for x in j if x[0] == "intreaba"]; cautari += j.count("cauta")
		assert (len(toate), cautari) == (1, 1), (len(toate), cautari)
		assert toate[0][2] == ["Receiver %d (10.0.0.%d)" % (i, i) for i in (1, 2, 3)] and toate[0][1].startswith("Which receiver's channels"), toate
	cu_setari(proba)
	def al_doilea(usage):
		o, j = oferta(receptoarele(3), 1, {"ok": True, "mesaje": []}); o.porneste(None); assert "import 10.0.0.2" in j and "rezerva 10.0.0.2" in j, j
	cu_setari(al_doilea)


def test_nu_cauta_mereu():
	""""Don't ask again" said to the search for network tuners counts here too; a house without a receiver is searched on a few days, then no more."""
	def oprit(usage):
		o, j = oferta(receptoarele(1)); assert not o.porneste(None) and j == [], j
	cu_setari(oprit, hds_cauta_tuner_retea=False)
	def fara_receptor(usage):
		from Components import HdsCanaleRetea as C
		cautari = 0
		vechi = C.time.strftime
		try:
			for zi in range(1, 11):
				C.time = types.SimpleNamespace(strftime=lambda f, z=zi: "202701%02d" % z, time=time.time, sleep=time.sleep)
				for _pornire in range(2):
					o, j = oferta([]); o.porneste(None); cautari += len(j)
		finally:
			C.time = time
		assert cautari == 3, cautari
	cu_setari(fara_receptor)


NET = "#SERVICE 4097:0:1:0:0:0:0:0:0:0:http%3a//exemplu/post.m3u8:Postul meu\n"
RAND = '#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet\n'


def import_din_retea(t, ale_omului, ale_receptorului, lamedb=None):
	"""The whole import from a receiver with these extra files, over a person who has those; (result, the files after it)."""
	from Components import HdsImportSurse as I, HdsCanaleRetea as C, HdsWindowsInfo as W
	pc(); W.medii = lambda: []
	fis = F.lista(); fis.update((k, v.encode("utf-8")) for k, v in ale_receptorului.items())
	r = F.Receptor(fisiere=fis); os.environ["HDS_RECEPTOARE_PROBA"] = r.adresa + ":Zgemma (zgemmah11s.local)"
	e = t + "/etc"; os.makedirs(e)
	for n, b in ale_omului.items():
		open(e + "/" + n, "w", encoding="utf-8", newline="").write(b)
	if lamedb:
		open(e + "/lamedb", "wb").write(lamedb)
	try:
		s = C.surse(time.time() + 10)[0]
		rez = I.pregateste_si_importa(s, dict((k, k == "canale") for k, _c in I.ALEGERI), dest_tmp=t + "/tmp", dest=e, text_setari="")
	finally:
		os.environ.pop("HDS_RECEPTOARE_PROBA"); r.opreste()
	return rez, {n: open(e + "/" + n, encoding="utf-8", newline="").read() for n in os.listdir(e) if n.startswith(("bouquets.", "userbouquet."))}


def buchetele(text):
	return [x.split('"')[1] for x in text.splitlines() if x.startswith("#SERVICE")]


def test_favoritele_omului_raman():
	"""CIT3112C, probe/favorite.py: "Yes" put the list of the receiver over the Favourites of the person and over any bouquet with the same file name."""
	om = {"userbouquet.favourites.tv": "#NAME Favourites (TV)\n" + NET * 3, "userbouquet.aleMele.tv": "#NAME Ale mele\n" + NET, "userbouquet.iptv.tv": "#NAME IPTV al meu\r\n" + NET.replace("\n", "\r\n"),
		"userbouquet.nelegat.tv": "#NAME Nelegat\n" + NET, "userbouquet.gol.tv": "#NAME Gol\n", "userbouquet.la_fel.tv": "#NAME La fel\n" + NET, "bouquets.radio": "#NAME Bouquets (Radio)\n",
		"bouquets.tv": "#NAME Bouquets (TV)\n" + "".join(RAND % n for n in ("userbouquet.favourites.tv", "userbouquet.aleMele.tv", "userbouquet.iptv.tv", "userbouquet.gol.tv", "userbouquet.la_fel.tv"))}
	sat = "#SERVICE 1:0:19:D49:12C:13E:820000:0:0:0:\n"
	rec = {"userbouquet.favourites.tv": "#NAME Favourites (TV)\n" + sat, "userbouquet.iptv.tv": "#NAME IPTV receptor\n", "userbouquet.gol.tv": "#NAME Plin acum\n" + sat, "userbouquet.la_fel.tv": "#NAME La fel\n" + NET,
		"bouquets.tv": "#NAME Bouquets (TV)\n" + "".join(RAND % n for n in ("userbouquet.favourites.tv", "userbouquet.hotbird_13e.tv", "userbouquet.gol.tv", "userbouquet.la_fel.tv"))}
	with tempfile.TemporaryDirectory() as t:
		rez, f = import_din_retea(t, om, rec)
		assert rez["ok"], rez
		for n in ("userbouquet.favourites.tv", "userbouquet.aleMele.tv", "userbouquet.iptv.tv", "userbouquet.nelegat.tv", "userbouquet.la_fel.tv"):
			assert f.get(n) == om[n], (n, f.get(n))
		alta = [n for n in f if n.startswith("userbouquet.favourites_")]
		assert len(alta) == 1 and f[alta[0]] == "#NAME Zgemma: Favourites (TV)\n" + sat, alta
		assert f["userbouquet.gol.tv"] == rec["userbouquet.gol.tv"]                                    # an empty one of the person is not kept in place of a full one
		assert buchetele(f["bouquets.tv"]) == ["userbouquet.favourites.tv", "userbouquet.aleMele.tv", "userbouquet.iptv.tv", "userbouquet.nelegat.tv", alta[0], "userbouquet.hotbird_13e.tv",
			"userbouquet.gol.tv", "userbouquet.la_fel.tv"], f["bouquets.tv"]
		assert rez["adaugate"] == ["Zgemma: Favourites (TV)", "Hotbird 13E", "Plin acum"] and rez["copie"][:6] == time.strftime("%d.%m."), rez
		assert any(m.startswith("Added: Zgemma: Favourites (TV), Hotbird 13E, Plin acum.") for m in rez["mesaje"]), rez["mesaje"]


def test_fara_nimic_al_omului():
	"""A new installation: the list of the receiver as it is there, in its order."""
	gol = {"userbouquet.favourites.tv": "#NAME Favourites (TV)\n", "bouquets.tv": "#NAME Bouquets (TV)\n" + RAND % "userbouquet.favourites.tv"}
	rec = {"userbouquet.favourites.tv": "#NAME Favourites (TV)\n#SERVICE 1:0:19:D49:12C:13E:820000:0:0:0:\n", "bouquets.tv": "#NAME Bouquets (TV)\r\n" + (RAND % F.BUCHET + RAND % "userbouquet.favourites.tv").replace("\n", "\r\n")}
	with tempfile.TemporaryDirectory() as t:
		rez, f = import_din_retea(t, gol, rec)
		assert f["bouquets.tv"] == rec["bouquets.tv"] and f["userbouquet.favourites.tv"] == rec["userbouquet.favourites.tv"] and sorted(f) == ["bouquets.radio", "bouquets.tv", "userbouquet.favourites.tv", F.BUCHET], f


def test_a_doua_oara_nu_se_aduna():
	"""Chosen again from the menu, over the list brought before: the satellite bouquets are renewed, not doubled; the channels from the internet of the person still stay."""
	om = {"userbouquet.favourites.tv": "#NAME Favourites (TV)\n" + NET, "bouquets.tv": "#NAME Bouquets (TV)\n" + RAND % "userbouquet.favourites.tv"}
	rec = {"userbouquet.favourites.tv": "#NAME Favourites (TV)\n#SERVICE 1:0:19:D49:12C:13E:820000:0:0:0:\n", "bouquets.tv": "#NAME Bouquets (TV)\n" + RAND % "userbouquet.favourites.tv" + RAND % F.BUCHET}
	with tempfile.TemporaryDirectory() as t:
		_rez, f = import_din_retea(t + "/1", om, rec); intai = buchetele(f["bouquets.tv"])
		_rez, f2 = import_din_retea(t + "/2", f, rec, F.lista()["lamedb"])
		assert buchetele(f2["bouquets.tv"]) == intai and f2 == f and f2["userbouquet.favourites.tv"] == om["userbouquet.favourites.tv"], (intai, buchetele(f2["bouquets.tv"]))


def test_ce_s_a_inlocuit_se_spune():
	"""CIT3112C, 31.12: Favourites with a satellite channel put there by the person, the list of the receiver brought again: they are replaced, and the message said that they stayed."""
	sat, sat2 = "#SERVICE 1:0:19:D49:12C:13E:820000:0:0:0:\n", "#SERVICE 1:0:19:D4A:12C:13E:820000:0:0:0:\n"
	om = {"userbouquet.favourites.tv": "#NAME Favourites (TV)\n" + sat + NET, "userbouquet.la_mea.tv": "#NAME La mea\n" + sat2, "userbouquet.iptv.tv": "#NAME IPTV\n" + NET, F.BUCHET: F.lista()[F.BUCHET].decode("utf-8"),
		"bouquets.tv": "#NAME Bouquets (TV)\n" + "".join(RAND % n for n in ("userbouquet.favourites.tv", "userbouquet.la_mea.tv", "userbouquet.iptv.tv", F.BUCHET))}
	rec = {"userbouquet.favourites.tv": "#NAME Favourites (TV)\n" + sat2, "bouquets.tv": "#NAME Bouquets (TV)\n" + RAND % "userbouquet.favourites.tv" + RAND % F.BUCHET}
	with tempfile.TemporaryDirectory() as t:
		rez, f = import_din_retea(t, om, rec, F.lista()["lamedb"])
		assert f["userbouquet.favourites.tv"] == rec["userbouquet.favourites.tv"] and f["userbouquet.iptv.tv"] == om["userbouquet.iptv.tv"], f
		assert sorted(rez["inlocuite"]) == ["Favourites (TV)", "La mea"], rez["inlocuite"]        # not the bouquet that comes again as it was
		text = [m for m in rez["mesaje"] if "bouquets" in m and not m.startswith("Copia")]
		assert text and "stayed as they were" not in str(rez["mesaje"]) and "replaced these bouquets: Favourites (TV), La mea." in str(rez["mesaje"]), rez["mesaje"]
		assert rez["copie_canale"] is True


def test_copia_primei_porniri():
	"""CIT3112C, 31.12: after a new installation there is no satellite list yet: its copy cannot be chosen for channels, so the message does not send there."""
	with tempfile.TemporaryDirectory() as t:
		rez, _f = import_din_retea(t, {"userbouquet.favourites.tv": "#NAME Favourites (TV)\n", "bouquets.tv": "#NAME Bouquets (TV)\n" + RAND % "userbouquet.favourites.tv"}, {})
		assert rez["ok"] and rez["copie"] and rez["copie_canale"] is False, rez
	def proba(usage):
		for canale in (False, True):
			usage.hds_canale_retea.value = ""
			o, j = oferta(receptoarele(1), 0, {"ok": True, "mesaje": [], "adaugate": ["X"], "copie": "31.12.2026 04:04", "copie_canale": canale}); o.porneste(None, "10.0.0.1")
			assert ("backup 31.12.2026" in j[-1]) is canale, j
	cu_setari(proba)


def test_arhivele_numai_din_cloud():
	"""An archive that OneDrive only shows (attribute "offline", put here on a real file) is not opened, and it is said once for all of them."""
	import builtins as B
	import ctypes
	from Components import HdsImportSurse as I
	with tempfile.TemporaryDirectory() as t:
		t = t.replace("\\", "/"); pune_lista(t + "/a/etc/enigma2"); os.makedirs(t + "/Documents")
		import tarfile
		for n in ("copie.tar.gz", "unu.zip", "doi.zip", "trei.tar.gz", "patru.tgz"):
			with tarfile.open(t + "/Documents/" + n, "w:gz") as a:
				a.add(t + "/a/etc", "etc")
			if n != "copie.tar.gz":
				assert ctypes.windll.kernel32.SetFileAttributesW(t + "/Documents/" + n, 0x1000), n
		deschise, open_ = [], B.open
		B.open = lambda f, *a, **k: (deschise.append(str(f)), open_(f, *a, **k))[1]
		try:
			necitite = []; s = I.cauta_pe_mediu({"fel": "dosar", "punct": t + "/Documents", "eticheta": "Documents"}, time.time() + 20, necitite=necitite)
		finally:
			B.open = open_
		assert [x["rel"] for x in s] == ["copie.tar.gz"] and not [d for d in deschise if "copie" not in d and "Documents" in d], (s, deschise)
		r = I.text_necitite([("Documents", n, m) for n, m in necitite]); assert len(r) == 1 and r[0].startswith("Only in OneDrive") and ".zip" in r[0] and ", …" in r[0], r


def test_pornirea_nu_incarca_http():
	"""HdsCanaleRetea is loaded at every start of the interface, on receivers too: the network client only when a receiver is asked."""
	import subprocess
	cod = "import sys; sys.path.insert(0, sys.argv[1]); from Components import HdsCanaleRetea; print('http.client' in sys.modules)"
	r = subprocess.run([sys.executable, "-S", "-c", cod, os.path.join(IMG, "lib", "python")], capture_output=True, text=True)
	assert r.stdout.strip() == "False", r.stdout + r.stderr[-200:]


def test_numele_celor_care_probeaza():
	"""No name of a person in the files of this work, which are published."""
	import re
	for f in ("lib/python/Components/HdsCanaleRetea.py", "lib/python/Components/HdsImportSurse.py", "lib/python/Screens/HdsListeImplicite.py", "win/instalator/hdsatelit.iss"):
		text = open(os.path.join(IMG, f), encoding="utf-8").read()
		assert not re.search(r"\(\w+ \w+, (HD Satelit Windows )?0\.8|\(\w+ \w+, 30\.12\.2026\)", text), f


def test_are_canale():
	from Components import HdsCanaleRetea as C
	with tempfile.TemporaryDirectory() as t:
		assert not C.are_canale(t + "/lamedb")
		open(t + "/a", "w").write("eDVB services /4/\ntransponders\nend\nservices\nend\nHave a lot of bugs!\n"); assert not C.are_canale(t + "/a")
		pune_lista(t); assert C.are_canale(t + "/lamedb")


def test_versiunea_in_asistenta():
	from Components import HdsBetaTester as B, HdsPazaModel as P, HdsWindowsInfo as W
	P.versiuneAcum, W.metadata = (lambda r=None: ""), (lambda: {"version": "0.8.2.2"})
	assert B.versiuneImagine() == "0.8.2.2" and B.versiuneImagine("/alta") == ""
	P.versiuneAcum = lambda r=None: "0.8.2"
	assert B.versiuneImagine() == "0.8.2"


def test_canalul_prin_tunerul_de_rezerva():
	"""On a computer the player gets the stream of the other receiver as a network channel (4097); on a receiver it stays type 1. _fluxFaraPlaca is taken from Navigation.py itself."""
	import re
	class Ref(object):
		def __init__(self, text):
			self.text = text; self.type = int(text.split(":", 1)[0])
		def getPath(self): return self.text.split(":")[10].replace("%3a", ":")
		def toString(self): return self.text
	text = open(os.path.join(IMG, "Navigation.py"), encoding="utf-8").read()
	nav = types.ModuleType("Navigation"); nav.eServiceReference = Ref
	exec(re.search(r"^def _fluxFaraPlaca.*?(?=^\S)", text, re.S | re.M).group(0), nav.__dict__)
	enigma = types.ModuleType("enigma"); enigma.eServiceReference = Ref
	vechi = {n: sys.modules.get(n) for n in ("Navigation", "enigma")}
	sys.modules.update(Navigation=nav, enigma=enigma)
	try:
		from Components import HdsTunerRezerva as R
		redate = []
		n = types.SimpleNamespace(pnav=types.SimpleNamespace(playService=lambda ref: redate.append(ref.toString()) or 0))
		cheie = "1:0:19:D49:12C:13E:820000:0:0:0:"
		for da in (True, False):
			pc(da); assert R._reda(n, R.textRezerva(cheie, "http://192.168.1.9:8001", "Proba"))
		cale = "http%3a//192.168.1.9%3a8001/" + cheie.replace(":", "%3a")
		assert redate == ["4097:0:19:D49:12C:13E:820000:0:0:0:%s:Proba" % cale, "1:0:19:D49:12C:13E:820000:0:0:0:%s:Proba" % cale], redate
	finally:
		pc()
		for k, v in vechi.items():
			sys.modules.pop(k, None) if v is None else sys.modules.__setitem__(k, v)


def test_lansatorul_vine_cu_versiunea():
	"""The update from the menu brings the launcher too, although it runs at that time."""
	import subprocess
	sys.path.insert(0, os.path.join(IMG, "win", "python"))
	try:
		import HdsActualizareWindows as A
	finally:
		sys.path.pop(0)
	vechi = os.environ.get("HDS_PROGRAM")
	with tempfile.TemporaryDirectory() as t:
		os.environ["HDS_PROGRAM"] = t
		try:
			os.makedirs(t + "/versiuni/0.8.2.2/lansator"); open(t + "/versiuni/curent.txt", "w").write("0.8.2.2\n")
			__import__("shutil").copyfile(os.path.join(os.environ["SystemRoot"], "System32", "PING.EXE"), t + "/HDSatelit.exe")
			open(t + "/versiuni/0.8.2.2/lansator/HDSatelit.exe", "wb").write(b"nou")
			p = subprocess.Popen([t + "/HDSatelit.exe", "-n", "20", "127.0.0.1"], stdout=subprocess.DEVNULL, creationflags=0x08000000)
			try:
				time.sleep(0.5)
				assert A.lansatorul_nou() is True and open(t + "/HDSatelit.exe", "rb").read() == b"nou" and p.poll() is None
				assert A.lansatorul_nou() is False and os.path.exists(t + "/HDSatelit.exe.vechi")
			finally:
				p.kill(); p.wait()
			time.sleep(0.5)
			assert A.lansatorul_nou() is False and sorted(os.listdir(t)) == ["HDSatelit.exe", "versiuni"], os.listdir(t)
		finally:
			os.environ.pop("HDS_PROGRAM") if vechi is None else os.environ.__setitem__("HDS_PROGRAM", vechi)


def test_limbile_la_versiune_noua():
	"""The program is replaced by a newer one: the languages installed get its texts, a language deleted by the person stays deleted."""
	import hashlib
	from pathlib import Path
	from Components import HdsOpkgWindows as W
	def versiune(t, numar, git, text):
		"""The /usr of a version as unpacked by the installer: catalogs and the feed that lists them."""
		usr, randuri = Path(t) / "usr", []
		if usr.exists():
			__import__("shutil").rmtree(usr)
		for l in ("pl", "de"):
			c = usr / ("share/enigma2/po/%s/LC_MESSAGES/enigma2.mo" % l); c.parent.mkdir(parents=True); date = ("%s %s" % (l, text)).encode(); c.write_bytes(date)
			h = hashlib.sha256(date).hexdigest()
			randuri.append({"package": "enigma2-hdsatelit-po-" + l, "version": "%s+git%d.win.%s" % (numar, git, h[:16]), "architecture": "win-x64", "hds-catalog-sha256": h, "filename": l + ".ipk"})
		(usr / "share/hds-windows-feed").mkdir(parents=True); (usr / "share/hds-windows-feed/Packages").write_text(W.serialize(randuri) + "\n" * (git % 7), encoding="utf-8")
		(usr / ".hds-usr-versiune").write_text(numar)
	W.LINUX = False
	with tempfile.TemporaryDirectory() as t:
		c = lambda l: Path(t) / ("usr/share/enigma2/po/%s/LC_MESSAGES/enigma2.mo" % l)
		versiune(t, "0.8.2", 16176, "vechi"); W.restore(t); assert c("pl").read_bytes() == b"pl vechi"
		st = Path(t) / "var/lib/opkg/status"; st.write_text(W.serialize([p for p in W.records(st.read_text(encoding="utf-8")) if p["package"] != "enigma2-hdsatelit-po-de"]), encoding="utf-8")
		(Path(t) / "var/lib/opkg/info/enigma2-hdsatelit-po-de.payload").unlink()
		versiune(t, "0.8.2.2", 16190, "nou"); W.restore(t)
		assert c("pl").read_bytes() == b"pl nou", c("pl").read_bytes()
		assert not c("de").exists()
		assert [p["version"][:8] for p in W.records(st.read_text(encoding="utf-8")) if p["package"].endswith("-pl")] == ["0.8.2.2+"]
		versiune(t, "0.8.2", 16176, "vechi"); W.restore(t); assert c("pl").read_bytes() == b"pl nou"     # back to the version before: the newer texts stay


def test_firele_de_lucru_in_windows():
	"""The layer that gives Python on Windows the missing POSIX functions must not break the thread pools (until 0.8.2.1: ImportError in every one of them)."""
	import subprocess
	cod = "import HdsWindowsCompat\nimport random, tempfile, socketserver, asyncio, logging\nfrom concurrent.futures import ThreadPoolExecutor\nwith ThreadPoolExecutor(4) as p: print(sum(p.map(abs, (-1, -2, 3))))"
	r = subprocess.run([sys.executable, "-S", "-c", cod], capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=os.path.join(IMG, "win", "python")))
	assert r.stdout.strip() == "6", r.stderr[-200:]


if __name__ == "__main__":
	cazute = 0
	for nume, f in [(n, f) for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]:
		try:
			f(); print("BUN  ", nume)
		except BaseException as e:
			cazute += 1; print("CADE ", nume, "%s: %s" % (type(e).__name__, str(e)[:260]))
	print("%d cazute" % cazute); sys.exit(1 if cazute else 0)
