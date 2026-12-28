# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""What the application for LG televisions adds to HdsAndroid: the television plays by itself what has an address, with its own decoder, under the screen of Enigma2."""
import os
import re

# The voice that reads the subtitles (dubbing, screen reader) reaches the mixer of the television over the film, exactly at its line (measured 28.12.2026), but the person with a sound bar
# on eARC did not hear it. Until it is mixed by us into the sound of the film, it is off and its rows are not in the menus (prepare.py).
DUBBING = False
ASKED = "/etc/enigma2/hds-lg-language"		# the person was asked once for the language of the menus


def helped():
	"""The voice that reads the subtitles, their translation or the subtitles from speech (when something can recognise it) are on: they need the channel to pass through
	Enigma2. It starts in about 5 s this way, against 2-3 s with the television alone, so only then."""
	from Components.config import config

	def on(section, name):
		try:
			return bool(getattr(section(), name).value)
		except (AttributeError, KeyError):
			return False
	if DUBBING and on(lambda: config.plugins.hdsdublaj, "activ") or on(lambda: config.hds_traducere, "pornit"):
		return True
	if on(lambda: config.hds_vorbire, "pornit"):
		try:
			from Components import HdsVorbire
			return any(HdsVorbire.cheiPuse().values())
		except Exception as e:
			print("[HdsAndroid] speech: %r" % (e,))
	return False


def own(url):
	"""Played by Enigma2 itself, with the television only as decoder: a film, an address with headers (User-Agent=...&Referer=... after # or |), which a page cannot send,
	and any channel of the internet while something of Enigma2 listens to it or reads it."""
	if url.startswith("tv:"):
		return False		# the tuner of the television: only its own player knows this address
	return bool(film[0]) or bool(re.search("[#|][A-Za-z-]+=", url)) or ("://" in url and helped())


tried = [""]		# the channel that the television could not play by its address


def second(ref):
	"""True once for a channel: Enigma2 opens it itself, for a container or a list that the player of the television does not know"""
	if tried[0] == ref or "tv%3a//" in ref.lower():
		return False
	tried[0] = ref
	return True


film = [0]		# how many film players of Enigma2 are open
told_sound = [None]		# (film, sound track) that the page knows
visible = [False]		# the page shows the screen of Enigma2: until then no window of ours may open under the picture of the start


def kind(url):
	"""What the page should know before the packets come: a channel that arrives at its own speed, something with an end, or a film whose file the television may read by itself
	(only the kinds that it does not play surely as a stream: web/app.js, byAddress). A second reader is given only to a server of the house: an account on the internet often allows
	one connection, and the second would end the first (Components/HdsIptvAdrese.py, _ocupa)."""
	told_sound[0] = None		# the page forgets the track with every film
	if not url:
		return "KIND live"
	home = re.match(r"https?://(127\.0\.0\.1:8897/media/|(?!127\.0\.0\.1:8897)(127|10|192\.168|172\.(1[6-9]|2\d|3[01]))\.[\d.]+[:/])", url)
	return "KIND film " + url if film[0] and home and not re.search("[#|][A-Za-z-]+=|\\s", url) else "KIND file"


def moving_marker(player, send):
	"""Only on the LG movie player. Moving the cursor must not stop, read or seek the movie.
	The current position keeps changing while the cursor is open. Commit its absolute
	time through the movie player's own HLS mapping, once, on OK or Play."""
	original = player.hdsDeruleaza

	def move(self, directie, muta=0):
		if self.hdsDerulare is not None or self.seekstate != self.SEEK_STATE_PLAY:
			return original(self, directie, muta)
		if not self.execing or self.session.current_dialog is not self:
			return False
		from Components import HdsDerulare
		nav = self.session.nav
		ref = nav.getCurrentlyPlayingServiceReference()
		loc = HdsDerulare.locul(self.session)
		if loc is None:
			return False

		def finish(target=None):
			if self.hdsDerulare is not bar or bar is None:
				return
			self.hdsDerulare = None
			if target is None or nav.getCurrentlyPlayingServiceReference() != ref or self.seekstate == self.SEEK_STATE_EOF:
				return
			if target == "stop":
				self.leavePlayer()
				return
			if self.getSeek() is None:
				return
			send("SEEK")
			self.doSeek(int(round(target * 90000)))

		# No preview requests to the media server. EXIT leaves the running movie alone.
		bar = self.session.openWithCallback(finish, HdsDerulare.ecran(), loc, directie, muta, None)
		self.hdsDerulare = bar
		if bar is None:
			return False

		def running():
			bar["ramai"].setText("EXIT")
			bar["semn"].hide()  # the fixed start mark only makes sense for a paused movie
		if getattr(bar, "_w", 0):
			running()
		else:
			bar.onLayoutFinish.append(running)
		return True

	player.hdsDeruleaza = move


def films(send=None):
	"""A film is played by Enigma2 itself (its seeking, sound tracks, subtitles, position) and the television is only its decoder. A channel from the internet is
	given to the television with its address. What tells them apart is who plays it: the film player of Enigma2 or the list of channels."""
	from Screens.InfoBar import MoviePlayer
	if send is not None and hasattr(MoviePlayer, "hdsDeruleaza"):
		moving_marker(MoviePlayer, send)
	made = MoviePlayer.__init__

	def __init__(self, *a, **k):
		film[0] += 1
		if DUBBING and voices.wait is None:
			try:
				voices()
			except Exception as e:
				print("[HdsAndroid] the voice at a film: %r" % (e,))
		try:
			made(self, *a, **k)
		except Exception:
			film[0] -= 1
			raise
		self.onClose.insert(0, closed)		# before the film player gives back the channel that was on: that one is not a film

	def closed():
		film[0] = max(0, film[0] - 1)
	MoviePlayer.__init__ = __init__


def silent():
	"""no voice, also where it was turned on before"""
	from Components import HdsCititor as C, HdsDublaj as D
	D.activ = lambda: False
	C.setare().value = False


def voices():
	"""The voice that reads the lines of a film, exactly at its line also on the television. Its sound goes through the page, which is heard about 0.3 s after the order; and the first
	one of a session came 1.5-3 s late, while the television opened the way for it. So that way is opened with silence as soon as a film has lines to be read, and a line that comes
	meanwhile holds the film, as a voice that is not ready does."""
	import subprocess
	import threading
	from Components import HdsFilmAsteapta as W, HdsFilmAvans as F
	F.SUNET_S, W.OPRIRE_S = .3, .6		# from the order to the sound; how long before its line a film stands
	made, first = F.Film.vocile, W.replicaNegata
	voices.wait = [None]		# None: not opened yet, True: under way, False: open

	def work():
		try:
			subprocess.run(["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-c", "1", "-r", "48000"], input=bytes(144000), timeout=10)		# 1.5 s
		except Exception as e:
			print("[HdsAndroid] the way of the voice: %r" % (e,))
		voices.wait[0] = False

	def vocile(self, D):
		made(self, D)
		if self.voce is not None and voices.wait[0] is None:
			voices.wait[0] = True
			threading.Thread(target=work, name="webosvoice", daemon=True).start()

	def replicaNegata(depozit, poz, traducere=None, voce=None):
		at = first(depozit, poz, traducere, voce)
		if voices.wait[0] and voce is not None:
			near = [u.s for u in voce.unitati if poz - .3 <= u.s < poz + W.REIA_S and not u.spusa]
			at = min(near + ([] if at is None else [at]), default=None)
		return at
	F.Film.vocile, W.replicaNegata = vocile, replicaNegata
	one_voice()


voices.wait = None


def one_voice():
	"""A film is read by one voice, as in the image for 0.8.3 (the archive has 0.8.2, where a late line was said by another service, line by line). A line that is needed now is asked for
	once more from the same voice, a few times, while the film stands; when that one does not answer, another voice takes the film over once, from here to its end.
	Of the requests to Microsoft one in five came after 17-38 s, the others after 1.3-1.7 s (28.12.2026): so none is waited for long, it is asked again."""
	from Components import HdsVoceAvans as V
	V._DESCRIERE = re.compile(r"[(\[]([^()\[\]]{1,70})[)\]]")		# "[LAUGHS]" is not said either
	Voce, ask, keep, group = V.Voce, V.Voce._cereRezervele, V.Voce._deDecodat, V.Servicii.grup
	V.INCERCARI = 8

	def grup(self, service, voice, texts, patience):
		return group(self, service, voice, texts, 3.0 if patience == 6.0 else min(patience, 7.0))		# 6.0: a line that is needed now
	V.Servicii.grup = grup

	def again(self, lines):
		for u in lines:
			u.rezerva = True
			if u.stare == "noua":
				u.stare = "ceruta"
		self.contor["rezerva"] += len(lines)
		with self.cond:
			for u in lines:
				u.ramase += 1
			self.coada.append((False, lines[0].s, id(lines[0]), lines, [self.setari["motor"]]))
			self.coada.sort(key=lambda x: x[:3])
			self.cond.notify_all()

	def near(self, lines, services):		# on the thread for what is needed now
		first = lines[0] if lines else None
		done = lambda: self.oprit or first.stare in ("gata", "sunet") or first.spusa
		if first is None:
			return
		for _i in range(3):
			ask(self, lines, [self.setari["motor"]])
			if done():
				for u in lines:		# the others have their own turn
					u.rezerva = u.rezerva and u.stare in ("gata", "sunet")
				return
		if not hasattr(self, "webos_others"):
			self.webos_others = [m for m in self.servicii.lant(self.setari["motor"]) if m != self.setari["motor"]]
		while self.webos_others and not done():
			change(self, self.webos_others.pop(0))
			ask(self, lines, [self.setari["motor"]])

	def change(self, service):
		old = self.setari
		voice, tone = self.servicii.voce(service, old, old["voce"])
		print("[HdsAndroid] %s does not answer: %s reads the film from here to its end" % (old["motor"], service))
		with self.cond:
			self.setari = dict(old, motor=service, voce=voice, ton=tone)
			for x in self.coada:
				for u in x[3] if isinstance(x[3], list) else [x[3]]:
					u.ramase -= 1
			self.coada, self.sunete, self.de_grabit = [], [], []
			for u in self.unitati:
				if not u.spusa:
					u.stare, u.incercari, u.rezerva, u.pcm = "noua", 0, False, b""

	def came(self, lines, service, *a):
		if service == self.setari["motor"]:		# not what the old voice still sends
			keep(self, lines, service, *a)
	jump = Voce.salt

	def salt(self, at):		# a line that had already begun where the film landed is only shown: said from there it would be late
		jump(self, at)
		for u in self.unitati:
			u.spusa = u.spusa or u.s < at - .3
	Voce._cereRezerva, Voce._cereRezervele, Voce._deDecodat, Voce.salt = again, near, came, salt


ENGLISH = {		# messages of the tuners of the house (retea.py) that the catalogues of 0.8.2 do not have yet: English, not Romanian, in every other language
	"Canalul nu are semnal. Verifică antena receptorului sau alege alt canal.": "The channel has no signal. Check the antenna of the receiver or choose another channel.",
	"OK încearcă din nou. GALBEN alege alt receptor.": "OK tries again. YELLOW chooses another receiver.",
	"Pe frecvența curentă": "On the current frequency",
	"Receptorul este în așteptare. Pornește-l și încearcă din nou.": "The receiver is in standby. Turn it on and try again.",
	"Receptorul nu trimite canalul. Verifică pe receptor dacă se vede canalul.": "The receiver does not send the channel. Check on the receiver whether it can be seen.",
	"Toate tunerele sunt ocupate. Alege alt receptor sau încearcă mai târziu.": "All the tuners are busy. Choose another receiver or try later.",
	"Tunerul receptorului e ocupat cu %s, de pe altă frecvență. VERDE mută receptorul pe canalul acesta.":
		"The tuner of the receiver is busy with %s, on another frequency. GREEN moves the receiver to this channel.",
	"Receptorul înregistrează %s, de pe altă frecvență. Alege alt receptor sau un canal de pe aceeași frecvență.":
		"The receiver records %s, on another frequency. Choose another receiver, or a channel of the same frequency.",
	"Receptorul nu are acum niciun tuner liber pentru canalul acesta. Alege alt receptor sau încearcă mai târziu.":
		"The receiver has no free tuner for this channel now. Choose another receiver or try later.",
}


def words(text):
	import builtins
	from Components.Language import language
	t = builtins._(text)
	return ENGLISH.get(text, t) if t == text and not (language.getLanguage() or "").startswith("ro") else t


def keep():
	"""The chosen receiver is written at once: a television may stop an application at any moment."""
	from Components.config import configfile
	from . import retea
	retea._ = words
	made = retea.Retea.rezerva

	def rezerva(self, url):
		made(self, url)
		configfile.save()
	retea.Retea.rezerva = rezerva


def busy(session):
	"""503 is the answer of a receiver without a free tuner for the channel. retea.py says so only when every tuner of it is taken, and the one for terrestrial nearly always is free:
	the person read "The receiver does not send the channel" and looked for the fault in the channel. In the same window
	GREEN moves the receiver to this channel; not while it records. Whether somebody watches there is known only to the person: the window names the channel."""
	from enigma import eActionMap
	from Components import HdsEcranNegru as E, HdsTunerRezerva as Z
	from . import retea
	made, reason, there = E._verdict, retea.cauza, {}
	general = words("Receptorul nu trimite canalul. Verifică pe receptor dacă se vede canalul.")

	def cauza(state, signal, box, ref):
		asked, now = retea.canal(ref), retea.canal(state.get("currservice_serviceref") or "")
		there.clear()
		if asked and now and asked[2:] != now[2:]:
			there.update(name=state.get("currservice_station") or "", records=str(state.get("isRecording")).lower() == "true")
		return reason(state, signal, box, ref)

	def verdict(code, d, *a, **k):
		v = made(code, d, *a, **k)
		there.pop("move", None)
		if ((v or {}).get("fapta") or {}).get("id") == "retea_reia" and general in v["text"] and d.get("rezerva") == Z.textDiagnostic(503):
			if there.get("records"):
				t = words("Receptorul înregistrează %s, de pe altă frecvență. Alege alt receptor sau un canal de pe aceeași frecvență.") % there["name"]
			elif there.get("name"):
				t = words("Tunerul receptorului e ocupat cu %s, de pe altă frecvență. VERDE mută receptorul pe canalul acesta.") % there["name"]
				there["move"] = str(d.get("ref") or "")
			else:
				t = words("Receptorul nu are acum niciun tuner liber pentru canalul acesta. Alege alt receptor sau încearcă mai târziu.")
			v["text"] = v["text"].replace(general, t)
		return v

	def green(code, flag):
		if code != 399 or flag != 0 or not there.get("move"):
			return 0
		from Screens.InfoBar import InfoBar
		bar = InfoBar.instance
		window = getattr(bar, "hdsEcranNegru", None) or getattr(E, "_STARE", {}).get("legatura")
		if session.current_dialog is not bar or not window or not window.vizibil or not retea.leaga.retea.ales:
			return 0
		ref, box = there.pop("move"), retea.leaga.retea.ales
		web = box.get("web") or box["ip"]

		def moved(answer):
			from enigma import eTimer
			timer = session.webos_moved = eTimer()		# its tuner needs a moment
			timer.callback.append(lambda: window.faFapta("retea_reia"))
			timer.start(1500, True)
		retea.leaga.retea.fir(lambda: retea.cere(web, "/web/zap?sRef=" + retea.quote(ref)), moved)
		return 1
	retea.cauza, E._verdict = cauza, verdict
	eActionMap.getInstance().bindAction("", -0x7FFFFFF1, green)
	session.webos_green = green


def radio_screen(session):
	"""The screen of a radio station hears from the kernel that another channel plays. A channel that the television plays by itself is not told to it (HdsAndroid, anunta), only
	when a list closes: a TV channel started from the web page, by a timer or by its number stayed under the screen of the radio, with its sound. So it is told after every start."""
	from enigma import eTimer
	nav, made = session.nav, session.nav._playService

	def told():
		from Screens.InfoBar import InfoBar
		link = getattr(InfoBar.instance, "hdsRadio", None)
		if link is None or nav.getCurrentService() is None:
			return
		screen = getattr(link, "_leg", link)
		if screen is not None:
			screen.laStart()
		else:
			link._revenire()		# not made yet: it is made at the first radio station
	timer = session.webos_radio_timer = eTimer()
	timer.callback.append(told)

	def _playService(ref, *a, **k):
		r = made(ref, *a, **k)
		if ref and (ref.getPath() or "").startswith(("tv:", "http")):
			timer.start(0, True)		# when Enigma2 has the new channel as its own
		return r
	nav._playService = _playService


def radio():
	"""The list of the radio stations opened empty the first time, and BLUE did not fill it: there are bouquets with stations (those of the television's tuner), no place in them is
	remembered yet, and the list takes the root it would have for the one it has."""
	from Screens.ChannelSelection import ChannelSelectionRadio as List
	made = List.restoreRoot

	def restoreRoot(self):
		if self.servicelist.getRoot() is None and not self.servicePath and self.hdsAreCanale(self.bouquet_root):
			from Components.config import config
			if not config.radio.lastroot.value:
				self.clearPath()
				self.enterPath(self.bouquet_root)
				self.rootChanged = False
				return
		made(self)
	List.restoreRoot = restoreRoot


def named():
	"""The information screen looks for the chip of a receiver and would say "emulator"."""
	from Components.About import About

	def getChipset(self):
		for line in self._readFile("/proc/cpuinfo").splitlines():
			if line.startswith("Hardware"):
				return "MediaTek " + line.partition(":")[2].strip().split("_")[0]
		return "LG webOS"
	About.getChipset = getChipset
	About.getEnigmaVersionString = About.getImageVersionString		# one number everywhere, that of the application


NEWS = "https://stb.hdsatelit.com/lg/version.json"		# {"version": "0.8.4", "page": "stb.hdsatelit.com/lg"}


def news(session):
	"""An application put through the Developer Mode of the television is not updated by its shop: once a day it asks our site for the number of the last version and says it once.
	Nothing is sent, nothing is installed by itself."""
	import json
	import threading
	import time
	import urllib.request
	from enigma import eTimer
	from Components.About import about
	told, asked, found = "/etc/enigma2/hds-lg-version", [0.0], []

	def number(text):
		m = re.match(r"(\d+)\.(\d+)\.(\d+)", str(text or ""))
		return tuple(map(int, m.groups())) if m else (0, 0, 0)

	def ask():
		try:
			with urllib.request.urlopen(urllib.request.Request(NEWS, headers={"User-Agent": "HD Satelit E2 LG"}), timeout=15) as r:
				found.append(json.loads(r.read(4096)))
		except (OSError, ValueError) as e:
			print("[HdsAndroid] the number of the last version: %s" % type(e).__name__)

	def tick():
		if found:
			answer = found.pop()
			new = answer.get("version") if isinstance(answer, dict) else ""
			try:
				with open(told) as f:
					last = f.read()
			except OSError:
				last = ""
			if number(new) > max(number(about.getImageVersionString()), number(last)):
				from Screens.MessageBox import MessageBox
				from Tools import Notifications
				Notifications.AddPopup(text="%s\nHD Satelit E2 %s\n%s" % (_("Este disponibilă o actualizare."), new, str(answer.get("page") or "stb.hdsatelit.com")[:80]), type=MessageBox.TYPE_INFO, timeout=20, id="WebosNews")
				try:
					with open(told, "w") as f:
						f.write(str(new) + "\n")
				except OSError:
					pass
		if time.monotonic() - asked[0] > 86400 or not asked[0]:
			asked[0] = time.monotonic()
			threading.Thread(target=ask, daemon=True).start()
	timer = session.webos_news_timer = eTimer()
	timer.callback.append(tick)
	timer.start(90000, False)		# long after the start, and after the first questions


def slim():
	"""Resting, Enigma2 gives back the memory that it does not need: another application is on the screen of the television."""
	from enigma import eTimer

	def give():
		import ctypes
		import gc
		gc.collect()
		try:
			ctypes.CDLL(None).malloc_trim(0)
		except Exception as e:
			print("[HdsAndroid] the memory is not given back: %r" % (e,))
	slim.timer = timer = eTimer()
	timer.callback.append(give)
	timer.start(4000, True)		# after the channel has stopped


def leave(quits):
	"""The application goes to the background (it may never come back) or is closed: the settings of the person are written first. True when Enigma2 ends."""
	from Components.config import configfile
	configfile.save()
	if not quits:
		slim()
	if quits:
		from enigma import quitMainloop
		quitMainloop(1)
	return quits


def returned():
	"""Back from another application, perhaps from the menu of the television where channels were searched: its list is read again. The page is a new one."""
	if voices.wait is not None:
		voices.wait[0] = None
	try:
		from . import lgtuner
		if lgtuner.start.tuner is not None:
			lgtuner.start.tuner.update()
	except Exception as e:
		print("[HdsAndroid] the list of the television: %r" % (e,))


def prepares(text):
	"""the line shown while a film waits before a voice that is not ready"""
	from Components import HdsFilmAvans
	from Components.Language import language
	if HdsFilmAvans.dublajul() is None:
		return text
	return "Preg\u0103tesc dublajul\u2026 %d s" if (language.getLanguage() or "").startswith("ro") else "Preparing the dubbing\u2026 %d s"


def failed(why):
	from Screens.MessageBox import MessageBox
	from Tools import Notifications
	print("[HdsAndroid] the television does not play this address: %s" % " ".join(why))
	Notifications.AddPopup(text=_("Canalul nu se poate reda pe acest receptor."), type=MessageBox.TYPE_ERROR, timeout=6, id="WebosMedia")


def nearest(wanted, languages):
	"""the language of the television ("ro-RO") among those of Enigma2 ("ro_RO"), or None: the same country first, then the same language"""
	wanted = (wanted or "").replace("_", "-").split("-")
	same = [x for x in languages if wanted[0] and x.split("_")[0].lower() == wanted[0].lower()]
	return next((x for x in same if x.split("_")[-1].upper() == wanted[-1].upper()), same[0] if same else None)


def ask_language(session, then):
	"""The first start of a receiver asks for the language; the application did not, and stayed in English. Once, before any other question, also after an update:
	the language of the television stands first and is marked, all is in English until one is chosen. then(): what waits for the answer."""
	if os.path.exists(ASKED) or os.environ.get("HDS_NIGHT"):
		return then()
	from enigma import eTimer
	from Components.Language import language
	from Screens.InfoBar import InfoBar
	from Screens.LanguageSelection import LanguageSelection
	from Tools import Notifications

	class FirstLanguage(LanguageSelection):
		def __init__(self, session):
			LanguageSelection.__init__(self, session)
			self.skinName = "LanguageSelection"
			self["key_blue"].setText("")

		def primaLimba(self):
			return nearest(os.environ.get("HDS_TV_LANGUAGE"), [x[0] for x in language.getLanguageList()]) or LanguageSelection.primaLimba(self)

		def limbiInstalate(self):
			"""nothing to delete yet"""

	def answered(*a):
		try:
			with open(ASKED, "w") as f:
				f.write(language.getLanguage() + "\n")
		except OSError as e:
			print("[HdsAndroid] the question of the language: %s" % e)
		then()
	timer = session.webos_language_timer = eTimer()

	def tick():
		if not visible[0] or session.current_dialog is not InfoBar.instance or Notifications.notifications or Notifications.current_notifications:
			return timer.start(1000, True)
		try:
			session.openWithCallback(answered, FirstLanguage)
		except Exception as e:
			print("[HdsAndroid] the question of the language: %r" % (e,))
			then()
	timer.callback.append(tick)
	timer.start(2000, True)


def window(session, send):
	"""Tells the page where the picture is: in a small window of the open screen (list, guide) or on all of it."""
	from enigma import eActionMap, ePoint, eSize, eTimer, eVideoWidget, getDesktop

	last = None

	def guide(dialog):
		"""the graphic guide has no window for the picture: one is made beside the description"""
		if hasattr(dialog, "webos_rect"):
			return dialog.webos_rect
		widgets = [getattr(dialog[key] if key in dialog else None, "instance", None) for key in ("emTitlu", "emOra", "emDescriere")]
		if not all(widgets):
			return None
		title, clock, body = widgets
		size, corner = body.size(), body.getAbsolutePosition()
		y, screen = title.getAbsolutePosition().y(), getDesktop(0).size()
		if size.width() < 960 or title.size().width() < 600 or clock.position().x() < 280:
			return None
		x = corner.x() + size.width() - 256
		for widget in (title, body):
			old = widget.size()
			widget.resize(eSize(old.width() - 280, old.height()))
		pos = clock.position()
		clock.move(ePoint(pos.x() - 280, pos.y()))
		dialog.webos_rect = (x, y + 2, 256, 144, screen.width(), screen.height())
		return dialog.webos_rect

	import sitecustomize
	started = [sitecustomize.finished]

	from time import monotonic
	pressed = [0.0]
	session.webos_keys = eActionMap.getInstance().bindAction("", -0x7FFFFFFF, lambda key, flag: pressed.__setitem__(0, monotonic()) or 0)

	def spare():
		"""what the start left for later, a slice at a time, only while nobody presses anything"""
		if sitecustomize.later:
			if monotonic() - pressed[0] > 2:
				name, work = sitecustomize.later[0]
				begun = monotonic()
				try:
					done = work(session)
				except Exception as e:
					print("[HdsAndroid] %s: %r" % (name, e))
					done = True
				if done:
					sitecustomize.later.pop(0)
				print("[HdsAndroid] after the start: %s %.0f ms, %s" % (name, (monotonic() - begun) * 1000, "done" if done else "more"))
			rest.start(700, True)
	rest = session.webos_rest_timer = eTimer()
	rest.callback.append(spare)

	turn = [0]

	def track():
		"""the sound track that Enigma2 plays, for a film that the television reads by itself"""
		service = session.nav.getCurrentService()
		tracks = service and service.audioTracks()
		now = (session.nav.getCurrentlyPlayingServiceReference(), tracks.getCurrentTrack()) if tracks and tracks.getNumberOfTracks() > 1 else None
		if now is not None and (told_sound[0] is None or now[1] != told_sound[0][1] or now[0] != told_sound[0][0]) and send("TRACK %d" % now[1]):
			told_sound[0] = now

	def update():
		nonlocal last
		turn[0] += 1
		if film[0] and turn[0] % 5 == 0:
			track()
		if visible[0] and started:
			started.pop()()
			rest.start(3000, True)
		dialog, rect = session.current_dialog, (0, 0, 0, 0, 0, 0)
		if dialog is not None and getattr(dialog, "shown", False):
			for item in list(getattr(dialog, "renderer", ())) + list(dialog.values()):
				widget = getattr(item, "instance", None)
				if isinstance(widget, eVideoWidget) and not getattr(item, "decoder", 0) and widget.isVisible():
					pos, size, screen = widget.getAbsolutePosition(), widget.size(), getDesktop(0).size()
					rect = (pos.x(), pos.y(), size.width(), size.height(), screen.width(), screen.height())
					break
			if not rect[2] and type(dialog).__name__ == "HdsGhidGrafic":
				rect = guide(dialog) or rect
		if rect != last and send("AREA %d %d %d %d %d %d" % rect):
			last = rect

	films(send)
	keep()
	try:
		busy(session)
	except Exception as e:
		print("[HdsAndroid] the reason of a receiver that refuses: %r" % (e,))
	named()
	if not DUBBING:
		try:
			silent()
		except Exception as e:
			print("[HdsAndroid] the voice stays: %r" % (e,))
	try:
		radio_screen(session)
		radio()
	except Exception as e:
		print("[HdsAndroid] the list of the radio: %r" % (e,))
	news(session)
	timer = session.webos_area_timer = eTimer()
	timer.callback.append(update)
	timer.start(100, False)

	def tuner():
		try:
			from . import lgtuner
			lgtuner.start(session)
		except Exception as e:
			print("[HdsAndroid] the tuner of the television: %r" % (e,))
	ask_language(session, tuner)
	try:
		from . import captions
		captions.start(session, lambda address: not film[0] and helped())
	except Exception as e:
		print("[HdsAndroid] the subtitles of the internet channels: %r" % (e,))
