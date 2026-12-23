# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Bounded video PTS observation, called only by the interface timer."""

import json
import time


def stareIesire():
	"""Read only output flags on the assistance worker. None means unreported."""
	from Components import HdsHdmiDate as hdmi
	valori = dict(connected=None, enabled=None, muted=None)
	for nod in (hdmi.HDMI0, "proc/hisi/msp/hdmi0"):
		text = hdmi.citeste_text("/" + nod)
		if text:
			h = hdmi.Perechi(text)
			for nume, cheie in (("connected", "HotPlug"), ("enabled", "PhyOutputEnable"), ("muted", "AvMute")):
				valori[nume] = hdmi._da(h.val(cheie, "HWStatus"))
			return valori
	hpd = hdmi.citeste_text("/" + hdmi.AMHDMI + "/hpd_state")
	valori["connected"] = hdmi._da(hpd)
	return valori


def diagnosticReleu(canal, inceput, sfarsit):
	"""Keep the module reply and the end-of-sample HDMI state independent."""
	rez = dict(module={"result": "unknown"}, display=dict(connected=None, enabled=None, muted=None))
	try:
		rez["display"] = stareIesire()
	except Exception:
		pass
	if inceput is not None:
		try:
			from Components.HdsStreamRelay import rezultatReleu
			rez["module"] = rezultatReleu(canal, inceput, sfarsit)
		except Exception:
			pass
	return rez


class Proba:
	def __init__(self, citeste, gata, timer, valida=lambda: True, secunde=5, dupa=0, ceas=time.monotonic):
		self.citeste, self.gata, self.valida, self.ceas = citeste, gata, valida, ceas
		self.cronologie = None
		self.inceput = ceas() + min(10, max(0, int(dupa)))
		self.sfarsit = self.inceput + min(10, max(1, int(secunde)))
		self.timer = timer()
		self.timer.callback.append(self.pas)
		self.terminat = False
		self.acces = None
		self.raspunsuri = []
		self.urmator_ecm = self.inceput
		self.inceput_pauze = []
		self.ultim_t = self.ultim_pts = self.schimbat = None
		self.citiri = self.lipsa = self.miscari = 0
		self.repeated = False
		self.last_valid_pts = None
		self.pauze = []
		self.goluri_ui = []
		self.perechi = 0
		self.motive = {}
		self.timer.start(40, False)

	def _pauza(self, acum):
		if self.schimbat is not None and acum - self.schimbat > .150:
			self.inceput_pauze.append(round((self.schimbat - self.inceput) * 1000))
			self.pauze.append(round((acum - self.schimbat) * 1000))
		self.schimbat = None

	def _ecm(self, acum):
		"""Sample the latest cached log result, never a count of all replies."""
		if not self.acces or (acum < self.urmator_ecm and acum < self.sfarsit):
			return
		self.urmator_ecm = acum + .4
		try:
			debut = self.ceas()
			date = self.acces()
			fin = self.ceas()
			if date is None:
				# The player can switch to a relay while navigation still reports DVB.
				self.acces = None
				return
			varsta = date.get('ecm_varsta_ms')
			rezultat, durata = date.get('ecm'), date.get('ms')
			if (rezultat not in ('found', 'timeout', 'notfound') or type(durata) is not int
					or not 0 <= durata <= 3600000 or type(varsta) is not int or varsta < 0):
				return
			vazut = round((fin - self.inceput) * 1000)
			moment = vazut - varsta
			# Both cached ages are truncated. Skip slow reads and uncertain boundaries.
			if fin - debut > .001 or moment <= 3 or moment > round((self.sfarsit - self.inceput) * 1000):
				return
			if self.raspunsuri and moment <= self.raspunsuri[-1]['reported_ms'] + 3:
				return
			obs = dict(result=rezultat, response_ms=durata, reported_ms=moment, seen_ms=vazut)
			if rezultat == 'found' and date.get('sursa') in ('cache', 'cache1', 'cache2', 'cache3'):
				obs['source'] = date['sursa']
			return obs
		except Exception:
			# An unavailable monitor must not abort the video probe.
			return

	def incheie(self, motiv='complete'):
		if self.terminat:
			return
		self.terminat = True
		self.timer.stop()
		# A final incomplete observation is still evidence of a stationary PTS.
		self._pauza(min(self.ultim_t if self.ultim_t is not None else self.inceput, self.sfarsit))
		# Decoder samples alone cannot establish the age of the visible frame.
		if self.miscari:
			pts_status = "changed"
		elif self.repeated:
			pts_status = "unchanged"
		else:
			pts_status = "unavailable" if self.last_valid_pts is None else "insufficient"
		rez = dict(status=motiv, samples=self.citiri, missing=self.lipsa, changes=self.miscari,
			pts_status=pts_status, last_pts=self.last_valid_pts, frame_freshness="unknown",
			stationary_ms=self.pauze[:64], ui_gaps_ms=self.goluri_ui[:64],
			valid_samples=self.citiri - self.lipsa, missing_reasons=self.motive,
			comparable_pairs=self.perechi, verdict=verdictPts(motiv, self.perechi,
				self.miscari, bool(self.lipsa or self.goluri_ui)),
			stationary_count=len(self.pauze), ui_gap_count=len(self.goluri_ui), interval_ms=40)
		# PTS changes describe the decoder clock, not the pixels on the display.
		rez["visible_pixels"] = "unknown"
		rez['stationary_start_ms'] = self.inceput_pauze[:64]
		if motiv == 'complete' and self.acces:
			for raspuns in self.raspunsuri:
				raspuns['changes_after_seen'] = self.miscari - raspuns.pop('changes_at_seen')
			rez['ecm_observations'] = self.raspunsuri
		if motiv == 'complete' and self.cronologie and self.cronologie.selectie:
			date = self.cronologie.date
			date['events'].sort(key=lambda e: e['at_ms'])
			rez['access_timing'] = date
		# Completion describes the observation window, not the availability of video PTS.
		if motiv == 'complete' and self.lipsa == self.citiri:
			rez['pts_status'] = 'unavailable'
		self.gata((0 if motiv == 'complete' else 1, json.dumps(rez, sort_keys=True)))

	def pas(self):
		if self.terminat:
			return
		acum = self.ceas()
		try:
			valid = self.valida()
		except Exception:
			valid = False
		if not valid:
			return self.incheie('cancelled or service changed')
		if acum < self.inceput:
			return
		raspuns = self._ecm(acum)
		if self.ultim_t is not None and acum - self.ultim_t > .100:
			self.goluri_ui.append(round((acum - self.ultim_t) * 1000))
			self._pauza(self.ultim_t)
			# A blocked UI cannot prove whether the decoder moved in between.
			self.schimbat = self.ultim_pts = None
		eroare = None
		try:
			pts = self.citeste()
		except Exception:
			eroare = 'read_error'
		else:
			if pts is None:
				eroare = 'no_info'
			elif type(pts) is not int:
				eroare = 'invalid'
			elif pts == -1:
				eroare = 'unavailable'
			elif pts == -2:
				# Other players need not implement the DVB -2 convention.
				eroare = 'no_decoder_or_unsupported'
			elif not 0 <= pts <= 0x7fffffff:
				eroare = 'invalid'
		if self.cronologie and acum <= self.sfarsit:
			try:
				if not self.cronologie.pas(self.inceput, acum, self.ultim_t, self.ultim_pts, pts):
					self.cronologie = None
			except Exception:
				# Older players may not expose access events. Keep the PTS probe.
				self.cronologie = None
		self.citiri += 1
		if eroare is None and self.ultim_pts is not None:
			self.perechi += 1
		if eroare is not None:
			self.motive[eroare] = self.motive.get(eroare, 0) + 1
			self.lipsa += 1
			self._pauza(self.ultim_t if self.ultim_t is not None else acum)
			self.ultim_pts = None
		elif pts == self.ultim_pts:
			self.repeated = True
		else:
			self.last_valid_pts = pts
			if self.ultim_pts is not None:
				self.miscari += 1
				self._pauza(acum)
			self.schimbat = acum
			self.ultim_pts = pts
		if raspuns:
			# Count only pairs whose two PTS reads follow the observation.
			raspuns['changes_at_seen'] = self.miscari
			self.raspunsuri.append(raspuns)
		self.ultim_t = acum
		if acum >= self.sfarsit:
			self.incheie()


def verdictPts(status, perechi, schimbari, lacune):
	"""Completion describes the timer. Only adjacent samples describe the video clock."""
	if status != 'complete':
		return 'cancelled'
	if not perechi:
		return 'insufficient_data'
	if lacune:
		return 'partial_data'
	return 'pts_changed' if schimbari else 'pts_unchanged'
