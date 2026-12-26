# Modified by moneasoftware.com and hdsatelit.com, 2026
from .Screen import Screen
from Components.ServiceEventTracker import ServiceEventTracker
from Components.ActionMap import NumberActionMap
from Components.ConfigList import ConfigListScreen
from Components.ChoiceList import ChoiceList, ChoiceEntryComponent
from Components.config import config, ConfigSubsection, getConfigListEntry, ConfigNothing, ConfigSelection, ConfigOnOff, \
	ConfigElement, KEY_LEFT, KEY_RIGHT
from Components.MultiContent import MultiContentEntryText
from Components.Sources.List import List
from Components.Sources.Boolean import Boolean
from Components.SystemInfo import SystemInfo

from enigma import iPlayableService

from Tools.ISO639 import LanguageCodes
from Tools.BoundFunction import boundFunction
import re
FOCUS_CONFIG, FOCUS_STREAMS = list(range(2))


def _pistaActiva():
	"""Mark of the row currently running (5 field of the tuple from streams). Own text, not the "Running" msgid: that has the meaning
	of a running program or installation in other languages, while here it is the chosen track."""
	return _("Activă")


def _aceeasiSubtitrare(a, b):
	"""HDSatelit: same subtitle after the first 4 fields (type, pid, page, magazine/auxiliary
	page). Subtitle started automatically comes from getCachedSubtitle with 4 fields, list rows have 5, so
	the full comparison (==) never matched them: the running row was not marked, and OK on it did not stop it."""
	try:
		return bool(a) and bool(b) and len(a) >= 4 and len(b) >= 4 and tuple(a[:4]) == tuple(b[:4])
	except TypeError:
		return False


def _tineMinte(functie, *argumente):
	"""HDSatelit: what the user chooses manually here (audio track, left/stereo/right
	audio part, a subtitle or no subtitle) is remembered on the channel, forever, and takes precedence over preferences
	(Components/HdsPisteLimbi.py). Without the module (still missing from Components/Makefile.am) nothing is
	remembered."""
	try:
		from Components import HdsPisteLimbi
	except ImportError:
		return
	except Exception as e:
		print("[AudioSelection] Components/HdsPisteLimbi.py nu se poate incarca: %s" % e)
		return
	try:
		getattr(HdsPisteLimbi, functie)(*argumente)
	except Exception as e:
		print("[AudioSelection] alegerea nu s-a putut tine minte pe canal: %s" % e)
[PAGE_AUDIO, PAGE_SUBTITLES] = ["audio", "subtitles"]


def _film():
	"""Components/HdsSubtitrariFilm.py (subtitles from files next to the movie), or None."""
	try:
		from Components import HdsSubtitrariFilm
		return HdsSubtitrariFilm
	except ImportError:
		return None
	except Exception as e:
		print("[AudioSelection] Components/HdsSubtitrariFilm.py nu se poate incarca: %s" % e)
		return None


def _cautaSubtitrariInternet(session, **kwargs):
	"""Row "Search for subtitles on the internet" (0.3.2): subtitle downloading is in the image
	(Components/HdsSubtitrariInternet/ecrane.py), it is no longer a separate plugin with the WHERE_AUDIOMENU descriptor. It is called
	like a plugin (runPlugin: session=, servicelist=); the module loads only upon pressing."""
	from Components.HdsSubtitrariInternet.ecrane import cautaPeInternet
	cautaPeInternet(session)


def _potrivireSubtitrare(session, **kwargs):
	"""Row "Subtitle matching..." (subtitle from the internet on a TV channel or recording): matching bar above
	the image (Components/HdsSubtitrariInternet/ecrane.py)."""
	from Components.HdsSubtitrariInternet.ecrane import potrivire
	potrivire(session)


def _tv():
	"""Components/HdsSubtitrariInternet/tv.py (subtitles from the internet on TV channels and .ts recordings), or None."""
	try:
		from Components.HdsSubtitrariInternet import tv
		return tv
	except ImportError:
		return None
	except Exception as e:
		print("[AudioSelection] Components/HdsSubtitrariInternet/tv.py nu se poate incarca: %s" % e)
		return None


def _numeLimba(cod):
	"""Name of a subtitle language (translated), from the code in the service list („ron”, „ro”, „eng”)."""
	try:
		from Components import HdsPisteLimbi
		c = HdsPisteLimbi.limbaCanonica(cod)
		if c:
			return HdsPisteLimbi.numeLimba(c)
	except Exception:
		pass
	if cod in LanguageCodes:
		return LanguageCodes[cod][0]
	return cod


def limbaSubtitrare(tuplu, referinta=""):
	"""The declared language has priority. Only teletext without a language for a known service has a fallback.
	The identity is documented in HdsDvbIDate._cheieRef and HdsDvbILegare.cautaRef; the base delivered in
	data/hds-baza-pornire.jsonl.gz has for 283d:c00000:3fb:1 DVB subtitle deu and teletext 775 without language. There
	is no generic country field: we do not deduce the language from the channel name or satellite."""
	cod = str(tuplu[4] or "").strip() if len(tuplu) > 4 else ""
	if cod.lower() not in ("", "und", "unk", "unknown", "<unknown>", "<necunoscut>", "xxx", "---"):
		return cod
	if not tuplu or tuplu[0] != 1:
		return ""
	p = (referinta or "").split(":")
	try:
		if len(p) >= 11 and p[0] == "1" and not p[10] and tuple(int(v, 16) for v in p[3:7]) == (0x283D, 0x3FB, 1, 0xC00000):
			return "deu"
	except (TypeError, ValueError):
		pass
	return ""


# local ISO codes 639 (qaa-qtz): usually the original version of the broadcast; qad is audio description
_COD_LOCAL = re.compile(r"^q[a-t][a-z]$")
# audio track language when it is not a language: same tags as the web player (HdsWebControl/player.js, tv_web.py)
_SUNET_NEDEFINIT = frozenset(("", "und", "unk", "xxx", "---"))
_SUNET_DESCRIERE = frozenset(("qad", "nar"))
_SUNET_ORIGINAL = frozenset(("orig", "original", "originalton", "ov", "vo", "vos"))


def _limbaSunet(cod):
	"""Language label of an audio track, translated: language name („German”, not „German”), „Undefined” for und and empty
	code, „Audio description” for qad / nar (and the component text that says this, „Audiodeskription”),
	„Original language” for qaa-qtz and „Originalton”, „Other language” for mis."""
	c = (cod or "").strip()
	low = c.lower()
	if low in _SUNET_NEDEFINIT:
		return _("Nedefinită")
	if low in _SUNET_DESCRIERE:
		return _("Descriere audio")
	if low == "mis":
		return _("Altă limbă")
	if low in _SUNET_ORIGINAL or _COD_LOCAL.match(low):
		return _("Limba originală")
	try:
		from Components import HdsPisteLimbi
		if HdsPisteLimbi.esteDescriereAudio(c):
			return _("Descriere audio")
	except Exception:
		pass
	return _numeLimba(c)


# subtitle label by type from the service list (subtype_t, lib/service/servicemp3.h): text in the movie is „Text”,
# a file has the format name; an unknown type can no longer cause an index error
_ETICHETE_TIP = {1: "Text", 2: "SSA", 3: "ASS", 4: "SRT", 5: "VobSub", 6: "PGS", 7: "VTT", 8: "SUB", 9: "SUB",
	10: "MPL2", 11: "TMPlayer", 12: "SAMI", 13: "DVB", 14: "Teletext"}
# numbers of files next to the movie in the service list (Components/HdsSubtitrariFilm.py, INDEX_FISIER)
_PRIMUL_FISIER = 100
# row at the end of the subtitle list for a movie: „Choose another file…” (file browser)
ALEGE_FISIER = "alege-fisier"
# delay steps: OK on the row changes them (0,1 s -> 1 s -> 10 s); 1 and 3 keys move by 1 s
_PASI_INTARZIERE = (100, 1000, 10000)


def _setariSunet():
	"""Components/HdsSetariSunet.py (track delay on channel), or None."""
	try:
		from Components import HdsSetariSunet
		return HdsSetariSunet
	except Exception as e:
		print("[AudioSelection] Components/HdsSetariSunet.py nu se poate incarca: %s" % e)
		return None


def _downmixAcum(nume, rezerva):
	"""what the driver is doing now (Components/AVSwitch.downmixAcum), otherwise the row value"""
	try:
		from Components.AVSwitch import downmixAcum
		v = downmixAcum(nume)
	except Exception:
		v = None
	return rezerva if v is None else v


class _ConfigIntarziere(ConfigElement):
	"""Subtitle delay for the movie currently playing (ms): left/right moves it by the chosen step, OK changes the step.
	Not saved in settings: it is remembered per movie (Components/HdsSubtitrariFilm.py)."""

	def __init__(self, ms, pas=100, maxim=600000):
		ConfigElement.__init__(self)
		self._value = int(ms)
		self.default = 0
		self.pas = pas if pas in _PASI_INTARZIERE else 100
		self.maxim = maxim
		self.save_disabled = True

	def handleKey(self, key):
		if key == KEY_LEFT:
			self.value = max(-self.maxim, self._value - self.pas)
		elif key == KEY_RIGHT:
			self.value = min(self.maxim, self._value + self.pas)

	def schimbaPasul(self):
		i = _PASI_INTARZIERE.index(self.pas) if self.pas in _PASI_INTARZIERE else 0
		self.pas = _PASI_INTARZIERE[(i + 1) % len(_PASI_INTARZIERE)]

	def getText(self):
		f = _film()
		if f is None:
			return "%d ms" % self._value
		return _("%s (pas %s)") % (f.textIntarziere(self._value), f.textIntarziere(self.pas).lstrip("+"))

	def getMulti(self, selected):
		return ("text", self.getText())

# HDSatelit: the first row in the subtitle list
# (SUB key) is „No subtitles”, with the same text as the 3 page and /tracks in web. OK on it stops the subtitle and remembers
# the choice on the channel (HdsPisteLimbi, like the „No subtitles” choice from the 3 page). The row has this mark
# instead of the tuple, which getSubtitleList never gives.
FARA_SUBTITRARI = "fara-subtitrari"
# SUB1912A (Eduard 18.12 19:57): the row "Translated into <language>" under the subtitle tracks; OK turns the
# translation of the text subtitles on or off on this channel (Components/HdsTraducereSubtitrari.comutaPeCanal)
RAND_TRADUCERE = "traducere-subtitrari"
# how many WHERE_AUDIOMENU plugins receive a row in the screen (the image's "Search for subtitles on the internet" row, from 0.3.2, is
# not a plugin and is not counted)
_MAX_PLUGINURI = 3

class AudioSelection(Screen, ConfigListScreen):
	def __init__(self, session, infobar=None, page=PAGE_AUDIO):
		Screen.__init__(self, session)

		self["streams"] = List([])
		self["key_red"] = Boolean(False)
		self["key_green"] = Boolean(False)
		self["key_yellow"] = Boolean(True)
		self["key_blue"] = Boolean(False)
		
		ConfigListScreen.__init__(self, [])
		self.infobar = infobar or getattr(self.session, "infobar", None)

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evUpdatedInfo: self.__updatedInfo
			})
		self.cached_subtitle_checked = False
		self.__selected_subtitle = None
        
		self["actions"] = NumberActionMap(["ColorActions", "SetupActions", "DirectionActions"],
		{
			"red": self.keyRed,
			"green": self.keyGreen,
			"yellow": self.keyYellow,
			"blue": self.keyBlue,
			"ok": self.keyOk,
			"cancel": self.cancel,
			"up": self.keyUp,
			"down": self.keyDown,
			"1": self.keyNumberGlobal,
			"2": self.keyNumberGlobal,
			"3": self.keyNumberGlobal,
			"4": self.keyNumberGlobal,
			"5": self.keyNumberGlobal,
			"6": self.keyNumberGlobal,
			"7": self.keyNumberGlobal,
			"8": self.keyNumberGlobal,
			"9": self.keyNumberGlobal,
		}, -2)

		self.settings = ConfigSubsection()
		choicelist = [(PAGE_AUDIO,_("audio tracks")), (PAGE_SUBTITLES,_("Subtitles"))]
		self.settings.menupage = ConfigSelection(choices = choicelist, default=page)
		self.colorRows = {}
		self.pluginRow = None
		self.onLayoutFinish.append(self.__layoutFinished)

	def __layoutFinished(self):
		self["config"].instance.setSelectionEnable(False)
		self.focus = FOCUS_STREAMS
		self.settings.menupage.addNotifier(self.fillList)

	def fillList(self, arg=None):
		streams = []
		conflist = []
		selectedidx = 0
		# HDSatelit: colored key -> its row (red AC3 downmix, green channel, yellow menu, blue
		# plugin), remembered when the list is created; before it was the fixed position 0-3, which the DTS row moved
		self.colorRows = {}
		self.pluginRow = None
		self.randIntarziere = None

		if self.settings.menupage.getValue() == PAGE_AUDIO:
			self.setTitle(_("Select audio track"))
			service = self.session.nav.getCurrentService()
			from Components.HdsPisteLimbi import audioTracks
			self.audioTracks = audio = audioTracks(service)
			n = audio and audio.getNumberOfTracks() or 0
			if SystemInfo["CanDownmixAC3"]:
				self.settings.downmix = ConfigOnOff(default=_downmixAcum("ac3", config.av.downmix_ac3.value))
				self.settings.downmix.addNotifier(self.changeAC3Downmix, initial_call = False)
				self.colorRows[0] = len(conflist)
				eticheta, ajutor = "AC3 downmix", None
				if SystemInfo.get("HdsDolbyComun"):
					from Components.HdsSunet import randDolby
					eticheta, ajutor = randDolby()
				conflist.append(getConfigListEntry(_(eticheta), self.settings.downmix, _(ajutor) if ajutor else ""))
				self["key_red"].setBoolean(True)

			# DTS downmix, like in the newer enigma2, without the colored key
			if SystemInfo.get("CanDownmixDTS"):
				self.settings.downmix_dts = ConfigOnOff(default=_downmixAcum("dts", config.av.downmix_dts.value))
				self.settings.downmix_dts.addNotifier(self.changeDTSDownmix, initial_call = False)
				conflist.append(getConfigListEntry(_("DTS downmix"), self.settings.downmix_dts))

			if n > 0:
				self.audioChannel = service.audioChannel()
				if self.audioChannel:
					choicelist = [("0",_("left")), ("1",_("stereo")), ("2", _("right"))]
					self.settings.channelmode = ConfigSelection(choices = choicelist, default = str(self.audioChannel.getCurrentChannel()))
					self.settings.channelmode.addNotifier(self.changeMode, initial_call = False)
					self.colorRows[1] = len(conflist)
					conflist.append(getConfigListEntry(_("Channel"), self.settings.channelmode))
					self["key_green"].setBoolean(True)
				else:
					conflist.append(('',))
					self["key_green"].setBoolean(False)
				# HDSatelit: delay of the current track on the current channel, added to the output's
				# (Components/HdsSetariSunet.py); only with a board that receives it and on a DVB channel
				s = _setariSunet() if SystemInfo.get("HdsSunetIntarziere") else None
				pista = s.intarzierePista() if s is not None else None
				if pista is not None:
					self.settings.hds_intarziere_pista = ConfigSelection(choices=s.alegeriPista(), default=str(pista["ms"]))
					self.settings.hds_intarziere_pista.addNotifier(self.changeIntarzierePista, initial_call=False)
					conflist.append(getConfigListEntry(_(s.ETICHETA_PISTA), self.settings.hds_intarziere_pista))
				selectedAudio = self.audioTracks.getCurrentTrack()
				for x in range(n):
					number = str(x + 1)
					i = audio.getTrackInfo(x)
					from Components.HdsPisteLimbi import limbaAudio
					languages = limbaAudio(service, x, i.getLanguage()).split('/')
					description = i.getDescription() or _("<unknown>")
					selected = ""
					language = ""

					if selectedAudio == x:
						selected = _pistaActiva()
						selectedidx = x

					# HDSatelit: names of translated languages, like for subtitles; codes that are not a language with their label
					language = " / ".join(_limbaSunet(lang) for lang in languages)

					streams.append((x, "", number, description, language, selected))

			else:
				streams = []
				conflist.append(('',))
				self["key_green"].setBoolean(False)

		elif self.settings.menupage.getValue() == PAGE_SUBTITLES:
			self.setTitle(_("Subtitle selection"))
			self["key_red"].setBoolean(False)
			self["key_green"].setBoolean(False)
			# for a movie from a file: delay, encoding (text file), and frames per second (MicroDVD), for this movie
			self.randIntarziere = None
			film = _film()
			stare = film.stare(self.session) if film is not None else {"film": False}
			self.laFilm = bool(stare["film"])
			self.canalIntarziere = None
			if not self.laFilm:
				from Components import HdsSubtitrariCanal
				nativ = HdsSubtitrariCanal.stare(self.session)
				if nativ["disponibil"]:
					self.canalIntarziere = nativ["cheie"]
					self.settings.intarziere = _ConfigIntarziere(nativ["ms"], getattr(self, "pasIntarziere", 100), HdsSubtitrariCanal.MAXIM)
					self.settings.intarziere.addNotifier(self.changeIntarziere, initial_call=False)
					self.randIntarziere = len(conflist)
					conflist.append(getConfigListEntry(_("Întârzierea subtitrării"), self.settings.intarziere,
						_("DVB/teletext, pe acest canal. Plus întârzie, minus grăbește cât permite sosirea subtitrării. Se ține minte. Filmul, traducerea și sunetul au reglaje separate.")))
			if stare["film"]:
				self.settings.intarziere = _ConfigIntarziere(stare["intarziere_ms"], getattr(self, "pasIntarziere", 100))
				self.settings.intarziere.addNotifier(self.changeIntarziere, initial_call=False)
				self.randIntarziere = len(conflist)
				conflist.append(getConfigListEntry(_("Întârzierea subtitrării"), self.settings.intarziere))
				if stare["e_text"]:
					alegeri = []
					for cod, text in film.CODARI:
						if cod == film.CODARE_AUTO and stare["codare_gasita"]:
							alegeri.append((cod, "%s: %s" % (_(text), _(film.numeCodare(stare["codare_gasita"])))))
						else:
							alegeri.append((cod, _(text)))
					self.settings.codare = ConfigSelection(choices=alegeri, default=stare["codare"])
					self.settings.codare.addNotifier(self.changeCodare, initial_call=False)
					eticheta = _("Codarea (pare greșită)") if stare["mesaj"] else _("Codarea")
					conflist.append(getConfigListEntry(eticheta, self.settings.codare))
				if stare["e_microdvd"]:
					self.settings.fps = ConfigSelection(choices=[(c, _(t)) for c, t in film.FPS_ALEGERI], default=stare["fps"])
					self.settings.fps.addNotifier(self.changeFps, initial_call=False)
					conflist.append(getConfigListEntry(_("Cadre pe secundă"), self.settings.fps))
			# on a TV channel with image or a .ts recording: internet search (bottom row) and, with an internet
			# subtitle started, matching it (Components/HdsSubtitrariInternet/tv.py)
			self.laTv = False
			self.potrivireTv = False
			tv = _tv() if not stare["film"] else None
			if tv is not None:
				try:
					self.laTv = tv.peServiciuDvb()
					self.potrivireTv = self.laTv and tv.activ(self.session)
				except Exception as e:
					print("[AudioSelection] subtitrarea de pe internet: %s" % e)
			if self.potrivireTv:
				from Components.HdsSubtitrariInternet.ecrane import RandTv
				sesiune = self.session

				def _replica():
					st = tv.stare(sesiune)
					return "%s  %s" % (st.get("pozitie_text") or "", (st.get("replica") or "").replace("\n", " / ")[:28])
				self.settings.hds_replica = RandTv(_replica, lambda: tv.salt(sesiune, -1), lambda: tv.salt(sesiune, 1))
				conflist.append(getConfigListEntry(_("Replica: < dinainte, următoarea >"), self.settings.hds_replica))
				self.settings.hds_reclama = RandTv(lambda: _("ceasul stă") if tv.stare(sesiune).get("reclama") else _("ceasul merge"),
					lambda: tv.reclama(sesiune), lambda: tv.reclama(sesiune))
				conflist.append(getConfigListEntry(_("Reclamă"), self.settings.hds_reclama))
			if not stare["film"]:
				# channels: empty rows below their tracks remain (previous layout); for movies, the settings above
				while len(conflist) < 2:
					conflist.append(('',))

			if self.subtitlesEnabled():
				sel = getattr(self.infobar, "selected_subtitle", None)
			else:
				sel = None

			# first row: „No subtitles” (see FARA_SUBTITRARI), started when no subtitle is running
			vorbire = getattr(self.infobar, "hdsVorbire", None)
			vorbire_activa = False
			if vorbire is not None:
				from Components.HdsVorbireTV import selectata
				vorbire_activa = selectata(self.infobar)
			streams.append((FARA_SUBTITRARI, "", "", _("Fără subtitrări"), "", "" if sel or vorbire_activa else _pistaActiva()))
			if vorbire is not None or getattr(self.infobar, "hdsPistePornire", None):
				streams.append(("din-vorbire", "", "", _("Din vorbire (tradus)"), "", _pistaActiva() if vorbire_activa else ""))
				if vorbire_activa:
					selectedidx = 1
			idx = len(streams)

			subtitlelist = self.getSubtitleList()
			try:
				referinta = self.session.nav.getCurrentlyPlayingServiceReference().toString()
			except Exception:
				referinta = ""

			if len(subtitlelist):
				for x in subtitlelist:
					number = str(x[1])
					description = "?"
					language = _("<unknown>")
					selected = ""

					if sel and _aceeasiSubtitrare(x, sel):
						selected = _pistaActiva()
						selectedidx = idx
					
					cod_limba = limbaSubtitrare(x, referinta)
					if cod_limba:
						language = _numeLimba(cod_limba) or language
					if len(x) > 5 and x[5] == 2:
						language = "%s, %s" % (language, _("numai replicile în altă limbă"))
					elif len(x) > 5 and x[5]:
						language = _("%s, pentru surzi") % language

					if x[0] == 0:
						description = "DVB"
						number = "%x" % (x[1])

					elif x[0] == 1:
						description = "TTX"
						number = "%x%02x" % (x[3],x[2])

					elif x[0] == 2:
						description = _ETICHETE_TIP.get(x[2], _("<unknown>"))
						number = str(x[1] + 1)	# track from the movie, counted from 1 (as in web)
						if x[2] == 14:
							# a teletext page: page number, as on satellite channels
							number = ""
							description = "Teletext %d%02x" % ((x[3] >> 8) or 8, x[3] & 0xFF)
						elif x[1] >= _PRIMUL_FISIER:
							# a file next to the movie: format and short name; without number (100, 101 say nothing)
							number = ""
							if len(x) > 6 and x[6]:
								# only the part that distinguishes files („ro.forced.srt”), not the movie name
								description = "%s  %s" % (description, film.numeAfisat(x[6], stare.get("nume", ""),
									bool(x[4] and x[4] != "und")))

					streams.append((x, "", number, description, language, selected))
					idx += 1
				# a text subtitle can be translated: the switch is here, one OK away (not only in the menu)
				try:
					from Components import HdsTraducereSubtitrari as T
					streams.append((RAND_TRADUCERE, "", "", T.textRandTradusa(), "",
						_pistaActiva() if T.traducereActivaAici() else ""))
				except Exception as e:
					print("[AudioSelection] translation row: %s" % e.__class__.__name__)
			# without subtitles on the channel, only the „No subtitles” row remains (previously the list was empty)
			if self.randIntarziere is not None:
				streams.append((ALEGE_FISIER, "", "", _("Alege alt fișier…"), "", ""))

		self.colorRows[2] = len(conflist)
		conflist.append(getConfigListEntry(_("Menu"), self.settings.menupage))

		from Components.PluginComponent import plugins
		from Plugins.Plugin import PluginDescriptor
		
		# WHERE_AUDIOMENU plugins: one row each (at most _MAX_PLUGINURI), blue key on the first one. A descriptor can say
		# on which page it makes sense (hdsPagina = "audio" / "subtitles") and that it only works for a movie from a file
		# (hdsNumaiFilm); without these fields it appears everywhere, as before. In the movie player (without runPlugin in the bar)
		# the plugin is called directly, with the session, as InfoBarPlugins.runPlugin.
		self.pluginRows = {}
		pagina = self.settings.menupage.getValue()
		if pagina == PAGE_AUDIO:
			try:
				from Components import HdsSoftwareVideo
				software = HdsSoftwareVideo.state(self.session)
				if software.get("remembered") or software.get("active"):
					def resetSoftware(session, **kwargs):
						HdsSoftwareVideo.choose(session, "reset")
					self.pluginRows[len(conflist)] = resetSoftware
					conflist.append(getConfigListEntry(_("Ask again for software decoding on this channel"), ConfigNothing()))
			except Exception as error:
				print("[AudioSelection] software video: %s" % type(error).__name__)
		laFilm = getattr(self, "laFilm", False) if pagina == PAGE_SUBTITLES else False
		laTv = getattr(self, "laTv", False) if pagina == PAGE_SUBTITLES else False
		# 0.3.2: "Search for subtitles on the internet" (subtitle downloading, in the image, not plugin) is the first row
		# instead of plugins, only on the subtitle page, for a movie from a file, on a TV channel with image, and for a .ts
		# recording; blue key on it. It is called like a plugin (runPlugin). With an internet subtitle started on the
		# channel, after it "Subtitle matching..." (matching bar).
		if laFilm or laTv:
			self["key_blue"].setBoolean(True)
			self.colorRows[3] = self.pluginRow = len(conflist)
			self.pluginRows[len(conflist)] = _cautaSubtitrariInternet
			conflist.append(getConfigListEntry(_("Caută subtitrări pe internet"), ConfigNothing()))
		if laTv and getattr(self, "potrivireTv", False):
			self.pluginRows[len(conflist)] = _potrivireSubtitrare
			conflist.append(getConfigListEntry(_("Potrivirea subtitrării…"), ConfigNothing()))
		for p in plugins.getPlugins(where=PluginDescriptor.WHERE_AUDIOMENU)[:_MAX_PLUGINURI]:
			# descriptor of the old HdsSubtitleDownloader plugin, left on a receiver that installed it from the feed (opkg does not remove
			# it automatically), would duplicate the row above
			if (getattr(p, "path", None) or "").rstrip("/").endswith("/Extensions/HdsSubtitleDownloader"):
				continue
			if getattr(p, "hdsPagina", None) not in (None, pagina):
				continue
			if getattr(p, "hdsNumaiFilm", False) and not laFilm:
				continue
			if self.pluginRow is None:
				self["key_blue"].setBoolean(True)
				self.colorRows[3] = self.pluginRow = len(conflist)
			self.pluginRows[len(conflist)] = p
			conflist.append(getConfigListEntry(p.name, ConfigNothing()))
		if self.pluginRow is None:
			self["key_blue"].setBoolean(False)

		self["config"].list = conflist
		self["config"].l.setList(conflist)
		# AS542: our rows, as objects: a plugin can put rows among them (AudioDelayPatch puts Sync Delay before
		# Menu), and keys look for the remembered rows by object, not by position
		self._hdsRanduriImagine = list(conflist)

		self["streams"].list = streams
		self["streams"].setIndex(selectedidx)

	def __updatedInfo(self):
		self.fillList()

	def getSubtitleList(self):
		# The external player can provide only audio. The list belongs to its subtitle
		# interface, not another service found in the session.
		getSubtitle = getattr(self.infobar, "getCurrentServiceSubtitle", None)
		if not callable(getSubtitle):
			return []
		s = getSubtitle()
		getList = getattr(s, "getSubtitleList", None)
		return (getList() or []) if callable(getList) else []

	def subtitlesEnabled(self):
		# API1 (0.8.0): plugin players (TVGardenPlayer) open the audio list without subtitles_enabled: then the subtitle is
		# stopped, not an interface crash (4 receivers, JRN1)
		if not getattr(self.infobar, "subtitles_enabled", False):
			return False
		try:
			from Components.HdsPisteLimbi import ascunsaAcum
			return not ascunsaAcum()		# SPS2112A: read only by the voice: for the person the subtitles are off
		except Exception:
			return True

	def enableSubtitle(self, subtitles):
		if self.infobar is None:
			return
		if not hasattr(self.infobar, "subtitles_enabled"):
			self.infobar.subtitles_enabled = False
		if subtitles and self.infobar.subtitles_enabled and _aceeasiSubtitrare(getattr(self.infobar, "selected_subtitle", None), subtitles):
			return
		if subtitles or self.infobar.subtitles_enabled:
			self.infobar.subtitles_enabled = False
		self.infobar.selected_subtitle = subtitles
		if subtitles:
			self.infobar.subtitles_enabled = True

	def changeAC3Downmix(self, downmix):
		# sets the value, switches the output to Manual if it was on Automatic, one write, saves (Components/AVSwitch.py)
		from Components.AVSwitch import setDownmix
		setDownmix("ac3", bool(downmix.getValue()))

	def changeDTSDownmix(self, downmix):
		from Components.AVSwitch import setDownmix
		setDownmix("dts", bool(downmix.getValue()))

	def hasConfigPart(self):
		"""the current row has a setting (it is not an empty row put just to maintain the layout)"""
		current = self["config"].getCurrent()
		return current is not None and len(current) > 1

	def changeMode(self, mode):
		if mode is not None and self.audioChannel:
			self.audioChannel.selectChannel(int(mode.getValue()))
			_tineMinte("noteazaParteDeMana", self.session)

	def changeIntarzierePista(self, element):
		s = _setariSunet()
		if s is not None:
			s.seteazaIntarzierePista(int(element.value))

	def changeIntarziere(self, element):
		if getattr(self, "canalIntarziere", None):
			from Components import HdsSubtitrariCanal
			if not HdsSubtitrariCanal.alege(self.session, int(element.value), self.canalIntarziere):
				self.fillList()
			return
		f = _film()
		if f is not None:
			reusit, ms = f.alegeIntarziere(ms=element.value)
			if not reusit:
				element._value = ms

	def changeCodare(self, element):
		f = _film()
		if f is not None:
			f.alegeCodare(element.value)

	def changeFps(self, element):
		f = _film()
		if f is not None:
			f.alegeFps(element.value)

	def _peIntarziere(self):
		return (self.focus == FOCUS_CONFIG and getattr(self, "randIntarziere", None) is not None and
			self["config"].getCurrentIndex() == self.randIntarziere)

	def alegeFisier(self):
		"""„Choose another file…”: file browser in the movie folder; the chosen file enters the list and starts."""
		from Screens.HdsSubtitrariFilm import HdsAlegeSubtitrare
		dosar = None
		try:
			import os
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			dosar = os.path.dirname(ref.getPath()) if ref is not None else None
		except Exception:
			dosar = None
		self.session.openWithCallback(self.__fisierAles, HdsAlegeSubtitrare, dosar)

	def __fisierAles(self, ales=None):
		"""`ales`: (path, number in service list) from the browser, which already added the file; None = back."""
		f = _film()
		if not ales or f is None:
			return
		cale, numar = ales
		tuplu = f.tupluPentru(numar)
		if tuplu:
			self.enableSubtitle(tuplu)
			_tineMinte("noteazaSubtitrare", self.session, tuplu)
		self.close(0)

	def changeAudio(self, audio):
		try:
			track = int(audio)
		except (TypeError, ValueError, OverflowError):
			# A plugin may pass its own stream key through to the native selector.
			return
		if 0 <= track < self.audioTracks.getNumberOfTracks():
			self.audioTracks.selectTrack(track)
			try:
				from Components import HdsSunet
				HdsSunet.laSchimbareaPistei(self.session.nav.getCurrentService())
			except Exception as err:
				print("[AudioSelection] iesirea Dolby dupa pista: %s" % err)
			s = _setariSunet()
			if s is not None:
				s.laSchimbareaPistei()   # Apply the delay after the new track starts.

	def keyLeft(self):
		if self.focus == FOCUS_CONFIG:
			if self.hasConfigPart():
				ConfigListScreen.keyLeft(self)
		elif self.focus == FOCUS_STREAMS:
			self["streams"].setIndex(0)

	def runPlugin(self, p):
		if hasattr(self.infobar, "runPlugin"):
			self.infobar.runPlugin(p)
		else:
			p(session=self.session)

	def _hdsPozitieAlNoastra(self, i):
		"""AS542: position in the list made by fillList of row i from the current list; None when the row is put by a plugin.
		When none of our rows are recognized anymore (list rebuilt by someone else), the position remains i, as before."""
		lista = self["config"].getList() or []
		ale_noastre = getattr(self, "_hdsRanduriImagine", None) or []
		if not 0 <= i < len(lista):
			return None
		for j, rand in enumerate(ale_noastre):
			if rand is lista[i]:
				return j
		if not any(rand is x for rand in ale_noastre for x in lista):
			return i
		return None

	def _hdsPozitieAcum(self, j):
		"""AS542: current position of row j from the list made by fillList (rows put by plugins can move it)."""
		if j is None:
			return None
		lista = self["config"].getList() or []
		ale_noastre = getattr(self, "_hdsRanduriImagine", None) or []
		if 0 <= j < len(ale_noastre):
			for i, rand in enumerate(lista):
				if rand is ale_noastre[j]:
					return i
		return j

	def _hdsFunctieRand(self, i):
		"""AS542: function of a row put in the list by a plugin, in the manner of other images (getConfigListEntry(name,
		element, function)); our rows have only the name and element."""
		try:
			rand = (self["config"].getList() or [])[i]
		except (IndexError, TypeError):
			return None
		if len(rand) > 2 and callable(rand[2]):
			return rand[2]
		return None

	def _hdsPrimaFunctie(self):
		"""AS542: first row put by a plugin with its function, or None."""
		return next((i for i in range(len(self["config"].getList() or [])) if self._hdsFunctieRand(i) is not None), None)

	def keyRight(self, config = False):
		if config or self.focus == FOCUS_CONFIG:
			i = self["config"].getCurrentIndex()
			j = self._hdsPozitieAlNoastra(i)
			p = getattr(self, "pluginRows", {}).get(j) if j is not None else None
			f = self._hdsFunctieRand(i) if p is None else None
			if p is not None:
				self.runPlugin(p)
			elif f is not None:
				# AS542: row put by a plugin with its function (e.g., Sync Delay of AudioDelayPatch)
				f()
			elif self.hasConfigPart():
				ConfigListScreen.keyRight(self)
		if self.focus == FOCUS_STREAMS and self["streams"].count() and config == False:
			self["streams"].setIndex(self["streams"].count()-1)

	def keyRed(self):
		if self["key_red"].getBoolean():
			self.colorkey(0)

	def keyGreen(self):
		if self["key_green"].getBoolean():
			self.colorkey(1)

	def keyYellow(self):
		if self["key_yellow"].getBoolean():
			self.colorkey(2)

	def keyBlue(self):
		# AS542: blue works even without the image's blue row, when a plugin has put a row with its function in the list
		if self["key_blue"].getBoolean() or self._hdsPrimaFunctie() is not None:
			self.colorkey(3)

	def colorkey(self, idx):
		lista = self["config"].getList() or []
		row = self._hdsPozitieAcum(self.colorRows.get(idx))
		if idx == 2 and not (row is not None and 0 <= row < len(lista) and len(lista[row]) > 1
				and lista[row][1] is self.settings.menupage):
			# AS542: Menu row after element, when the remembered position is no longer its own
			row = next((i for i, rand in enumerate(lista) if len(rand) > 1 and rand[1] is self.settings.menupage), row)
		elif idx == 3 and row is None:
			# AS542: without the image's blue row, blue works on the first row put by a plugin with its function
			row = self._hdsPrimaFunctie()
		if row is None:
			return
		self["config"].setCurrentIndex(row)
		self.keyRight(True)

	def keyUp(self):
		if self.focus == FOCUS_CONFIG:
			self["config"].instance.moveSelection(self["config"].instance.moveUp)
		elif self.focus == FOCUS_STREAMS:
			if self["streams"].getIndex() == 0:
				self["config"].instance.setSelectionEnable(True)
				self["streams"].style = "notselected"
				self["config"].setCurrentIndex(len(self["config"].getList())-1)
				self.focus = FOCUS_CONFIG
			else:
				self["streams"].selectPrevious()

	def hdsJosOcupat(self):
		"""Components/HdsSagetiButoane.py: from the last setting DOWN goes to the tracks, not to the coloured buttons"""
		return self.focus == FOCUS_CONFIG

	def keyDown(self):
		if self.focus == FOCUS_CONFIG:
			if self["config"].getCurrentIndex() < len(self["config"].getList())-1:
				self["config"].instance.moveSelection(self["config"].instance.moveDown)
			else:
				self["config"].instance.setSelectionEnable(False)
				self["streams"].style = "default"
				self.focus = FOCUS_STREAMS
		elif self.focus == FOCUS_STREAMS:
			self["streams"].selectNext()

	def keyNumberGlobal(self, number):
		if self._peIntarziere() and number in (1, 3):
			# delay row: 1 = one second earlier, 3 = one second later
			e = self.settings.intarziere
			e.value = max(-e.maxim, min(e.maxim, e.value + (1000 if number == 3 else -1000)))
			self["config"].invalidateCurrent()
			return
		# row displaying the pressed number (movie tracks are numbered from 1, after "No subtitles");
		# without such a row (channels: hex pids), the n-th row, as before (1 = "No subtitles")
		randuri = self["streams"].list
		for i, rand in enumerate(randuri):
			if rand[2] == str(number):
				self["streams"].setIndex(i)
				self.keyOk()
				return
		if number <= len(randuri):
			self["streams"].setIndex(number - 1)
			self.keyOk()

	def keyOk(self):
		if self.focus == FOCUS_STREAMS and self["streams"].list:
			cur = self["streams"].getCurrent()
			if self.settings.menupage.getValue() == PAGE_AUDIO and cur[0] is not None:
				self.changeAudio(cur[0])
				# Plugins need the original key, but channel memory uses native track indices.
				try:
					pista = int(cur[0])
				except (TypeError, ValueError, OverflowError):
					pista = None
				if pista is not None and pista >= 0:
					_tineMinte("noteazaAudio", self.session, pista)
				self.__updatedInfo()
			if self.settings.menupage.getValue() == PAGE_SUBTITLES and cur[0] == ALEGE_FISIER:
				self.alegeFisier()
				return
			if self.settings.menupage.getValue() == PAGE_SUBTITLES and cur[0] == RAND_TRADUCERE:
				self.comutaTraducerea()
				return
			if self.settings.menupage.getValue() == PAGE_SUBTITLES and cur[0] == "din-vorbire":
				from Components.HdsVorbireTV import alege
				if not alege(self.infobar):
					from Screens.MessageBox import MessageBox
					self.session.open(MessageBox, _("Nu am putut porni subtitrarea din vorbire. Încearcă din nou."), MessageBox.TYPE_INFO, timeout=3)
					return
				from Components import HdsVorbire
				if HdsVorbire.initConfig().recunoastere.value == "internet" and not any(HdsVorbire.cheiPuse().values()):
					from Screens.HdsVorbire import HdsVorbire as EcranVorbire
					self.session.openWithCallback(lambda *args: self.close(), EcranVorbire)
					return
				self.close()
				return
			if self.settings.menupage.getValue() == PAGE_SUBTITLES and cur[0] == FARA_SUBTITRARI:
				# "No subtitles": disabled and remembered on the channel, even when it was already disabled (like page 3)
				self.enableSubtitle(None)
				_tineMinte("noteazaSubtitrare", self.session, None)
				self.__updatedInfo()
			elif self.settings.menupage.getValue() == PAGE_SUBTITLES and cur[0] is not None:
				if self.subtitlesEnabled() and _aceeasiSubtitrare(getattr(self.infobar, "selected_subtitle", None), cur[0]):
					self.enableSubtitle(None)
					_tineMinte("noteazaSubtitrare", self.session, None)
					selectedidx = self["streams"].getIndex()
					self.__updatedInfo()
					self["streams"].setIndex(selectedidx)
				else:
					self.enableSubtitle(cur[0])
					_tineMinte("noteazaSubtitrare", self.session, cur[0])
					self.__updatedInfo()
			self.close(0)
		elif self._peIntarziere():
			self.settings.intarziere.schimbaPasul()
			self.pasIntarziere = self.settings.intarziere.pas
			self["config"].invalidateCurrent()
		elif self.focus == FOCUS_CONFIG:
			self.keyRight()

	def comutaTraducerea(self):
		"""SUB1912A: OK on "Translated into ...": on/off on this channel; without a ready service, the settings of the
		translation open (the row shows the new state when the screen comes back)"""
		from Components import HdsTraducereSubtitrari as T
		index = self["streams"].getIndex()
		if T.comutaPeCanal() == T.STARE_CONFIGURARE:
			from Screens.HdsTraducereSubtitrari import HdsTraducereSubtitrari as EcranTraducere
			self.session.openWithCallback(lambda *args: self.__updatedInfo(), EcranTraducere)
			return
		self.__updatedInfo()
		self["streams"].setIndex(index)

	def cancel(self):
		self.close(0)

class SubtitleSelection(AudioSelection):
	def __init__(self, session, infobar=None):
		AudioSelection.__init__(self, session, infobar, page=PAGE_SUBTITLES)
		self.skinName = ["AudioSelection"]


def __getattr__(nume):
	"""HDSatelit: QuickSubtitlesConfigMenu, the quick subtitle settings screen required by plugins written for other images.
	SubsSupport 2.0 imports it at boot (plugin/subtitles.py) and opens it from the subtitle menu in its player with
	session.open(QuickSubtitlesConfigMenu, self.infobar); a construct with an unguarded import would not start at all ("cannot
	import name 'QuickSubtitlesConfigMenu'", lordjedy, SF8008, 0.7.2). For us, the subtitle appearance has a single screen,
	"Subtitle appearance" (Screens/HdsSubtitrariAspect.py), the same from the menu and from the web (/subtitles): the class is
	that screen, with the expected signature (session, infobar). With it, SubsSupport no longer applies its style over
	the movie subtitles and leaves the image style. The class is created on the first request (__getattr__ of the
	module), so that AudioSelection does not load the appearance screen at boot; if it cannot be done, the name is missing
	as before (ImportError at import, which plugins catch)."""
	if nume != "QuickSubtitlesConfigMenu":
		raise AttributeError("module %r has no attribute %r" % (__name__, nume))
	try:
		from Screens.HdsSubtitrariAspect import HdsSubtitrariAspect
	except Exception as e:
		print("[AudioSelection] QuickSubtitlesConfigMenu: ecranul aspectului nu se poate incarca: %s" % e)
		raise AttributeError(nume)

	class QuickSubtitlesConfigMenu(HdsSubtitrariAspect):
		def __init__(self, session, infobar=None, *argumente, **numite):
			HdsSubtitrariAspect.__init__(self, session)
			# appearance screen skin; QuickSubtitlesConfigMenu in the theme is a small window with other fields
			self.skinName = ["HdsSubtitrariAspect"]
			self.infobar = infobar or getattr(session, "infobar", None)

	QuickSubtitlesConfigMenu.__qualname__ = "QuickSubtitlesConfigMenu"
	QuickSubtitlesConfigMenu.__module__ = __name__
	globals()[nume] = QuickSubtitlesConfigMenu
	return QuickSubtitlesConfigMenu
