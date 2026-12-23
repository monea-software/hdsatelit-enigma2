# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsControlParental: Parental control screen rules (Screens/ParentalControlSetup.py, Menu > Settings > System &
# Devices > Parental control) written once, for the web page /parental-control
# (HdsWebControl/parental_web.py): which rows are visible, when the screen asks for the PIN, how attempts are counted, when
# a PIN is missing, changing a PIN, and channel and bouquet lists. Settings are the same config.ParentalControl.* as
# on the TV (Components/ParentalControl.py creates them at boot), and lists belong to parentalControl.
#
# The rules, read from code:
# - rows (ParentalControlSetup.createSetup): Enable parental control; when enabled, Protect setup (and Change setup PIN
#   when enabled) and Protect services; with Protect services enabled: Parental control type, Change service PIN (in
#   simple mode; in complex mode the row does nothing), Remember service PIN, Remember service PIN cancel, Edit
#   services list, Edit bouquets list, Reload Black-/Whitelists;
# - the screen asks for the settings PIN on opening when Protect setup and Enable parental control are enabled (isProtected);
# - attempts (Screens/InputBox.py PinInput, with config.ParentalControl.retries.setuppin, like the screen): 3 attempts; after
#   the third wrong one, 15 minutes from the last attempt it cannot be entered; after that, 3 again; a correct PIN resets it
#   3. Each attempt remembers its time. PinInput has its own rule in the screen class, also used for channels; here
#   it is the same rule, with the same settings, so the TV and page count together;
# - a missing PIN has the value "aaaa" (ConfigPIN(default=-1)); on exit, the screen does not leave Protect setup or Protect
#   services enabled without a PIN (ParentalControlSetup.keyCancel): asks for PIN, and without it disables them;
# - changing a PIN (ParentalControlChangePin) requires the old PIN when one exists (pin != "aaaa"), with the
#   same settings attempts (also for channel PIN), then the new PIN twice, identically.
#
# The file imports nothing from enigma2 upon loading.

import re

INCERCARI = 3
ASTEPTARE_S = 15 * 60          # PinInput.waitTime = 15 minute
NESETAT = "aaaa"
MAX_LISTA = 20000

_PIN = re.compile(r"^[0-9]{4}$")

# settings that change from rows (in screen order); other rows are actions
SETARI = ("configured", "setuppinactive", "servicepinactive", "type", "storeservicepin", "storeservicepincancel")


def cp(config=None):
	if config is None:
		from Components.config import config
	return config.ParentalControl


def protejat(c):
	"""The screen asks for the settings PIN on opening (ParentalControlSetup.isProtected)."""
	return bool(c.setuppinactive.value and c.configured.value)


def pinSetat(el):
	return el.value != NESETAT


def pinBun(text):
	return bool(text) and bool(_PIN.match(text))


def randuri(c):
	"""Keys of the rows visible on the TV now, in their order (ParentalControlSetup.createSetup)."""
	r = ["configured"]
	if c.configured.value:
		r.append("setuppinactive")
		if c.setuppinactive.value:
			r.append("pin_setari")
		r.append("servicepinactive")
		if c.servicepinactive.value:
			r += ["type", "pin_canale", "storeservicepin", "storeservicepincancel", "lista_canale", "lista_buchete",
				"reincarca"]
	return r


# ------------------------------------------------------------------ attempts (as PinInput)
def stareIncercari(incercari, acum):
	"""(remaining attempts, seconds to wait). Like PinInput on opening: with 0 attempts and less than 15 minutes since
	the last, it waits; after that, 3 again (saved)."""
	if incercari.tries.value == 0:
		ramas = incercari.time.value + ASTEPTARE_S - acum
		if ramas > 0:
			return 0, int(ramas) + (1 if ramas % 1 else 0)
		incercari.tries.value = INCERCARI
		incercari.tries.save()
	return incercari.tries.value, 0


def verificaPin(incercari, text, pinuri, acum):
	"""A written PIN (4 digits) versus `pinuri` (values from config), as PinInput.go. -> (good, remaining, asteapta_s);
	good = None when no more attempts possible now (nothing counted)."""
	ramase, asteapta = stareIncercari(incercari, acum)
	if asteapta:
		return None, 0, asteapta
	incercari.time.value = int(acum)
	incercari.time.save()
	if pinBun(text) and int(text) in pinuri:
		incercari.tries.value = INCERCARI
		incercari.tries.save()
		return True, INCERCARI, 0
	incercari.tries.value = max(0, ramase - 1)
	incercari.tries.save()
	if incercari.tries.value == 0:
		return False, 0, ASTEPTARE_S
	return False, incercari.tries.value, 0


# ------------------------------------------------------------------ PIN-urile
def pinLipsa(c, cheie):
	"""True if row `cheie` (setuppinactive / servicepinactive) would remain on without PIN (keyCancel turns it off)."""
	if cheie == "setuppinactive":
		return not pinSetat(c.setuppin)
	if cheie == "servicepinactive":
		return not pinSetat(c.servicepin[0])
	return False


def elementPin(c, fel):
	"""type = "settings" (Change setup PIN) or "channels" (Change service PIN, servicepin[0])."""
	return c.setuppin if fel == "setari" else c.servicepin[0]


def puneNou(el, text):
	"""The new PIN (already verified), like ParentalControlChangePin.keyOK: value and save()."""
	el.value = int(text)
	el.save()


# ------------------------------------------------------------------ lists
def _lista(refstr, eServiceCenter=None, eServiceReference=None):
	if eServiceCenter is None:
		from enigma import eServiceCenter, eServiceReference
	lista = eServiceCenter.getInstance().list(eServiceReference(refstr))
	if lista is None:
		return []
	return [(str(x[0]), str(x[1])) for x in (lista.getContent("CN", True) or [])[:MAX_LISTA]]


def canale(eServiceCenter=None, eServiceReference=None, service_types_tv=None):
	"""TV channels as in ParentalControlEditor: [(ref, name)] in name order."""
	if service_types_tv is None:
		from Screens.ChannelSelection import service_types_tv
	return _lista("%s ORDER BY name" % service_types_tv, eServiceCenter, eServiceReference)


def buchete(eServiceCenter=None, eServiceReference=None, grupe=None):
	"""Bouquets from bouquets.tv, like ParentalControlBouquetEditor, then internet channel groups (grupeIptv)."""
	rez = _lista('1:134:1:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.tv" ORDER BY bouquet', eServiceCenter, eServiceReference)
	vazute = set(r for r, _n in rez)
	return rez + [g for g in (grupeIptv() if grupe is None else grupe) if g[0] not in vazute][:max(0, MAX_LISTA - len(rez))]


# 0.7.5 (IPI, idea 10 from research 90): IPTV groups (subbouquet.hdsiptv_*, linked in IPTV, not in bouquets.tv) can be locked with a PIN
# like any bouquet: ParentalControl.protectService on 'FROM BOUQUET "<group>"' puts every channel of the group in the list, and on
# every interface boot the group is read again (new channels from the provider list also enter). Without another setting: locking is the
# user's, from the bouquet editor (TV) or from /parental-control (web), with Parental control enabled.
REF_GRUPA = '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet'


def grupeIptv(I=None):
	"""[(reference, "IPTV · source · group")] for internet channel groups; [] without sources. Only names, no accounts."""
	try:
		if I is None:
			from Components import HdsIptvSurse as I
		surse = I.citesteSurse()
		rez = []
		for fisier, _sid, sursa, grupa in I.grupeLista(surse):
			if fisier.startswith(I.PREFIX_GRUPA):
				rez.append((REF_GRUPA % fisier, "IPTV · %s · %s" % (sursa, grupa) if len(surse) > 1 else "IPTV · %s" % grupa))
		return rez
	except Exception as e:
		print("[HdsControlParental] grupele IPTV: %s" % type(e).__name__)
		return []


SPECIAL = "#"


def litera(nume):
	"""Group on TV: first letter a..z, otherwise special characters."""
	k = (nume or " ").lower()[0]
	return k if "a" <= k <= "z" else SPECIAL


def protectie(pc, ref):
	"""(locked, type) like getProtectionType: type = "channel", "bouquet" or "" (where the sign comes from)."""
	blocat, imagine = pc.getProtectionType(ref)
	fel = ""
	if imagine:
		fel = "buchet" if imagine.endswith("BOUQUET") else "canal"
	return bool(blocat), fel


def comuta(pc, ref, blocat):
	"""Like OK in editor (ParentalControlList.toggleSelectedLock), but towards the requested state; lists are written to disk."""
	acum = protectie(pc, ref)[0]
	if blocat and not acum:
		pc.protectService(ref)
	elif not blocat and acum:
		pc.unProtectService(ref)
	pc.save()
	return protectie(pc, ref)
