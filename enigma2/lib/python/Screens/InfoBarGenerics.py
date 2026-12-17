# Modificat de moneasoftware.com si hdsatelit.com, 2026
from .ChannelSelection import ChannelSelection, BouquetSelector, SilentBouquetSelector

from Components.ActionMap import ActionMap, HelpableActionMap
from Components.ActionMap import NumberActionMap
from Components.Harddisk import harddiskmanager
from Components.Input import Input
from Components.Label import Label
from Components.PluginComponent import plugins
from Components.ServiceEventTracker import ServiceEventTracker
from Components.Sources.Boolean import Boolean
from Components.config import config, ConfigBoolean, ConfigClock, ConfigSelection
from Components.SystemInfo import SystemInfo
from Components.UsageConfig import preferredInstantRecordPath, defaultMoviePath
from .EpgSelection import EPGSelection
from Plugins.Plugin import PluginDescriptor

from .Screen import Screen
from Screens.ChoiceBox import ChoiceBox
from Screens.HdsDishMotor import HdsDishMotor
from Screens.EventView import EventViewEPGSelect, EventViewSimple
from Screens.InputBox import InputBox
from Screens.MessageBox import MessageBox
from Screens.MinuteInput import MinuteInput
from Screens.TimerSelection import TimerSelection
from Screens.PictureInPicture import PictureInPicture
from Screens.SubtitleDisplay import SubtitleDisplay
from Screens.RdsDisplay import RdsInfoDisplay, RassInteractive
from Screens.TimeDateInput import TimeDateInput
from Screens.UnhandledKey import UnhandledKey
from Screens.SecondInfoBar import SecondInfoBar
from ServiceReference import ServiceReference

from Tools import Notifications
from Tools.Directories import fileExists

from enigma import eTimer, eServiceCenter, eDVBServicePMTHandler, iServiceInformation, \
	iPlayableService, eServiceReference, eEPGCache, eActionMap

from time import time, localtime, strftime
from time import monotonic as _hdsMonoton
from bisect import insort

# importate in etapa pornirii (hdsEtapaLista), nu la prima deschidere a listei (VDU1612A)
_HDS_MODULE_PRIMA_LISTA = ("Components.HdsIptvClasic", "Components.HdsRadioDate")

from RecordTimer import RecordTimerEntry, RecordTimer

# hack alert!
from .Menu import MainMenu, mdom


class _StreamRelayLaCerere(object):
	"""HDSatelit 0.7.0: `streamrelay`, numele sub care pluginurile si interfetele web scrise pentru alte imagini cauta
	Stream Relay (checkService, streamrelayChecker, reload, toggle, data). Modulul (Components/HdsStreamRelay.py) se
	incarca abia la prima folosire a unui nume, deci importul acestui fisier nu costa nimic in plus."""

	def __getattr__(self, nume):
		if nume.startswith("__"):
			raise AttributeError(nume)
		from Components import HdsStreamRelay
		return getattr(HdsStreamRelay.releu(), nume)


streamrelay = _StreamRelayLaCerere()

class InfoBarDish:
	def __init__(self):
		# HDSatelit: in loc de chenarul mic cu o poza care clipeste (Screens/Dish.py, pastrat pentru
		# skinurile care il cer pe nume), panoul cu directia, gradele, satelitii si antena care se roteste.
		self.dishDialog = self.session.instantiateDialog(HdsDishMotor)
		# 0.7.4: panoul are zPosition 150 in skin, deasupra meniurilor; cat alt ecran e peste bara (meniul, lista
		# canalelor, setarile: execEnd) el sta ascuns, iar cand bara e iar in fata (execBegin) poate aparea din nou
		self.onExecBegin.append(self.hdsPanouMotorInFata)
		self.onExecEnd.append(self.hdsPanouMotorInSpate)

	def hdsPanouMotorInFata(self):
		self.dishDialog.hdsInFata(True)

	def hdsPanouMotorInSpate(self):
		self.dishDialog.hdsInFata(False)

class InfoBarUnhandledKey:
	def __init__(self):
		self.unhandledKeyDialog = self.session.instantiateDialog(UnhandledKey)
		self.hideUnhandledKeySymbolTimer = eTimer()
		self.hideUnhandledKeySymbolTimer.callback.append(self.unhandledKeyDialog.hide)
		self.checkUnusedTimer = eTimer()
		self.checkUnusedTimer.callback.append(self.checkUnused)
		self.onLayoutFinish.append(self.unhandledKeyDialog.hide)
		eActionMap.getInstance().bindAction('', -0x7FFFFFFF, self.actionA) #highest prio
		eActionMap.getInstance().bindAction('', 0x7FFFFFFF, self.actionB) #lowest prio
		# HDSatelit: tasta Inapoi fara rost pe ecranul de acum face EXIT (actionInapoi); chiar inaintea lui actionB
		eActionMap.getInstance().bindAction('', 0x7FFFFFFF - 1, self.actionInapoi)
		self.inapoiNefolosita = None
		# Numai lista/playerul YouTube: Back poate fi consumat de o harta a pluginului inaintea rezervei.
		eActionMap.getInstance().bindAction('', -0x7FFFFFFF + 1, self.actionInapoiYouTube)
		self.inapoiYouTube = None
		self.flags = (1<<1);
		self.uflags = 0;

	#this function is called on every keypress!
	def actionA(self, key, flag):
		if flag != 4:
			if self.flags & (1<<1):
				self.flags = self.uflags = 0
			self.flags |= (1<<flag)
			if flag == 1: # break
				self.checkUnusedTimer.start(0, True)
		return 0

	#this function is only called when no other action has handled this key
	def actionB(self, key, flag):
		if flag != 4:
			self.uflags |= (1<<flag)

	# HDSatelit 0.7.4 (Eduard, 12.11.2026: "nu pot iesi din meniu daca apas inapoi"): tasta Inapoi a telecomenzii
	# (KEY_BACK 158, "RECALL" pe Octagon SF8008 si SF8008 MINI; KEY_LAST 405, "BACK" pe Uclan Ustym 4K PRO; celelalte
	# modele n-o au) face EXIT acolo unde ecranul de acum nu-i da alt rost. Unde are rost (canalul anterior in bara,
	# subcanalele, tastatura de pe ecran, tastele rapide, navigatorul si aplicatiile HbbTV, care iau tasta inainte), o
	# legare de mai sus o ia si tasta nu ajunge aici. Ajunge aici numai ce n-a luat nimeni: apasarea se tine minte, iar
	# la eliberare (ca legarile pe eliberare, flags="b", sa aiba si ele randul) se trimite EXIT intreg (apasare si
	# eliberare). Apasarile tastei Inapoi se iau (1), ca patratul tastei nefolosite sa nu apara: tasta face EXIT.
	TASTE_INAPOI = (158, 405)  # KEY_BACK, KEY_LAST
	KEY_EXIT = 174
	DISPOZITIV_INAPOI = "dreambox advanced remote control (native)"

	def actionInapoiYouTube(self, key, flag):
		if flag == 0:
			self.inapoiYouTube = None
		if key != 158:
			return 0
		if flag == 0:
			ecran = getattr(self.session, "current_dialog", None)
			if (type(ecran).__module__ != "Plugins.Extensions.YouTube.YouTubeUi"
					or type(ecran).__name__ not in ("YouTubeMain", "YouTubePlayer")
					or not getattr(ecran, "execing", False) or getattr(ecran, "closing", False)):
				return 0
			# Refolosim contractul de revenire al listei si oprirea playerului (inclusiv confirmarea lui).
			# Cautarea/tastatura si navigatorul nu intra aici; Back ramane editare/istoric la ele.
			context, actiune = (("WizardActions", "back") if type(ecran).__name__ == "YouTubeMain"
				else ("MoviePlayerActions", "leavePlayer"))
			iesiri = []
			for harta in ecran.values():
				if not isinstance(harta, ActionMap) or not harta.enabled or not harta.exec_active or not harta.bound:
					continue
				if context in harta.contexts and actiune in harta.actions and actiune not in harta.disbledActions:
					iesiri.append((harta.prio, harta))
			if not iesiri:
				return 0
			self.inapoiNefolosita = None
			self.inapoiYouTube = (ecran, min(iesiri, key=lambda x: x[0])[1], context, actiune)
			return 1
		apasare = self.inapoiYouTube
		if apasare is None:
			return 0
		if flag == 1:
			# Stergem inainte de apel: acesta poate inchide ecranul sau deschide un dialog.
			self.inapoiYouTube = None
			ecran, harta, context, actiune = apasare
			if (getattr(self.session, "current_dialog", None) is ecran and getattr(ecran, "execing", False)
					and not getattr(ecran, "closing", False) and harta.enabled and harta.exec_active
					and harta.bound and any(harta is h for h in ecran.values())
					and actiune in harta.actions and actiune not in harta.disbledActions):
				harta.action(context, actiune)
		return 1

	def actionInapoi(self, key, flag):
		if key not in self.TASTE_INAPOI:
			return 0
		if flag == 0:
			self.inapoiNefolosita = key
			return 1
		if self.inapoiNefolosita != key:
			return 0
		if flag == 1:
			self.inapoiNefolosita = None
			harta = eActionMap.getInstance()
			harta.keyPressed(self.DISPOZITIV_INAPOI, self.KEY_EXIT, 0)
			harta.keyPressed(self.DISPOZITIV_INAPOI, self.KEY_EXIT, 1)
		return 1

	def checkUnused(self):
		if self.flags == self.uflags:
			self.unhandledKeyDialog.show()
			self.hideUnhandledKeySymbolTimer.start(2000, True)

	def showUnhandledKey(self):
		"""semnul tastei nefolosite, cerut si de pluginurile scrise pentru alte imagini (InfoBar.instance.showUnhandledKey(),
		FileCommander la OK fara nimic de ales)"""
		self.unhandledKeyDialog.show()
		self.hideUnhandledKeySymbolTimer.start(2000, True)

class InfoBarShowHide:
	""" InfoBar show/hide control, accepts toggleShow and hide actions, might start
	fancy animations. """
	STATE_HIDDEN = 0
	STATE_HIDING = 1
	STATE_SHOWING = 2
	STATE_SHOWN = 3

	def __init__(self):
		self["ShowHideActions"] = ActionMap( ["InfobarShowHideActions"] ,
			{
				"toggleShow": self.toggleShow,
				"hide": self.hdsIesirePrivire,
			}, 1) # lower prio to make it possible to override ok and cancel..

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evStart: self.serviceStarted,
			})

		self.__state = self.STATE_SHOWN
		self.__locked = 0

		self.secondInfoBarScreen = None
		self._hdsSecondaLucrare = None
		self._hdsSecondaEcran = None
		self._hdsSecondaCheie = None
		self._hdsSecondaEsecuri = 0
		self._hdsSecondaCeruta = False
		self._hdsSecondaOprita = False
		self._hdsSecondaCeas = eTimer()
		self._hdsSecondaCeas.callback.append(self._hdsSecondaPregateste)
		# Porneste automat la prima tura GUI, inclusiv pentru MoviePlayer si teme externe.
		self._hdsSecondaCeas.start(1, True)

		self.hideTimer = eTimer()
		self.hideTimer.callback.append(self.doTimerHide)
		self.startHideTimer()

		self.onShow.append(self.__onShow)
		self.onHide.append(self.__onHide)
		# API1 (0.8.0): functiile pluginurilor chemate la aratarea (True) si ascunderea (False) barei, ca in OE-Alliance
		# (Bitrate si pluginurile de setari ale temelor: connectShowHideNotifier / disconnectShowHideNotifier)
		self.onShowHideNotifiers = []
		# Mixinul apartine si MoviePlayer: inchiderea lui anuleaza pregatirea si elibereaza dialogul.
		self.onClose.append(self.__hdsCuratenieSecondInfoBar)

	def _hdsSecondaSemn(self):
		from Tools import HdsCautareTema
		s = self.session.desktop.size()
		return (HdsCautareTema._generatie, config.skin.primary_skin.value,
			config.osd.language.value, s.width(), s.height())

	def _hdsSecondaElibereaza(self):
		lucrare, self._hdsSecondaLucrare = self._hdsSecondaLucrare, None
		ecran, self._hdsSecondaEcran = self._hdsSecondaEcran, None
		if lucrare is not None:
			lucrare["anuleaza"]()
		if ecran is not None:
			self.session.deleteDialog(ecran)
		vechi, self.secondInfoBarScreen = self.secondInfoBarScreen, None
		if vechi is not None:
			self.session.deleteDialog(vechi)

	def _hdsSecondaPregateste(self):
		if self._hdsSecondaOprita:
			return
		from sys import modules
		profil = getattr(modules.get("Components.HdsPaznic"), "memoriePutina", lambda: False)
		if profil() and not self._hdsSecondaCeruta:
			return
		semn = self._hdsSecondaSemn()
		if semn != self._hdsSecondaCheie:
			vizibila = self._hdsSecondaVizibila()
			self._hdsSecondaCeruta |= vizibila
			self._hdsSecondaElibereaza()
			if vizibila and self.execing:
				self.show()
				self.hideTimer.stop()
			self._hdsSecondaCheie = semn
			self._hdsSecondaEsecuri = 0
		if self.secondInfoBarScreen is None and self._hdsSecondaLucrare is None:
			from Tools.HdsRaspunsTaste import cedeaza_interfata
			if cedeaza_interfata(self._hdsSecondaCeas, fundal=not self._hdsSecondaCeruta):
				return
			import skin
			ecran = None
			try:
				# Session pastreaza fabrica ecranelor; readSkin sincron nu este apelat.
				ecran = self.session.create(SecondInfoBar, ())
				if ecran is None:
					raise RuntimeError("SecondInfoBar: fabrica fara ecran")
				ecran.hdsProprietar = self
				self._hdsSecondaEcran = ecran
				self._hdsSecondaLucrare = skin.pregatesteEcranInEtape(ecran, self.session.desktop,
					lambda gata: self._hdsSecondaGata(gata, semn), self._hdsSecondaEsuata,
					fundal=lambda: not self._hdsSecondaCeruta)
			except Exception as eroare:
				self._hdsSecondaEsuata(ecran, eroare)
				return
		# Observa si schimbarea temei/limbii fara o prima tasta de declansare.
		self._hdsSecondaCeas.start(1000, True)

	def _hdsSecondaGata(self, ecran, semn):
		if ecran is not self._hdsSecondaEcran:
			return
		self._hdsSecondaLucrare = None
		if self._hdsSecondaOprita or semn != self._hdsSecondaSemn():
			self._hdsSecondaElibereaza()
			if not self._hdsSecondaOprita:
				self._hdsSecondaCeas.start(1, True)
			return
		self._hdsSecondaEcran = None
		self.secondInfoBarScreen = ecran
		self._hdsSecondaEsecuri = 0
		ecran.hide()
		if self._hdsSecondaCeruta:
			self.hdsArataADoua()

	def _hdsSecondaEsuata(self, ecran, eroare):
		if ecran is not None and ecran is not self._hdsSecondaEcran:
			return
		self._hdsSecondaEsecuri += 1
		if self._hdsSecondaEsecuri == 1:
			print("[SecondInfoBar] pregatirea: %s" % type(eroare).__name__)
		self._hdsSecondaLucrare = None
		if ecran is not None and ecran is self._hdsSecondaEcran:
			import skin
			if getattr(ecran, "hdsSursaTema", None) in getattr(skin, "dosareSkinStraine", ()):
				# Aceeasi rezerva ca Session, dar construita din nou prin felii.
				skin.ecranFaraTema(ecran)
			self._hdsSecondaEcran = None
			self.session.deleteDialog(ecran)
		# Reluare cooperanta, fara readSkin sincron ascuns in prima tasta.
		if not self._hdsSecondaOprita:
			self._hdsSecondaCeas.start(min(30000, 1000 * (2 ** min(5, self._hdsSecondaEsecuri - 1))), True)

	def __hdsCuratenieSecondInfoBar(self):
		self._hdsSecondaOprita = True
		self._hdsSecondaCeruta = False
		self._hdsSecondaCeas.stop()
		self._hdsSecondaElibereaza()

	# HDSatelit: a doua bara (pagina tehnica, SecondInfoBar) nu mai are durata. Sta pe ecran pana la
	# OK sau EXIT (tastele ei, Screens/SecondInfoBar.py) sau pana se deschide alt ecran (Session.execEnd ascunde
	# InfoBar, deci si pe ea, prin hide() de mai jos). Cronometrul hideTimer e doar al primei bare.
	def _hdsSecondaVizibila(self):
		return bool(getattr(self, "secondInfoBarScreen", None) and self.secondInfoBarScreen.shown)

	def serviceStarted(self):
		# zap cat se vede a doua bara (tasta 0, web, temporizator, zap automat): ramane deschisa si se reface pentru
		# serviciul nou (convertoarele ei primesc evStart; paginile o iau de la 1). Nu o inchidem: s-ar
		# inchide si la o repornire a aceluiasi serviciu, fara ca utilizatorul sa fi apasat OK sau EXIT. doShow() arata
		# si prima bara numai cand cele doua nu se suprapun pe ecran.
		if self.execing:
			if config.usage.show_infobar_on_zap.value:
				self.doShow()

	def __onShow(self):
		self.__state = self.STATE_SHOWN
		self._hdsAnuntaAratarea(True)
		self.startHideTimer()

	def _hdsAnuntaAratarea(self, aratata):
		for fnc in list(getattr(self, "onShowHideNotifiers", ())):
			try:
				fnc(aratata)
			except Exception as e:
				print("[InfoBarGenerics] onShowHideNotifiers %r: %s" % (fnc, e))

	def connectShowHideNotifier(self, fnc):
		if fnc not in self.onShowHideNotifiers:
			self.onShowHideNotifiers.append(fnc)

	def disconnectShowHideNotifier(self, fnc):
		if fnc in self.onShowHideNotifiers:
			self.onShowHideNotifiers.remove(fnc)

	def startHideTimer(self):
		if self.__state == self.STATE_SHOWN and not self.__locked:
			# secundele din valoarea aleasa (lista are si 12, 15, 20, 30 s, deci pozitia nu mai e numarul de secunde)
			try:
				secunde = int(config.usage.infobar_timeout.value)
			except (TypeError, ValueError):
				secunde = 8
			if secunde > 0:
				self.hideTimer.start(secunde * 1000, True)

	def __onHide(self):
		self.__state = self.STATE_HIDDEN
		self._hdsAnuntaAratarea(False)

	def _hdsBareSuprapuse(self):
		"""True cand prima bara si a doua se acopera pe ecran, dupa ferestrele puse de skinul activ (pozitia si marimea
		lor reale). Fara ferestre sau la o eroare: True (prima bara nu se aseaza peste a doua)."""
		try:
			a = self.instance
			b = self.secondInfoBarScreen.instance
			pa, sa, pb, sb = a.position(), a.size(), b.position(), b.size()
			ax, ay, aw, ah = pa.x(), pa.y(), sa.width(), sa.height()
			bx, by, bw, bh = pb.x(), pb.y(), sb.width(), sb.height()
		except Exception:
			return True
		if min(aw, ah, bw, bh) <= 0:
			return True
		return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah

	def doShow(self):
		# aratarile automate ale primei bare (zap, emisiune noua, dupa derulare) nu inchid a doua bara. HDSatelit
		# cand skinul le aseaza fara suprapunere (a doua bara ca fereastra sus), prima bara se arata
		# si ea, cu cronometrul ei (doTimerHide ascunde atunci numai prima bara), ca numele canalului nou sa se vada;
		# cand se suprapun (a doua pe tot ecranul) ramane numai a doua, care se reface singura pentru serviciul nou
		# (capul ei are numarul si numele canalului).
		if self._hdsSecondaVizibila() and self._hdsBareSuprapuse():
			return
		self.show()
		self.startHideTimer()

	def doTimerHide(self):
		self.hideTimer.stop()
		# ascunde doar prima bara; a doua se inchide numai din tastele ei
		if self.__state == self.STATE_SHOWN:
			if self._hdsSecondaVizibila():
				Screen.hide(self)
			else:
				self.hide()

	def hide(self):
		self._hdsSecondaCeruta = False
		if hasattr(self, "secondInfoBarScreen") and self.secondInfoBarScreen and self.secondInfoBarScreen.shown:
			self.secondInfoBarScreen.hide()
		Screen.hide(self)

	def hdsInchidePipLaIesire(self):
		"""EXIT inchide PiP numai din vizionare, cu bara live in fata."""
		if (not isinstance(self, InfoBarChannelSelection) or not self.execing
			or self.session.current_dialog is not self or self._hdsSecondaVizibila()
			or not getattr(self.session, "pipshown", False)):
			return False
		if getattr(self.servicelist, "dopipzap", False):
			self.servicelist.togglePipzap()
		self.showPiP()
		return True

	def hdsScoateFixarea(self):
		# EXIT din oricare bara elibereaza numai blocarea adaugata de fixare.
		if getattr(self, "hdsBaraFixa", False):
			self.hdsBaraFixa = False
			self.unlockShow()
			self.hideTimer.stop()

	def hdsIesirePrivire(self):
		if not self.hdsInchidePipLaIesire():
			radio = getattr(self, "hdsRadio", None)
			if (radio is not None and getattr(radio, "numai_sunet", False) and radio.vizibil
					and radio._inFata() and radio.iesire()):
				return
			# getattr: probele de pe PC copiaza numai unele metode pe o bara de proba
			arata = getattr(self, "hdsExitArataBara", None)
			if arata is not None and arata():
				return
			self.hdsScoateFixarea()
			self.hide()

	def keyHide(self):
		"""Numele din alte imagini (OE-Alliance) pentru EXIT pe bara; il cer temele externe (Obsidian FHD 1.8.0, timeshift.py):
		fara el tema dadea eroare si mesaj pe ecran la fiecare pornire si schimbare de canal (AS148, 0.8.0)."""
		return self.hdsIesirePrivire()

	def hdsExitArataBara(self):
		"""NEU9: cu "EXIT cat te uiti la TV" = "arata" (Components/HdsTasteRapide, hds_exit_privire), EXIT pe bara live fara nimic
		pe ecran (bara si a doua bara ascunse, bara in fata) arata bara, ca OK. Din fabrica (hide) nu face nimic: EXIT o ascunde.
		True daca a aratat-o."""
		try:
			from Components.HdsTasteRapide import optiune
			if optiune("hds_exit_privire") != "arata":
				return False
		except Exception as e:
			print("[InfoBarGenerics] EXIT la privit: %s" % e)
			return False
		if (not isinstance(self, InfoBarChannelSelection) or not self.execing
				or self.session.current_dialog is not self or self._hdsSecondaVizibila()
				or self.__state != self.STATE_HIDDEN):
			return False
		self.show()
		return True

	def toggleShow(self):
		# Optiunea OK apartine numai barei de canale, cat ea este ecranul activ.
		lista = getattr(self, "_hdsListaDinOk", None)
		if lista is not None and lista():
			return
		iptv = getattr(self, "_hdsIptvClasic", None)
		if iptv is not None and iptv(mini=True):
			return
		if getattr(self, "_hdsSecondaCeruta", False):
			self._hdsSecondaCeruta = False
			self.hide()
			self.hideTimer.stop()
			return
		if self.__state == self.STATE_SHOWN:
			self.hdsArataADoua()
		elif hasattr(self, "secondInfoBarScreen") and self.secondInfoBarScreen and self.secondInfoBarScreen.shown:
			self.secondInfoBarScreen.hide()
			self.hideTimer.stop()
		elif self.__state == self.STATE_HIDDEN:
			self.show()

	def _hdsSecondaTerminaPeTasta(self):
		"""VDU1412A 18:25: OK inainte ca a doua bara sa fie pregatita (pe a35 se construia in InfoBar.__init__) nu mai
		asteapta feliile ramase: pasii ramasi merg pe loc. True = bara e gata si aratata."""
		from time import monotonic
		if getattr(self, "_hdsSecondaOprita", False):
			return False
		inceput = monotonic()
		self._hdsSecondaCeruta = True
		try:
			if self._hdsSecondaLucrare is None:
				self._hdsSecondaCeas.stop()
				self._hdsSecondaPregateste()
			lucrare = self._hdsSecondaLucrare
			if lucrare is not None:
				lucrare["termina"]()
			gata = getattr(self, "secondInfoBarScreen", None) is not None
			print("[HdsTemaFelii] bara a doua pe tasta: gata=%s ms=%.0f" % (gata, (monotonic() - inceput) * 1000))
			return gata and not self._hdsSecondaCeruta
		except Exception as eroare:
			print("[HdsTemaFelii] bara a doua pe tasta: %s" % type(eroare).__name__)
			return False

	def hdsEtapaSeconda(self):
		"""VDU1412A 20:40 (Eduard 20:32, Components/HdsEtapaPornire.py): a doua bara se construieste toata inainte ca
		interfata sa fie aratata, nu in felii dupa ea. Ascunsa (nu e ceruta de om, deci _hdsSecondaGata nu o arata).
		True = gata."""
		if getattr(self, "_hdsSecondaOprita", False) or not hasattr(self, "_hdsSecondaCeas"):
			return False
		self._hdsSecondaCeas.stop()
		# O tasta apasata in pornire (inca in coada) amana o data pornirea pregatirii (cedeaza_interfata); a doua oara nu.
		for _i in range(2):
			if self.secondInfoBarScreen is not None or self._hdsSecondaLucrare is not None:
				break
			self._hdsSecondaPregateste()
			self._hdsSecondaCeas.stop()
		lucrare = self._hdsSecondaLucrare
		if lucrare is not None:
			lucrare["termina"]()
		gata = self.secondInfoBarScreen is not None
		if not gata and not self._hdsSecondaOprita:
			# Rezerva: feliile de dupa interfata (ca inainte de etapa).
			self._hdsSecondaCeas.start(1, True)
		else:
			# Numai observarea schimbarii temei/limbii, ca dupa o pregatire in felii.
			self._hdsSecondaCeas.start(1000, True)
		return gata

	def hdsArataADoua(self):
		"""Arata a doua bara fara prima, ca OK din prima bara. Chemat de a doua bara dupa un ecran deschis din ea
		(temporizator, ghid, meniul emisiunii): Session.execEnd a ascuns bara, iar execBegin arata doar prima."""
		if not self.execing or getattr(self, "_hdsSecondaOprita", False):
			return False
		if hasattr(self, "_hdsSecondaCheie") and self._hdsSecondaCheie != self._hdsSecondaSemn():
			self._hdsSecondaCeruta = True
			self._hdsSecondaPregateste()
		second = getattr(self, "secondInfoBarScreen", None)
		if second is None and hasattr(self, "_hdsSecondaCeas") and self._hdsSecondaTerminaPeTasta():
			# _hdsSecondaGata a aratat-o deja (ceruta).
			return True
		if second is None:
			self._hdsSecondaCeruta = True
			self._hdsSecondaCeas.start(1, True)
			# VDU1412A: o pregatire amanata in fereastra de dupa tasta (fundal=) merge mai departe imediat, ceruta.
			lucrare = getattr(self, "_hdsSecondaLucrare", None)
			if lucrare is not None:
				lucrare["ceas"].start(1, True)
			return True
		self._hdsSecondaCeruta = False
		Screen.hide(self)
		self.__state = self.STATE_HIDDEN
		if not second.shown:
			second.show()
		self.hideTimer.stop()
		return True

	def lockShow(self):
		self.__locked = self.__locked + 1
		if self.execing:
			self.show()
			self.hideTimer.stop()

	def unlockShow(self):
		self.__locked = self.__locked - 1
		if self.execing:
			self.startHideTimer()

	def hdsComutaBaraFixa(self):
		"""Tasta cu actiunea "Bara de informatii fixa" (Components/HdsTasteRapide, CR4 0.7.8, tfrc LinuxSat 164191, TODO
		18.11 17:38): prima apasare arata prima bara si o tine pe ecran, si la zap-urile de dupa, fara cronometru (lockShow);
		a doua apasare a aceleiasi taste o scoate si o ascunde. Durata barei aleasa pentru toate zap-urile ramane neatinsa.
		EXIT o ascunde si o scoate din fixa (hdsIesirePrivire); starea nu se tine peste o repornire."""
		if getattr(self, "hdsBaraFixa", False):
			self.hdsBaraFixa = False
			self.unlockShow()
			self.hideTimer.stop()
			self.hide()
			return False
		self.hdsBaraFixa = True
		second = getattr(self, "secondInfoBarScreen", None)
		if second is not None and second.shown:
			second.hide()
		self.lockShow()
		return True

#	def startShow(self):
#		self.instance.m_animation.startMoveAnimation(ePoint(0, 600), ePoint(0, 380), 100)
#		self.__state = self.STATE_SHOWN
#
#	def startHide(self):
#		self.instance.m_animation.startMoveAnimation(ePoint(0, 380), ePoint(0, 600), 100)
#		self.__state = self.STATE_HIDDEN

def _hdsAfisajCifre(cifre):
	"""HDSatelit: afisajul din fata arata cifrele tastate (Components/HdsAfisaj.py); None = fereastra s-a inchis."""
	try:
		from Components import HdsAfisaj
		if cifre is None:
			HdsAfisaj.cifreGata()
		else:
			HdsAfisaj.cifre(cifre)
	except Exception as e:
		print("[NumberZap] afisajul din fata: %r" % (e,))

# HBV1312A (Emi2027, SF8008): bucla enigma2 (lib/base/ebase.cpp) ruleaza intai temporizatoarele ajunse la termen si abia apoi
# citeste tastele. Dupa o blocare a firului interfetei mai lunga decat fereastra cifrelor, fereastra se inchidea cu „21” inainte
# ca „0”, apasat la timp si asteptand in coada, sa fie citit. Fereastra porneste de la ultima cifra PRIMITA: la termen tastele din
# coada se citesc intai (o trecere scurta, peste 0 ms, ca bucla sa ajunga la poll), iar daca temporizatorul a venit mult mai
# tarziu decat trebuia (interfata blocata), inca cateva treceri scurte.
HDS_CIFRE_MS = 3000
HDS_CIFRE_INTARZIAT_MS = 150
HDS_CIFRE_GRATIE_MS = 200
HDS_CIFRE_GRATII = 5


class NumberZap(Screen):
	def quit(self):
		self.Timer.stop()
		_hdsAfisajCifre(None)
		self.close(0)

	def keyOK(self):
		self.Timer.stop()
		_hdsAfisajCifre(None)
		# SMG1512A: fiecare cifra primita si numarul ales, in jurnal (forum 683: se vede daca o cifra lipsa a ajuns la
		# interfata; o cifra fara rand aici n-a venit de la telecomanda)
		print("[NumberZap] numarul %s" % self["number"].getText())
		self.close(int(self["number"].getText()))

	def hdsPornesteFereastra(self, ms=HDS_CIFRE_MS):
		self.hdsAsteptat = ms
		self.hdsPornit = _hdsMonoton()
		self.Timer.start(ms, True)

	def hdsExpirat(self):
		"""Temporizatorul ferestrei: intai o trecere scurta, ca tastele deja sosite sa fie citite; apoi inchide cu numarul
		tastat, afara de cazul cand a sosit mult prea tarziu (firul interfetei a fost blocat): atunci inca o trecere scurta,
		de cel mult HDS_CIFRE_GRATII ori in total."""
		intarziere = (_hdsMonoton() - self.hdsPornit) * 1000 - self.hdsAsteptat
		if self.hdsGratii == 0 or (intarziere > HDS_CIFRE_INTARZIAT_MS and self.hdsGratii < HDS_CIFRE_GRATII):
			self.hdsGratii += 1
			self.hdsPornesteFereastra(HDS_CIFRE_GRATIE_MS)
			return
		self.keyOK()

	def keyNumberGlobal(self, number):
		self.hdsGratii = 0
		self.hdsPornesteFereastra()		#reset timer
		self.field = self.field + str(number)
		print("[NumberZap] cifra %s -> %s" % (number, self.field))
		self["number"].setText(self.field)
		_hdsAfisajCifre(self.field)
		self.hdsNumeCanal()
		if len(self.field) >= 4:
			self.keyOK()

	def hdsNumeCanal(self):
		"""HDSatelit: langa cifre, numele canalului care porneste si buchetul lui (widgeturile servicename si servicenumber ale
		temei); fara functia de cautare (un plugin care deschide NumberZap cu doua argumente) raman goale."""
		if self.hdsCauta is None:
			return
		try:
			ref, buchet = self.hdsCauta(int(self.field))
			nume = ServiceReference(ref).getServiceName() if ref is not None else ""
		except Exception as e:
			print("[NumberZap] numele canalului: %r" % (e,))
			return
		if buchet is None:
			return
		self["servicename"].setText(nume or _("Niciun canal cu acest număr"))
		self["servicenumber"].setText(buchet or "")

	def __init__(self, session, number, hdsCauta=None):
		Screen.__init__(self, session)
		self.field = str(number)
		print("[NumberZap] prima cifra %s" % self.field)
		self.hdsCauta = hdsCauta

		self["channel"] = Label(_("Channel:"))

		self["number"] = Label(self.field)
		self["servicename"] = Label("")
		self["servicenumber"] = Label("")
		_hdsAfisajCifre(self.field)
		self.hdsNumeCanal()

		self["actions"] = NumberActionMap( [ "SetupActions" ],
			{
				"cancel": self.quit,
				"ok": self.keyOK,
				"1": self.keyNumberGlobal,
				"2": self.keyNumberGlobal,
				"3": self.keyNumberGlobal,
				"4": self.keyNumberGlobal,
				"5": self.keyNumberGlobal,
				"6": self.keyNumberGlobal,
				"7": self.keyNumberGlobal,
				"8": self.keyNumberGlobal,
				"9": self.keyNumberGlobal,
				"0": self.keyNumberGlobal
			})

		self.Timer = eTimer()
		self.Timer.callback.append(self.hdsExpirat)
		self.hdsGratii = 0
		self.hdsPornesteFereastra()

class InfoBarNumberZap:
	""" Handles an initial number for NumberZapping """
	def __init__(self):
		self["NumberActions"] = NumberActionMap( [ "NumberActions"],
			{
				"1": self.keyNumberGlobal,
				"2": self.keyNumberGlobal,
				"3": self.keyNumberGlobal,
				"4": self.keyNumberGlobal,
				"5": self.keyNumberGlobal,
				"6": self.keyNumberGlobal,
				"7": self.keyNumberGlobal,
				"8": self.keyNumberGlobal,
				"9": self.keyNumberGlobal,
				"0": self.keyNumberGlobal,
			})

	def keyNumberGlobal(self, number):
#		print "You pressed number " + str(number)
		if number == 0:
			if isinstance(self, InfoBarPiP) and self.pipHandles0Action():
				self.pipDoHandle0Action()
			else:
				self.servicelist.recallPrevService()
		else:
			if "TimeshiftActions" in self and not self.timeshift_enabled:
				self.session.openWithCallback(self.numberEntered, NumberZap, number, self.hdsCanalDupaNumar)

	def numberEntered(self, retval):
#		print self.servicelist
		if retval > 0:
			self.zapToNumber(retval)

	def searchNumberHelper(self, serviceHandler, num, bouquet):
		servicelist = serviceHandler.list(bouquet)
		if not servicelist is None:
			while num:
				serviceIterator = servicelist.getNext()
				if not serviceIterator.valid(): #check end of list
					break
				# semnele numerotate (Fast Scan) tin locul unui numar, ca in OE-Alliance
				playable = not (serviceIterator.flags & (eServiceReference.isMarker|eServiceReference.isDirectory)) or (serviceIterator.flags & eServiceReference.isNumberedMarker)
				if playable:
					num -= 1;
			if not num: #found service with searched number ?
				if serviceIterator.flags & eServiceReference.isMarker:
					# numarul e al unui semn (operatorul nu-l foloseste): nu se porneste nimic, ca in OE-Alliance
					return None, 0
				return serviceIterator, 0
		return None, num

	def hdsZapLaNumarRetea(self, number):
		"""HDSatelit: cand lista de acum e lista unei retele (cablul operatorului, in ordinea numerelor lui,
		Components/HdsRetele.py), cifrele duc la canalul cu acel numar al operatorului (23 = TVR 1), ca pe receptorul
		operatorului; un numar pe care reteaua nu il are nu porneste nimic. -> True daca numarul s-a tratat aici."""
		sl = self.servicelist
		if getattr(sl, "hdsReteaRadacinii", None) is None:
			return False
		try:
			root = sl.getRoot()
			if root is None:
				# dupa pornire lista nu e inca umpluta: locul tinut minte, daca e lista unei retele
				capat = [x for x in (sl.lastroot.value or "").split(";") if x][-1:]
				if not capat or sl.hdsReteaRadacinii(eServiceReference(capat[0])) is None:
					return False
				sl.restoreRoot()
				root = sl.getRoot()
			# fisierul retelelor schimbat de la umplerea listei (o scanare, un fisier pus de mana): numerele de acum
			laZi = getattr(sl, "hdsReteaLaZi", None)
			if root is not None and laZi is not None:
				laZi()
				root = sl.getRoot()
			if root is None or sl.hdsReteaRadacinii(root) is None:
				return False
			ref = sl.hdsNumarInRetea(number)
		except Exception as e:
			print("[NumberZap] numarul operatorului: %r" % (e,))
			return False
		if ref is not None:
			sl.setCurrentSelection(ref)
			sl.zap()
		return True

	def hdsCanalDupaNumar(self, number):
		"""HDSatelit: fara zap, canalul pe care l-ar porni zapToNumber(number) si numele buchetului lui (pentru fereastra
		NumberZap). -> (eServiceReference sau None, numele buchetului sau "")."""
		sl = self.servicelist
		if getattr(sl, "hdsReteaRadacinii", None) is not None:
			root = sl.getRoot()
			if root is not None and sl.hdsReteaRadacinii(root) is not None:
				return sl.hdsNumarInRetea(number), ""
			if root is None:
				# lista inca neumpluta dupa pornire: zapToNumber o reface intai (poate e lista unei retele), deci aici nu se
				# ghiceste (None, None: fereastra ramane fara nume)
				return None, None
		bouquet = sl.bouquet_root
		service = None
		serviceHandler = eServiceCenter.getInstance()
		laNumar = getattr(sl, "hdsCanalLaNumar", None)
		if laNumar is not None:
			# 0.7.6 (LPN): ca in zapToNumber
			service, gasit = laNumar(number)
			if gasit is not None:
				bouquet = gasit
		elif not config.usage.multibouquet.value:
			service, number = self.searchNumberHelper(serviceHandler, number, bouquet)
		else:
			bouquetlist = serviceHandler.list(bouquet)
			if bouquetlist is not None:
				while number:
					bouquet = bouquetlist.getNext()
					if not bouquet.valid():
						break
					if bouquet.flags & eServiceReference.isDirectory:
						service, number = self.searchNumberHelper(serviceHandler, number, bouquet)
		if service is None:
			return None, ""
		buchet = ServiceReference(bouquet).getServiceName() if config.usage.multibouquet.value else ""
		return service, buchet

	def zapToNumber(self, number):
		if self.hdsZapLaNumarRetea(number):
			return
		bouquet = self.servicelist.bouquet_root
		service = None
		serviceHandler = eServiceCenter.getInstance()
		# HDSatelit 0.7.6 (LPN, TODO 15.11 10:03 (FRZ)): cautarea de mai jos lua canal cu canal (getNext) toate canalele
		# buchetelor de dinaintea numarului, la fiecare numar tastat (zeci de mii de randuri cu buchetele de internet). Lista de
		# canale o face acum din numerotarea ei tinuta minte (ChannelSelection.hdsCanalLaNumar): buchetele numarate o data,
		# fiecare dintr-o singura lista, si numai pana la cel cautat. Cautarea veche ramane pentru o lista fara metoda
		# (searchNumberHelper ramane si pentru extensiile care il cheama).
		laNumar = getattr(self.servicelist, "hdsCanalLaNumar", None)
		if laNumar is not None:
			service, gasit = laNumar(number)
			if gasit is not None:
				bouquet = gasit
		elif not config.usage.multibouquet.value:
			service, number = self.searchNumberHelper(serviceHandler, number, bouquet)
		else:
			bouquetlist = serviceHandler.list(bouquet)
			if not bouquetlist is None:
				while number:
					bouquet = bouquetlist.getNext()
					if not bouquet.valid(): #check end of list
						break
					if bouquet.flags & eServiceReference.isDirectory:
						service, number = self.searchNumberHelper(serviceHandler, number, bouquet)
		if not service is None:
			# HDSatelit: dupa pornirea pe ultimul canal lista
			# n-are radacina pana la prima deschidere (hds_startup_suprimat), iar comparatia cu None arunca ValueError in
			# SWIG: o cifra apasata atunci oprea enigma2 (bsodFatal). Proba: teste/test_info_scurt.py.
			root = self.servicelist.getRoot()
			if root is None or root != bouquet: #already in correct bouquet?
				self.servicelist.clearPath()
				if self.servicelist.bouquet_root != bouquet:
					self.servicelist.enterPath(self.servicelist.bouquet_root)
				self.servicelist.enterPath(bouquet)
			self.servicelist.setCurrentSelection(service) #select the service in servicelist
			self.servicelist.zap()

config.misc.initialchannelselection = ConfigBoolean(default = True)

# HDSatelit: gasit un bug real -- config.tv.lastservice.value SE SALVEAZA la
# fiecare zap (ChannelSelection.saveChannel), dar NIMIC nu il citea inapoi la pornire. Codul
# de mai jos (firstRun) doar deschide lista de canale, o singura data, DOAR daca lastservice
# e gol (prima pornire vreodata) -- la a doua pornire in sus, nu se intampla nimic deloc, de
# aici ecranul negru raportat la testare. Adaugat startupService(), apelat mereu (nu doar la
# prima pornire), care reacordeaza pe lastservice sau pe optiunea aleasa mai jos.
def N_(text):
	"""Marcaj pentru xgettext (po/Makefile.am, --keyword=N_), fara efect: modulul se incarca inaintea limbii alese,
	deci textele alegerilor raman msgid-uri si ConfigSelection le traduce la afisare (getText, getMulti)."""
	return text


config.usage.hds_pornire = ConfigSelection(default="last", choices=[
	("last", N_("Ultimul canal urmărit")),
	("allsat", N_("Lista tuturor sateliților (include și Cablu/Terestru)")),
	("favorite", N_("Favorite")),
	("radio", N_("Radio")),
	("toate", N_("Toate canalele")),
	# 0.7.5 (LCS, orion_bilo, peretele LinuxSat 7480): canalul ales in lista de canale cu MENU > Pornește pe acest canal
	# (config.usage.hds_pornire_canal, Components/HdsListaSetari.py) sau din web (/channels)
	("canal", N_("Un canal ales")),
])
# MLW (0.7.5): cu Un canal ales, randul arata si numele canalului (starea setarii, deasupra ajutorului, pe televizor si in
# web; Components/HdsListaSetari.stare_pornire)
try:
	from Components.HdsListaSetari import stare_pornire as _hdsStarePornire
	config.usage.hds_pornire.hdsStare = _hdsStarePornire
except ImportError:
	pass


def hds_canal_de_dupa(serviceHandler, buchet_text, mort_text, exista, cel_mult=500):
	"""HDSatelit 0.7.6 (LP2, TODO 15.11 11:13 (LPN)): canalul de pornire cand ultimul canal urmarit nu mai exista (sters la o
	rescanare): in buchetul in care era (ultimul loc din config.tv.lastroot), primul canal de dupa el care exista, iar dupa
	capat de la inceput; cand nu mai e in buchet, primul care exista. Dosarele, semnele si randurile ascunse se sar. Buchetul
	vine dintr-o singura lista (getContent "S"), canalele se intreaba pe rand (exista = _hdsServiciulExista), cel mult cel_mult.
	Canalul se compara fara numele de la coada (primele 11 campuri). -> eServiceReference sau None (atunci pornirea trece mai
	departe pe lant, ca inainte)."""
	if not buchet_text or not mort_text:
		return None
	lista = serviceHandler.list(eServiceReference(buchet_text))
	if lista is None:
		return None
	try:
		texte = lista.getContent("S", False)
	except Exception:
		texte = None
	if not texte:
		return None
	cheie = ":".join(mort_text.split(":")[:11]).upper()
	locul = None
	for i, t in enumerate(texte):
		if ":".join(t.split(":")[:11]).upper() == cheie:
			locul = i
			break
	ordine = texte if locul is None else texte[locul + 1:] + texte[:locul]
	sari = eServiceReference.isDirectory | eServiceReference.isMarker | getattr(eServiceReference, "isInvisible", 512)
	for t in ordine:
		if cel_mult <= 0:
			break
		try:
			f = int(t.split(":", 2)[1])
		except (ValueError, IndexError):
			continue
		if f & sari:
			continue
		cel_mult -= 1
		ref = eServiceReference(t)
		if ref.valid() and exista(ref):
			return ref
	return None


class InfoBarChannelSelection:
	""" ChannelSelection - handles the channelSelection dialog and the initial
	channelChange actions which open the channelSelection dialog """
	def __init__(self):
		# HDSatelit: canalul din fisierul mic al canalului tinut minte, cand e mai nou decat settings (o oprire fara
		# iesire curata dupa ce canalul a stat un minut pe ecran), inainte ca lista sa fie facuta si inainte de primul
		# zap (Components/HdsCanalTinut.py)
		try:
			from Components.HdsCanalTinut import la_pornire
			la_pornire()
		except Exception as e:
			print("[InfoBar] HdsCanalTinut: %r" % (e,))
		#instantiate forever
		self.servicelist = self.session.instantiateDialog(ChannelSelection)
		self.onClose.append(self._hdsInchideListaAudio)

		# ecranul negru la pornire:
		# ChannelSelection are propriul mecanism intern (lastChannelRootTimer,
		# 100ms dupa creare -> __onCreate() -> zap() pe config.tv.lastservice), COMPLET independent de
		# startupService() de mai jos. Cele doua se bateau cap in cap: la hds_pornire != "last"
		# (ex. Favorite/Radio/Toate), 100ms mai tarziu acordarea era oricum trasa spre lastservice,
		# ignorand tacut alegerea utilizatorului; la hds_pornire == "last", ambele porneau acelasi
		# playService() aproape simultan (evStart dublu, vezi si bug-ul contorului din
		# InfoBarServiceErrorPopupSupport mai jos). O singura sursa de adevar: HDSatelit e sursa
		# (startupService() de mai jos, cu lantul de rezerva); mecanismul intern se suprima.
		self.servicelist.hds_startup_suprimat = True

		# HDSatelit: BUG REAL, introdus odata cu startupService() de
		# mai jos -- inregistrarea ActionMap ("ChannelSelectActions", tastele Up/Down/zapUp/
		# zapDown/openServiceList) ajunsese, din greseala, in INTERIORUL lui startupService(),
		# deci se inregistra DOAR cand acea metoda chiar rula. La prima pornire vreodata
		# (config.tv.lastservice gol), se ia ramura firstRun() de mai jos, startupService() nu
		# ruleaza niciodata, deci tastele de schimbare canal nu erau legate DELOC -- exact
		# starea "ecran fara serviciu activ, nimic nu raspunde" raportata la testare. Mutat
		# inapoi necondiționat in __init__, unde era inainte sa fie introdus bug-ul.
		self["ChannelSelectActions"] = HelpableActionMap(self, "InfobarChannelSelection",
			{
				"switchChannelUp": (self.switchChannelUp, _("open servicelist(up)")),
				"switchChannelDown": (self.switchChannelDown, _("open servicelist(down)")),
				"zapUp": (self.zapUp, _("previous channel")),
				"zapDown": (self.zapDown, _("next channel")),
				"historyBack": (self.historyBack, _("previous channel in history")),
				"historyNext": (self.historyNext, _("next channel in history")),
				"openServiceList": (self.openServiceList, _("open servicelist")),
			})
		# Numai sagetile orizontale: CH+/- si celelalte taste isi pastreaza actiunile.
		self["HdsVolumPrivitActions"] = ActionMap(["HdsVolumPrivitActions"], {
			"maiIncet": lambda: self._hdsVolumPrivit(False),
			"maiTare": lambda: self._hdsVolumPrivit(True),
		}, prio=-2)
		# HDSatelit: ajutorul (HELP) spune ce deschide sageata sus, dupa setare
		try:
			config.usage.hds_sageata_sus.addNotifier(self._hdsAjutorSageata, initial_call=True, immediate_feedback=False)
		except Exception as e:
			print("[InfoBar] sageata sus:", e)

		from os import environ as _hdsMediu
		if _hdsMediu.get("HDS_MOD_SIGUR") == "1":
			# HBC1112A: modul sigur (dupa 5 opriri in 10 minute): ultimul canal nu se porneste singur; poate fi chiar cel la
			# care a cazut interfata, iar omul trebuie sa ajunga la ecranul modului sigur si la asistenta. Canalul se
			# alege cu mana (lista de canale) sau revine cu „Pornește normal”.
			print('[InfoBar] pornire: modul sigur -> niciun canal pornit singur')
		elif config.misc.initialchannelselection.value and not config.tv.lastservice.value:
			print('[InfoBar] pornire: config.tv.lastservice gol -> firstRun (deschide lista, fara auto-play)')
			self.onShown.append(self.firstRun)
		else:
			# Nu e prima pornire -- fara asta ramanea ecran negru la orice pornire ulterioara.
			print('[InfoBar] pornire: config.tv.lastservice=%r -> startupService' % config.tv.lastservice.value)
			self.onShown.append(self.startupService)

	def hdsEtapaLista(self):
		"""VDU1412A 15.12 (Components/HdsEtapaPornire.py): radacina listei de canale se pune in etapa pornirii, inaintea
		interfetei (ChannelSelection.hdsPregatesteLista, pana acum la 300 s), ca prima deschidere a listei dupa interfata
		sa nu mai puna modul si sa nu mai umple lista pe loc. True = lista are modul."""
		# VDU1612A 16.12: modulele pe care le importa prima sageata SUS/JOS sau OK la privit (_hdsSageata, openServiceList:
		# _hdsIptvClasic, _hdsListaOrigineAudio) se importa aici, inaintea interfetei. Pe Viper .122 la ~9 s dupa interfata
		# cele doua .pyc mici asteptau discul 250 + 267 ms (sonda VDU16), pana la 1,5 s in proba PRZ1512A (v3).
		for nume in _HDS_MODULE_PRIMA_LISTA:
			try:
				__import__(nume)
			except Exception as eroare:
				print("[InfoBar] etapa, modulul listei %s: %s" % (nume, eroare))
		lista = getattr(self, "servicelist", None)
		pregateste = getattr(lista, "hdsPregatesteLista", None)
		if pregateste is None:
			return False
		pregateste()
		return bool(getattr(lista, "hdsModPus", False))

	def hdsPornesteInainteaNotificarii(self):
		"""Chemata de InfoBarNotifications.checkNotifications chiar inainte sa deschida o notificare peste bara. La
		pornire, startupService asteapta in onShown, iar bara nu se arata cat notificarea („Ce e nou” dupa o
		actualizare) e deschisa peste ea: canalul pornea abia la inchiderea ei.
		Aici pornirea se face acum, in spatele notificarii, numai cand ar reda direct ultimul canal (alegerea „Ultimul
		canal urmărit”, cu un canal care exista): celelalte alegeri deschid lista de canale, care nu trebuie sa
		acopere notificarea, deci raman la onShown, ca inainte. Fara notificari nu se schimba nimic."""
		if self.startupService not in self.onShown:
			return False
		if (config.usage.hds_pornire.value or "last") != "last":
			return False
		ref_text = config.tv.lastservice.value
		if not ref_text:
			return False
		ref = eServiceReference(ref_text)
		if not ref.valid() or not self._hdsServiciulExista(ref):
			return False
		print("[InfoBar] pornire: notificare la pornire -> canalul porneste in spatele ei")
		precedent = getattr(self, '_hdsServiciuPornire', None)
		self._hdsServiciuPornire = (ref.toString(), True)
		try:
			self.startupService()
		finally:
			self._hdsServiciuPornire = precedent
		return True

	def _hdsServiciulExista(self, ref):
		verificat = getattr(self, '_hdsServiciuPornire', None)
		if verificat is not None and verificat[0] == ref.toString():
			return verificat[1]
		# ref.valid() verifica doar ca stringul se
		# parseaza corect ca eServiceReference, NU ca serviciul chiar mai exista in lamedb/
		# bouquet-urile curente (ex. dupa o rescanare care a sters transponderul respectiv).
		# Cerere statica de informatii (fara acordare): un serviciu disparut nu are nume real.
		# Un flux (canalul de internet: 4097/5001/5002 sau 1:...:http, cu adresa in referinta) nu are nume in
		# referinta salvata, iar eStaticServiceMP3Info::getName da gol pentru o adresa „://”: era socotit disparut si,
		# cu un canal de internet ultimul urmarit, pornirea deschidea lista pe sateliti fara sa porneasca nimic
		# (receptorul de probe, 13.11.2026). Un flux se porneste: daca adresa nu mai raspunde, spune redarea. Numai canalul releului
		# local (127.0.0.1:8897) al unei surse sterse de om e disparut: stergeSursa scoate si canale-<sursa>.json
		# (Components/HdsIptvSurse.py), releul nu-l mai are, iar pornirea trece mai departe pe lant, ca la un canal DVB
		# disparut. Un singur stat, fara citirea surselor.
		cale = ref.getPath() or ""
		if "://" in cale:
			try:
				from Components import HdsIptvSurse
				sid = HdsIptvSurse.desparteCale(cale)[0]
				if sid is not None:
					return fileExists(HdsIptvSurse._caleCanale(sid))
			except Exception as e:
				print("[InfoBar] canalul de internet: %r" % (e,))
			return True
		try:
			# 0.7.6 (LP2, TODO 15.11 11:13 (LPN)): nucleul se intreaba cu referinta FARA numele de la coada. Ultimul canal
			# urmarit (config.tv.lastservice) se tine cu numele din buchet, iar eStaticServiceDVBInformation::getName da numele
			# din referinta fara sa caute in lamedb: un canal DVB sters la o rescanare parea existent si pornirea mergea pe un
			# canal mort. Fara nume, un canal din lamedb da numele lui (eDVBService::getName), unul sters da gol. Un sub-canal
			# (TSID-ul parintelui in referinta) nu e in lamedb: ramane intrebat cu numele, ca inainte.
			intrebat = ref
			campuri = ref.toString().split(":")
			if len(campuri) > 11 and campuri[11] and not campuri[8].strip("0"):
				intrebat = eServiceReference(":".join(campuri[:11]))
			info = eServiceCenter.getInstance().info(intrebat)
			if info is None:
				return False
			name = info.getName(intrebat)
			return bool(name) and name != intrebat.toString()
		except Exception:
			return False

	def _hdsCanalDeDupa(self, ref_text):
		"""0.7.6 (LP2): ultimul canal urmarit nu mai exista: canalul de dupa el din buchetul in care era (hds_canal_de_dupa),
		ca televizorul sa porneasca pe un canal in loc sa deschida lista. -> eServiceReference sau None."""
		try:
			locul = [x for x in (config.tv.lastroot.value or "").split(";") if x]
			if not locul:
				return None
			return hds_canal_de_dupa(eServiceCenter.getInstance(), locul[-1], ref_text, self._hdsServiciulExista)
		except Exception as e:
			print("[InfoBar] canalul de dupa cel sters: %r" % (e,))
			return None

	def _hdsListaAreContinut(self):
		# CORECTIE -- prima presupunere (ref.valid() pe
		# getCurrentSelection()) tot gresita, confirmat cu un al doilea test real cu captura: pe o
		# lista goala, "current selection" e insasi referinta bouquet-ului/radacinii (un marcaj de
		# director, care e "valid()" ca referinta chiar daca nu are NICIUN canal inauntru) -- deci tot
		# ramanea pe Favorite goale. Solutia corecta, gasita citind Components/ServiceList.py:
		# getRootServices() (linia ~179) chiar ENUMERA continutul radacinii curente prin
		# eServiceCenter.list()+getNext() (acelasi API folosit peste tot in acest fisier pentru liste
		# de bouquet-uri) si intoarce o lista Python goala daca radacina n-are nimic -- fara ambiguitate
		# de tip "marcaj vs canal real". self.servicelist e ecranul ChannelSelection; widget-ul
		# ServiceList propriu-zis e self.servicelist.servicelist (vezi ChannelSelectionBase.__init__).
		try:
			return bool(self.servicelist.servicelist.getRootServices())
		except Exception:
			return False

	def startupService(self):
		# apelata fie automat din onShown (pornire normala), fie direct din firstRun() (prima
		# pornire vreodata) -- in al doilea caz nu era adaugata in onShown, deci remove() ar
		# arunca ValueError daca n-am verifica intai ca e chiar acolo.
		if self.startupService in self.onShown:
			self.onShown.remove(self.startupService)
		print('[InfoBar] startupService: alegere=%r lastservice=%r' % (config.usage.hds_pornire.value, config.tv.lastservice.value))
		alegere = config.usage.hds_pornire.value
		if not alegere:
			alegere = "last"

		# ecran gol la pornire pe Favorite fara canale adaugate:
		# daca optiunea aleasa (implicita sau setata de utilizator) duce
		# la o lista goala SAU la un canal disparut din lamedb, nu se mai ramane pe ecran negru --
		# se trece la urmatoarea optiune din lant, pana una chiar are continut. Lantul incepe cu
		# optiunea aleasa, apoi restul, in ordinea din meniul de Setari (fara repetare).
		self._hdsLantPornire = [alegere] + [o for o in ("last", "allsat", "toate", "favorite", "radio") if o != alegere]
		if alegere == "canal":
			# canalul ales lipseste (sters, alta lista): ca inainte, ultimul canal urmarit si restul lantului
			self._hdsLantPornire = ["canal", "last", "allsat", "toate", "favorite", "radio"]
		if alegere == "last" and getattr(self, '_hdsPornireInternetFaraAntena', lambda: False)():
			return
		self._hdsIncercarePornire(0)

	def _hdsPornireInternetFaraAntena(self):
		"""Un ultim canal DVB-S fara antena configurata lasa loc primului flux TV local."""
		text = config.tv.lastservice.value
		def fara_antena():
			try:
				from Components.NimManager import nimmanager
				p = text.split(':')
				return (p[0] == '1' and len(p) > 10 and not p[10] and
					(int(p[6], 16) >> 16) not in (0xEEEE, 0xFFFF) and not nimmanager.getConfiguredSats())
			except (ImportError, AttributeError, ValueError, IndexError):
				return False
		if not fara_antena():
			return False
		from Components.HdsListaSetari import cere_primul_internet_tv
		from Screens.ChannelSelection import hds_stare_numerotare_la_zi
		versiune = getattr(hds_stare_numerotare_la_zi, 'versiune', 0)
		nav = self.session.nav
		anterior = nav.getCurrentlyPlayingServiceReference()
		anterior = anterior.toString() if anterior is not None else None
		vechi = getattr(self, '_hdsInternetPornire', None)
		if vechi is not None:
			vechi['inchide']()
		stare = self._hdsInternetPornire = {'oprit': False, 'lucrare': None}
		def inchide():
			stare['oprit'] = True
			if stare['lucrare'] is not None:
				stare['lucrare'].opreste()
			if inchide in self.onClose:
				self.onClose.remove(inchide)
		stare['inchide'] = inchide
		self.onClose.append(inchide)
		def gata(ref_text):
			if inchide in self.onClose:
				self.onClose.remove(inchide)
			if stare['oprit'] or self._hdsInternetPornire is not stare:
				return
			curent = nav.getCurrentlyPlayingServiceReference()
			curent = curent.toString() if curent is not None else None
			if curent != anterior or config.tv.lastservice.value != text or config.usage.hds_pornire.value != 'last':
				return
			if getattr(hds_stare_numerotare_la_zi, 'versiune', 0) != versiune:
				self._hdsPornireInternetFaraAntena()
				return
			if not ref_text or not fara_antena():
				self._hdsIncercarePornire(0)
				return
			ref = eServiceReference(ref_text)
			if ref.valid():
				nav.playService(ref)
				self.servicelist.saveChannel(ref)
				self._hdsIstoricPornire(ref)
		try:
			stare['lucrare'] = cere_primul_internet_tv(gata)
		except Exception:
			gata('')
		return True

	def _hdsPornesteCuNume(self, ref, radio):
		from Components.HdsListaSetari import cere_nume_din_buchete
		nav = self.session.nav
		anterior = nav.getCurrentlyPlayingServiceReference()
		anterior = anterior.toString() if anterior is not None else None
		stare = getattr(self, '_hdsNumePornire', None)
		if stare is not None:
			stare['oprit'] = True
			if stare['lucrare'] is not None:
				stare['lucrare'].opreste()
		stare = self._hdsNumePornire = {'oprit': False, 'lucrare': None}
		def inchide():
			stare['oprit'] = True
			if stare['lucrare'] is not None:
				stare['lucrare'].opreste()
		self.onClose.append(inchide)
		def gata(nume):
			if inchide in self.onClose:
				self.onClose.remove(inchide)
			if stare['oprit']:
				return
			curent = nav.getCurrentlyPlayingServiceReference()
			curent = curent.toString() if curent is not None else None
			if curent != anterior:
				return
			if nume:
				ref.setName(nume)
			nav.playService(ref)
			aseaza = getattr(self, '_hdsAseazaCanalPornire', None)
			if aseaza is not None:
				aseaza(ref, radio)
			istoric = getattr(self, '_hdsIstoricPornire', None)
			if istoric is not None:
				istoric(ref, radio)
		try:
			stare['lucrare'] = cere_nume_din_buchete(ref.toString(), gata)
		except Exception:
			gata('')

	def _hdsAseazaCanalPornire(self, ref, radio):
		"""Lista urmeaza canalul ales, numai cat pornirea nu a fost inlocuita de o actiune."""
		from Components.HdsListaSetari import cere_cale_din_buchete
		from Screens.ChannelSelection import hds_stare_numerotare_la_zi
		sl, nav = self.servicelist, self.session.nav
		stare = getattr(self, '_hdsLocPornire', None)
		if stare is not None:
			stare['oprit'] = True
			if stare['lucrare'] is not None:
				stare['lucrare'].opreste()
		stare = self._hdsLocPornire = {'oprit': False, 'lucrare': None}
		loc = sl.lastroot.value
		drum = list(sl.servicePath)
		generatie = getattr(hds_stare_numerotare_la_zi, 'versiune', 0)
		def inchide():
			stare['oprit'] = True
			if stare['lucrare'] is not None:
				stare['lucrare'].opreste()
		self.onClose.append(inchide)
		def gata(cale):
			if stare['oprit']:
				return
			if inchide in self.onClose:
				self.onClose.remove(inchide)
			if not cale:
				return
			curent = nav.getCurrentlyPlayingServiceReference()
			if curent is None or curent != ref or sl.lastroot.value != loc:
				return
			if sl.servicePath != drum:
				return
			if getattr(hds_stare_numerotare_la_zi, 'versiune', 0) != generatie:
				return
			sl.clearPath()
			for text in cale:
				sl.enterPath(eServiceReference(text))
			sl.setCurrentSelection(ref)
			sl.saveRoot()
			from Components.HdsCanalTinut import programeaza_scrierea
			programeaza_scrierea()
			if len(sl.history) == 1 and sl.history[0][-1] == ref:
				sl.history[0] = [eServiceReference(text) for text in cale] + [ref]
		try:
			stare['lucrare'] = cere_cale_din_buchete(ref.toString(), radio, gata)
		except Exception as e:
			if inchide in self.onClose:
				self.onClose.remove(inchide)
			print('[InfoBar] buchetul canalului de pornire: %s' % type(e).__name__)

	def _hdsIncercarePornire(self, index):
		lant = self._hdsLantPornire
		if index >= len(lant):
			# gasit pe o captura reala si confirmat prin
			# emulator cu lamedb chiar gol: lant epuizat -> setModeTv() singur, fara niciun showXxx()
			# explicit dupa el, cade pe radacina implicita din config.tv.lastroot (Favorite) prin
			# restoreRoot() -- exact ecranul "Selectare canal (TV) Favorite" gol din captura, cu titlul
			# identic, confirmat linie cu linie in jurnal). Asta inseamna ca receptorul chiar n-are NICIUN
			# canal scanat nicaieri (nu doar in Favorite) -- mesajul corect nu e "lipsa semnal", ci
			# instiintarea clara de mai jos, nu un ecran gol nemotivat.
			# bug gasit la testarea live a mesajului: session.open(MessageBox, ...) urmat
			# imediat de execDialog(self.servicelist) lasa mesajul ACOPERIT de ecranul de canale (ambele
			# sunt dialoguri pe tot ecranul, cel din urma aratat il acopera pe primul) -- verificat cu
			# captura reala la 5s si la 8s, mesajul nu se vede deloc. Solutia: canalele se arata abia
			# DUPA ce mesajul se inchide (callback), nu concurent.
			print('[InfoBar] startupService: lant epuizat, niciun canal nicaieri -- mesaj catre utilizator')
			self.servicelist.setModeTv()
			self.session.openWithCallback(lambda *a: self.session.execDialog(self.servicelist),
				MessageBox, _("Niciun canal găsit. Mergi la Scanare canale din Meniu."), MessageBox.TYPE_INFO, timeout=10)
			return
		incercare = lant[index]
		if incercare == "canal":
			ref_text = getattr(config.usage, "hds_pornire_canal", None) and config.usage.hds_pornire_canal.value
			if ref_text:
				ref = eServiceReference(ref_text)
				if ref.valid() and self._hdsServiciulExista(ref):
					try:
						from Components.HdsCanalTinut import e_radio
						radio = e_radio(ref)
					except ImportError:
						radio = False
					if radio:
						# un post de radio: lista radio, ca la zap-ul din lista, apoi postul
						self.servicelist.setModeRadio()
					# 0.7.6 (LPN, TODO 15.11 08:58 (MLW)): un canal de internet tinut fara nume (ales inainte ca referinta sa
					# se tina cu numele) ia numele din buchetele omului, ca bara sa nu arate adresa sau nimic
					try:
						if not ref.getName() and ref.getPath():
							if getattr(self, 'onClose', None) is not None:
								self._hdsPornesteCuNume(ref, radio)
								return
							from Components.HdsListaSetari import nume_din_buchete
							nume = nume_din_buchete(ref_text)
							if nume:
								ref.setName(nume)
					except Exception as e:
						print("[InfoBar] numele canalului de pornire: %r" % (e,))
					self.session.nav.playService(ref)
					aseaza = getattr(self, '_hdsAseazaCanalPornire', None)
					if aseaza is not None:
						aseaza(ref, radio)
					# getattr: probele de pe PC copiaza numai unele metode pe o bara de proba
					istoric = getattr(self, "_hdsIstoricPornire", None)
					if istoric is not None:
						istoric(ref, radio)
					return
			self._hdsIncercarePornire(index + 1)
			return
		if incercare == "last":
			ref_text = config.tv.lastservice.value
			if ref_text:
				ref = eServiceReference(ref_text)
				if ref.valid() and self._hdsServiciulExista(ref):
					self.session.nav.playService(ref)
					istoric = getattr(self, "_hdsIstoricPornire", None)
					if istoric is not None:
						istoric(ref)
					return
				# 0.7.6 (LP2): canalul nu mai exista (sters la o rescanare): canalul de dupa el din acelasi buchet, nu lista
				urmator = self._hdsCanalDeDupa(ref_text) if ref.valid() else None
				if urmator is not None:
					print("[InfoBar] startupService: ultimul canal nu mai exista -> %r" % urmator.toString())
					self.session.nav.playService(urmator)
					istoric = getattr(self, "_hdsIstoricPornire", None)
					if istoric is not None:
						istoric(urmator)
					return
			self._hdsIncercarePornire(index + 1)  # lastservice gol/invalid/disparut -- urmatoarea
			return
		elif incercare == "allsat":
			self.servicelist.setModeTv()
			self.servicelist.showSatellites()
		elif incercare == "favorite":
			self.servicelist.setModeTv()
			self.servicelist.showFavourites()
		elif incercare == "radio":
			self.servicelist.setModeRadio()
		elif incercare == "toate":
			self.servicelist.setModeTv()
			self.servicelist.showAllServices()
		else:
			self._hdsIncercarePornire(index + 1)
			return
		# CORECTIE (gasita cu teste reale, cu captura): verificarea imediata, sincrona,
		# a continutului (chiar dupa showXxx()) da rezultate corecte pentru datele brute (getRoot/
		# getRootServices citesc corect noua radacina), DAR ecranul CHIAR afisat (titlul, lista
		# vizuala) ramanea, la teste, pe starea VECHE cand doua showXxx() rulau una dupa alta fara
		# nicio pauza -- Enigma2 pare sa aiba nevoie de o tura de bucla principala ca sa desks
		# schimbarea de radacina pana la widget-ul GUI. Un timer scurt (50ms), acelasi tipar deja
		# folosit in acest cod (lastChannelRootTimer, 100ms), rezolva -- verificat direct: cu el,
		# lantul chiar trece de pe Favorite goale pe urmatoarea optiune cu continut real.
		t = eTimer()
		self._hdsTimerPornire = t  # pastrat pe self, altfel garbage-collector-ul l-ar putea sterge
		t.callback.append(boundFunction(self._hdsVerificaSiContinuaPornire, index))
		t.start(50, True)

	def _hdsIstoricPornire(self, ref, radio=False):
		"""Canalul pornit de lant intra in istoricul listei de canale (ChannelSelection.hdsIstoricPornire), ca dupa primul zap
		0 (canalul dinainte) si istoricul inapoi sa intoarca la el. Un post de radio pornit cu lista radio separata (fara modul
		radio comun) nu intra in istoricul listei TV, ca la cautare (hdsPornesteGasit). O greseala aici nu opreste pornirea."""
		if radio and not config.usage.e1like_radio_mode.value:
			return
		pune = getattr(getattr(self, "servicelist", None), "hdsIstoricPornire", None)
		if pune is None:
			return
		try:
			pune(ref)
		except Exception as e:
			print("[InfoBar] istoricul canalului de pornire: %r" % (e,))

	def _hdsVerificaSiContinuaPornire(self, index):
		are = self._hdsListaAreContinut()
		print('[InfoBar] startupService: incercare=%r are_continut=%r' % (self._hdsLantPornire[index], are))
		if are:
			self._hdsDeschideListaPornire()
			return
		self._hdsIncercarePornire(index + 1)

	def _hdsDeschideListaPornire(self, pas=0):
		"""0.7.7 (DLG): lista de canale de la capatul lantului de pornire. Lantul construieste lista pe
		firul interfetei (cateva secunde pe un receptor mic), iar o tasta apasata intre timp (JOS, SUS, OK) o deschide deja;
		deschisa inca o data de aici, lista ajungea de doua ori in stiva si al doilea EXIT oprea interfata (processDelayHds).
		Lista se deschide numai daca nu e deja deschisa si InfoBar e ecranul de sus. Cu alt ecran deasupra (o fereastra a
		pornirii, o intrebare, meniul) se asteapta pana revine InfoBar; daca intre timp lista a fost deschisa sau merge un
		canal, nu se mai deschide."""
		s = self.session
		lista = self.servicelist
		if s.current_dialog is lista or any(d[0] is lista for d in s.dialog_stack):
			print("[InfoBar] startupService: lista de canale e deja deschisa (o tasta apasata la pornire), n-o deschid a doua oara")
			return
		if pas and s.nav.getCurrentlyPlayingServiceOrGroup() is not None:
			print("[InfoBar] startupService: merge deja un canal, lista de canale nu se mai deschide")
			return
		if s.current_dialog is self:
			if pas:
				print("[InfoBar] startupService: InfoBar e iar ecranul de sus, deschid lista de canale")
			if getattr(self, "_hdsIptvClasic", lambda: False)():
				return
			s.execDialog(lista)
			return
		if not pas:
			print("[InfoBar] startupService: deasupra e %s, lista de canale se deschide cand revine InfoBar" % s.current_dialog.__class__.__name__)
		t = eTimer()
		self._hdsTimerPornire = t
		t.callback.append(boundFunction(self._hdsDeschideListaPornire, pas + 1))
		t.start(500, True)

	def showTvChannelList(self, zap=False):
		self._hdsRadioListaExplicita = None
		self.servicelist.setModeTv()
		if zap:
			self.servicelist.zap()
		if getattr(self, "_hdsIptvClasic", lambda: False)():
			return
		self.session.execDialog(self.servicelist)

	def showRadioChannelList(self, zap=False):
		alege = getattr(self, "_hdsAlegeListaRadioAudio", None)
		if alege is not None:
			alege()
		self.servicelist.setModeRadio()
		if zap:
			self.servicelist.zap()
		self.session.execDialog(self.servicelist)

	def firstRun(self):
		self.onShown.remove(self.firstRun)
		config.misc.initialchannelselection.value = False
		config.misc.initialchannelselection.save()
		# HDSatelit: inainte deschidea direct lista de canale (switchChannelDown),
		# indiferent de optiunea aleasa de utilizator in "What to show at startup" -- pe o lista
		# complet goala (niciun canal scanat inca, cazul obisnuit la o pornire chiar prima data)
		# asta arata identic cu un ecran gol/negru. Acum foloseste aceeasi logica din
		# startupService() (Favorite/Sateliti/Radio/Toate cand sunt alese), consecvent cu orice
		# pornire ulterioara -- "last" nu are ce reface (nu exista inca niciun lastservice la
		# prima pornire), ramane pe deschiderea listei, ca pana acum.
		self.startupService()

	def historyBack(self):
		self.servicelist.historyBack()

	def historyNext(self):
		self.servicelist.historyNext()

	def _hdsInchideListaAudio(self):
		self._hdsListaAudioInchisa = True
		self._hdsRadioListaExplicita = None

	def _hdsIstoricListaAudio(self):
		lista = getattr(self, "servicelist", None)
		istoric = getattr(lista, "history", ())
		poz = getattr(lista, "history_pos", -1)
		return istoric[poz] if 0 <= poz < len(istoric) else None

	def _hdsAlegeListaRadioAudio(self):
		# O singura intrare tinuta ca marcaj, fara referinte la ferestre. Chiar acelasi post ales explicit din Radio
		# ramane pe traseul radio; un zap ulterior din buchetul TV scrie o alta intrare in istoric.
		self._hdsRadioListaExplicita = self._hdsIstoricListaAudio() or True

	def _hdsListaOrigineAudio(self, sus=None):
		"""Lista curenta a unui serviciu audio dintr-un buchet TV, fara schimbarea redarii sau a modului."""
		sesiune = getattr(self, "session", None)
		lista = getattr(self, "servicelist", None)
		if sesiune is None or lista is None or getattr(self, "_hdsListaAudioInchisa", False):
			return False
		if getattr(lista, "mode", -1) != 0 or getattr(self, "hdsListaRadioDeschisa", False):
			return False
		if getattr(lista, "movemode", False) or getattr(lista, "bouquet_mark_edit", 0):
			return False
		ref = sesiune.nav.getCurrentlyPlayingServiceReference()
		if ref is None or not ref.valid():
			return False
		if not self._hdsPeRadio():
			from Components.HdsRadioDate import este_radio_ref
			if not este_radio_ref(ref.toString()):
				return False
		original = getattr(sesiune.nav, "getCurrentServiceReferenceOriginal", None)
		original = original() if original is not None else None
		if original is not None and original.valid():
			ref = original
		intrare = self._hdsIstoricListaAudio()
		explicit = getattr(self, "_hdsRadioListaExplicita", None)
		if (explicit is True and intrare is None) or (explicit is not None and intrare is explicit):
			return False
		if intrare and len(intrare) > 1 and intrare[-1] == ref:
			cale = intrare[:-1]
		elif explicit is None and lista.getCurrentSelection() == ref:
			# Pornirea fara istoric: numai selectia exacta, niciodata simplul tip radio al serviciului.
			cale = getattr(lista, "servicePath", ())[:]
		else:
			return False
		if not cale or any(not r.valid() for r in cale):
			return False
		buchet = cale[-1].getPath()
		parti = buchet.split('"')
		if 'FROM BOUQUET "' not in buchet or len(parti) < 3 or not parti[1].endswith(".tv"):
			return False
		continut = eServiceCenter.getInstance().list(cale[-1])
		if continut is None or ref.toString() not in (continut.getContent("S", True) or ()):
			return False
		# Ca setHistoryPath din API-ul listei: servicePath este aliasul listei TV, deci se modifica in loc.
		if list(getattr(lista, "servicePath", ())) != list(cale):
			del lista.servicePath[:]
			lista.servicePath += cale
			lista.setRoot(cale[-1])
		lista.setCurrentSelection(ref)
		self._hdsRadioListaExplicita = None
		if sus is not None:
			from Components.HdsSageti import cursor_pe_canal
			if not cursor_pe_canal():
				if sus:
					lista.moveUp()
				else:
					lista.moveDown()
		sesiune.execDialog(lista)
		return True

	def _hdsPeRadio(self):
		radio = getattr(self, "hdsRadio", None)
		if radio is not None and radio.radio:
			return True
		separat = getattr(self, "_hdsRadioSeparat", None)
		if separat is not None and separat():
			return True
		return getattr(self.servicelist, "mode", 0) == 1

	def _hdsRadioSeparat(self):
		"""Merge un post de radio (tip de serviciu 2 sau 0x0A in referinta: radio prin satelit, DAB+ din satelit, radio
		online), iar radioul are lista lui (ChannelSelectionRadio, "mod radio separat" oprit), deci lista barei e pe TV.
		Numai dupa referinta, nu dupa starea ecranului radio: cu ecranul radio oprit din setari (sau cat harta lui nu
		e pornita) tastele ajung aici, iar lista barei le-ar duce pe un canal TV (rafejo, Vu+ Uno 4K SE, forumul 801
		#2183: in lista radio DAB, schimbarea postului ducea in lista TV). Un canal TV numai cu sunet nu e post de radio."""
		if config.usage.e1like_radio_mode.value or getattr(self.servicelist, "mode", 0) == 1:
			return False
		radio = getattr(self, "hdsRadio", None)
		if radio is not None and getattr(radio, "numai_sunet", False):
			return False
		try:
			from Components import HdsRadioDate as RD
			ref_text = RD.ref_curenta(self.session)[1]
			return bool(ref_text) and RD.este_radio_ref(ref_text) and not RD.este_fisier(ref_text)
		except Exception as e:
			print("[InfoBarGenerics] postul de radio de acum: %s" % e)
			return False

	def _hdsZapRadio(self, directie):
		"""P+ / P- (si stanga / dreapta) pe un post de radio cu lista radio separata: postul urmator (1) sau anterior (-1)
		din lista radio aleasa ultima data (HdsRadioDate.vecin, ca ecranul radio), nu un canal din lista TV a barii.
		-> True cand tasta e a radioului (si cand nu exista inca o lista radio aleasa: atunci nu face nimic)."""
		if not self._hdsRadioSeparat():
			return False
		try:
			from Components import HdsRadioDate as RD
			nou = RD.vecin(RD.ref_curenta(self.session)[1], directie)
			if nou is not None:
				self.session.nav.playService(nou)
				config.radio.lastservice.value = nou.toString()
				config.radio.lastservice.save()
		except Exception as e:
			print("[InfoBarGenerics] postul de radio urmator: %s" % e)
		return True

	def _hdsListaRadioSeparata(self):
		"""Lista de canale ceruta pe un post de radio cu lista radio separata (CH+ / CH- pe telecomenzile care deschid
		lista, OK cu "lista" la privit): lista radio, cu postul care merge, nu lista TV. -> True daca a deschis-o."""
		arata_radio = getattr(self, "showRadio", None)
		if arata_radio is None or not self._hdsRadioSeparat():
			return False
		arata_radio()
		return True

	def _hdsTastePrivitActive(self):
		"""Doar pe bara activa, fara a doua bara si fara tastele de derulare ale unui film sau timeshift."""
		if not self.execing or self.session.current_dialog is not self:
			return False
		if self._hdsSecondaVizibila():
			return False
		derulare = self.get("SeekActions")
		return not (derulare is not None and derulare.enabled)

	def _hdsFluxInDirect(self):
		"""Pe bara activa merge un flux de internet in direct (IPTV 4097/5001/5002 din liste sau din buchetele omului), redat normal: cu
		setarea "volum", stanga/dreapta raman la volum si cand fluxul se poate derula (Ozgur, Vu+ Solo SE, e-mail 6318). Filmele, serialele,
		emisiunile din arhiva, fisierele, pauza, derularea pornita si timeshift-ul raman la derulare (Components/HdsIptvSurse.fluxInDirect)."""
		if not self.execing or self.session.current_dialog is not self or self._hdsSecondaVizibila():
			return False
		joc = getattr(self, "SEEK_STATE_PLAY", None)
		if joc is not None and getattr(self, "seekstate", joc) != joc:
			return False
		if getattr(self, "timeshift_enabled", False):
			return False
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None:
			return False
		try:
			from Components.HdsIptvSurse import fluxInDirect
			if not fluxInDirect(ref.type, ref.getPath()):
				return False
			serviciu = self.session.nav.getCurrentService()
			cautare = serviciu and serviciu.seek()
			lungime = cautare.getLength() if cautare else None
			# un film sau o emisiune din arhiva are lungime; un flux in direct nu (0 sau eroare)
			return not (lungime and not lungime[0] and lungime[1] > 0)
		except Exception as e:
			print("[InfoBarGenerics] fluxul in direct: %s" % e)
			return False

	def _hdsVolumPrivit(self, maiTare):
		alegere = getattr(config.usage, "hds_stanga_dreapta_privire", None)
		if getattr(alegere, "value", "actual") != "volum":
			return 0
		# getattr: probele de pe PC copiaza numai unele metode pe o bara de proba
		flux = getattr(self, "_hdsFluxInDirect", None)
		if not self._hdsTastePrivitActive() and not (flux is not None and flux()):
			return 0
		from Components.VolumeControl import VolumeControl
		volum = VolumeControl.instance
		if volum is not None:
			if maiTare:
				volum.volUp()
			else:
				volum.volDown()
		return 1

	def _hdsListaDinOk(self):
		alegere = getattr(config.usage, "hds_ok_privire", None)
		if getattr(alegere, "value", "bara") != "lista":
			return False
		flux = getattr(self, "_hdsFluxInDirect", None)
		if not self._hdsTastePrivitActive() and not (flux is not None and flux()):
			return False
		self.openServiceList()
		return True

	def _hdsAjutorSageata(self, element=None):
		from Components.HdsSageti import sageata
		texte = {"radio": _("Lista de canale radio"), "tv": _("Lista de canale TV"),
			"current": _("Lista modului curent (TV sau radio)")}
		sus = texte.get(sageata(True)) or (_("previous channel") if sageata(True) == "zap_invers" else _("next channel"))
		jos = texte.get(sageata(False)) or (_("next channel") if sageata(False) == "zap_invers" else _("previous channel"))
		harta = self.get("ChannelSelectActions") if hasattr(self, "get") else None
		for (h, context, actiuni) in getattr(self, "helpList", []):
			if h is harta:
				for i, (actiune, _vechi) in enumerate(actiuni):
					if actiune == "switchChannelUp":
						actiuni[i] = (actiune, sus)
					elif actiune == "switchChannelDown":
						actiuni[i] = (actiune, jos)

	def _hdsSageata(self, sus):
		"""HDSatelit: sagetile SUS si JOS la privit, dupa setarea "Săgețile sus și jos la privit" (Components/HdsSageti.py).
		Lista radio de pe TV: numai lista, cu cursorul pe ultimul post de radio; canalul TV merge pana se alege un post
		(spre deosebire de tasta RADIO, care porneste radioul). Lista TV de pe radio: ca tasta TV. Lista in care esti
		deja: lista de acum, cu un rand mai sus sau mai jos. Schimbarea canalului are doua sensuri, dupa alegere."""
		from Components.HdsSageti import sageata
		fel = sageata(sus)
		if fel == "current":
			origine = getattr(self, "_hdsListaOrigineAudio", None)
			if origine is not None and origine(sus):
				return
			fel = "radio" if self._hdsPeRadio() else "tv"
		if fel in ("zap", "zap_invers"):
			if sus == (fel == "zap"):
				self.zapDown()
			else:
				self.zapUp()
			return
		peRadio = getattr(self.servicelist, "mode", 0) == 1
		if fel == "radio" and not peRadio and getattr(self, "showRadio", None) is not None:
			self.showRadio(faraPornire=True)
			return
		if fel == "tv" and peRadio and getattr(self, "showTv", None) is not None:
			self.showTv()
			return
		if getattr(self, "_hdsIptvClasic", lambda: False)():
			return
		import Components.HdsSageti as hds_sageti
		pe_canal = getattr(hds_sageti, "cursor_pe_canal", None)
		if pe_canal is not None and pe_canal():
			self.servicelist.hdsCursorLaDeschidere()
		elif sus:
			self.servicelist.moveUp()
		else:
			self.servicelist.moveDown()
		self.session.execDialog(self.servicelist)

	def switchChannelUp(self):
		self._hdsSageata(True)

	def switchChannelDown(self):
		self._hdsSageata(False)

	def _hdsIptvClasic(self, mini=False):
		from Components.HdsIptvClasic import deschide
		return deschide(self, mini=mini)

	def openServiceList(self):
		origine = getattr(self, "_hdsListaOrigineAudio", None)
		if origine is not None and origine():
			return
		iptv = getattr(self, "_hdsIptvClasic", None)
		if iptv is not None and iptv():
			return
		# getattr: probele de pe PC copiaza numai metodele de aici pe o bara de proba
		lista_radio = getattr(self, "_hdsListaRadioSeparata", None)
		if lista_radio is not None and lista_radio():
			return
		self.session.execDialog(self.servicelist)

	def zapUp(self):
		from Components.HdsTasteRapide import schimba_buchet_la_zap, asezare_neutrino
		asezare = asezare_neutrino(config) and getattr(self, "hdsAsezarePrivitActiva", lambda: True)()
		zap_radio = getattr(self, "_hdsZapRadio", None)
		if zap_radio is not None and zap_radio(-1):
			return
		if asezare:
			curent = self.servicelist.getCurrentSelection()
			if curent is None or not curent.valid():
				return
		if self.servicelist.inBouquet():
			prev = self.servicelist.getCurrentSelection()
			if prev:
				prev = prev.toString()
				while True:
					if schimba_buchet_la_zap(config, asezare):
						if self.servicelist.atBegin():
							self.servicelist.prevBouquet()
					self.servicelist.moveUp()
					cur = self.servicelist.getCurrentSelection()
					if not cur or (not (cur.flags & 64)) or cur.toString() == prev:
						break
		else:
			self.servicelist.moveUp()
		self.servicelist.zap()

	def zapDown(self):
		from Components.HdsTasteRapide import schimba_buchet_la_zap, asezare_neutrino
		asezare = asezare_neutrino(config) and getattr(self, "hdsAsezarePrivitActiva", lambda: True)()
		zap_radio = getattr(self, "_hdsZapRadio", None)
		if zap_radio is not None and zap_radio(1):
			return
		if asezare:
			curent = self.servicelist.getCurrentSelection()
			if curent is None or not curent.valid():
				return
		if self.servicelist.inBouquet():
			prev = self.servicelist.getCurrentSelection()
			if prev:
				prev = prev.toString()
				while True:
					if schimba_buchet_la_zap(config, asezare) and self.servicelist.atEnd():
						self.servicelist.nextBouquet()
					else:
						self.servicelist.moveDown()
					cur = self.servicelist.getCurrentSelection()
					if not cur or (not (cur.flags & 64)) or cur.toString() == prev:
						break
		else:
			self.servicelist.moveDown()
		self.servicelist.zap()

class _HdsMeniuInPregatire(Screen):
	"""Primul cadru al meniului ramane operabil cat se pregatesc elementele."""
	def __init__(self, session, nod):
		from xml.etree.ElementTree import Element, SubElement, tostring
		import skin
		aspect = config.skin.layout_meniu.value
		# MCL1312A: cu aspectul coloane cadrul are latimea coloanelor (ecranul MenuColoane e scris in cod, Components/HdsMeniuColoane)
		nume = {"dale": "MenuDale", "coloane": "MenuColoane"}.get(aspect, "Menu")
		element, _cale = skin.lookupScreen(nume, 0)
		atribute = dict(element.attrib) if element is not None else dict(position="72,40", size="1776,1000" if aspect == "coloane" else "1000,1000", flags="wfNoBorder", backgroundColor="hdsPanelDialog")
		atribute["name"] = "HdsMeniuInPregatire"
		cadru = Element("screen", atribute)
		SubElement(cadru, "widget", dict(source="Title", render="Label", position="32,24", size="900,56", font="HdsRegular;36", transparent="1"))
		self.skin = tostring(cadru, encoding="unicode")
		Screen.__init__(self, session)
		self.setTitle(_(nod.get("title") or nod.get("text") or ""))
		self["actions"] = ActionMap(["OkCancelActions", "MenuActions"], {"cancel": lambda: self.close(False), "menu": lambda: self.close(False)})


class InfoBarMenu:
	""" Handles a menu action, to open the (main) menu """
	_hdsMeniuOprit = True
	def __init__(self):
		self["MenuActions"] = HelpableActionMap(self, "InfobarMenuActions",
			{
				"mainMenu": (self.mainMenu, _("Enter main menu...")),
			})
		self.session.infobar = None
		self._hdsMeniuPregatit = None
		self._hdsMeniuLucrare = None
		self._hdsMeniuParinte = None
		self._hdsMeniuCerut = False
		self._hdsMeniuCadru = None
		self._hdsMeniuEsec = False
		self._hdsMeniuOprit = False
		self._hdsMeniuCeas = eTimer()
		self._hdsMeniuCeas.callback.append(self._hdsMeniuConstruieste)
		self.onLayoutFinish.append(self._hdsMeniuPorneste)
		self.onClose.append(self._hdsMeniuInchide)

	@staticmethod
	def _hdsMeniuNod():
		menu = mdom.getroot()
		if menu.tag == "menuxml":
			gasit = menu.find(".//menu[@key='mainmenu']")
			if gasit is None:
				gasit = menu.find("./menu")
			menu = gasit if gasit is not None else menu[0]
		return menu

	def _hdsMeniuSemn(self):
		from Components import HdsMeniuOrdine
		from Components.HdsPluginPolicy import extensionConfig
		from Screens.Menu import menuupdater
		from Tools import HdsCautareTema
		c = HdsMeniuOrdine.setari()
		extensii = extensionConfig()
		return (id(mdom.getroot()), HdsCautareTema._generatie,
			config.usage.setup_level.index, config.skin.layout_meniu.value, config.osd.language.value,
			getattr(getattr(config.usage, "hds_pluginuri_meniu_principal", None), "value", True),
			extensii.ascunse.value if extensii is not None else "",
			c.ordine.value if c else "", c.ascunse.value if c else "", HdsMeniuOrdine.sortareAZ(),
			HdsMeniuOrdine._STARE["arata"],
			tuple(SystemInfo.get(k) for k in ("HdsSportPrincipal", "HdsFilmePrincipal", "HdsCautarePrincipal")),
			tuple(id(p) for p in plugins.getPlugins(PluginDescriptor.WHERE_MENU)),
			repr(menuupdater.getUpdatedMenu("mainmenu")) if menuupdater.updatedMenuAvailable("mainmenu") else "")

	def _hdsMeniuPorneste(self):
		if not self._hdsMeniuOprit and not self._hdsMeniuEsec:
			self._hdsMeniuCeas.start(1, True)
			# VDU1412A: meniul cerut cat pregatirea astepta fereastra de dupa tasta (fundal=) o reia imediat.
			lucrare = self._hdsMeniuLucrare
			if self._hdsMeniuCerut and lucrare is not None:
				lucrare["ceas"].start(1, True)

	def _hdsMeniuConstruieste(self):
		if self._hdsMeniuOprit or self._hdsMeniuLucrare is not None:
			return
		from Tools.HdsRaspunsTaste import cedeaza_interfata
		if cedeaza_interfata(self._hdsMeniuCeas, fundal=not self._hdsMeniuCerut):
			return
		import skin
		if skin.altSkinActiv():
			return
		vechi = self._hdsMeniuPregatit
		if vechi is not None and self._hdsMeniuCheie == self._hdsMeniuSemn():
			return
		self._hdsMeniuPregatit = None
		if vechi is not None:
			self.session.deleteDialog(vechi)
		try:
			self._hdsMeniuCheie = self._hdsMeniuSemn()
			meniu = MainMenu(self.session, self._hdsMeniuNod())
			self._hdsMeniuLucrare = skin.pregatesteEcranInEtape(meniu, self.session.desktop, self._hdsMeniuGata, self._hdsMeniuEsuat,
				fundal=lambda: not self._hdsMeniuCerut)
		except Exception as eroare:
			self._hdsMeniuEsuat(None, eroare)

	def _hdsMeniuGata(self, meniu):
		self._hdsMeniuLucrare = None
		if self._hdsMeniuOprit:
			meniu.session.deleteDialog(meniu)
			return
		if self._hdsMeniuCheie != self._hdsMeniuSemn():
			self.session.deleteDialog(meniu)
			self._hdsMeniuPorneste()
			return
		pregatesteRezumat = getattr(self.session, "hdsPregatesteRezumat", None)
		if callable(pregatesteRezumat) and not getattr(meniu, "_hdsRezumatIncercat", False):
			# Nici rezumatul afisajului mic nu se construieste pe tasta.
			# Folosim acelasi contract al sesiunii ca lista permanenta.
			meniu._hdsRezumatIncercat = True
			rezumat = None
			try:
				import skin
				clasa = meniu.createSummary()
				rezumat = clasa(self.session, meniu)
				meniu._hdsRezumat = rezumat
				nume = getattr(meniu, "skinName", ())
				meniu._hdsRezumatSemn = (clasa, tuple(nume) if isinstance(nume, list) else nume,
					getattr(meniu, "skinSummary", None), meniu.__dict__.get("skin_summary"), self.session.summary_desktop)
				sesiune = self.session
				def inchideRezumat():
					actual = getattr(meniu, "_hdsRezumat", None)
					meniu._hdsRezumat = None
					if actual is not None:
						sesiune.deleteDialog(actual)
				meniu.onClose.append(inchideRezumat)
				self._hdsMeniuParinte = meniu
				self._hdsMeniuLucrare = skin.pregatesteEcranInEtape(rezumat, self.session.summary_desktop,
					lambda gata: self._hdsMeniuRezumatGata(meniu), self._hdsMeniuRezumatEsuat,
					fundal=lambda: not self._hdsMeniuCerut)
				return
			except Exception as eroare:
				self._hdsMeniuParinte = None
				meniu._hdsRezumat = None
				meniu.hdsPastreazaRezumat = False
				if rezumat is not None:
					self.session.deleteDialog(rezumat)
				print("[HdsTemaFelii] pregatirea rezumatului: %s" % type(eroare).__name__)
		self._hdsMeniuPregatit = meniu
		cadru = self._hdsMeniuCadru
		if self._hdsMeniuCerut and self.session.current_dialog is cadru and cadru is not None:
			cadru.close(True)

	def _hdsMeniuRezumatGata(self, meniu):
		self._hdsMeniuParinte = None
		meniu.hdsPastreazaRezumat = True
		self._hdsMeniuGata(meniu)

	def _hdsMeniuRezumatEsuat(self, rezumat, eroare):
		meniu = self._hdsMeniuParinte
		self._hdsMeniuParinte = None
		meniu._hdsRezumat = None
		meniu.hdsPastreazaRezumat = False
		self.session.deleteDialog(rezumat)
		print("[HdsTemaFelii] pregatirea rezumatului: %s" % type(eroare).__name__)
		self._hdsMeniuGata(meniu)

	def _hdsMeniuEsuat(self, meniu, eroare):
		print("[HdsTemaFelii] pregatirea meniului: %s" % type(eroare).__name__)
		self._hdsMeniuEsec = True
		self._hdsMeniuLucrare = None
		if meniu is not None:
			try:
				self.session.deleteDialog(meniu)
			except Exception:
				pass
		cadru = self._hdsMeniuCadru
		if self._hdsMeniuCerut and cadru is not None and self.session.current_dialog is cadru:
			cadru.close(True)

	def _hdsMeniuArata(self):
		meniu = self._hdsMeniuPregatit
		self._hdsMeniuCerut = False
		self.session.infobar = self
		# Obiectul si rezumatul raman gata intre deschideri, ca lista canalelor.
		alege = getattr(meniu, "_listaAlege", None)
		if callable(alege) and not getattr(meniu, "_modDale", False):
			alege()
		self.session.execDialog(meniu)
		meniu.isTmp = False
		meniu.callback = self.mainMenuClosed

	def _hdsMeniuDupaCadru(self, continua=False):
		self._hdsMeniuCadru = None
		self._hdsMeniuCerut = False
		if self._hdsMeniuOprit or not continua:
			self.mainMenuClosed()
			return
		if self._hdsMeniuPregatit is not None:
			self._hdsMeniuArata()
		else:
			self.session.openWithCallback(self.mainMenuClosed, MainMenu, self._hdsMeniuNod())

	def _hdsMeniuInchide(self):
		self._hdsMeniuOprit = True
		self._hdsMeniuCeas.stop()
		lucrare = self._hdsMeniuLucrare
		self._hdsMeniuLucrare = None
		parinte = getattr(self, "_hdsMeniuParinte", None)
		self._hdsMeniuParinte = None
		if lucrare is not None:
			ecran = lucrare["anuleaza"]()
			if parinte is not None and getattr(parinte, "_hdsRezumat", None) is ecran:
				parinte._hdsRezumat = None
			self.session.deleteDialog(ecran)
		if parinte is not None:
			self.session.deleteDialog(parinte)
		meniu = self._hdsMeniuPregatit
		self._hdsMeniuPregatit = None
		if meniu is not None:
			self.session.deleteDialog(meniu)

	def _hdsMeniuTerminaPeTasta(self, eticheta="pe tasta"):
		"""VDU1412A 18:25 (Eduard 10.12 13:01 „nici macar primele 2 minute”): MENU apasat inainte ca pregatirea in felii
		sa fie gata nu mai arata cadrul gol _HdsMeniuInPregatire umplut dupa 1,5-2,8 s: pasii ramasi (meniul, apoi
		rezumatul afisajului mic) merg pe loc. True = meniul pregatit e gata de aratat."""
		from time import monotonic
		inceput = monotonic()
		self._hdsMeniuCerut = True
		try:
			for _i in range(4):
				if self._hdsMeniuPregatit is not None and self._hdsMeniuCheie == self._hdsMeniuSemn():
					print("[HdsTemaFelii] meniu %s: cale=termina ms=%.0f" % (eticheta, (monotonic() - inceput) * 1000))
					return True
				if self._hdsMeniuOprit or self._hdsMeniuEsec:
					return False
				lucrare = self._hdsMeniuLucrare
				if lucrare is None and _i == 0:
					# Pregatirea nepornita inca (amanata de fereastra tastei sau dupa o inchidere): porneste acum, ceruta.
					# O tasta inca in coada amana o data pornirea (cedeaza_interfata); a doua oara nu.
					for _j in range(2):
						self._hdsMeniuCeas.stop()
						self._hdsMeniuConstruieste()
						lucrare = self._hdsMeniuLucrare
						if lucrare is not None:
							break
					self._hdsMeniuCeas.stop()
				if lucrare is None:
					return False
				# Si cu False (rezumatul esuat lasa totusi meniul gata) bucla verifica starea din nou.
				lucrare["termina"]()
			return False
		except Exception as eroare:
			print("[HdsTemaFelii] meniu %s: %s" % (eticheta, type(eroare).__name__))
			return False
		finally:
			self._hdsMeniuCerut = False

	def hdsEtapaMeniu(self):
		"""VDU1412A 20:40 (Eduard 20:32, Components/HdsEtapaPornire.py): meniul principal, cu rezumatul afisajului mic
		si indexul temei, se construieste tot inainte ca interfata sa fie aratata. True = meniul pregatit e gata."""
		if self._hdsMeniuOprit or self._hdsMeniuEsec:
			return False
		self._hdsMeniuCeas.stop()
		gata = self._hdsMeniuTerminaPeTasta(eticheta="in etapa pornirii")
		if not gata and not self._hdsMeniuOprit and not self._hdsMeniuEsec and self._hdsMeniuLucrare is None:
			# Rezerva: feliile de dupa interfata.
			self._hdsMeniuCeas.start(1, True)
		return gata

	def _hdsMeniuDirect(self):
		"""Nimic pornit inca (sau cheie veche, esec): meniul se construieste direct, ca pe a35. Pregatirea in felii nu se
		scoate: se reia in fundal dupa inchiderea meniului (mainMenuClosed)."""
		from time import monotonic
		inceput = monotonic()
		self._hdsMeniuCerut = False
		self._hdsMeniuCeas.stop()
		lucrare = self._hdsMeniuLucrare
		if lucrare is not None:
			# Lucrarea pornita (meniul sau rezumatul) se reia de la capat dupa inchidere.
			self._hdsMeniuLucrare = None
			parinte = self._hdsMeniuParinte
			self._hdsMeniuParinte = None
			ecran = lucrare["anuleaza"]()
			if parinte is not None and getattr(parinte, "_hdsRezumat", None) is ecran:
				parinte._hdsRezumat = None
			try:
				self.session.deleteDialog(ecran)
				if parinte is not None:
					self.session.deleteDialog(parinte)
			except Exception:
				pass
		self.session.openWithCallback(self.mainMenuClosed, MainMenu, self._hdsMeniuNod())
		print("[HdsTemaFelii] meniu pe tasta: cale=direct ms=%.0f" % ((monotonic() - inceput) * 1000))

	def mainMenu(self):
		import skin
		if not skin.altSkinActiv() and not self._hdsMeniuEsec:
			self.session.infobar = self
			if self._hdsMeniuPregatit is not None and self._hdsMeniuCheie == self._hdsMeniuSemn():
				self._hdsMeniuArata()
			elif self._hdsMeniuTerminaPeTasta():
				self._hdsMeniuArata()
			else:
				self._hdsMeniuDirect()
			return
		print("loading mainmenu XML...")
		menu = mdom.getroot()
		if menu.tag == "menuxml":
			# test de adevar direct pe un element XML
			# (ElementTree) in loc de "is not None" -- un Element gasit dar fara copii e FALS la
			# "or" (avertisment Python 3.12+, __bool__ pe Element e deprecat), deci lantul "or" putea
			# sari peste un meniu gasit-dar-gol si alege gresit alternativa urmatoare.
			gasit = menu.find(".//menu[@key='mainmenu']")
			if gasit is None:
				gasit = menu.find("./menu")
			if gasit is None:
				gasit = menu[0]
			menu = gasit
		assert menu.tag == "menu", "root element in menu must be 'menu'!"

		self.session.infobar = self
		# so we can access the currently active infobar from screens opened from within the mainmenu
		# at the moment used from the SubserviceSelection

		self.session.openWithCallback(self.mainMenuClosed, MainMenu, menu)

	def mainMenuClosed(self, *val):
		self.session.infobar = None
		self._hdsMeniuPorneste()

class InfoBarSimpleEventView:
	""" Opens the Eventview for now/next """
	def __init__(self):
		self["EPGActions"] = HelpableActionMap(self, "InfobarEPGActions",
			{
				"showEventInfo": (self.openEventView, _("show event details")),
				"showInfobarOrEpgWhenInfobarAlreadyVisible": self.showEventInfoWhenNotVisible,
			})

	def showEventInfoWhenNotVisible(self):
		if self.shown:
			self.openEventView()
		else:
			self.toggleShow()
			return 1

	def openEventView(self):
		epglist = [ ]
		self.epglist = epglist
		service = self.session.nav.getCurrentService()
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		# "service.info()" fara garda ca
		# service nu e None -- crash daca se apasa Info fara niciun serviciu curent redat. Aceeasi
		# garda ca la getNowNext() (linia 736 din acest fisier).
		info = service and service.info()
		ptr = info and info.getEvent(0)
		if ptr:
			epglist.append(ptr)
		ptr = info and info.getEvent(1)
		if ptr:
			epglist.append(ptr)
		if epglist:
			self.session.open(EventViewSimple, epglist[0], ServiceReference(ref), self.eventViewCallback)

	def eventViewCallback(self, setEvent, setService, val): #used for now/next displaying
		epglist = self.epglist
		if len(epglist) > 1:
			tmp = epglist[0]
			epglist[0] = epglist[1]
			epglist[1] = tmp
			setEvent(epglist[0])

class SimpleServicelist:
	def __init__(self, services):
		self.services = services
		self.length = len(services)
		self.current = 0

	def selectService(self, service):
		if not self.length:
			self.current = -1
			return False
		else:
			self.current = 0
			while self.services[self.current].ref != service:
				self.current += 1
				if self.current >= self.length:
					return False
		return True

	def nextService(self):
		if not self.length:
			return
		if self.current+1 < self.length:
			self.current += 1
		else:
			self.current = 0

	def prevService(self):
		if not self.length:
			return
		if self.current-1 > -1:
			self.current -= 1
		else:
			self.current = self.length - 1

	def currentService(self):
		if not self.length or self.current >= self.length:
			return None
		return self.services[self.current]

def hdsPornestePlugin(plugin, session, servicelist=None):
	"""runPlugin din bara si din playerul de filme. Un descriptor se deschide dupa semnatura lui (PluginDescriptor.deschide);
	randurile imaginii din tasta SUB (Screens/AudioSelection.py) sunt functii simple, cu session= si eventual servicelist=."""
	deschide = getattr(plugin, "deschide", None)
	if deschide is not None:
		deschide(session, servicelist)
	elif servicelist is not None:
		plugin(session = session, servicelist = servicelist)
	else:
		plugin(session = session)

class InfoBarEPG:
	""" EPG - Opens an EPG list when the showEPGList action fires """
	def __init__(self):
		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evUpdatedEventInfo: self.__evEventInfoChanged,
			})

		self.is_now_next = False
		self.dlg_stack = [ ]
		self.bouquetSel = None
		self.eventView = None
		self["EPGActions"] = HelpableActionMap(self, "InfobarEPGActions",
			{
				"showEventInfo": (self.openEventView, _("show EPG...")),
				"showEventInfoPlugin": (self.showEventInfoPlugins, _("list of EPG views...")),
				"showInfobarOrEpgWhenInfobarAlreadyVisible": self.showEventInfoWhenNotVisible,
			})

	def showEventInfoWhenNotVisible(self):
		if self.shown:
			self.openEventView()
		else:
			self.toggleShow()
			return 1

	def zapToService(self, service):
		if not service is None:
			# HDSatelit: ghidul deschis de INFO scurt imediat
			# dupa pornire vine cu radacina listei None; comparatia cu None arunca ValueError in SWIG („invalid null
			# reference in method 'eServiceReference___ne__'”), deci rosu („Zap”) oprea enigma2 (bsodFatal). La fel din
			# ghidul deschis de Multi EPG (EventView) si din alegerea buchetului. Proba: teste/test_info_scurt.py.
			root = self.servicelist.getRoot()
			if root is None or root != self.epg_bouquet: #already in correct bouquet?
				self.servicelist.clearPath()
				if self.servicelist.bouquet_root != self.epg_bouquet:
					self.servicelist.enterPath(self.servicelist.bouquet_root)
				self.servicelist.enterPath(self.epg_bouquet)
			self.servicelist.setCurrentSelection(service) #select the service in servicelist
			self.servicelist.zap()

	def getBouquetServices(self, bouquet):
		services = [ ]
		servicelist = eServiceCenter.getInstance().list(bouquet)
		if not servicelist is None:
			while True:
				service = servicelist.getNext()
				if not service.valid(): #check if end of list
					break
				if service.flags & (eServiceReference.isDirectory | eServiceReference.isMarker): #ignore non playable services
					continue
				services.append(ServiceReference(service))
		return services

	def openBouquetEPG(self, bouquet, withCallback=True, services=None):
		# HDSatelit: intoarce True cand s-a deschis ghidul (openMultiServiceEPGSilent trece altfel pe ghidul
		# canalului); services = canalele citite deja, ca o lista mare sa nu se parcurga de doua ori
		if services is None:
			services = self.getBouquetServices(bouquet)
		if services:
			self.epg_bouquet = bouquet
			# ghidul grafic (Screens/HdsGhidGrafic.py, RW2): cu setarea 'Ghidul TV ca grilă' (din fabrica Nu) sau ales
			# din 'Alege tipul de ghid'; acelasi loc pentru EPG, INFO tinut, Multi EPG din detalii si ghidul fara EPG
			grila = getattr(self, "hds_grila_o_data", False) or getattr(getattr(config.usage, "hds_ghid_grafic", None), "value", False)
			self.hds_grila_o_data = False
			if grila:
				return self.hdsDeschideGrila(bouquet, services, withCallback)
			if withCallback:
				self.dlg_stack.append(self.session.openWithCallback(self.closed, EPGSelection, services, self.zapToService, None, self.changeBouquetCB))
			else:
				self.session.open(EPGSelection, services, self.zapToService, None, self.changeBouquetCB)
			return True
		return False

	def hdsDeschideGrila(self, bouquet, services, withCallback=True):
		from Screens.HdsGhidGrafic import HdsGhidGrafic
		buchete = self.servicelist.getBouquetList() or []
		nume = ""
		cheie = bouquet.toCompareString()
		for n, b in buchete:
			if b.toCompareString() == cheie:
				nume = n
				break
		if not nume:
			nume = ServiceReference(bouquet).getServiceName()
		argumente = (HdsGhidGrafic, services, self.zapToService, None, self.changeBouquetCB)
		optiuni = {"buchete": buchete, "alegeBuchet": self.hdsAlegeBuchetGrila, "numeBuchet": nume, "ghidLista": True}

		def inchisa(ret=False, lista=None):
			# MENU > 'Ghidul în listă' inchide grila cu canalele ei; lista se deschide abia acum, dupa inchidere
			if withCallback:
				self.closed(ret)
			if lista:
				self.hdsGhidInLista(lista)
		ecran = self.session.openWithCallback(inchisa, *argumente, **optiuni)
		if withCallback:
			self.dlg_stack.append(ecran)
		return True

	def hdsAlegeBuchetGrila(self, bouquet, epg, nume=""):
		"""tasta albastra din ghidul grafic: alt buchet; comutarea din ghid il foloseste (epg_bouquet)"""
		services = self.getBouquetServices(bouquet)
		if services:
			self.epg_bouquet = bouquet
		# un buchet gol se arata gol ("Buchetul nu are canale."), nu ramane cel vechi fara niciun semn
		epg.setServices(services, nume)

	def hdsGhidInLista(self, services):
		"""MENU > 'Ghidul în listă' din ghidul grafic: acelasi buchet in ghidul obisnuit, deschis dupa inchiderea grilei"""
		if services:
			self.dlg_stack.append(self.session.openWithCallback(self.closed, EPGSelection, services, self.zapToService, None,
				self.changeBouquetCB))

	def hdsGhidGrafic(self):
		"""'Ghid grafic' din 'Alege tipul de ghid': grila buchetului curent, oricare ar fi setarea"""
		self.hds_grila_o_data = True
		try:
			self.hdsGhidBuchetCurent()
		finally:
			self.hds_grila_o_data = False

	def changeBouquetCB(self, direction, epg):
		if self.bouquetSel:
			if direction > 0:
				self.bouquetSel.down()
			else:
				self.bouquetSel.up()
			bouquet = self.bouquetSel.getCurrent()
			services = self.getBouquetServices(bouquet)
			if services:
				self.epg_bouquet = bouquet
				epg.setServices(services)

	def closed(self, ret=False):
		closedScreen = self.dlg_stack.pop()
		# Screen e un dict, iar Session.processDelay cheama doClose (care il goleste) inainte de acest callback: ecranul
		# inchis e fals si egal cu orice alt ecran inchis. Se compara identitatea; altfel referinta ramanea si
		# __evEventInfoChanged scria pe fereastra inchisa (GUISkin.setTitle: 'EventViewEPGSelect' fara 'instance').
		if self.bouquetSel is not None and closedScreen is self.bouquetSel:
			self.bouquetSel = None
		elif self.eventView is not None and closedScreen is self.eventView:
			self.eventView = None
			# is_now_next nu se reseta aici -- ramanea True
			# dupa ce ecranul se inchidea, iar urmatoarea schimbare de eveniment (__evEventInfoChanged)
			# facea "assert self.eventView" pe None -> AssertionError la orice schimbare de emisiune
			# dupa ce ai inchis un ecran now/next.
			self.is_now_next = False
		if ret:
			dlgs=len(self.dlg_stack)
			if dlgs > 0:
				self.dlg_stack[dlgs-1].close(dlgs > 1)

	def openMultiServiceEPG(self, withCallback=True):
		bouquets = self.servicelist.getBouquetList()
		if bouquets is None:
			cnt = 0
		else:
			cnt = len(bouquets)
		if config.usage.multiepg_ask_bouquet.value:
			self.openMultiServiceEPGAskBouquet(bouquets, cnt, withCallback)
		else:
			self.openMultiServiceEPGSilent(bouquets, cnt, withCallback)

	def hdsGhidBuchetCurent(self):
		"""EPG scurt deschide ghidul listei curente fara intrebarea despre buchet."""
		bouquets = self.servicelist.getBouquetList() or []
		self.openMultiServiceEPGSilent(bouquets, len(bouquets), True)

	def openMultiServiceEPGAskBouquet(self, bouquets, cnt, withCallback):
		if cnt > 1: # show bouquet list
			if withCallback:
				self.bouquetSel = self.session.openWithCallback(self.closed, BouquetSelector, bouquets, self.openBouquetEPG, enableWrapAround=True)
				self.dlg_stack.append(self.bouquetSel)
			else:
				self.bouquetSel = self.session.open(BouquetSelector, bouquets, self.openBouquetEPG, enableWrapAround=True)
		elif cnt == 1:
			self.openBouquetEPG(bouquets[0][1], withCallback)

	def openMultiServiceEPGSilent(self, bouquets, cnt, withCallback):
		# bouquets poate fi None (vezi openMultiServiceEPG,
		# cnt=0 dar bouquets ramane None) -- "for bouquet in bouquets" crapa cu TypeError, exact la
		# apasarea Info cand canalul curent n-are EPG (ramura implicita a fluxului).
		bouquets = bouquets or []
		root = self.servicelist.getRoot()
		services = self.getBouquetServices(root) if root is not None else []
		if not services:
			# HDSatelit: dupa pornirea pe ultimul
			# canal lista de canale n-are radacina pana la prima deschidere (hds_startup_suprimat, mai sus), iar
			# root.toCompareString() pe None oprea enigma2 (orice exceptie dintr-o tasta ajunge la bsodFatal:
			# lib/python/python.cpp, main/bsod.cpp). O radacina fara canale („Sateliți”, pusa de lista dupa flash, lista
			# buchetelor dupa FAV, furnizorii) nu deschidea nimic. Acum, in ambele cazuri: buchetul in care e canalul care
			# merge; daca nu e in niciun buchet, ghidul canalului. Proba: teste/test_info_scurt.py.
			root = self.hdsBuchetulCanalului(bouquets)
			if root is None:
				self.openSingleServiceEPG()
				return
			services = None
		rootstr = root.toCompareString()
		current = 0
		for bouquet in bouquets:
			if bouquet[1].toCompareString() == rootstr:
				break
			current += 1
		if current >= cnt:
			current = 0
		if cnt > 1: # create bouquet list for bouq+/-
			# HDSatelit: pozitia buchetului in lista (current), nu numarul primului lui canal
			# (getBouquetNumOffset), care facea ca Buchet+/- din ghid sa porneasca de la alt buchet
			self.bouquetSel = SilentBouquetSelector(bouquets, True, current)
		# HDSatelit: si fara lista de buchete (cnt 0) se deschide ghidul listei; daca tot nu s-a deschis
		# nimic, ghidul canalului: INFO scurt pe un canal fara EPG deschide mereu un ghid
		if not self.openBouquetEPG(root, withCallback, services):
			self.bouquetSel = None
			self.openSingleServiceEPG()

	def hdsBuchetulCanalului(self, bouquets):
		"""buchetul (din lista buchetelor) in care e canalul care merge, sau None"""
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None:
			return None
		refstr = ref.toCompareString()
		for bouquet in bouquets:
			for service in self.getBouquetServices(bouquet[1]):
				if service.ref.toCompareString() == refstr:
					return bouquet[1]
		return None

	def changeServiceCB(self, direction, epg):
		if self.serviceSel:
			if direction > 0:
				self.serviceSel.nextService()
			else:
				self.serviceSel.prevService()
			epg.setService(self.serviceSel.currentService())

	def SingleServiceEPGClosed(self, ret=False):
		self.serviceSel = None

	def openSingleServiceEPG(self):
		ref=self.session.nav.getCurrentlyPlayingServiceReference()
		if ref:
			if self.servicelist.getMutableList() is not None: # bouquet in channellist
				current_path = self.servicelist.getRoot()
				services = self.getBouquetServices(current_path)
				self.serviceSel = SimpleServicelist(services)
				if self.serviceSel.selectService(ref):
					self.session.openWithCallback(self.SingleServiceEPGClosed, EPGSelection, ref, serviceChangeCB = self.changeServiceCB)
				else:
					self.session.openWithCallback(self.SingleServiceEPGClosed, EPGSelection, ref)
			else:
				self.session.open(EPGSelection, ref)

	def showEventInfoPlugins(self):
		list = [(p.name, boundFunction(self.runPlugin, p)) for p in plugins.getPlugins(where = PluginDescriptor.WHERE_EVENTINFO)]
		list.append((_("Ghidul canalului curent"), self.openSingleServiceEPG))
		list.append((_("Ghidul buchetului curent"), self.hdsGhidBuchetCurent))
		list.append((_("Ghid grafic"), self.hdsGhidGrafic))
		self.session.openWithCallback(self.EventInfoPluginChosen, ChoiceBox,
			title=_("Alege tipul de ghid"), list=list, skin_name="EPGExtensionsList")

	def runPlugin(self, plugin):
		# in bara aceasta metoda vine inaintea lui InfoBarPlugins.runPlugin: orice plugin din tasta albastra trece pe aici
		hdsPornestePlugin(plugin, self.session, self.servicelist)

	def EventInfoPluginChosen(self, answer):
		if answer is not None:
			answer[1]()

	def openSimilarList(self, eventid, refstr):
		self.session.open(EPGSelection, refstr, None, eventid)

	def getNowNext(self):
		epglist = [ ]
		service = self.session.nav.getCurrentService()
		info = service and service.info()
		ptr = info and info.getEvent(0)
		if ptr:
			epglist.append(ptr)
		ptr = info and info.getEvent(1)
		if ptr:
			epglist.append(ptr)
		self.epglist = epglist

	def __evEventInfoChanged(self):
		# numai fereastra de informatii deschisa de aici si singura in stiva primeste emisiunea noua (nu ghidul pus singur
		# in stiva, nu o fereastra inchisa)
		if self.is_now_next and len(self.dlg_stack) == 1 and self.eventView is not None and self.dlg_stack[0] is self.eventView:
			self.getNowNext()
			if self.epglist:
				self.eventView.setEvent(self.epglist[0])

	def openEventView(self):
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		self.getNowNext()
		epglist = self.epglist
		if not epglist:
			self.is_now_next = False
			epg = eEPGCache.getInstance()
			ptr = ref and ref.valid() and epg.lookupEventTime(ref, -1)
			if ptr:
				epglist.append(ptr)
				ptr = epg.lookupEventTime(ref, ptr.getBeginTime(), +1)
				if ptr:
					epglist.append(ptr)
		else:
			self.is_now_next = True
		if epglist:
			self.eventView = self.session.openWithCallback(self.closed, EventViewEPGSelect, self.epglist[0], ServiceReference(ref), self.eventViewCallback, self.openSingleServiceEPG, self.openMultiServiceEPG, self.openSimilarList)
			self.dlg_stack.append(self.eventView)
		else:
			print("no epg for the service avail.. so we show multiepg instead of eventinfo")
			self.openMultiServiceEPG(False)

	def eventViewCallback(self, setEvent, setService, val): #used for now/next displaying
		epglist = self.epglist
		if len(epglist) > 1:
			tmp = epglist[0]
			epglist[0]=epglist[1]
			epglist[1]=tmp
			setEvent(epglist[0])

class InfoBarRdsDecoder:
	"""provides RDS and Rass support/display"""
	def __init__(self):
		self.rds_display = self.session.instantiateDialog(RdsInfoDisplay)
		self.rass_interactive = None
		# temele straine (numele standard): sursa RdsDecoder in bara, pentru textul radio (RDS); numai sub alta tema
		from Components.HdsNumeStandard import adauga

		def rds(nav=self.session.nav):
			# importat numai sub tema straina (adauga cheama fabrica numai atunci)
			from Components.Sources.RdsDecoder import RdsDecoder
			return RdsDecoder(nav)
		adauga(self, "RdsDecoder", rds)

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evEnd: self.__serviceStopped,
				iPlayableService.evUpdatedRassSlidePic: self.RassSlidePicChanged
			})

		self["RdsActions"] = ActionMap(["InfobarRdsActions"],
		{
			"startRassInteractive": self.startRassInteractive
		},-1)

		self["RdsActions"].setEnabled(False)

		self.onLayoutFinish.append(self.rds_display.show)
		self.rds_display.onRassInteractivePossibilityChanged.append(self.RassInteractivePossibilityChanged)

	def RassInteractivePossibilityChanged(self, state):
		self["RdsActions"].setEnabled(state)

	def RassSlidePicChanged(self):
		if not self.rass_interactive:
			service = self.session.nav.getCurrentService()
			decoder = service and service.rdsDecoder()
			if decoder:
				decoder.showRassSlidePicture()

	def __serviceStopped(self):
		if self.rass_interactive is not None:
			rass_interactive = self.rass_interactive
			self.rass_interactive = None
			rass_interactive.close()

	def startRassInteractive(self):
		self.rds_display.hide()
		self.rass_interactive = self.session.openWithCallback(self.RassInteractiveClosed, RassInteractive)

	def RassInteractiveClosed(self, *val):
		if self.rass_interactive is not None:
			self.rass_interactive = None
			self.RassSlidePicChanged()
		self.rds_display.show()

class InfoBarSeek:
	"""handles actions like seeking, pause"""

	SEEK_STATE_PLAY = (0, 0, 0, ">")
	SEEK_STATE_PAUSE = (1, 0, 0, "||")
	SEEK_STATE_EOF = (1, 0, 0, "END")

	def __init__(self, actionmap = "InfobarSeekActions"):
		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evSeekableStatusChanged: self.__seekableStatusChanged,
				iPlayableService.evStart: self.__serviceStarted,

				iPlayableService.evEOF: self.__evEOF,
				iPlayableService.evSOF: self.__evSOF,
			})
		self.fast_winding_hint_message_showed = False

		class InfoBarSeekActionMap(HelpableActionMap):
			def __init__(self, screen, *args, **kwargs):
				HelpableActionMap.__init__(self, screen, *args, **kwargs)
				self.screen = screen

			def action(self, contexts, action):
				print("action:", action)
				if action[:5] == "seek:":
					time = int(action[5:])
					self.screen.doSeekRelative(time * 90000)
					return 1
				elif action[:8] == "seekdef:":
					key = int(action[8:])
					time = (-config.seek.selfdefined_13.value, False, config.seek.selfdefined_13.value,
						-config.seek.selfdefined_46.value, False, config.seek.selfdefined_46.value,
						-config.seek.selfdefined_79.value, False, config.seek.selfdefined_79.value)[key-1]
					self.screen.doSeekRelative(time * 90000)
					return 1					
				else:
					return HelpableActionMap.action(self, contexts, action)

		self["SeekActions"] = InfoBarSeekActionMap(self, actionmap,
			{
				"playpauseService": self.playpauseService,
				"pauseService": (self.pauseService, _("pause")),
				"unPauseService": (self.unPauseService, _("continue")),

				"seekFwd": (self.seekFwd, _("skip forward")),
				"seekFwdManual": (self.seekFwdManual, _("skip forward (enter time)")),
				"seekBack": (self.seekBack, _("skip backward")),
				"seekBackManual": (self.seekBackManual, _("skip backward (enter time)"))
			}, prio=-1)
			# give them a little more priority to win over color buttons

		self["SeekActions"].setEnabled(False)

		self.seekstate = self.SEEK_STATE_PLAY
		self.lastseekstate = self.SEEK_STATE_PLAY

		self.onPlayStateChanged = [ ]

		self.lockedBecauseOfSkipping = False

		self.__seekableStatusChanged()
		self.__hdsPregatesteAsteptarea()

	# HDSatelit (SLT0412A, 04.12.2026): ServiceApp (exteplayer3, gstplayer; 4097 cu „inlocuieste servicemp3”, 5001,
	# 5002, deci si MediaPlayer2) trimite evStart inainte sa porneasca playerul si nu trimite niciodata
	# evSeekableStatusChanged. Cu peticul nostru 0007 (fara durata pozitiva nu se deruleaza) isCurrentlySeekable() e 0
	# la evStart, iar __seekableStatusChanged lasa SeekActions dezlegata pentru tot filmul: 1/3/4/6/7/9, << >>, pauza nu
	# faceau nimic si nu ajungeau nici in jurnal. Cand serviciul are interfata de derulare, dar inca nu e derulabil,
	# intrebarea se repeta rar (pasii de mai jos, ~1 minut de la pornire si din nou de la primul evUpdatedInfo, pe care
	# ServiceApp il da la o secunda dupa pornirea reala); prima intrebare de dupa pornire cere si lungimea filmului.
	# Un flux in direct (fara lungime) ramane nederulabil: cifrele raman la schimbarea canalului. Canalele DVB nu
	# intra aici (ele trimit evSeekableStatusChanged).
	HDS_PASI_DERULARE = (500, 1000, 1000, 2000, 2000, 3000, 5000, 5000, 10000, 10000, 20000)

	def __hdsPregatesteAsteptarea(self):
		self.__hdsPas = 0
		self.__hdsCeasDerulare = eTimer()
		self.__hdsCeasDerulare.callback.append(self.__hdsVerificaDerularea)
		self.__hdsUrmaritorDerulare = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evStart: self.__hdsAsteaptaDerularea,
				iPlayableService.evUpdatedInfo: self.__hdsLaPrimaInfo,
			})
		self.__hdsDupaInfo = False
		inchidere = getattr(self, "onClose", None)
		if isinstance(inchidere, list):
			inchidere.append(self.__hdsCeasDerulare.stop)
		self.__hdsAsteaptaDerularea()

	def __hdsDerulareAsteptata(self):
		"""True cand serviciul de acum are interfata de derulare, nu e un canal DVB, iar tastele derularii sunt oprite."""
		if self["SeekActions"].enabled:
			return False
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None or ref.type == 1:
			return False
		service = self.session.nav.getCurrentService()
		return service is not None and service.seek() is not None

	def __hdsAsteaptaDerularea(self):
		"""La pornirea unui serviciu: daca nu e inca derulabil, intreaba din nou dupa HDS_PASI_DERULARE."""
		self.__hdsCeasDerulare.stop()
		self.__hdsPas = 0
		self.__hdsDupaInfo = False
		if self.__hdsDerulareAsteptata():
			self.__hdsCeasDerulare.start(self.HDS_PASI_DERULARE[0], True)

	def __hdsLaPrimaInfo(self):
		"""Primul evUpdatedInfo de dupa evStart (ServiceApp: playerul chiar a pornit) reia pasii de la capat."""
		if self.__hdsDupaInfo:
			return
		self.__hdsDupaInfo = True
		self.__hdsCeasDerulare.stop()
		self.__hdsPas = 0
		if self.__hdsDerulareAsteptata():
			self.__hdsCeasDerulare.start(self.HDS_PASI_DERULARE[0], True)

	def __hdsVerificaDerularea(self):
		"""Numai trecerea nederulabil -> derulabil: fara setSeekState la fiecare pas (nu se cere unpause)."""
		if not self.__hdsDerulareAsteptata():
			return
		if self.isSeekable():
			print("[InfoBarSeek] serviciul a devenit derulabil dupa %d verificari: tastele derularii pornesc" % (self.__hdsPas + 1))
			self.__seekableStatusChanged()
			return
		self.__hdsPas += 1
		if self.__hdsPas < len(self.HDS_PASI_DERULARE):
			self.__hdsCeasDerulare.start(self.HDS_PASI_DERULARE[self.__hdsPas], True)

	def makeStateForward(self, n):
		return (0, n, 0, ">> %dx" % n)

	def makeStateBackward(self, n):
		return (0, -n, 0, "<< %dx" % n)

	def makeStateSlowMotion(self, n):
		return (0, 0, n, "/%d" % n)

	def isStateForward(self, state):
		return state[1] > 1

	def isStateBackward(self, state):
		return state[1] < 0

	def isStateSlowMotion(self, state):
		return state[1] == 0 and state[2] > 1

	def getHigher(self, n, lst):
		for x in lst:
			if x > n:
				return x
		return False

	def getLower(self, n, lst):
		lst = lst[:]
		lst.reverse()
		for x in lst:
			if x < n:
				return x
		return False

	def showAfterSeek(self):
		if isinstance(self, InfoBarShowHide):
			self.doShow()

	def up(self):
		pass

	def down(self):
		pass

	def __filmDinFisier(self):
		"""Un film sau o melodie redata de servicemp3 (tipul 4097): decodorul placii nu are incetinire, iar in pauza >> si
		<< pornesc derularea (salturi intre cadrele cheie, lib/service/servicemp3.cpp)."""
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		return ref is not None and ref.type == 4097

	def __mesajFaraDerulare(self, seek):
		"""Salturile cu cifrele merg, derularea nu: un flux de pe internet (fiecare salt asteapta reteaua) sau o
		inregistrare fara imagine inca."""
		if self.fast_winding_hint_message_showed or not (seek.isCurrentlySeekable() & 1):
			return False
		if self.__filmDinFisier():
			text = _("Derularea rapidă nu merge la filmele de pe internet. Poți sări înainte sau înapoi cu tastele 1, 3, 4, 6, 7 și 9.")
		else:
			text = _("Derularea rapidă nu merge acum. Poți sări înainte sau înapoi cu tastele 1, 3, 4, 6, 7 și 9.")
		self.session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=10)
		self.fast_winding_hint_message_showed = True
		return True

	def getSeek(self):
		service = self.session.nav.getCurrentService()
		if service is None:
			return None

		seek = service.seek()

		if seek is None or not seek.isCurrentlySeekable():
			return None

		return seek

	def isSeekable(self):
		if self.getSeek() is None:
			return False
		return True

	def __seekableStatusChanged(self):
#		print "seekable status changed!"
		derulabil = self.isSeekable()
		if bool(self["SeekActions"].enabled) != bool(derulabil):
			print("[InfoBarSeek] context=%s activ=%s" % (self["SeekActions"].contexts, bool(derulabil)))
		if not derulabil:
			self["SeekActions"].setEnabled(False)
#			print "not seekable, return to play"
			self.setSeekState(self.SEEK_STATE_PLAY)
		else:
			self["SeekActions"].setEnabled(True)
#			print "seekable"

	def __serviceStarted(self):
		self.fast_winding_hint_message_showed = False
		self.seekstate = self.SEEK_STATE_PLAY
		self.__seekableStatusChanged()

	def setSeekState(self, state):
		service = self.session.nav.getCurrentService()

		if service is None:
			return False

		if not self.isSeekable():
			if state not in (self.SEEK_STATE_PLAY, self.SEEK_STATE_PAUSE):
				state = self.SEEK_STATE_PLAY

		pauseable = service.pause()

		if pauseable is None:
			print("not pauseable.")
			state = self.SEEK_STATE_PLAY

		anterior = self.seekstate
		self.seekstate = state

		if pauseable is not None:
			if self.seekstate[0]:
				print("resolved to PAUSE")
				pauseable.pause()
			elif self.seekstate[1]:
				print("resolved to FAST FORWARD")
				if pauseable.setFastForward(self.seekstate[1]):
					self.__hdsSaltInLocDeDerulare(anterior)
			elif self.seekstate[2]:
				print("resolved to SLOW MOTION")
				if pauseable.setSlowMotion(self.seekstate[2]):
					self.__hdsSaltInLocDeDerulare(anterior)
			else:
				print("resolved to PLAY")
				pauseable.unpause()

		for c in self.onPlayStateChanged:
			c(self.seekstate)

		self.checkSkipShowHideLock()
		# protectia ecranului (Screens/ScreenSaver.py): pauza o cere, reluarea o opreste
		if hasattr(self, "screenSaverTimerStart"):
			self.screenSaverTimerStart()

		return True

	def __hdsSaltInLocDeDerulare(self, anterior):
		"""HDSatelit (SLT0412A): serviciul a refuzat derularea rapida (ServiceApp: setFastForward si setSlowMotion intorc
		mereu -1, fara alt efect), iar bara ar fi aratat „>> 2x” cu filmul mergand normal: << si >> pareau sa nu faca
		nimic. In afara canalelor DVB (acolo decodorul placii, ca pana acum) starea ramane cea de dinainte (redare sau
		pauza), iar << si >> sar inapoi sau inainte cat tastele 1 si 3. Tinute, cer ca pana acum timpul saltului."""
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None or ref.type == 1:
			return
		directie = -1 if self.seekstate[1] < 0 else 1
		self.seekstate = anterior if anterior in (self.SEEK_STATE_PLAY, self.SEEK_STATE_PAUSE) else self.SEEK_STATE_PLAY
		secunde = config.seek.selfdefined_13.value
		print("[InfoBarSeek] derularea rapida refuzata de serviciu: salt de %+d s in locul ei" % (directie * secunde))
		self.doSeekRelative(directie * secunde * 90000)

	def playpauseService(self):
		if self.seekstate != self.SEEK_STATE_PLAY:
			self.unPauseService()
		else:
			self.pauseService()

	def pauseService(self):
		if self.seekstate == self.SEEK_STATE_PAUSE:
			if config.seek.on_pause.value == "play":
				self.unPauseService()
			elif config.seek.on_pause.value == "step":
				self.doSeekRelative(1)
			elif config.seek.on_pause.value == "last":
				self.setSeekState(self.lastseekstate)
				self.lastseekstate = self.SEEK_STATE_PLAY
		else:
			if self.seekstate != self.SEEK_STATE_EOF:
				self.lastseekstate = self.seekstate
			self.setSeekState(self.SEEK_STATE_PAUSE);

	def unPauseService(self):
		print("unpause")
		if self.seekstate == self.SEEK_STATE_PLAY:
			return 0
		self.setSeekState(self.SEEK_STATE_PLAY)

	def doSeek(self, pts):
		seekable = self.getSeek()
		if seekable is None:
			return
		seekable.seekTo(pts)

	def doSeekRelative(self, pts):
		seekable = self.getSeek()
		if seekable is None:
			print("[InfoBarSeek] salt relativ pts=%s: serviciul nu ofera derulare" % pts)
			return
		prevstate = self.seekstate

		if self.seekstate == self.SEEK_STATE_EOF:
			if prevstate == self.SEEK_STATE_PAUSE:
				self.setSeekState(self.SEEK_STATE_PAUSE)
			else:
				self.setSeekState(self.SEEK_STATE_PLAY)
		rezultat = seekable.seekRelative(pts<0 and -1 or 1, abs(pts))
		print("[InfoBarSeek] salt relativ pts=%s rezultat=%s" % (pts, rezultat))
		if abs(pts) > 100 and config.usage.show_infobar_on_skip.value:
			self.showAfterSeek()

	def seekFwd(self):
		seek = self.getSeek()
		if seek and not (seek.isCurrentlySeekable() & 2):
			if self.__mesajFaraDerulare(seek):
				return
			return 0 # trade as unhandled action
		if self.seekstate == self.SEEK_STATE_PLAY:
			self.setSeekState(self.makeStateForward(int(config.seek.enter_forward.value)))
		elif self.seekstate == self.SEEK_STATE_PAUSE:
			if len(config.seek.speeds_slowmotion.value) and not self.__filmDinFisier():
				self.setSeekState(self.makeStateSlowMotion(config.seek.speeds_slowmotion.value[-1]))
			else:
				self.setSeekState(self.makeStateForward(int(config.seek.enter_forward.value)))
		elif self.seekstate == self.SEEK_STATE_EOF:
			pass
		elif self.isStateForward(self.seekstate):
			speed = self.seekstate[1]
			if self.seekstate[2]:
				speed //= self.seekstate[2]
			speed = self.getHigher(speed, config.seek.speeds_forward.value)
			self.setSeekState(self.makeStateForward(speed) if speed else self.SEEK_STATE_PLAY)
		elif self.isStateBackward(self.seekstate):
			speed = -self.seekstate[1]
			if self.seekstate[2]:
				speed //= self.seekstate[2]
			speed = self.getLower(speed, config.seek.speeds_backward.value)
			if speed:
				self.setSeekState(self.makeStateBackward(speed))
			else:
				self.setSeekState(self.SEEK_STATE_PLAY)
		elif self.isStateSlowMotion(self.seekstate):
			speed = self.getLower(self.seekstate[2], config.seek.speeds_slowmotion.value) or config.seek.speeds_slowmotion.value[0]
			self.setSeekState(self.makeStateSlowMotion(speed))

	def seekBack(self):
		seek = self.getSeek()
		if seek and not (seek.isCurrentlySeekable() & 2):
			if self.__mesajFaraDerulare(seek):
				return
			return 0 # trade as unhandled action
		seekstate = self.seekstate
		if seekstate == self.SEEK_STATE_PLAY:
			self.setSeekState(self.makeStateBackward(int(config.seek.enter_backward.value)))
		elif seekstate == self.SEEK_STATE_EOF:
			self.setSeekState(self.makeStateBackward(int(config.seek.enter_backward.value)))
			self.doSeekRelative(-6)
		elif seekstate == self.SEEK_STATE_PAUSE:
			if self.__filmDinFisier():
				# un film nu are pas cu pas inapoi: << din pauza porneste derularea inapoi
				self.setSeekState(self.makeStateBackward(int(config.seek.enter_backward.value)))
			else:
				self.doSeekRelative(-1)
		elif self.isStateForward(seekstate):
			speed = seekstate[1]
			if seekstate[2]:
				speed //= seekstate[2]
			speed = self.getLower(speed, config.seek.speeds_forward.value)
			if speed:
				self.setSeekState(self.makeStateForward(speed))
			else:
				self.setSeekState(self.SEEK_STATE_PLAY)
		elif self.isStateBackward(seekstate):
			speed = -seekstate[1]
			if seekstate[2]:
				speed //= seekstate[2]
			speed = self.getHigher(speed, config.seek.speeds_backward.value)
			self.setSeekState(self.makeStateBackward(speed) if speed else self.SEEK_STATE_PLAY)
		elif self.isStateSlowMotion(seekstate):
			speed = self.getHigher(seekstate[2], config.seek.speeds_slowmotion.value)
			if speed:
				self.setSeekState(self.makeStateSlowMotion(speed))
			else:
				self.setSeekState(self.SEEK_STATE_PAUSE)

	def seekFwdManual(self):
		self.session.openWithCallback(self.fwdSeekTo, MinuteInput)

	def fwdSeekTo(self, minutes):
		print("Seek", minutes, "minutes forward")
		self.doSeekRelative(minutes * 60 * 90000)

	def seekBackManual(self):
		self.session.openWithCallback(self.rwdSeekTo, MinuteInput)

	def rwdSeekTo(self, minutes):
		print("rwdSeekTo")
		self.doSeekRelative(-minutes * 60 * 90000)

	def checkSkipShowHideLock(self):
		wantlock = self.seekstate != self.SEEK_STATE_PLAY

		# Release our own lock even if the option was switched off meanwhile
		# (web /movies or TV menu during pause/seek); otherwise the bar stays forever.
		if self.lockedBecauseOfSkipping and not wantlock:
			self.unlockShow()
			self.lockedBecauseOfSkipping = False

		if config.usage.show_infobar_on_skip.value:
			if wantlock and not self.lockedBecauseOfSkipping:
				self.lockShow()
				self.lockedBecauseOfSkipping = True

	def calcRemainingTime(self):
		seekable = self.getSeek()
		if seekable is not None:
			len = seekable.getLength()
			try:
				tmp = self.cueGetEndCutPosition()
				if tmp:
					len = [False, tmp]
			except:
				pass
			pos = seekable.getPlayPosition()
			speednom = self.seekstate[1] or 1
			speedden = self.seekstate[2] or 1
			if not len[0] and not pos[0]:
				if len[1] <= pos[1]:
					return 0
				time = (len[1] - pos[1])*speedden//(90*speednom)
				return time
		return False
		
	def __evEOF(self):
		if self.seekstate == self.SEEK_STATE_EOF:
			return

		# if we are seeking forward, we try to end up ~1s before the end, and pause there.
		seekstate = self.seekstate
		if self.seekstate != self.SEEK_STATE_PAUSE:
			self.setSeekState(self.SEEK_STATE_EOF)

		if seekstate not in (self.SEEK_STATE_PLAY, self.SEEK_STATE_PAUSE): # if we are seeking
			seekable = self.getSeek()
			if seekable is not None:
				seekable.seekTo(-1)
		if seekstate == self.SEEK_STATE_PLAY: # regular EOF
			self.doEofInternal(True)
		else:
			self.doEofInternal(False)

	def doEofInternal(self, playing):
		pass		# Defined in subclasses

	def __evSOF(self):
		self.setSeekState(self.SEEK_STATE_PLAY)
		self.doSeek(0)

from Screens.PVRState import PVRState, TimeshiftState

class InfoBarPVRState:
	def __init__(self, screen=PVRState, force_show = False):
		self.onPlayStateChanged.append(self.__playStateChanged)
		self.pvrStateDialog = self.session.instantiateDialog(screen)
		self.onShow.append(self._mayShow)
		self.onHide.append(self.pvrStateDialog.hide)
		self.force_show = force_show

	def _mayShow(self):
		if self.execing and self.seekstate != self.SEEK_STATE_PLAY:
			self.pvrStateDialog.show()

	def __playStateChanged(self, state):
		playstateString = state[3]
		# ">", "||", ">> 8x" sunt semne; sfarsitul filmului se spune in cuvinte
		self.pvrStateDialog["state"].setText(_("Sfârșit") if playstateString == "END" else playstateString)
		# temele straine: pictograma starii si viteza (PVRState.stareTema, MOH 0.7.5)
		stareTema = getattr(self.pvrStateDialog, "stareTema", None)
		if stareTema is not None:
			stareTema(playstateString)

		# if we return into "PLAY" state, ensure that the dialog gets hidden if there will be no infobar displayed
		if not config.usage.show_infobar_on_skip.value and self.seekstate == self.SEEK_STATE_PLAY and not self.force_show:
			self.pvrStateDialog.hide()
		else:
			self._mayShow()

class InfoBarTimeshiftState(InfoBarPVRState):
	def __init__(self):
		InfoBarPVRState.__init__(self, screen=TimeshiftState, force_show = True)
		self.__hideTimer = eTimer()
		self.__hideTimer.callback.append(self.__hideTimeshiftState)

	def _mayShow(self):
		if self.execing and self.timeshift_enabled:
			self.pvrStateDialog.show()
			if self.seekstate == self.SEEK_STATE_PLAY and not self.shown:
				self.__hideTimer.start(5*1000, True)

	def __hideTimeshiftState(self):
		self.pvrStateDialog.hide()

class InfoBarShowMovies:

	# i don't really like this class.
	# it calls a not further specified "movie list" on up/down/movieList,
	# so this is not more than an action map
	def __init__(self):
		self["MovieListActions"] = HelpableActionMap(self, "InfobarMovieListActions",
			{
				"movieList": (self.showMovies, _("movie list")),
				"up": (self.showMovies, _("movie list")),
				"down": (self.showMovies, _("movie list"))
			})

# InfoBarTimeshift requires InfoBarSeek, instantiated BEFORE!

# Hrmf.
#
# Timeshift works the following way:
#                                         demux0   demux1                    "TimeshiftActions" "TimeshiftActivateActions" "SeekActions"
# - normal playback                       TUNER    unused      PLAY               enable                disable              disable
# - user presses "yellow" button.         FILE     record      PAUSE              enable                disable              enable
# - user presess pause again              FILE     record      PLAY               enable                disable              enable
# - user fast forwards                    FILE     record      FF                 enable                disable              enable
# - end of timeshift buffer reached       TUNER    record      PLAY               enable                enable               disable
# - user backwards                        FILE     record      BACK  # !!         enable                disable              enable
#

# in other words:
# - when a service is playing, pressing the "timeshiftStart" button ("yellow") enables recording ("enables timeshift"),
# freezes the picture (to indicate timeshift), sets timeshiftMode ("activates timeshift")
# now, the service becomes seekable, so "SeekActions" are enabled, "TimeshiftEnableActions" are disabled.
# - the user can now PVR around
# - if it hits the end, the service goes into live mode ("deactivates timeshift", it's of course still "enabled")
# the service looses it's "seekable" state. It can still be paused, but just to activate timeshift right
# after!
# the seek actions will be disabled, but the timeshiftActivateActions will be enabled
# - if the user rewinds, or press pause, timeshift will be activated again

# note that a timeshift can be enabled ("recording") and
# activated (currently time-shifting).

class InfoBarTimeshift:
	def checkTimeshiftRunning(self, returnFunction):
		"""Numele cerut de pluginuri: inainte de zap se intreaba daca oprim timeshiftul; aici raspunsul e mereu da."""
		returnFunction(True)

	def timeshiftEnabled(self):
		"""Numele din alte imagini (OE-Alliance) pentru starea pauzei emisiunii; il cer temele externe (Obsidian FHD 1.8.0)."""
		return bool(getattr(self, "timeshift_enabled", False))

	def __init__(self):
		self["TimeshiftActions"] = HelpableActionMap(self, "InfobarTimeshiftActions",
			{
				"timeshiftStart": (self.startTimeshift, _("start timeshift")),  # the "yellow key"
				"timeshiftStop": (self.stopTimeshift, _("stop timeshift"))      # currently undefined :), probably 'TV'
			}, prio=1)
		self["TimeshiftActivateActions"] = ActionMap(["InfobarTimeshiftActivateActions"],
			{
				"timeshiftActivateEnd": self.activateTimeshiftEnd, # something like "rewind key"
				"timeshiftActivateEndAndPause": self.activateTimeshiftEndAndPause  # something like "pause key"
			}, prio=-1) # priority over record

		self.timeshift_enabled = 0
		self.timeshift_state = 0
		self.ts_rewind_timer = eTimer()
		self.ts_rewind_timer.callback.append(self.rewindService)

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evStart: self.__serviceStarted,
				iPlayableService.evSeekableStatusChanged: self.__seekableStatusChanged
			})

	def getTimeshift(self):
		service = self.session.nav.getCurrentService()
		return service and service.timeshift()

	def hdsLocTimeshiftAles(self, ales=False):
		if ales:
			self.startTimeshift()

	def hdsLocTimeshiftRau(self, loc, motiv, HdsStocare):
		"""Locul pauzei nu e un disc adevarat: ecranul 'Locul inregistrarilor' (Screens/HdsLocInregistrari.py), dupa
		care pauza porneste din nou."""
		try:
			from Screens.HdsLocInregistrari import HdsLocInregistrari
		except ImportError:
			HdsLocInregistrari = None
		if HdsLocInregistrari is None:
			self.session.open(MessageBox, HdsStocare.mesajTimeshift(motiv, loc), MessageBox.TYPE_ERROR)
		else:
			self.session.openWithCallback(self.hdsLocTimeshiftAles, HdsLocInregistrari, loc, motiv, "timeshift")

	def hdsFaraTimeshift(self):
		"""Serviciul nu are pauza sau pornirea ei a esuat. Nucleul spune de ce numai in jurnal
		(lib/service/servicedvb.cpp, timeshift/startTimeshift), deci cauza se cauta aici, in aceeasi ordine
		(Components/HdsStocare.cauzaFaraTimeshift): fara pista video, locul care nu e un disc, sub 1 GB liberi.
		True cand cauza se stie si omul a primit mesajul ei (sau ecranul locului)."""
		try:
			from Components import HdsStocare
			loc = config.usage.timeshift_path.value
			service = self.session.nav.getCurrentService()
			info = service and service.info()
			if info is None:
				return False          # niciun serviciu: mesajul general, nu cel al radioului
			vpid = info.getInfo(iServiceInformation.sVideoPID)
			# aceeasi pista video ca in nucleu (m_have_video_pid: 0 < pid < 0x2000)
			cauza, valoare = HdsStocare.cauzaFaraTimeshift(loc, 0 < vpid < 0x2000)
		except (ImportError, AttributeError, KeyError, TypeError):
			return False
		print("[InfoBarTimeshift] fara pauza: %s %s (%s)" % (cauza or "-", valoare, loc))
		if cauza == HdsStocare.TS_FARA_VIDEO:
			self.session.open(MessageBox, HdsStocare.mesajTimeshiftFaraVideo(), MessageBox.TYPE_INFO)
		elif cauza == HdsStocare.TS_LOC:
			self.hdsLocTimeshiftRau(loc, valoare, HdsStocare)
		elif cauza == HdsStocare.TS_SPATIU:
			self.session.open(MessageBox, HdsStocare.mesajTimeshiftSpatiu(loc, valoare), MessageBox.TYPE_ERROR)
		else:
			return False
		return True

	def startTimeshift(self):
		print("enable timeshift")
		ts = self.getTimeshift()
		if ts is None:
			# HDSatelit: cauza, cand se poate afla (hdsFaraTimeshift); altfel mesajul general
			if self.hdsFaraTimeshift():
				return 0
			# fraza simpla, apoi detaliul tehnic (ca mesajele de ecran negru)
			self.session.open(MessageBox, _("Acest canal nu poate fi pus pe pauză.") + "\n\n" +
				_("Detaliu tehnic: %s") % _("serviciul nu are timeshift"), MessageBox.TYPE_ERROR)
			print("no ts interface")
			return 0
		# HDSatelit: locul implicit al timeshift-ului, /media/hdd/, e in RAM pe Viper 4K V20
		# (tmpfs de 64 KB): numai pe un disc adevarat montat, altfel ecranul „Locul înregistrărilor”
		# (Screens/HdsLocInregistrari.py); dupa alegere timeshift-ul porneste din nou de aici
		if not self.timeshift_enabled:
			try:
				from Components import HdsStocare
				loc = config.usage.timeshift_path.value
				bun, motiv = HdsStocare.verificaDisc(loc)
			except (ImportError, AttributeError, KeyError):
				bun = True
			if not bun:
				self.hdsLocTimeshiftRau(loc, motiv, HdsStocare)
				return 0

		if self.timeshift_enabled:
			print("hu, timeshift already enabled?")
		else:
			if not ts.startTimeshift():
				self.timeshift_enabled = 1
				try:
					# 0.8.0: pe FAT32 pauza se opreste la 4 GB fara niciun eveniment; anuntul si ceasul limitei
					from Components import HdsAnuntStocare
					HdsAnuntStocare.pauzaPornita(self, config.usage.timeshift_path.value)
				except Exception:
					pass

				# we remove the "relative time" for now.
				#self.pvrStateDialog["timeshift"].setRelative(time.time())

				# PAUSE.
				#self.setSeekState(self.SEEK_STATE_PAUSE)
				self.activateTimeshiftEnd(False)

				# enable the "TimeshiftEnableActions", which will override
				# the startTimeshift actions
				self.__seekableStatusChanged()
			else:
				print("timeshift failed")
				if self.hdsFaraTimeshift():
					return 0
				try:
					loc = config.usage.timeshift_path.value
				except (AttributeError, KeyError):
					loc = ""
				self.session.open(MessageBox, _("Pauza nu a pornit. Verifică discul sau stick-ul USB ales pentru timeshift.") +
					"\n\n" + _("Detaliu tehnic: %s") % (_("timeshift nu a pornit în %s") % loc), MessageBox.TYPE_ERROR)

	def stopTimeshift(self):
		if not self.timeshift_enabled:
			return 0
		print("disable timeshift")
		ts = self.getTimeshift()
		if ts is None:
			return 0
		self.session.openWithCallback(self.stopTimeshiftConfirmed, MessageBox, _("Stop Timeshift?"), MessageBox.TYPE_YESNO)

	def stopTimeshiftConfirmed(self, confirmed):
		if not confirmed:
			return

		ts = self.getTimeshift()
		if ts is None:
			return

		ts.stopTimeshift()
		self.timeshift_enabled = 0

		# disable actions
		self.__seekableStatusChanged()

	# activates timeshift, and seeks to (almost) the end
	def activateTimeshiftEnd(self, back = True):
		ts = self.getTimeshift()
		print("activateTimeshiftEnd")

		if ts is None:
			return

		if ts.isTimeshiftActive():
			print("!! activate timeshift called - but shouldn't this be a normal pause?")
			self.pauseService()
		else:
			print("play, ...")
			ts.activateTimeshift() # activate timeshift will automatically pause
			self.setSeekState(self.SEEK_STATE_PAUSE)

		if back:
			self.ts_rewind_timer.start(200, 1)

	def rewindService(self):
		self.setSeekState(self.makeStateBackward(int(config.seek.enter_backward.value)))

	# same as activateTimeshiftEnd, but pauses afterwards.
	def activateTimeshiftEndAndPause(self):
		print("activateTimeshiftEndAndPause")
		#state = self.seekstate
		self.activateTimeshiftEnd(False)

	def __seekableStatusChanged(self):
		enabled = False

#		print "self.isSeekable", self.isSeekable()
#		print "self.timeshift_enabled", self.timeshift_enabled

		# when this service is not seekable, but timeshift
		# is enabled, this means we can activate
		# the timeshift
		if not self.isSeekable() and self.timeshift_enabled:
			enabled = True

#		print "timeshift activate:", enabled
		self["TimeshiftActivateActions"].setEnabled(enabled)

	def __serviceStarted(self):
		self.timeshift_enabled = False
		self.__seekableStatusChanged()

from Screens.PiPSetup import PiPSetup

class InfoBarExtensions:
	EXTENSION_SINGLE = 0
	EXTENSION_LIST = 1

	def __init__(self):
		self.list = []

		self["InstantExtensionsActions"] = HelpableActionMap(self, "InfobarExtensions",
			{
				"extensions": (self.showExtensionSelection, _("view extensions...")),
			}, 1) # lower priority
		# 12.11.2026 (cerut pe LinuxSat): primul rand al listei de pe butonul albastru deschide meniul Acces condiționat
		# (modulele, informatiile despre decriptare, Stream Relay, sloturile CI), ca in imaginile OE-Alliance
		self.addExtension((lambda: _("Acces condiționat"), self.hdsAccesConditionat, lambda: True))

	def hdsAccesConditionat(self):
		from Components.HdsTasteRapide import cauta_meniu
		nod = cauta_meniu(mdom.getroot(), "cam_menu")
		if nod is None:
			print("[InfoBarExtensions] meniul cam_menu lipseste din menu.xml")
			return
		self.session.infobar = self
		inchis = getattr(self, "mainMenuClosed", None)
		if inchis is not None:
			self.session.openWithCallback(inchis, MainMenu, nod)
		else:
			self.session.open(MainMenu, nod)

	def addExtension(self, extension, key = None, type = EXTENSION_SINGLE):
		self.list.append((type, extension, key))

	def updateExtension(self, extension, key = None):
		self.extensionsList.append(extension)
		if key is not None:
			if key in self.extensionKeys:
				key = None

		if key is None:
			for x in self.availableKeys:
				if x not in self.extensionKeys:
					key = x
					break

		if key is not None:
			self.extensionKeys[key] = len(self.extensionsList) - 1

	def updateExtensions(self):
		self.extensionsList = []
		self.availableKeys = [ "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "red", "green", "yellow", "blue" ]
		self.extensionKeys = {}
		# randurile alese de om (Butoane colorate si taste rapide > Lista butonului albastru, web /list-blue); fara
		# alegere sursa e self.list neatinsa, deci lista din fabrica e cea de pana acum
		sursa = self.list
		try:
			from Components.HdsTasteRapide import sursa_listei
			sursa = sursa_listei(self, self.list)
		except ImportError:
			pass
		except Exception as e:
			print("[InfoBarExtensions] lista albastra aleasa: %s: %s" % (type(e).__name__, e))
		for x in sursa:
			if x[0] == self.EXTENSION_SINGLE:
				self.updateExtension(x[1], x[2])
			else:
				for y in x[1]():
					self.updateExtension(y[0], y[1])


	def showExtensionSelection(self):
		self.updateExtensions()
		extensionsList = self.extensionsList[:]
		keys = []
		list = []
		for x in self.availableKeys:
			if x in self.extensionKeys:
				entry = self.extensionKeys[x]
				extension = self.extensionsList[entry]
				if extension[2]():
					name = str(extension[0]())
					list.append((extension[0](), extension))
					keys.append(x)
					extensionsList.remove(extension)
				else:
					extensionsList.remove(extension)
		# randurile ramase fara tasta (lista lunga) arata ca si celelalte numai cand sunt disponibile
		list.extend([(x[0](), x) for x in extensionsList if x[2]()])

		keys += [""] * (len(list) - len(keys))
		from Components.config import config
		usage = getattr(config, "usage", None)
		if getattr(getattr(usage, "hds_panou_grafic", None), "value", False) and list:
			from Screens.HdsPanouUnelte import HdsPanouUnelte
			self.session.openWithCallback(self.extensionCallback, HdsPanouUnelte, list)
			return
		if not list:
			# 0.2.6: functiile imaginii sunt in meniu, deci fara extensii puse de om lista
			# e goala: un mesaj in locul unei ferestre fara niciun rand. Extensii sunt, dar nu se pot deschide de aici: unul
			# care cere lista de canale, in playerul de filme
			from Components.HdsExtensiiLucru import pluginuriAlbastru
			if pluginuriAlbastru(plugins):
				text = _("Nu sunt pluginuri care se pot deschide acum.")
			else:
				text = _("Nu ai extensii instalate. Le poți adăuga din meniu, la Extensii.")
			self.session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=8)
			return
		# the list wraps around at both ends with "Navigare circulară în meniurile cu listă" (config.usage.hds_meniu_circular,
		# Nu from the factory) (tamiciav7, LinuxSat 232449 #501189)
		circular = getattr(getattr(usage, "hds_meniu_circular", None), "value", False)
		self.session.openWithCallback(self.extensionCallback, ChoiceBox, title=_("Please choose an extension..."), list = list, keys = keys, skin_name = "ExtensionsList", enableWrapAround = bool(circular))

	def extensionCallback(self, answer=None):
		if answer is not None:
			answer[1][1]()

from Tools.BoundFunction import boundFunction

# depends on InfoBarExtensions

class InfoBarPlugins:
	def __init__(self):
		self.addExtension(extension = self.getPluginList, type = InfoBarExtensions.EXTENSION_LIST)

	def getPluginName(self, name):
		return name

	def getPluginList(self):
		"""Lista tastei albastre: functiile imaginii (randurile puse cu addExtension) si numai pluginurile care se inscriu
		singure in lista extensiilor (WHERE_EXTENSIONSMENU, HdsExtensiiLucru.pluginuriAlbastru), ca in imaginile
		OE-Alliance; tot inventarul, si pluginurile care nu s-au incarcat cu motivul lor, e in Extensii si aplicatii, pe
		VERDE. Dupa nume, fara cele care cer lista de canale acolo unde ea nu exista (playerul de filme); motivul unei
		deschideri cazute sta langa nume."""
		from Components.HdsExtensiiLucru import pluginuriAlbastru
		l = []
		cuLista = isinstance(self, InfoBarChannelSelection)
		for p in pluginuriAlbastru(plugins):
			if cuLista or not p.cereListaCanale():
				motiv = p.motivDeschidere()
				nume = "%s · %s" % (p.name, motiv) if motiv else str(p.name)
				l.append(((boundFunction(self.getPluginName, nume), boundFunction(self.runPlugin, p), lambda: True), None, str(p.name)))
		l.sort(key = lambda e: e[2].lower()) # sort by name
		return l

	def runPlugin(self, plugin):
		if isinstance(self, InfoBarChannelSelection):
			hdsPornestePlugin(plugin, self.session, self.servicelist)
		else:
			hdsPornestePlugin(plugin, self.session)

	def hdsMotivPlugin(self, e):
		self.session.open(MessageBox, plugins.textMotiv(e), MessageBox.TYPE_INFO)

from Components.Task import job_manager
class InfoBarJobman:
	def __init__(self):
		self.addExtension(extension = self.getJobList, type = InfoBarExtensions.EXTENSION_LIST)

	def getJobList(self):
		return [((boundFunction(self.getJobName, job), boundFunction(self.showJobView, job), lambda: True), None) for job in job_manager.getPendingJobs()]

	def getJobName(self, job):
		return "%s: %s (%d%%)" % (job.getStatustext(), job.name, int(100*job.progress/float(job.end)))

	def showJobView(self, job):
		from Screens.TaskView import JobView
		job_manager.in_background = False
		self.session.openWithCallback(self.JobViewCB, JobView, job)
	
	def JobViewCB(self, in_background):
		job_manager.in_background = in_background

# depends on InfoBarExtensions
class InfoBarPiP:
	# numele cerut de pluginuri: zap-ul in fereastra PiP
	def togglePipzap(self):
		if self.session.pipshown and hasattr(self.servicelist, "togglePipzap"):
			self.servicelist.togglePipzap()

	def __init__(self):
		try:
			self.session.pipshown
		except:
			self.session.pipshown = False
		if SystemInfo.get("NumVideoDecoders", 1) > 1:
			if (self.allowPiP):
				self.addExtension((self.getShowHideName, self.showPiP, lambda: True), "blue")
				self.addExtension((self.getMoveName, self.movePiP, self.pipShown), "green")
				self.addExtension((self.getSwapName, self.swapPiP, self.pipShown), "yellow")
			else:
				self.addExtension((self.getShowHideName, self.showPiP, self.pipShown), "blue")
				self.addExtension((self.getMoveName, self.movePiP, self.pipShown), "green")

	def pipShown(self):
		return self.session.pipshown

	def pipHandles0Action(self):
		return self.pipShown() and config.usage.pip_zero_button.value != "standard"

	def getShowHideName(self):
		if self.session.pipshown:
			return _("Disable Picture in Picture")
		else:
			return _("Activate Picture in Picture")

	def getSwapName(self):
		return _("Swap Services")

	def getMoveName(self):
		return _("Move Picture in Picture")

	def showPiP(self):
		if self.session.pipshown:
			del self.session.pip
			self.session.pipshown = False
		else:
			self.session.pip = self.session.instantiateDialog(PictureInPicture)
			self.session.pip.show()
			newservice = self.session.nav.getCurrentlyPlayingServiceReference()
			if self.session.pip.playService(newservice):
				self.session.pipshown = True
				self.session.pip.servicePath = self.servicelist.getCurrentServicePath()
			else:
				self.session.pipshown = False
				del self.session.pip
			self.session.nav.playService(newservice)

	def swapPiP(self):
		swapservice = self.session.nav.getCurrentlyPlayingServiceReference()
		if self.session.pip.servicePath:
			servicepath = self.servicelist.getCurrentServicePath()
			pipref=self.session.pip.getCurrentService()
			# HDSatelit 0.7.5: 0 schimba din fabrica imaginile (pip_zero_button "swap"); fara istoric pe ecranul mare
			# (inainte de primul zap) sau fara serviciu in PiP nu e nimic de schimbat, deci nicio cadere
			if not servicepath or pipref is None:
				return
			ref=servicepath[len(servicepath)-1]
			self.session.pip.playService(swapservice)
			self.servicelist.setCurrentServicePath(self.session.pip.servicePath)
			if pipref.toString() != ref.toString(): # is a subservice ?
				self.session.nav.stopService() # stop portal
				self.session.nav.playService(pipref) # start subservice
			self.session.pip.servicePath=servicepath

	def movePiP(self):
		self.session.open(PiPSetup, pip = self.session.pip)

	def pipDoHandle0Action(self):
		use = config.usage.pip_zero_button.value
		if "swap" == use:
			self.swapPiP()
		elif "swapstop" == use:
			self.swapPiP()
			self.showPiP()
		elif "stop" == use:
			self.showPiP()

from RecordTimer import parseEvent, RecordTimerEntry

class InfoBarInstantRecord:
	"""Instant Record - handles the instantRecord action in order to
	start/stop instant records"""
	def __init__(self):
		self["InstantRecordActions"] = HelpableActionMap(self, "InfobarInstantRecord",
			{
				"instantRecord": (self.instantRecord, _("Instant Record...")),
			})
		self.recording = []

	def stopCurrentRecording(self, entry = -1):
		if entry is not None and entry != -1:
			self.session.nav.RecordTimer.removeEntry(self.recording[entry])
			self.recording.remove(self.recording[entry])

	def startInstantRecording(self, limitEvent = False):
		serviceref = self.session.nav.getCurrentlyPlayingServiceReference()

		# try to get event info
		event = None
		try:
			service = self.session.nav.getCurrentService()
			epg = eEPGCache.getInstance()
			event = epg.lookupEventTime(serviceref, -1, 0)
			if event is None:
				info = service.info()
				ev = info.getEvent(0)
				event = ev
		except:
			pass

		begin = int(time())
		end = begin + 3600	# dummy
		name = "instant record"
		description = ""
		eventid = None

		if event is not None:
			curEvent = parseEvent(event)
			name = curEvent[2]
			description = curEvent[3]
			eventid = curEvent[4]
			if limitEvent:
				end = curEvent[1]
		else:
			if limitEvent:
				self.session.open(MessageBox, _("No event info found, recording indefinitely."), MessageBox.TYPE_INFO)

		if isinstance(serviceref, eServiceReference):
			serviceref = ServiceReference(serviceref)

		recording = RecordTimerEntry(serviceref, begin, end, name, description, eventid, dirname = preferredInstantRecordPath())
		recording.dontSave = True
		# HDSatelit: inregistrarea pornita de mana se decripteaza mereu pe loc (Components/HdsDecodare.py)
		recording.hdsDecodareMaiTarziu = False

		if event is None or limitEvent == False:
			recording.autoincrease = True
			recording.setAutoincreaseEnd()

		simulTimerList = self.session.nav.RecordTimer.record(recording)

		if simulTimerList is None:	# no conflict
			self.recording.append(recording)
		else:
			if len(simulTimerList) > 1: # with other recording
				name = simulTimerList[1].name
				# ziua cu numele in limba meniului si cifre (strftime('%c') dadea numele zilei si al lunii in engleza)
				from Components.config import _dataText
				name_date = ' '.join((name, _dataText('%a %d.%m.%Y %H:%M', localtime(simulTimerList[1].begin))))
				print("[TIMER] conflicts with", name_date)
				recording.autoincrease = True	# start with max available length, then increment
				if recording.setAutoincreaseEnd():
					self.session.nav.RecordTimer.record(recording)
					self.recording.append(recording)
					self.session.open(MessageBox, _("Record time limited due to conflicting timer %s") % name_date, MessageBox.TYPE_INFO)
				else:
					self.session.open(MessageBox, _("Couldn't record due to conflicting timer %s") % name, MessageBox.TYPE_INFO)
			else:
				# HDSatelit 0.3.0: fara referinta bruta in fraza; la DVB-T2 / DAB+ din satelit limita spusa pe intelesul
				# oricui (Components/HdsInregistrariProgramate.mesajNeinregistrabil)
				from Components import HdsInregistrariProgramate as HIP
				self.session.open(MessageBox, HIP.mesajNeinregistrabil(serviceref, _), MessageBox.TYPE_INFO)
			recording.autoincrease = False

	def isInstantRecordRunning(self):
		print("self.recording:", self.recording)
		if self.recording:
			for x in self.recording:
				if x.isRunning():
					return True
		return False

	def recordQuestionCallback(self, answer):
		print("pre:\n", self.recording)

		if answer is None or answer[1] == "no":
			return
		list = []
		recording = self.recording[:]
		for x in recording:
			if not x in self.session.nav.RecordTimer.timer_list:
				self.recording.remove(x)
			elif x.dontSave and x.isRunning():
				list.append((x, False))

		if answer[1] == "changeduration":
			if len(self.recording) == 1:
				self.changeDuration(0)
			else:
				self.session.openWithCallback(self.changeDuration, TimerSelection, list)
		elif answer[1] == "changeendtime":
			if len(self.recording) == 1:
				self.setEndtime(0)
			else:
				self.session.openWithCallback(self.setEndtime, TimerSelection, list)
		elif answer[1] == "stop":
			if len(self.recording) == 1:
				self.stopCurrentRecording(0)
			else:
				self.session.openWithCallback(self.stopCurrentRecording, TimerSelection, list)
		elif answer[1] in ( "indefinitely" , "manualduration", "manualendtime", "event"):
			self.startInstantRecording(limitEvent = answer[1] in ("event", "manualendtime") or False)
			if answer[1] == "manualduration":
				self.changeDuration(len(self.recording)-1)
			elif answer[1] == "manualendtime":
				self.setEndtime(len(self.recording)-1)
		print("after:\n", self.recording)

	def setEndtime(self, entry):
		if entry is not None and entry >= 0:
			self.selectedEntry = entry
			self.endtime=ConfigClock(default = self.recording[self.selectedEntry].end)
			dlg = self.session.openWithCallback(self.TimeDateInputClosed, TimeDateInput, self.endtime)
			dlg.setTitle(_("Please change recording endtime"))

	def TimeDateInputClosed(self, ret):
		if len(ret) > 1:
			if ret[0]:
				localendtime = localtime(ret[1])
				print("stopping recording at", strftime("%c", localendtime))
				if self.recording[self.selectedEntry].end != ret[1]:
					self.recording[self.selectedEntry].autoincrease = False
				self.recording[self.selectedEntry].end = ret[1]
				self.session.nav.RecordTimer.timeChanged(self.recording[self.selectedEntry])

	def changeDuration(self, entry):
		if entry is not None and entry >= 0:
			self.selectedEntry = entry
			self.session.openWithCallback(self.inputCallback, InputBox, title=_("How many minutes do you want to record?"), text="5", maxSize=False, type=Input.NUMBER)

	def inputCallback(self, value):
		if value is not None:
			print("stopping recording after", int(value), "minutes.")
			entry = self.recording[self.selectedEntry]
			if int(value) != 0:
				entry.autoincrease = False
			entry.end = int(time()) + 60 * int(value)
			self.session.nav.RecordTimer.timeChanged(entry)

	def hdsLocAles(self, ales=False):
		if ales:
			self.instantRecord()

	def instantRecord(self):
		# HDSatelit 0.3.0: un program DVB-T2 / post DAB+ din satelit (releul local) nu se poate inca inregistra: limita
		# spusa pe loc, inainte de alegerea discului si de intrebarea „Start recording?”; cu o inregistrare pornita
		# alegerile raman (oprirea ei), iar „add recording” ajunge la acelasi mesaj (startInstantRecording)
		if not self.isInstantRecordRunning():
			from Components import HdsInregistrariProgramate as HIP
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			if HIP.felNeinregistrabil(ref):
				self.session.open(MessageBox, HIP.mesajNeinregistrabil(ref, _), MessageBox.TYPE_INFO)
				return
		dir = preferredInstantRecordPath()
		if not dir or not fileExists(dir, 'w'):
			dir = defaultMoviePath()
		# HDSatelit: numai pe un disc adevarat montat (Components/HdsStocare.verificaDisc: dosarul exista, nu e in RAM,
		# nu e memoria interna); altfel ecranul „Locul înregistrărilor” (Screens/HdsLocInregistrari.py), cu discurile
		# conectate si „Folosește <disc> pentru înregistrări”; dupa alegere inregistrarea porneste din nou de aici.
		# verificaDisc da „lipsa” cand dosarul nu exista, deci acopera si verificarea veche cu stat().
		try:
			from Components import HdsStocare
			bun, motiv = HdsStocare.verificaDisc(dir)
		except ImportError:
			bun, motiv = True, ""
		if not bun:
			try:
				from Screens.HdsLocInregistrari import HdsLocInregistrari
			except ImportError:
				# ecranul nu e instalat: mesajul limpede, fara alegerea discului
				self.session.open(MessageBox, HdsStocare.mesajInregistrare(motiv, dir), MessageBox.TYPE_ERROR)
				return
			self.session.openWithCallback(self.hdsLocAles, HdsLocInregistrari, dir, motiv, "inregistrare")
			return

		if self.isInstantRecordRunning():
			dlg = self.session.openWithCallback(self.recordQuestionCallback, ChoiceBox, \
				title=_("A recording is currently running.\nWhat do you want to do?"), \
				list=((_("stop recording"), "stop"), \
				(_("add recording (stop after current event)"), "event"), \
				(_("add recording (indefinitely)"), "indefinitely"), \
				(_("add recording (enter recording duration)"), "manualduration"), \
				(_("add recording (enter recording endtime)"), "manualendtime"), \
				(_("change recording (duration)"), "changeduration"), \
				(_("change recording (endtime)"), "changeendtime"), \
				(_("do nothing"), "no")))
			dlg.setTitle(_("Record"))
		else:
			dlg = self.session.openWithCallback(self.recordQuestionCallback, ChoiceBox, \
				title=_("Start recording?"), \
				list=((_("add recording (stop after current event)"), "event"), \
				(_("add recording (indefinitely)"), "indefinitely"), \
				(_("add recording (enter recording duration)"), "manualduration"), \
				(_("add recording (enter recording endtime)"), "manualendtime"), \
				(_("don't record"), "no")))
			dlg.setTitle(_("Record"))

from Tools.ISO639 import LanguageCodes

class InfoBarAudioSelection:
	# HDSatelit: tasta AUDIO scurta deschide ecranul de sunet, tinuta ~1 s comuta
	# AC3 downmix si arata un mesaj, ca in enigma2-ul mai nou (data/keymap.xml,
	# flags "b" si "l"). Nucleul nostru din 2011 trimite si eliberarea de dupa apasarea
	# lunga (enigma2-ul mai nou o schimba in flagStop), deci ca la tasta POWER (mytest.py, PowerKey): apasarea sterge semnul,
	# apasarea lunga il pune, eliberarea deschide ecranul numai fara semn.
	def __init__(self):
		self["AudioSelectionAction"] = HelpableActionMap(self, "InfobarAudioSelectionActions",
			{
				"audioSelection": (self.audioSelection, _("Audio Options...")),
				"audioSelectionPressed": self.audioSelectionPressed,
				"audioSelectionReleased": (self.audioSelectionReleased, _("Audio Options...")),
				"audioSelectionLong": (self.audioDownmixToggle, _("Toggle AC3 downmix")),
			})
		self.audioLongPressed = False

	def audioSelection(self):
		from Screens.AudioSelection import AudioSelection
		self.session.openWithCallback(self.audioSelected, AudioSelection, infobar=self)

	def audioSelected(self, ret=None):
		print("[infobar::audioSelected]", ret)

	def audioSelectionPressed(self):
		self.audioLongPressed = False

	def audioSelectionReleased(self):
		if self.audioLongPressed:
			self.audioLongPressed = False
		else:
			self.audioSelection()

	def audioDownmixToggle(self):
		self.audioLongPressed = True
		from Components.AVSwitch import toggleAC3Downmix
		downmix = toggleAC3Downmix()
		if downmix is None:
			return self.audioSelection()
		print("[InfoBarAudioSelection] AC3 downmix is now %s" % (downmix and "on" or "off"))
		if downmix:
			text = _("AC3 downmix on: AC3 sound goes out as stereo.")
		else:
			text = _("AC3 downmix off: AC3 sound goes unchanged to the TV.")
		Notifications.AddPopup(text=text, type=MessageBox.TYPE_INFO, timeout=5, id="AC3DownmixToggle")

# Lista subtitrarilor si gestul tastei SUBT sunt comune barei si playerelor.
class InfoBarSubtitleSelection:
	def __init__(self, prio=0):
		self.hdsSubtitleLung = False
		self.hdsSubtitleApasata = False
		self["SubtitleSelectionAction"] = HelpableActionMap(self, "InfobarSubtitleSelectionActions",
			{
				"subtitlesPressed": self.hdsSubtitleApasat,
				"subtitlesLong": (self.hdsSubtitleTinut, _("Lista subtitrărilor")),
				"subtitles": (self.hdsSubtitleEliberat, _("Pornește sau oprește ultima subtitrare")),
				"subtitleSelection": (self.subtitleSelection, _("Subtitle Options...")),
			}, prio=prio)

	def subtitleSelection(self):
		from Screens.AudioSelection import SubtitleSelection
		self.session.openWithCallback(self.subtitleSelected, SubtitleSelection, infobar=self)

	def subtitleSelected(self, ret=None):
		print("[infobar::subtitleSelected]", ret)

class InfoBarSubserviceSelection:
	def __init__(self):
		self["SubserviceSelectionAction"] = HelpableActionMap(self, "InfobarSubserviceSelectionActions",
			{
				# VERDE deschide subcanalele sau actiunea aleasa in editorul tastelor.
				"subserviceSelection": (self.subserviceSelection, _("Subcanalele sau acțiunea aleasă pentru VERDE")),
			})

		self["SubserviceQuickzapAction"] = HelpableActionMap(self, "InfobarSubserviceQuickzapActions",
			{
				"nextSubservice": (self.nextSubservice, _("Switch to next subservice")),
				"prevSubservice": (self.prevSubservice, _("Switch to previous subservice"))
			}, -1)
		self["SubserviceQuickzapAction"].setEnabled(False)

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evUpdatedEventInfo: self.checkSubservicesAvail
			})

		self.bsel = None

	def checkSubservicesAvail(self):
		# Evenimentele aceluiasi serviciu pot veni in rafala din rezolvarea unui zap.
		# Citirea nativa ramane pe UI, o data dupa rafala, pentru serviciul de atunci.
		if getattr(self, '_subserviceOprit', False) or getattr(self, '_subserviceAsteapta', False):
			return
		if not hasattr(self, '_subserviceTimer'):
			self._subserviceTimer = eTimer()
			self._subserviceTimer.callback.append(self._verificaSubservices)
			inchideri = getattr(self, 'onClose', None)
			if isinstance(inchideri, list):
				inchideri.append(self._opresteSubservices)
		self._subserviceAsteapta = True
		self._subserviceTimer.start(50, True)

	def _opresteSubservices(self):
		self._subserviceOprit = True
		self._subserviceTimer.stop()

	def _verificaSubservices(self):
		self._subserviceAsteapta = False
		if getattr(self, '_subserviceOprit', False):
			return
		service = self.session.nav.getCurrentService()
		subservices = service and service.subServices()
		if not subservices or subservices.getNumberOfSubservices() == 0:
			self["SubserviceQuickzapAction"].setEnabled(False)

	def nextSubservice(self):
		self.changeSubservice(+1)

	def prevSubservice(self):
		self.changeSubservice(-1)

	def changeSubservice(self, direction):
		service = self.session.nav.getCurrentService()
		subservices = service and service.subServices()
		n = subservices and subservices.getNumberOfSubservices()
		if n and n > 0:
			selection = -1
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			idx = 0
			while idx < n:
				if subservices.getSubservice(idx).toString() == ref.toString():
					selection = idx
					break
				idx += 1
			if selection != -1:
				selection += direction
				if selection >= n:
					selection=0
				elif selection < 0:
					selection=n-1
				newservice = subservices.getSubservice(selection)
				if newservice.valid():
					del subservices
					del service
					self.session.nav.playService(newservice, False)

	def subserviceSelection(self):
		service = self.session.nav.getCurrentService()
		subservices = service and service.subServices()
		self.bouquets = self.servicelist.getBouquetList()
		n = subservices and subservices.getNumberOfSubservices()
		selection = 0
		if n and n > 0:
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			tlist = []
			idx = 0
			while idx < n:
				i = subservices.getSubservice(idx)
				if i.toString() == ref.toString():
					selection = idx
				tlist.append((i.getName(), i))
				idx += 1

			if self.bouquets and len(self.bouquets):
				keys = ["red", "blue", "",  "0", "1", "2", "3", "4", "5", "6", "7", "8", "9" ] + [""] * n
				if config.usage.multibouquet.value:
					tlist = [(_("Quickzap"), "quickzap", service.subServices()), (_("Add to bouquet"), "CALLFUNC", self.addSubserviceToBouquetCallback), ("--", "")] + tlist
				else:
					tlist = [(_("Quickzap"), "quickzap", service.subServices()), (_("Add to favourites"), "CALLFUNC", self.addSubserviceToBouquetCallback), ("--", "")] + tlist
				selection += 3
			else:
				tlist = [(_("Quickzap"), "quickzap", service.subServices()), ("--", "")] + tlist
				keys = ["red", "",  "0", "1", "2", "3", "4", "5", "6", "7", "8", "9" ] + [""] * n
				selection += 2

			self.session.openWithCallback(self.subserviceSelected, ChoiceBox, title=_("Please select a subservice..."), list = tlist, selection = selection, keys = keys, skin_name = "SubserviceSelection")

	def subserviceSelected(self, service):
		del self.bouquets
		if not service is None:
			if isinstance(service[1], str):
				if service[1] == "quickzap":
					from Screens.SubservicesQuickzap import SubservicesQuickzap
					self.session.open(SubservicesQuickzap, service[2])
			else:
				self["SubserviceQuickzapAction"].setEnabled(True)
				self.session.nav.playService(service[1], False)

	def addSubserviceToBouquetCallback(self, service):
		if len(service) > 1 and isinstance(service[1], eServiceReference):
			self.selectedSubservice = service
			if self.bouquets is None:
				cnt = 0
			else:
				cnt = len(self.bouquets)
			if cnt > 1: # show bouquet list
				self.bsel = self.session.openWithCallback(self.bouquetSelClosed, BouquetSelector, self.bouquets, self.addSubserviceToBouquet)
			elif cnt == 1: # add to only one existing bouquet
				self.addSubserviceToBouquet(self.bouquets[0][1])
				self.session.open(MessageBox, _("Service has been added to the favourites."), MessageBox.TYPE_INFO)

	def bouquetSelClosed(self, confirmed):
		self.bsel = None
		del self.selectedSubservice
		if confirmed:
			self.session.open(MessageBox, _("Service has been added to the selected bouquet."), MessageBox.TYPE_INFO)

	def addSubserviceToBouquet(self, dest):
		self.servicelist.addServiceToBouquet(dest, self.selectedSubservice[1])
		if self.bsel:
			self.bsel.close(True)
		else:
			del self.selectedSubservice

class InfoBarAdditionalInfo:
	def __init__(self):

		self["RecordingPossible"] = Boolean(fixed=harddiskmanager.HDDCount() > 0 and config.misc.rcused.value == 1)
		self["TimeshiftPossible"] = self["RecordingPossible"]
		harddiskmanager.on_partition_list_change.append(self._hdsDiskActionsChanged)
		self.onClose.append(self._hdsDiskActionsClosed)
		self["ShowTimeshiftOnYellow"] = Boolean(fixed=(not config.misc.rcused.value == 0))
		self["ShowAudioOnYellow"] = Boolean(fixed=config.misc.rcused.value == 0)
		self["ShowRecordOnRed"] = Boolean(fixed=config.misc.rcused.value == 1)
		self["ExtensionsAvailable"] = Boolean(fixed=1)

	def _hdsDiskActionsChanged(self, *args):
		self["RecordingPossible"].boolean = harddiskmanager.HDDCount() > 0 and config.misc.rcused.value == 1

	def _hdsDiskActionsClosed(self):
		if self._hdsDiskActionsChanged in harddiskmanager.on_partition_list_change:
			harddiskmanager.on_partition_list_change.remove(self._hdsDiskActionsChanged)

class InfoBarNotifications:
	def __init__(self):
		self.onExecBegin.append(self.checkNotifications)
		Notifications.notificationAdded.append(self.checkNotificationsIfExecing)
		self.onClose.append(self.__removeNotification)

	def __removeNotification(self):
		Notifications.notificationAdded.remove(self.checkNotificationsIfExecing)

	def checkNotificationsIfExecing(self):
		if self.execing:
			self.checkNotifications()

	def checkNotifications(self):
		notifications = Notifications.notifications
		if not notifications or getattr(self, "_notificationOpening", False):
			return
		self._notificationOpening = True
		try:
			# Keep the entry pending until the session has actually opened its dialog.
			pornire = getattr(self, "hdsPornesteInainteaNotificarii", None)
			if pornire is not None:
				try:
					pornire()
				except Exception as e:
					print("[InfoBar] pornirea inaintea notificarii: %r" % (e,))
			n = notifications[0]
			cb = n[0]
			if "onSessionOpenCallback" in n[3]:
				n[3]["onSessionOpenCallback"]()
				del n[3]["onSessionOpenCallback"]
			try:
				if cb is not None:
					dlg = self.session.openWithCallback(cb, n[1], *n[2], **n[3])
				else:
					dlg = self.session.open(n[1], *n[2], **n[3])
			except RuntimeError as e:
				if getattr(self, "_notificationFailure", None) is not n:
					self._notificationFailure = n
					print("[InfoBar] notification still pending: %s" % e.__class__.__name__)
				return
			if dlg is None:
				return
			self._notificationFailure = None
			if notifications and notifications[0] is n:
				del notifications[0]
			d = (n[4], dlg)
			Notifications.current_notifications.append(d)
			dlg.onClose.append(boundFunction(self.__notificationClosed, d))
		finally:
			self._notificationOpening = False

	def __notificationClosed(self, d):
		Notifications.current_notifications.remove(d)

class InfoBarServiceNotifications:
	def __init__(self):
		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evEnd: self.serviceHasEnded
			})

	def serviceHasEnded(self):
		print("service end!")

		try:
			self.setSeekState(self.SEEK_STATE_PLAY)
		except:
			pass

class InfoBarCueSheetSupport:
	CUT_TYPE_IN = 0
	CUT_TYPE_OUT = 1
	CUT_TYPE_MARK = 2
	CUT_TYPE_LAST = 3

	ENABLE_RESUME_SUPPORT = False

	def __init__(self, actionmap = "InfobarCueSheetActions"):
		self["CueSheetActions"] = HelpableActionMap(self, actionmap,
			{
				"jumpPreviousMark": (self.jumpPreviousMark, _("jump to previous marked position")),
				"jumpNextMark": (self.jumpNextMark, _("jump to next marked position")),
				"toggleMark": (self.toggleMark, _("toggle a cut mark at the current position"))
			}, prio=1)

		self.cut_list = [ ]
		self.is_closing = False
		self.__asteaptaReluarea = False
		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evStart: self.__serviceStarted,
				iPlayableService.evCuesheetChanged: self.__cuesheetChanged,
			})

	def __serviceStarted(self):
		if self.is_closing:
			return
		print("new service started! trying to download cuts!")
		self.downloadCuesheet()
		self.__asteaptaReluarea = False

		if self.ENABLE_RESUME_SUPPORT and not self.__intreabaReluarea():
			# un film din fisier isi citeste semnele pe firul lui (lib/service/servicemp3.cpp): ele vin dupa pornire, cu
			# primul evCuesheetChanged, si intrebarea se pune atunci, o singura data (referinta serviciului nu se stie
			# inca la evStart: Navigation o pune dupa pornire). Ceasul monoton: o corectie a orei (NTP, ora din
			# transponder) intre pornire si citirea semnelor nu pierde intrebarea.
			from time import monotonic
			self.__asteaptaReluarea = monotonic()

	def __cuesheetChanged(self):
		if not self.__asteaptaReluarea or self.is_closing:
			return
		from time import monotonic
		asteptat = monotonic() - self.__asteaptaReluarea
		self.__asteaptaReluarea = False
		self.downloadCuesheet()
		if 0 <= asteptat < 30:
			self.__intreabaReluarea()

	def __textLoc(self, last):
		"""Locul tinut minte ca pe pagina web si pe bara: „30:36” la un film sub o ora, „0:30:36” la unul mai lung."""
		lungime = None
		seek = self.__getSeekable()
		if seek is not None:
			r = seek.getLength()
			if r and not r[0] and r[1] > 0:
				lungime = r[1]
		try:
			from Components.HdsFilmRedare import textTimp
		except ImportError:
			l = last // 90000
			return "%d:%02d:%02d" % (l // 3600, l % 3600 // 60, l % 60)
		return textTimp(last, lungime)

	def __intreabaReluarea(self):
		"""Intrebarea de reluare (sau reluarea directa) dupa ultima pozitie din lista; True daca lista are una. Un film
		pornit din pagina web („Reia” sau „De la început”) aduce raspunsul in hdsPornireFilm = (raspunsul, calea
		filmului), fara intrebare pe televizor; raspunsul se foloseste numai pentru acel film."""
		last = None
		for (pts, what) in self.cut_list:
			if what == self.CUT_TYPE_LAST:
				last = pts
		if last is None:
			return False

		self.resume_point = last
		mod = config.usage.on_movie_start.value
		ales = getattr(self, "hdsPornireFilm", None)
		if ales:
			self.hdsPornireFilm = None
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			if ref is not None and ref.getPath() == ales[1]:
				mod = ales[0]
		if mod == "ask":
			# aceleasi cuvinte ca in lista de filme si pe pagina web („Ai rămas la 1:01:03.”)
			Notifications.AddNotificationWithCallback(self.playLastCB, MessageBox, _("Reiei de unde ai rămas?") + "\n" + (_("Ai rămas la %s.") % self.__textLoc(last)), timeout=10)
		elif mod == "resume":
# TRANSLATORS: The string "Resuming playback" flashes for a moment
# TRANSLATORS: at the start of a movie, when the user has selected
# TRANSLATORS: "Resume from last position" as start behavior.
# TRANSLATORS: The purpose is to notify the user that the movie starts
# TRANSLATORS: in the middle somewhere and not from the beginning.
# TRANSLATORS: (Some translators seem to have interpreted it as a
# TRANSLATORS: question or a choice, but it is a statement.)
			Notifications.AddNotificationWithCallback(self.playLastCB, MessageBox, _("Resuming playback"), timeout=2, type=MessageBox.TYPE_INFO)
		return True

	def playLastCB(self, answer):
		punct = getattr(self, "resume_point", None)
		if answer == True and punct is not None:
			self.doSeek(punct)
		self.hideAfterResume()

	def hideAfterResume(self):
		if isinstance(self, InfoBarShowHide):
			self.hide()

	def __getSeekable(self):
		service = self.session.nav.getCurrentService()
		if service is None:
			return None
		return service.seek()

	def cueGetCurrentPosition(self):
		seek = self.__getSeekable()
		if seek is None:
			return None
		r = seek.getPlayPosition()
		if r[0]:
			return None
		return int(r[1])

	def cueGetEndCutPosition(self):
		ret = False
		isin = True
		for cp in self.cut_list:
			if cp[1] == self.CUT_TYPE_OUT:
				if isin:
					isin = False
					ret = cp[0]
			elif cp[1] == self.CUT_TYPE_IN:
				isin = True
		return ret
		
	def jumpPreviousNextMark(self, cmp, start=False):
		current_pos = self.cueGetCurrentPosition()
		if current_pos is None:
 			return False
		mark = self.getNearestCutPoint(current_pos, cmp=cmp, start=start)
		if mark is not None:
			pts = mark[0]
		else:
			return False

		self.doSeek(pts)
		return True

	def jumpPreviousMark(self):
		# we add 5 seconds, so if the play position is <5s after
		# the mark, the mark before will be used
		self.jumpPreviousNextMark(lambda x: -x-5*90000, start=True)

	def jumpNextMark(self):
		if not self.jumpPreviousNextMark(lambda x: x-90000):
			self.doSeek(-1)

	def getNearestCutPoint(self, pts, cmp=abs, start=False):
		# can be optimized
		beforecut = True
		nearest = None
		bestdiff = -1
		instate = True
		if start:
			bestdiff = cmp(0 - pts)
			if bestdiff >= 0:
				nearest = [0, False]
		for cp in self.cut_list:
			if beforecut and cp[1] in (self.CUT_TYPE_IN, self.CUT_TYPE_OUT):
				beforecut = False
				if cp[1] == self.CUT_TYPE_IN:  # Start is here, disregard previous marks
					diff = cmp(cp[0] - pts)
					if start and diff >= 0:
						nearest = cp
						bestdiff = diff
					else:
						nearest = None
						bestdiff = -1
			if cp[1] == self.CUT_TYPE_IN:
				instate = True
			elif cp[1] == self.CUT_TYPE_OUT:
				instate = False
			elif cp[1] in (self.CUT_TYPE_MARK, self.CUT_TYPE_LAST):
				diff = cmp(cp[0] - pts)
				if instate and diff >= 0 and (nearest is None or bestdiff > diff):
					nearest = cp
					bestdiff = diff
		return nearest

	def toggleMark(self, onlyremove=False, onlyadd=False, tolerance=5*90000, onlyreturn=False):
		current_pos = self.cueGetCurrentPosition()
		if current_pos is None:
			print("not seekable")
			return

		nearest_cutpoint = self.getNearestCutPoint(current_pos)

		if nearest_cutpoint is not None and abs(nearest_cutpoint[0] - current_pos) < tolerance:
			if onlyreturn:
				return nearest_cutpoint
			if not onlyadd:
				self.removeMark(nearest_cutpoint)
		elif not onlyremove and not onlyreturn:
			self.addMark((current_pos, self.CUT_TYPE_MARK))

		if onlyreturn:
			return None

	def addMark(self, point):
		insort(self.cut_list, point)
		self.uploadCuesheet()
		self.showAfterCuesheetOperation()

	def removeMark(self, point):
		self.cut_list.remove(point)
		self.uploadCuesheet()
		self.showAfterCuesheetOperation()

	def showAfterCuesheetOperation(self):
		if isinstance(self, InfoBarShowHide):
			self.doShow()

	def __getCuesheet(self):
		service = self.session.nav.getCurrentService()
		if service is None:
			return None
		return service.cueSheet()

	def uploadCuesheet(self):
		cue = self.__getCuesheet()

		if cue is None:
			print("upload failed, no cuesheet interface")
			return
		cue.setCutList(self.cut_list)

	def downloadCuesheet(self):
		cue = self.__getCuesheet()

		if cue is None:
			print("download failed, no cuesheet interface")
			self.cut_list = [ ]
		else:
			self.cut_list = cue.getCutList()

def _hdsLeagaIptvPe(infobar):
	"""Fereastra de incarcare si semnele canalelor de internet (Components/HdsIptvRedare.py): evenimentele playerului, pe bara canalelor."""
	try:
		from Components import HdsIptvRedare
		leg = HdsIptvRedare.Legatura(infobar)
	except Exception as e:
		print("[InfoBarGenerics] IPTV:", e)
		return None
	# 0.7.5: canalul de internet care mergea si s-a oprit porneste singur din nou (Components/HdsIptvReconectare.py, Da/Nu
	# config.usage.hds_iptv_reconectare); un al doilea urmaritor, ca fereastra de incarcare sa ramana neatinsa
	try:
		from Components import HdsIptvReconectare
		rec = HdsIptvReconectare.Legatura(infobar)
		urm_rec = ServiceEventTracker(screen=infobar, eventmap=
			{
				iPlayableService.evStart: rec.laStart,
				iPlayableService.evVideoSizeChanged: rec.laPornit,
				iPlayableService.evUser + 17: rec.laPornit,
				# ServiceApp (exteplayer3, gstplayer) nu da evUser+17: evUpdatedInfo = a pornit, numai cand reda chiar el (IRC)
				iPlayableService.evUpdatedInfo: rec.laInfo,
				# IPT8: codul spune daca o cadere dinaintea primei imagini se mai incearca (trecator: EOF da, codecul refuzat nu)
				iPlayableService.evEOF: rec.laEsec,
				iPlayableService.evUser + 10: lambda: rec.laEsec(10),
				iPlayableService.evUser + 11: lambda: rec.laEsec(11),
				iPlayableService.evUser + 12: lambda: rec.laEsec(12),
				iPlayableService.evUser + 16: lambda: rec.laEsec(16),
			})
	except Exception as e:
		print("[InfoBarGenerics] IPTV, reconectarea:", e)
		rec = urm_rec = None
	return leg, rec, urm_rec, ServiceEventTracker(screen=infobar, eventmap=
		{
			iPlayableService.evStart: leg.laStart,
			iPlayableService.evEnd: leg.laEnd,
			iPlayableService.evVideoSizeChanged: leg.laPornit,
			iPlayableService.evUser + 17: leg.laPornit,
			iPlayableService.evBuffering: leg.laTampon,
			iPlayableService.evEOF: leg.laEsec,
			iPlayableService.evUser + 10: leg.laEsec,
			iPlayableService.evUser + 11: leg.laEsec,
			iPlayableService.evUser + 12: leg.laEsec,
			iPlayableService.evUser + 16: leg.laEsec,
		})


class InfoBarFilmRefuz:
	"""Un film din fisier (sau un flux redat de servicemp3, tipul 4097) pe care receptorul nu il poate reda. servicemp3
	da motivul in sUser+15 si anunta cu evUser+10, +11, +12 sau +16; textele sunt in Components/HdsFilmRedare.py.
	Imaginea fara drum spre placa, un format fara componenta, un fisier care nu se citeste sau nu porneste: in playerul
	de filme (leavePlayerConfirmed) fereastra cu mesajul, care sta pana la OK sau EXIT, apoi lista de filme, cu
	cursorul pe filmul de dupa cel refuzat; in bara principala (un canal de pe internet din lista de canale) un mesaj
	care pleaca singur dupa MESAJ_CANAL_S, cu frazele despre canal, iar canalul ramane ales. Numai sunetul fara drum: un
	mesaj scurt, filmul merge mai departe. O singura data pe film (pe canal)."""

	MESAJ_CANAL_S = 8
	# DRL0412A: mesajul DRM al unui canal spune si de ce (licenta PlayReady, Components/HdsFilmRedare.TXT_DRM_LICENTA), deci
	# sta cat sa fie citit: MESAJ_SEMNE_PE_S semne pe secunda, intre MESAJ_CANAL_S si MESAJ_LUNG_MAX_S (orice tasta il inchide)
	MESAJ_SEMNE_PE_S = 15
	MESAJ_LUNG_MAX_S = 30

	def __init__(self):
		self.__filmSpus = False
		self.__filmUrmarire = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evStart: self.__filmPornit,
				iPlayableService.evUser + 10: self.__filmFaraDrum,
				iPlayableService.evUser + 11: self.__filmFaraDrum,
				iPlayableService.evUser + 12: self.__filmFaraDrum,
				iPlayableService.evUser + 16: self.__filmFaraDrum,
			})

	def __filmPornit(self):
		self.__filmSpus = False
		Notifications.RemovePopup(id = "HdsFilm")

	def __filmFaraDrum(self):
		# True: un refuz spus (o data pe film); "sunet": numai mesajul scurt ca filmul merge fara sunet, dupa care un refuz
		# venit mai tarziu (fisierul stricat la derulare) se spune totusi, iar filmul se opreste
		if self.__filmSpus is True:
			return
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None or ref.type not in (4097, 5001, 5002):
			return
		service = self.session.nav.getCurrentService()
		info = service and service.info()
		# bara principala: un canal de pe internet din lista de canale, fara lista de filme in spate
		peCanal = getattr(self, "leavePlayerConfirmed", None) is None
		if peCanal:
			try:
				from Components import HdsDvbIRezerva
				if HdsDvbIRezerva.arataRefuzAcces(ref, info):
					self.__filmSpus = True
					return
			except Exception as eroare:
				print("[InfoBarFilmRefuz] mesajul DVB-I: %s" % type(eroare).__name__)
		try:
			from Components import HdsFilmRedare
		except ImportError as eroare:
			# fara modulul textelor (o imagine construita fara el) ramane mesajul simplu, fara Traceback
			print("[InfoBarFilmRefuz] fara Components.HdsFilmRedare: %s" % eroare)
			self.__filmSpus = True
			if peCanal:
				Notifications.AddPopup(text = _("Canalul nu se poate reda pe acest receptor."), type = MessageBox.TYPE_ERROR, timeout = self.MESAJ_CANAL_S, id = "HdsFilm")
				return
			Notifications.AddNotificationWithCallback(self.__dupaRefuz, MessageBox, _("Filmul nu se poate reda pe acest receptor."), MessageBox.TYPE_ERROR)
			return
		verdict = HdsFilmRedare.verdictDinInfo(info, ref.getPath(), canal = peCanal)
		if verdict is None or (self.__filmSpus and not verdict.refuza):
			return
		if peCanal and verdict.refuza and self.__pornireaContinua(verdict.fel):
			# IPT8: canalul inca n-a dat imagine si Components/HdsIptvReconectare il porneste singur din nou (furnizorul inca il
			# porneste, souphttpsrc a renuntat la 15 s): mesajul asteapta; dupa PORNIRE_S, la caderea finala, se spune ca inainte
			print("[InfoBarFilmRefuz] %s inainte de prima imagine: canalul porneste din nou, mesajul asteapta" % verdict.fel)
			return
		if HdsFilmRedare.esteDecodor(verdict) and self.__decodorFaraMesaj(HdsFilmRedare, ref, peCanal, verdict):
			return
		try:
			from Components import HdsSoftwareVideo
			self.__filmSpus = True
			if HdsSoftwareVideo.propose(self.session, ref, info, verdict):
				return
			self.__filmSpus = False
		except Exception as error:
			self.__filmSpus = False
			print("[InfoBarFilmRefuz] software video: %s" % type(error).__name__)
		self.__filmSpus = True if verdict.refuza else "sunet"
		if peCanal and verdict.fel in ("fisier", "eroare") and verdict.tehnic == "stream-error dns":
			verdict.titlu = _("Numele serverului canalului nu se găsește (DNS).")
			verdict.detaliu = ""
		print("[InfoBarFilmRefuz] %s, se opreste: %s (%s)" % (verdict.fel, verdict.refuza, verdict.tehnic))
		if peCanal:
			# pe un canal nu se asteapta OK: mesajul pleaca singur (si la canalul urmator, __filmPornit); cel cu DRM, mai lung
			# (spune si de ce, DRL0412A), sta cat sa fie citit (__secundeMesaj)
			Notifications.RemovePopup(id = "HdsFilm")
			Notifications.AddPopup(text = verdict.text(), type = MessageBox.TYPE_ERROR if verdict.refuza else MessageBox.TYPE_INFO, timeout = self.__secundeMesaj(verdict), id = "HdsFilm")
			return
		if verdict.refuza:
			Notifications.RemovePopup(id = "HdsFilm")
			Notifications.AddNotificationWithCallback(self.__dupaRefuz, MessageBox, verdict.text(), MessageBox.TYPE_ERROR)
		else:
			Notifications.AddPopup(text = verdict.text(), type = MessageBox.TYPE_INFO, timeout = 8, id = "HdsFilm")

	def __secundeMesaj(self, verdict):
		"""Cat sta pe ecran mesajul de pe canal: MESAJ_CANAL_S, iar cel cu DRM (mai lung) dupa lungimea textului."""
		if getattr(verdict, "fel", "") != "drm":
			return self.MESAJ_CANAL_S
		return max(self.MESAJ_CANAL_S, min(self.MESAJ_LUNG_MAX_S, -(-len(verdict.text()) // self.MESAJ_SEMNE_PE_S)))

	def __pornireaContinua(self, fel):
		try:
			from Components import HdsIptvReconectare
		except ImportError:
			return False
		return HdsIptvReconectare.pornireaContinua(16, fel)

	def __decodorFaraMesaj(self, HdsFilmRedare, ref, peCanal, verdict):
		"""Felul "decodor" (lipseste memoria decodorului): niciun defect intern pe ecran. Receptorul isi
		reface singur memoria (Components/HdsMemorieDriver.refacereFilm: repornirea, cu pazele ei, si filmul pornit
		dupa ea), cu o fraza scurta pe ecran; cu maparea deja la loc filmul porneste din nou. -> True cand s-a ocupat de
		tot; False cand ramane verdictul obisnuit (numai "Filmul nu poate porni acum.")."""
		try:
			from Components import HdsMemorieDriver
		except ImportError as eroare:
			print("[InfoBarFilmRefuz] fara Components.HdsMemorieDriver: %s" % eroare)
			return False
		if HdsMemorieDriver.reluareInCurs():
			# dupa repornirea pentru film: filmul se porneste din nou singur, cand demonul are maparea
			self.__filmSpus = True
			print("[InfoBarFilmRefuz] decodor, reluarea de dupa repornire e in curs: niciun mesaj")
			return True
		fapta = HdsMemorieDriver.refacereFilm(self.session, ref.toString(), peCanal, verdict.tehnic)
		print("[InfoBarFilmRefuz] decodor: %s (%s)" % (fapta, verdict.tehnic))
		if fapta == HdsMemorieDriver.FAPTA_REINCEARCA:
			# maparea e la loc: acelasi film din nou, putin mai tarziu (nu din evenimentul serviciului care porneste)
			self.__filmSpus = True
			HdsMemorieDriver.programeaza(1, lambda: self.session.nav.playService(ref))
			return True
		if fapta != HdsMemorieDriver.FAPTA_REPORNESTE:
			return False
		self.__filmSpus = True
		v = HdsFilmRedare.verdictRefacere(verdict.tehnic, canal = peCanal)
		Notifications.RemovePopup(id = "HdsFilm")
		Notifications.AddPopup(text = v.text(), type = MessageBox.TYPE_INFO, timeout = HdsMemorieDriver.FILM_ARATARE_S + 5, id = "HdsFilm")
		return True

	def __dupaRefuz(self, *raspuns):
		# in playerul de filme: inapoi la lista, cu cursorul pe filmul de dupa cel refuzat (un OK in lista nu il mai
		# porneste din nou); in bara principala nimic, canalul ramane ales
		if getattr(self, "is_closing", False):
			return
		# YTP1: ecranul s-a inchis inainte de raspunsul la mesaj (Screen.doClose sterge session si goleste __dict__, dar
		# metodele clasei raman): leavePlayerConfirmed al unui plugin ar cadea pe self.session
		if getattr(self, "session", None) is None:
			print("[InfoBarFilmRefuz] %s s-a inchis inainte de raspuns: nu mai duc la lista de filme" % self.__class__.__name__)
			return
		leave = getattr(self, "leavePlayerConfirmed", None)
		if leave is not None:
			self.hdsListaUrmatorul = True
			leave((True, "movielist"))


# Numele cerut de ecranele pluginurilor: aceleasi evenimente si mesaje de eroare ale playerului imaginii.
# Nu se atinge tratarea acordarii DVB din InfoBarServiceErrorPopupSupport.
InfoBarGstreamerErrorPopupSupport = InfoBarFilmRefuz


class InfoBarSummary(Screen):
	skin = """
	<screen position="0,0" size="132,64">
		<widget source="global.CurrentTime" render="Label" position="62,46" size="82,18" font="Regular;16" >
			<convert type="ClockToText">WithSeconds</convert>
		</widget>
		<widget source="session.RecordState" render="FixedLabel" text=" " position="62,46" size="82,18" zPosition="1" >
			<convert type="ConfigEntryTest">config.usage.blinking_display_clock_during_recording,True,CheckSourceBoolean</convert>
			<convert type="ConditionalShowHide">Blink</convert>
		</widget>
		<widget source="session.CurrentService" render="Label" position="6,4" size="120,42" font="Regular;18" >
			<convert type="ServiceName">Name</convert>
		</widget>
		<widget source="session.Event_Now" render="Progress" position="6,46" size="46,18" borderWidth="1" >
			<convert type="EventTime">Progress</convert>
		</widget>
	</screen>"""

# for picon:  (path="piconlcd" will use LCD picons)
#		<widget source="session.CurrentService" render="Picon" position="6,0" size="120,64" path="piconlcd" >
#			<convert type="ServiceName">Reference</convert>
#		</widget>

class InfoBarSummarySupport:
	def __init__(self):
		pass

	def createSummary(self):
		return InfoBarSummary

class InfoBarMoviePlayerSummary(Screen):
	skin = """
	<screen position="0,0" size="132,64">
		<widget source="global.CurrentTime" render="Label" position="62,46" size="64,18" font="Regular;16" halign="right" >
			<convert type="ClockToText">WithSeconds</convert>
		</widget>
		<widget source="session.RecordState" render="FixedLabel" text=" " position="62,46" size="64,18" zPosition="1" >
			<convert type="ConfigEntryTest">config.usage.blinking_display_clock_during_recording,True,CheckSourceBoolean</convert>
			<convert type="ConditionalShowHide">Blink</convert>
		</widget>
		<widget source="session.CurrentService" render="Label" position="6,4" size="120,42" font="Regular;18" >
			<convert type="ServiceName">Name</convert>
		</widget>
		<widget source="session.CurrentService" render="Progress" position="6,46" size="56,18" borderWidth="1" >
			<convert type="ServicePosition">Position</convert>
		</widget>
	</screen>"""

class InfoBarMoviePlayerSummarySupport:
	def __init__(self):
		pass

	def createSummary(self):
		return InfoBarMoviePlayerSummary

class InfoBarTeletextPlugin:
	def __init__(self):
		self.teletext_plugin = None

		for p in plugins.getPlugins(PluginDescriptor.WHERE_TELETEXT):
			self.teletext_plugin = p

		self["TeletextActions"] = HelpableActionMap(self, "InfobarTeletextActions",
			{
				"startTeletext": (self.startTeletext, _("View teletext..."))
			})

	def startTeletext(self):
		service = self.session.nav.getCurrentService()
		info = service.info() if service is not None else None
		are_ttx = info is not None and info.getInfo(iServiceInformation.sTXTPID) >= 0
		if are_ttx and self.teletext_plugin is not None:
			self.teletext_plugin(session=self.session, service=service)
			return
		# TTX1012A (Eduard 10.12 13:25, Zgemma H8: „nu exista vizualizator de teletext”): fara plugin de teletext
		# instalat, vizualizatorul imaginii (Screens/HdsTeletext.py, ca hdsTeletextSauMesaj din Screens/InfoBar.py);
		# el arata si copiile salvate pe un canal fara teletext. Mesajele de mai jos raman numai cand nici el nu e.
		try:
			from Screens.HdsTeletext import deschide
		except ImportError:
			deschide = None
		if deschide is not None and deschide(self.session):
			return
		from Screens.MessageBox import MessageBox
		if not are_ttx:
			self.session.open(MessageBox, _("This channel does not broadcast teletext."), MessageBox.TYPE_INFO, timeout=5)
		else:
			self.session.open(MessageBox, _("No teletext viewer is installed."), MessageBox.TYPE_INFO, timeout=5)

def _hdsOcr(nume, *argumente):
	# HDSatelit: subtitrarile DVB citite ca text (Components/HdsOcrSubtitrari.py): limba pistei alese
	# (modelul incarcat dinainte), pista oprita, serviciul oprit la standby/iesire. O greseala de aici nu opreste
	# niciodata subtitrarile (fara OCR se arata pozele, ca inainte).
	try:
		from Components import HdsOcrSubtitrari
		return getattr(HdsOcrSubtitrari, nume)(*argumente)
	except Exception as e:
		print("[InfoBarSubtitleSupport] OCR %s: %s" % (nume, e))

def _hdsSubtitrareLipsa(nume, *argumente):
	# HDSatelit: o subtitrare teletext aleasa pe care canalul nu o trimite (pagina declarata in PMT, dar fara
	# antete in flux): un mesaj scurt dupa ~20 s (Components/HdsSubtitrareLipsa.py). O greseala de aici nu atinge
	# subtitrarile.
	try:
		from Components import HdsSubtitrareLipsa
		return getattr(HdsSubtitrareLipsa, nume)(*argumente)
	except Exception as e:
		print("[InfoBarSubtitleSupport] subtitrare lipsa %s: %s" % (nume, e))

class InfoBarSubtitleSupport(object):
	def subtitleSelection(self):
		return InfoBarSubtitleSelection.subtitleSelection(self)

	def subtitleSelected(self, ret=None):
		return InfoBarSubtitleSelection.subtitleSelected(self, ret)

	# HDSatelit: la fiecare canal si la
	# fiecare inregistrare, cand pistele se cunosc (evUpdatedInfo), sunetul si subtitrarea se aleg prin
	# Components/HdsPisteLimbi.py: alegerea de mana tinuta minte pe canal, apoi preferintele (sunet: limba
	# receptorului, engleza, pista canalului; subtitrare: numai in limba receptorului, altfel nimic).
	# Sunetul se alege tot aici, nu in InfoBarAudioSelection: toate ecranele care au InfoBarAudioSelection (InfoBar,
	# MoviePlayer, MediaPlayer, SubservicesQuickzap) o au si pe aceasta, iar un singur urmaritor de evenimente ajunge.
	# Subtitrarea tinuta minte de nucleu dupa PID (getCachedSubtitle) nu mai porneste singura: daca nu exista
	# subtitrare in limba aleasa, nu porneste nimic. Fara modul (inca lipsa din Components/Makefile.am) ramane
	# drumul vechi. Semnele tin minte pentru ce piste s-a ales deja, ca alegerea sa nu se repete la fiecare
	# evUpdatedInfo si sa nu se lupte cu ce porneste omul din meniu.
	def __init__(self):
		object.__init__(self)
		self.subtitle_window = self.session.instantiateDialog(SubtitleDisplay)
		self.__subtitles_enabled = False

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evEnd: self.__serviceStopped,
				iPlayableService.evUpdatedInfo: self.__updatedInfo
			})
		self.cached_subtitle_checked = False
		self.__selected_subtitle = None
		self.__semn_sunet = None
		self.__semn_subtitrare = None
		self.hdsPistePornire = None
		self.hdsVorbire = None
		try:
			from Components.HdsPistePornire import Legatura
			self.hdsPistePornire = Legatura(self)
		except Exception:
			pass
		if not isinstance(self, InfoBarSubtitleSelection) and callable(getattr(self, "subtitleSelection", None)):
			InfoBarSubtitleSelection.__init__(self, prio=-2)

	def hdsSubtitleApasat(self):
		self.hdsSubtitleLung = False
		self.hdsSubtitleApasata = True

	def hdsSubtitleTinut(self):
		if not self.hdsSubtitleApasata or self.hdsSubtitleLung:
			return
		self.hdsSubtitleLung = True
		self.hdsSubtitleApasata = False
		self.hdsSubtitleActiune(True)

	def hdsSubtitleEliberat(self):
		if not self.hdsSubtitleApasata:
			return
		self.hdsSubtitleApasata = False
		self.hdsSubtitleActiune(False)

	def hdsSubtitleActiune(self, lung):
		from Components.HdsTasteRapide import actiune_efectiva
		actiune = actiune_efectiva("subtitle_long" if lung else "subtitle_short")
		if actiune == "subtitle_toggle":
			self.hdsComutaSubtitrarea()
		elif actiune == "subtitle":
			self.subtitleSelection()
		elif actiune not in ("none", "default"):
			from Screens.InfoBar import hdsFaActiuneaLunga
			try:
				hdsFaActiuneaLunga(self, actiune)
			except Exception as eroare:
				print("[InfoBar] actiunea subtitrarii %s: %s" % (actiune, eroare))

	def hdsNoteazaAlegerea(self, pista):
		"""Tasta SUBT e o alegere de mana, ca in meniul Sunet si subtitrari: pista pornita (sau None = oprita) se tine
		minte pe canal (Components/HdsPisteLimbi.noteazaSubtitrare), si dupa zap si dupa repornirea interfetei.
		Inainte (pana la 0.7.4) oprirea cu SUBT tinea numai pana la urmatoarea alegere automata, iar subtitrarea
		in limba receptorului pornea din nou dupa repornirea interfetei (darog69, forum 479 #2242). O greseala de
		aici nu atinge subtitrarea."""
		try:
			from Components import HdsPisteLimbi
			HdsPisteLimbi.noteazaSubtitrare(self.session, tuple(pista) if pista else None)
		except Exception as e:
			print("[InfoBarSubtitleSupport] alegerea tastei SUBT nu s-a tinut minte: %s" % e)

	def hdsComutaSubtitrarea(self):
		"""Ultima pista a acestui serviciu, inclusiv subtitrarile unui film."""
		if self.hdsVorbire and self.hdsVorbire.lucrator:
			self.hdsVorbire.opreste()
			self.hdsNoteazaAlegerea(None)
			Notifications.AddPopup(text=_("Subtitrarea din vorbire oprită"), type=MessageBox.TYPE_INFO,
				timeout=2, id="HdsSubtitleToggle")
			return
		if self.subtitles_enabled:
			self.setSubtitlesEnable(False)
			self.hdsNoteazaAlegerea(None)
			Notifications.AddPopup(text=_("Subtitrare oprită"), type=MessageBox.TYPE_INFO,
				timeout=2, id="HdsSubtitleToggle")
			return
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		cheie = ref.toString() if ref is not None else ""
		ultima = getattr(self, "hdsUltimaSubtitrare", None)
		sub = self.getCurrentServiceSubtitle()
		lista = (sub.getSubtitleList() or []) if sub is not None else []
		pista = None
		if ultima and ultima[0] == cheie:
			pista = next((x for x in lista if tuple(x[:4]) == tuple(ultima[1][:4])), None)
		if pista is None:
			self.subtitleSelection()
			return
		self.setSelectedSubtitle(pista)
		self.setSubtitlesEnable(True)
		self.hdsNoteazaAlegerea(pista)
		if not self.subtitles_enabled:
			return
		nume = _("Pista %d") % (lista.index(pista) + 1)
		try:
			from Components.HdsPisteLimbi import subtitrareDinTuplu, numeLimba
			detalii = subtitrareDinTuplu(pista)
			if detalii:
				nume = {"dvb": _("DVB"), "ttx": _("Teletext"), "fisier": _("Text")}.get(detalii["fel"], nume)
				if detalii.get("pagina"):
					nume += " " + detalii["pagina"]
				limba = ", ".join(numeLimba(c) for c in detalii.get("limbi", [])) or detalii.get("text", "")
				if limba:
					nume += " (%s)" % limba
		except Exception as eroare:
			print("[InfoBarSubtitleSupport] eticheta subtitrarii: %s" % eroare)
		Notifications.AddPopup(text=_("Subtitrare pornită: %s") % nume, type=MessageBox.TYPE_INFO,
			timeout=2, id="HdsSubtitleToggle")

	def __serviceStopped(self):
		if getattr(self, "hdsPistePornire", None):
			self.hdsPistePornire.suspenda()
		self.cached_subtitle_checked = False
		self.__semn_sunet = None
		self.__semn_subtitrare = None
		if self.__subtitles_enabled:
			if self.subtitle_window is not None:
				self.subtitle_window.hide()
			self.__subtitles_enabled = False
			self.__selected_subtitle = None
			if getattr(self, "hdsPistePornire", None):
				self.hdsPistePornire.pistaOprita()
			_hdsSubtitrareLipsa("opreste")

	def __updatedInfo(self):
		if getattr(self, "hdsPistePornire", None):
			self.hdsPistePornire.serviciuActualizat()
		try:
			from Components import HdsPisteLimbi
		except ImportError:
			HdsPisteLimbi = None
		except Exception as e:
			print("[InfoBarSubtitleSupport] Components/HdsPisteLimbi.py nu se poate incarca: %s" % e)
			HdsPisteLimbi = None
		if HdsPisteLimbi is not None:
			try:
				self.__semn_sunet = HdsPisteLimbi.aplicaAudio(self.session, self.__semn_sunet)
			except Exception as e:
				print("[InfoBarSubtitleSupport] sunetul dupa limba nu s-a putut alege: %s" % e)
			try:
				self.__semn_subtitrare = HdsPisteLimbi.aplicaSubtitrare(self, self.__semn_subtitrare)
				self.cached_subtitle_checked = True
				return
			except Exception as e:
				print("[InfoBarSubtitleSupport] subtitrarea dupa limba nu s-a putut alege: %s" % e)
		if not self.cached_subtitle_checked:
			self.cached_subtitle_checked = True
			subtitle = self.getCurrentServiceSubtitle()
			self.setSelectedSubtitle(subtitle and subtitle.getCachedSubtitle())
			if self.__selected_subtitle:
				self.setSubtitlesEnable(True)

	def hdsAlegeDinNou(self):
		"""Sunetul si subtitrarea serviciului care merge, alese din nou ca la pornirea lui (semnele uitate). Pentru bara,
		dupa playerul de filme inchis de un canal pornit peste film (Screens/InfoBar.py, hdsDupaPlayer): evenimentele de
		pornire ale canalului le-a primit playerul, nu bara. Daca lista pistelor nu a sosit inca, alegerea o face
		evUpdatedInfo-ul urmator, ca la orice zap."""
		self.cached_subtitle_checked = False
		self.__semn_sunet = None
		self.__semn_subtitrare = None
		self.__updatedInfo()

	def getCurrentServiceSubtitle(self):
		service = self.session.nav.getCurrentService()
		return service and service.subtitle()

	def setSubtitlesEnable(self, enable=True):
		subtitle = self.getCurrentServiceSubtitle()
		if enable:
			if self.__selected_subtitle:
				if subtitle and not self.__subtitles_enabled:
					subtitle.enableSubtitles(self.subtitle_window.instance, self.selected_subtitle)
					self.subtitle_window.show()
					self.__subtitles_enabled = True
					if getattr(self, "hdsPistePornire", None):
						self.hdsPistePornire.pistaAleasa(self.selected_subtitle)
					ref = self.session.nav.getCurrentlyPlayingServiceReference()
					_hdsSubtitrareLipsa("pazeste", self.selected_subtitle, ref.toString() if ref is not None else "")
		else:
			if self.__selected_subtitle:
				self.hdsTineMinteSubtitrarea(self.__selected_subtitle)
			if subtitle:
				subtitle.disableSubtitles(self.subtitle_window.instance)
			self.__selected_subtitle = False
			self.__subtitles_enabled = False
			self.subtitle_window.hide()
			if getattr(self, "hdsPistePornire", None):
				self.hdsPistePornire.pistaOprita()
			_hdsSubtitrareLipsa("opreste")

	def setSelectedSubtitle(self, subtitle):
		self.__selected_subtitle = subtitle
		if subtitle:
			self.hdsTineMinteSubtitrarea(subtitle)

	def hdsTineMinteSubtitrarea(self, subtitle):
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		self.hdsUltimaSubtitrare = (ref.toString() if ref is not None else "", tuple(subtitle))

	# HDSatelit (ACZ1512A): metodele OE-Alliance pe care le cheama pluginurile de filme (ArchivCZSK la pornirea
	# filmului, dupa limba aleasa in el; SubsSupport, E2iPlayer si altele): enableSubtitle(pista) porneste sau schimba
	# pista (None = opreste), restartSubtitle() o porneste din nou pe cea aleasa. Fara ele ArchivCZSK cadea cu
	# AttributeError in setup_tracks si subtitrarea din limba aleasa in plugin nu pornea. Alegerea venita de la un plugin
	# nu se tine minte pe canal ca alegere de mana (hdsNoteazaAlegerea ramane numai pentru tasta SUBT si meniu).
	def enableSubtitle(self, selectedSubtitle):
		if getattr(self.subtitle_window, "instance", None) is None:
			return
		subtitle = self.getCurrentServiceSubtitle()
		if subtitle and selectedSubtitle:
			try:
				pista = tuple(selectedSubtitle)
			except TypeError:
				print("[InfoBarSubtitleSupport] enableSubtitle: pista nu e un tuplu: %r" % (selectedSubtitle,))
				return
			if self.__subtitles_enabled and self.__selected_subtitle and tuple(self.__selected_subtitle) == pista:
				return
			# setSubtitlesEnable porneste numai o subtitrare oprita; serviciul schimba singur pista pornita
			self.__subtitles_enabled = False
			self.setSelectedSubtitle(pista)
			self.setSubtitlesEnable(True)
		else:
			self.setSubtitlesEnable(False)

	def restartSubtitle(self):
		pista = self.__selected_subtitle
		if pista:
			self.__subtitles_enabled = False
			self.setSelectedSubtitle(pista)
			self.setSubtitlesEnable(True)

	subtitles_enabled = property(lambda self: self.__subtitles_enabled, setSubtitlesEnable)
	selected_subtitle = property(lambda self: self.__selected_subtitle, setSelectedSubtitle)

class InfoBarServiceErrorPopupSupport:
	def __init__(self):
		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evTuneFailed: self.__tuneFailed,
				iPlayableService.evStart: self.__serviceStarted,
				iPlayableService.evUpdatedInfo: self.__serviceStarted,
				iPlayableService.evUpdatedEventInfo: self.__serviceStarted,
			})
		# sentinel unic (nu None si niciodata un string de referinta reala), ca prima chemare a lui
		# __serviceStarted() de mai jos sa initializeze mereu complet starea (last_error/retry_count),
		# indiferent daca la construire chiar ruleaza deja un serviciu sau nu.
		self.__retry_ref = object()
		self.hdsEcranNegru = None
		self.__hdsPornesteEcranNegru()
		self.__serviceStarted()

	def __hdsPornesteEcranNegru(self):
		"""Mesajul de pe mijlocul ecranului cat canalul ramane negru (Screens/HdsEcranNegru.py), numai pe bara
		canalelor: MoviePlayer foloseste si el acest mixin, dar acolo raman ferestrele de eroare. Harta de taste (OK =
		fapta, EXIT = ascunde) sta pe bara la prioritatea -1, pornita numai cat se vede mesajul; execBegin / execEnd ale
		ei spun mesajului cand bara e ecranul din fata. Fara modul sau cu skinul stricat raman ferestrele de eroare."""
		if not isinstance(self, InfoBarChannelSelection):
			return
		self.hdsIptvRedare = _hdsLeagaIptvPe(self)
		try:
			from Screens import HdsEcranNegru
		except ImportError as e:
			print("[InfoBarGenerics] mesajul de ecran negru lipseste:", e)
			return
		leg = HdsEcranNegru.faLegatura(self)
		if leg is None:
			return
		self.hdsEcranNegru = leg
		self["HdsEcranNegruActions"] = HdsEcranNegru.HartaEcranNegru(leg, {"toggleShow": leg.ok, "hide": leg.iesire}, prio=-1)
		leg.legaHarta(self["HdsEcranNegruActions"])
		# evStart la fiecare pornire, si a aceluiasi canal (trezirea din standby, intoarcerea din MoviePlayer, dupa
		# cautare): __serviceStarted de mai jos cheama laStart numai cand se schimba referinta, iar urmaritorul ar
		# socoti secundele fara imagine de dinainte de oprire
		self.__hds_urmarire = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evStart: leg.laStart,
				iPlayableService.evTunedIn: lambda: leg.laEveniment("evTunedIn"),
				iPlayableService.evUpdatedInfo: lambda: leg.laEveniment("evUpdatedInfo"),
				iPlayableService.evVideoSizeChanged: lambda: leg.laEveniment("evVideoSizeChanged"),
				iPlayableService.evEnd: lambda: leg.laEveniment("evEnd"),
			})

	def __hdsMesajPornit(self):
		if self.hdsEcranNegru is None:
			return False
		from Components import HdsEcranNegru
		return HdsEcranNegru.pornit()

	def __serviceStarted(self):
		# evStart poate porni din nou pentru ACELASI
		# serviciu (reincercari interne de acordare), nu doar la o schimbare reala de canal --
		# resetarea neconditionata a contorului insemna ca pragul de 3 incercari din __tuneFailed()
		# nu se atingea NICIODATA, mesajul placeholder "Se acordeaza..." aparea 3 secunde si apoi
		# disparea fara sa mai arate eroarea reala (regresie dintr-o reparatie mai veche; inainte
		# arata direct mesajul de eroare). Acum se reseteaza -- si RemovePopup ruleaza -- DOAR cand
		# referinta chiar s-a schimbat (zap real pe alt canal), nu la fiecare evStart pe acelasi
		# canal. Asta repara si suprascrierea prematura a mesajului real de eroare (RemovePopup nu
		# mai rulează in mijlocul unei reincercari pe acelasi canal).
		cur_ref = self.session.nav.getCurrentlyPlayingServiceReference()
		cur_ref_str = cur_ref and cur_ref.toString()
		if cur_ref_str == self.__retry_ref:
			return
		self.__retry_ref = cur_ref_str
		self.last_error = None
		self.__retry_count = 0
		Notifications.RemovePopup(id = "ZapError")
		if self.hdsEcranNegru is not None:
			self.hdsEcranNegru.laStart()

	def __tuneFailed(self):
		# cu mesajul de ecran negru pornit, eroarea apare pe mijlocul ecranului cat canalul ramane negru; radioul, PiP-ul
		# si serviciile care nu primesc verdict (HdsEcranNegru.analizeaza) nu au mesaj pe ecran, deci pentru ele ramane
		# fereastra scurta de eroare de mai jos
		if self.__hdsMesajPornit():
			Notifications.RemovePopup(id = "ZapError")
			self.hdsEcranNegru.laEveniment("evTuneFailed")
			if self.hdsEcranNegru.primesteVerdict():
				return
		try:
			if config.usage.hide_zap_errors.value:
				Notifications.RemovePopup(id = "ZapError")
				return
		except Exception:
			pass

		service = self.session.nav.getCurrentService()
		info = service and service.info()
		error = info and info.getInfo(iServiceInformation.sDVBState)

		self.__retry_count = getattr(self, "_InfoBarServiceErrorPopupSupport__retry_count", 0) + 1

		# Pastram fereastra NoPAT deschisa sau in coada pentru acelasi urmaritor si canal.
		# Evenimentele repetate nu o inlocuiesc si nu ii repornesc termenul.
		hdsSursa = None
		if error == eDVBServicePMTHandler.eventNoPAT and self.hdsEcranNegru is not None:
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			if ref is not None:
				hdsSursa = (self.hdsEcranNegru, ref.toString())
				for ident, dialog in Notifications.current_notifications:
					if ident == "ZapError" and getattr(dialog, "hdsSursa", None) == hdsSursa:
						return
				for notification in Notifications.notifications:
					if notification[4] == "ZapError" and notification[3].get("hdsSursa") == hdsSursa:
						return

		# Daca inca incearca acordarea (primele incercari), afisam mesaj prietenos
		if error == eDVBServicePMTHandler.eventTuneFailed and self.__retry_count < 3:
			Notifications.AddPopup(text = _("Se acordează... așteaptă"), type = MessageBox.TYPE_INFO, timeout = 3, id = "ZapError")
			return

		if error == self.last_error and self.__retry_count >= 3:
			error = None
		else:
			self.last_error = error

		# textele din Components/HdsEcranNegru.py (aceleasi ca mesajul de pe ecran si ca web-ul): intai fraza pe
		# intelesul oricui, apoi detaliul tehnic, mai mic, in fereastra cu asezarea mesajului (Screens/HdsEcranNegru.py,
		# HdsEcranNegruFereastra); fara ea, MessageBox cu acelasi text
		if error is not None:
			from Components import HdsEcranNegru
			fel = HdsEcranNegru.fel_din_info(info)
			verdict = HdsEcranNegru.verdict_eroare(HdsEcranNegru.eroare_acordare(error), fel, HdsEcranNegru.nume_din_info(info))
			if verdict is not None:
				try:
					from Screens.HdsEcranNegru import HdsEcranNegruFereastra
					Notifications.RemovePopup(id = "ZapError")
					if hdsSursa is not None:
						class FereastraNoPAT(HdsEcranNegru.FereastraEroareVie, HdsEcranNegruFereastra):
							pass
						Notifications.AddNotificationWithID("ZapError", FereastraNoPAT, verdict, 5, hdsSursa=hdsSursa)
					else:
						Notifications.AddNotificationWithID("ZapError", HdsEcranNegruFereastra, verdict, 5)
					return
				except Exception as e:
					print("[InfoBarGenerics] fereastra de eroare: %s" % e)
			error = HdsEcranNegru.text_fereastra(verdict) or None

		if error is not None:
			Notifications.AddPopup(text = error, type = MessageBox.TYPE_ERROR, timeout = 5, id = "ZapError")
		else:
			Notifications.RemovePopup(id = "ZapError")

# ---------------------------------------------------------------- pozitia de redare, numele cerute de pluginuri (fluxuri fara fisier .cuts)
_FISIER_POZITII = "/etc/enigma2/resumepoints.pkl"
_POZITII_MAXIM = 50
resumePointCache = {}
_pozitiiIncarcate = [False]


def loadResumePoints():
	import pickle
	try:
		with open(_FISIER_POZITII, "rb") as f:
			return pickle.load(f)
	except Exception as e:
		print("[InfoBarGenerics] pozitiile de redare:", e)
		return {}


def _pozitii():
	if not _pozitiiIncarcate[0]:
		_pozitiiIncarcate[0] = True
		resumePointCache.update(loadResumePoints())
	return resumePointCache


def saveResumePoints():
	import pickle
	try:
		with open(_FISIER_POZITII, "wb") as f:
			pickle.dump(_pozitii(), f, pickle.HIGHEST_PROTOCOL)
	except Exception as e:
		print("[InfoBarGenerics] pozitiile de redare:", e)


def setResumePoint(session):
	serviciu = session.nav.getCurrentService()
	ref = session.nav.getCurrentlyPlayingServiceOrGroup()
	cautare = serviciu and serviciu.seek()
	if not cautare or ref is None:
		return
	pozitie = cautare.getPlayPosition()
	if pozitie[0]:
		return
	lungime = cautare.getLength()
	pozitii = _pozitii()
	pozitii[ref.toString()] = [int(time()), pozitie[1], lungime[1] if lungime and not lungime[0] else None]
	if len(pozitii) > _POZITII_MAXIM:
		del pozitii[min(pozitii, key=lambda k: pozitii[k][0])]
	saveResumePoints()


def getResumePoint(session):
	ref = session.nav.getCurrentlyPlayingServiceOrGroup()
	if ref is not None:
		rand = _pozitii().get(ref.toString())
		if rand:
			rand[0] = int(time())
			return rand[1]
	return None


def delResumePoint(ref):
	if _pozitii().pop(ref.toString(), None) is not None:
		saveResumePoints()


class _PozitiiRedare(object):
	"""OE-Alliance (OEA10): resumePointsInstance, obiectul cerut de MovieManager, M3U IPTV si ZDFMediathek: aceleasi pozitii si
	acelasi fisier ca functiile de mai sus (resumePointCache e chiar dictionarul lor, citit la prima folosire)."""
	resumePointFile = _FISIER_POZITII

	@property
	def resumePointCache(self):
		return _pozitii()

	def loadResumePoints(self):
		return loadResumePoints()

	def saveResumePoints(self):
		saveResumePoints()

	def setResumePoint(self, session):
		setResumePoint(session)

	def getResumePoint(self, session):
		return getResumePoint(session)

	def delResumePoint(self, ref):
		delResumePoint(ref)

	def cleanCache(self):
		pass


resumePointsInstance = _PozitiiRedare()


class InfoBarAspectSelection:
	"""OE-Alliance (OEA10): mixinul cerut de playerele pluginurilor (IPTVPlayer, MediaPlayer al altor imagini): tasta din
	InfobarAspectSelectionActions alege formatul imaginii, adica setarea noastra config.av.aspect (aceeasi ca in Setari > Video)."""
	STATE_HIDDEN = 0
	STATE_ASPECT = 1
	STATE_RESOLUTION = 2

	def __init__(self):
		self["AspectSelectionAction"] = HelpableActionMap(self, "InfobarAspectSelectionActions",
			{
				"aspectSelection": (self.aspectSelection, _("Formatul imaginii")),
			})

	def aspectSelection(self):
		from Components.config import config
		setare = config.av.aspect
		valori = list(setare.choices)
		lista = [(setare.description[v], v) for v in valori]
		ales = valori.index(setare.value) if setare.value in valori else 0
		self.session.openWithCallback(self.aspectSelected, ChoiceBox, title=_("Formatul imaginii"), list=lista, selection=ales)

	def aspectSelected(self, rezultat):
		if rezultat:
			from Components.config import config
			config.av.aspect.value = rezultat[1]
			config.av.aspect.save()

	def ExGreen_toggleGreen(self, arg=""):
		self.aspectSelection()

	def resolutionSelection(self):
		self.aspectSelection()


# Protectia ecranului (screensaverul): mixinul e in Screens/ScreenSaver.py, aici ramane numele pe care il importa
# playerele pluginurilor (from Screens.InfoBarGenerics import InfoBarScreenSaver), ca in enigma2 OE-Alliance.
from Screens.ScreenSaver import InfoBarScreenSaver  # noqa: E402,F401
