# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""An internet channel that does not answer says it on the screen, with the image's own window in the middle of a black screen (Components/HdsEcranNegru) and its own words.
The image of 0.8.2 has that window only for the tuner; for a stream it goes on trying for 45 s and only then gives a message that goes away. A verdict of the image always
wins (0.8.3 knows the reason of many streams), so this one speaks only where it would stay silent. The channel is tried on, and the window goes by itself with the first picture."""
import time

MUT_S = 9.0			# no picture, no error: a good channel has its first picture in 1-4 s on the television of 25.12
ESEC_S = 2.5		# the server refused, does not exist or has no such channel
PAUZA_S = 5.0		# nobody asked for so long: a picture was there meanwhile, the time begins again

_stare = {"ref": None, "de": 0.0, "vazut": 0.0, "esec": False}


def faraMarime():
	"""A channel begins without a size. The driver of a receiver forgets the size of the picture before; here it stays in the files that the player reads (sistem/ecran.c),
	and Enigma2 would take a dead channel for one that has its picture."""
	for n in ("xres", "yres"):
		try:
			with open("/proc/stb/vmpeg/0/" + n, "w") as f:
				f.write("0\n")
		except OSError:
			pass


def judeca(d, acum):
	"""the snapshot of HdsEcranNegru -> is the channel silent?"""
	s = _stare
	if not d or not d.get("flux_gst") or d.get("nimic") or d.get("radio") or d.get("pip") or d.get("pauza"):
		return False
	if d.get("ref") != s["ref"] or acum - s["vazut"] > PAUZA_S or d.get("imagine") is True:
		s.update(ref=d.get("ref"), de=acum, esec=False)
	s["vazut"] = acum
	if d.get("imagine") is True:
		return False
	return acum - s["de"] >= (ESEC_S if s["esec"] else MUT_S)


def motivul(session):
	"""what the player said, in the image's words for channels; nothing when it said nothing"""
	try:
		from Components import HdsFilmRedare
		s = session.nav.getCurrentService()
		ref = session.nav.getCurrentlyPlayingServiceReference()
		v = HdsFilmRedare.verdictDinInfo(s and s.info(), ref.getPath(), canal=True)
		if v is None or not v.refuza:
			return ""
		return _("Numele serverului canalului nu se găsește (DNS).") if v.tehnic == "stream-error dns" else v.detaliu or ""
	except Exception as e:
		print("[HdsAndroid] the reason of the silent channel: %r" % (e,))
		return ""


def leaga(session, infobar):
	from Components import HdsEcranNegru as E, HdsJurnalZapFlux as J
	vechi, faraImagine, leg = E.analizeaza, J._canalFaraImagine, infobar.hdsEcranNegru
	J._canalFaraImagine = lambda *a, **k: not leg.vizibil and faraImagine(*a, **k)		# its short message would lie over the window that says the same

	def analizeaza(d):
		v = vechi(d)
		mut = judeca(d, time.monotonic())		# also when the image speaks, so that the time goes on
		if v is not None or not mut or not infobar.execing:
			return v
		return E._verdict(E.FARA_PMT, d, text=motivul(session))
	E.analizeaza = analizeaza

	from enigma import iPlayableService as P
	rele = (P.evEOF, P.evUser + 10, P.evUser + 11, P.evUser + 12, P.evUser + 16)

	def eveniment(ev):
		if ev == P.evStart:
			faraMarime()
			ref = session.nav.getCurrentlyPlayingServiceReference()
			if leg.urm.verdict is not None and ref is not None and ref.toString() != leg.urm.verdict.get("ref"):		# another channel: what was said of the one before goes at once
				leg.urm.verdict = None
				leg._verdictNou(None)
		elif ev in rele:
			_stare["esec"] = True
	session.nav.event.append(eveniment)
