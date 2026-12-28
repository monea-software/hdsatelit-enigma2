# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The tuner of the LG television, as a list of channels of Enigma2. The television shows such a channel by itself in our page (tv://channelId); only its own list is
missing here, and an application may read it only on the local connection of the remote controls (SSAP, wss://127.0.0.1:3001), after the person says Yes once to the
question of the television. The key given then stays in /etc/enigma2/hds-lg-tuner.json and is never written anywhere else."""
import base64
import json
import os
import re
import socket
import ssl
import struct
import threading
import time

STATE = "/etc/enigma2/hds-lg-tuner.json"
FOLDER = "/etc/enigma2"
NAME = "userbouquet.hds_lg_tuner"
PERMISSIONS = ["READ_TV_CHANNEL_LIST", "READ_CURRENT_CHANNEL"]
GUIDE = "/tmp/hds-lg-guide.json"		# written by the service of the application (service/index.js) from the guide that the television has gathered


TEXTS = {		# {name: {language: text}}: the television speaks before the person may have chosen a language, so English is the one that is always there
	"name": {"en": "Tuner of this TV", "ro": "Tunerul acestui televizor"},
	"tv_tracks": {"en": "Audio tracks are managed by the TV", "ro": "Televizorul gestionează pistele audio"},
	"tv_audio": {"en": "TV audio", "ro": "Sunet TV"},
	"none": {"en": "Press OK to bring its channels here", "ro": "Apasă OK ca să aduci canalele lui aici"},
	"some": {"en": "%d channels", "ro": "%d canale"},
	"Cable": {"en": "cable %d", "ro": "cablu %d"},
	"Terrestrial": {"en": "antenna %d", "ro": "antenă %d"},
	"Satellite": {"en": "satellite %d", "ro": "satelit %d"},
	"no satellite": {"en": "satellite: search it first in the settings of the TV", "ro": "satelit: caută-l întâi în setările televizorului"},
	"asks": {"en": "Waiting for your answer on the TV", "ro": "Aștept răspunsul tău pe televizor"},
	"refused": {"en": "The TV did not allow it. Press OK to try again", "ro": "Televizorul nu a permis. Apasă OK ca să încerci din nou"},
	"error": {"en": "The TV did not give its list. Press OK to try again", "ro": "Televizorul nu a dat lista. Apasă OK ca să încerci din nou"},
	"why": {"en": "This TV has its own tuner. Do you want its channels in this list too?\n\nThe TV will ask once if a mobile device may connect. That device is this application: choose Yes.",
		"ro": "Televizorul are tunerul lui. Vrei și canalele lui în lista de aici?\n\nTelevizorul te întreabă o singură dată dacă se poate conecta un dispozitiv mobil. Dispozitivul e aplicația asta: alegi Da."},
}


def tr(name):
	try:
		from Components.Language import language
		l = (language.getLanguage() or "en")[:2]
	except Exception:
		l = "en"
	return TEXTS[name].get(l) or TEXTS[name]["en"]


def say(t):
	print("[HdsAndroid] the tuner of the television: %s" % (t,))


class Refused(Exception):
	pass


class Television(object):
	"""a small WebSocket client for the television itself, used in a thread"""
	def __init__(self, address="127.0.0.1", port=3001):
		c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
		c.check_hostname, c.verify_mode = False, ssl.CERT_NONE		# the television signs its own certificate; the connection does not leave it
		self.s = c.wrap_socket(socket.create_connection((address, port), 8))
		self.b, self.n = b"", 0
		key = base64.b64encode(os.urandom(16)).decode()
		self.s.sendall(("GET / HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (address, port, key)).encode())
		while b"\r\n\r\n" not in self.b:
			self.more()
		head, self.b = self.b.split(b"\r\n\r\n", 1)
		if b" 101 " not in head.split(b"\r\n")[0]:
			raise OSError("no websocket: %s" % head[:60])

	def more(self):
		d = self.s.recv(65536)
		if not d:
			raise OSError("closed by the television")
		self.b += d

	def take(self, n):
		while len(self.b) < n:
			self.more()
		r, self.b = self.b[:n], self.b[n:]
		return r

	def write(self, op, data):
		mask, n = os.urandom(4), len(data)
		head = bytes([0x80 | op]) + (bytes([0x80 | n]) if n < 126 else struct.pack(">BH", 0xFE, n) if n < 65536 else struct.pack(">BQ", 0xFF, n))
		self.s.sendall(head + mask + bytes(c ^ mask[i & 3] for i, c in enumerate(data)))

	def read(self):
		text = b""
		while True:
			a, n = self.take(2)
			n &= 127
			if n > 125:
				n = struct.unpack(">H" if n == 126 else ">Q", self.take(2 if n == 126 else 8))[0]
			d, op = self.take(n), a & 15
			if op == 8:
				raise OSError("closed by the television")
			if op == 9:
				self.write(10, d)
			elif op < 3:
				text += d
				if a & 0x80:
					return json.loads(text.decode("utf-8", "replace"))

	def ask(self, kind, payload, uri=None, wait=15):
		self.n += 1
		m = {"id": "hds_%d" % self.n, "type": kind, "payload": payload}
		if uri:
			m["uri"] = uri
		self.write(1, json.dumps(m).encode())
		self.s.settimeout(wait)
		while True:
			r = self.read()
			if r.get("id") != m["id"]:
				continue
			if r.get("type") == "error":
				raise Refused(r.get("error"))
			if kind != "register" or r.get("type") == "registered":
				return r.get("payload") or {}

	def register(self, key, wait):
		p = {"forcePairing": False, "pairingType": "PROMPT", "manifest": {"manifestVersion": 1, "appVersion": "1.0", "permissions": PERMISSIONS}}
		if key:
			p["client-key"] = key
		return self.ask("register", p, wait=wait).get("client-key") or key

	def close(self):
		try:
			self.s.close()
		except OSError:
			pass


KNOWN = (("ASTRA 1", 192), ("ASTRA 2", 282), ("ASTRA 3", 235), ("HOTBIRD", 130), ("HOT BIRD", 130), ("THOR", 3592), ("TURKSAT", 420), ("HISPASAT", 3300), ("AMOS", 3560))


def satellite(c):
	"""(place in the sky as Enigma2 writes it: tenths of a degree, the west from 3600 down; or None, name) of a satellite channel. The television moves the dish or the switch by itself
	(LNB, DiSEqC, motor are set in its own menu); the place is only for the guide, the logos and the name of the list."""
	name = " ".join((c.get("satelliteName") or "").split())
	m = re.search(r"(\d{1,3})(?:[.,](\d))?\s*(?:\u00b0|\u02da)?\s*([EW])\b", name, re.I)
	if m:
		at = int(m.group(1)) * 10 + int(m.group(2) or 0)
		if at <= 1800:
			return (3600 - at) % 3600 if m.group(3).upper() == "W" else at, name
	return next((at for start, at in KNOWN if name.upper().startswith(start)), None), name


def reference(c):
	"""the numbers of the channel are those of the network, so the guide and the logos of Enigma2 find it; the way to it is the television's own number"""
	kind = 2 if c.get("Radio") else 0x19 if c.get("HDTV") or " HD" in (c.get("channelName") or "").upper() else 1
	name = (c.get("channelName") or c.get("channelNumber") or "?").replace(":", " ").replace("\n", " ").strip()
	space = 0xFFFF0000 if c.get("channelMode") == "Cable" else (satellite(c)[0] or 0) << 16 if c.get("channelMode") == "Satellite" else 0xEEEE0000
	return "4097:0:%X:%X:%X:%X:%X:0:0:0:tv%%3a//%s:%s" % (kind, c.get("SVCID") or 0, c.get("TSID") or 0, c.get("ONID") or 0, space, c["channelId"], name), name


MODES = (("Cable", "TV tuner: cable"), ("Terrestrial", "TV tuner: antenna"), ("Satellite", "TV tuner: satellite"))


def lists(channels):
	"""[(file, text)]: one list for each kind of reception of the television and for each satellite, for TV and for radio, in the order of the television"""
	groups = {}
	for c in channels:
		mode = c.get("channelMode") or "Terrestrial"
		if c.get("channelId") and not c.get("Data") and not c.get("Invisible") and not c.get("skipped") and mode in dict(MODES):
			groups.setdefault((mode, satellite(c) if mode == "Satellite" else (None, "")), []).append(c)
	r = []
	for mode, title in MODES:
		for (kind, (at, name)), all_ in groups.items():
			if kind != mode:
				continue
			for ext in ("tv", "radio"):
				these = [c for c in all_ if bool(c.get("Radio")) == (ext == "radio")]
				if these:
					t = "#NAME %s\n" % ("TV tuner: " + name if name else title)
					for c in these:
						ref, channel = reference(c)
						t += "#SERVICE %s\n#DESCRIPTION %s\n" % (ref, channel)
					sky = "_%d" % at if at is not None else "_" + re.sub(r"[^a-z0-9]+", "", name.lower()) if name else ""
					r.append(("%s_%s%s.%s" % (NAME, mode.lower(), sky, ext), t))
	return r


def counted(answer):
	"""{kind of reception: channels that the television has}. Its list may hold only those of the source it is on now."""
	n = (answer.get("tuner_channel") or answer).get("scannedChannelCount") or {}
	return {"Cable": sum(n.get(k) or 0 for k in ("cableDigitalCount", "cableAnalogCount")), "Satellite": n.get("satelliteDigitalCount") or 0,
		"Terrestrial": sum(n.get(k) or 0 for k in ("terrestrialDigitalCount", "terrestrialAnalogCount"))}


def read(path):
	try:
		with open(path, encoding="utf-8", errors="replace") as f:
			return f.read()
	except OSError:
		return ""


def write(path, text):
	new = path + ".new"
	with open(new, "w", encoding="utf-8") as f:
		f.write(text)
	os.replace(new, path)


def store(channels, folder=FOLDER, counts=None):
	"""True when something changed. The lists stand right after the favourites, once; where the person moved them, they stay. The television on satellite does not tell its cable channels
	any more, but still counts them: their list stays."""
	changed, found = False, lists(channels)
	given = {c.get("channelMode") or "Terrestrial" for c in channels}
	stay = tuple("%s_%s" % (NAME, m.lower()) for m, n in (counts or {}).items() if n and m not in given)
	for ext in ("tv", "radio"):
		path = os.path.join(folder, "bouquets." + ext)
		lines = read(path).splitlines()
		if not lines:
			continue
		names = [n for n, _t in found if n.endswith("." + ext)]
		row = lambda n: '#SERVICE 1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % (1 if ext == "tv" else 2, n)
		new = [l for l in lines if NAME not in l or any('"%s"' % n in l for n in names) or any('"' + s in l for s in stay)]
		at = next((i + 1 for i, l in enumerate(new) if "userbouquet.favourites." in l), 1)
		for n in names:
			if not any('"%s"' % n in l for l in new):
				new.insert(at, row(n))
				at += 1
		if new != lines:
			write(path, "\n".join(new) + "\n")
			changed = True
	for n, t in found:
		if read(os.path.join(folder, n)) != t:
			write(os.path.join(folder, n), t)
			changed = True
	return changed


class Tuner(object):
	def __init__(self, session):
		self.details = {}
		self.session, self.busy, self.reads, self.last, self.screens, self.read = session, False, False, "", [], 0
		try:
			self.state = json.loads(read(STATE) or "{}")
		except ValueError:
			self.state = {}

	def save(self):
		write(STATE, json.dumps(self.state))
		os.chmod(STATE, 0o600)

	def update(self, asked=False):
		"""asked: the person may be asked by the television. Without a key and without a question nothing happens."""
		if self.busy or not (asked or self.state.get("key")):
			return
		self.busy, self.last = True, "asks"
		from twisted.internet import reactor

		def work():
			t = None
			try:
				t = Television()
				key = t.register(self.state.get("key"), 90 if asked else 6)
				reactor.callFromThread(self.keyed, key)
				r = t.ask("request", {}, "ssap://tv/getChannelList", 40)
			except Exception as e:
				r = e
			finally:
				if t:
					t.close()
			reactor.callFromThread(self.done, r)
		threading.Thread(target=work, name="lgtuner", daemon=True).start()

	def guide(self):
		"""The guide that the television has gathered: {"TSID_SID_ONID": [[start, seconds, title, description], ...]}. Read when it is new and there are channels for it."""
		try:
			new = os.stat(GUIDE).st_mtime
		except OSError:
			return
		if new == self.read or self.reads or not (self.state.get("channels") or os.environ.get("HDS_NIGHT")):
			return
		self.reads = True
		from twisted.internet import reactor

		def work():
			r = {}
			try:
				with open(GUIDE, encoding="utf-8") as f:
					for k, v in json.load(f).items():
						tsid, sid, onid = (int(x) for x in k.split("_")[:3])
						r["4097:0:1:%X:%X:%X:FFFF0000:0:0:0:" % (sid, tsid, onid)] = [(a, n, title, "", text, a // 60 & 0xFFFF) for a, n, title, text in sorted(v)]
			except (OSError, ValueError, TypeError) as x:
				say("guide: %s %s" % (type(x).__name__, x))
			reactor.callFromThread(got, r)

		def got(r):
			self.reads, self.read = False, new
			if r:
				from enigma import eEPGCache
				e = eEPGCache.getInstance()
				n = sum(e.importEvents(ref, v[i:i + 128]) or 0 for ref, v in r.items() for i in range(0, len(v), 128))		# as many as Enigma2 takes at once for a stream
				say("guide: %d programmes for %d channels" % (n, len(r)))
				s = self.session.nav.getCurrentlyPlayingServiceReference()
				if s and s.getPath().startswith("tv://"):		# the bar that is on the screen has been waiting for it
					from enigma import iPlayableService
					from .plugin import anunta
					anunta(iPlayableService.evUpdatedEventInfo)
		threading.Thread(target=work, name="lgguide", daemon=True).start()

	def keyed(self, key):
		if key and key != self.state.get("key"):
			self.state["key"] = key
			self.save()

	def done(self, r):
		self.busy, counts = False, {}
		if isinstance(r, dict):
			r, counts = r.get("channelList") or [], counted(r)
		if isinstance(r, Exception):
			self.last = "refused" if isinstance(r, Refused) else "error"
			say("%s %s" % (type(r).__name__, r))
			if self.last == "refused":
				self.state.update(key=None, refused=int(time.time()))
				self.save()
			return self.refresh()
		self.last = ""
		self.details = channel_details(r)
		new = store(r, counts=counts)
		say("%d channels, counted %s%s" % (len(r), counts, ", list changed" if new else ""))
		first = not self.state.get("channels")
		self.state["channels"], self.state["counts"] = len(r), counts
		self.save()
		if new:
			from enigma import eDVBDB
			eDVBDB.getInstance().reloadBouquets()
		if first and r:
			from Screens.MessageBox import MessageBox
			from Tools import Notifications
			Notifications.AddPopup(text=_("Am încărcat %d canale.%s") % (len(r), "\n" + ", ".join(dict.fromkeys(t.split("\n")[0][6:] for _f, t in lists(r)))), type=MessageBox.TYPE_INFO, timeout=8, id="HdsLgTuner")
		self.refresh()
		s = self.session.nav.getCurrentlyPlayingServiceReference()
		if s and (s.getPath() or "").startswith("tv://"):
			from enigma import iPlayableService
			from .plugin import anunta
			anunta(iPlayableService.evUpdatedInfo)

	def row(self):
		"""its row in the list of the tuners"""
		n, counts = self.state.get("channels"), self.state.get("counts") or {}
		some = ", ".join([tr(m) % counts[m] for m, _t in MODES if counts.get(m)]) or (tr("some") % n if n else "")
		if some and counts and not counts.get("Satellite"):
			some += "; " + tr("no satellite")
		return ("hds_lg", tr("name"), tr("asks") if self.busy else tr(self.last) if self.last else some or tr("none"), None, None)

	def offer(self):
		"""our window first, with the reason; the question of the television only after a Yes here"""
		from Screens.MessageBox import MessageBox

		def answer(yes):
			if not os.environ.get("HDS_NIGHT"):
				self.state["answered"] = 1		# asked by itself only once; later from the list of the tuners
				self.save()
			if yes:
				self.update(True)
				self.refresh()
		self.session.openWithCallback(answer, MessageBox, tr("why"), MessageBox.TYPE_YESNO)

	def refresh(self):
		for f in list(self.screens):
			f()


def rows(t):
	"""the tuner of the television stands first in the list of the tuners"""
	from Screens import Satconfig
	c = Satconfig.NimSelection
	list_, ok, made = c.updateList, c.okbuttonClick, c.__init__

	def updateList(self, *a):
		list_(self, *a)
		if type(self) is c:
			self.list = [t.row()] + [x for x in self.list if x[0] not in ("hds_lg", "hds_android")]
			self["nimlist"].setList(self.list)

	def okbuttonClick(self):
		x = self["nimlist"].getCurrent()
		if not x or x[0] != "hds_lg":
			return ok(self)
		if t.state.get("key"):
			t.update()
			t.refresh()
		elif not t.busy:
			t.offer()

	def __init__(self, *a, **k):
		made(self, *a, **k)
		if type(self) is c:
			t.screens.append(self.updateList)
			self.onClose.append(lambda: t.screens.remove(self.updateList))
	c.updateList, c.okbuttonClick, c.__init__ = updateList, okbuttonClick, __init__


def frequency(c):
	"""55UR78003LK gives satellite MHz and cable kHz. Accept also unambiguous Hz and kHz.
	Do not report an LNB IF or an unexplained number as the satellite carrier."""
	n = c.get("Frequency")
	if type(n) is not int or n <= 0:
		return ""
	limits = {"Satellite": (3000, 42000), "Cable": (40, 1300), "Terrestrial": (40, 1000)}
	mode = c.get("channelMode")
	if mode not in limits:
		return ""
	low, high = limits[mode]
	for scale in (1, 1000, 1000000):
		if low * scale <= n <= high * scale:
			return ("%0.6f" % (n / scale)).rstrip("0").rstrip(".") + " MHz"
	return ""


def channel_details(channels):
	"""Keep just the printable broadcast fields, not the whole SSAP reply. No queries on a zap."""
	details = {}
	for c in channels:
		channel = c.get("channelId")
		mode = c.get("channelMode")
		if not channel or mode not in ("Satellite", "Cable", "Terrestrial") or c.get("Data") or c.get("Invisible") or c.get("skipped"):
			continue
		name = satellite(c)[1] if mode == "Satellite" else ""
		number = str(c.get("channelNumber") or "")
		ids = [c.get(key) for key in ("SVCID", "TSID", "ONID")]
		ids = [str(n) if type(n) is int and 0 < n <= 65535 else "" for n in ids]
		details["tv://" + str(channel)] = (mode, name, frequency(c), number if re.fullmatch(r"[0-9]{1,6}(?:[.-][0-9]{1,3})?", number) else "", ids)
	return details


def said(session):
	"""A tv:// service uses the stream layout but is received by the TV. Only its text cells differ."""
	from Components.Converter import HdsCommon as C
	from Components.Converter.HdsInfo import HdsInfo

	original = getattr(HdsInfo._get, "_lg_base", HdsInfo._get)
	# The compact skin in the packaged receiver image asks for BarLeft, the other layouts for TechLeft.
	left = ("_bar_left", "_tech_left")
	fields = left + ("_satellite", "_frequency", "_sel_audio", "_audio", "_network", "_bitrate")
	labels = ("frequency", "network", "bitrate")

	def screen_text(self):
		fn, label = self._fn, self._label
		page = self._page
		if page and (page not in (1, 3) or C.page_hidden(page)):
			return None
		s = session.nav.getCurrentlyPlayingServiceReference()
		path = s.getPath() if s else ""
		if not path or not path.startswith("tv://"):
			return None
		data = start.tuner.details.get(path)
		if fn in ("_audio", "_sel_audio"):
			# The media element can play the audio even when Enigma2 has no list of tracks.
			if fn == "_audio" and page != 1:
				return None
			if fn == "_sel_audio" and self._row_index(C.ROW_LIMIT) != 0:
				return None
			r = C.Reader(self.source, self._what)
			if r.info() is None or r.track_list()[0]:
				return None
			text = tr("tv_tracks" if fn == "_sel_audio" else "tv_audio")
		elif fn in left or fn == "_satellite":
			text = tr("name")
			if data:
				mode, name, freq, number, ids = data
				source = name or C.tr({"Satellite": "satellite", "Cable": "rec_cable", "Terrestrial": "rec_terr"}[mode])
				text = source if fn == "_satellite" else C.join([source, freq])
		elif page == 1:
			# The two stock layouts reserve these rows for network and bitrate on streams.
			# Use matching labels and values for the broadcast identifiers and LG channel number.
			mode, name, freq, number, ids = data or ("", "", "", "", ["", "", ""])
			if label:
				if label == "frequency":
					text = C.tr("frequency") if freq else ""
				elif label == "network":
					text = " / ".join(k for k, v in zip(("SID", "TSID", "ONID"), ids) if v)
				else:
					text = C.tr("channel") if number else ""
				if self._upper:
					text = C.upper(text)
			elif fn == "_frequency":
				text = freq
			elif fn == "_network":
				text = " / ".join(v for v in ids if v)
			elif fn == "_bitrate":
				text = number
			else:
				return None
		else:
			return None
		return C.out(C.ltr(text)), bool(text)

	def get(self):
		if self._val is None and (self._fn in fields or (self._page == 1 and self._label in labels)):
			try:
				self._val = screen_text(self)
			except Exception as exc:
				C.log_once("LG channel details", exc)
		return self._val if self._val is not None else original(self)

	get._lg_base = original
	HdsInfo._get = get


def start(session):
	"""a little after the interface is there: the list again, if the television has already said yes; else, once, our window which offers it"""
	from enigma import eTimer
	from Tools import Notifications
	start.tuner = t = Tuner(session)
	timer = session.hds_lg_timer = eTimer()

	def tick():
		from Screens.InfoBar import InfoBar
		from . import webos
		if not webos.visible[0] or session.current_dialog is not InfoBar.instance or Notifications.notifications or Notifications.current_notifications:
			return timer.start(3000, True)		# another window waits for the person: the question of the television comes after it
		if t.state.get("key"):
			t.update()
		elif not t.state.get("answered") and not os.environ.get("HDS_NIGHT"):
			t.offer()
	timer.callback.append(tick)
	timer.start(6000, True)
	look = session.hds_lg_guide = eTimer()
	look.callback.append(t.guide)
	look.start(20000, False)
	rows(t)
	try:
		said(session)
	except Exception as e:
		say("the bar: %r" % (e,))
	return t


start.tuner = None
