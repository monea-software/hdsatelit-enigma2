# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIstoricCanale.py: recently viewed channel list (channel list history, ChannelSelection.history, max HISTORYSIZE
# = 20 entries), from which user selects a channel directly, without pressing < multiple times (request from a
# tester on our forum, topic 795). Screen: Screens/HdsIstoricCanale.py (long press on <, or any key from Key Mapping
# with action channel_history); web page: HdsWebControl/canale_web.py (/api/channels-history).
#
# Clean part (without enigma2, tested on PC): entries() turns history into list rows, newest first, each channel only once
# (the newest occurrence); choose() moves the chosen channel to the end of the history, like a new zap: < then leads to the
# previously watched channel, and newer channels remain in the list (with history_pos moved back, the first new zap would
# have deleted them from history, like with < >
# step-by-step keys). enigma2 part: channel name and current program (rows()), zap (start()).

MAX_RANDURI = 20


def _text(ref):
	return ref.toString()


def _cheie(cale, cheie_ref=_text):
	try:
		return cheie_ref(cale[-1])
	except Exception:
		return None


def _serviciu(cheie):
	"""DVB: same identity as in lamedb, regardless of video type and bouquet name. Do not
	unify by name and do not change stream address or letters."""
	if isinstance(cheie, str) and cheie.startswith("1:"):
		c = cheie.split(":", 11)
		if len(c) < 10 or (len(c) > 10 and c[10]):
			return cheie
		try:
			if not (int(c[1]) & 7) and int(c[3], 16):
				return tuple(int(x, 16) for x in c[3:7])
		except ValueError:
			pass
	return cheie


def intrari(istoric, pozitie, cheie_ref=_text, curent_intai=False):
	"""History in reverse order. For display, reserve the first line of current
	path without changing the order used by back and forward keys."""
	acum = _cheie(istoric[pozitie], cheie_ref) if 0 <= pozitie < len(istoric) else None
	curent = _serviciu(acum)
	ordine = range(len(istoric) - 1, -1, -1)
	if curent_intai and acum:
		ordine = [pozitie, *ordine]
	vazute = set()
	rez = []
	for i in ordine:
		cheie = _cheie(istoric[i], cheie_ref)
		serviciu = _serviciu(cheie)
		if not cheie or serviciu in vazute:
			continue
		vazute.add(serviciu)
		rez.append({"index": i, "cheie": cheie, "acum": serviciu == curent})
		if len(rez) >= MAX_RANDURI:
			break
	return rez


def rand_initial(randuri):
	"""Row where the cursor rests on opening: the first one that is not the current channel (the previous channel)."""
	for i, r in enumerate(randuri):
		if not r["acum"]:
			return i
	return 0


def alege(istoric, index, cheie_ref=_text):
	"""Moves the `index` path to the end of the history (and removes other occurrences of the same
	channel). -> new position (last), or -1 when index is invalid. List changes in place."""
	if not 0 <= index < len(istoric):
		return -1
	ales = istoric[index]
	cheie = _serviciu(_cheie(ales, cheie_ref))
	istoric[:] = [c for c in istoric if c is not ales and (cheie is None or _serviciu(_cheie(c, cheie_ref)) != cheie)]
	istoric.append(ales)
	return len(istoric) - 1


def gaseste(istoric, cheie, cheie_ref=_text):
	"""Index of the newest occurrence of channel `cheie` in history, or -1 (for web)."""
	for i in range(len(istoric) - 1, -1, -1):
		if _cheie(istoric[i], cheie_ref) == cheie:
			return i
	return -1


# ---------------------------------------------------------------- enigma2 part

def _lista(sesiune_sau_infobar):
	"""Channel list (ChannelSelection) of the bar."""
	lista = getattr(sesiune_sau_infobar, "servicelist", None)
	if lista is None:
		try:
			from Screens.InfoBar import InfoBar
			lista = InfoBar.instance and InfoBar.instance.servicelist
		except Exception:
			lista = None
	return lista


def _emisiune(ref):
	try:
		from enigma import eEPGCache
		ev = eEPGCache.getInstance().lookupEventTime(ref, -1)
		return (ev and ev.getEventName() or "").strip()
	except Exception:
		return ""


def _nume(ref):
	try:
		from enigma import eServiceCenter
		info = eServiceCenter.getInstance().info(ref)
		nume = info and info.getName(ref) or ""
	except Exception:
		nume = ""
	nume = nume.replace(u"\x86", u"").replace(u"\x87", u"")   # highlighting marks from DVB name
	return nume.strip() or ref.toString()


def _pozitie(lista, istoric):
	"""At startup or after an external zap history_pos may indicate a different channel."""
	pos = getattr(lista, "history_pos", -1)
	nav = getattr(getattr(lista, "session", None), "nav", None)
	if nav is None:
		return pos
	for metoda in ("getCurrentlyPlayingServiceOrGroup", "getCurrentlyPlayingServiceReference"):
		try:
			cheie = getattr(nav, metoda)().toString()
		except Exception:
			continue
		if not cheie:
			continue
		if 0 <= pos < len(istoric) and _cheie(istoric[pos]) == cheie:
			return pos
		i = gaseste(istoric, cheie)
		if i >= 0:
			return i
		serviciu = _serviciu(cheie)
		for i in range(len(istoric) - 1, -1, -1):
			if _serviciu(_cheie(istoric[i])) == serviciu:
				return i
		pos = -1
	return pos


def sigle_pornite():
	from Components.HdsListaSetari import sigleContext
	return sigleContext("lista")


def randuri(infobar=None):
	"""Rows for screen and web: intrari() plus channel name and current program."""
	lista = _lista(infobar)
	istoric = getattr(lista, "history", None) or []
	rez = intrari(istoric, _pozitie(lista, istoric), curent_intai=True)
	for r in rez:
		ref = istoric[r["index"]][-1]
		r["nume"] = _nume(ref)
		r["emisiune"] = _emisiune(ref)
	return rez


def porneste(cheie, infobar=None):
	"""Zap on channel `cheie` from history, like a new zap (choose(), then setHistoryPath). -> True if it started."""
	lista = _lista(infobar)
	istoric = getattr(lista, "history", None)
	if not istoric:
		return False
	i = gaseste(istoric, cheie)
	if i < 0:
		return False
	pos = _pozitie(lista, istoric)
	if 0 <= pos < len(istoric):
		curent = _cheie(istoric[pos])
		if _serviciu(curent) == _serviciu(cheie):
			return True
		# After a switch-back via <, the parasitic channel must remain right before the selected one.
		if curent and pos != len(istoric) - 1:
			alege(istoric, pos)
			i = gaseste(istoric, cheie)
	lista.history_pos = alege(istoric, i)
	lista.setHistoryPath()
	return True
