# Modified by moneasoftware.com and hdsatelit.com, 2026
from Tools.Profile import profile

# Configuration must exist before the bar, without importing the film screen.
from Components.UsageConfig import InitMovieListConfig
InitMovieListConfig()


def __getattr__(nume):
	# Keep the exported name for extensions; the screen loads upon use.
	if nume == "MovieSelection":
		from Screens.MovieSelection import MovieSelection
		return MovieSelection
	raise AttributeError(nume)

from .Screen import Screen
from Screens.ButtonSetup import InfoBarButtonSetup

profile("LOAD:enigma")
from enigma import iPlayableService, eTimer

profile("LOAD:InfoBarGenerics")
from Screens.InfoBarGenerics import InfoBarShowHide, \
	InfoBarNumberZap, InfoBarChannelSelection, InfoBarMenu, InfoBarRdsDecoder, \
	InfoBarEPG, InfoBarSeek, InfoBarInstantRecord, \
	InfoBarAudioSelection, InfoBarSubtitleSelection, InfoBarAdditionalInfo, InfoBarNotifications, InfoBarDish, InfoBarUnhandledKey, \
	InfoBarSubserviceSelection, InfoBarShowMovies, InfoBarTimeshift,  \
	InfoBarServiceNotifications, InfoBarPVRState, InfoBarCueSheetSupport, InfoBarSimpleEventView, \
	InfoBarSummarySupport, InfoBarMoviePlayerSummarySupport, InfoBarTimeshiftState, InfoBarTeletextPlugin, InfoBarExtensions, \
	InfoBarSubtitleSupport, InfoBarPiP, InfoBarPlugins, InfoBarServiceErrorPopupSupport, InfoBarJobman, \
	InfoBarFilmRefuz, InfoBarScreenSaver

profile("LOAD:InitBar_Components")
from Components.ActionMap import HelpableActionMap
from Components.config import config, configfile
from Components.ServiceEventTracker import ServiceEventTracker, InfoBarBase

profile("LOAD:HelpableScreen")
from Screens.HelpMenu import HelpableScreen


def setAudioTrack(service):
	"""Sound selection requested by external players, through image preferences."""
	if service is None:
		return
	try:
		from Components import HdsPisteLimbi as P
		from NavigationInstance import instance as nav
		if nav is not None and nav.getCurrentService() == service:
			from types import SimpleNamespace
			P.aplicaAudio(SimpleNamespace(nav=nav))
			return
		piste, curenta = P.pisteAudio(service)
		if piste:
			index, _motiv = P.alegePistaAudio(piste, P.preferinteAudio(), P.limbaReceptor(), curenta, None, P.preferaAC3())
			if index is not None and index != curenta:
				service.audioTracks().selectTrack(index)
	except Exception as e:
		print("[InfoBar] alegerea sunetului playerului: %s" % type(e).__name__)

# HDSatelit (Viper keys): Viper remote control keys that had no action in the image (EPG, Mplay,
# Timer, Portal, FAV and two of the three keys with screen drawing) receive one here. Contexts are used only by the
# bar (HdsInfobarActions) and the recording player (MoviePlayerActions), so that "unknown action ...
# typo in keymap?" does not appear in other screens that use common contexts. The meaning of the keys is the usual one in enigma2
# (data/keymap.xml): KEY_EPG = EPGPressed, KEY_LIST = showMediaPlayer, KEY_TIME = openTimerList,
# KEY_WWW = showWWW, KEY_FAVORITES = openBouquetList, KEY_MODE = aspectSelection, KEY_SWITCHVIDEOMODE = vmodeSelection.
# On Viper the drawing with side bands is on the middle key (227), so the image format
# is there (KEY_VMODE = toggleAspectRatio, usual link); the left key (373) opens A/V settings. The third key
# with screen drawing (438) and Print Screen from a USB keyboard take a screenshot: the global link from
# Components/HdsCapturi.py takes them on any screen; the "capture" action from here remains for the bar when it is missing.

def hdsAlegeFormatImagine(session):
	"""list of image formats (config.av.aspectratio, as in Settings); choice applies through the notifier in
	Components/AVSwitch.py and saves on the spot"""
	from Screens.ChoiceBox import ChoiceBox
	element = config.av.aspectratio
	descrieri = element.description
	valori = list(element.choices)
	lista = [(descrieri[v], v) for v in valori]
	curent = valori.index(element.value) if element.value in valori else 0

	def ales(raspuns):
		if raspuns is None or raspuns[1] == element.value:
			return
		element.value = raspuns[1]
		element.save()
		configfile.save()

	session.openWithCallback(ales, ChoiceBox, title=_("Aspect ratio"), list=lista, selection=curent)


def hdsTeletextSauMesaj(ecran):
	"""TTX: a teletext viewer installed as a plugin, if it exists; otherwise the image's (Screens/HdsTeletext.py);
	without it (old kernel), a clear message, not a dead key"""
	if getattr(ecran, "teletext_plugin", None) is not None:
		ecran.startTeletext()
		return
	try:
		from Screens.HdsTeletext import deschide
	except ImportError:
		deschide = None
	if deschide is not None and deschide(ecran.session):
		return
	from Screens.MessageBox import MessageBox
	ecran.session.open(MessageBox, _("Teletextul nu este încă în imagine. Subtitrările din teletext se aleg cu tasta SUBT."),
		MessageBox.TYPE_INFO, timeout=6)


def hdsHbbtvRosu(ecran):
	"""RED on live TV: the channel's HbbTV app (Components/HdsHbbtvPornire.py). Without an app to
	start, 0: the key goes further, as before."""
	# The browser of a plugin that registered itself uses the same red button.
	tratat = False
	for activare in tuple(getattr(ecran, "onHBBTVActivation", ())):
		if activare() is not False:
			tratat = True
	if tratat:
		return 1
	try:
		from Components import HdsHbbtvPornire
	except ImportError as e:
		print("[InfoBar] tasta rosie: HdsHbbtvPornire lipseste:", e)
		return 0
	return HdsHbbtvPornire.apasaRosu(ecran)


def hdsFavoriteCanalVazut(ecran):
	"""FAV held down on the bar (and when you are on a channel, not just in the list):
	the current channel enters Favorites (Favorite TV or radio, depending on the channel), through the same function as the FAV key in the
	list and the star in web (Components/HdsFavorite.py). It is already there: short removal question, with Yes chosen. What was done
	is told by a message that disappears by itself after 3 s."""
	try:
		from Components import HdsFavorite
	except ImportError as e:
		print("[InfoBar] FAV tinut apasat: HdsFavorite lipseste:", e)
		return
	from Screens.MessageBox import MessageBox
	from Tools import Notifications

	def arata(text, eroare=False):
		Notifications.AddPopup(text, MessageBox.TYPE_ERROR if eroare else MessageBox.TYPE_INFO, 3, "HdsFavorite")

	ref = ecran.session.nav.getCurrentlyPlayingServiceReference()
	text = ref.toString() if ref is not None and ref.valid() else ""
	if not HdsFavorite.se_poate(text):
		arata(_("Canalul acesta nu se poate pune în buchete."), True)
		return
	from ServiceReference import ServiceReference
	nume = ServiceReference(ref).getServiceName() or ref.getName() or ""
	tip = HdsFavorite.tip_canal(text)
	ref_b = HdsFavorite.ref_favorite(tip)
	if HdsFavorite.este_in(text, ref_b):
		def raspuns(da=False):
			if da:
				rez = HdsFavorite.scoate(text, ref_b, tip, nume)
				arata(rez.mesaj(), not rez.ok)
		ecran.session.openWithCallback(raspuns, MessageBox, HdsFavorite.intrebare_scoatere(nume, ref_b),
			MessageBox.TYPE_YESNO)
		return
	rez = HdsFavorite.adauga(text, ref_b, tip, nume)
	arata(rez.mesaj(), not rez.ok)


def hdsPortalSauMesaj(ecran):
	"""Portal (KEY_WWW): list of extensions, without question, and over it, for a few seconds, the HbbTV status of the channel
	(Components/HdsPortal.py). Without the module, only the list of extensions."""
	try:
		from Components import HdsPortal
	except ImportError as e:
		print("[InfoBar] tasta Portal: HdsPortal lipseste:", e)
		from Screens.PluginBrowser import PluginBrowser
		ecran.session.open(PluginBrowser)
		return
	HdsPortal.apasaPortal(ecran)


def hdsAcelasiServiciu(a, b):
	"""True when two references lead to the same played thing: same type (4097, 5002...) and same path (address)."""
	try:
		return a is not None and b is not None and a.type == b.type and (a.getPath() or "") == (b.getPath() or "")
	except Exception:
		return False


def hdsEsteCanal(ref):
	"""True when the reference is of a channel (TV, radio, network stream), not of a file on disk (movies and
	recordings have their path, which starts with /)."""
	if ref is None or not ref.valid():
		return False
	return not (ref.getPath() or "").startswith("/")


def hdsPornireInAsteptare(nav, ref):
	"""True while the start of `ref` waits for a plugin that looks at every started address on its own thread
	(WHERE_CHANNEL_ZAP, StreamlinkWrapper and YTDLPWrapper): playService has returned, but the service before it still runs."""
	return hdsAcelasiServiciu(getattr(nav, "_hdsChannelZapCerere", None), ref)


_hdsCeasDupaPlayer = []


def hdsDupaPlayer():
	"""The movie player closed because a channel started over the movie: the channel's evStart was received by the player
	(it was at the top of the bar stack), not the bar. After the bar gets to the front again, the radio screen and the bar match
	what is running, like a normal zap."""
	ceas = eTimer()
	ceas.callback.append(_hdsDupaPlayer)
	ceas.start(0, True)
	_hdsCeasDupaPlayer[:] = [ceas]


def _hdsDupaPlayer():
	del _hdsCeasDupaPlayer[:]
	ib = InfoBar.instance
	if ib is None:
		return
	try:
		leg = getattr(ib, "hdsRadio", None)
		if leg is not None:
			leg.dupaListaRadio()
		ib.serviceStarted()
	except Exception as e:
		print("[InfoBar] dupa playerul inchis de un canal: %s" % e)
	# The channel's evStart and evUpdatedInfo were received by the player: the bar now chooses the sound and subtitle, like after a zap
	# (without this the channel remained without subtitle until the next zap)
	try:
		alege = getattr(ib, "hdsAlegeDinNou", None)
		if alege is not None:
			alege()
	except Exception as e:
		print("[InfoBar] pistele dupa playerul inchis de un canal: %s" % e)


def hdsDeschideSetariVideo(session):
	"""resolution and frequency, color space, HDR: Screens/VideoSetup.py, which asks after change and returns
	by itself to the old mode if the TV does not show the image"""
	from Screens.VideoSetup import VideoSetup
	session.open(VideoSetup)


def hdsHbbtvDeschisa():
	"""The HbbTV app is open now (Components/HdsHbbtvPornire.open); False without the module."""
	try:
		from Components import HdsHbbtvPornire
	except ImportError:
		return False
	return HdsHbbtvPornire.deschisa()


def hdsHbbtvDisponibil(ecran):
	"""Same availability for the red key and its labels."""
	if ecran is None or getattr(ecran, "timeshift_enabled", False):
		return False
	try:
		from Components import HdsHbbtvPornire as H
		mediu = H.Mediu(ecran.session)
		if not mediu.hbbtv_pornit():
			return False
		rez, _ref = mediu.rezumat_canal()
		fel, _url = H.hotarare_rosu(rez)
		if fel not in (H.PORNESTE, H.CARUSEL):
			return False
		if H.OPRESTE_LA_INREGISTRARE and mediu.inregistrare_pornita():
			return False
		# NAV10 (0.8.0): memory no longer hides RED; with little memory the app starts anyway, with the announcement for the
		# stick (HdsHbbtvPornire._lowMemory)
		return True
	except Exception:
		return False


def hdsHbbtvAitInAsteptare(ecran):
	"""RED pressed immediately after a zap, while the channel's AIT is not read yet (HdsHbbtvPornire.ait_in_asteptare): the
	key still goes to HdsHbbtvPornire, which remembers it until the AIT comes. Labels remain after hdsHbbtvDisponibil."""
	if ecran is None or getattr(ecran, "timeshift_enabled", False):
		return False
	try:
		from Components import HdsHbbtvPornire as H
		mediu = H.Mediu(ecran.session)
		return bool(mediu.hbbtv_pornit()) and H.ait_in_asteptare(mediu.rezumat_canal()[0])
	except Exception:
		return False


def hdsFaActiuneaLunga(ecran, actiune):
	"""Common key actions, with their usual screens and checks."""
	if actiune == "none":
		return
	elif actiune.startswith("plugin:"):
		from Components.HdsTasteRapide import pluginuri_alocabile
		plugin = pluginuri_alocabile().get(actiune)
		if plugin is None:
			from Screens.MessageBox import MessageBox
			ecran.session.open(MessageBox,
				_("Pluginul alocat tastei nu mai este disponibil."),
				MessageBox.TYPE_INFO, timeout=6)
		else:
			ecran.runPlugin(plugin)
	elif actiune == "epg":
		ecran.showEventInfoPlugins()
	elif actiune == "epg_multi":
		ecran.hdsGhidBuchetCurent()
	elif actiune == "epg_single":
		ecran.openSingleServiceEPG()
	elif actiune == "epg_grafic":
		ecran.hdsGhidGrafic()
	elif actiune == "eventinfo":
		ecran.openEventView()
	elif actiune == "menu":
		ecran.mainMenu()
	elif actiune == "plugins":
		from Screens.PluginBrowser import PluginBrowser
		ecran.session.open(PluginBrowser)
	elif actiune == "extensions":
		InfoBarExtensions.showExtensionSelection(ecran)
	elif actiune == "info":
		from Screens.Menu import MainMenu, mdom
		from Components.HdsTasteRapide import cauta_meniu
		nod = cauta_meniu(mdom.getroot(), "information")
		if nod is None:
			print("[InfoBar] apasare lunga: meniul information lipseste din menu.xml")
			return
		ecran.session.infobar = ecran
		ecran.session.openWithCallback(ecran.mainMenuClosed, MainMenu, nod)
	elif actiune == "audio":
		ecran.audioSelection()
	elif actiune == "subtitle":
		ecran.subtitleSelection()
	elif actiune == "subtitle_toggle":
		ecran.hdsComutaSubtitrarea()
	elif actiune == "vorbire_canal":
		from Components.HdsVorbireTV import comutaCanal
		from Screens.MessageBox import MessageBox
		from Tools.Notifications import AddPopup
		pornita = comutaCanal(ecran)
		if pornita is None:
			text = _("Nu am putut schimba subtitrarea din vorbire. Încearcă din nou.")
		else:
			text = _("Subtitrarea din vorbire pornită") if pornita else _("Subtitrarea din vorbire oprită")
		AddPopup(text=text, type=MessageBox.TYPE_INFO, timeout=2, id="HdsSubtitleToggle")
	elif actiune == "traducere_comuta":
		from Components.HdsTasteRapide import comuta_traducere
		from Screens.MessageBox import MessageBox
		pornita = comuta_traducere()
		text = _("Traducerea a pornit.") if pornita else _("Traducerea s-a oprit.")
		ecran.session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=3)
	elif actiune == "portal":
		hdsPortalSauMesaj(ecran)
	elif actiune == "channellist":
		ecran.openServiceList()
	elif actiune == "search_channels":
		ecran.openServiceList()
		ecran.servicelist.hdsCautare()
	elif actiune == "dish_motor":
		from Screens.HdsDishMotor import HdsDishMotor
		ecran.session.open(HdsDishMotor)
	elif actiune == "favourites":
		ecran.hdsFavorite()
	elif actiune == "current_transponder":
		# list directly in "Current Transponder" (ChannelSelection.hdsDeschideTransponderul); EXIT goes up to its list
		lista = getattr(ecran, "servicelist", None)
		deschide = getattr(lista, "hdsDeschideTransponderul", None)
		if deschide is not None and deschide():
			ecran.session.execDialog(lista)
		else:
			from Screens.MessageBox import MessageBox
			ecran.session.open(MessageBox,
				_("Canalul de acum nu vine de pe un transponder (de exemplu IPTV sau o înregistrare)."),
				MessageBox.TYPE_INFO, timeout=6)
	elif actiune == "channel_history":
		# recent channel list (Screens/HdsIstoricCanale.py); OK starts the selected channel
		from Screens.HdsIstoricCanale import HdsIstoricCanale
		ecran.session.open(HdsIstoricCanale, ecran)
	elif actiune == "infobar":
		ecran.doShow()
	elif actiune == "infobar_fixed":
		# first bar fixed on screen until the second press (InfoBarShowHide.hdsComutaBaraFixa, CR4 0.7.8)
		ecran.hdsComutaBaraFixa()
	elif actiune == "mozaic":
		# all TV channels of the current channel's transponder, on 2, 4 or 9 cells (Screens/HdsMozaic.py)
		from Screens.HdsMozaic import HdsMozaic
		ecran.session.open(HdsMozaic, ecran)
	elif actiune == "vpn":
		# VPN screen, as from Settings > Network & Internet > VPN (same condition as the entry from menu.xml)
		from Components.SystemInfo import SystemInfo
		if SystemInfo.get("HdsVpn"):
			from Screens.HdsVpn import HdsVpn
			ecran.session.open(HdsVpn)
		else:
			from Screens.MessageBox import MessageBox
			ecran.session.open(MessageBox, _("VPN-ul nu este disponibil pe acest receptor."),
				MessageBox.TYPE_INFO, timeout=6)
	elif actiune == "movies":
		ecran.showMovies()
	elif actiune == "record":
		ecran.instantRecord()
	elif actiune == "timeshift":
		ecran.startTimeshift()
	elif actiune == "timeshift_stop":
		ecran.stopTimeshift()
	elif actiune == "teletext":
		ecran.hdsTeletext()
	elif actiune == "subservices":
		InfoBarSubserviceSelection.subserviceSelection(ecran)
	elif actiune == "timers":
		ecran.hdsListaTimere()
	elif actiune == "pip":
		from Components.SystemInfo import SystemInfo
		if SystemInfo.get("NumVideoDecoders", 1) > 1 and ecran.allowPiP:
			ecran.showPiP()
		else:
			from Screens.MessageBox import MessageBox
			ecran.session.open(MessageBox,
				_("PiP nu este disponibil pe acest receptor."),
				MessageBox.TYPE_INFO, timeout=6)
	elif actiune in ("standby", "shutdown", "reboot", "restart"):
		from Components.HdsAlimentare import deschide
		deschide(ecran.session, {"standby": "standby", "shutdown": "oprire",
			"reboot": "receptor", "restart": "interfata"}[actiune])
	elif actiune == "hds_microfon":
		from Components import HdsMicrofon
		if not HdsMicrofon.porneste(ecran.session)(582, 0):
			from Screens.Setup import Setup
			ecran.session.open(Setup, "hds_microfon")
	elif actiune == "captura":
		ecran.hdsCaptura()
	elif actiune == "reload_skin":
		# RLS6: skin reloaded from disk, without reboot (skin.reincarcaTema); response on screen, even when it fails
		from skin import reincarcaTema
		from Screens.MessageBox import MessageBox
		bun, mesaj = reincarcaTema()
		ecran.session.open(MessageBox, mesaj, MessageBox.TYPE_INFO if bun else MessageBox.TYPE_ERROR, timeout=6 if bun else 0)
	elif actiune in ("zap_next", "zap_previous"):
		# like CH+/CH- with "Change channel": on the radio screen the next or previous station
		canal = getattr(ecran, "hdsCanalDinProfil", None)
		if canal is None:
			print("[InfoBar] %s: ecranul %s nu schimba canalul" % (actiune, type(ecran).__name__))
			return
		canal(actiune == "zap_next", "zap")
	elif actiune in ("volume_up", "volume_down"):
		# like VOL keys, with volume bar
		from Components.VolumeControl import VolumeControl
		volum = VolumeControl.instance
		if volum is None:
			return
		if actiune == "volume_up":
			volum.volUp()
		else:
			volum.volDown()
	else:
		print("[InfoBar] apasare lunga: actiune necunoscuta %r" % (actiune,))


def hdsAreSubcanale(session):
	"""Current channel has subchannels (same question as InfoBarSubserviceSelection.subserviceSelection)."""
	service = session.nav.getCurrentService()
	subservices = service and service.subServices()
	n = subservices and subservices.getNumberOfSubservices()
	return bool(n and n > 0)


def hdsActiuneVerdeScurt():
	"""GREEN uses the same choice as the editor, web and help."""
	try:
		from Components.HdsTasteRapide import actiune_efectiva
		return actiune_efectiva("green_short")
	except Exception as e:
		print("[InfoBar] verde scurt: setarea nu se poate citi: %s" % e)
		return "none"


class InfoBar(InfoBarBase, InfoBarShowHide, InfoBarButtonSetup,
	InfoBarNumberZap, InfoBarChannelSelection, InfoBarMenu, InfoBarEPG, InfoBarRdsDecoder,
	InfoBarInstantRecord, InfoBarAudioSelection, InfoBarSubtitleSelection,
	HelpableScreen, InfoBarAdditionalInfo, InfoBarNotifications, InfoBarDish, InfoBarUnhandledKey,
	InfoBarSubserviceSelection, InfoBarTimeshift, InfoBarSeek,
	InfoBarSummarySupport, InfoBarTimeshiftState, InfoBarTeletextPlugin, InfoBarExtensions,
	InfoBarPiP, InfoBarPlugins, InfoBarSubtitleSupport, InfoBarServiceErrorPopupSupport, InfoBarJobman,
	InfoBarFilmRefuz, InfoBarScreenSaver, Screen):
	
	ALLOW_SUSPEND = True
	instance = None

	@property
	def LongButtonPressed(self):
		# OE-Alliance: True when the currently pressed key is held (flag 3), until the next key; plugins (EPGSearch) distinguish
		# short press from long press this way. Flags are held by InfoBarUnhandledKey.actionA, first for every key.
		return bool(getattr(self, "flags", 0) & (1 << 3))

	def __init__(self, session):
		Screen.__init__(self, session)
		self.onHBBTVActivation = []
		from Components.Sources.HbbtvApplication import HbbtvApplication
		self["HbbtvApplication"] = HbbtvApplication(session.nav)
		self["actions"] = HelpableActionMap(self, "InfobarActions",
			{
				"showMovies": (self.showMovies, _("Play recorded movies...")),
				"showRadio": (self.showRadio, _("Show the radio player...")),
				"showTv": (self.showTv, _("Show the tv player...")),
			}, prio=2)

		# HDSatelit: Viper keys without prior action (see hdsAlegeFormatImagine above)
		self["HdsTasteActions"] = HelpableActionMap(self, "HdsInfobarActions",
			{
				"ghidProgram": (self.hdsGhidBuchetCurent, _("Ghidul buchetului curent")),
				"mediaPlayer": (self.hdsMediaPlayer, _("Media player")),
				"listaTimere": (self.hdsListaTimere, _("Înregistrări programate")),
				"extensii": (self.hdsPortal, _("Portal")),
				# FAV: short (on release) list to Favorites, as before; held down current channel to Favorites
				"favoriteApasat": self.hdsFavoriteApasat,
				"favoriteLung": (self.hdsFavoriteLung, _("FAV ținut apăsat: canalul de acum în Favorite sau scos de acolo")),
				"favorite": (self.hdsFavoriteEliberat, _("Favourites")),
				"formatImagine": (self.hdsFormatImagine, _("Aspect ratio")),
				"setariVideo": (self.hdsSetariVideo, _("A/V Settings")),
				"teletext": (self.hdsTeletext, _("View teletext...")),
				"hbbtvRosu": (self.hdsHbbtvRosu, _("Aplicația HbbTV a canalului (butonul roșu)")),
				"captura": (self.hdsCaptura, _("Captură de ecran")),
				"tvRadio": (self.hdsTvRadio, _("Comută între TV și radio")),
			}, prio=2)

		# Live bar only. Other screens keep their own maps.
		try:
			from Components.HdsZgemma import disponibil, modelAcum
		except ImportError:
			pass
		else:
			if disponibil(modelAcum()):
				self["HdsZgemmaActions"] = HelpableActionMap(self, "HdsZgemmaActions",
					{"oprireProgramata": (self.hdsZgemmaSomn, _("Oprire programată"))}, prio=2)
		from Components.HdsTasteRapide import AlocareTaste, actiuni_harta
		from Screens.HdsSemnTasta import HdsSemnTasta
		self.hdsSemnTasta = self.session.instantiateDialog(HdsSemnTasta)
		self.onClose.append(lambda: self.session.deleteDialog(self.hdsSemnTasta))
		self.hdsRosuLuat = False
		self.hdsTasteAlocate = AlocareTaste(self.hdsPornesteTastaLunga,
			self.keyNumberGlobal, self.hdsTastaDisponibila, ceas=eTimer(), actiune=self.hdsActiuneTasta,
			semn=self.hdsSemnTasta.semn, obisnuite={"audio": self.audioSelection,
				"fav": self.hdsFavorite, "previous": self.historyBack},
			obisnuite_lungi={"audio": self.audioDownmixToggle, "fav": lambda: hdsFavoriteCanalVazut(self)})
		self.onExecEnd.append(self.hdsTasteAlocate.anuleaza)
		self["HdsAlocareTasteActions"] = HelpableActionMap(self,
			"HdsAlocareTasteActions", actiuni_harta(self.hdsTastaAlocata), prio=-2)

		self.allowPiP = True
		
		for x in HelpableScreen, \
				InfoBarBase, InfoBarShowHide, \
				InfoBarNumberZap, InfoBarChannelSelection, InfoBarMenu, InfoBarEPG, InfoBarRdsDecoder, \
				InfoBarInstantRecord, InfoBarAudioSelection, InfoBarSubtitleSelection, InfoBarUnhandledKey, \
				InfoBarAdditionalInfo, InfoBarNotifications, InfoBarDish, InfoBarSubserviceSelection, \
				InfoBarTimeshift, InfoBarSeek, InfoBarSummarySupport, InfoBarTimeshiftState, \
				InfoBarTeletextPlugin, InfoBarExtensions, InfoBarPiP, InfoBarSubtitleSupport, InfoBarJobman, \
				InfoBarPlugins, InfoBarServiceErrorPopupSupport, InfoBarFilmRefuz, InfoBarScreenSaver:
			x.__init__(self)

		# Subchannels remain accessible from the extensions list as well.
		self.addExtension((lambda: _("Subcanale"), lambda: InfoBarSubserviceSelection.subserviceSelection(self),
			lambda: hdsAreSubcanale(self.session)), "red")

		self.helpList.append((self["actions"], "InfobarActions", [("showMovies", _("view recordings..."))]))
		self.helpList.append((self["actions"], "InfobarActions", [("showRadio", _("hear radio..."))]))

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evUpdatedEventInfo: self.__eventInfoChanged
			})

		self.hdsPornesteEcranRadio()
		# Weather panel reads the same choices as the display and web page.
		try:
			from Screens.HdsVremea import LegaturaVremea
			self.hdsVremea = LegaturaVremea(self)
		except Exception as e:
			print("[InfoBar] panoul vremii nu a pornit: %s" % e)

		try:
			from Screens.HdsVpnBara import LegaturaVpn
			self.hdsVpnBara = LegaturaVpn(self)
		except Exception as e:
			print("[InfoBar] iconita VPN: %s" % e)

		self.current_begin_time=0
		self.hdsRefEmisiune = None
		self.hdsRefLaListaRadio = None
		# entering standby (Screens/Standby.py increments config.misc.standbyCounter) forgets the remembered program start:
		# upon wake-up the same channel starts again with the Standby screen still above the bar (serviceStarted without
		# execing and without new channel, so no current_begin_time = 0), and the first EIT after wake-up would be taken as
		# a new program if the program changed in standby (bar appeared by itself a few seconds after wake-up). Now the
		# first EIT is the current program; "Bar on program change" works as before for new programs after wake-up.
		config.misc.standbyCounter.addNotifier(self.hdsLaStandby, initial_call=False)
		# enlarged text: current program times in the bar no longer stick to the title (getattr: false screens of the probes)
		getattr(self, "onLayoutFinish", []).append(self.hdsOreleMarite)
		getattr(self, "onLayoutFinish", []).append(self.hdsEtichetaAit)
		self.onShow.append(self.hdsEtichetaAit)
		self.hdsPozitieBara = None
		self.onShow.append(self.hdsAseazaBara)
		self.onLayoutFinish.append(self.hdsLayoutBara)
		# Coalesce layout, show and service updates. The key itself still checks the live service.
		self._hdsPosterPending = False
		self.hdsCeasEticheta = eTimer()
		self.hdsCeasEticheta.callback.append(self.hdsEtichetaRosu)
		self.onClose.append(self.hdsCeasEticheta.stop)
		events = {
			iPlayableService.evUpdatedInfo: self.hdsEtichetaRosuAmanat,
			iPlayableService.evUpdatedEventInfo: self.hdsEtichetaRosuAmanat,
		}
		if hasattr(iPlayableService, "evHBBTVInfo"):
			events[iPlayableService.evHBBTVInfo] = self.hdsEtichetaAit
		self.hdsUrmaritorEticheta = ServiceEventTracker(screen=self, eventmap=events)
		# foreign skins (standard OE-Alliance names): colored button labels of the bar, empty; only under another skin
		from Components.HdsNumeStandard import adauga
		from Components.Label import Label
		for nume in ("key_red", "key_green", "key_yellow", "key_blue"):
			adauga(self, nume, Label)
		assert InfoBar.instance is None, "class InfoBar is a singleton class and just one instance of this class is allowed!"
		InfoBar.instance = self
		# Entry does not wait for the decor: early mouse packets must be received.
		try:
			from Components import HdsMouseUsb
			HdsMouseUsb.porneste(self.session)
		except ImportError as e:
			print("[InfoBar] mouse-ul USB lipseste:", e)
		# BTF1512A: game controllers (PlayStation, Xbox, generic) on USB cable and via Bluetooth, like a remote control
		try:
			from Components import HdsControlere
			HdsControlere.porneste(self.session)
		except ImportError as e:
			print("[InfoBar] controlerele lipsesc:", e)
		self._hdsDecorStare = {"oprit": False}
		self._hdsDecorCeas = eTimer()
		self._hdsDecorPasi = []
		self._hdsDecorInceput = False
		self.onClose.append(self._hdsOpresteDecor)
		self.onLayoutFinish.append(self._hdsPornesteDecor)
		# VDU1412A 20:40 (Eduard 20:32): at first boot the menu and second bar are prepared BEFORE the interface
		# is shown (onLayoutFinish runs in applySkin, before execBegin/show), with the boot bar on
		# screen; Components/HdsEtapaPornire.py. Last in onLayoutFinish, after mixin boots.
		self.onLayoutFinish.append(self._hdsEtapaPornire)

	def _hdsEtapaPornire(self):
		try:
			from Components import HdsEtapaPornire
			HdsEtapaPornire.ruleaza(self)
		except Exception as e:
			print("[InfoBar] etapa pornirii: %s" % type(e).__name__)

	def _hdsOpresteDecor(self):
		self._hdsDecorStare["oprit"] = True
		self._hdsDecorCeas.stop()
		self._hdsDecorPasi[:] = []

	def _hdsPornesteDecor(self):
		if self._hdsDecorInceput:
			return
		self._hdsDecorInceput = True
		stare = self._hdsDecorStare
		pregatire = getattr(self.session, "hdsDecorPregatire", None)
		def ceas():
			from Screens.HdsCeasPermanent import LegaturaCeas
			self.hdsCeasPermanent = LegaturaCeas(self)
		def poster():
			from Screens.HdsPoster import LeagaPoster
			def evenimentPoster():
				service = self.session.nav.getCurrentService()
				info = service.info() if service else None
				return info.getEvent(0) if info else None
			self.hdsPoster = LeagaPoster(self, evenimentPoster)
			# On returning from menu, execBegin calls onShown even with bar
			# hidden. Bar displays (single or double) start only from onShow.
			if self.hdsPoster.arata in self.onShown:
				self.onShown.remove(self.hdsPoster.arata)
			def retinePostul():
				stare["post"] = self.hdsRefCurenta()
			def dupaMeniu():
				vechi = stare.pop("post", None)
				if vechi is None or self.shown or self.__checkServiceStarted in self.onShown:
					return
				# The list can receive evStart itself. Resume normal zap
				# path, which respects bar and radio screen options.
				post = self.hdsRefCurenta()
				if post and post != vechi:
					self.serviceStarted()
			self.onExecEnd.append(retinePostul)
			self.onShown.append(dupaMeniu)
			if self.shown and self.execing:
				self.hdsPoster.arata()
		def teletext():
			from Components import HdsTeletextCopie
			HdsTeletextCopie.porneste(self.session)
		self._hdsDecorPasi[:] = [ceas, poster, teletext]
		def pas():
			if stare["oprit"] or not self._hdsDecorPasi:
				return
			if isinstance(pregatire, dict) and not pregatire.get("gata", True):
				self._hdsDecorCeas.start(10, True)
				return
			functie = self._hdsDecorPasi.pop(0)
			try:
				functie()
			except Exception as eroare:
				print("[InfoBar] decor %s: %s" % (functie.__name__, type(eroare).__name__))
			if not stare["oprit"] and self._hdsDecorPasi:
				self._hdsDecorCeas.start(1, True)
			elif not stare["oprit"]:
				gata = getattr(self.session, "hdsDecorPornireGata", None)
				if gata is not None:
					gata()
		self._hdsDecorCeas.callback.append(pas)
		self._hdsDecorCeas.start(1, True)

	def hdsPornesteEcranRadio(self):
		"""Link only the light entry; radio windows are made at first use."""
		self.hdsListaRadioDeschisa = False
		self.hdsRadio = None
		# Retry if radio settings were unavailable during InitUsageConfig.
		try:
			from Components import HdsRadioSetari
			HdsRadioSetari.initConfig()
		except Exception as e:
			print("[InfoBar] setarile radioului:", e)
		try:
			from Components.HdsRadioMeniu import LegaturaRadioLenesa
		except ImportError as e:
			print("[InfoBar] ecranul radio lipseste:", e)
			return
		self.hdsRadio = LegaturaRadioLenesa(self, prio=-1)

	def hdsIncarcaEcranRadio(self):
		"""Factory used only by the light link at the legitimate entry into radio."""
		from Screens import HdsEcranRadio
		return HdsEcranRadio.faLegatura(self)

	def __onClose(self):
		InfoBar.instance = None

	# how much remains between the end of the program title and the start time next to it, with enlarged text
	HDS_LOC_TITLU_ORA = 12

	def hdsOreleMarite(self):
		"""Enlarged text (Text size over 100 %): current program times in the bar (ClockToText over EventTime
		StartTime / EndTime, as in Pro skin: start aligned to the right, next to the title, then the end) had the
		box made for 100 %, and at 130 % the start went out to the left until the end of the title ("...(219)11:45-
		12:15"). A time box narrower than the time (measured with "88:88" in its font) grows: the one aligned to the
		right towards the left, the other towards the right; a title on the same row stops at HDS_LOC_TITLU_ORA px
		before the time text, and a title to the right of a left-aligned time ("Next 11:45 title") starts just as far after
		it (title that doesn't fit scrolls). Geometry does not depend on text: it fits once, at layout. At 100 %
		nothing changes."""
		try:
			from Components import HdsMarireText as M
			if not M.marit():
				return
			from enigma import ePoint, eSize
			ore, titluri = [], []
			for r in self.renderer:
				inst = getattr(r, "instance", None)
				conv = getattr(r, "source", None)
				if inst is None or conv is None or not hasattr(inst, "calculateSize"):
					continue
				fel = conv.__class__.__name__
				sub = getattr(conv, "source", None)
				ora = fel == "ClockToText" and sub is not None and sub.__class__.__name__ == "EventTime" and \
					str(getattr(sub, "converter_arguments", "")) in ("StartTime", "EndTime")
				if ora:
					ore.append((r, inst, str(getattr(conv, "converter_arguments", "") or "")))
				elif fel == "EventName":
					titluri.append(inst)
			for r, inst, fmt in ore:
				p, z = inst.position(), inst.size()
				x, y, w, h = p.x(), p.y(), z.width(), z.height()
				model = fmt[7:] if fmt.startswith("Format:") else "%H:%M"
				model = model.replace("%H", "88").replace("%M", "88")
				vechi = getattr(r, "text", "")
				inst.setText(model)
				nevoie = int(inst.calculateSize().width()) + 4
				inst.setText(vechi or "")
				dreapta = False
				try:
					dreapta = dict(r.skinAttributes or ()).get("halign") == "right"
				except Exception:
					pass
				if nevoie > w:
					if dreapta:
						x = x + w - nevoie
					w = nevoie
					inst.move(ePoint(x, y))
					inst.resize(eSize(w, h))
				for t in titluri:
					tp, tz = t.position(), t.size()
					if tp.y() >= y + h or tp.y() + tz.height() <= y:
						continue   # other row
					if dreapta and tp.x() < x:
						# time aligned to the right, title to its left: title stops before the start of the time text
						capat = x + w - nevoie - self.HDS_LOC_TITLU_ORA
						if tp.x() + tz.width() > capat:
							t.resize(eSize(max(1, capat - tp.x()), tz.height()))
					elif not dreapta and tp.x() > x:
						# time aligned to the left, title to its right: title starts after the end of the time text
						inceput = x + nevoie + self.HDS_LOC_TITLU_ORA
						if tp.x() < inceput:
							t.move(ePoint(inceput, tp.y()))
							t.resize(eSize(max(1, tp.x() + tz.width() - inceput), tz.height()))
		except Exception as e:
			print("[InfoBar] orele cu textul marit: %s" % e)

	def hdsLaStandby(self, configElement=None):
		"""On entering standby: remembered program start is forgotten (see notifier in __init__)."""
		self.current_begin_time = 0

	def __eventInfoChanged(self):
		if self.execing:
			service = self.session.nav.getCurrentService()
			old_begin_time = self.current_begin_time
			info = service and service.info()
			ptr = info and info.getEvent(0)
			self.current_begin_time = ptr and ptr.getBeginTime() or 0
			alt_post = self.hdsAltPostLaEmisiune()
			if config.usage.show_infobar_on_event_change.value:
				if old_begin_time and old_begin_time != self.current_begin_time:
					# another station's program is not a new program: station changed without serviceStarted at the bar, so
					# the old station's program start remained (separate radio list handles it on close, hdsDupaListaRadio;
					# here other paths remain). On a radio station with the radio screen and "Bar on station change"
					# set to No, the bar is not shown; on TV and with Yes it remains as before
					radio = getattr(self, "hdsRadio", None)
					if alt_post and radio is not None and radio.faraBaraLaZap():
						return
					self.doShow()

	def hdsAltPostLaEmisiune(self):
		"""True when the currently read program is from a different station than the program read last time (reference held in
		hdsRefEmisiune)."""
		text = self.hdsRefCurenta()
		alt = text != self.hdsRefEmisiune
		self.hdsRefEmisiune = text
		return alt

	def hdsRefCurenta(self):
		"""Text of the service reference currently running ("" without service)."""
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		return ref.toString() if ref is not None else ""

	def hdsDupaListaRadio(self):
		"""After the separate radio list (ChannelSelectionRadio, InfoBarBase): the evStart of stations started from it received
		the list, not the bar, and Session.popCurrent shows the bar again if it was visible when the list was opened. When the
		station changed while the list was open and a radio station is running with the radio screen and "Bar on station
		change" set to No (faraBaraLaZap), the bar does what serviceStarted does on a zap with it in front: it does not stay on
		screen, and the current program of the new station becomes the read program (0 if its EIT hasn't arrived yet). Thus the
		first EIT of the new station is not taken as a new program, and a real new program on it shows the bar as before,
		even when the first program's EIT arrived while the list was open. On TV, with Yes and without station change
		nothing changes."""
		ref_la_lista, self.hdsRefLaListaRadio = self.hdsRefLaListaRadio, None
		ref = self.hdsRefCurenta()
		if ref == ref_la_lista:
			return
		radio = getattr(self, "hdsRadio", None)
		if radio is None or not radio.faraBaraLaZap():
			return
		service = self.session.nav.getCurrentService()
		info = service and service.info()
		ptr = info and info.getEvent(0)
		self.current_begin_time = ptr and ptr.getBeginTime() or 0
		self.hdsRefEmisiune = ref
		if self.shown:
			self.hide()
			self.hideTimer.stop()

	# the __checkServiceStarted method was defined twice
	# in this class -- Python keeps only the LAST definition, so this one (which anyway called
	# self.__serviceStarted, a method that didn't even exist in the class) was dead code, inaccessible.
	# Deleted; the second definition (below, after serviceStarted()) is the one actually used.

	def serviceStarted(self):  #override from InfoBarShowHide
		new = self.servicelist.newServicePlayed()
		if self.execing:
			# on a radio station with the radio screen on, the bar no longer shows itself (setting "Bar on station
			# change"): the radio screen already has all the data
			radio = getattr(self, "hdsRadio", None)
			if radio is not None and radio.faraBaraLaZap():
				self.current_begin_time = 0
				return
			InfoBarShowHide.serviceStarted(self)
			self.current_begin_time=0
		elif not self.__checkServiceStarted in self.onShown and new:
			self.onShown.append(self.__checkServiceStarted)

	def __checkServiceStarted(self):
		self.serviceStarted()
		self.onShown.remove(self.__checkServiceStarted)

	def showTv(self):
		self.showTvChannelList(True)

	def hdsTvRadio(self):
		link = getattr(self, "hdsRadio", None)
		if link is not None and link.refRadioCurenta():
			self.showTv()
		else:
			self.showRadio()

	def showRadio(self, faraPornire=False):
		alege = getattr(self, "_hdsAlegeListaRadioAudio", None)
		if alege is not None:
			alege()
		# both radio lists start at opening config.radio.lastservice (ChannelSelectionRadio.onCreate, zap from setModeRadio):
		# the radio station currently running (started from search, from web, from digits) becomes the last station, so that
		# the RADIO key doesn't change it; a TV channel doesn't touch it.
		# faraPornire (up arrow on TV bar): radio list only, with cursor on the last station; current channel runs until a
		# station is chosen with OK, and EXIT leaves it untouched
		leg = getattr(self, "hdsRadio", None)
		ref_radio = leg.refRadioCurenta() if leg is not None else None
		if ref_radio and config.radio.lastservice.value != ref_radio:
			config.radio.lastservice.value = ref_radio
			config.radio.lastservice.save()
		if config.usage.e1like_radio_mode.value:
			self.showRadioChannelList(not faraPornire)
		else:
			self.rds_display.hide() # in InfoBarRdsDecoder
			self.hdsListaRadioDeschisa = True
			# service before the list, for hdsDupaListaRadio (list starts at opening the last station)
			self.hdsRefLaListaRadio = self.hdsRefCurenta()
			from Screens.ChannelSelection import ChannelSelectionRadio
			self.session.openWithCallback(self.ChannelSelectionRadioClosed, ChannelSelectionRadio, self, faraPornire)

	def ChannelSelectionRadioClosed(self, *arg):
		if getattr(self, "session", None) is None or getattr(self, "_hdsListaAudioInchisa", False):
			return
		self.hdsListaRadioDeschisa = False
		# called after Session.popCurrent, so after the bar was shown again (if it was visible at list opening)
		self.hdsDupaListaRadio()
		# stations chosen in the list started while the list was on top: radio screen now matches what is running
		leg = getattr(self, "hdsRadio", None)
		if leg is not None:
			leg.dupaListaRadio()
		# bar's radio text remains hidden while the radio screen is visible: it already has it on screen
		try:
			from Components.HdsRadioSetari import ecran_radio_vizibil
			vizibil = ecran_radio_vizibil()
		except ImportError:
			vizibil = False
		if not vizibil:
			self.rds_display.show()  # in InfoBarRdsDecoder

	def showMovies(self):
		from Screens.MovieSelection import MovieSelection
		self.session.openWithCallback(self.movieSelected, MovieSelection)

	def hdsMediaPlayer(self):
		try:
			from Plugins.Extensions.MediaPlayer.plugin import MediaPlayer
		except ImportError as e:
			print("[InfoBar] tasta Mplay: playerul media lipseste:", e)
			return self.showMovies()
		self.session.open(MediaPlayer)

	def hdsListaTimere(self):
		from Screens.TimerEdit import TimerEditList
		self.session.open(TimerEditList)

	def hdsZgemmaSomn(self):
		from Screens.SleepTimerEdit import SleepTimerEdit
		self.session.open(SleepTimerEdit)

	def hdsExtensii(self):
		InfoBarExtensions.showExtensionSelection(self)

	def hdsPortal(self):
		hdsPortalSauMesaj(self)

	def hdsHbbtvRosu(self):
		if not hdsHbbtvDisponibil(self) and not hdsHbbtvAitInAsteptare(self):
			return 0
		rez = hdsHbbtvRosu(self)
		# After the channel application starts we no longer start another long action.
		self.hdsRosuLuat = bool(rez)
		return rez

	def hdsCaptura(self):
		"""Screen capture (Components/HdsCapturi.py, on a thread; the small message after it is put by the module). An error
		remains only in the log."""
		try:
			from Components import HdsCapturi
			HdsCapturi.captureaza(self.session)
		except Exception as e:
			print("[InfoBar] captura: %s: %s" % (type(e).__name__, e))

	def hdsTastaAlocata(self, tasta, faza):
		if tasta == "red":
			if faza == "m":
				self.hdsRosuLuat = False
				if self.hdsTastaDisponibila(tasta) and self.hdsHbbtvRosu():
					return 1
			elif getattr(self, "hdsRosuLuat", False):
				return 1
		if tasta in ("channelup", "channeldown"):
			from Components.HdsTasteRapide import actiune_aleasa, optiune, asezare_neutrino
			profil = "zap" if asezare_neutrino() and self.hdsAsezarePrivitActiva() else optiune("hds_ch_privire")
			if profil != "device" and actiune_aleasa(tasta + "_short") == "default":
				if not self.hdsTastaDisponibila(tasta):
					return 0
				if faza == "m":
					self.hdsCanalDinProfil(tasta == "channelup", profil)
				return 1
		if tasta in ("left", "right") and faza == "m" and self.hdsSagetiPeFlux(tasta):
			return 1
		raspuns = self.hdsTasteAlocate.eveniment(tasta, faza)
		if not raspuns and faza == "m" and tasta.startswith("number_") and self.hdsCifraPeFlux(tasta):
			return 1
		return raspuns

	# Digits that date/keymap.xml (InfobarSeekActions) links to scrolling (seekdef:N)
	HDS_CIFRE_DERULARE = ("number_1", "number_3", "number_4", "number_6", "number_7", "number_9")

	def hdsCifraPeFlux(self, tasta):
		"""DIG1312B (forum 683, Emi2027): on a live internet stream digits 1/3/4/6/7/9 change the channel, like on satellite
		(DVB). InfoBarSeek starts the scroll map (prio -1) also on streams (eServiceMP3/ServiceApp) that respond to
		scrolling, and seekdef:N took the digit before NumberActions (7 = back 5 minutes in stream, digit lost from channel number).
		Same rule as LEFT/RIGHT (hdsSagetiPeFlux, _hdsFluxInDirect): movies, archive, pause and timeshift remain on scrolling.
		True if it opened the channel number."""
		if tasta not in self.HDS_CIFRE_DERULARE:
			return False
		try:
			derulare = self.get("SeekActions")
			if derulare is None or not derulare.enabled:
				return False
			if not self.hdsTastaDisponibila(tasta) or not self._hdsFluxInDirect():
				return False
		except Exception as e:
			print("[InfoBar] cifra pe flux: %s: %s" % (type(e).__name__, e))
			return False
		print("[InfoBar] %s pe fluxul in direct: numarul canalului" % tasta)
		self.keyNumberGlobal(int(tasta[7:]))
		return True

	def hdsSagetiPeFlux(self, tasta):
		"""LRI9: on a live internet stream LEFT/RIGHT changes the channel like on satellite, before the scroll map
		(Components/HdsSageti.stanga_dreapta_pe_flux). True if it changed the channel."""
		try:
			from Components.HdsSageti import stanga_dreapta_pe_flux
			alegere = getattr(getattr(config.usage, "hds_stanga_dreapta_privire", None), "value", "actual")
			derulare = self.get("SeekActions")
			zap = stanga_dreapta_pe_flux(tasta, self.hdsActiuneTasta(tasta + "_short"), alegere,
				self.hdsTastaDisponibila(tasta) and self._hdsFluxInDirect(), derulare is not None and derulare.enabled)
		except Exception as e:
			print("[InfoBar] sagetile pe flux: %s: %s" % (type(e).__name__, e))
			return False
		if zap is None:
			return False
		print("[InfoBar] %s pe fluxul in direct: %s" % (tasta, zap))
		# a short action still pending (another key pressed just before) starts first, like on any new press
		try:
			self.hdsTasteAlocate._scurta_asteptata("apasare noua")
		except Exception as e:
			print("[InfoBar] actiunea in asteptare: %s" % e)
		getattr(self, zap)()
		return True

	def hdsAsezarePrivitActiva(self):
		"""Profile belongs to viewing, including live streams."""
		return not self.timeshift_enabled and (self._hdsTastePrivitActive() or self._hdsFluxInDirect())

	def hdsActiuneTasta(self, buton, config=None):
		from Components.HdsTasteRapide import actiune_efectiva, asezare_neutrino, scurtatura_privire
		shortcut = scurtatura_privire(buton, config) if self.hdsAsezarePrivitActiva() else None
		if shortcut is not None:
			return shortcut
		return actiune_efectiva(buton, config,
			aplica_asezare=asezare_neutrino(config) and self.hdsAsezarePrivitActiva())

	def hdsCanalDinProfil(self, urmator, profil):
		radio = getattr(self, "hdsRadio", None)
		if profil == "list":
			if radio is not None and radio.radio:
				radio.lista()
			else:
				self.openServiceList()
			return
		if radio is not None and radio._zap(1 if urmator else -1):
			return
		if urmator:
			self.zapDown()
		else:
			self.zapUp()

	def hdsTastaDisponibila(self, tasta):
		if not self.execing:
			return False
		# Channel application and radio screen keep their keys.
		if hdsHbbtvDeschisa():
			return False
		if tasta == "recall":
			# Subservice navigation and timeshift keep their native bindings.
			subcanale = self.get("SubserviceQuickzapAction")
			return not (subcanale is not None and subcanale.enabled) and self.hdsAsezarePrivitActiva()
		if tasta == "red" and getattr(self, "hdsRosuLuat", False):
			return False
		radio = getattr(self, "hdsRadio", None)
		if tasta in ("green", "yellow", "blue") and radio is not None and radio._tastaColorata():
			return False
		# In timeshift digits remain for scrolling, including when held.
		if tasta.startswith("number_") and self.timeshift_enabled:
			return False
		# Volume or channel on LEFT/RIGHT leaves the scroll arrows (timeshift, pause) and the second bar, like the
		# "Left and right on viewing" setting (_hdsTastePrivitActive); a live internet stream is not scrolling (_hdsFluxInDirect).
		if tasta in ("left", "right"):
			from Components.HdsTasteRapide import actiune_aleasa
			if actiune_aleasa(tasta + "_short") in ("volume_up", "volume_down", "zap_next", "zap_previous") and \
					not self._hdsTastePrivitActive() and not getattr(self, "_hdsFluxInDirect", lambda: False)():
				return False
		return True

	def hdsPornesteTastaLunga(self, buton, actiune, lunga=None):
		"""Dispatch a shortcut and keep plugin failures inside the info bar."""
		if not self.hdsTastaDisponibila(buton):
			return False
		try:
			# The allocator can recognize a hold before the native long flag.
			# A missing release can also leave that flag set for the next key.
			if lunga is None:
				taste = getattr(self, "hdsTasteAlocate", None)
				lunga = buton in taste.lungi if taste is not None else self.LongButtonPressed
			cheie = buton + ("_long" if lunga else "")
			if self.ButtonSetupGlobal(cheie) != 0:
				return True
			hdsFaActiuneaLunga(self, actiune)
			if buton in ("left", "right") and actiune == "channellist":
				from Components.HdsTasteRapide import optiune
				lista = self.session.current_dialog
				if optiune("hds_asezare_taste") == "neutrino_buchete" and hasattr(lista, "hdsLateralBuchet"):
					# Release remains for opening; repeats do not give pages in the new list.
					lista.hdsLateralBuchetApasat = True
		except Exception as e:
			print("[InfoBar] %s tinut apasat (%s): %s: %s" % (buton, actiune, type(e).__name__, e))
			from Screens.MessageBox import MessageBox
			self.session.open(MessageBox, _("Acțiunea acestei taste nu a pornit. Încearcă din meniu; detaliile sunt în jurnal."),
				MessageBox.TYPE_INFO, timeout=6)
		return True

	def subserviceSelection(self):
		"""GREEN short follows the common choice, default Extensions and applications (subchannels are in the Extensions list)."""
		actiune = hdsActiuneVerdeScurt()
		if actiune != "none":
			self.hdsPornesteTastaLunga("green", actiune, lunga=False)

	def hdsLayoutBara(self):
		# A skin reload replaces both the window and its children.
		self.hdsPozitieBara = None
		self._hdsBaraRidicata = None
		self.hdsAseazaBara()

	def hdsAseazaBara(self):
		if self.instance is None:
			return
		from enigma import ePoint, getDesktop
		p = self.instance.position()
		if self.hdsPozitieBara is None:
			self.hdsPozitieBara = (p.x(), p.y())
		ridica = getattr(getattr(config.usage, "hds_bara_externa_sus", None), "value", False)
		if ridica and getattr(getattr(config.usage, "hds_bara_sus", None), "value", False):
			ridica = False
		if ridica or getattr(self, "_hdsBaraRidicata", None) is not None:
			from skin import dosareSkinStraine
			if getattr(self, "hdsSursaTema", None) in dosareSkinStraine:
				from Components.HdsTemaExterna import ridicaBara
				x, y = self.hdsPozitieBara
				y = ridicaBara(self, y, getDesktop(0).size().height(), ridica)
				if ridica:
					self.instance.move(ePoint(x, y))
					return
		x, y = self.hdsPozitieBara
		if getattr(getattr(config.usage, "hds_bara_sus", None), "value", False) and not getattr(self, "hdsBaraReglata", False):
			y = max(12, getDesktop(0).size().height() // 25)
		self.instance.move(ePoint(x, y))

	HDS_ETICHETA_AMANARE_MS = 100

	def hdsEtichetaAit(self):
		# A late AIT must not hide a poster. The poster has its own show hook.
		self.hdsEtichetaRosuAmanat(poster=False)

	def hdsEtichetaRosuAmanat(self, poster=True):
		"""Schedule one refresh without pushing the deadline back on every event."""
		if poster:
			self._hdsPosterPending = True
		ceas = getattr(self, "hdsCeasEticheta", None)
		if ceas is None:
			self.hdsEtichetaRosu()
			return
		if not ceas.isActive():
			ceas.start(self.HDS_ETICHETA_AMANARE_MS, True)

	def hdsEtichetaRosu(self):
		"""Skin recording label follows the real meaning of the key."""
		if getattr(self, "_hdsPosterPending", False):
			self._hdsPosterPending = False
			poster = getattr(self, "hdsPoster", None)
			if poster:
				poster.schimba()
		from Components.HdsTasteRapide import sens_tasta, text_actiune
		actiune = sens_tasta("live", "red", hbbtv=hdsHbbtvDisponibil(self))
		if actiune == "default":
			actiune = "record" if config.misc.rcused.value == 1 else "none"
		text = "" if actiune == "none" else text_actiune(actiune)
		vizibil = self.get("ShowRecordOnRed")
		if vizibil is not None:
			vizibil.setBoolean(bool(text))
		surse = (self.get("RecordingPossible"), self.get("ShowRecordOnRed"))
		for renderer in getattr(self, "renderer", ()):
			if renderer.__class__.__name__ != "FixedLabel":
				continue
			sursa = getattr(renderer, "source", None)
			while sursa is not None:
				if any(sursa is s for s in surse if s is not None):
					instanta = getattr(renderer, "instance", None)
					if instanta is not None:
						instanta.setText(text)
					break
				sursa = getattr(sursa, "source", None)

	def hdsFavorite(self):
		# like the blue key in the channel list: bouquet list (favorites), then the list opens
		self.servicelist.showFavourites()
		self.session.execDialog(self.servicelist)

	# FAV has two meanings: short press works on release, long press on flagLong; on press
	# (favoriteApasat) only the sign is deleted, like on the AUDIO key (InfoBarAudioSelection)
	def hdsFavoriteApasat(self):
		self.hdsFavLung = False
		self.hdsFavApasat = True

	def hdsFavoriteLung(self):
		if not getattr(self, "hdsFavApasat", False) or getattr(self, "hdsFavLung", False):
			return
		self.hdsFavLung = True
		self.hdsFavApasat = False
		hdsFavoriteCanalVazut(self)

	def hdsFavoriteEliberat(self):
		if not getattr(self, "hdsFavApasat", False):
			return
		self.hdsFavApasat = False
		self.hdsFavorite()

	def hdsFormatImagine(self):
		hdsAlegeFormatImagine(self.session)

	def hdsSetariVideo(self):
		hdsDeschideSetariVideo(self.session)

	def hdsTeletext(self):
		hdsTeletextSauMesaj(self)

	# fromMovieSelection: plugins written for other images (file manager FileCommander) give False when the movie doesn't come from
	# the movie list; there the player no longer returns to the list at the end. For us the player doesn't open the list on exit
	# anyway, so the argument is received and that's it.
	def movieSelected(self, service, fromMovieSelection = True):
		if service is not None:
			if fromMovieSelection:
				self.session.openWithCallback(self.hdsDupaFilm, MoviePlayer, service, hds_lista_origine=True)
			else:
				self.session.open(MoviePlayer, service)

	def hdsDupaFilm(self, destinatie=None):
		if destinatie == "hds-lista":
			self.showMovies()

class MoviePlayer(InfoBarBase, InfoBarShowHide, \
		InfoBarMenu, \
		InfoBarSeek, InfoBarShowMovies, InfoBarAudioSelection, InfoBarSubtitleSelection, HelpableScreen, InfoBarNotifications,
		InfoBarServiceNotifications, InfoBarPVRState, InfoBarCueSheetSupport, InfoBarSimpleEventView,
		InfoBarMoviePlayerSummarySupport, InfoBarSubtitleSupport, Screen, InfoBarTeletextPlugin,
		InfoBarServiceErrorPopupSupport, InfoBarExtensions, InfoBarPlugins, InfoBarPiP, InfoBarFilmRefuz,
		InfoBarScreenSaver):

	ENABLE_RESUME_SUPPORT = True
	ALLOW_SUSPEND = True
	# True: a channel started over the movie from anywhere also closes the screens under the player (Components/HdsLaCanal.py);
	# a player opened by a plugin of others leaves the plugin's screens as they are
	hdsInchideDedesubt = False
		
	def __init__(self, session, service, lastservice=None, streamMode=False, hds_lista_origine=False):
		Screen.__init__(self, session)
		self.hdsListaOrigine = hds_lista_origine
		self.hdsRevinoLista = False
		self.streamMode = bool(streamMode)
		self.ENABLE_RESUME_SUPPORT = not self.streamMode
		
		# HDSatelit (Viper keys): EPG = recorded program details, the two keys with screen drawing
		# as in the bar; SUBT key via InfoBarSubtitleSelection (missing from player)
		self["actions"] = HelpableActionMap(self, "MoviePlayerActions",
			{
				"leavePlayer": (self.leavePlayer, _("leave movie player...")),
				"eventInfo": (self.openEventView, _("show event details")),
				"formatImagine": (self.hdsFormatImagine, _("Aspect ratio")),
				"setariVideo": (self.hdsSetariVideo, _("A/V Settings")),
				"teletext": (self.hdsTeletext, _("View teletext...")),
			})
		
		self.allowPiP = False
		
		for x in HelpableScreen, InfoBarShowHide, InfoBarMenu, \
				InfoBarBase, InfoBarSeek, InfoBarShowMovies, \
				InfoBarAudioSelection, InfoBarSubtitleSelection, InfoBarNotifications, InfoBarSimpleEventView, \
				InfoBarServiceNotifications, InfoBarPVRState, InfoBarCueSheetSupport, \
				InfoBarMoviePlayerSummarySupport, InfoBarSubtitleSupport, \
				InfoBarTeletextPlugin, InfoBarServiceErrorPopupSupport, InfoBarExtensions, \
				InfoBarPlugins, InfoBarPiP, InfoBarFilmRefuz, InfoBarScreenSaver:
			x.__init__(self)

		from Screens.PVRState import leagaStareaPlayerului
		leagaStareaPlayerului(self)

		# 0.2.6: bookmark editor (Plugins/Extensions/HdsCutListEditor) is the
		# player's, not an extension: a row in the blue key list, only when what is running has bookmarks (cue sheet)
		self.addExtension((self.hdsNumeEditorMarcaje, self.hdsEditorMarcaje, self.hdsAreMarcaje))

		self.lastservice = lastservice if lastservice is not None else session.nav.getCurrentlyPlayingServiceReference()
		# this player's movie: a network address given by a plugin (YouTube live, an IPTV movie) is not a channel started
		# over the movie (hdsVerificaCanalul)
		self.hdsRefFilm = service
		self.hdsRefInainte = session.nav.getCurrentlyPlayingServiceReference()
		session.nav.playService(service)
		self.returning = False
		self.onClose.append(self.__onClose)
		# a channel started over the movie from another place (web, phone apps, web guide): player closes and the channel
		# remains. Otherwise the player remained open on the channel: DOWN opened the movie list, and the radio screen didn't
		# start (main bar wasn't at the top of the stack).
		self.hdsCanalPeste = False
		self.hdsCeasCanal = eTimer()
		self.hdsCeasCanal.callback.append(self.hdsVerificaCanalul)
		self.hdsUrmaritorCanal = ServiceEventTracker(screen=self, eventmap={
			iPlayableService.evStart: self.hdsLaPornire,
		})
		self.onExecBegin.append(self.hdsLaPornire)

	def __onClose(self):
		self.hdsCeasCanal.stop()
		if self.hdsCanalPeste and hdsEsteCanal(self.session.nav.getCurrentlyPlayingServiceReference()):
			# channel started over the movie remains; bar and radio screen take it now. A subtitle started by the player on the
			# channel stops while its window still exists (bar chooses it again, in hdsDupaPlayer), and channel events go from now
			# on to the bar: otherwise they remained the closed player's and no one received them anymore
			if self.subtitles_enabled:
				self.subtitles_enabled = False
			ServiceEventTracker.hdsPreiaServiciul()
			hdsDupaPlayer()
			if self.hdsInchideDedesubt:
				from Components.HdsLaCanal import arata
				arata()
			return
		self.session.nav.playService(self.lastservice)

	def hdsLaPornire(self):
		"""At evStart navigation hasn't put the new reference yet, and on returning to the front the response of the screen above
		(movie list) comes after: verification is done immediately after."""
		self.hdsCeasCanal.start(0, True)

	HDS_ASTEPTARE_FILM_MS = 300

	def hdsFilmulPorneste(self):
		"""True while the movie of this player was asked for but does not run yet (hdsPornireInAsteptare): position, length and
		tracks read now would be those of the channel before it."""
		return hdsPornireInAsteptare(self.session.nav, getattr(self, "hdsRefFilm", None))

	def hdsVerificaCanalul(self):
		"""If a channel is running (not a file from disk and not the movie given to the player), the player closes and the
		channel remains. With another screen on top (movie list, stop question) it closes when it reaches the front again.
		The channel that ran before the movie does not count while the movie is still starting: the player closed itself and the
		movie went on under the page it was started from, only its sound heard (EMD2112A, Eduard 21.12.2026 11:24)."""
		nav = self.session.nav
		film = getattr(self, "hdsRefFilm", None)
		if hdsPornireInAsteptare(nav, film):
			self.hdsCanalPeste = False
			self.hdsCeasCanal.start(self.HDS_ASTEPTARE_FILM_MS, True)
			return
		curent = nav.getCurrentlyPlayingServiceReference()
		inainte = getattr(self, "hdsRefInainte", None)
		if not hdsEsteCanal(curent) or hdsAcelasiServiciu(curent, film) or (
				# our movie at another address, given by a resolver or by an extension of the start
				hdsAcelasiServiciu(getattr(nav, "originalPlayingServiceReference", None), film) and
				(inainte is None or curent != inainte)):
			self.hdsCanalPeste = False
			return
		self.hdsCanalPeste = True
		if self.session.current_dialog is not self or not self.execing:
			return
		print("[MoviePlayer] a pornit un canal peste film: playerul se inchide, canalul ramane")
		self.close()

	def hdsNumeEditorMarcaje(self):
		return _("Editor marcaje")

	def hdsAreMarcaje(self):
		"""True when what is running now has bookmarks (cue sheet): recordings, not streams without bookmarks."""
		service = self.session.nav.getCurrentService()
		return service is not None and service.cueSheet() is not None

	def hdsEditorMarcaje(self):
		try:
			from Plugins.Extensions.HdsCutListEditor.plugin import deschide
		except ImportError as e:
			print("[MoviePlayer] editorul de marcaje lipseste:", e)
			return
		deschide(self.session)

	def handleLeave(self, how):
		self.is_closing = True
		if how == "ask":
			if config.usage.setup_level.index < 2: # -expert
				list = (
					(_("Yes"), "quit"),
					(_("No"), "continue")
				)
			else:
				# own texts: the old ones were translated "recording list" / "this recording" also for movies
				list = (
					(_("Yes"), "quit"),
					(_("Da, înapoi la lista de filme"), "movielist"),
					(_("Da, și șterge filmul"), "quitanddelete"),
					(_("No"), "continue"),
					(_("No, but restart from begin"), "restart")
				)

			from Screens.ChoiceBox import ChoiceBox
			# same text for movies and recordings (old text was translated "... of this recording"); window sized to
			# the list (HdsFilmOprire2 or HdsFilmOprire5 in HDSatelit/skin.xml), on other skins ChoiceBox
			self.session.openWithCallback(self.leavePlayerConfirmed, ChoiceBox, title=_("Oprești redarea?"), list = list,
				skin_name = ["HdsFilmOprire%d" % len(list)])
		else:
			self.leavePlayerConfirmed([True, how])

	def leavePlayer(self):
		self.handleLeave(config.usage.on_movie_stop.value)

	def hdsIesirePrivire(self):
		"""EXIT hides the bar first, then returns to the screen from which the movie started."""
		if not self.execing or self.session.current_dialog is not self:
			return 0
		from Components.HdsTasteRapide import optiune
		alegere = optiune("hds_exit_film")
		if self.shown or self._hdsSecondaVizibila():
			self.hide()
		else:
			self.hdsRevinoLista = True
			self.handleLeave(alegere if alegere in ("ask", "movielist", "quit") else "quit")
		return 1

	def hdsPeBara(self, x, y):
		"""0..1 of the movie when (x, y) is on the progress bar the theme shows, otherwise None."""
		if not self.shown:
			return None
		for r in getattr(self, "renderer", ()):
			if r.__class__.__name__ not in ("Progress", "PositionGauge") or r.instance is None or not r.instance.isVisible():
				continue
			p, s = r.instance.getAbsolutePosition(), r.instance.size()
			if s.width() > 0 and p.x() <= x < p.x() + s.width() and p.y() - 14 <= y < p.y() + s.height() + 14:
				return (x - p.x()) / float(s.width())
		return None

	def hdsGestMouse(self, fel, x=None, y=None, clicuri=1, pasi=0, **kwargs):
		"""Mouse on the progress bar of a movie from the network: a click jumps there, the wheel opens the winding on the bar
		(Components/HdsDerulare.py). Everywhere else the click and the wheel do what they did."""
		if fel not in ("clic", "dublu", "rotita") or x is None or y is None or not self.execing:
			return None
		parte = self.hdsPeBara(x, y)
		if parte is None:
			return None
		from Components import HdsDerulare
		loc = HdsDerulare.locul(self.session)
		if loc is None:
			return None
		if fel == "rotita":
			self.hdsDeruleaza(0, -int(pasi) * config.seek.selfdefined_13.value)
			return {"facut": "derulare", "ecran": self.__class__.__name__}
		t = HdsDerulare.Tinta(loc[0], loc[1])
		t.pune(parte * loc[1])
		self.doSeekRelative(int((t.tinta - loc[0]) * 90000))
		return {"facut": "bara", "ecran": self.__class__.__name__}

	def hdsFormatImagine(self):
		hdsAlegeFormatImagine(self.session)

	def hdsSetariVideo(self):
		hdsDeschideSetariVideo(self.session)

	def hdsTeletext(self):
		hdsTeletextSauMesaj(self)

	def deleteConfirmed(self, answer):
		if answer:
			self.leavePlayerConfirmed((True, "quitanddeleteconfirmed"))
		else:
			# movie is not deleted and player remains: resume question and refusal message work again
			self.is_closing = False
			self.hdsRevinoLista = False

	def leavePlayerConfirmed(self, answer):
		answer = answer and answer[1]

		if answer in ("quitanddelete", "quitanddeleteconfirmed"):
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			from enigma import eServiceCenter
			serviceHandler = eServiceCenter.getInstance()
			info = serviceHandler.info(ref)
			name = info and info.getName(ref) or _("this recording")

			if answer == "quitanddelete":
				from Screens.MessageBox import MessageBox
				self.session.openWithCallback(self.deleteConfirmed, MessageBox, _("Do you really want to delete %s?") % name)
				return

			elif answer == "quitanddeleteconfirmed":
				offline = serviceHandler.offlineOperations(ref)
				if offline.deleteFromDisk(0):
					from Screens.MessageBox import MessageBox
					self.session.openWithCallback(self.close, MessageBox, _("You cannot delete this!"), MessageBox.TYPE_ERROR)
					return

		if answer in ("quit", "quitanddeleteconfirmed"):
			if getattr(self, "hdsListaOrigine", False) and getattr(self, "hdsRevinoLista", False):
				self.close("hds-lista")
			else:
				self.close()
		elif answer == "movielist":
			if getattr(self, "hdsListaOrigine", False):
				self.close("hds-lista")
				return
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			self.returning = True
			# after a refused movie (InfoBarFilmRefuz) the cursor moves to the next movie
			urmatorul = getattr(self, "hdsListaUrmatorul", False)
			self.hdsListaUrmatorul = False
			from Screens.MovieSelection import MovieSelection
			self.session.openWithCallback(self.movieSelected, MovieSelection, ref, urmatorul)
			self.session.nav.stopService()
		else:
			# player remains ("No", "No, from the beginning", pause at the end, EXIT on question): resume question
			# and refusal message work again
			self.is_closing = False
			self.hdsRevinoLista = False
			if answer == "restart":
				self.doSeek(0)
				self.setSeekState(self.SEEK_STATE_PLAY)

	def doEofInternal(self, playing):
		if not self.execing:
			return
		if not playing :
			return
		self.handleLeave(config.usage.on_movie_eof.value)

	def showMovies(self):
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		from Screens.MovieSelection import MovieSelection
		self.session.openWithCallback(self.movieSelected, MovieSelection, ref)

	def movieSelected(self, service):
		if service is not None:
			self.is_closing = False
			self.hdsRefFilm = service
			self.hdsRefInainte = self.session.nav.getCurrentlyPlayingServiceReference()
			self.session.nav.playService(service)
			self.returning = False
		elif self.returning:
			self.close()

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['InfoBar.__init__'])

# Explicit import of all names also keeps the screen available on request.
__all__ = [nume for nume in globals() if not nume.startswith('_')] + ['MovieSelection']
