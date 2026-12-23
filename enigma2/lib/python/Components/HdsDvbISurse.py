# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDvbISurse: DVB-I lists (sources) that do not respond, so the log does not fill up and the user does not wait in vain.
#
# DVJ (15.11.2026, tester logs 2090, 2093, 2102): a list from registries (e.g., a German one that no
# longer responds at all, not even from Germany) gave "timed out" after 15 s at every boot and every hourly
# reload, with one line in the log each time. Now:
#   - An address that does not respond, while other lists do (so the fault is its own, not the internet's), is put on
#     increasing pause: PAUZE_S after 1, 2, 3 ... consecutive failures, up to one day. The pause is kept on disk (PATH),
#     so a receiver boot does not try it before time. The reload requested by the user (DVB-I screen, web page)
#     tries them all;
#   - Log: one line at the first failure, then at most one per day while it still doesn't respond, and one line when it responds again;
#   - When NO tried list responds (receiver booted without internet, router not yet ready, something on the network
#     responding instead of servers: on a receiver all HTTPS addresses, even those outside DVB-I, failed in the same
#     minute with "handshake failure"), the sources are not to blame: their pauses do not increase, and the reload resumes
#     soon (REINCERCARI_RETEA_S), not in an hour; still only one line in the log.
# Without enigma2: PC tests load it directly (clock, log, and path are provided from outside).
from __future__ import absolute_import, print_function, unicode_literals

import json
import os
import time

CALE = "/etc/enigma2/hdsdvbi-surse.json"
PAUZE_S = (3600, 3 * 3600, 6 * 3600, 12 * 3600, 24 * 3600)   # After 1, 2, 3, 4, 5+ consecutive failures.
REINCERCARI_RETEA_S = (60, 120, 300, 600)   # When no list responds: subsequent reloads, then the interval.
JURNAL_S = 24 * 3600          # The same line about the same address at most once in that time.
CEAS_INAPOI_S = 300           # Clock set back more than that (boot with old clock): pause no longer holds.
MAX_ADRESE = 200
MAX_EROARE = 160


def _scurt(text):
	text = " ".join(("%s" % (text,)).split())
	return text[:MAX_EROARE]


def _durata(secunde):
	secunde = int(max(0, secunde))
	if secunde >= 3600:
		return "%d h" % (secunde // 3600)
	if secunde >= 60:
		return "%d min" % (secunde // 60)
	return "%d s" % secunde


class Surse(object):
	def __init__(self, cale=CALE, ceas=None, jurnal=None):
		self.cale = cale
		self.ceas = ceas or time.time
		self.jurnal = jurnal or (lambda text: print("[HdsDvbI] %s" % text))
		self.date = {}       # address -> {"caderi", "prima", "ultima", "urmatoarea", "error", "log"}
		self.retea = None    # {"de_la", "log", "step"} while no list responds (only in memory)
		self._citit = False

	# ---- disc
	def _incarca(self):
		if self._citit:
			return
		self._citit = True
		if not self.cale:
			return
		try:
			with open(self.cale, "rb") as f:
				d = json.loads(f.read().decode("utf-8"))
		except (IOError, OSError, ValueError):
			return
		if not isinstance(d, dict):
			return
		for adresa, v in d.items():
			if not isinstance(v, dict):
				continue
			try:
				self.date[str(adresa)] = {"caderi": int(v.get("caderi", 0)), "prima": float(v.get("prima", 0)),
					"ultima": float(v.get("ultima", 0)), "urmatoarea": float(v.get("urmatoarea", 0)),
					"eroare": _scurt(v.get("eroare", "")), "jurnal": float(v.get("jurnal", 0))}
			except (TypeError, ValueError):
				continue

	def _scrie(self):
		if not self.cale:
			return
		while len(self.date) > MAX_ADRESE:
			del self.date[min(self.date, key=lambda a: self.date[a]["ultima"])]
		nou = self.cale + ".nou"
		try:
			with open(nou, "wb") as f:
				f.write(json.dumps(self.date, ensure_ascii=True, sort_keys=True).encode("ascii"))
			os.replace(nou, self.cale)
		except (IOError, OSError) as e:
			print("[HdsDvbI] nu pot scrie %s: %s" % (self.cale, e))
			try:
				os.unlink(nou)
			except OSError:
				pass

	# ---- questions
	def inPauza(self, adresa, acum=None):
		"""Time until which the address is not retried (0 = retry now)."""
		self._incarca()
		v = self.date.get(adresa)
		if not v:
			return 0
		acum = self.ceas() if acum is None else acum
		if acum < v["ultima"] - CEAS_INAPOI_S:
			return 0   # Clock was set back: pause calculated with a different clock no longer holds.
		return v["urmatoarea"] if acum < v["urmatoarea"] else 0

	def deIncercat(self, adrese, forteaza=False, acum=None):
		"""(to try, skipped: {address: until}); with force (user-requested reload) all are tried."""
		if forteaza:
			return list(adrese), {}
		acum = self.ceas() if acum is None else acum
		incercat, sarite = [], {}
		for a in adrese:
			p = self.inPauza(a, acum)
			if p:
				sarite[a] = p
			else:
				incercat.append(a)
		return incercat, sarite

	def eroare(self, adresa):
		self._incarca()
		v = self.date.get(adresa)
		return v["eroare"] if v else ""

	def faraRaspuns(self, adresa):
		"""DVK (15.11.2026): for the DVB-I screen and web page, (since it doesn't respond, next attempt) or None if
		the address responds (or hasn't been tried); read-only."""
		self._incarca()
		v = self.date.get(adresa)
		if not v:
			return None
		return v["prima"], v["urmatoarea"]

	# ---- after a pass
	def noteaza(self, rezultate, acum=None):
		"""Results: [(address, ok, error)] for addresses tried now. -> seconds until the next reload
		when none responded (network, not sources), otherwise None (usual interval)."""
		self._incarca()
		acum = self.ceas() if acum is None else acum
		if not rezultate:
			return None
		from Components import HdsDiagnosticHttps
		HdsDiagnosticHttps.noteaza(rezultate)
		if not any(ok for _a, ok, _e in rezultate):
			return self._faraRetea(rezultate, acum)
		if self.retea is not None:
			self.jurnal("listele DVB-I raspund din nou (nu raspundea niciuna de %s)"
				% _durata(acum - self.retea["de_la"]))
			self.retea = None
		schimbat = False
		for adresa, ok, eroare in rezultate:
			v = self.date.get(adresa)
			if ok:
				if v is not None:
					self.jurnal("lista %s raspunde din nou (dupa %d incercari fara raspuns)" % (adresa, v["caderi"]))
					del self.date[adresa]
					schimbat = True
				continue
			eroare = _scurt(eroare or "fara raspuns")
			if v is None:
				v = self.date[adresa] = {"caderi": 0, "prima": acum, "ultima": acum, "urmatoarea": 0, "eroare": "",
					"jurnal": 0}
			v["caderi"] += 1
			v["ultima"] = acum
			v["eroare"] = eroare
			pauza = PAUZE_S[min(v["caderi"], len(PAUZE_S)) - 1]
			v["urmatoarea"] = acum + pauza
			if v["caderi"] == 1:
				self.jurnal("lista %s nu raspunde (%s); o incerc din nou peste %s" % (adresa, eroare, _durata(pauza)))
				v["jurnal"] = acum
			elif acum - v["jurnal"] >= JURNAL_S or acum < v["jurnal"]:
				self.jurnal("lista %s tot nu raspunde (%s; %d incercari de %s); urmatoarea peste %s"
					% (adresa, eroare, v["caderi"], _durata(acum - v["prima"]), _durata(pauza)))
				v["jurnal"] = acum
			schimbat = True
		if schimbat:
			self._scrie()
		return None

	def _faraRetea(self, rezultate, acum):
		r = self.retea
		if r is None:
			r = self.retea = {"de_la": acum, "jurnal": acum, "pas": 0}
			self.jurnal("nicio lista DVB-I nu raspunde (%d incercate; %s: %s); internetul receptorului nu pare "
				"pregatit, reincerc peste %s" % (len(rezultate), rezultate[0][0], _scurt(rezultate[0][2] or
				"fara raspuns"), _durata(REINCERCARI_RETEA_S[0])))
		else:
			r["pas"] += 1
			if acum - r["jurnal"] >= JURNAL_S or acum < r["jurnal"]:
				r["jurnal"] = acum
				self.jurnal("tot nu raspunde nicio lista DVB-I (de %s)" % _durata(acum - r["de_la"]))
		if r["pas"] < len(REINCERCARI_RETEA_S):
			return REINCERCARI_RETEA_S[r["pas"]]
		return None


_SURSE = {}


def surse(cale=None):
	"""Common plugin state for file `cale` (default PATH), read from disk on first use; the plugin provides
	the file next to its state, so tests that move it to a temporary folder move this one too."""
	cale = cale or CALE
	s = _SURSE.get(cale)
	if s is None:
		s = _SURSE[cale] = Surse(cale)
	return s
