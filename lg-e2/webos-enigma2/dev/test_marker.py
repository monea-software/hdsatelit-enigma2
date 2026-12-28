# SPDX-License-Identifier: GPL-2.0-only
"""LG movie player: the cursor is independent of the media clock."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import webos


class Bar(dict):
	def __init__(self):
		super().__init__(ramai=SimpleNamespace(setText=self.label), semn=SimpleNamespace(hide=self.hide))
		self.onLayoutFinish = []

	def label(self, s):
		self.caption = s

	def hide(self):
		self.hidden = True


class Player:
	SEEK_STATE_PLAY, SEEK_STATE_EOF = 1, 2
	execing, hdsDerulare, seekstate = True, None, 1
	ref, clock, seekable = 'Emby A', 100, True

	def __init__(self):
		self.session = SimpleNamespace(current_dialog=self, nav=self, openWithCallback=self.open)
		self.events = []

	def getCurrentlyPlayingServiceReference(self):
		return self.ref

	def getSeek(self):
		return self.seekable or None

	def hdsDeruleaza(self, direction, seconds=0):
		if not self.hdsDerulare:
			return 'original'
		self.hdsDerulare.moves += 1
		return True

	def open(self, done, cls, loc, direction, seconds, photos):
		assert loc == (self.clock, 1800) and photos is None
		self.done = done
		self.bar = cls()
		self.bar.moves = 1
		return self.bar

	def leavePlayer(self):
		self.events.append('stop')

	def doSeek(self, pts):
		self.events.append(pts)


sys.modules["Components"] = SimpleNamespace(HdsDerulare=SimpleNamespace(
	locul=lambda s: (s.nav.clock, 1800) if s.nav.seekable else None, ecran=lambda: Bar))
p = Player()
webos.moving_marker(Player, p.events.append)
for i in range(50):
	assert p.hdsDeruleaza(1)
	p.clock += 1
assert not p.events and p.bar.moves == 50
p.bar.onLayoutFinish[0]()
assert p.bar.hidden and p.bar.caption == 'EXIT'
p.done(365.25)
p.done(700)
assert p.events == ['SEEK', 365.25 * 90000] and p.hdsDerulare is None
print("50 cursor inputs, 50 s of playback, 0 intermediate seeks, 1 absolute seek at 365.25 s")
p.events.clear()
assert p.hdsDeruleaza(-1)
p.done(None)
assert not p.events
assert p.hdsDeruleaza(-1)
p.ref = 'Emby B'
p.done(250)
assert not p.events
assert p.hdsDeruleaza(1)
p.seekable = False
p.done(30)
assert not p.events and not p.hdsDeruleaza(1)
p.seekable = True
assert p.hdsDeruleaza(1)
p.seekstate = p.SEEK_STATE_EOF
p.done(50)
assert not p.events
p.seekstate = 0
assert p.hdsDeruleaza(1) == 'original'
p.seekstate = p.SEEK_STATE_PLAY
assert p.hdsDeruleaza(1)
p.done('stop')
assert p.events == ['stop']
print("ok: cancel, replacement, unavailable, EOF, paused, stop")
