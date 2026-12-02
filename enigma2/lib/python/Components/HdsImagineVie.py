# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Bounded video PTS observation, called only by the interface timer."""

import json
import time


class Proba:
	def __init__(self, citeste, gata, timer, valida=lambda: True, secunde=5, dupa=0, ceas=time.monotonic):
		self.citeste, self.gata, self.valida, self.ceas = citeste, gata, valida, ceas
		self.inceput = ceas() + min(10, max(0, int(dupa)))
		self.sfarsit = self.inceput + min(10, max(1, int(secunde)))
		self.timer = timer()
		self.timer.callback.append(self.pas)
		self.terminat = False
		self.ultim_t = self.ultim_pts = self.schimbat = None
		self.citiri = self.lipsa = self.miscari = 0
		self.pauze = []
		self.goluri_ui = []
		self.timer.start(40, False)

	def _pauza(self, acum):
		if self.schimbat is not None and acum - self.schimbat > .150:
			self.pauze.append(round((acum - self.schimbat) * 1000))
		self.schimbat = None

	def incheie(self, motiv='complete'):
		if self.terminat:
			return
		self.terminat = True
		self.timer.stop()
		# A final incomplete observation is still evidence of a stationary PTS.
		self._pauza(min(self.ultim_t if self.ultim_t is not None else self.inceput, self.sfarsit))
		rez = dict(status=motiv, samples=self.citiri, missing=self.lipsa, changes=self.miscari,
			stationary_ms=self.pauze[:64], ui_gaps_ms=self.goluri_ui[:64],
			stationary_count=len(self.pauze), ui_gap_count=len(self.goluri_ui), interval_ms=40)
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
		if self.ultim_t is not None and acum - self.ultim_t > .100:
			self.goluri_ui.append(round((acum - self.ultim_t) * 1000))
			# A blocked UI cannot prove whether the decoder moved in between.
			self.schimbat = self.ultim_pts = None
		try:
			pts = self.citeste()
		except Exception:
			pts = None
		self.citiri += 1
		if type(pts) is not int or pts < 0:
			self.lipsa += 1
			self._pauza(self.ultim_t if self.ultim_t is not None else acum)
			self.ultim_pts = None
		elif pts != self.ultim_pts:
			if self.ultim_pts is not None:
				self.miscari += 1
				self._pauza(acum)
			self.schimbat = acum
			self.ultim_pts = pts
		self.ultim_t = acum
		if acum >= self.sfarsit:
			self.incheie()
