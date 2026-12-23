# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The true time of a movie that a home server (Emby, Jellyfin) sends as HLS (EMD2112A, Eduard 21.12.2026 11:47: "the subtitle is
read by the voice a few seconds before it should be").

The player counts the time of a segment from its place in the list and ties it to the first clock (PCR) in the segment. The
server writes that clock well before the picture (5 s on Emby 4.11), so the player was ahead of the picture from the first
minute. With the picture copied, not transformed, the server can also start only at a key frame, before the asked place, and
the difference grew after every jump: 9.5 s measured on a receiver at minute 12. Subtitles, the voice that reads them, the bar,
the place kept for "Continue" and the jumps all used the wrong time.

The server keeps the time of the source in the segments, plus a constant of its muxer. So, for the first segment after a jump:

	offset = start of the segment in the list + constant - first PCR of the segment

The constant comes from the segment 0 of the same movie, which the player always reads first. Without it, or without a PCR,
nothing is corrected. The local relay (HdsIptvAdrese) sees every segment and calls lista() and segment(); the readers of the
position ask decalaj() (0 for anything else that plays). The module imports nothing from enigma2 on load (tests on PC)."""
import threading

PTS = 90000
CICLU = 1 << 33
# what the usual muxers add to every timestamp: a segment 0 that starts just after one of these starts at zero in the source
CONSTANTE = (10.0, 1.4)
OCTETI_CAUTATI = 512 * 1024

_lacat = threading.Lock()
_film = {}               # the movie whose list was read last: sid, cheie, url -> index, starts, constanta, ultim, asteptat, decalaj
_ascultatori = []        # called (on the relay thread) when the offset changes


def _jurnal(text):
	print("[HdsTimpFilm] %s" % text)


def _pachete(b):
	for i in range(0, len(b) - 187, 188):
		if b[i] != 0x47:
			return
		yield i


def primulPcr(b):
	"""The first PCR of a TS segment (90 kHz), or None."""
	for i in _pachete(b):
		if b[i + 3] & 0x20 and b[i + 4] >= 7 and b[i + 5] & 0x10:
			p = b[i + 6:i + 11]
			return (p[0] << 25) | (p[1] << 17) | (p[2] << 9) | (p[3] << 1) | (p[4] >> 7)
	return None


def constanta(pts0):
	"""The constant of the muxer from the first PTS of segment 0 (seconds): the first frame can come a moment after zero."""
	for c in CONSTANTE:
		if -0.05 <= pts0 - c < 0.5:
			return c
	return pts0


# ---------------------------------------------------------------- from the relay

def lista(sid, cheie, text, adrese):
	"""The segment list of a movie (it has an end), with the addresses of its segments in order."""
	if "#EXT-X-ENDLIST" not in text:
		return
	starturi, t = [], 0.0
	for rand in text.splitlines():
		if rand.startswith("#EXTINF:"):
			starturi.append(t)
			try:
				t += float(rand[8:].split(",", 1)[0])
			except ValueError:
				return
	if not starturi or len(starturi) != len(adrese):
		return
	with _lacat:
		aceeasi = _film.get("sid") == sid and _film.get("cheie") == cheie
		c = _film.get("constanta") if aceeasi else None
		_film.clear()
		_film.update(sid=sid, cheie=cheie, urluri=dict((u, k) for k, u in enumerate(adrese)), starturi=starturi, constanta=c,
			ultim=None, asteptat=None, decalaj=0)


def indice(sid, cheie, url):
	"""The number of the segment at `url` in the list of the current movie, or None."""
	with _lacat:
		return _film["urluri"].get(url) if _film.get("sid") == sid and _film.get("cheie") == cheie else None


def segment(sid, cheie, k, pcr, pts):
	"""The segment `k` starts reaching the player, with its first PCR and PTS (90 kHz or None)."""
	with _lacat:
		if _film.get("sid") != sid or _film.get("cheie") != cheie:
			return
		if k == 0 and pts is not None:
			_film["constanta"] = constanta(pts / float(PTS))
		ultim, _film["ultim"] = _film["ultim"], k
		if _film["asteptat"] is not None:
			if k != _film["asteptat"]:
				return          # a segment still coming from before the jump
			_film["asteptat"] = None
		elif ultim is not None and k == ultim + 1:
			return              # playback goes on: the player keeps counting from the first segment after the jump
		c = _film["constanta"]
		if pcr is None or c is None:
			nou = 0
		else:
			nou = int(((_film["starturi"][k] + c) * PTS - pcr) % CICLU)
			nou = nou - CICLU if nou > CICLU // 2 else nou
			if abs(nou) > 60 * PTS:
				nou = 0
		vechi, _film["decalaj"] = _film["decalaj"], nou
	_jurnal("segmentul %d: playerul e cu %.2f s inaintea imaginii" % (k, nou / float(PTS)) if pcr is not None and c is not None
		else "segmentul %d: fara ceas, nimic de corectat" % k)
	if vechi != nou:
		for f in list(_ascultatori):
			try:
				f()
			except Exception as e:
				_jurnal("ascultator: %s" % type(e).__name__)


# ---------------------------------------------------------------- for the readers of the position

def _alFilmului(cale):
	c = (cale or "").replace("%3a", ":").replace("%3A", ":")
	return bool(_film) and c.endswith("/media/%s/%s" % (_film["sid"], _film["cheie"]))


def decalaj(cale=None):
	"""How far ahead of the picture the player's position is, in PTS (90 kHz). `cale`: path of the played reference; None = what
	plays now. 0 for anything else than a movie sent as HLS by a home server."""
	d = _film.get("decalaj")
	if not d:
		return 0
	try:
		if cale is None:
			import NavigationInstance
			cale = NavigationInstance.instance.getCurrentlyPlayingServiceReference().getPath()
		return d if _alFilmului(cale) else 0
	except Exception:
		return 0


def pozitie(pts, cale=None):
	"""The place in the movie for a position given by the player."""
	d = decalaj(cale)
	return max(0, pts - d) if d else pts


def salt(cale, pts, de_la=None):
	"""Where the player must be sent so that the movie goes on from `pts` (its true time): the start of a segment, because the
	server cuts only there. `de_la`: the place before a jump forward; the jump never lands behind it. -> PTS for seekTo (the
	same `pts` for anything else that plays)."""
	with _lacat:
		if not _film or not _alFilmului(cale):
			return pts
		s, starturi = pts / float(PTS), _film["starturi"]
		k = max([i for i, x in enumerate(starturi) if x <= s + 0.05] or [0])
		if de_la is not None and starturi[k] <= de_la / float(PTS) + 0.5 and k + 1 < len(starturi):
			k += 1
		_film["asteptat"] = k
		return int(round((starturi[k] + 0.002) * PTS)) if k else 0


def asculta(functie):
	if functie not in _ascultatori:
		_ascultatori.append(functie)
