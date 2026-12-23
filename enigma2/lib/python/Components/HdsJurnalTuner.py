# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsJurnalTuner.py: Python part of the tuner log (/home/root/logs/hds-tuner.log, Components/HdsJurnal.py).
# configuration(nimmanager): called at the end of SecConfigure.update() (at boot and after every tuner settings
# save); writes one [configurare] line per tuner, only when changed since last time: type from
# /proc/bus/nim_sockets, supported types (combined tuners) and selected type, mode (simple, advanced, linked, equal
# to, not configured), DiSEqC and satellite positions (simple mode), LNBs and Unicable/JESS with UB (advanced
# mode), terrestrial antenna power. Technical data only. Any error here does not stop the configuration.

import _thread
import hashlib
import os
import re
import subprocess

from Components import HdsJurnal

_ultim = {}

# [driver] row, once at interface boot, on a thread (support 545684, Vu+ Duo 4K Lite: DVB driver in
# /home/root/platform, of vuplus-platform-util package, was replaced by hand between two boots, without any trace in
# our logs; TODO 16.11 04:25): version reported by driver in dmesg ("version: 20260911114347-u171"), DVB adapters
# registered and those in /sys/class/dvb, and on models with /home/root/platform the package that installs it, its
# version and files changed after installation (newer than package list) or put by someone else, with short md5.
DOSAR_PLATFORM = "home/root/platform"
DOSARE_OPKG = ("var/lib/opkg", "usr/lib/opkg")
_RE_VERSIUNE_DRIVER = re.compile(r"\bversion:\s*(\d{8,14}-[A-Za-z0-9_.+-]+)")
_RE_ADAPTOR = re.compile(r"DVB: registering new adapter \(([^)]*)\)")
_driverScris = [False]


def _cale(radacina, relativ):
	return os.path.join(radacina or "/", relativ)


def _unice(lista, maxim=4):
	rez = []
	for x in lista:
		x = x.strip()
		if x and x not in rez:
			rez.append(x)
	return rez[:maxim]


def _md5Scurt(cale):
	h = hashlib.md5()
	try:
		with open(cale, "rb") as f:
			for bucata in iter(lambda: f.read(1 << 20), b""):
				h.update(bucata)
	except (IOError, OSError):
		return "?"
	return h.hexdigest()[:8]


def _pachetPlatform(radacina):
	"""(package name, version, its files in DOSAR_PLATFORM, list time) or None."""
	prefix = "/" + DOSAR_PLATFORM + "/"
	for dosar in DOSARE_OPKG:
		info = os.path.join(_cale(radacina, dosar), "info")
		try:
			liste = sorted(n for n in os.listdir(info) if n.endswith(".list"))
		except OSError:
			continue
		for nume in liste:
			cale = os.path.join(info, nume)
			try:
				with open(cale, encoding="utf-8", errors="replace") as f:
					fisiere = set(l.split("\t", 1)[0].strip() for l in f if l.startswith(prefix))
				ora = os.stat(cale).st_mtime
			except (IOError, OSError):
				continue
			if not fisiere:
				continue
			pachet = nume[:-len(".list")]
			versiune = "?"
			try:
				with open(os.path.join(_cale(radacina, dosar), "status"), encoding="utf-8", errors="replace") as f:
					bloc = f.read().split("\n\n")
				for b in bloc:
					if ("Package: %s\n" % pachet) in (b + "\n"):
						m = re.search(r"^Version:\s*(\S+)", b, re.M)
						if m:
							versiune = m.group(1)
						break
			except (IOError, OSError):
				pass
			return pachet, versiune, fisiere, ora
	return None


def randDriver(dmesg, radacina="/"):
	"""[driver] row text (see DOSAR_PLATFORM); dmesg = command output, root = / on receiver."""
	parti = []
	versiuni = _unice(_RE_VERSIUNE_DRIVER.findall(dmesg or ""))
	if versiuni:
		text = "versiune " + ", ".join(versiuni)
		if len(versiuni) > 1:
			text += " (schimbata de la pornirea nucleului)"
		parti.append(text)
	adaptoare = _unice(_RE_ADAPTOR.findall(dmesg or ""))
	if adaptoare:
		parti.append("adaptoare " + ", ".join(adaptoare))
	try:
		dvb = sorted(set(n.split(".", 1)[0] for n in os.listdir(_cale(radacina, "sys/class/dvb"))))
	except OSError:
		dvb = []
	parti.append("/sys/class/dvb " + (" ".join(dvb) if dvb else "-"))
	platform = _cale(radacina, DOSAR_PLATFORM)
	if os.path.isdir(platform):
		pachet = _pachetPlatform(radacina)
		try:
			fisiere = sorted(n for n in os.listdir(platform) if os.path.isfile(os.path.join(platform, n)))
		except OSError:
			fisiere = []
		if pachet is None:
			parti.append("platform: niciun pachet nu are fisierele (%d fisiere)" % len(fisiere))
			straine, schimbate = fisiere, []
		else:
			nume, versiune, alePachetului, ora = pachet
			parti.append("platform: %s %s, %d fisiere" % (nume, versiune, len(fisiere)))
			straine = [n for n in fisiere if "/" + DOSAR_PLATFORM + "/" + n not in alePachetului]
			schimbate = []
			for n in fisiere:
				if n in straine:
					continue
				try:
					if os.stat(os.path.join(platform, n)).st_mtime > ora + 60:
						schimbate.append(n)
				except OSError:
					pass
		if schimbate:
			parti.append("schimbate dupa instalare: " + ", ".join("%s md5 %s" % (n, _md5Scurt(os.path.join(platform, n)))
				for n in schimbate[:6]))
		if straine:
			parti.append("in afara pachetului: " + ", ".join("%s md5 %s" % (n, _md5Scurt(os.path.join(platform, n)))
				for n in straine[:6]))
		kos = [n for n in fisiere if n.endswith(".ko") and n not in schimbate and n not in straine]
		if kos:
			parti.append("module " + ", ".join("%s md5 %s" % (n, _md5Scurt(os.path.join(platform, n))) for n in kos[:4]))
	return " | ".join(parti)


def _dmesg():
	try:
		r = subprocess.run(["dmesg"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
		return r.stdout.decode("utf-8", "replace")
	except Exception:
		return ""


def driverLaPornire():
	"""Only once at interface boot: [driver] row in hds-tuner.log, written from a thread (dmesg and md5s do not stay
	on interface thread). Any mistake here does not stop anything."""
	if _driverScris[0]:
		return
	_driverScris[0] = True

	def lucru():
		try:
			HdsJurnal.info("tuner", "driver", randDriver(_dmesg()))
		except Exception as e:
			HdsJurnal.avert("tuner", "driver", "driverul necitit: %s" % type(e).__name__)
	# without threading.Thread.start: it waits for the new thread to receive the Python lock (like HdsVarianteCanal.porneste)
	_thread.start_new_thread(lucru, ())


def _poz(orbital):
	try:
		o = int(orbital)
	except (TypeError, ValueError):
		return "?"
	if o > 1800:
		return "%.1fW" % ((3600 - o) / 10.0)
	return "%.1fE" % (o / 10.0)


def _val(obj, nume, implicit=None):
	try:
		return getattr(obj, nume).value
	except Exception:
		return implicit


def _satelit(slot, nim):
	mod = _val(nim, "configMode", "?")
	parti = ["mod %s" % mod]
	if mod in ("equal", "loopthrough", "satposdepends"):
		parti.append("legat de %s" % chr(65 + int(_val(nim, "connectedTo", 0) or 0)))
	elif mod == "simple":
		dm = _val(nim, "diseqcMode", "?")
		parti.append("diseqc %s" % dm)
		if dm == "positioner":
			parti.append("motor")
		else:
			poz = []
			for k in ("diseqcA", "diseqcB", "diseqcC", "diseqcD"):
				try:
					p = getattr(nim, k).orbital_position
				except Exception:
					continue
				if p not in (None, 3601, 3602, 3603):
					poz.append(_poz(p))
				if dm in ("single",) or (dm in ("toneburst_a_b", "diseqc_a_b") and k == "diseqcB"):
					break
			if poz:
				parti.append("sateliti " + ",".join(poz))
	elif mod == "advanced":
		lnb = []
		try:
			for i in sorted(nim.advanced.lnb.keys())[:8]:
				l = nim.advanced.lnb[i]
				lof = _val(l, "lof", "?")
				if lof == "unicable":
					fel = _val(l, "unicable", "?")
					ub = None
					for c in ("scrList", "unicableSCR", "scr"):
						ub = _val(l, c)
						if ub is not None:
							break
					lnb.append("%d:unicable(%s%s)" % (i, fel, (" UB%s" % ub) if ub is not None else ""))
				elif lof not in (None, "?"):
					lnb.append("%d:%s" % (i, lof))
		except Exception:
			pass
		sateliti = 0
		try:
			for s in nim.advanced.sat.keys():
				if int(_val(nim.advanced.sat[s], "lnb", 0) or 0) > 0:
					sateliti += 1
		except Exception:
			pass
		parti.append("lnb %s" % (" ".join(lnb) if lnb else "-"))
		parti.append("pozitii folosite %d" % sateliti)
	return parti


def randTuner(slot):
	"""[configurare] row text for a tuner (NIM from NimManager)."""
	nim = slot.config
	tipuri = []
	try:
		tipuri = sorted(set(slot.getMultiTypeList().values())) if slot.isMultiType() else []
	except Exception:
		tipuri = []
	parti = ["%s %s tip %s" % (chr(65 + slot.slot), '"%s"' % (slot.description or "?"), slot.type or "gol")]
	if tipuri:
		parti.append("poate %s ales %s" % ("/".join(tipuri), slot.getType() or "?"))
	if getattr(slot, "multistream", False):
		parti.append("multistream")
	try:
		if slot.isCompatible("DVB-S"):
			parti += _satelit(slot, nim)
		else:
			parti.append("mod %s" % _val(nim, "configMode", "?"))
			if slot.isCompatible("DVB-T"):
				parti.append("5V %s" % ("da" if _val(nim, "terrestrial_5V", False) else "nu"))
	except Exception as e:
		parti.append("(setarile necitite: %s)" % type(e).__name__)
	return " | ".join(parti)


def configurare(nimmanager):
	try:
		driverLaPornire()
	except Exception:
		pass
	try:
		for slot in nimmanager.nim_slots:
			if slot.type is None:
				continue
			text = randTuner(slot)
			if _ultim.get(slot.slot) == text:
				continue
			_ultim[slot.slot] = text
			HdsJurnal.info("tuner", "configurare", text)
	except Exception as e:
		HdsJurnal.avert("tuner", "configurare", "setarile tunerelor necitite: %s" % type(e).__name__)
