# Modificat de moneasoftware.com si hdsatelit.com, 2026
from Tools.Profile import profile

# Configurarea trebuie sa existe inaintea barei, fara importarea ecranului filmelor.
from Components.UsageConfig import InitMovieListConfig
InitMovieListConfig()


def __getattr__(nume):
	# Pastreaza numele exportat pentru extensii; ecranul se incarca la folosire.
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
	"""Alegerea sunetului ceruta de playerele externe, prin preferintele imaginii."""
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

# HDSatelit (tastele Viper): tastele telecomenzii Viper care n-aveau nicio actiune in imagine (EPG,
# Mplay, Timer, Portal, FAV si doua din cele trei taste cu desen de ecran) primesc una aici. Contextele sunt folosite
# numai de bara (HdsInfobarActions) si de playerul inregistrarilor (MoviePlayerActions), ca sa nu apara
# „unknown action ... typo in keymap?” in alte ecrane care folosesc contextele comune. Sensul tastelor e cel obisnuit in enigma2
# (data/keymap.xml): KEY_EPG = EPGPressed, KEY_LIST = showMediaPlayer, KEY_TIME = openTimerList,
# KEY_WWW = showWWW, KEY_FAVORITES = openBouquetList, KEY_MODE = aspectSelection, KEY_SWITCHVIDEOMODE = vmodeSelection.
# Pe Viper desenul cu benzi laterale e pe tasta din mijloc (227), deci formatul imaginii
# e acolo (KEY_VMODE = toggleAspectRatio, legatura obisnuita); tasta din stanga (373) deschide setarile A/V.
# A treia tasta cu desen de ecran (438) si Print Screen de pe o tastatura USB fac captura ecranului: legarea globala din
# Components/HdsCapturi.py le ia pe orice ecran; actiunea "captura" de aici ramane pentru bara cand aceea lipseste.

def hdsAlegeFormatImagine(session):
	"""lista formatelor de imagine (config.av.aspectratio, ca in Setari); alegerea se aplica prin notificatorul din
	Components/AVSwitch.py si se salveaza pe loc"""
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
	"""TTX: un vizualizator de teletext instalat ca plugin, daca exista; altfel al imaginii (Screens/HdsTeletext.py);
	fara el (nucleu vechi), un mesaj limpede, nu o tasta moarta"""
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
	"""ROSU pe televizorul live: aplicatia HbbTV a canalului (Components/HdsHbbtvPornire.py). Fara aplicatie de
	pornit, 0: tasta merge mai departe, ca inainte."""
	# Browserul unui plugin care s-a inregistrat foloseste acelasi buton rosu.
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
	"""FAV tinut apasat pe bara (si cand esti pe canal, nu numai in lista):
	canalul de acum intra in Favorite (Favorite TV sau radio, dupa canal), prin aceeasi functie ca tasta FAV din lista
	si steluta din web (Components/HdsFavorite.py). E deja acolo: intrebarea scurta de scoatere, cu Da ales. Ce s-a
	facut spune un mesaj care dispare singur dupa 3 s."""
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
	"""Portal (KEY_WWW): lista extensiilor, fara intrebare, si peste ea, cateva secunde, starea HbbTV a canalului
	(Components/HdsPortal.py). Fara modul, numai lista extensiilor."""
	try:
		from Components import HdsPortal
	except ImportError as e:
		print("[InfoBar] tasta Portal: HdsPortal lipseste:", e)
		from Screens.PluginBrowser import PluginBrowser
		ecran.session.open(PluginBrowser)
		return
	HdsPortal.apasaPortal(ecran)


def hdsAcelasiServiciu(a, b):
	"""True cand doua referinte duc la acelasi lucru redat: acelasi fel (4097, 5002...) si aceeasi cale (adresa)."""
	try:
		return a is not None and b is not None and a.type == b.type and (a.getPath() or "") == (b.getPath() or "")
	except Exception:
		return False


def hdsEsteCanal(ref):
	"""True cand referinta e a unui canal (TV, radio, flux din retea), nu a unui fisier de pe disc (filmele si
	inregistrarile au calea lor, care incepe cu /)."""
	if ref is None or not ref.valid():
		return False
	return not (ref.getPath() or "").startswith("/")


_hdsCeasDupaPlayer = []


def hdsDupaPlayer():
	"""Playerul de filme s-a inchis fiindca a pornit un canal peste film: evStart-ul canalului l-a primit playerul
	(era in varful stivei barelor), nu bara. Dupa ce bara ajunge din nou in fata, ecranul radio si bara se potrivesc
	cu ce merge, ca la un zap obisnuit."""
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
	# evStart si evUpdatedInfo ale canalului le-a primit playerul: bara alege acum sunetul si subtitrarea, ca dupa un zap
	# (fara asta canalul ramanea fara subtitrare pana la zapul urmator)
	try:
		alege = getattr(ib, "hdsAlegeDinNou", None)
		if alege is not None:
			alege()
	except Exception as e:
		print("[InfoBar] pistele dupa playerul inchis de un canal: %s" % e)


def hdsDeschideSetariVideo(session):
	"""rezolutia si frecventa, spatiul de culoare, HDR: Screens/VideoSetup.py, care intreaba dupa schimbare si se
	intoarce singur la modul vechi daca televizorul nu arata imaginea"""
	from Screens.VideoSetup import VideoSetup
	session.open(VideoSetup)


def hdsHbbtvDeschisa():
	"""Aplicatia HbbTV e deschisa acum (Components/HdsHbbtvPornire.deschisa); False fara modul."""
	try:
		from Components import HdsHbbtvPornire
	except ImportError:
		return False
	return HdsHbbtvPornire.deschisa()


def hdsHbbtvDisponibil(ecran):
	"""Aceeasi disponibilitate pentru tasta rosie si etichetele ei."""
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
		# NAV10 (0.8.0): memoria nu mai ascunde ROSU; cu putina memorie aplicatia porneste oricum, cu anuntul pentru stick
		# (HdsHbbtvPornire._memoriePutina)
		return True
	except Exception:
		return False


def hdsHbbtvAitInAsteptare(ecran):
	"""ROSU apasat imediat dupa un zap, cat AIT-ul canalului nu e citit inca (HdsHbbtvPornire.ait_in_asteptare): tasta
	merge totusi la HdsHbbtvPornire, care o tine minte pana vine AIT-ul. Etichetele raman dupa hdsHbbtvDisponibil."""
	if ecran is None or getattr(ecran, "timeshift_enabled", False):
		return False
	try:
		from Components import HdsHbbtvPornire as H
		mediu = H.Mediu(ecran.session)
		return bool(mediu.hbbtv_pornit()) and H.ait_in_asteptare(mediu.rezumat_canal()[0])
	except Exception:
		return False


def hdsFaActiuneaLunga(ecran, actiune):
	"""Actiunile comune ale tastelor, cu ecranele si verificarile lor obisnuite."""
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
		# lista direct in "Transponder curent" (ChannelSelection.hdsDeschideTransponderul); EXIT urca in lista lui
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
		# lista canalelor recente (Screens/HdsIstoricCanale.py); OK porneste canalul ales
		from Screens.HdsIstoricCanale import HdsIstoricCanale
		ecran.session.open(HdsIstoricCanale, ecran)
	elif actiune == "infobar":
		ecran.doShow()
	elif actiune == "infobar_fixed":
		# prima bara fixa pe ecran pana la a doua apasare (InfoBarShowHide.hdsComutaBaraFixa, CR4 0.7.8)
		ecran.hdsComutaBaraFixa()
	elif actiune == "mozaic":
		# toate canalele TV ale transponderului canalului de acum, pe 2, 4 sau 9 celule (Screens/HdsMozaic.py)
		from Screens.HdsMozaic import HdsMozaic
		ecran.session.open(HdsMozaic, ecran)
	elif actiune == "vpn":
		# ecranul VPN, ca din Setari > Retea & Internet > VPN (aceeasi conditie ca intrarea din menu.xml)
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
	elif actiune == "captura":
		ecran.hdsCaptura()
	elif actiune == "reload_skin":
		# RLS6: tema citita din nou de pe disc, fara repornire (skin.reincarcaTema); raspunsul pe ecran, si cand nu merge
		from skin import reincarcaTema
		from Screens.MessageBox import MessageBox
		bun, mesaj = reincarcaTema()
		ecran.session.open(MessageBox, mesaj, MessageBox.TYPE_INFO if bun else MessageBox.TYPE_ERROR, timeout=6 if bun else 0)
	elif actiune in ("zap_next", "zap_previous"):
		# ca CH+/CH- cu "Schimba canalul": pe ecranul radio postul urmator sau anterior
		canal = getattr(ecran, "hdsCanalDinProfil", None)
		if canal is None:
			print("[InfoBar] %s: ecranul %s nu schimba canalul" % (actiune, type(ecran).__name__))
			return
		canal(actiune == "zap_next", "zap")
	elif actiune in ("volume_up", "volume_down"):
		# ca tastele VOL, cu bara de volum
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
	"""Canalul de acum are subcanale (aceeasi intrebare ca InfoBarSubserviceSelection.subserviceSelection)."""
	service = session.nav.getCurrentService()
	subservices = service and service.subServices()
	n = subservices and subservices.getNumberOfSubservices()
	return bool(n and n > 0)


def hdsActiuneVerdeScurt():
	"""VERDE foloseste aceeasi alegere ca editorul, webul si ajutorul."""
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
		# OE-Alliance: True cand tasta apasata acum e tinuta (steagul 3), pana la urmatoarea tasta; pluginurile (EPGSearch)
		# despart asa apasarea scurta de cea lunga. Steagurile le tine InfoBarUnhandledKey.actionA, prima la fiecare tasta.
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

		# HDSatelit: tastele Viper fara actiune inainte (vezi hdsAlegeFormatImagine mai sus)
		self["HdsTasteActions"] = HelpableActionMap(self, "HdsInfobarActions",
			{
				"ghidProgram": (self.hdsGhidBuchetCurent, _("Ghidul buchetului curent")),
				"mediaPlayer": (self.hdsMediaPlayer, _("Media player")),
				"listaTimere": (self.hdsListaTimere, _("Înregistrări programate")),
				"extensii": (self.hdsPortal, _("Portal")),
				# FAV: scurt (la eliberare) lista pe Favorite, ca pana acum; tinut apasat canalul de acum in Favorite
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

		# Numai bara live. Alte ecrane isi pastreaza hartile proprii.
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

		# Subcanalele raman accesibile si din lista extensiilor.
		self.addExtension((lambda: _("Subcanale"), lambda: InfoBarSubserviceSelection.subserviceSelection(self),
			lambda: hdsAreSubcanale(self.session)), "red")

		self.helpList.append((self["actions"], "InfobarActions", [("showMovies", _("view recordings..."))]))
		self.helpList.append((self["actions"], "InfobarActions", [("showRadio", _("hear radio..."))]))

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evUpdatedEventInfo: self.__eventInfoChanged
			})

		self.hdsPornesteEcranRadio()
		# Panoul vremii citeste aceleasi alegeri ca afisajul si pagina web.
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
		# intrarea in standby (Screens/Standby.py creste config.misc.standbyCounter) uita inceputul emisiunii tinut minte:
		# la trezire acelasi canal porneste din nou cu ecranul Standby inca deasupra barei (serviceStarted fara execing si
		# fara canal nou, deci fara current_begin_time = 0), iar primul EIT de dupa trezire ar fi luat drept emisiune noua
		# daca emisiunea s-a schimbat in standby (bara aparea singura la cateva secunde dupa trezire). Acum primul EIT
		# e emisiunea de acum; „Bara la schimbarea emisiunii” merge ca inainte pentru emisiunile noi de dupa trezire.
		config.misc.standbyCounter.addNotifier(self.hdsLaStandby, initial_call=False)
		# textul marit: orele emisiunii de acum din bara nu se mai lipesc de titlu (getattr: ecranele false ale probelor)
		getattr(self, "onLayoutFinish", []).append(self.hdsOreleMarite)
		getattr(self, "onLayoutFinish", []).append(self.hdsEtichetaRosu)
		self.onShow.append(self.hdsEtichetaRosu)
		self.hdsPozitieBara = None
		self.onShow.append(self.hdsAseazaBara)
		self.onLayoutFinish.append(self.hdsAseazaBara)
		# HBV1312A: evenimentele zap-ului vin de mai multe ori la rand (evUpdatedInfo, evUpdatedEventInfo); eticheta se
		# reface o singura data, dupa ce bucla a citit si tastele sosite intre timp (Emi2027: tastele intarziate la zap)
		self.hdsCeasEticheta = eTimer()
		self.hdsCeasEticheta.callback.append(self.hdsEtichetaRosu)
		self.hdsUrmaritorEticheta = ServiceEventTracker(screen=self, eventmap={
			iPlayableService.evUpdatedInfo: self.hdsEtichetaRosuAmanat,
			iPlayableService.evUpdatedEventInfo: self.hdsEtichetaRosuAmanat,
		})
		# temele straine (numele standard OE-Alliance): etichetele butoanelor colorate ale barei, goale; numai sub alta tema
		from Components.HdsNumeStandard import adauga
		from Components.Label import Label
		for nume in ("key_red", "key_green", "key_yellow", "key_blue"):
			adauga(self, nume, Label)
		assert InfoBar.instance is None, "class InfoBar is a singleton class and just one instance of this class is allowed!"
		InfoBar.instance = self
		# Intrarea nu asteapta decorul: pachetele timpurii ale mouse-ului trebuie primite.
		try:
			from Components import HdsMouseUsb
			HdsMouseUsb.porneste(self.session)
		except ImportError as e:
			print("[InfoBar] mouse-ul USB lipseste:", e)
		# BTF1512A: controlerele de jocuri (PlayStation, Xbox, generice) pe cablu USB si prin Bluetooth, ca o telecomanda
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
		# VDU1412A 20:40 (Eduard 20:32): la prima pornire meniul si a doua bara se pregatesc INAINTE ca interfata sa fie
		# aratata (onLayoutFinish ruleaza in applySkin, inaintea execBegin/show), cu bara de pornire pe ecran;
		# Components/HdsEtapaPornire.py. Ultimul in onLayoutFinish, dupa pornirile mixinurilor.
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
		"""Leaga numai intrarea usoara; ferestrele radio se fac la prima folosire."""
		self.hdsListaRadioDeschisa = False
		self.hdsRadio = None
		# FXC1 (28.11.2026, JRN1 A7): config.hds_radio (numai setarile, nu ferestrele) se face aici, cu limba activa, cum
		# se facea inainte de RDI5 (ca068148e, 20.11): Preferinte afisaj are randul config.hds_radio.numai_sunet, iar fara
		# sectiune ecranul cadea cu SetareLipsa hds_radio cat radioul nu fusese deschis (6 receptoare, 0.7.8-0.7.9)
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
		"""Fabrica folosita numai de legatura usoara la intrarea legitima in radio."""
		from Screens import HdsEcranRadio
		return HdsEcranRadio.faLegatura(self)

	def __onClose(self):
		InfoBar.instance = None

	# cat ramane intre capatul titlului emisiunii si ora de inceput de langa el, cu textul marit
	HDS_LOC_TITLU_ORA = 12

	def hdsOreleMarite(self):
		"""Textul marit (Marimea textului peste 100 %): orele emisiunii de acum din bara (ClockToText peste EventTime
		StartTime / EndTime, ca in tema Pro: inceputul aliniat la dreapta, langa titlu, apoi sfarsitul) aveau caseta
		facuta pentru 100 %, iar la 130 % inceputul iesea spre stanga pana in capatul titlului ("...(219)11:45- 12:15").
		O caseta de ora mai ingusta decat ora (masurata cu "88:88" in fontul ei) creste: cea aliniata la dreapta spre
		stanga, cealalta spre dreapta; un titlu de pe acelasi rand se opreste la HDS_LOC_TITLU_ORA px inaintea textului
		orei, iar un titlu din dreapta unei ore aliniate la stanga ("Urmeaza 11:45 titlul") incepe la fel de departe dupa ea
		(titlul care nu incape deruleaza). Geometria nu depinde de text: se potriveste o data, la asezare. La 100 % nu se
		schimba nimic."""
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
						continue   # alt rand
					if dreapta and tp.x() < x:
						# ora aliniata la dreapta, titlul in stanga ei: titlul se opreste inaintea inceputului textului orei
						capat = x + w - nevoie - self.HDS_LOC_TITLU_ORA
						if tp.x() + tz.width() > capat:
							t.resize(eSize(max(1, capat - tp.x()), tz.height()))
					elif not dreapta and tp.x() > x:
						# ora aliniata la stanga, titlul in dreapta ei: titlul incepe dupa capatul textului orei
						inceput = x + nevoie + self.HDS_LOC_TITLU_ORA
						if tp.x() < inceput:
							t.move(ePoint(inceput, tp.y()))
							t.resize(eSize(max(1, tp.x() + tz.width() - inceput), tz.height()))
		except Exception as e:
			print("[InfoBar] orele cu textul marit: %s" % e)

	def hdsLaStandby(self, configElement=None):
		"""La intrarea in standby: inceputul emisiunii tinut minte se uita (vezi notifierul din __init__)."""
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
					# emisiunea altui post nu e o emisiune noua: postul s-a schimbat fara serviceStarted la bara, deci
					# inceputul emisiunii postului vechi a ramas (lista radio separata o trateaza la inchidere,
					# hdsDupaListaRadio; aici raman celelalte cai). Pe un post de radio cu ecranul radio si „Bara la
					# schimbarea postului” pe Nu bara nu se arata; pe TV si cu Da ramane ca inainte
					radio = getattr(self, "hdsRadio", None)
					if alt_post and radio is not None and radio.faraBaraLaZap():
						return
					self.doShow()

	def hdsAltPostLaEmisiune(self):
		"""True cand emisiunea citita acum e a altui post decat emisiunea citita data trecuta (referinta tinuta in
		hdsRefEmisiune)."""
		text = self.hdsRefCurenta()
		alt = text != self.hdsRefEmisiune
		self.hdsRefEmisiune = text
		return alt

	def hdsRefCurenta(self):
		"""Textul referintei serviciului care merge acum ("" fara serviciu)."""
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		return ref.toString() if ref is not None else ""

	def hdsDupaListaRadio(self):
		"""Dupa lista radio separata (ChannelSelectionRadio, InfoBarBase): evStart-ul posturilor pornite din ea l-a
		primit lista, nu bara, iar Session.popCurrent arata din nou bara daca ea se vedea cand s-a deschis lista. Cand
		postul s-a schimbat cat lista era deschisa si merge un post de radio cu ecranul radio si „Bara la schimbarea
		postului” pe Nu (faraBaraLaZap), bara face ce face serviceStarted la un zap cu ea in fata: nu ramane pe ecran,
		iar emisiunea de acum a postului nou devine emisiunea citita (0 daca EIT-ul lui n-a sosit inca). Astfel primul
		EIT al postului nou nu e luat drept emisiune noua, iar o emisiune noua reala pe el arata bara ca inainte, si
		cand EIT-ul primei emisiuni a sosit cat lista era deschisa. Pe TV, cu Da si fara schimbare de post nu se
		schimba nimic."""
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

	# metoda __checkServiceStarted era definita de doua
	# ori in aceasta clasa -- Python pastreaza doar ULTIMA definitie, deci aceasta (care oricum
	# apela self.__serviceStarted, o metoda care nici nu exista in clasa) era cod mort, inaccesibil.
	# Stearsa; a doua definitie (mai jos, dupa serviceStarted()) e cea chiar folosita.

	def serviceStarted(self):  #override from InfoBarShowHide
		new = self.servicelist.newServicePlayed()
		if self.execing:
			# pe un post de radio cu ecranul radio pornit bara nu se mai arata singura (setarea „Bara la schimbarea
			# postului”): ecranul radio are deja toate datele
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
		# amandoua listele radio pornesc la deschidere config.radio.lastservice (ChannelSelectionRadio.onCreate, zap-ul
		# din setModeRadio): postul de radio care merge acum (pornit din cautare, din web, din cifre) devine ultimul
		# post, ca tasta RADIO sa nu-l schimbe; un canal TV nu il atinge.
		# faraPornire (sageata sus pe bara TV): numai lista radio, cu cursorul pe ultimul post; canalul de acum merge
		# pana se alege un post cu OK, iar EXIT il lasa neatins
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
			# serviciul de dinainte de lista, pentru hdsDupaListaRadio (lista porneste la deschidere ultimul post)
			self.hdsRefLaListaRadio = self.hdsRefCurenta()
			from Screens.ChannelSelection import ChannelSelectionRadio
			self.session.openWithCallback(self.ChannelSelectionRadioClosed, ChannelSelectionRadio, self, faraPornire)

	def ChannelSelectionRadioClosed(self, *arg):
		if getattr(self, "session", None) is None or getattr(self, "_hdsListaAudioInchisa", False):
			return
		self.hdsListaRadioDeschisa = False
		# chemat dupa Session.popCurrent, deci dupa ce bara a fost aratata din nou (daca se vedea la deschiderea listei)
		self.hdsDupaListaRadio()
		# posturile alese in lista au pornit cat lista era deasupra: ecranul radio se potriveste acum cu ce merge
		leg = getattr(self, "hdsRadio", None)
		if leg is not None:
			leg.dupaListaRadio()
		# textul radio al barei ramane ascuns cat se vede ecranul radio: il are deja pe ecran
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
		# Dupa pornirea aplicatiei canalului nu mai pornim alta actiune lunga.
		self.hdsRosuLuat = bool(rez)
		return rez

	def hdsCaptura(self):
		"""Captura ecranului (Components/HdsCapturi.py, pe un fir; mesajul mic de dupa ea il pune modulul). O eroare
		ramane numai in jurnal."""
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

	# Cifrele pe care data/keymap.xml (InfobarSeekActions) le leaga de derulare (seekdef:N)
	HDS_CIFRE_DERULARE = ("number_1", "number_3", "number_4", "number_6", "number_7", "number_9")

	def hdsCifraPeFlux(self, tasta):
		"""DIG1312B (forum 683, Emi2027): pe un flux de internet in direct cifrele 1/3/4/6/7/9 schimba canalul, ca pe satelit
		(DVB). InfoBarSeek porneste harta derularii (prio -1) si pe fluxurile (eServiceMP3/ServiceApp) care raspund la
		derulare, iar seekdef:N lua cifra inaintea NumberActions (7 = inapoi 5 minute in flux, cifra pierduta din numarul canalului).
		Aceeasi regula ca STANGA/DREAPTA (hdsSagetiPeFlux, _hdsFluxInDirect): filmele, arhiva, pauza si timeshift-ul raman la derulare.
		True daca a deschis numarul canalului."""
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
		"""LRI9: pe un flux de internet in direct STANGA/DREAPTA schimba canalul ca pe satelit, inaintea hartii derularii
		(Components/HdsSageti.stanga_dreapta_pe_flux). True daca a schimbat canalul."""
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
		# o actiune scurta inca in asteptare (alta tasta apasata chiar inainte) porneste intai, ca la orice apasare noua
		try:
			self.hdsTasteAlocate._scurta_asteptata("apasare noua")
		except Exception as e:
			print("[InfoBar] actiunea in asteptare: %s" % e)
		getattr(self, zap)()
		return True

	def hdsAsezarePrivitActiva(self):
		"""Profilul apartine privitului, inclusiv fluxurilor in direct."""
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
		# Aplicatia canalului si ecranul radio isi pastreaza tastele.
		if hdsHbbtvDeschisa():
			return False
		if tasta == "red" and getattr(self, "hdsRosuLuat", False):
			return False
		radio = getattr(self, "hdsRadio", None)
		if tasta in ("green", "yellow", "blue") and radio is not None and radio._tastaColorata():
			return False
		# In timeshift cifrele raman ale derularii, inclusiv la tinere.
		if tasta.startswith("number_") and self.timeshift_enabled:
			return False
		# Volumul sau canalul pe STANGA/DREAPTA lasa sagetile derularii (timeshift, pauza) si celei de-a doua bare, ca
		# setarea "Stanga si dreapta la privit" (_hdsTastePrivitActive); un flux de internet in direct nu e derulare (_hdsFluxInDirect).
		if tasta in ("left", "right"):
			from Components.HdsTasteRapide import actiune_aleasa
			if actiune_aleasa(tasta + "_short") in ("volume_up", "volume_down", "zap_next", "zap_previous") and \
					not self._hdsTastePrivitActive() and not getattr(self, "_hdsFluxInDirect", lambda: False)():
				return False
		return True

	def hdsPornesteTastaLunga(self, buton, actiune):
		"""Porneste actiunea scurta sau lunga; eroarea nu cade in bara."""
		if not self.hdsTastaDisponibila(buton):
			return False
		try:
			cheie = buton + ("_long" if self.LongButtonPressed else "")
			if self.ButtonSetupGlobal(cheie) != 0:
				return True
			hdsFaActiuneaLunga(self, actiune)
			if buton in ("left", "right") and actiune == "channellist":
				from Components.HdsTasteRapide import optiune
				lista = self.session.current_dialog
				if optiune("hds_asezare_taste") == "neutrino_buchete" and hasattr(lista, "hdsLateralBuchet"):
					# Eliberarea ramane a deschiderii; repetarile nu dau pagini in lista noua.
					lista.hdsLateralBuchetApasat = True
		except Exception as e:
			print("[InfoBar] %s tinut apasat (%s): %s: %s" % (buton, actiune, type(e).__name__, e))
			from Screens.MessageBox import MessageBox
			self.session.open(MessageBox, _("Acțiunea acestei taste nu a pornit. Încearcă din meniu; detaliile sunt în jurnal."),
				MessageBox.TYPE_INFO, timeout=6)
		return True

	def subserviceSelection(self):
		"""VERDE scurt urmeaza alegerea comuna, implicit Extensii si aplicatii (subcanalele sunt in Lista extensiilor)."""
		actiune = hdsActiuneVerdeScurt()
		if actiune != "none":
			self.hdsPornesteTastaLunga("green", actiune)

	def hdsAseazaBara(self):
		if self.instance is None:
			return
		from enigma import ePoint, getDesktop
		p = self.instance.position()
		if self.hdsPozitieBara is None:
			self.hdsPozitieBara = (p.x(), p.y())
		x, y = self.hdsPozitieBara
		if getattr(getattr(config.usage, "hds_bara_sus", None), "value", False):
			y = max(12, getDesktop(0).size().height() // 25)
		self.instance.move(ePoint(x, y))

	HDS_ETICHETA_AMANARE_MS = 100

	def hdsEtichetaRosuAmanat(self):
		"""Evenimentele serviciului: o singura refacere a etichetei, putin mai tarziu (fara sa tina zap-ul si tastele)."""
		ceas = getattr(self, "hdsCeasEticheta", None)
		if ceas is None:
			self.hdsEtichetaRosu()
			return
		if not ceas.isActive():
			ceas.start(self.HDS_ETICHETA_AMANARE_MS, True)

	def hdsEtichetaRosu(self):
		"""Eticheta de inregistrare a skinului urmeaza sensul real al tastei."""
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
		# ca tasta albastra din lista de canale: lista buchetelor (favoritele), apoi lista se deschide
		self.servicelist.showFavourites()
		self.session.execDialog(self.servicelist)

	# FAV are doua sensuri: apasarea scurta lucreaza la eliberare, cea lunga la flagLong; la apasare
	# (favoriteApasat) numai semnul se sterge, ca la tasta AUDIO (InfoBarAudioSelection)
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

	# fromMovieSelection: pluginurile scrise pentru alte imagini (managerul de fisiere FileCommander) dau False cand filmul nu
	# vine din lista filmelor; acolo playerul nu se mai intoarce in lista la sfarsit. La noi playerul nu deschide lista la
	# iesire oricum, deci argumentul se primeste si atat.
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
		
	def __init__(self, session, service, lastservice=None, streamMode=False, hds_lista_origine=False):
		Screen.__init__(self, session)
		self.hdsListaOrigine = hds_lista_origine
		self.hdsRevinoLista = False
		self.streamMode = bool(streamMode)
		self.ENABLE_RESUME_SUPPORT = not self.streamMode
		
		# HDSatelit (tastele Viper): EPG = detaliile emisiunii inregistrate, cele doua taste cu desen de
		# ecran ca in bara; tasta SUBT prin InfoBarSubtitleSelection (lipsea din player)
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

		# 0.2.6: editorul de marcaje (Plugins/Extensions/HdsCutListEditor) e al
		# playerului, nu o extensie: un rand in lista tastei albastre, numai cand ce merge are marcaje (cue sheet)
		self.addExtension((self.hdsNumeEditorMarcaje, self.hdsEditorMarcaje, self.hdsAreMarcaje))

		self.lastservice = lastservice if lastservice is not None else session.nav.getCurrentlyPlayingServiceReference()
		# filmul acestui player: o adresa de retea data de un plugin (YouTube in direct, un film IPTV) nu e un canal
		# pornit peste film (hdsVerificaCanalul)
		self.hdsRefFilm = service
		session.nav.playService(service)
		self.returning = False
		self.onClose.append(self.__onClose)
		# un canal pornit peste film din alt loc (web, aplicatiile de telefon, ghidul din web): playerul se inchide si
		# canalul ramane. Altfel playerul ramanea deschis pe canal: JOS deschidea lista de filme, iar ecranul radio nu
		# pornea (bara principala nu era in varful stivei).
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
			# canalul pornit peste film ramane; bara si ecranul radio il iau acum. O subtitrare pornita de player pe canal
			# se opreste cat fereastra lui mai exista (bara o alege din nou, in hdsDupaPlayer), iar evenimentele canalului
			# merg de acum la bara: altfel ramaneau ale playerului inchis si nu le mai primea nimeni
			if self.subtitles_enabled:
				self.subtitles_enabled = False
			ServiceEventTracker.hdsPreiaServiciul()
			hdsDupaPlayer()
			return
		self.session.nav.playService(self.lastservice)

	def hdsLaPornire(self):
		"""La evStart navigatia n-a pus inca referinta noua, iar la intoarcerea in fata raspunsul ecranului de deasupra
		(lista filmelor) vine dupa: verificarea se face imediat dupa."""
		self.hdsCeasCanal.start(0, True)

	def hdsVerificaCanalul(self):
		"""Daca merge un canal (nu un fisier de pe disc si nu filmul dat playerului), playerul se inchide si canalul
		ramane. Cu alt ecran deasupra (lista filmelor, intrebarea de oprire) se inchide cand ajunge din nou in fata."""
		if not hdsEsteCanal(self.session.nav.getCurrentlyPlayingServiceReference()) or 				hdsAcelasiServiciu(self.session.nav.getCurrentlyPlayingServiceReference(), getattr(self, "hdsRefFilm", None)):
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
		"""True cand ce merge acum are marcaje (cue sheet): inregistrarile, nu fluxurile fara marcaje."""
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
				# texte proprii: cele vechi erau traduse „lista de înregistrări” / „această înregistrare” si la filme
				list = (
					(_("Yes"), "quit"),
					(_("Da, înapoi la lista de filme"), "movielist"),
					(_("Da, și șterge filmul"), "quitanddelete"),
					(_("No"), "continue"),
					(_("No, but restart from begin"), "restart")
				)

			from Screens.ChoiceBox import ChoiceBox
			# acelasi text la filme si la inregistrari (textul vechi era tradus „... acestei înregistrări”); fereastra pe
			# masura listei (HdsFilmOprire2 sau HdsFilmOprire5 in HDSatelit/skin.xml), pe alte skinuri ChoiceBox
			self.session.openWithCallback(self.leavePlayerConfirmed, ChoiceBox, title=_("Oprești redarea?"), list = list,
				skin_name = ["HdsFilmOprire%d" % len(list)])
		else:
			self.leavePlayerConfirmed([True, how])

	def leavePlayer(self):
		self.handleLeave(config.usage.on_movie_stop.value)

	def hdsIesirePrivire(self):
		"""EXIT ascunde intai bara, apoi revine la ecranul din care a pornit filmul."""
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
			# filmul nu se sterge si playerul ramane: intrebarea de reluare si mesajul de refuz lucreaza din nou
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
			# dupa un film refuzat (InfoBarFilmRefuz) cursorul trece pe filmul urmator
			urmatorul = getattr(self, "hdsListaUrmatorul", False)
			self.hdsListaUrmatorul = False
			from Screens.MovieSelection import MovieSelection
			self.session.openWithCallback(self.movieSelected, MovieSelection, ref, urmatorul)
			self.session.nav.stopService()
		else:
			# playerul ramane („Nu”, „Nu, de la început”, pauza la sfarsit, EXIT pe intrebare): intrebarea de reluare si
			# mesajul de refuz lucreaza din nou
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
			self.session.nav.playService(service)
			self.returning = False
		elif self.returning:
			self.close()

# Duratele de pornire separa asteptarea de CPU, fara texte sau argumente private.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['InfoBar.__init__'])

# Importul explicit al tuturor numelor pastreaza si ecranul disponibil la cerere.
__all__ = [nume for nume in globals() if not nume.startswith('_')] + ['MovieSelection']
