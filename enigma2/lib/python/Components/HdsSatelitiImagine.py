# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSatelitiImagine.py: satellites.xml shortened by a channel list brought from another panel or from PC (0.7.5, 15.11.2026,
# SXP; TNB proposal from TODO 15.11 02:45).
#
# WHAT HAPPENS: a foreign channel list comes with its satellites.xml, often with only a few satellites, and puts it over
# /etc/tuxbox/satellites.xml (or in /etc/enigma2/satellites.xml, read first by the kernel: lib/dvb/db.cpp, eDVBDB::readSatellites).
# Missing satellites disappear from NimManager.satList: the USALS motor no longer has them, Tuner settings no longer
# offer them, and their channels in lamedb remain gray (without satellite settings nothing tunes).
#
# WHAT IT DID UNTIL 0.7.6 (removed in 0.7.7, see DELETED SATELLITES DO NOT RETURN below): at each reading of the satellite
# list (NimManager.readTransponders: at startup and at
# /web/servicelistreload?mode=3), before the kernel reads it, positions that are actually used and missing from the file read
# by the kernel are put back from the image list: transponder positions from lamedb (channels) and positions saved to
# tuners in /etc/enigma2/settings (DiSEqC A-D and satellites with LNB from advanced mode; config.Nims does not exist yet at
# readTransponders, that's why the file is read). It is a MERGE: the user's satellites and transponders remain untouched (byte
# by byte, HdsEditorSateliti), only missing satellites are added, with their transponders from the image list; before
# that, a backup is made (HdsEditorSateliti.write). Without anything to add, nothing is written. Without a question (1f
# rule): nothing is lost and there is nothing to decide; satellites without channels and without a tuner are NOT added by
# themselves (the user might want a short list): for them there is the "Put back satellites from image" row in the channel editor
# (TV, Advanced) and the button on the /channel-editor web page (Advanced mode, Satellites).
#
# IMAGE LIST: tuxbox-common puts only /etc/tuxbox/satellites.xml (the rest are links), so a foreign list written there
# lost it. From 0.7.5 the recipe also puts a copy, COPIE_IMAGINE, which no channel list touches. Until the new package
# (and when the foreign list is in /etc/enigma2) the image list is /etc/tuxbox/satellites.xml, if it is not the
# file read by the kernel.
#
# NEW TRANSPONDERS (SXE, 15.11.2026, TODO THR 15.11 06:04): whoever has their own list (changed in editor or brought from
# another panel) did not receive transponders added to the image list by a new version (tuxbox-common): the kernel reads
# the user's list. At the same reading, after the satellites above, NEW transponders of the image list are added to the
# satellites the user has. NEW means: which the image list did not have at the previous merge. The identities of the image
# transponders from the last merge are in STATUS (next to the backups), with the image copy sign (size and time): as
# long as the image list does not change, at startup only the first row from STATUS is read (nothing read in full).
# A transponder deleted by the user does not return (the image list already had it), and one that the user has with a
# different rate or FEC remains theirs (duplicate rule in HdsEditorSateliti: same polarization, at most 2 MHz, same
# stream). The first time (without STATUS) all image transponders are new: old lists receive what they are missing once.
# Without a question (1f rule): they are only added, to the user's satellites, with a backup; the user's satellites
# and transponders remain. For those who want the entire image list, instead of theirs: "Back to image list" (channel
# editor on TV, Advanced, with question; /channel-editor web page, Satellites, is written at "Save satellites.xml"),
# with the backup of the user's list.
#
# DELETED SATELLITES DO NOT RETURN (0.7.7, 16.11.2026, SAT; 1588 lme forum, Eduard 06:32 request "Deleted, does not
# return automatically. Simpler, like in other images."): the merge at boot does NOT restore any satellite. It used to put
# back any position with channels in lamedb or saved to a tuner, so a satellite deleted in the editor, manually from
# satellites.xml or via a user-installed list, would return at every boot (at lme: 28, 2E and 19, 2E, the default GB country
# satellites forcibly written at first boot in diseqcA/diseqcB and remaining in settings after switching the tuner to advanced
# mode). Now the file read by the kernel is the truth, as in OE-Alliance (NimManager.readTransponders reads satellites.xml
# and that's it): what is missing remains missing until the user puts it back (the editor, "Restore satellites from
# image", image list). Remaining: the image list's new transponders for the satellites the user has (SXE, above) and the
# manual buttons. Tuner references to a satellite no longer in the list are removed (port DiSEqC "nothing connected",
# unused LNB): at boot in NimManager.hdsSatelitiSalvatiLipsa, upon deletion in the editor (TV, web) via scoate_de_la_tunere.
# Only the active tuner mode keys matter (referinte_tuner), not those remaining from another mode.
#
# USER DELETION DIFFERS FROM AN INSTALLED LIST (0.8.0, 24.11.2026, KGW9; kegnkiwi, GigaBlue Quad 4K Pro with motor,
# SatWorld 3925): after SAT, a channel list installed from a plugin (overwrites its satellites.xml on /etc/tuxbox/satellites.xml)
# would permanently remove the satellites the user was using: 28, 2E would disappear from the motor, and a DiSEqC tuner
# fixed on 28, 2E would switch to "nothing connected". Now, deletions made by the user in the editor (TV and web: all
# pass through scoate_de_la_tunere) are remembered in DELETED. At boot, before the kernel reads the list, only the USED
# positions that are missing and are not in DELETED are restored from the image list (the same merge, with backup): the
# active ports and LNBs of the tuners (referinte_tuner) and, when a tuner has a motor (USALS in simple mode, "all satellites"
# in advanced mode), the positions with channels in lamedb. What the user deleted remains deleted, as in 0.7.7; a satellite
# put back by the user automatically exits DELETED. The first time (DELETED missing: receiver brought from 0.7.7 - 0.7.9,
# where deletions were not remembered) DELETED receives the image positions now missing from the list, except for those
# from tuners: an old deletion does not return. Without asking (1f rule): nothing is lost and there is nothing to choose.
# Order of reads, the cheapest first: settings, lamedb only with motor, image list only when something is missing.
#
# SVG0412A: a present satellite, emptied by an external list, receives canonical transponders even with warm STATE.
# STATE continues to protect individual deletions on partial satellites. For deliberate emptying, the editor has no
# marker: we conservatively accept only the exact replay of deletions from the last backup. Fingerprints of
# empty elements thus recognized remain in STARE.goi, including after rotation of copies. They expire when the element
# changes or is no longer empty. External bytes identical to the editor's result cannot be distinguished from its
# intent. Neither the copy nor this XML are proof of reception or antenna position.
#
# Nothing here raises exceptions towards NimManager (it is called from NimManager.__init__, at enigma2 boot).
# Nothing from enigma2 on loading: the module is tested on PC.

import os
import re
import zlib
import tempfile

try:
	from Components import HdsEditorCanaleDate as D
except ImportError:  # on PC, in tests
	import HdsEditorCanaleDate as D

COPIE_IMAGINE = "/usr/share/hdsatelit/satellites-imagine.xml"
SATBASE_IMAGINE = "/usr/share/tuxbox/satbase.xml"
LAMEDB = "/etc/enigma2/lamedb"
LAMEDB5 = "/etc/enigma2/lamedb5"
SETARI = "/etc/enigma2/settings"
STARE_NUME = "sateliti-imagine-cunoscute.txt"   # in the backups folder (HdsEditorSateliti.dosar_copii)
_ANTET_STARE = "hds-sateliti-imagine 1"
ISTORIC_LISTA_PUBLICA = "/var/lib/hdsatelit/satbase/satellites.xml.unire.json"

_NIMS = re.compile(br"^config\.Nims\.(\d+)\.([A-Za-z0-9_.]+)=(.*?)\s*$")
# DiSEqC ports used by each type of simple mode (motor has no ports: it uses the whole list)
_PORTURI = {"single": "A", "toneburst_a_b": "AB", "diseqc_a_b": "AB", "diseqc_a_b_c_d": "ABCD"}
DISEQC_IMPLICIT = "diseqc_a_b"        # NimManager: nim.diseqcMode = ConfigSelection(..., "diseqc_a_b")
NIMIC_CONECTAT = "3601"
STERSE = "/etc/enigma2/hds-sateliti-sterse.txt"   # KGW9: positions deleted by the user in the editor (see header)
_ANTET_STERSE = "hds-sateliti-sterse 1"


def _jurnal(text):
	print("[HdsSatelitiImagine] %s" % text)


def _S():
	try:
		from Components import HdsEditorSateliti
	except ImportError:  # on PC
		import HdsEditorSateliti
	return HdsEditorSateliti


def _poz(valoare):
	try:
		p = int(valoare)
	except (TypeError, ValueError):
		return None
	if p < 0:
		p += 3600
	return p if 0 <= p < 3600 else None


def _poz_rand_s(param):
	"""Position from the parameters of a satellite transponder: "s f:sr:pol:fec:pos:..." (lamedb 4) or "s:f:sr:pol:fec:pos:..."
	(lamedb 5). None for cable, terrestrial, or a bad row."""
	param = param.strip()
	if len(param) < 3 or param[:1] != b"s" or param[1:2] not in (b" ", b":"):
		return None
	parti = param[2:].split(b":")
	return _poz(parti[4]) if len(parti) > 4 else None


def pozitii_lamedb(cale=None):
	"""Positions (0..3599) of satellite transponders from lamedb (format 3, 4, or 5). Only the transponders
	section is read, without services: at every boot, and on large lists, it must be fast."""
	rez = set()
	cai = (cale,) if cale else (LAMEDB, LAMEDB5)
	for c in cai:
		try:
			f = open(c, "rb")
		except (IOError, OSError):
			continue
		with f:
			antet = f.readline()
			if antet.startswith(b"eDVB services /5/"):
				for rand in f:
					if rand.startswith(b"t:") and b"," in rand:
						p = _poz_rand_s(rand.split(b",", 2)[1])
						if p is not None:
							rez.add(p)
			elif antet.startswith(b"eDVB services /"):
				if f.readline().strip() != b"transponders":
					continue
				for rand in f:
					r = rand.strip()
					if r == b"end":
						break
					p = _poz_rand_s(r)
					if p is not None:
						rez.add(p)
			else:
				continue
		return rez
	return rez


def porturi_diseqc(fel):
	"""Letters of ports DiSEqC used by the `fel` type of simple mode ("single" -> "A"; motor -> "")."""
	return _PORTURI.get(str(fel or DISEQC_IMPLICIT), "")


def _poz_tuner(valoare):
	"""Position of a value saved to the tuner (0..3599); 3601-3604 ("nothing connected", "all satellites") and bad values
	-> None."""
	try:
		p = int(str(valoare).strip())
	except (TypeError, ValueError):
		return None
	return p if 0 <= p < 3600 else None


def referinte_tuner(salvate, mod_implicit="nothing"):
	"""[(key, position)] of satellites actually used by a tuner, from its saved values (dict, as
	config.Nims[N].content.stored_values): in simple mode only ports DiSEqC of the chosen type (porturi_diseqc), in advanced
	mode satellites with chosen LNB (key "advanced.sat.<key from settings>"). The keys of the other mode (remain in
	settings from the first boot, when diseqcA/diseqcB are written forcibly, or from a mode change) do not count.
	`mod_implicit`: configMode when missing ("simple" at the first satellite tuner, "nothing" at the others)."""
	if not isinstance(salvate, dict):
		return []
	mod = str(salvate.get("configMode") or mod_implicit)
	rez = []
	if mod == "simple":
		for litera in porturi_diseqc(salvate.get("diseqcMode")):
			p = _poz_tuner(salvate.get("diseqc" + litera))
			if p is not None:
				rez.append(("diseqc" + litera, p))
				key = "diseqcNeighbor" + litera
				other = _poz_tuner(salvate.get(key))
				if other is not None and 0 < abs((other - p + 1800) % 3600 - 1800) <= 10:
					rez.append((key, other))
	elif mod == "advanced":
		avansat = salvate.get("advanced")
		sateliti = avansat.get("sat") if isinstance(avansat, dict) else None
		if isinstance(sateliti, dict):
			for cheie in sorted(sateliti, key=lambda k: str(k)):
				valori = sateliti[cheie]
				p = _poz_tuner(cheie)
				if p is None or not isinstance(valori, dict):
					continue
				if str(valori.get("lnb", "0")).strip() not in ("", "0"):
					rez.append(("advanced.sat.%s" % cheie, p))
	return rez


def setari_tunere(cale=SETARI):
	"""{N: saved values of tuner N, as nested dict (config.Nims.N.advanced.sat.282.lnb -> ["advanced"]["sat"]
	["282"]["lnb"])} from the settings file. Values remain text."""
	rez = {}
	try:
		f = open(cale, "rb")
	except (IOError, OSError):
		return rez
	with f:
		for rand in f:
			if not rand.startswith(b"config.Nims."):
				continue
			m = _NIMS.match(rand)
			if not m:
				continue
			try:
				n, cale_cheie, valoare = int(m.group(1)), m.group(2).decode("ascii"), m.group(3).decode("utf-8", "replace")
			except (ValueError, UnicodeDecodeError):
				continue
			d = rez.setdefault(n, {})
			parti = cale_cheie.split(".")
			for p in parti[:-1]:
				urm = d.get(p)
				if not isinstance(urm, dict):
					urm = d[p] = {}
				d = urm
			d[parti[-1]] = valoare
	return rez


def pozitii_setari(cale=SETARI):
	"""Positions used by tuners after settings (referinte_tuner: only active keys of each tuner's mode; configMode
	missing = "nothing", since the first satellite tuner always has it written). 3601 does not count."""
	rez = set()
	for _n, salvate in setari_tunere(cale).items():
		for _cheie, p in referinte_tuner(salvate):
			rez.add(p)
	return rez


def text_scoase(scoase):
	"""Short text for the user: [(slot, key, position)] -> "Tuner A: 28.2°E (DiSEqC B); Tuner B: 19.2°E (LNB)"."""
	parti = []
	for slot, cheie, p in scoase:
		unde = "DiSEqC %s" % cheie[-1] if cheie.startswith("diseqc") else "LNB"
		parti.append("%s %s: %s (%s)" % (_t("Tuner"), chr(65 + int(slot)) if 0 <= int(slot) < 26 else slot,
			D.text_pozitie(p), unde))
	return "; ".join(parti)


def _t(text):
	try:
		return _(text)  # noqa: F821  (builtins on receiver)
	except NameError:
		return text


def tuner_cu_motor(salvate, mod_implicit="nothing"):
	"""True when the tuner (saved values, as at referinte_tuner) uses a motor for the whole list: simple mode with
	"positioner" type (USALS or manual) or advanced mode with an LNB chosen for "all satellites" (3601-3604)."""
	if not isinstance(salvate, dict):
		return False
	mod = str(salvate.get("configMode") or mod_implicit)
	if mod == "simple":
		return str(salvate.get("diseqcMode") or "") == "positioner"
	if mod == "advanced":
		avansat = salvate.get("advanced")
		sateliti = avansat.get("sat") if isinstance(avansat, dict) else None
		if isinstance(sateliti, dict):
			for cheie in ("3601", "3602", "3603", "3604"):
				valori = sateliti.get(cheie)
				if isinstance(valori, dict) and str(valori.get("lnb", "0")).strip() not in ("", "0"):
					return True
	return False


def folosite_de_tunere(cale=SETARI):
	"""(positions from active ports and LNBs of tuners, True when a tuner has a motor) after settings."""
	refs, motor = set(), False
	for _n, salvate in setari_tunere(cale).items():
		for _cheie, p in referinte_tuner(salvate):
			refs.add(p)
		motor = motor or tuner_cu_motor(salvate)
	return refs, motor


def citeste_sterse(cale=None):
	"""Positions deleted by the user (DELETED) -> set; None when the file is missing or not ours (first boot with KGW9)."""
	try:
		f = open(cale or STERSE, "r")
	except (IOError, OSError):
		return None
	with f:
		if f.readline().strip() != _ANTET_STERSE:
			return None
		rez = set()
		for rand in f:
			p = _poz_tuner(rand)
			if p is not None:
				rez.add(p)
	return rez


def scrie_sterse(pozitii, cale=None):
	"""DELETED written safely (.new, fsync, rename), only if the folder exists (on PC /etc/enigma2 is not). Does not raise."""
	cale = cale or STERSE
	try:
		if not os.path.isdir(os.path.dirname(os.path.abspath(cale))):
			return False
		randuri = [_ANTET_STERSE + "\n"] + ["%d\n" % p for p in sorted(pozitii)]
		_S()._scrie_sigur(cale, "".join(randuri).encode("ascii"))
		return True
	except Exception as e:
		_jurnal("lista satelitilor stersi de om nu s-a scris (%s): %r" % (cale, e))
		return False


def noteaza_sterse(pozitii, cale=None):
	"""Positions deleted by the user in the editor added to DELETED (they do not return by themselves at boot). Does not raise."""
	try:
		noi = set(p for p in (_poz_tuner(x) for x in (pozitii or ())) if p is not None)
		if not noi:
			return
		vechi = citeste_sterse(cale) or set()
		if noi - vechi and scrie_sterse(vechi | noi, cale):
			_jurnal("sterse de om, tinute minte: %s" % ", ".join("%d" % p for p in sorted(noi - vechi)))
	except Exception as e:
		_jurnal("lista satelitilor stersi de om: %r" % (e,))


def scoate_de_la_tunere(pozitii, aplica=True, nimmgr=None, cfg=None, salveaza=None):
	"""On receiver, on enigma2 thread, after deletion in the editor (TV, web): given positions removed from satellite tuner
	configuration, on config.Nims objects (settings written directly would be lost at shutdown): the DiSEqC port of the chosen
	type pointing to them becomes "nothing connected" (3601), their LNB from advanced mode becomes unused ("0"); the rest of the
	tuner remains. With apply=False it only says what would be removed (prompt text). Does not raise.
	-> [(slot, key, position)]"""
	pozitii = set(p for p in (_poz_tuner(x) for x in (pozitii or ())) if p is not None)
	scoase = []
	if not pozitii:
		return scoase
	if aplica:
		noteaza_sterse(pozitii)       # KGW9: before tuners (on PC, without tuners, the function returns below)
	try:
		if nimmgr is None:
			from Components.NimManager import nimmanager as nimmgr
		if cfg is None:
			from Components.config import config as cfg
		sloturi = list(nimmgr.nim_slots)
	except Exception as e:
		_jurnal("tunerele nu se pot citi: %r" % (e,))
		return scoase
	schimbat = False
	for slot in sloturi:
		try:
			if not slot.isCompatible("DVB-S"):
				continue
			nim = cfg.Nims[slot.slot]
			mod = nim.configMode.value
			if mod == "simple":
				for litera in porturi_diseqc(nim.diseqcMode.value):
					el = getattr(nim, "diseqc" + litera)
					p = _poz_tuner(el.value)
					neighbor = getattr(el, "hdsNeighbor", None)
					other = _poz_tuner(neighbor.value) if neighbor is not None else None
					if other in pozitii:
						scoase.append((slot.slot, "diseqcNeighbor" + litera, other))
						if aplica:
							neighbor.value = NIMIC_CONECTAT
							neighbor.save()
							schimbat = True
					if p in pozitii:
						scoase.append((slot.slot, "diseqc" + litera, p))
						if aplica:
							# Keep the surviving satellite on its original port.
							el.value = str(other) if other is not None and other not in pozitii else NIMIC_CONECTAT
							el.save()
							if neighbor is not None:
								neighbor.save()
							schimbat = True
			elif mod == "advanced":
				for p in sorted(pozitii):
					if p not in nim.advanced.sat:
						continue
					lnb = nim.advanced.sat[p].lnb
					if lnb.value != "0":
						scoase.append((slot.slot, "advanced.sat.%d" % p, p))
						if aplica:
							lnb.value = "0"
							lnb.save()
							schimbat = True
		except Exception as e:
			_jurnal("tunerul %s: %r" % (getattr(slot, "slot", "?"), e))
	if schimbat:
		try:
			if salveaza is None:
				from Components.config import configfile
				salveaza = configfile.save
			salveaza()
		except Exception as e:
			_jurnal("setarile tunerelor nu s-au salvat: %r" % (e,))
		_jurnal("scoase de la tunere: %s" % ", ".join("%s/%s" % (s, c) for s, c, _p in scoase))
	return scoase


def sterge_din_lista(poz, cale=None):
	"""For TV and web interface without advanced mode: remove satellite at `poz` from the kernel-read file
	(backup first) and from tuner settings. Does not revert on boot (merging does not restore satellites).
	-> (satellite name, [(slot, key, position)] removed from tuners); Error (HdsEditorSateliti) on
	failure (tuners remain untouched)."""
	S = _S()
	sateliti = S.citeste(cale)
	s = sateliti.sterge_satelit(poz)
	S.scrie(sateliti, cale)
	p = s.poz
	_jurnal("%s: satelitul %s (%s) sters la cererea omului" % (sateliti.cale, p, s.name))
	return s.name, scoate_de_la_tunere([p])


def _acelasi(a, b):
	try:
		return os.path.samefile(a, b)
	except OSError:
		return os.path.realpath(a) == os.path.realpath(b)


def cale_imagine(activ=None, copie=None):
	"""Image satellite list: COPIE_IMAGINE, otherwise /etc/tuxbox/satellites.xml when the kernel reads another file
	(foreign list put in /etc/enigma2). None when there is none (foreign list wrote right over /etc/tuxbox, on an image
	without a copy)."""
	activ = activ or D.cale_sateliti()
	for c in ((copie,) if copie else (SATBASE_IMAGINE, COPIE_IMAGINE, D.SATELITI)):
		if c and os.access(c, os.R_OK) and not _acelasi(c, activ):
			return c
	return None


def _citeste_imagine(activ, copie):
	c = cale_imagine(activ, copie)
	if c is None:
		return None
	S = _S()
	try:
		return S.citeste(c)
	except S.Eroare as e:
		_jurnal("lista imaginii %s nu se poate citi: %s" % (c, e.mesaj() if hasattr(e, "mesaj") else e))
		return None


def adauga_din(sateliti, imagine, pozitii):
	"""Satellites from `pozitii` in list `imagine` put in `sateliti` (only those that are missing). -> positions put"""
	puse = []
	for p in sorted(pozitii, key=lambda x: x - 3600 if x > 1800 else x):
		if sateliti.gaseste(p) is not None:
			continue
		s = imagine.gaseste(p)
		if s is None:
			continue
		sateliti.adauga_satelit_din(s)
		puse.append(p)
	return puse


def cale_stare(cale=None):
	"""STATUS for the file read by the kernel (`cale`): in the folder of its backups."""
	return os.path.join(_S().dosar_copii(cale or D.cale_sateliti()), STARE_NUME)


def _semn(cale):
	"""Image copy size and time as text ("" if unavailable)."""
	try:
		st = os.stat(cale)
	except OSError:
		return ""
	return "%d %d" % (st.st_size, int(st.st_mtime))


def _citeste_stare(cale, intreaga=True):
	"""-> {"sign": text, "crc": int, "ids": set of identities (None if whole=False)}; None if missing
	or corrupt (all image transponders are then new)."""
	try:
		f = open(cale, "r")
	except (IOError, OSError):
		return None
	with f:
		cap = f.readline().split()
		if len(cap) != 6 or " ".join(cap[:2]) != _ANTET_STARE:
			return None
		try:
			rez = {"semn": "%s %s" % (int(cap[2]), int(cap[3])), "crc": int(cap[4], 16), "ids": None}
			if intreaga:
				ids = set()
				for rand in f:
					parti = rand.split()
					if len(parti) == 5:
						ids.add(tuple(int(x) for x in parti))
				if len(ids) != int(cap[5]):
					return None               # half-written: start over
				rez["ids"] = ids
		except ValueError:
			return None
	return rez


def _scrie_stare(cale, semn, crc, ids):
	"""Safe write (.new, fsync, rename) of STATUS. Does not raise (recovers on next boot)."""
	try:
		try:
			os.makedirs(os.path.dirname(cale))
		except OSError:
			pass
		randuri = ["%s %s %08x %d\n" % (_ANTET_STARE, semn or "0 0", crc & 0xFFFFFFFF, len(ids))]
		randuri.extend("%d %d %d %d %d\n" % i for i in sorted(ids))
		_S()._scrie_sigur(cale, "".join(randuri).encode("ascii"))
	except Exception as e:
		_jurnal("starea listei imaginii nu s-a scris (%s): %r" % (cale, e))


def identitati(sateliti):
	"""{(position 0..3599, polarization, frequency kHz, is_id, t2mi_plp_id)} of transponders from `sateliti`."""
	rez = set()
	for s in sateliti.lista:
		p = s.poz
		for tp in s.transpondere:
			i = tp._identitate()
			if i is not None:
				rez.add((p,) + i)
	return rez


def adauga_transpondere_noi(sateliti, imagine, cunoscute, goi=()):
	"""Transponders from `imagine` that are not in `cunoscute` (identities), put at the satellites that `sateliti`
	already has (only those missing after the duplicate rule). -> [(position, frequency kHz, polarization)] put"""
	puse = []
	for si in imagine.lista:
		p = si.poz
		if p is None or sateliti.gaseste(p) is None:
			continue
		for tp in si.transpondere:
			i = tp._identitate()
			if i is None or ((p,) + i in cunoscute and p not in goi):
				continue
			if sateliti.adauga_transponder_din(p, tp) is not None:
				puse.append((p, i[1], i[0]))
	return puse


def _pozitii_goale(cale):
	"""Read without object tree, with XML validation including on the hot SXE path."""
	from xml.parsers import expat
	parser = expat.ParserCreate()
	adancime, sat, goi = [0], [None, None, False], set()
	def inceput(tag, atr):
		adancime[0] += 1
		if tag == "sat" and adancime[0] == 2:
			sat[:] = [_poz(atr.get("position")), adancime[0], False]
		elif tag == "transponder" and sat[1] is not None and adancime[0] == sat[1] + 1:
			sat[2] = True
	def sfarsit(tag):
		if tag == "sat" and adancime[0] == sat[1]:
			if sat[0] is not None and not sat[2]:
				goi.add(sat[0])
			sat[:] = [None, None, False]
		adancime[0] -= 1
	def refuza_dtd(*args):
		raise ValueError("DTD in lista satelitilor")
	parser.StartElementHandler, parser.EndElementHandler = inceput, sfarsit
	parser.StartDoctypeDeclHandler = refuza_dtd
	with open(cale, "rb") as stream:
		parser.ParseFile(stream)
	return goi


def _goi_de_completat(cale, stare, goi):
	"""Conservative exception for clearing from editor, without intercepting its writes. A
	simple copy is insufficient: deletion via the real API must reproduce the empty element byte-by-byte. We
	only retain empty elements recognized this way; other independent changes do not cancel their preference.
	"""
	import hashlib
	import json
	S = _S()
	marker = stare + ".goi"
	try:
		with open(marker, "rb") as stream:
			saved = json.loads(stream.read(512 * 1024))
		vechi = saved.get("goi", {}) if saved.get("versiune") == 1 else {}
		if not isinstance(vechi, dict):
			vechi = {}
	except (OSError, ValueError, AttributeError):
		vechi = {}
	if not goi and not vechi:
		return set(), None
	sateliti = S.citeste(cale)
	# List may be rewritten between fast parsing and this read.
	goi = {s.poz for s in sateliti.lista if s.poz in goi and not s.transpondere}
	def semn(sat, lista):
		parti = []
		sat._text(parti, lista.codare)
		return hashlib.sha256("".join(parti).encode(lista.codare, lista._erori)).hexdigest()
	amprente = {str(p): semn(sateliti.gaseste(p), sateliti) for p in goi}
	pastrate = {p: amprente[p] for p in amprente if vechi.get(p) == amprente[p]}
	if goi - set(int(p) for p in pastrate):
		copii = S.lista_copii(S.dosar_copii(cale))
		if copii:
			try:
				inainte = S.citeste(copii[0][1])
				for p in goi:
					s = inainte.gaseste(p)
					if s is not None and s.transpondere:
						for cheie, _tp in list(s.chei()):
							inainte.sterge_transponder(p, cheie)
						if semn(s, inainte) == amprente[str(p)]:
							pastrate[str(p)] = amprente[str(p)]
			except (S.Eroare, OSError):
				pass
	if pastrate != vechi:
		# If proof cannot be kept, we do not risk canceling the preference on the next boot.
		S._scrie_sigur(marker, json.dumps({"versiune": 1, "goi": pastrate}, sort_keys=True).encode("ascii"))
	return goi - set(int(p) for p in pastrate), sateliti._original


def _fec1_cheie(position, values):
	"""Only the three old image rows; never infer a correction from frequency alone."""
	try:
		if int(position) % 3600 != 3550:
			return None
		expected = {"frequency": 12564000, "symbol_rate": 35300000, "polarization": 1,
			"system": 1, "modulation": 2, "pls_mode": 1, "pls_code": 131070}
		if any(int(values.get(k, -999)) != v for k, v in expected.items()):
			return None
		isi = int(values.get("is_id", -1))
		if isi in (1, 3, 5) and int(values.get("t2mi_plp_id", -1)) == -1:
			return str(isi)
	except (TypeError, ValueError):
		pass
	return None


def _fec1_lamedb(data, streams):
	"""Change just the FEC field, preserving every other byte of lamedb 3/4/5."""
	version = re.match(br"eDVB services /([345])/", data)
	if not version:
		return data
	v = int(version.group(1))
	pattern = (br"(?m)^(t:[^,\r\n]+,s:)([-0-9:]+)" if v == 5 else
		br"(?m)^([ \t]+s )([-0-9:]+)")
	def replace(match):
		parts = match.group(2).split(b":")
		offset = 0 if v == 3 else 1
		try:
			if len(parts) < 13 + offset or int(parts[3]) != 3:
				return match.group(0)
			values = dict(zip(("frequency", "symbol_rate", "polarization"), parts[:3]))
			for key, index in (("system", 6), ("modulation", 7), ("is_id", 10), ("pls_code", 11), ("pls_mode", 12)):
				values[key] = parts[index + offset]
			if len(parts) > 13 + offset:
				values["t2mi_plp_id"] = parts[13 + offset]
			if _fec1_cheie(parts[4], values) not in streams:
				return match.group(0)
		except (ValueError, IndexError):
			return match.group(0)
		parts[3] = b"2"
		return match.group(1) + b":".join(parts)
	if v in (3, 4):
		body, separator, tail = data.partition(b"\nend")
		return re.sub(pattern, replace, body) + separator + tail
	return re.sub(pattern, replace, data)


def migreaza_fec1(cale, copie, lamedb=None, stare=None):
	"""One-shot old image FEC migration, independent of the v1 identity-only merge state.
	Persist the old/new image FECs, including on receivers upgraded from .hds3.
	A later user change is never applied again. Backup or write failure leaves no marker.
	"""
	import json
	import stat
	S = _S()
	marker = (stare or cale_stare(cale)) + ".fec1"
	try:
		with open(marker, "r") as stream:
			saved = json.load(stream)
		if saved.get("version") == 1 and saved.get("image_fec") == 2 and saved.get("streams") == ["1", "3", "5"]:
			return False
	except (OSError, ValueError, AttributeError):
		pass
	image = S.citeste(copie)
	sat = image.gaseste(3550)
	streams = set()
	if sat is not None:
		for tp in sat.transpondere:
			key = _fec1_cheie(3550, dict(tp.atribute))
			if key is not None and tp.get("fec_inner") == "2":
				streams.add(key)
	if streams != set(("1", "3", "5")):
		return False  # The installed image must first contain the confirmed correction.
	user = S.citeste(cale)
	sat = user.gaseste(3550)
	changed = False
	if sat is not None:
		for tp in sat.transpondere:
			if _fec1_cheie(3550, dict(tp.atribute)) in streams and tp.get("fec_inner") == "3":
				tp._pune("fec_inner", "2")
				changed = True
	if changed:
		S.scrie(user, cale)
	db_changed = False
	db = lamedb or LAMEDB
	for path in (db, os.path.join(os.path.dirname(db), "lamedb5")):
		data = _citeste_octeti(path)
		if data is None:
			continue
		updated = _fec1_lamedb(data, streams)
		if updated == data:
			continue
		backup = path + ".hds-fec1.bak"
		if not os.path.exists(backup):
			S._scrie_sigur(backup, data, stat.S_IMODE(os.stat(path).st_mode))
		if _citeste_octeti(path) != data:
			raise IOError("channel database changed during FEC migration")
		S._scrie_sigur(path, updated, stat.S_IMODE(os.stat(path).st_mode))
		db_changed = True
	os.makedirs(os.path.dirname(marker), exist_ok=True)
	S._scrie_sigur(marker, json.dumps({"version": 1, "position": 3550, "frequency": 12564000,
		"symbol_rate": 35300000, "old_fec": 3, "image_fec": 2, "streams": sorted(streams)}).encode("ascii"))
	if changed or db_changed:
		_jurnal("FEC 5W: old image rows migrated once; XML/database backups preserved")
	return db_changed


def uneste_la_pornire(cale=None, copie=None, lamedb=None, setari=SETARI, stare=None, detalii=False, la_baza_schimbata=None):
	"""From NimManager.readTransponders, before eDVBDB.readSatellites: user satellites receive the new transponders of the
	image list (merge, a single write, with backup). From 0.8.0 (KGW9) the used satellites are put back from the image
	list (active ports/LNBs from `setari`; with a tuner on motor and positions with channels from `lamedb`) that are
	missing and not deleted by the user (DELETED); a satellite deleted by the user remains missing (see header). Never
	raises. -> positions of put satellites; with details=True (positions, transponders put: [(pos, kHz, pol)])"""
	try:
		puse, tp = _uneste(cale, copie, lamedb, setari, stare, la_baza_schimbata)
	except Exception as e:
		_jurnal("unirea cu lista imaginii nu a mers: %r" % (e,))
		puse, tp = [], []
	return (puse, tp) if detalii else puse


def _citeste_octeti(cale):
	try:
		with open(cale, "rb") as f:
			return f.read()
	except (IOError, OSError):
		return None


def _folosite_lipsa(are, cale_im, setari, lamedb):
	"""KGW9: used positions (tuners; with motor and channels from lamedb) that are missing from `are` and not deleted by the user.
	Keeps DELETED up to date: first time it makes it (see header), then removes from it what the user put back."""
	refs, motor = folosite_de_tunere(setari)
	folosite = set(refs)
	if motor:
		folosite |= pozitii_lamedb(lamedb)
	# DELETED is next to settings (on receiver /etc/enigma2; on PC, in tests, next to test settings)
	cale_st = STERSE if setari == SETARI else \
		os.path.join(os.path.dirname(os.path.abspath(setari)), os.path.basename(STERSE))
	sterse = citeste_sterse(cale_st)
	if sterse is None:
		# first boot with KGW9: what is missing now from the list (besides tuners) was deleted before, possibly by the user
		sterse = set(D.citeste_sateliti(cale_im)) - are - refs
		scrie_sterse(sterse, cale_st)
		if sterse:
			_jurnal("prima data: %d sateliti ai imaginii lipsa din lista, tinuti ca stersi" % len(sterse))
	else:
		inapoi = sterse & are
		if inapoi:
			sterse -= inapoi
			scrie_sterse(sterse, cale_st)
			_jurnal("pusi inapoi de om, scosi din cei stersi: %s" % ", ".join("%d" % p for p in sorted(inapoi)))
	return folosite - are - sterse


def _uneste(cale, copie, lamedb, setari, stare=None, la_baza_schimbata=None):
	cale = cale or D.cale_sateliti()
	pregateste_lista(cale, copie)
	if reface_lista_editor(cale, copie) and la_baza_schimbata is not None:
		la_baza_schimbata()
	if not os.access(cale, os.R_OK):
		return [], []                     # without file, kernel has no satellites anyway; not a case of a shortened list
	are = D.citeste_sateliti(cale)       # fast: only <sat> tags
	if not are:
		return [], []                     # empty or corrupt list is not the merge's business (kernel cannot read it)
	cale_im = cale_imagine(cale, copie)
	if cale_im is None:
		return [], []
	stare = stare or cale_stare(cale)
	goi, vazut_goi = _goi_de_completat(cale, stare, _pozitii_goale(cale))
	try:
		if migreaza_fec1(cale, cale_im, lamedb, stare) and la_baza_schimbata is not None:
			la_baza_schimbata()
	except Exception as error:
		_jurnal("FEC migration postponed: %s" % type(error).__name__)
	# KGW9 (0.8.0): used satellites that are missing and not deleted by the user are restored (see header)
	sat_lipsa = _folosite_lipsa(set(are), cale_im, setari, lamedb)
	if sat_lipsa:
		# only what the image list has (cheap read, <sat> tags): otherwise nothing to add and no full read
		sat_lipsa &= set(D.citeste_sateliti(cale_im))
	# new transponders: only when image copy has changed since previous merge (first row of STATUS)
	semn = _semn(cale_im)
	cap = _citeste_stare(stare, intreaga=False)
	tp_de_vazut = cap is None or not semn or cap["semn"] != semn
	if not sat_lipsa and not tp_de_vazut and not goi:
		return [], []
	vechi = None
	date_im = crc = None
	if tp_de_vazut:
		date_im = _citeste_octeti(cale_im)
		if date_im is None:
			return [], []
		crc = zlib.crc32(date_im) & 0xFFFFFFFF
		vechi = _citeste_stare(stare) if cap is not None else None
		if vechi is not None and vechi["crc"] == crc:
			_scrie_stare(stare, semn, crc, vechi["ids"])   # same content, different time (package re-applied)
			tp_de_vazut = False
			if not sat_lipsa and not goi:
				return [], []
	S = _S()
	if tp_de_vazut:
		try:
			imagine = S.Sateliti(date_im, cale_im)
		except S.Eroare as e:
			_jurnal("lista imaginii %s nu se poate citi: %s" % (cale_im, e.mesaj() if hasattr(e, "mesaj") else e))
			return [], []
	else:
		imagine = _citeste_imagine(cale, cale_im)
		if imagine is None:
			return [], []
	if not sat_lipsa and _citeste_octeti(cale) == date_im:
		# user list is the image list: nothing to add, only identities remembered
		_scrie_stare(stare, semn, crc, identitati(imagine))
		return [], []
	try:
		sateliti = S.citeste(cale)
	except S.Eroare:
		return [], []
	if S._bine_format(sateliti._original) is False or S._bine_format(imagine._original) is False:
		return [], []
	# Intent classification belongs exactly to the read snapshot, not another list installed/saved in the meantime.
	if vazut_goi != sateliti._original:
		goi = set()
	else:
		goi &= {s.poz for s in sateliti.lista if not s.transpondere}
	puse = adauga_din(sateliti, imagine, sat_lipsa) if sat_lipsa else []
	# Hot path repairs only empty satellites; partial list retains its deleted identities.
	cunoscute = ((vechi or {}).get("ids") or set()) if tp_de_vazut else identitati(imagine)
	if tp_de_vazut:
		# A subsequent package does not bring back public transponders deleted in the meantime.
		import json
		try:
			with open(ISTORIC_LISTA_PUBLICA, "rb") as stream:
				public_state = json.load(stream)
			if public_state.get("v") != 1:
				raise ValueError("istoric public")
			cunoscute |= set(tuple(int(v) for v in x) for x in public_state["ids"])
		except FileNotFoundError:
			pass
	tp = adauga_transpondere_noi(sateliti, imagine, cunoscute, goi) if tp_de_vazut or goi else []
	copia = None
	if puse or tp:
		copia = S.scrie(sateliti, cale)  # Error: STATUS remains old, retry on next boot
	if tp_de_vazut:
		_scrie_stare(stare, semn, crc, identitati(imagine))
	if puse:
		_jurnal("%s: pusi la loc din lista imaginii %d sateliti cu canale sau la tunere (%s); copia: %s" %
			(cale, len(puse), ", ".join("%d" % p for p in puse), copia))
	if tp:
		_jurnal("%s: %d transpondere noi din lista imaginii (%s); copia: %s" %
			(cale, len(tp), ", ".join("%d:%d:%d" % x for x in tp[:20]) + (" ..." if len(tp) > 20 else ""), copia))
	return puse, tp


def reface_lista_editor(cale, copie=None):
	"""List regenerated by editor without SatBase identity reverts from image copy."""
	date = _citeste_octeti(cale)
	if not date or b'<!--Created by E-Channelizer ' not in date[:4096] or b'SatBase' in date[:4096]:
		return False
	# Explicit deletions from the image editor remain the user's.
	if citeste_sterse():
		return False
	cale_im = cale_imagine(cale, copie)
	publica = _citeste_octeti(cale_im) if cale_im else None
	if not publica or b'SatBase' not in publica[:4096]:
		return False
	S = _S()
	if not S.Sateliti(date, cale).lista:
		return False
	nou = S.Sateliti(publica, cale)
	if not nou.lista:
		return False
	# Common writer verifies snapshot and keeps copy before replacement.
	nou._original = date
	S.scrie(nou, cale)
	_jurnal('lista satelitilor regenerata de editor a revenit din copia SatBase')
	return True


def pregateste_lista(cale=None, copie=None):
	"""First boot after the package stopped owning /etc: never replace an existing user list."""
	cale = cale or D.cale_sateliti()
	if os.path.lexists(cale):
		return False
	temporary = None
	try:
		surse = [copie or SATBASE_IMAGINE]
		if not os.path.exists(cale + ".hds-migrated"):
			# RCA2212A A3: the update that takes the list out of its package was cut before its postinst; the preinst kept the list of
			# the person here, and without this the receiver ran with the one of the image until the update was finished
			surse.insert(0, cale + ".hds-before-satbase")
		for source in surse:
			data = _citeste_octeti(source)
			try:
				if data and _S().Sateliti(data, source).lista:
					break
			except _S().Eroare:
				if source == surse[-1]:
					raise
		else:
			return False
		folder = os.path.dirname(os.path.abspath(cale))
		os.makedirs(folder, exist_ok=True)
		fd, temporary = tempfile.mkstemp(prefix=".hds-satbase-", dir=folder)
		with os.fdopen(fd, "wb") as stream:
			stream.write(data)
			stream.flush()
			os.fsync(stream.fileno())
		os.chmod(temporary, 0o644)
		# Atomic publication without replacing a list created meanwhile.
		os.link(temporary, cale)
		_jurnal("lista omului pusa la loc dupa o actualizare intrerupta" if source.endswith(".hds-before-satbase") else
			"lista SatBase initiala pregatita; listele existente raman ale utilizatorului")
		return True
	except FileExistsError:
		return False
	except Exception as error:
		_jurnal("lista initiala nu s-a putut pregati: %s" % type(error).__name__)
		return False
	finally:
		if temporary:
			try:
				os.unlink(temporary)
			except OSError:
				pass


def diferita_de_imagine(cale=None, copie=None, sateliti=None):
	"""True when the file read by the kernel (or `sateliti`, list kept by the web page) is not the same as the image
	list (row and "Back to image list" button); False also when it is not the image list. Fast: sizes first."""
	try:
		cale = cale or (sateliti.cale if sateliti is not None else None) or D.cale_sateliti()
		cale_im = cale_imagine(cale, copie)
		if cale_im is None:
			return False
		if sateliti is not None:
			date = sateliti._original if not sateliti.schimbari else sateliti.octeti()   # unchanged: no rebuild
			return date != _citeste_octeti(cale_im)
		if os.path.getsize(cale) != os.path.getsize(cale_im):
			return True
		return _citeste_octeti(cale) != _citeste_octeti(cale_im)
	except Exception as e:
		_jurnal("comparatia cu lista imaginii: %r" % (e,))
		return False


def lista_imaginii(cale=None, copie=None):
	"""Image list as unwritten object, no path (write() puts it in the file read by the kernel, with backup
	of user list; web page holds it until "Save satellites.xml"). -> Satellites; Error (HdsEditorSateliti)
	when image list is missing or unreadable"""
	S = _S()
	cale_im = cale_imagine(cale or D.cale_sateliti(), copie)
	date = _citeste_octeti(cale_im) if cale_im else None
	if date is None:
		raise S.Eroare(S._t("Lista sateliților imaginii nu se găsește pe receptor."))
	return S.Sateliti(date, None)


def inapoi_la_imagine(cale=None, copie=None):
	"""For TV editor: file read by kernel receives full image list (backup of user list first; satellites
	and transponders added by user are lost, remain in copy). -> copy path (None: it was already
	the image list); Error (HdsEditorSateliti) on failure"""
	cale = cale or D.cale_sateliti()
	sat = lista_imaginii(cale, copie)
	copia = _S().scrie(sat, cale)
	_jurnal("%s: inapoi la lista imaginii, la cerere; copia: %s" % (cale, copia))
	return copia


def lipsa_din_imagine(sateliti=None, copie=None):
	"""Positions of satellites from the image list that are missing from `sateliti` (implicitly the file read by the kernel),
	from west to east. Empty list when it is not the image list. Fast (only <sat> tags), so the editor shows the row only when
	it makes sense."""
	try:
		activ = (sateliti.cale if sateliti is not None else None) or D.cale_sateliti()
		cale_im = cale_imagine(activ, copie)
		if cale_im is None:
			return []
		if sateliti is None:
			are = set(D.citeste_sateliti(activ))
		else:
			are = set(s.poz for s in sateliti.lista)
		return sorted((p for p in D.citeste_sateliti(cale_im) if p not in are), key=lambda x: x - 3600 if x > 1800 else x)
	except Exception as e:
		_jurnal("lipsa din imagine: %r" % (e,))
		return []


def pune_la_loc_toti(sateliti, copie=None):
	"""All satellites of the image list that are missing put in `sateliti` (HdsEditorSateliti.Satellites object, unwritten).
	-> positions put"""
	imagine = _citeste_imagine(sateliti.cale or D.cale_sateliti(), copie)
	if imagine is None:
		return []
	return adauga_din(sateliti, imagine, [s.poz for s in imagine.lista])


def pune_la_loc_si_scrie(copie=None):
	"""For TV editor: all missing image satellites written to file read by kernel (backup first).
	-> number of satellites added; Error (HdsEditorSateliti) when write fails"""
	S = _S()
	sateliti = S.citeste()
	puse = pune_la_loc_toti(sateliti, copie)
	if puse:
		S.scrie(sateliti)
		_jurnal("pusi la loc din lista imaginii, la cerere: %d sateliti" % len(puse))
	return len(puse)


def uneste_lista_publica(imagine, istoric, cale=None, baza=None, sterse=None, publica=None, anulat=None):
	"""Downloaded public list: only novelties, no tuners, lamedb or migrations.
	Cumulative history also protects deletions when a TP disappears/reappears at
	source. An interrupted transaction resumes only over the exact same user list.
	"""
	import hashlib
	import json
	S = _S()
	cale = cale or D.cale_sateliti()
	user = S.citeste(cale)
	def sigiliu(date):
		return hashlib.sha256(date).hexdigest()
	def salveaza(stare):
		if anulat is not None and anulat():
			raise RuntimeError("actualizare oprita")
		os.makedirs(os.path.dirname(os.path.abspath(istoric)), exist_ok=True)
		S._scrie_sigur(istoric, json.dumps(stare, separators=(",", ":")).encode("ascii"))
	try:
		with open(istoric, "rb") as stream:
			state = json.load(stream)
		if state.get("v") != 1:
			raise ValueError("istoric")
		known = set(tuple(int(v) for v in x) for x in state["ids"])
		positions = set(int(p) for p in state["pozitii"])
	except FileNotFoundError:
		# First download: installed list and STATUS already know old deletions.
		initial = _citeste_imagine(cale, baza)
		if initial is None:
			raise ValueError("lista de referinta lipseste")
		known = identitati(initial)
		known |= (_citeste_stare(cale_stare(cale)) or {}).get("ids") or set()
		positions = set(s.poz for s in initial.lista)
		state = {"v": 1}
	# Corrupt history is not reset: otherwise it would bring back user deletions.
	current = sigiliu(user._original)
	st = os.stat(cale)
	file_sign = [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]
	public = sigiliu(imagine._original)
	pending = state.get("in_curs") or {}
	new_ids = identitati(imagine) - known
	new_positions = set(s.poz for s in imagine.lista) - positions
	if pending.get("inainte") == current and pending.get("inainte_semn") == file_sign:
		new_ids |= set(tuple(x) for x in pending["ids"]) & identitati(imagine)
		new_positions |= set(pending["pozitii"]) & set(s.poz for s in imagine.lista)
	deleted = citeste_sterse(sterse or STERSE) or set()
	new_positions -= deleted
	added = adauga_din(user, imagine, new_positions)
	# Existing API preserves user's duplicates/rate/FEC.
	tps = adauga_transpondere_noi(user, imagine, identitati(imagine) - new_ids)
	state.update(ids=[list(x) for x in sorted(known | identitati(imagine))],
		pozitii=sorted(positions | set(s.poz for s in imagine.lista)))
	state["in_curs"] = {"sursa": public, "inainte": current, "inainte_semn": file_sign,
		"ids": [list(x) for x in sorted(new_ids)], "pozitii": sorted(new_positions)}
	# Intent is written before the list: a deletion made after interruption remains.
	salveaza(state)
	if anulat is not None and anulat():
		raise RuntimeError("actualizare oprita")
	backup = (publica or S.scrie)(user, cale) if added or tps else None
	state.pop("in_curs", None)
	salveaza(state)
	return {"sateliti": len(added), "transpondere": len(tps), "copie": backup}
