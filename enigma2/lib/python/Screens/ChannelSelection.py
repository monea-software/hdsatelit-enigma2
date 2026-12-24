# Modified by moneasoftware.com and hdsatelit.com, 2026
import os
import time
import weakref
from Tools.Profile import profile

from .Screen import Screen
from Components.HdsListaCuVideo import ListaCuVideo
from Components.Button import Button
from Components.ServiceList import ServiceList
from Components.ActionMap import NumberActionMap, ActionMap, HelpableActionMap
from Components.MenuList import MenuList
from Components.ServiceEventTracker import ServiceEventTracker, InfoBarBase
profile("ChannelSelection.py 1")
from .EpgSelection import EPGSelection
from enigma import eServiceReference, eEPGCache, eServiceCenter, eRCInput, eTimer, eDVBDB, iPlayableService, iServiceInformation, getPrevAsciiCode, eEnv
from Components.config import config, ConfigSubsection, ConfigText
from Components.HdsTasteRapide import sens_tasta
from Tools.NumericalTextInput import NumericalTextInput
profile("ChannelSelection.py 2")
from Components.NimManager import nimmanager
profile("ChannelSelection.py 2.1")
from Components.Sources.RdsDecoder import RdsDecoder
profile("ChannelSelection.py 2.2")
from Components.Sources.ServiceEvent import ServiceEvent
from Components.Sources.StaticText import StaticText
profile("ChannelSelection.py 2.3")
from Components.Input import Input
profile("ChannelSelection.py 3")
from Components.ChoiceList import ChoiceList, ChoiceEntryComponent
from Components.SystemInfo import SystemInfo
from Screens.InputBox import InputBox, PinInput
from Screens.MessageBox import MessageBox
from Screens.ServiceInfo import ServiceInfo
profile("ChannelSelection.py 4")
from Screens.PictureInPicture import PictureInPicture
from Screens.RdsDisplay import RassInteractive
from ServiceReference import ServiceReference
from Tools.BoundFunction import boundFunction
from os import remove
try:
	# channel list headers (TV | Radio tab, "Search channel..." row, OK held down); without it the lists work as before
	from Components import HdsCapLista
except ImportError as e:
	HdsCapLista = None
	print("[ChannelSelection] capul listei lipseste: %s" % e)
try:
	# chosen channel put in Favorites (or removed) with one press: FAV and MENU keys; without the module the list works as before
	from Components import HdsFavorite
except ImportError as e:
	HdsFavorite = None
	print("[ChannelSelection] Favorite dintr-o apasare lipseste: %s" % e)
try:
	# networks read at scan (names, channel numbers given by the operator): network list in number order
	from Components import HdsRetele
except ImportError as e:
	HdsRetele = None
	print("[ChannelSelection] retelele scanate lipsesc: %s" % e)
profile("ChannelSelection.py after imports")

FLAG_SERVICE_NEW_FOUND = 64 #define in lib/dvb/idvb.h as dxNewFound = 64
FLAG_IS_DEDICATED_3D = 128 # HDSatelit: names from other images (channel 3D), requested by their plugins


# EDC1312A-3 (13.12.2026, test on .133): dreamboxEDIT writes in bouquets.tv/radio "#NAME User - bouquets (TV)", E-Channelizer
# "#NAME User - Bouquets (tv)" (and packages that make the file from scratch); like the image's "Bouquets (TV)", the root shows
# "Bouquets", not with the editor's English name.
NUME_RADACINI = ("bouquets", "user - bouquets")


def esteNumeleRadacinii(nume):
	n = (nume or "").strip().lower()
	for coada in (" (tv)", " (radio)"):
		if n.endswith(coada):
			n = n[:-len(coada)].rstrip()
	return n in NUME_RADACINI


class BouquetSelector(Screen):
	def __init__(self, session, bouquets, selectedFunc, enableWrapAround=False):
		Screen.__init__(self, session)
		self.setTitle(_("Choose bouquet"))

		self.selectedFunc=selectedFunc

		self["actions"] = ActionMap(["OkCancelActions"],
			{
				"ok": self.okbuttonClick,
				"cancel": self.cancelClick
			})
		entrys = [ (x[0], x[1]) for x in bouquets ]
		self["menu"] = MenuList(entrys, enableWrapAround)

	def getCurrent(self):
		cur = self["menu"].getCurrent()
		return cur and cur[1]

	def okbuttonClick(self):
		self.selectedFunc(self.getCurrent())

	def up(self):
		self["menu"].up()

	def down(self):
		self["menu"].down()

	def cancelClick(self):
		self.close(False)

class SilentBouquetSelector:
	def __init__(self, bouquets, enableWrapAround=False, current=0):
		self.bouquets = [b[1] for b in bouquets]
		self.pos = current
		self.count = len(bouquets)
		self.enableWrapAround = enableWrapAround

	def up(self):
		if self.pos > 0 or self.enableWrapAround:
			self.pos = (self.pos - 1) % self.count

	def down(self):
		if self.pos < (self.count - 1) or self.enableWrapAround:
			self.pos = (self.pos + 1) % self.count

	def getCurrent(self):
		return self.bouquets[self.pos]

# csel.bouquet_mark_edit values
OFF = 0
EDIT_BOUQUET = 1
EDIT_ALTERNATIVES = 2

def hdsSetareSatelitDirect():
	"""Local list setting; ConfigSubsection also loads the previously saved value."""
	el = getattr(config.usage, "hds_satelit_direct", None)
	if el is None:
		from Components.config import ConfigYesNo
		el = config.usage.hds_satelit_direct = ConfigYesNo(default=False)
	return el


def hdsSatelitDirect():
	try:
		return bool(hdsSetareSatelitDirect().value)
	except ImportError:
		return False


def hdsDosarCanaleSatelit(ref):
	"""Only the DVB Channels folder of a satellite, not providers, relays or other sources."""
	if ref is None or not ref.valid() or not ref.flags & eServiceReference.isDirectory:
		return False
	cale = ref.getPath()
	return (0 <= ref.getUnsignedData(4) >> 16 < 3600 and hds_e_loc_de_satelit(cale)
		and "FROM" not in cale and hds_fel_extra(cale) is None)


def hdsDosarCanaleLoc(ref):
	"""The DVB Channels folder of any location in "Satellites": a satellite, cable or terrestrial (CSL1812A: the
	Cascade view enters it on OK, like a provider or a bouquet)."""
	if ref is None or not ref.valid() or not ref.flags & eServiceReference.isDirectory:
		return False
	cale = ref.getPath()
	poz = ref.getUnsignedData(4) >> 16
	return ((0 <= poz < 3600 or poz in (HDS_POZ_CABLU, HDS_POZ_TERESTRU)) and hds_e_loc_de_satelit(cale)
		and "FROM" not in cale and hds_fel_extra(cale) is None)


def hds_nume_de_umplutura(nume):
	"""A service name the user cannot recognise (empty, "(...)", "." or ".1."): left out of lists made from lamedb."""
	try:
		from Components.HdsIndexCanale import nume_de_umplutura
	except ImportError:
		nume = (nume or "").strip()
		return not nume or nume == "(...)"
	return nume_de_umplutura(nume)


def primaMare(text):
	"""List menu row with capital first letter: old row translations start with a lowercase letter in many languages
	(ro, en, fr, es, ru, tr...), and new image rows with uppercase. In Turkish, small i becomes dotted I."""
	if not text or not text[0].islower():
		return text
	if text[0] == "i":
		try:
			from Components.Language import language
			if language.getLanguage()[:2] == "tr":
				return u"İ" + text[1:]
		except Exception:
			pass
	return text[0].upper() + text[1:]

def hdsInStreamRelay(ref):
	"""HDSatelit 0.7.0: None if `ref` cannot enter Stream Relay (not a DVB channel), otherwise True/False: passes through
	relay, from list or alone (0.7.4, channels with ICAM), so the menu says what is really happening
	(Components/HdsStreamRelay.py, loaded only at list menu)."""
	try:
		from Components import HdsStreamRelay
		if not HdsStreamRelay.potrivit(ref):
			return None
		return HdsStreamRelay.releu().checkService(ref)
	except Exception as e:
		print("[ChannelSelection] Stream Relay: %s" % e)
		return None

def append_when_current_valid(current, menu, args, level = 0, key = ""):
	if current and current.valid() and level <= config.usage.setup_level.index:
		menu.append(ChoiceEntryComponent(key, (primaMare(args[0]),) + tuple(args[1:])))

class ChannelContextMenu(Screen):
	def __init__(self, session, csel):

		Screen.__init__(self, session)
		self.setTitle(_("Channel list menu"))
		#raise Exception("we need a better summary screen here")
		self.csel = csel
		self.bsel = None

		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "NumberActions"],
			{
				"ok": self.okbuttonClick,
				"cancel": self.cancelClick,
				"blue": self.showServiceInPiP
			})
		menu = [ ]

		self.pipAvailable = False
		current = csel.getCurrentSelection()
		retea = csel.hdsReteaRadacinii(current) if hasattr(csel, "hdsReteaRadacinii") else None
		if retea and csel.bouquet_mark_edit == OFF and not csel.movemode:
			menu.append(ChoiceEntryComponent(text = (_("Ascunde lista"), self.hdsAscundeLista)))
		if retea:
			current = eServiceReference()
		elif getattr(csel, "hdsEsteRandulToate", None) is not None and csel.hdsEsteRandulToate(current):
			# first row of the list on satellites is neither a channel nor a folder: menu without their rows
			current = eServiceReference()
		elif getattr(csel, "hdsRandInPlus", None) is not None and csel.hdsRandInPlus(current):
			# a row put by the image in the bouquet list (a network list, All channels, By satellite, By provider): it is
			# not a bouquet from the file, so neither deletion nor moving on it
			current = eServiceReference()
		current_root = csel.getRoot()
		current_sel_path = current.getPath()
		current_sel_flags = current.flags
		inBouquetRootList = current_root and current_root.getPath().find('FROM BOUQUET "bouquets.') != -1 #FIXME HACK
		satelliteBouquet = inBouquetRootList and HdsCapLista is not None and HdsCapLista.buchet_cu_capete(current_sel_path)
		inBouquet = csel.getMutableList() is not None
		haveBouquets = config.usage.multibouquet.value

		# channel search (like TEXT key or OK held down in list) and switching to the other list (like TV / RADIO
		# keys), first rows: list menu gives them even without dedicated keys
		fav = ""
		if csel.bouquet_mark_edit == OFF and not csel.movemode:
			menu.append(ChoiceEntryComponent(text = (_("Caută canale"), self.hdsCautare)))
			if getattr(csel, "hdsCapPornit", False):
				if csel.mode == MODE_RADIO:
					menu.append(ChoiceEntryComponent(text = (_("Treci la lista TV"), self.hdsComuta)))
				else:
					menu.append(ChoiceEntryComponent(text = (_("Treci la lista radio"), self.hdsComuta)))
			# channel chosen in Favorites or removed from there, like FAV key (row missing on a folder or marker)
			fav = csel.hdsFavText() if hasattr(csel, "hdsFavText") else ""
			if fav:
				menu.append(ChoiceEntryComponent(text = (fav, self.hdsFavorit)))
			# channel editor (Screens/HdsEditorCanale.py), opened on the current bouquet and channel
			if hds_editor_disponibil():
				# TODO 1904 (Eduard 29.10.2026): in bouquet list, a new bouquet by resolution, language, subtitles,
				# sound... (editor filters), then back in bouquet list, on it
				if inBouquetRootList:
					menu.append(ChoiceEntryComponent(text = (_("Creează buchet nou"), self.hdsBuchetNou)))
					# 0.7.6 (RBC, Pete29871 LinuxSat 164155): bouquet under cursor renamed directly, without the path
					# through Editor (Components/HdsRedenumireBuchet.py, same function as editor; in web: /channels)
					if hds_buchet_de_redenumit(current):
						menu.append(ChoiceEntryComponent(text = (_("Redenumește buchetul"), self.hdsRedenumesteBuchet)))
				menu.append(ChoiceEntryComponent(text = (_("Editor"), self.hdsEditor)))
				menu.append(ChoiceEntryComponent(text = (_("Liste virtuale de rețea"), self.hdsListeRetele)))
			from Components.HdsTrisRezerva import pentruSetare as trisPotrivit
			if current is not None and trisPotrivit(current.toString()):
				menu.append(ChoiceEntryComponent(text = (_("TRIS: rezervă de internet"), self.hdsTrisRezerva)))
			# other variants of the channel on the same satellite, hidden in the list (Components/HdsVarianteCanal.py)
			n = csel.hdsCateVariante(current) if hasattr(csel, "hdsCateVariante") else 0
			if n:
				menu.append(ChoiceEntryComponent(text = (_("Alte variante (%d)") % n, self.hdsVariante)))
			# 0.7.5: past broadcasts of an internet channel with archive at the provider (Screens/HdsIptvArhiva.py)
			if current_sel_path and "/tv/" in current_sel_path:
				try:
					from Screens.HdsIptvArhiva import canalCuArhiva
					if canalCuArhiva(current.toString()):
						menu.append(ChoiceEntryComponent(text = (_("Emisiunile trecute"), boundFunction(self.hdsArhiva, current))))
				except Exception as e:
					print("[ChannelContextMenu] arhiva: %s" % type(e).__name__)
			# 0.7.5 (LCS, orion_bilo, wall LinuxSat 7480): start channel chosen with one press, on the channel under the cursor
			# (Components/HdsListaSetari.py; in web: /channels); on the already chosen channel, the row removes it
			if current.valid() and not current.flags & (eServiceReference.isDirectory | eServiceReference.isMarker):
				try:
					from Components.HdsListaSetari import e_canal_pornire
					if e_canal_pornire(current.toString()):
						menu.append(ChoiceEntryComponent(text = (_("Nu mai porni pe acest canal"), boundFunction(self.hdsPornire, ""))))
					else:
						menu.append(ChoiceEntryComponent(text = (_("Pornește pe acest canal"), boundFunction(self.hdsPornire, current.toString()))))
				except Exception as e:
					print("[ChannelContextMenu] canalul de pornire: %s" % type(e).__name__)
				# 0.8.0 (FX1, AS203): the channel under the cursor renamed directly, without the way through the Editor
				menu.append(ChoiceEntryComponent(text = (_("Channel reference and picon"), self.hdsReferintaCanal)))
				# (Components/HdsRedenumireCanal.py, the editor's functions; web: /channel-editor)
				if hds_editor_disponibil():
					menu.append(ChoiceEntryComponent(text = (_("Redenumește canalul"), self.hdsRedenumesteCanal)))
			# 0.7.5 (LCS, Ozgur e-mail 6323): whole list layout in one screen, in view (data/setup.xml hds_lista_canale)
			menu.append(ChoiceEntryComponent(text = (_("Setări"), self.hdsSetari)))
			# the Cascade view always opens a location's channels directly (CSL1812A), so the choice is not offered there
			if not getattr(csel, "hdsCascada", None):
				menu.append(ChoiceEntryComponent(text = (_("Deschide direct canalele satelitului: %s") %
					(_("Da") if hdsSatelitDirect() else _("Nu")), self.hdsAlegeSatelitDirect)))

		if not (current_sel_path or current_sel_flags & (eServiceReference.isDirectory|eServiceReference.isMarker)):
			append_when_current_valid(current, menu, (_("show transponder info"), self.showServiceInformations), level = 2)
		if csel.bouquet_mark_edit == OFF and not csel.movemode:
			if not inBouquetRootList:
				isPlayable = not (current_sel_flags & (eServiceReference.isMarker|eServiceReference.isDirectory))
				if isPlayable:
					if config.ParentalControl.configured.value:
						from Components.ParentalControl import parentalControl
						if parentalControl.getProtectionLevel(csel.getCurrentSelection().toCompareString()) == -1:
							append_when_current_valid(current, menu, (_("add to parental protection"), boundFunction(self.addParentalProtection, csel.getCurrentSelection())), level = 0)
						else:
							append_when_current_valid(current, menu, (_("remove from parental protection"), boundFunction(self.removeParentalProtection, csel.getCurrentSelection())), level = 0)
					# HDSatelit 0.7.0: Stream Relay (Components/HdsStreamRelay.py), only for DVB channels
					in_releu = hdsInStreamRelay(current)
					if in_releu is not None:
						append_when_current_valid(current, menu, (_("Scoate din Stream Relay") if in_releu else _("Adaugă la Stream Relay"), boundFunction(self.hdsStreamRelay, current)), level = 0)
					if haveBouquets:
						bouquets = self.csel.getBouquetList()
						if bouquets is None:
							bouquetCnt = 0
						else:
							bouquetCnt = len(bouquets)
						if not inBouquet or bouquetCnt > 1:
							append_when_current_valid(current, menu, (_("add service to bouquet"), self.addServiceToBouquetSelected), level = 0)
					else:
						# without multiple bouquets, "add service to favourites" does what the top FAV row does ("Add to
						# Favorites"): a single row, the top one; this remains only when the FAV row is missing
						if not inBouquet and not fav:
							append_when_current_valid(current, menu, (_("add service to favourites"), self.addServiceToBouquetSelected), level = 0)
				else:
					# HDSatelit: network list folder (operator numbers) is not a satellite: it is not deleted and not
					# copied as a bouquet (the kernel request behind it has all the place's channels)
					dosarRetea = HdsRetele is not None and HdsRetele.e_cale_de_retea(current_sel_path)
					# neither 'IPTV' and its groups: they are not satellites, channels are not in lamedb
					if current_root.getPath().find('FROM SATELLITES') != -1 and not dosarRetea and not hds_e_dosar_iptv(current_sel_path) and not hds_e_dosar_loc(current_sel_path):
						append_when_current_valid(current, menu, (_("remove selected satellite"), self.removeSatelliteServices), level = 0)
					if haveBouquets:
						if not inBouquet and current_sel_path.find("PROVIDERS") == -1 and not dosarRetea:
							append_when_current_valid(current, menu, (_("copy to bouquets"), self.copyCurrentToBouquetList), level = 0)
					if current_sel_path.find("flags == %d" %(FLAG_SERVICE_NEW_FOUND)) != -1:
						append_when_current_valid(current, menu, (_("remove all new found flags"), self.removeAllNewFoundFlags), level = 0)
				if inBouquet:
					append_when_current_valid(current, menu, (_("remove entry"), self.removeCurrentService), level = 0)
				if current_root and current_root.getPath().find("flags == %d" %(FLAG_SERVICE_NEW_FOUND)) != -1:
					append_when_current_valid(current, menu, (_("remove new found flag"), self.removeNewFoundFlag), level = 0)
				if isPlayable and SystemInfo.get("NumVideoDecoders", 1) > 1:
					append_when_current_valid(current, menu, (_("Activate Picture in Picture"), self.showServiceInPiP), level = 0, key = "blue")
					self.pipAvailable = True
			else:
					menu.append(ChoiceEntryComponent(text = (primaMare(_("add bouquet")), self.showBouquetInputBox)))
					label = _("Șterge buchetul") if satelliteBouquet else _("remove entry")
					append_when_current_valid(current, menu, (label, self.removeBouquet), level = 0)

		if inBouquet: # current list is editable?
			if csel.bouquet_mark_edit == OFF:
				if not csel.movemode:
					append_when_current_valid(current, menu, (_("enable move mode"), self.toggleMoveMode), level = 1)
					if not inBouquetRootList and current_root and not (current_root.flags & eServiceReference.isGroup):
						menu.append(ChoiceEntryComponent(text = (primaMare(_("add marker")), self.showMarkerInputBox)))
						if haveBouquets:
							append_when_current_valid(current, menu, (_("enable bouquet edit"), self.bouquetMarkStart), level = 0)
						else:
							append_when_current_valid(current, menu, (_("enable favourite edit"), self.bouquetMarkStart), level = 0)
						if current_sel_flags & eServiceReference.isGroup:
							append_when_current_valid(current, menu, (_("edit alternatives"), self.editAlternativeServices), level = 2)
							append_when_current_valid(current, menu, (_("show alternatives"), self.showAlternativeServices), level = 2)
							append_when_current_valid(current, menu, (_("remove all alternatives"), self.removeAlternativeServices), level = 2)
						elif not current_sel_flags & eServiceReference.isMarker:
							append_when_current_valid(current, menu, (_("add alternatives"), self.addAlternativeServices), level = 2)
				else:
					append_when_current_valid(current, menu, (_("disable move mode"), self.toggleMoveMode), level = 0)
			else:
				if csel.bouquet_mark_edit == EDIT_BOUQUET:
					if haveBouquets:
						append_when_current_valid(current, menu, (_("end bouquet edit"), self.bouquetMarkEnd), level = 0)
						append_when_current_valid(current, menu, (_("abort bouquet edit"), self.bouquetMarkAbort), level = 0)
					else:
						append_when_current_valid(current, menu, (_("end favourites edit"), self.bouquetMarkEnd), level = 0)
						append_when_current_valid(current, menu, (_("abort favourites edit"), self.bouquetMarkAbort), level = 0)
				else:
						append_when_current_valid(current, menu, (_("end alternatives edit"), self.bouquetMarkEnd), level = 0)
						append_when_current_valid(current, menu, (_("abort alternatives edit"), self.bouquetMarkAbort), level = 0)

		self.hdsMeniuAvansat = []
		if csel.bouquet_mark_edit == OFF and not csel.movemode and not config.usage.hds_lista_actiuni_directe.value:
			# Old operations remain available together; Editor is the main path.
			operatii = (self.toggleMoveMode, self.showMarkerInputBox, self.bouquetMarkStart,
				self.editAlternativeServices, self.showAlternativeServices, self.removeAlternativeServices,
				self.addAlternativeServices, self.removeCurrentService, self.removeBouquet,
				self.copyCurrentToBouquetList, self.showBouquetInputBox, self.addServiceToBouquetSelected)
			# Keep satellite bouquet removal visible in both menus.
			self.hdsMeniuAvansat = [rand for rand in menu if rand[0][1] in operatii]
			menu = [rand for rand in menu if rand[0][1] not in operatii or
				(satelliteBouquet and rand[0][1] == self.removeBouquet)]
			# 0.7.7 (BQT, Ozgur e-mail 6509): "Rename bouquet" also in Advanced, after "add bouquet" (ro "Adăugare buchet",
			# tr "Yeni buket oluştur"; that is where he looked for it); it also remains in the main menu, same function
			if self.hdsMeniuAvansat and any(rand[0][1] == self.hdsRedenumesteBuchet for rand in menu):
				dupa = [i for i, rand in enumerate(self.hdsMeniuAvansat) if rand[0][1] == self.showBouquetInputBox]
				self.hdsMeniuAvansat.insert(dupa[0] + 1 if dupa else 0,
					ChoiceEntryComponent(text = (_("Redenumește buchetul"), self.hdsRedenumesteBuchet)))
			if self.hdsMeniuAvansat:
				menu.append(ChoiceEntryComponent(text = (_("Avansat"), self.hdsAvansat)))
		menu.append(ChoiceEntryComponent(text = (primaMare(_("back")), self.cancelClick)))
		self.hdsMeniuPrincipal = menu
		self["menu"] = ChoiceList(menu)
		# Sources requested by menu themes. Only blue has a colored action here.
		for culoare in ("red", "green", "yellow", "blue"):
			self["key_" + culoare] = StaticText(_("Picture in Picture") if culoare == "blue" and self.pipAvailable else "")

	def hdsAvansat(self):
		self.hdsIndexPrincipal = self["menu"].getSelectedIndex()
		self["menu"].setList(self.hdsMeniuAvansat + [
			ChoiceEntryComponent(text = (primaMare(_("back")), self.hdsInapoi))])
		self.setTitle(_("Avansat"))
		self.hdsInAvansat = True

	def hdsInapoi(self):
		self["menu"].setList(self.hdsMeniuPrincipal)
		self["menu"].moveToIndex(self.hdsIndexPrincipal)
		self.setTitle(_("Channel list menu"))
		self.hdsInAvansat = False

	def okbuttonClick(self):
		self["menu"].getCurrent()[0][1]()

	def cancelClick(self):
		if getattr(self, "hdsInAvansat", False):
			self.hdsInapoi()
			return
		self.close(False)

	def hdsCautare(self):
		# menu closes first; list opens search from exitContext (a window closes delayed)
		self.close(("hdsCautare",))

	def hdsComuta(self):
		# same: list switches to the other (TV <-> Radio) only after the menu has closed
		self.close(("hdsComuta",))

	def hdsFavorit(self):
		# same: channel in Favorites (or removal question) only after the menu has closed
		self.close(("hdsFavorit",))

	def hdsEditor(self):
		# same: channel editor opens from list, after the menu has closed
		self.close(("hdsEditor",))

	def hdsBuchetNou(self):
		# same: filter editor opens from list, after the menu has closed
		self.close(("hdsBuchetNou",))

	def hdsRedenumesteBuchet(self):
		# same: keyboard with bouquet name opens from list, after the menu has closed
		self.close(("hdsRedenumesteBuchet",))

	def hdsRedenumesteCanal(self):
		# the keyboard with the channel name opens from the list, after the menu has closed
		self.close(("hdsRedenumesteCanal",))

	def hdsTrisRezerva(self):
		self.close(("hdsTrisRezerva",))

	def hdsVariante(self):
		# same: variant choice opens from list, after the menu has closed
		self.close(("hdsVariante",))

	def hdsSetari(self):
		"""0.7.5 (LCS): Channel list settings (data/setup.xml hds_lista_canale). Changes are seen on the spot in the list
		(Components/HdsListaSetari.remake); upon exiting settings the menu closes and the list remains."""
		from Screens.Setup import Setup
		self.session.openWithCallback(lambda *a: self.close(False), Setup, "hds_lista_canale")

	def hdsListeRetele(self):
		from Screens.HdsEditorCanale import administreazaListeRetele
		administreazaListeRetele(self.session)

	def hdsAscundeLista(self):
		if self.csel.hdsAscundeListaRetea():
			self.close(False)
		else:
			self.session.open(MessageBox, _("Lista nu a putut fi ascunsă."), MessageBox.TYPE_ERROR)

	def hdsAlegeSatelitDirect(self):
		from Screens.ChoiceBox import ChoiceBox
		def ales(rand):
			if rand is not None:
				el = hdsSetareSatelitDirect()
				el.value = rand[1]
				el.save()
				self.close(False)
		self.session.openWithCallback(ales, ChoiceBox, title=_("Deschide direct canalele satelitului"),
			list=[(_("Nu"), False), (_("Da"), True)], selection=1 if hdsSatelitDirect() else 0)

	def hdsPornire(self, ref_text):
		"""0.7.5 (LCS): receiver starts from now on channel `ref_text` ("" = back to the last watched channel)."""
		from Components.HdsListaSetari import alege_canal_pornire
		alege_canal_pornire(ref_text)
		if ref_text:
			text = _("Receptorul va porni pe acest canal după o repornire.")
		else:
			text = _("Receptorul va porni pe ultimul canal urmărit.")
		self.session.openWithCallback(lambda *a: self.close(False), MessageBox, text, MessageBox.TYPE_INFO, timeout=3)

	def hdsArhiva(self, service):
		"""0.7.5: past broadcasts of the channel (Screens/HdsIptvArhiva.py). A started broadcast closes the menu and list (like a zap, exitContext hdsArhiva);
		Back returns to the menu."""
		from Screens.HdsIptvArhiva import HdsIptvArhiva
		from ServiceReference import ServiceReference
		nume = ServiceReference(service).getServiceName() or ""
		self.session.openWithCallback(lambda pornit = False: self.close(("hdsArhiva",)) if pornit else None, HdsIptvArhiva, service, nume)

	def showServiceInformations(self):
		self.session.open( ServiceInfo, self.csel.getCurrentSelection() )

	def hdsReferintaCanal(self):
		from Tools.PiconResolver import nume_sigle
		ref = self.csel.getCurrentSelection()
		if not ref or not ref.valid() or ref.flags & (eServiceReference.isDirectory | eServiceReference.isMarker):
			return
		# The DVB fields identify the logo; an IPTV URL can contain credentials.
		text = ":".join(ref.toString().split(":")[:10]) + ":"
		nume = nume_sigle(text)
		self.session.open(MessageBox, _("Channel reference: %s") % text + "\n\n" +
			(_("Picon filename: %s") % (nume[0] + ".png") if nume else ""), MessageBox.TYPE_INFO)

	def showBouquetInputBox(self):
		self.session.openWithCallback(self.bouquetInputCallback, InputBox, title=_("Please enter a name for the new bouquet"), text="bouquetname", maxSize=False, visible_width = 56, type=Input.TEXT)

	def bouquetInputCallback(self, bouquet):
		if bouquet is not None:
			self.csel.addBouquet(bouquet, None)
		self.close()

	def addParentalProtection(self, service):
		from Components.ParentalControl import parentalControl
		parentalControl.protectService(service.toCompareString())
		self.close()

	def hdsStreamRelay(self, service):
		"""HDSatelit 0.7.0: channel put in Stream Relay or removed (Components/HdsStreamRelay.py); if it is the channel
		on TV, it starts again, so the change can be seen."""
		from Components import HdsStreamRelay
		ok, _in_lista = HdsStreamRelay.releu().toggle(self.session.nav, service)
		if not ok:
			self.session.openWithCallback(self.close, MessageBox, _("Lista Stream Relay nu s-a putut schimba."), MessageBox.TYPE_ERROR)
			return
		self.close()

	def removeParentalProtection(self, service):
		self.session.openWithCallback(boundFunction(self.pinEntered, service.toCompareString()), PinInput, pinList = [config.ParentalControl.servicepin[0].value], triesEntry = config.ParentalControl.retries.servicepin, title = _("Enter the service pin"), windowTitle = _("Change pin code"))

	def pinEntered(self, service, result):
		if result:
			from Components.ParentalControl import parentalControl
			parentalControl.unProtectService(service)
			self.close()
		else:
			self.session.openWithCallback(self.close, MessageBox, _("The pin code you entered is wrong."), MessageBox.TYPE_ERROR)
			
	def showServiceInPiP(self):
		if not self.pipAvailable:
			return
		if self.session.pipshown:
			del self.session.pip
		self.session.pip = self.session.instantiateDialog(PictureInPicture)
		self.session.pip.show()
		newservice = self.csel.servicelist.getCurrent()
		if self.session.pip.playService(newservice):
			self.session.pipshown = True
			self.session.pip.servicePath = self.csel.getCurrentServicePath()
			self.close(True)
		else:
			self.session.pipshown = False
			del self.session.pip
			self.session.openWithCallback(self.close, MessageBox, _("Could not open Picture in Picture"), MessageBox.TYPE_ERROR)

	def addServiceToBouquetSelected(self):
		bouquets = self.csel.getBouquetList()
		if bouquets is None:
			cnt = 0
		else:
			cnt = len(bouquets)
		if cnt > 1: # show bouquet list
			self.bsel = self.session.openWithCallback(self.bouquetSelClosed, BouquetSelector, bouquets, self.addCurrentServiceToBouquet)
		elif cnt == 1: # add to only one existing bouquet
			self.addCurrentServiceToBouquet(bouquets[0][1], closeBouquetSelection = False)

	def bouquetSelClosed(self, recursive):
		self.bsel = None
		if recursive:
			self.close(False)

	def removeSatelliteServices(self):
		curpath = self.csel.getCurrentSelection().getPath()
		idx = curpath.find("satellitePosition == ")
		if idx != -1:
			tmp = curpath[idx+21:]
			idx = tmp.find(')')
			if idx != -1:
				satpos = int(tmp[:idx])
				self.session.openWithCallback(boundFunction(self.hdsStergeSatelitul, satpos),
					MessageBox, _("Ștergi canalele satelitului ales?"),
					type=MessageBox.TYPE_YESNO, default=False)
				return
		self.close()

	def hdsStergeSatelitul(self, satpos, raspuns):
		if raspuns:
			# Cable and terrestrial have their own selectors in DB; API receives int32.
			namespace = (satpos << 16) - 0x100000000 if satpos in (0xFFFF, 0xEEEE) else -1
			eDVBDB.getInstance().removeServices(namespace, -1, -1, satpos)
			hds_uita_numerele()
			if self.csel.hdsPeRadacinaSateliti():
				self.csel.hdsRefaSateliti()
		self.close()

	def copyCurrentToBouquetList(self):
		self.csel.copyCurrentToBouquetList()
		self.close()

	def removeBouquet(self):
		self.csel.removeBouquet()
		self.close()

	def showMarkerInputBox(self):
		self.session.openWithCallback(self.markerInputCallback, InputBox, title=_("Please enter a name for the new marker"), text="markername", maxSize=False, visible_width = 56, type=Input.TEXT)

	def markerInputCallback(self, marker):
		if marker is not None:
			self.csel.addMarker(marker)
		self.close()

	def addCurrentServiceToBouquet(self, dest, closeBouquetSelection = True):
		self.csel.addServiceToBouquet(dest)
		if self.bsel is not None:
			self.bsel.close(True)
		else:
			self.close(closeBouquetSelection) # close bouquet selection

	def removeCurrentService(self):
		self.csel.removeCurrentService()
		self.close()

	def toggleMoveMode(self):
		self.csel.toggleMoveMode()
		self.close()

	def bouquetMarkStart(self):
		self.csel.startMarkedEdit(EDIT_BOUQUET)
		self.close()

	def bouquetMarkEnd(self):
		self.csel.endMarkedEdit(abort=False)
		self.close()

	def bouquetMarkAbort(self):
		self.csel.endMarkedEdit(abort=True)
		self.close()

	def removeNewFoundFlag(self):
		eDVBDB.getInstance().removeFlag(self.csel.getCurrentSelection(), FLAG_SERVICE_NEW_FOUND)
		self.close()

	def removeAllNewFoundFlags(self):
		curpath = self.csel.getCurrentSelection().getPath()
		idx = curpath.find("satellitePosition == ")
		if idx != -1:
			tmp = curpath[idx+21:]
			idx = tmp.find(')')
			if idx != -1:
				satpos = int(tmp[:idx])
				eDVBDB.getInstance().removeFlags(FLAG_SERVICE_NEW_FOUND, -1, -1, -1, satpos)
		self.close()

	def editAlternativeServices(self):
		self.csel.startMarkedEdit(EDIT_ALTERNATIVES)
		self.close()

	def showAlternativeServices(self):
		self.csel.enterPath(self.csel.getCurrentSelection())
		self.close()

	def removeAlternativeServices(self):
		self.csel.removeAlternativeServices()
		self.close()

	def addAlternativeServices(self):
		self.csel.addAlternativeServices()
		self.csel.startMarkedEdit(EDIT_ALTERNATIVES)
		self.close()

class SelectionEventInfo:
	def __init__(self):
		from Components import HdsListaSetari
		self["ServiceEvent"] = ServiceEvent()
		self["Service"] = ServiceEvent()
		self["Event"] = ServiceEvent()
		# 0.7.5 (LCF, baderwabas LinuxSat 164126): satellite, frequency, polarization, symbol rate, FEC and system of the CHOSEN
		# channel in the list (not the started one), from the channel list, without tuner (HdsCommon.rand_transponder_ales);
		# empty on folders, markers and internet channels; theme puts it under the right panel (hdsTpAles)
		self["hdsTpAles"] = StaticText("")
		self.servicelist.connectSelChanged(self.__selectionChanged)
		self.timer = eTimer()
		self.timer.callback.append(self.updateEventInfo)
		self._liveTimer = eTimer()
		self._liveTimer.callback.append(self._pregatesteLive)
		self.onHide.append(self._opresteLive)
		self.onShown.append(self.updateEventInfo)
		self._hdsSetariPanou = [config.usage.hds_lista_rand_tehnic, config.usage.hds_lista_panou_stanga]
		frecventa = getattr(config.usage, "hds_lista_frecventa_pro", None)
		if hasattr(frecventa, "removeNotifier"):
			self._hdsSetariPanou.append(frecventa)
		for el in self._hdsSetariPanou:
			el.addNotifier(self.hdsPanouAlegere, initial_call=False)
		self.onClose.append(self.hdsInchidePanouAlegere)
		self.hdsPastreazaRezumat = True

	def __selectionChanged(self):
		if self.execing:
			poster = getattr(self, "hdsPosterLista", None)
			if poster is not None:
				poster.schimba()
			self.timer.start(30, True)

	def _opresteLive(self):
		self._liveTimer.stop()
		from sys import modules
		releu = modules.get("Components.HdsReleuVideo")
		if releu:
			releu.selecteaza("")

	def _pregatesteLive(self):
		if self.execing:
			from Components import HdsReleuVideo
			cur = self.getCurrentSelection()
			HdsReleuVideo.selecteaza(cur.getPath() if cur and cur.valid() else "")

	def updateEventInfo(self):
		cur = self.getCurrentSelection()
		self._liveTimer.start(450, True)
		# panel of the chosen row: row as it is drawn in the list (translated name of Favorites bouquet)
		afisat = getattr(self.servicelist, "hdsCurentAfisat", None)
		panou = afisat() if afisat is not None else cur
		self["ServiceEvent"].newService(panou)
		self["Service"].newService(panou)
		self["Event"].newService(panou)
		panou_epg = getattr(self, "_hdsComponenteTema", {}).get("epglist")
		if panou_epg is not None:
			panou_epg.setService(cur)
		self.hdsPuneTransponderul(cur)
		if getattr(self, "hdsCapPornit", False):
			self.hdsPuneFelul(cur)
		if getattr(self, "hdsFavPornit", False):
			self.hdsFavEticheta(cur)
		self.hdsPanouAlegere()

	def hdsInchidePanouAlegere(self):
		for el in self.__dict__.pop("_hdsSetariPanou", ()):
			el.removeNotifier(self.hdsPanouAlegere)
		self.__dict__.pop("_hdsAntetPro", None)
		self.__dict__.pop("_hdsPanouGeometrie", None)
		self.__dict__.pop("_hdsPanouAplicat", None)
		self.__dict__.pop("_hdsPanouSemn", None)
		self.__dict__.pop("_hdsPanouRapidSemn", None)
		self.__dict__.pop("_hdsPanouMonitor", None)
		rezumat = self.__dict__.pop("_hdsRezumat", None)
		if rezumat is not None:
			rezumat.doClose()

	def _hdsAntetFrecventa(self, cerut, geometrie):
		"""Use the Pro panel's own width and row heights in both channel list sizes."""
		from enigma import eLabel
		vechi = self.__dict__.pop("_hdsAntetPro", {})
		antet = {}
		if cerut:
			from Components.HdsTemaTv import activa
			if activa() == "pro":
				for r in geometrie:
					src = getattr(r, "source", None)
					if src is None:
						continue
					if src is self.get("hdsFelAles"):
						antet["fel"] = r
					elif src is self.get("hdsTpAles"):
						antet["tp"] = r
					elif type(src).__name__ == "ServiceName" and src.source is self.get("Service"):
						if src.converter_arguments == "NameOnly":
							antet["nume"] = r
						elif type(r).__name__ == "Picon":
							antet["sigla"] = r
		if not all(k in antet for k in ("nume", "fel", "tp")):
			antet.clear()
		for k, r in vechi.items():
			if r in geometrie and r is not antet.get(k):
				if k in ("nume", "tp"):
					r.instance.setHAlign(eLabel.alignAuto)
				else:
					r.show()
					if k == "sigla":
						r.changed((r.CHANGED_DEFAULT,))
		casete = {}
		if antet:
			self._hdsAntetPro = antet
			x, _, w, _ = geometrie[antet["tp"]]
			for k, rand in (("nume", "nume"), ("tp", "fel")):
				r = antet[k]
				_, y, _, h = geometrie[antet[rand]]
				casete[r] = (x, y, w, h)
				r.instance.setHAlign(eLabel.alignCenter)
			antet["fel"].hide()
			if "sigla" in antet:
				antet["sigla"].hide()
		if bool(vechi) != bool(antet) and self["hdsTpAles"].getText():
			self.hdsPuneTransponderul(self.getCurrentSelection())
		return casete

	def hdsPanouAlegere(self, element=None):
		"""Rebuild the panel only when options, widgets or skin geometry change."""
		poster = getattr(self, "hdsPosterLista", None)
		if poster is not None and poster.rezervate:
			# Never record temporary poster widths as the skin's original dimensions.
			poster.schimba()
		from enigma import ePoint, eSize
		tehnic = config.usage.hds_lista_rand_tehnic.value
		stanga = config.usage.hds_lista_panou_stanga.value
		optiune = getattr(config.usage, "hds_lista_frecventa_pro", None)
		compact = tehnic and optiune is not None and optiune.value and bool(self["hdsTpAles"].getText())
		renderere = tuple((r, getattr(r, "instance", None)) for r in getattr(self, "renderer", ()))
		lista = getattr(getattr(self, "servicelist", None), "instance", None)
		lista_box = None
		if lista is not None and stanga and not tehnic:
			p, size = lista.position(), lista.size()
			lista_box = (p.x(), size.width())
		fereastra = getattr(self, "instance", None)
		dimensiune = None
		if fereastra is not None:
			size = fereastra.size()
			dimensiune = (size.width(), size.height())
		rapid = (tehnic, stanga, compact, renderere, lista_box, dimensiune)
		if self.__dict__.get("_hdsPanouRapidSemn") == rapid:
			# Without scrolling, only descriptions and technical row need rearrangement.
			# With scrolling, the theme can move any widget over the panel edge.
			for r in self.__dict__.get("_hdsPanouMonitor", ()):
				inst = r.instance
				p, size = inst.position(), inst.size()
				if self._hdsPanouAplicat.get(r) != (inst, (p.x(), p.y(), size.width(), size.height())):
					break
			else:
				return
		geometrie = self.__dict__.setdefault("_hdsPanouGeometrie", {})
		aplicat = self.__dict__.setdefault("_hdsPanouAplicat", {})
		actual = {}
		for renderer, inst in renderere:
			if inst is not None:
				p, size = inst.position(), inst.size()
				box = (p.x(), p.y(), size.width(), size.height())
				actual[renderer] = (inst, box)
				vechi = aplicat.get(renderer)
				if vechi is None or vechi[0] is not inst:
					geometrie[renderer] = box
				elif vechi[1] != box:
					# Theme can change only the width of a panel already moved/extended by us.
					geometrie[renderer] = tuple(v if v != ultim else baza
						for v, ultim, baza in zip(box, vechi[1], geometrie[renderer]))
		for renderer in list(geometrie):
			if renderer not in actual:
				del geometrie[renderer]
				aplicat.pop(renderer, None)
		semn = (tehnic, stanga, compact, tuple(actual.items()), lista_box)
		if self.__dict__.get("_hdsPanouSemn") == semn:
			self._hdsPanouRapidSemn = rapid
			return
		descrieri, tehnice = [], []
		for renderer, (inst, box) in actual.items():
			# The same reference also feeds the icon: technical row option concerns the text.
			referinta_text = not any(c.__name__ == "Picon" for c in type(renderer).__mro__)
			source, seen, desc, tech = renderer, set(), False, False
			while source is not None and id(source) not in seen:
				seen.add(id(source))
				arg = getattr(source, "converter_arguments", "")
				name = type(source).__name__
				desc |= name == "EventName" and arg in ("FullDescription", "ExtendedDescription")
				tech |= source is self.get("hdsTpAles") or (referinta_text and name == "ServiceName" and arg == "Reference")
				source = getattr(source, "source", None)
			if desc:
				descrieri.append(renderer)
			if tech:
				tehnice.append(renderer)
		reface_antet = compact or bool(getattr(self, "_hdsAntetPro", None))
		antet = self._hdsAntetFrecventa(compact, geometrie) if reface_antet else {}
		if not descrieri and not reface_antet:
			self._hdsPanouSemn = semn
			self._hdsPanouRapidSemn = rapid
			self._hdsPanouMonitor = ()
			return
		left = min((geometrie[r][0] for r in descrieri), default=0)
		shift = 0
		if lista_box is not None:
			shift = min(32, max(0, left - lista_box[0] - lista_box[1] - 8))
		for renderer, (x, y, w, h) in list(geometrie.items()):
			inst = getattr(renderer, "instance", None)
			if inst is None:
				continue
			if renderer in antet:
				x, y, w, h = antet[renderer]
			nx = x - shift if x >= left else x
			if actual[renderer][1][:2] != (nx, y):
				inst.move(ePoint(nx, y))
			if renderer in tehnice:
				(renderer.show if tehnic else renderer.hide)()
			if renderer in descrieri:
				bottom = max([y + h] + [geometrie[r][1] + geometrie[r][3] for r in tehnice
					if abs(geometrie[r][0] - x) <= 64 and geometrie[r][1] >= y + h])
				h = h if tehnic and not antet else bottom - y
			if actual[renderer][1][2:] != (w, h):
				inst.resize(eSize(w, h))
			if renderer in descrieri:
				layout = getattr(renderer, "_layout", None)
				if layout is not None:
					layout()
			aplicat[renderer] = (inst, (nx, y, w, h))
		self._hdsPanouSemn = (tehnic, stanga, compact, tuple((r, aplicat[r]) for r in actual), lista_box)
		self._hdsPanouRapidSemn = rapid
		self._hdsPanouMonitor = tuple(actual) if shift else tuple(dict.fromkeys(descrieri + tehnice + list(antet)))

	def hdsPuneTransponderul(self, ref):
		"""Transponder row of the chosen channel (source hdsTpAles); an error leaves the row empty, list goes on."""
		sursa = self.get("hdsTpAles")
		if sursa is None:
			return
		try:
			from Components.Converter.HdsCommon import rand_transponder_ales
			if getattr(self, "_hdsAntetPro", None):
				text = rand_transponder_ales(ref, cu_referinta=False)
			else:
				text = rand_transponder_ales(ref)
		except Exception as eroare:
			print("[ChannelSelection] transponderul canalului ales: %s" % eroare)
			text = ""
		if sursa.getText() != text:
			sursa.setText(text)

class ChannelSelectionEPG:
	def __init__(self):
		# INFO (and EPG, same action in keymap.xml) passes through infoKeyPressed, the name from OE-Alliance that theme
		# guide plugins link to (AIFury / FuryEPG: "ChannelSelection has no attribute infoKeyPressed", Wlad, 948
		# forum, TODO 16.11 FUR). Method is searched at every press, so that a link made by the plugin after opening the
		# list can be seen; without plugin, INFO opens the channel guide, as before.
		self["ChannelSelectEPGActions"] = ActionMap(["ChannelSelectEPGActions"],
			{
				"showEPGList": self.hdsTastaGhid,
			})

	def hdsTastaGhid(self):
		self.infoKeyPressed()

	def infoKeyPressed(self):
		self.showEPGList()

	def showEPGList(self):
		hdsCapLaLista(self)
		ref=self.getCurrentSelection()
		if ref:
			self.savedService = ref
			self.session.openWithCallback(self.SingleServiceEPGClosed, EPGSelection, ref, serviceChangeCB=self.changeServiceCB)

	def SingleServiceEPGClosed(self, ret=False):
		self.setCurrentSelection(self.savedService)

	def changeServiceCB(self, direction, epg):
		beg = self.getCurrentSelection()
		while True:
			if direction > 0:
				self.moveDown()
			else:
				self.moveUp()
			cur = self.getCurrentSelection()
			if cur == beg or not (cur.flags & eServiceReference.isMarker):
				break
		epg.setService(ServiceReference(self.getCurrentSelection()))

class ChannelSelectionEdit:
	def __init__(self):
		try:
			from Components import HdsReparaBuchete
			HdsReparaBuchete.inregistreaza_lista(self)
		except ImportError:
			pass
		self.entry_marked = False
		self.movemode = False
		self.bouquet_mark_edit = OFF
		self.mutableList = None
		self.__marked = [ ]
		self.saved_title = None
		self.saved_root = None

		class ChannelSelectionEditActionMap(ActionMap):
			def __init__(self, csel, contexts = [ ], actions = { }, prio=0):
				ActionMap.__init__(self, contexts, actions, prio)
				self.csel = csel

			def action(self, contexts, action):
				if action == "cancel":
					# HDSatelit: EXIT during move or edit mode only terminates the move/edit (list remains open);
					# otherwise, EXIT goes to the list (hdsTastaExit: back one level, closes in the top list)
					if self.csel.movemode or self.csel.bouquet_mark_edit != OFF:
						self.csel.handleEditCancel()
						return 1
					return 0 # fall-trough
				elif action == "ok":
					return 0 # fall-trough
				else:
					return ActionMap.action(self, contexts, action)

		self["ChannelSelectEditActions"] = ChannelSelectionEditActionMap(self, ["ChannelSelectEditActions", "OkCancelActions"],
			{
				"contextMenu": self.doContext,
			})

	def getMutableList(self, root=eServiceReference()):
		from Components import HdsReparaBuchete as R
		if R.lucreaza():
			return None
		if not self.mutableList is None:
			return self.mutableList
		serviceHandler = eServiceCenter.getInstance()
		if not root.valid():
			root=self.getRoot()
		list = root and serviceHandler.list(root)
		if list is not None:
			return list.startEdit()
		return None

	def buildBouquetID(self, str):
		tmp = str.lower()
		name = ''
		for c in tmp:
			if (c >= 'a' and c <= 'z') or (c >= '0' and c <= '9'):
				name += c
			else:
				name += '_'
		return name

	def addMarker(self, name):
		current = self.servicelist.getCurrent()
		mutableList = self.getMutableList()
		cnt = 0
		while mutableList:
			str = '1:64:%d:0:0:0:0:0:0:0::%s'%(cnt, name)
			ref = eServiceReference(str)
			if current and current.valid():
				if not mutableList.addService(ref, current):
					self.servicelist.addService(ref, True)
					mutableList.flushChanges()
					break
			elif not mutableList.addService(ref):
				self.servicelist.addService(ref, True)
				mutableList.flushChanges()
				break
			cnt+=1

	def addAlternativeServices(self):
		from Components import HdsReparaBuchete as R
		if R.lucreaza():
			return
		cur_service = ServiceReference(self.getCurrentSelection())
		root = self.getRoot()
		cur_root = root and ServiceReference(root)
		mutableBouquet = cur_root.list().startEdit()
		if mutableBouquet:
			name = cur_service.getServiceName()
			print("NAME", name)
			if self.mode == MODE_TV:
				str = '1:134:1:0:0:0:0:0:0:0:FROM BOUQUET \"alternatives.%s.tv\" ORDER BY bouquet'%(self.buildBouquetID(name))
			else:
				str = '1:134:2:0:0:0:0:0:0:0:FROM BOUQUET \"alternatives.%s.radio\" ORDER BY bouquet'%(self.buildBouquetID(name))
			new_ref = ServiceReference(str)
			if not mutableBouquet.addService(new_ref.ref, cur_service.ref):
				mutableBouquet.removeService(cur_service.ref)
				mutableBouquet.flushChanges()
				eDVBDB.getInstance().reloadBouquets()
				mutableAlternatives = new_ref.list().startEdit()
				if mutableAlternatives:
					mutableAlternatives.setListName(name)
					if mutableAlternatives.addService(cur_service.ref):
						print("add", cur_service.ref.toString(), "to new alternatives failed")
					mutableAlternatives.flushChanges()
					self.servicelist.addService(new_ref.ref, True)
					self.servicelist.removeCurrent()
					self.servicelist.moveUp()
				else:
					print("get mutable list for new created alternatives failed")
			else:
				print("add", str, "to", cur_root.getServiceName(), "failed")
		else:
			print("bouquetlist is not editable")

	def addBouquet(self, bName, services):
		from Components import HdsReparaBuchete as R
		if R.lucreaza():
			return
		serviceHandler = eServiceCenter.getInstance()
		mutableBouquetList = serviceHandler.list(self.bouquet_root).startEdit()
		if mutableBouquetList:
			if self.mode == MODE_TV:
				bName += " (TV)"
				str = '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET \"userbouquet.%s.tv\" ORDER BY bouquet'%(self.buildBouquetID(bName))
			else:
				bName += " (Radio)"
				str = '1:7:2:0:0:0:0:0:0:0:FROM BOUQUET \"userbouquet.%s.radio\" ORDER BY bouquet'%(self.buildBouquetID(bName))
			new_bouquet_ref = eServiceReference(str)
			if not mutableBouquetList.addService(new_bouquet_ref):
				mutableBouquetList.flushChanges()
				eDVBDB.getInstance().reloadBouquets()
				mutableBouquet = serviceHandler.list(new_bouquet_ref).startEdit()
				if mutableBouquet:
					mutableBouquet.setListName(bName)
					if services is not None:
						for service in services:
							if mutableBouquet.addService(service):
								print("add", service.toString(), "to new bouquet failed")
					mutableBouquet.flushChanges()
				else:
					print("get mutable list for new created bouquet failed")
				# do some voodoo to check if current_root is equal to bouquet_root
				cur_root = self.getRoot();
				str1 = cur_root and cur_root.toString()
				pos1 = str1 and str1.find("FROM BOUQUET") or -1
				pos2 = self.bouquet_rootstr.find("FROM BOUQUET")
				if pos1 != -1 and pos2 != -1 and str1[pos1:] == self.bouquet_rootstr[pos2:]:
					self.servicelist.addService(new_bouquet_ref)
			else:
				print("add", str, "to bouquets failed")
		else:
			print("bouquetlist is not editable")

	def copyCurrentToBouquetList(self):
		provider = ServiceReference(self.getCurrentSelection())
		providerName = provider.getServiceName()
		serviceHandler = eServiceCenter.getInstance()
		services = serviceHandler.list(provider.ref)
		self.addBouquet(providerName, services and services.getContent('R', True))

	def removeAlternativeServices(self):
		from Components import HdsReparaBuchete as R
		if R.lucreaza():
			return
		cur_service = ServiceReference(self.getCurrentSelection())
		root = self.getRoot()
		cur_root = root and ServiceReference(root)
		list = cur_service.list()
		first_in_alternative = list and list.getNext()
		if first_in_alternative:
			edit_root = cur_root and cur_root.list().startEdit()
			if edit_root:
				if not edit_root.addService(first_in_alternative, cur_service.ref):
					self.servicelist.addService(first_in_alternative, True)
				else:
					print("couldn't add first alternative service to current root")
			else:
				print("couldn't edit current root!!")
		else:
			print("remove empty alternative list !!")
		self.removeBouquet()
		self.servicelist.moveUp()

	def removeBouquet(self):
		from Components import HdsReparaBuchete as R
		if R.lucreaza():
			return
		if self.hdsDezleagaBuchet(sterge=True):
			return
		refstr = self.getCurrentSelection().toString()
		print("removeBouquet", refstr)
		self.bouquetNumOffsetCache = { }
		pos = refstr.find('FROM BOUQUET "')
		filename = None
		if pos != -1:
			refstr = refstr[pos+14:]
			pos = refstr.find('"')
			if pos != -1:
				directory = eEnv.resolve('${sysconfdir}/enigma2/')
				filename = directory + refstr[:pos]
				if refstr[:pos].startswith("userbouquet.hds_"):
					from Hds.DabT2.buchete import marcheaza_inainte_de_stergere
					marcheaza_inainte_de_stergere(directory, refstr[:pos])
		# HDSatelit: DVB-I list removed by user is not automatically restored (Components/HdsDvbISetari, removed list sign)
		if filename is not None:
			try:
				from Components import HdsDvbISetari
				HdsDvbISetari.scoasaDeOm(filename)
			except Exception as e:
				print("[ChannelSelection] lista DVB-I scoasa:", e)
		if not self.removeCurrentService():
			return
		try:
			if filename is not None:
				remove(filename)
		except OSError:
			print("error during remove of", filename)

#  multiple marked entry stuff ( edit mode, later multiepg selection )
	def startMarkedEdit(self, type):
		from Components import HdsReparaBuchete as R
		if R.lucreaza():
			return
		self.savedPath = self.servicePath[:]
		if type == EDIT_ALTERNATIVES:
			self.enterPath(self.getCurrentSelection())
		self.mutableList = self.getMutableList()
		# add all services from the current list to internal marked set in listboxservicecontent
		self.clearMarks() # this clears the internal marked set in the listboxservicecontent
		self.saved_title = self.getTitle()
		pos = self.saved_title.find(')')
		new_title = self.saved_title[:pos+1]
		if type == EDIT_ALTERNATIVES:
			self.bouquet_mark_edit = EDIT_ALTERNATIVES
			new_title += ' ' + _("[alternative edit]")
		else:
			self.bouquet_mark_edit = EDIT_BOUQUET
			if config.usage.multibouquet.value:
				new_title += ' ' + _("[bouquet edit]")
			else:
				new_title += ' ' + _("[favourite edit]")
		self.setTitle(new_title)
		self.__marked = self.servicelist.getRootServices()
		for x in self.__marked:
			self.servicelist.addMarked(eServiceReference(x))
		self.showAllServices()
		hdsFavReface(self)  # in edit mode the FAV key does nothing: the drawn key disappears

	def endMarkedEdit(self, abort):
		if not abort and self.mutableList is not None:
			self.bouquetNumOffsetCache = { }
			new_marked = set(self.servicelist.getMarked())
			old_marked = set(self.__marked)
			removed = old_marked - new_marked
			added = new_marked - old_marked
			changed = False
			for x in removed:
				changed = True
				self.mutableList.removeService(eServiceReference(x))
			for x in added:
				changed = True
				self.mutableList.addService(eServiceReference(x))
			if changed:
				self.mutableList.flushChanges()
		self.__marked = []
		self.clearMarks()
		self.bouquet_mark_edit = OFF
		self.mutableList = None
		self.setTitle(self.saved_title)
		self.saved_title = None
		# self.servicePath is just a reference to servicePathTv or Radio...
		# so we never ever do use the asignment operator in self.servicePath
		del self.servicePath[:] # remove all elements
		self.servicePath += self.savedPath # add saved elements
		del self.savedPath
		self.setRoot(self.servicePath[-1])
		hdsFavReface(self)

	def clearMarks(self):
		self.servicelist.clearMarks()

	def doMark(self):
		ref = self.servicelist.getCurrent()
		if self.servicelist.isMarked(ref):
			self.servicelist.removeMarked(ref)
		else:
			self.servicelist.addMarked(ref)

	def hdsDezleagaBuchet(self, sterge=False):
		"""Personal bouquets removed from Advanced remain removed, with a copy on the wire."""
		from Components import HdsReparaBuchete as R
		root, ref = self.getRoot(), self.servicelist.getCurrent()
		if root is None or ref is None or not root.valid() or not ref.valid():
			return False
		parinte = R.O._nume_rand("#SERVICE " + root.toString())
		nume = next(iter(R._trimiteri("#SERVICE " + ref.toString())), None)
		# Generated lists and alternatives keep their existing managers.
		if not nume or R._generat(nume):
			return False
		if parinte and "%" in parinte:
			parinte = R.unquote(parinte, errors="surrogateescape")
		session = self.session
		def gata(rez):
			if rez is None:
				session.open(MessageBox, R.mesaj_web(), type=MessageBox.TYPE_ERROR, timeout=15)
		try:
			pornit = parinte and R.dezleaga(parinte, nume, gata, sterge=sterge)
		except Exception:
			self.session.open(MessageBox, R.mesaj_web() or _("Nu am putut confirma schimbarea listei. Încearcă din nou."),
				type=MessageBox.TYPE_ERROR, timeout=15)
			return True
		if not pornit:
			self.session.open(MessageBox, _("Lista de canale este în lucru. Încearcă din nou peste câteva secunde."),
				type=MessageBox.TYPE_ERROR, timeout=10)
		return True

	def removeCurrentService(self):
		if self.hdsDezleagaBuchet():
			return
		ref = self.servicelist.getCurrent()
		mutableList = self.getMutableList()
		if ref.valid() and mutableList is not None:
			if not mutableList.removeService(ref):
				self.bouquetNumOffsetCache = { }
				if mutableList.flushChanges():
					return False
				self.servicelist.removeCurrent()
				return True

	def addServiceToBouquet(self, dest, service=None):
		mutableList = self.getMutableList(dest)
		if not mutableList is None:
			if service is None: #use current selected service
				service = self.servicelist.getCurrent()
			if not mutableList.addService(service):
				self.bouquetNumOffsetCache = { }
				mutableList.flushChanges()
				# do some voodoo to check if current_root is equal to dest
				cur_root = self.getRoot();
				str1 = cur_root and cur_root.toString() or -1
				str2 = dest.toString()
				pos1 = str1.find("FROM BOUQUET")
				pos2 = str2.find("FROM BOUQUET")
				if pos1 != -1 and pos2 != -1 and str1[pos1:] == str2[pos2:]:
					self.servicelist.addService(service)

	def toggleMoveMode(self):
		if self.movemode:
			if self.entry_marked:
				self.toggleMoveMarked() # unmark current entry
			self.movemode = False
			self.pathChangeDisabled = False # re-enable path change
			self.mutableList.flushChanges() # FIXME add check if changes was made
			self.mutableList = None
			self.setTitle(self.saved_title)
			self.saved_title = None
			cur_root = self.getRoot()
			if cur_root and cur_root == self.bouquet_root:
				self.bouquetNumOffsetCache = { }
		else:
			from Components import HdsReparaBuchete as R
			if R.lucreaza():
				return
			self.mutableList = self.getMutableList()
			self.movemode = True
			self.pathChangeDisabled = True # no path change allowed in movemode
			self.saved_title = self.getTitle()
			new_title = self.saved_title
			pos = self.saved_title.find(')')
			new_title = self.saved_title[:pos+1] + ' ' + _("[move mode]") + self.saved_title[pos+1:]
			self.setTitle(new_title);
		cur_root = self.getRoot()
		if self.hdsSemneLaMutare(cur_root):
			pass
		elif getattr(self, "hdsCapPornit", False) and cur_root is not None and cur_root == getattr(self, "bouquet_root", None):
			# bouquet list: while moving, it only contains bouquets from the file (extra rows are not moved), after moving
			# it shows them again (hdsRanduriBuchete)
			ales = self.getCurrentSelection()
			self.servicelist.setRoot(cur_root)
			if ales is not None and ales.valid():
				self.servicelist.setCurrent(ales)
		if getattr(self, "hdsCapPornit", False):
			# in move mode the top of the list is not used and not shown (hdsDeseneazaCapul)
			self.hdsCapInLista()
		hdsFavReface(self)  # in move mode the FAV key does nothing: the drawn key disappears

	def hdsSemneLaMutare(self, root):
		"""OE-Alliance: numbered signs of a bouquet ("-" rows added by Fast Scan) are visible in move mode (can be moved and deleted, and
		the position of each row is the one in the bouquet), otherwise not (they are counted). The list is refilled ONLY for a bouquet
		that has such signs: a list without them remains untouched. -> True when it has filled it."""
		sl = self.servicelist
		if root is None or not hasattr(sl, "setHideNumberMarker"):
			return False
		if self.movemode:
			if not self.hdsAreSemneNumerotate(root):
				return False
			self.hdsSemneAratate = True
			ascunse = False
		else:
			if not getattr(self, "hdsSemneAratate", False):
				return False
			self.hdsSemneAratate = False
			ascunse = config.usage.hide_number_markers.value
		ales = self.getCurrentSelection()
		sl.setHideNumberMarker(ascunse)
		sl.setRoot(root)
		if ales is not None and ales.valid():
			sl.setCurrent(ales)
		return True

	def hdsAreSemneNumerotate(self, root):
		"""Buchetul `root` are semne numerotate (eServiceReference.isNumberedMarker)."""
		if not (root.flags & eServiceReference.isDirectory) or "FROM BOUQUET" not in root.getPath():
			return False
		lista = eServiceCenter.getInstance().list(root)
		while lista is not None:
			s = lista.getNext()
			if not s.valid():
				return False
			if s.flags & eServiceReference.isNumberedMarker:
				return True
		return False

	def handleEditCancel(self):
		if self.movemode: #movemode active?
			self.channelSelected() # unmark
			self.toggleMoveMode() # disable move mode
		elif self.bouquet_mark_edit != OFF:
			self.endMarkedEdit(True) # abort edit mode

	def toggleMoveMarked(self):
		if self.entry_marked:
			self.servicelist.setCurrentMarked(False)
			self.entry_marked = False
		else:
			self.servicelist.setCurrentMarked(True)
			self.entry_marked = True

	def doContext(self):
		# the menu works on the chosen channel: focus first moves to the list, with the selection shown
		hdsCapLaLista(self)
		self.session.openWithCallback(self.exitContext, ChannelContextMenu, self)
		
	def exitContext(self, close = False):
		if close == ("hdsCautare",):
			self.hdsCautare()
			return
		if close == ("hdsComuta",):
			self.hdsComutaLista(False)
			return
		if close == ("hdsFavorit",):
			self.hdsFavComuta()
			return
		if close == ("hdsEditor",):
			hds_deschide_editorul(self)
			return
		if close == ("hdsBuchetNou",):
			hds_buchet_nou(self)
			return
		if close == ("hdsRedenumesteBuchet",):
			hds_redenumeste_buchet(self)
			return
		if close == ("hdsRedenumesteCanal",):
			hds_redenumeste_canal(self)
			return
		if close == ("hdsTrisRezerva",):
			from Screens.HdsTrisRezerva import deschide
			deschide(self.session)
			return
		if close == ("hdsVariante",):
			self.hdsAlegeVarianta()
			return
		if close == ("hdsArhiva",):
			# 0.7.5: a program from the archive has started (Screens/HdsIptvArhiva.py): the list closes as after a zap (cancel would only
			# go up one level in an IPTV group)
			self.revertMode = None
			self.asciiOff()
			self.close(None)
			return
		if close:
			self.cancel()

def _hdsUmplereAtomica(functie):
	"""Selection subscribers receive only the full list, with the permanent cursor."""
	from functools import wraps
	@wraps(functie)
	def umple(self, *args, **kwargs):
		inceput = time.monotonic()
		lista = self.servicelist
		precedent = getattr(lista, 'hdsFiltrareVariante', False)
		lista.hdsFiltrareVariante = True
		try:
			return functie(self, *args, **kwargs)
		finally:
			lista.hdsFiltrareVariante = precedent
			gata = time.monotonic()
			if not precedent and callable(getattr(lista, 'selectionChanged', None)):
				lista.selectionChanged()
			final = time.monotonic()
			self.hdsTimpiUmplereAtomica = ((gata-inceput)*1000, (final-gata)*1000)
			if final-inceput >= .025:
				print('[ChannelSelection] umplere atomica: lista=%.1f ms selectie=%.1f ms' % self.hdsTimpiUmplereAtomica)
	return umple


MODE_TV = 0
MODE_RADIO = 1

# type 1 = digital television service
# type 4 = nvod reference service (NYI)
# type 17 = MPEG-2 HD digital television service
# type 22 = advanced codec SD digital television
# type 24 = advanced codec SD NVOD reference service (NYI)
# type 25 = advanced codec HD digital television
# type 27 = advanced codec HD NVOD reference service (NYI)
# type 31 = HEVC digital television service (0x1F)
# type 32 = HEVC UHD digital television service (0x20)
# type 2 = digital radio sound service
# type 10 = advanced codec digital radio sound service

service_types_tv = '1:7:1:0:0:0:0:0:0:0:(type == 1) || (type == 17) || (type == 22) || (type == 25) || (type == 31) || (type == 32) || (type == 134) || (type == 195)'
service_types_radio = '1:7:2:0:0:0:0:0:0:0:(type == 2) || (type == 10)'

# HDSatelit:
# the channel list no longer opens empty. When the remembered location (config.tv.lastroot / config.radio.lastroot) is empty, no
# longer exists, or leads to a list without channels (e.g., empty Favorites after flash), the "Satellites" list opens on the
# current channel's satellite; in it, cable and terrestrial are at the top, followed by satellites from west to east.
# Decisions are the functions below, without any enigma code in them, so they can be tested on a PC
# (test_lista_canale_pornire.py).
HDS_POZ_CABLU = 0xFFFF
HDS_POZ_TERESTRU = 0xEEEE
# 'IPTV' in the satellite list, as a location: it does not come from the core (its channels are only in bouquets, Components/HdsIptvSurse.py)
HDS_POZ_IPTV = 0xFFFE
HDS_CALE_IPTV = 'hdsiptv'


def hds_numar_canale(serviceHandler, ref):
	"""HDSatelit 0.7.6 (FRZ): how many numbered channels the ref bouquet has (without folders and signs; numbered signs from Fast
	Scan are counted, as in OE-Alliance). A single list from C++ (getContent "S": references as text, second field is flags), not
	a getNext/valid/flags call on each channel: for large internet bouquets (tens of thousands of rows) the old loop held the 10
	interface thread (2136 report)."""
	try:
		from enigma import hdsNumarCanale
		n = hdsNumarCanale(ref)
		if n >= 0:
			return n
	except Exception:
		pass
	lista = serviceHandler.list(ref)
	if lista is None:
		return 0
	fara = eServiceReference.isDirectory | eServiceReference.isMarker
	numerotat = eServiceReference.isNumberedMarker
	try:
		texte = lista.getContent("S", False)
	except Exception:
		texte = None
	if texte is None:
		n = 0
		while True:
			r = lista.getNext()
			if not r.valid():
				break
			if not (r.flags & fara) or (r.flags & numerotat):
				n += 1
		return n
	n = 0
	for t in texte:
		try:
			f = int(t.split(":", 2)[1])
		except (ValueError, IndexError, AttributeError):
			f = 0
		if not (f & fara) or (f & numerotat):
			n += 1
	return n


def hds_stare_numerotare_la_zi(cache):
	"""HDSatelit 0.7.6 (LP2, TODO 15.11 11:07 (LPN)): clears the remembered numbering (ChannelSelection.bouquetNumOffsetCache:
	numbers in the list and typed digits) when bouquets have been reloaded since it was created. Bouquets are also reloaded from
	outside the list (eDVBDB.reloadBouquets from IPTV sources, channel editor, web interface, Bouquet Maker, any plugin):
	until now, numbers remained the old ones until an edit in the list or a reboot. The bouquet version is based on this
	function (version attribute, increased by the wrapper put by hds_numara_reincarcarile), and the numbering keeps the version
	with which it was created (state["version"]). It is called before any cache read: getBouquetNumOffset directly returns
	a found key, so an old key would otherwise pass. -> current version."""
	versiune = getattr(hds_stare_numerotare_la_zi, "versiune", 0)
	if cache:
		stare = cache.get(None)
		if stare is None or stare.get("versiune") != versiune:
			cache.clear()
	return versiune


# HDSatelit 0.7.6 (LP2): eDVBDB methods that change bouquets in memory: reloading and calls to the common plugin
# interface (lib/dvb/db.h: addOrUpdateBouquet, appendServicesToBouquet, removeBouquet change bouquets without reloadBouquets)
HDS_SCHIMBA_BUCHETELE = ("reloadBouquets", "loadBouquet", "addOrUpdateBouquet", "appendServicesToBouquet", "removeBouquet",
	"reloadServicelist", "loadServicelist")


def hds_numara_reincarcarile(clasa, nume=HDS_SCHIMBA_BUCHETELE):
	"""HDSatelit 0.7.6 (LP2): puts a wrapper on the eDVBDB class over every method that changes bouquets (reloadBouquets and
	plugin bouquet calls): it does the same thing (method from C++, with the same arguments and same result) and then increases
	the bouquet version (hds_stare_numerotare_la_zi). A single gate for all reloads, including those of third-party
	plugins: on the class, not on an object (eDVBDB.getInstance() gives a different Python object each time; plugins take it
	with from enigma import eDVBDB, the same class), without the 10 places in lib/python changed by hand. Each method is
	wrapped only once (_hds_lp2 sign); those missing from the core are skipped. -> names of wrapped methods."""
	puse = []
	for n in nume:
		vechi = getattr(clasa, n, None)
		if vechi is None:
			continue
		if not getattr(vechi, "_hds_lp2", False):
			setattr(clasa, n, hds_invelis_buchete(vechi, n))
		puse.append(n)
	return puse


def hds_invelis_buchete(vechi, n):
	"""HDSatelit 0.7.6 (LP2): `vechi` method (from C++) wrapped: same result, then bouquet version + 1 (even when the method
	fails). Separate function, so each wrapper keeps its own method (a function created in a loop would bind them all to the last
	one)."""
	def invelis(self, *args, **kwargs):
		try:
			return vechi(self, *args, **kwargs)
		finally:
			hds_stare_numerotare_la_zi.versiune = getattr(hds_stare_numerotare_la_zi, "versiune", 0) + 1
	invelis._hds_lp2 = True
	invelis.__name__ = n
	invelis.__doc__ = getattr(vechi, "__doc__", None)
	return invelis


try:
	hds_numara_reincarcarile(eDVBDB)
except Exception as e:
	print("[ChannelSelection] versiunea buchetelor: %r" % (e,))


# HDSatelit 0.7.6 (MIA, TODO 15.11 11:48 (LP2)): editable list methods (eServiceCenter.list(bouquet).startEdit(), iMutableServiceListPtr
# class from lib/service/iservice.h) that change the bouquet in memory on the spot, without reloadBouquets; a third-party plugin that
# adds, removes, or moves channels or bouquets this way otherwise leaves old numbers. setListName and flushChanges do not change the
# numbering. Same LP2 wrapper, on the SWIG class (enigma2 is built without -builtin, so the class is a Python class).
HDS_SCHIMBA_LISTA_EDITABILA = ("addService", "removeService", "moveService")

try:
	from enigma import iMutableServiceListPtr
	hds_numara_reincarcarile(iMutableServiceListPtr, HDS_SCHIMBA_LISTA_EDITABILA)
except Exception as e:
	print("[ChannelSelection] versiunea buchetelor, lista editabila: %r" % (e,))


def hds_stare_numerotare(cache, serviceHandler, radacina):
	"""HDSatelit 0.7.6 (FRZ, LPN): numbering state in cache (under None key): root bouquet list, how many were counted and how many
	channels they have. Recreated when missing (cache cleared) or when the root is different (TV <-> Radio on the same screen).
	0.7.6 (LP2): and when bouquets have been reloaded since then (hds_stare_numerotare_la_zi)."""
	versiune = hds_stare_numerotare_la_zi(cache)
	cheie_radacina = radacina.toString() if radacina is not None else ""
	stare = cache.get(None)
	if stare is None or stare.get("radacina") != cheie_radacina:
		buchete = []
		lista = serviceHandler.list(radacina)
		if lista is not None:
			while True:
				r = lista.getNext()
				if not r.valid():
					break
				buchete.append(r)
		stare = cache[None] = {"buchete": buchete, "i": 0, "n": 0, "radacina": cheie_radacina, "locuri": [], "versiune": versiune}
	return stare


def hds_numara_urmatorul(cache, serviceHandler, stare):
	"""HDSatelit 0.7.6 (LPN): counts the bouquet at state["i"] position and moves to the next. state["locations"][i] = how many
	channels are before the bouquet at position i (by location, not by text: the same sign can be in both TV and Radio)."""
	r = stare["buchete"][stare["i"]]
	cache.setdefault(r.toString(), stare["n"])
	stare["locuri"].append(stare["n"])
	stare["i"] += 1
	if r.flags & eServiceReference.isDirectory:
		stare["n"] += hds_numar_canale(serviceHandler, r)


def hds_numerotare_pana_la(cache, serviceHandler, radacina, tinta):
	"""HDSatelit 0.7.6 (FRZ): fills cache (ChannelSelection.bouquetNumOffsetCache: bouquet text -> how many channels are before
	it) up to the target bouquet. Bouquets are counted in order and only up to the target; where it stopped is kept in cache, under
	the None key (clearing the cache, at any edit, starts it over). A target that is not in the bouquet list gets the number
	of all channels, as before, and remains in cache (previously it was counted again at each request). 0.7.6
	(LPN): state remembers the root too; TV <-> Radio on the same screen (setModeRadio does not clear the cache) starts over on
	the new root's bouquet list (otherwise radio bouquets received the number of all TV channels)."""
	stare = hds_stare_numerotare(cache, serviceHandler, radacina)
	buchete = stare["buchete"]
	while tinta not in cache and stare["i"] < len(buchete):
		r = buchete[stare["i"]]
		text = r.toString()
		cache.setdefault(text, stare["n"])
		if text == tinta:
			break           # its channels are counted only when a bouquet after it is requested
		hds_numara_urmatorul(cache, serviceHandler, stare)
	if tinta not in cache:
		cache[tinta] = stare["n"]
	return cache[tinta]


def hds_canal_in_buchet(serviceHandler, buchet, k):
	"""HDSatelit 0.7.6 (LPN, TODO 15.11 10:03 (FRZ)): the k-th numbered channel of the bouquet, with
	InfoBarGenerics.searchNumberHelper counting (folders and signs are not counted, numbered signs from Fast Scan are), from a single
	list in C++ (getContent "S"), not with getNext/valid/flags on each channel up to the number.
	-> (reference, 0); (None, 0) when the number falls on a numbered sign (nothing starts, as in OE-Alliance); (None,
	how many channels are missing) when the bouquet has fewer."""
	lista = serviceHandler.list(buchet) if k > 0 else None
	if lista is None:
		return None, k
	fara = eServiceReference.isDirectory | eServiceReference.isMarker
	numerotat = getattr(eServiceReference, "isNumberedMarker", 256)   # the fake core of some tests does not have it
	try:
		texte = lista.getContent("S", False)
	except Exception:
		texte = None
	if texte is None:
		while True:
			r = lista.getNext()
			if not r.valid():
				return None, k
			if not (r.flags & fara) or (r.flags & numerotat):
				k -= 1
				if not k:
					return (None, 0) if r.flags & eServiceReference.isMarker else (r, 0)
	for t in texte:
		try:
			f = int(t.split(":", 2)[1])
		except (ValueError, IndexError, AttributeError):
			f = 0
		if not (f & fara) or (f & numerotat):
			k -= 1
			if not k:
				if f & eServiceReference.isMarker:
					return None, 0
				return eServiceReference(t), 0
	return None, k


def hds_canal_la_numar(cache, serviceHandler, radacina, numar):
	"""HDSatelit 0.7.6 (LPN, TODO 15.11 10:03 (FRZ)): channel with number `numar` typed on the remote control, with multiple
	bouquets (InfoBarGenerics.zapToNumber and digit window). Previously it was taken channel by channel (searchNumberHelper: getNext
	on each channel of each bouquet before the number, at each digit), like the loop in getBouquetNumOffset from FRZ. Now the
	location of each bouquet comes from the same remembered numbering (state["locations"], with hds_numerotare_pana_la: bouquets
	counted once, each from a single list, and only up to the one searched), and in the found bouquet it searches once
	(hds_canal_in_buchet).
	-> (reference or None, its bouquet or None)."""
	if numar <= 0:
		return None, None
	stare = hds_stare_numerotare(cache, serviceHandler, radacina)
	buchete, locuri = stare["buchete"], stare["locuri"]
	for i, b in enumerate(buchete):
		while stare["i"] <= i:
			hds_numara_urmatorul(cache, serviceHandler, stare)
		if not (b.flags & eServiceReference.isDirectory):
			continue
		inainte = locuri[i]
		dupa = locuri[i + 1] if i + 1 < len(locuri) else stare["n"]
		if numar <= inainte:
			return None, None
		if numar <= dupa:
			ref, _rest = hds_canal_in_buchet(serviceHandler, b, numar - inainte)
			return ref, b
	return None, None


def hds_e_dosar_iptv(cale):
	"""Path of a folder from 'IPTV': its root or a provider group."""
	return 'FROM BOUQUET' in (cale or "") and HDS_CALE_IPTV in cale


# locations added by extensions (Components/HdsLocuriLista.py), after IPTV: 0xFF00, 0xFF01, ... in registry order
HDS_POZ_LOC = 0xFF00
HDS_LOCURI_MAX = 0xFE


def hds_e_poz_loc(poz):
	return HDS_POZ_LOC <= poz < HDS_POZ_LOC + HDS_LOCURI_MAX


def hds_e_dosar_loc(cale):
	"""Path of a folder of a location added by an extension: its root or a group."""
	if 'FROM BOUQUET' not in (cale or ""):
		return False
	try:
		from Components import HdsLocuriLista as L
		return L.locDosar(cale) is not None
	except Exception as e:
		print("[ChannelSelection] locurile extensiilor: %s" % e)
		return False


def hds_cheie_satelit(poz):
	"""Location of a row in the "Satellites" list by its position (namespace >> 16, without sign): cable first, then
	terrestrial, then IPTV, then satellites by position, as in the core (west as negative: 30,0W, ..., 0,8W, 4,8E, ..., 42,0E)."""
	if poz == HDS_POZ_CABLU:
		return (0, 0)
	if poz == HDS_POZ_TERESTRU:
		return (1, 0)
	if poz == HDS_POZ_IPTV:
		return (1, 1)
	if hds_e_poz_loc(poz):
		return (1, 2 + poz - HDS_POZ_LOC)
	if poz > 1800:
		poz -= 3600
	return (2, poz)


def hds_ordoneaza_sateliti(intrari):
	"""entries: [(pos, row)] in the order given by the core -> rows in the order of the "Satellites" list. Sorting is stable,
	so "Channels / Providers / New" of the same location remain together and in the same order."""
	return [rand for poz, rand in sorted(intrari, key=lambda x: hds_cheie_satelit(x[0]))]


def hds_lista_are_canale(serviceHandler, ref, adancime=1):
	"""True if the list given by ref has at least one channel (service, not marker and not folder). A folder (bouquet, satellite)
	opens at most `adancime` levels. It stops at the first channel found, so even on "All" (17.000 of channels) it only
	reads the beginning of the list."""
	if ref is None or not ref.valid():
		return False
	cale = ref.getPath()
	if "FROM" in cale and not ("BOUQUET" in cale or "SATELLITES" in cale or "PROVIDERS" in cale):
		# eDVBDB::startQuery stops enigma2 (eFatal) on a request it does not know
		return False
	lista = serviceHandler.list(ref)
	if lista is None:
		return False
	while True:
		s = lista.getNext()
		if not s.valid():
			return False
		if s.flags & eServiceReference.isMarker:
			continue
		if s.flags & eServiceReference.isDirectory:
			if adancime > 0 and hds_lista_are_canale(serviceHandler, s, adancime - 1):
				return True
			continue
		return True


def hds_cale_de_pornire(locul, are_canale):
	"""location: text from config.tv.lastroot / config.radio.lastroot (references separated by ';'). -> references
	(text) to be rebuilt, or None when the list would open empty: empty location, location that no longer exists, or list
	without channels. are_canale(ref_text) says if the list at the end of the path has anything to show."""
	cale = [x for x in (locul or "").split(";") if x != ""]
	if not cale or not are_canale(cale[-1]):
		return None
	return cale


# HDSatelit: the "Satellites" list is a single list by groups. The first row
# opens (or closes) all groups; each location (cable, terrestrial, then satellites from west to east) has a header row,
# closed ("+") or open ("−"), with the number of channels; under an open header are the channels of the location, in order by
# the name of its folder. At each opening of the list, only the current channel's location is open, with the cursor on the channel;
# search (HdsCautareCanale) searches in all channels, regardless of which are open. The header is the "Channels" folder of the
# location, with the name changed; providers and new channels of the location no longer have a row here (Providers has the yellow
# key). Interface fonts do not have triangles, but have "+" and "−" (U+2212). Decisions without enigma code below are tested on PC
# (test_lista_sateliti.py).
HDS_SEMN_INCHIS = "+"
HDS_SEMN_DESCHIS = u"\u2212"
# first row of the satellite list: a marker with a name (it is not entered and the core never reads it as a list)
HDS_REF_TOATE = "1:64:0:0:0:0:0:0:0:0:"
# PRF0212C: after this much time from list creation, its root is put to sleep (ChannelSelection.hdsPregatesteLista): after API,
# channel index (~150 s on .129) and IPTV guide from copy; at 60 s it fell into the startup window (API3 87 s versus 66)
HDS_PREGATIRE_LISTA_MS = 300000
# row of a position with only radio in the TV list: also a marker with a name, one per position (it is not entered)
HDS_REF_NUMAI_RADIO = "1:64:%X:0:0:0:0:0:0:0:"
HDS_LAMEDB = "/etc/enigma2/lamedb"


def hds_text_antet(nume, n, deschis, text_numar, neprins=False):
	"""Name of the header row of a location: status sign, location name and how many channels it has; at a position
	whose channels came from another list and on which this receiver has never received a signal
	(Components/HdsIstoricSemnal.aduse_fara_semnal), a short sign at the end."""
	if n is None:  # a location that does not know how many channels it has (list is filled folder by folder)
		return u"%s %s" % (HDS_SEMN_DESCHIS if deschis else HDS_SEMN_INCHIS, nume)
	text = u"%s %s \u00b7 %s" % (HDS_SEMN_DESCHIS if deschis else HDS_SEMN_INCHIS, nume, text_numar(n))
	return text + u" \u00b7 " + _("din altă listă, fără semnal aici") if neprins else text


def hds_locuri_numai_radio(pozitii_tv, numere_radio):
	"""Satellite positions with radio stations and without any TV channel, in the order of the 'Satellites' list -> [(position, how
	many stations)]. The TV list would not show them at all (the core puts a position in the list only if it has a service of the list
	type), and the user would think the scan found nothing there."""
	return sorted(((poz, n) for poz, n in numere_radio.items() if n and poz < 3600 and poz not in pozitii_tv),
		key=lambda x: hds_cheie_satelit(x[0]))


def hds_text_numai_radio(nume, n):
	"""Row text: position, 'only radio' and how many stations."""
	try:
		from Components.HdsIndexCanale import ngettext as plural
	except ImportError:
		plural = lambda unu, multe, k: unu if k == 1 else multe
	return _("%(loc)s · numai radio, %(numar)s") % {"loc": nume, "numar": plural("%d post", "%d posturi", n) % n}


def hds_pozitii_neprinse(pozitii):
	"""Among the given locations (namespace >> 16, without sign), satellite positions brought from another list (import,
	default lists) on which this receiver has never received a signal. Positions scanned here, those with unknown
	origin and unread history are not signed (nothing is signed out of ignorance)."""
	try:
		from Components import HdsIstoricSemnal
		return HdsIstoricSemnal.aduse_fara_semnal(pozitii)
	except Exception as e:
		print("[ChannelSelection] istoricul semnalului: %s" % e)
		return set()


def hds_poz_din_text(text):
	"""Location (namespace >> 16, without sign) from the text of a DVB reference (toString), or None."""
	parti = (text or "").split(":")
	if len(parti) < 7:
		return None
	try:
		return int(parti[6] or "0", 16) >> 16
	except ValueError:
		return None


def hds_fara_nume(sc, ref):
	"""DVB service has no name in lamedb: eDVBService::getName then gives "(...)"."""
	info = sc.info(ref)
	return info is not None and info.getName(ref) == "(...)"


def hds_numara_pe_pozitii(texte):
	"""[references as text] -> {location: how many channels}: number on closed headers, from a single request to the core."""
	numere = {}
	for t in texte:
		poz = hds_poz_din_text(t)
		if poz is not None:
			numere[poz] = numere.get(poz, 0) + 1
	return numere


def hds_pas_in_bloc(i, prim, ultim, directie):
	"""Row after (direction > 0) or before i in the channel block [first, last] of an open location, with
	wrap-around (P+ / P- remain in the channel's satellite); None when i is not in the block."""
	if prim > ultim or not prim <= i <= ultim:
		return None
	if directie > 0:
		return prim if i >= ultim else i + 1
	return ultim if i <= prim else i - 1


def hds_antet_vecin(antete, i, directie):
	"""CH+ / CH- in the satellite list: header after / before row i (header indices, ascending), with
	wrap-around; None without headers."""
	if not antete:
		return None
	if directie > 0:
		for a in antete:
			if a > i:
				return a
		return antete[0]
	for a in reversed(antete):
		if a < i:
			return a
	return antete[-1]


def hds_trece_peste_capat(index_inainte, index_dupa):
	"""LEFT / RIGHT in the list, after the page moved by the list: the list moves to the other end only when the cursor
	had nowhere else to go (it was already on the first / last selectable row). 0.7.7 (BQT, Ozgur e-mail 6509): on the
	last page, and in a single-page list (bouquet list in Favorites), RIGHT first goes to the last row (elistbox.cpp:
	pageDown over the end = moveToEnd) and only the next press to the beginning; LEFT first to the first row, then to
	the last, as in other images. Until 0.7.6 the transition happened when the page on the screen remained the same,
	so RIGHT skipped the last row directly to the beginning."""
	return index_inainte == index_dupa


def hds_e_loc_de_satelit(cale):
	"""Path of a folder belonging to a location in "Satellites" (channels, providers or new channels of a satellite):
	a location remembered from before the group list is now opened in the group list. A network list (in operator
	number order, Components/HdsRetele.py) is not a location: it reopens itself."""
	if HdsRetele is not None and HdsRetele.e_cale_de_retea(cale):
		return False
	return "satellitePosition ==" in (cale or "")


# 'Providers' and 'New' rows of a location in 'Satellites' (config.usage.hds_lista_furnizori_nou setting), in their order under
# the header
HDS_FURNIZORI = "furnizori"
HDS_NOU = "nou"
HDS_ORDINE_EXTRA = (HDS_FURNIZORI, HDS_NOU)


def hds_fel_extra(cale):
	"""Type of a folder from the 'FROM SATELLITES' core list: HDS_FURNIZORI (location providers), HDS_NOU (location new
	channels) or None ('Channels' folder, which becomes the location header)."""
	cale = cale or ""
	if "FROM PROVIDER" in cale:
		return HDS_FURNIZORI
	if ("flags == %d" % FLAG_SERVICE_NEW_FOUND) in cale:
		return HDS_NOU
	return None


def hds_randuri_extra(extra):
	"""[(type, folder)] of a location -> same, first providers, then new channels (one of each)."""
	rez = []
	for fel in HDS_ORDINE_EXTRA:
		for f, dosar in extra:
			if f == fel:
				rez.append((f, dosar))
				break
	return rez


def hds_nume_extra(nume_loc, fel):
	"""Row name: '19,2°E Astra 1N - Providers' / '... - New' (same texts as the previous list)."""
	return u"%s - %s" % (nume_loc, _("Providers") if fel == HDS_FURNIZORI else _("New"))


_hds_numere = {}


def hds_semnatura_lamedb(cale=HDS_LAMEDB):
	try:
		st = os.stat(cale)
		return (st.st_mtime, st.st_size)
	except OSError:
		return None


def hds_uita_numerele():
	_hds_numere.clear()


def hds_flux_cazut():
	"""The internet station that is currently playing has dropped (Screens/HdsEcranRadio.py, laEroareFlux): OK on it must start it again."""
	try:
		from Screens.InfoBar import InfoBar
		return bool(getattr(getattr(InfoBar.instance, "hdsRadio", None), "flux_cazut", False))
	except Exception:
		return False


def hds_ecran_radio_dupa_ok():
	"""OK on a station in the list: the radio screen of the bar (Screens/HdsEcranRadio.py, okDinLista) is shown full-screen if a radio
	station is playing, and if it had been hidden with EXIT. A TV channel does not change it. Without the bar or without the radio
	screen it does nothing."""
	try:
		from Screens.InfoBar import InfoBar
		leg = getattr(InfoBar.instance, "hdsRadio", None)
		if leg is not None:
			leg.okDinLista()
	except Exception as e:
		print("[ChannelSelection] ecranul radio dupa OK: %s" % e)


def hds_cere_pin(ref):
	"""True when starting `ref` asks for the parental PIN: not a refusal, the window waits for the list or the guide to close."""
	try:
		from Components.ParentalControl import parentalControl
		return bool(parentalControl.cerePin(ref))
	except (ImportError, AttributeError):
		return False


def hds_inlocuit_de_varianta(canal, acum):
	"""The current program is the backup version started in place of the channel (Components/HdsDvbIRezerva.inlocuitDe)."""
	try:
		import sys
		R = sys.modules.get("Components.HdsDvbIRezerva")
		if R is None:
			return False
		inlocuit = R.inlocuitDe(canal.toString())
		return bool(inlocuit) and R.acelasi(inlocuit, acum.toString())
	except Exception as e:
		print("[ChannelSelection] varianta pornita de rezerva: %s" % e)
		return False


def hds_editor_disponibil():
	"""The channel editor (Screens/HdsEditorCanale.py, with the common part Components/HdsEditorCanale.py) is in the image."""
	try:
		from Screens import HdsEditorCanaleLegatura
		return HdsEditorCanaleLegatura.disponibil()
	except Exception as e:
		print("[ChannelSelection] editorul de canale lipseste: %s" % e)
		return False


def hds_deschide_editorul(csel):
	"""Channel editor over the list, on the current bouquet and channel (TV or radio list). After saving, the list is rebuilt in
	the same position (the common part also rebuilds the infobar list)."""
	try:
		from Screens.HdsEditorCanale import HdsEditorCanale
	except Exception as e:
		print("[ChannelSelection] editorul de canale: %s" % e)
		return
	root = csel.getRoot()
	cur = csel.getCurrentSelection()

	def inchis(salvat=False):
		if salvat:
			try:
				r = csel.getRoot()
				if r is not None and r.valid():
					csel.setRoot(r)
			except Exception as e:
				print("[ChannelSelection] lista dupa editor: %s" % e)
	csel.session.openWithCallback(inchis, HdsEditorCanale, radio=csel.mode == MODE_RADIO,
		buchetRef=root.toString() if root is not None and root.valid() else None,
		canalRef=cur.toString() if cur is not None and cur.valid() else None)


def hds_buchet_nou(csel):
	"""“Create new bouquet” (TODO 1904): channel editor directly on filters; after saving, the bouquet list is rebuilt, with the
	cursor on the new bouquet (its file is provided by the editor, in buchetCreat)."""
	try:
		from Screens.HdsEditorCanale import HdsEditorCanale
	except Exception as e:
		print("[ChannelSelection] editorul de canale: %s" % e)
		return
	editor = []

	def inchis(salvat=False):
		if not salvat:
			return
		try:
			r = csel.getRoot()
			if r is not None and r.valid():
				csel.setRoot(r)
			fisier = getattr(editor[0], "buchetCreat", None) if editor else None
			if fisier:
				csel.setCurrentSelection(eServiceReference('1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % (
					2 if fisier.endswith(".radio") else 1, fisier)))
		except Exception as e:
			print("[ChannelSelection] lista buchetelor dupa buchetul nou: %s" % e)
	dlg = csel.session.openWithCallback(inchis, HdsEditorCanale, radio=csel.mode == MODE_RADIO, buchetNou=True)
	editor.append(dlg)


def hds_buchet_de_redenumit(ref):
	"""The bouquet file of the item under the cursor in the bouquet list (userbouquet.x.tv), or "" (not a file-based bouquet:
	rows added by the image, satellites, providers, automatically rebuilt bouquets). Components/HdsRedenumireBuchet."""
	try:
		if ref is None or not ref.valid() or not ref.flags & eServiceReference.isDirectory:
			return ""
		from Components.HdsRedenumireBuchet import fisier_din_ref, automat
		fisier = fisier_din_ref(ref.toString())
		# a bouquet rebuilt by another module (DAB+ / DVB-T2, DVB-I, last scan) would lose its name: no entry
		return fisier if fisier and not automat(fisier) else ""
	except Exception as e:
		print("[ChannelSelection] buchetul de redenumit: %s" % e)
		return ""


def hds_redenumeste_buchet(csel):
	"""MENU > Rename bouquet in the bouquet list (0.7.6, RBC): keyboard with the current name, then the same
	renaming as the channel editor (Components/HdsRedenumireBuchet.rename: backup, writing, reloading
	bouquets). The list remains on the same bouquet (the file does not change, only the name); only an error
	(list opened in the web interface, for example) is shown in a window."""
	ref = csel.getCurrentSelection()
	fisier = hds_buchet_de_redenumit(ref)
	if not fisier:
		return
	try:
		info = eServiceCenter.getInstance().info(ref)
		vechi = (info.getName(ref) if info is not None else "") or ""
	except Exception:
		vechi = ""
	from Screens.VirtualKeyBoard import VirtualKeyBoard

	def reface(*a):
		try:
			r = csel.getRoot()
			if r is not None and r.valid():
				csel.setRoot(r)
			csel.setCurrentSelection(ref)
		except Exception as e:
			print("[ChannelSelection] lista dupa redenumire: %s" % e)

	def eroare(text):
		reface()
		csel.session.open(MessageBox, text or _("Buchetul nu s-a putut schimba."), MessageBox.TYPE_ERROR, timeout=10)

	def numeNou(nume=None):
		nume = (nume or "").strip()
		if not nume or nume == vechi:
			return
		from Components.HdsRedenumireBuchet import redenumeste
		redenumeste(fisier, nume, reface, eroare)
	csel.session.openWithCallback(numeNou, VirtualKeyBoard, title=_("Numele nou"), text=vechi)


def hds_redenumeste_canal(csel):
	"""MENU > Rename channel (0.8.0, FX1): the keyboard with the current name, then the editor's rename
	(Components/HdsRedenumireCanal.rename): in a user bouquet only there, elsewhere in the receiver list. The list
	stays on the same channel; only an error (the editor busy in the web interface, for instance) opens a window."""
	ref = csel.getCurrentSelection()
	if ref is None or not ref.valid() or ref.flags & (eServiceReference.isDirectory | eServiceReference.isMarker):
		return
	try:
		info = eServiceCenter.getInstance().info(ref)
		vechi = (info.getName(ref) if info is not None else "") or ""
	except Exception:
		vechi = ""
	# DVB emphasis marks (0x86, 0x87) in broadcaster names are not part of the name the person edits
	vechi = vechi.replace(u"\u0086", u"").replace(u"\u0087", u"")
	try:
		radacina = csel.getRoot()
		radacina = radacina.toString() if radacina is not None else ""
	except Exception:
		radacina = ""
	from Screens.VirtualKeyBoard import VirtualKeyBoard

	def reface(*a):
		try:
			r = csel.getRoot()
			if r is not None and r.valid():
				csel.setRoot(r)
			csel.setCurrentSelection(ref)
		except Exception as e:
			print("[ChannelSelection] lista dupa redenumirea canalului: %s" % e)

	def eroare(text):
		reface()
		csel.session.open(MessageBox, text or _("Canalul nu s-a putut redenumi."), MessageBox.TYPE_ERROR, timeout=10)

	def numeNou(nume=None):
		nume = (nume or "").strip()
		if not nume or nume == vechi:
			return
		from Components.HdsRedenumireCanal import redenumeste
		redenumeste(ref.toString(), radacina, nume, reface, eroare)
	csel.session.openWithCallback(numeNou, VirtualKeyBoard, title=_("Numele nou"), text=vechi)


def hds_dupa_inchidere(functie):
	"""function(infobar) immediately after the bar returns to the front, after the channel list closes. The TV list and radio
	list (with “separate radio mode” off) are different screens, opened by the bar (InfoBar.showTv / showRadio); one list does
	not open the other directly, so that EXIT from the second one still leads
	to the bar. The function is placed FIRST in InfoBar.onExecBegin, only once: Screen.execBegin stops the sequence after
	the first screen opened from it, and other bar functions might open one (e.g., a pending message, like a zap error);
	onFirstExecBegin runs only after them and would be lost. The message remains pending and is shown upon returning to the
	bar. -> False without bar."""
	try:
		from Screens.InfoBar import InfoBar
	except ImportError:
		return False
	infobar = InfoBar.instance
	if infobar is None:
		return False
	cerut = time.time()

	def dupa():
		try:
			infobar.onExecBegin.remove(dupa)
		except ValueError:
			pass
		# only on the current return; the bar returning to the front much later (the list was not exactly above it) does not
		# open anything anymore
		if abs(time.time() - cerut) < 3:
			functie(infobar)
	infobar.onExecBegin.insert(0, dupa)
	return True


class HdsTacutActionMap(ActionMap):
	"""ActionMap without the “action -> ...” row from the log: the list head map (priority -1) sees every arrow
	and every repetition before the list and leaves most of them to the list (returns 0); a row in the log for each
	would just be noise on eMMC. Unknown action is still written."""
	def action(self, context, action):
		if action in self.actions:
			res = self.actions[action]()
			if res is not None:
				return res
			return 1
		print("unknown action %s/%s! typo in keymap?" % (context, action))
		return 0


# the head row on which the next list opens: TAB when switched to it from the other list's tab (only
# once, at most a few seconds after the request)
_hds_cap_urmator = [None, 0.0]


def hds_cap_urmator_pune(rand):
	_hds_cap_urmator[0] = rand
	_hds_cap_urmator[1] = time.time()


def hds_cap_urmator_ia():
	rand, cand = _hds_cap_urmator
	_hds_cap_urmator[0] = None
	if rand is not None and abs(time.time() - cand) < 5:
		return rand
	return None

def hdsCapLaLista(ecran):
	"""Keys that work on the channel selected in the list (MENU, INFO, EPG, digits, markers): with focus in the list head, the
	selection is off, so focus first moves to the list, so the user sees the channel the key is working on."""
	cap = getattr(ecran, "hdsCap", None)
	if getattr(ecran, "hdsCapPornit", False) and cap is not None and cap.focus is not HdsCapLista.LISTA:
		ecran.hdsCapInLista()


def hdsFavReface(ecran):
	"""FAV key drawn at the bottom of the list, according to the current state (selected channel, move, edit); nothing without Favorites."""
	if getattr(ecran, "hdsFavPornit", False):
		ecran.hdsFavEticheta()


# number of pills in the group row at the list head (Components/HdsCapLista.GRUPE_LISTEI)
HDS_CAP_GRUPE = 5


def hdsEtichetaBuchete():
	"""Text of the blue key (showFavourites) and its pill at the list head. With multiple bouquets, the key opens the list
	of all bouquets, so "Bouquets" (own text); with a single bouquet, it opens the Favorites bouquet itself, so its name. The
	translation of "Favourites" remains that of the bouquet, it does not change here."""
	return _("Buchete") if config.usage.multibouquet.value else _("Favourites")


class ChannelSelectionBase(ListaCuVideo, Screen):
	hdsListeOptionale = ("epglist",)

	def hdsPregatesteComponenteTema(self, nume):
		cerute = set(nume).intersection(("epglist", "searchchar"))
		proprii = getattr(self, "_hdsComponenteTema", None)
		if proprii is None and not cerute:
			return
		if proprii is None:
			proprii = self._hdsComponenteTema = {}
		for cheie, componenta in list(proprii.items()):
			if cheie not in cerute or self.get(cheie) is not componenta:
				if componenta.instance is not None:
					componenta.GUIdelete()
				componenta.destroy()
				if self.get(cheie) is componenta:
					del self[cheie]
				del proprii[cheie]
		if cerute:
			from Components.HdsPanouGhidTema import ListaGhidTema, LiteraCautareTema
			for cheie, fabrica in (("epglist", ListaGhidTema), ("searchchar", LiteraCautareTema)):
				if cheie in cerute and cheie not in self:
					componenta = self[cheie] = proprii[cheie] = fabrica()
					if cheie == "epglist":
						componenta.setService(self.getCurrentSelection())

	def hdsLiteraTema(self, litera):
		componenta = getattr(self, "_hdsComponenteTema", {}).get("searchchar")
		if componenta is not None:
			componenta.alege(litera)
	# name requested by plugins: zap in the PiP window
	dopipzap = False

	def setTitle(self, title, showPath=True):
		Screen.setTitle(self, title, showPath)
		sursa = self.get("screen_path")
		if sursa is not None:
			nume = []
			if showPath:
				for ref in (getattr(self, "servicePath", None) or ())[-12:]:
					try:
						text = self.getServiceName(ref)
					except Exception:
						continue
					if text and (not nume or text != nume[-1]):
						nume.append(text)
			sursa.setText(" / ".join(nume))

	def __init__(self, session):
		Screen.__init__(self, session)
		self["screen_path"] = StaticText("")
		self.setTitle(_("Channel Selection"))

		self["key_red"] = Button(_("All"))
		self["key_green"] = Button(_("Satellites"))
		self["key_yellow"] = Button(_("Provider"))
		self["key_blue"] = Button(hdsEtichetaBuchete())
		# HDSatelit: channel search (Screens/HdsCautareCanale.py), in the bottom bar of the HDSatelit skin
		self["key_text"] = StaticText("TEXT  " + _("Căutare") if
			sens_tasta("channel_list", "text", config=config) == "search_channels" else "")
		self["HdsCautareActions"] = ActionMap(["HdsCautareActions"],
			{
				"cautare": self.hdsCautareTasta,
			})

		self["list"] = ServiceList()
		self.servicelist = self["list"]

		self.numericalTextInput = NumericalTextInput()
		self.numericalTextInput.setUseableChars('1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ')

		self.servicePathTV = [ ]
		self.servicePathRadio = [ ]
		self.servicePath = [ ]
		self.rootChanged = False

		self.mode = MODE_TV

		self.pathChangeDisabled = False

		self.bouquetNumOffsetCache = { }

		# HDSatelit: "Satellites" list by groups (hdsUmpleSateliti). hdsIntrariSateliti:
		# [(location, header)] from the last fill; hdsBlocuri: [(location, header row, first channel, last channel)];
		# hdsDeschise: opened locations; hdsProaspata: the list closed since last use, so at the next one (opening or arrows
		# and P+/P- on the bar) only the current channel's location (hdsNormalizeaza) is opened again
		self.hdsIntrariSateliti = [ ]
		self.hdsIntrariFluxuri = { }
		self.hdsBlocuri = [ ]
		self.hdsDeschise = set()
		self.hdsRandToate = None
		self.hdsRanduriRadio = [ ]
		self.hdsSemnUmplere = None
		self.hdsProaspata = True

		# list head (hdsPornesteCapul): off until started by one of the image's lists
		self.hdsCapPornit = False
		self.hdsCapVazut = False
		self.hdsComutare = False
		# Favorites in one press (hdsPornesteFavorite): only the image's TV list and radio list
		self.hdsFavPornit = False
		# a network's list (hdsReteaLaZi): hdsGeneratieRetea = version of the network file at fill time; while the list
		# is in front, the file is checked at every HDS_VEGHE_RETEA_MS (a new scan, a manually placed file)
		self.hdsGeneratieRetea = None
		self.hdsGeneratieBuchet = getattr(hds_stare_numerotare_la_zi, "versiune", 0)
		self.hdsCeasRetea = eTimer()
		self.hdsCeasRetea.callback.append(self.hdsVegheRetea)
		self.onExecBegin.append(self.hdsPornesteVeghea)

		self["ChannelSelectBaseActions"] = NumberActionMap(["ChannelSelectBaseActions", "NumberActions", "InputAsciiActions"],
			{
				"showFavourites": self.showFavourites,
				"showAllServices": self.showAllServices,
				"showProviders": self.showProviders,
				"showSatellites": self.showSatellites,
				"nextBouquet": self.nextBouquet,
				"prevBouquet": self.prevBouquet,
				"nextMarker": self.nextMarker,
				"prevMarker": self.prevMarker,
				"gotAsciiCode": self.keyAsciiCode,
				"1": self.keyNumberGlobal,
				"2": self.keyNumberGlobal,
				"3": self.keyNumberGlobal,
				"4": self.keyNumberGlobal,
				"5": self.keyNumberGlobal,
				"6": self.keyNumberGlobal,
				"7": self.keyNumberGlobal,
				"8": self.keyNumberGlobal,
				"9": self.keyNumberGlobal,
				"0": self.keyNumber0
			})
		self.recallBouquetMode()

	def getBouquetNumOffset(self, bouquet):
		if getattr(config.usage, "alternative_number_mode", None) and config.usage.alternative_number_mode.value:
			return 0
		# without group (empty list, scan in progress): display plugins, like VFDControl, still request the number
		if bouquet is None or not config.usage.multibouquet.value:
			return 0
		# groups of a location added by an extension: numbers start from 1, like on the radio screen
		if hds_e_dosar_loc(bouquet.getPath()):
			return 0
		str = bouquet.toString()
		# 0.7.6 (LP2): numbers created before a bouquet reload (and from outside the list) are no longer given
		hds_stare_numerotare_la_zi(self.bouquetNumOffsetCache)
		if str not in self.bouquetNumOffsetCache:
			# HDSatelit 0.7.6 (FRZ, report 2136, SF8008 0.7.5, TODO 15.11 08:55): the interface thread stayed 10,2 s here at a key;
			# bouquets are counted only up to the requested one (the rest in subsequent requests, from where it left off), each from a
			# single list (hds_numar_canale), and a group that is not in the bouquet list (sub-bouquet, user groups) is also remembered
			hds_numerotare_pana_la(self.bouquetNumOffsetCache, eServiceCenter.getInstance(), self.bouquet_root, str)
		return self.bouquetNumOffsetCache.get(str, 0)

	def hdsCanalLaNumar(self, numar):
		"""HDSatelit 0.7.6 (LPN, TODO 15.11 10:03 (FRZ)): the channel with the number typed on the remote control and its bouquet,
		for InfoBarGenerics.zapToNumber and the digit window (hdsCanalDupaNumar), with numbering from bouquetNumOffsetCache (same as
		the numbers in the list). -> (reference or None, bouquet or None)."""
		serviceHandler = eServiceCenter.getInstance()
		if getattr(config.usage, "alternative_number_mode", None) and config.usage.alternative_number_mode.value:
			root = self.getRoot()
			if root is None:
				return None, None
			ref, _rest = hds_canal_in_buchet(serviceHandler, root, numar)
			return ref, root
		if not config.usage.multibouquet.value:
			ref, _rest = hds_canal_in_buchet(serviceHandler, self.bouquet_root, numar)
			return ref, self.bouquet_root
		return hds_canal_la_numar(self.bouquetNumOffsetCache, serviceHandler, self.bouquet_root, numar)

	def recallBouquetMode(self):
		if self.mode == MODE_TV:
			self.service_types = service_types_tv
			if config.usage.multibouquet.value:
				self.bouquet_rootstr = '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.tv" ORDER BY bouquet'
			else:
				self.bouquet_rootstr = '%s FROM BOUQUET "userbouquet.favourites.tv" ORDER BY bouquet'%(self.service_types)
		else:
			self.service_types = service_types_radio
			if config.usage.multibouquet.value:
				self.bouquet_rootstr = '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.radio" ORDER BY bouquet'
			else:
				self.bouquet_rootstr = '%s FROM BOUQUET "userbouquet.favourites.radio" ORDER BY bouquet'%(self.service_types)
		self.bouquet_root = eServiceReference(self.bouquet_rootstr)

	def hdsBucheteVizibile(self):
		"""After recovering visibility, Favorites shows the tab root; the rest of the locations remain."""
		root = self.getRoot()
		self.recallBouquetMode()
		if "key_blue" in self:
			self["key_blue"].setText(hdsEtichetaBuchete())
		self.hdsCapDesenat = None
		if getattr(self, "hdsCapVazut", False):
			self.hdsDeseneazaCapul()
		implicit = 'FROM BOUQUET "userbouquet.favourites.%s"' % ("tv" if self.mode == MODE_TV else "radio")
		if root is not None and implicit in root.getPath():
			self.clearPath()
			self.enterPath(self.bouquet_root)
			self.startRoot = None
			return True
		return False

	def setTvMode(self):
		self.mode = MODE_TV
		self.servicePath = self.servicePathTV
		self.recallBouquetMode()
		title = self.getTitle()
		pos = title.find(" (")
		if pos != -1:
			title = title[:pos]
		title += " (TV)"
		self.setTitle(title)
		if self.hdsCapPornit:
			self.hdsDeseneazaCapul()

	def setRadioMode(self):
		self.mode = MODE_RADIO
		self.servicePath = self.servicePathRadio
		self.recallBouquetMode()
		title = self.getTitle()
		pos = title.find(" (")
		if pos != -1:
			title = title[:pos]
		title += " (Radio)"
		self.setTitle(title)
		if self.hdsCapPornit:
			self.hdsDeseneazaCapul()

	def setRoot(self, root, justSet=False):
		path = root.getPath()
		inBouquetRootList = path.find('FROM BOUQUET "bouquets.') != -1 #FIXME HACK
		pos = path.find('FROM BOUQUET')
		isBouquet = (pos != -1) and (root.flags & eServiceReference.isDirectory)
		# network file version BEFORE filling (and when the network is no longer in the file: it may return)
		self.hdsGeneratieRetea = self.hdsGeneratieRetelei(root)
		retea = self.hdsReteaRadacinii(root)
		self.hdsNumereRetea = {}
		if retea is not None:
			# HDSatelit: a network's list (operator cable): channels in operator number order, with its number in the
			# number column; the kernel does not know the order, so the list is filled here (hdsUmpleRetea)
			self.servicelist.setMode(ServiceList.MODE_FAVOURITES)
			self.servicelist.setNumberOffset(0)
			self.servicelist.setRoot(root, True)
			self.hdsUmpleRetea(retea)
		else:
			if hasattr(self.servicelist, "hdsNumereOperator"):
				self.servicelist.hdsNumereOperator(None)
			if not inBouquetRootList and isBouquet:
				self.servicelist.setMode(ServiceList.MODE_FAVOURITES)
				self.servicelist.setNumberOffset(self.getBouquetNumOffset(root))
			else:
				self.servicelist.setMode(ServiceList.MODE_NORMAL)
			self.servicelist.setRoot(root, justSet)
		self.rootChanged = True
		self.buildTitleString()
		self.hdsPuneListaGoala(root)
		if getattr(self, "hdsCapPornit", False) and not self.hdsComutare:
			# another list (colored keys, FAV, CH+/-, entering a folder): the cursor is in it again
			self.hdsCapInLista()

	def removeModeStr(self, str):
		if self.mode == MODE_TV:
			pos = str.find(' (TV)')
		else:
			pos = str.find(' (Radio)')
		if pos != -1:
			return str[:pos]
		return str

	def getServiceName(self, ref):
		# HDSatelit: a network's list has the network name from the signal (title: "Satellites/Cable Targu Jiu")
		retea = self.hdsReteaRadacinii(ref)
		if retea is not None:
			r = HdsRetele.retea(retea)
			return (r or {}).get("nume") or ref.getName() or _("Cable")
		# HDSatelit: an unnamed root that is not a bouquet (Satellites, All, Providers) is no longer requested
		# from the kernel: eServiceFactoryDVB::info sends it to the bouquet info, which does not find it, writes "getBouquet
		# failed" in the log and returns an empty name; the name comes from the rows below anyway
		if (ref.flags & eServiceReference.canDescent) and not ref.getName() and 'FROM BOUQUET' not in ref.getPath():
			str = ""
		else:
			str = self.removeModeStr(ServiceReference(ref).getServiceName())
		if not str:
			pathstr = ref.getPath()
			if 'FROM PROVIDERS' in pathstr:
				return _("Provider")
			if 'FROM SATELLITES' in pathstr:
				return _("Satellites")
			if ') ORDER BY name' in pathstr:
				return _("All")
		elif 'FROM BOUQUET "bouquets.' in (ref.getPath() or "") and esteNumeleRadacinii(str):
			# root with all bouquets (#NAME Bouquets (TV) from bouquets.tv): same text as the blue key
			return _("Buchete")
		if 'FROM BOUQUET' in ref.getPath() and HdsFavorite is not None:
			return HdsFavorite.nume_buchet(ref.toString(), str)
		return str

	def buildTitleString(self):
		titleStr = self.getTitle()
		pos = titleStr.find(']')
		if pos == -1:
			pos = titleStr.find(')')
		if pos != -1:
			titleStr = titleStr[:pos+1]
			Len = len(self.servicePath)
			if Len > 0:
				base_ref = self.servicePath[0]
				base_name = self.getServiceName(base_ref)
				if Len > 1:
					end_ref = self.servicePath[Len-1]
					end_name = self.getServiceName(end_ref)
					path_str = getattr(base_ref, 'getPath', lambda: '')() or ''
					if base_name in ("Bouquets", "bouquets") or 'FROM BOUQUET "bouquets.' in path_str:
						if Len > 2:
							titleStr += ' .../' + end_name
						else:
							titleStr += ' ' + end_name
					else:
						titleStr += ' ' + base_name + ('/../' if Len > 2 else '/') + end_name
				else:
					titleStr += ' ' + base_name
				self.setTitle(titleStr)

	def moveUp(self):
		self.servicelist.moveUp()

	def moveDown(self):
		self.servicelist.moveDown()

	def clearPath(self):
		del self.servicePath[:]

	def enterPath(self, ref, justSet=False):
		# a folder of a location added by an extension: the group is filled when the user enters it (Components/HdsLocuriLista.py)
		if hds_e_dosar_loc(ref.getPath()):
			from Components import HdsLocuriLista as L
			if L.laIntrare(ref.getPath(), lambda r=ref: self.hdsDupaIntrareLoc(r)):
				return
		self.servicePath.append(ref)
		self.setRoot(ref, justSet)

	def enterUserbouquet(self, root, save_root=True):
		"""The list moves to the `root` bouquet, starting from the bouquet root; like in OE-Alliance, same signature. It is
		called by quick search plugins at the end (PFastScan, Scan.py), so the list shows the bouquet created by them;
		save_root=True keeps the bouquet even after reboot (saveRoot, only for lists that have it)."""
		self.clearPath()
		self.recallBouquetMode()
		if self.bouquet_root:
			self.enterPath(self.bouquet_root)
		self.enterPath(root)
		self.startRoot = None
		if save_root and hasattr(self, "saveRoot"):
			self.saveRoot()

	def pathUp(self, justSet=False):
		prev = self.servicePath.pop()
		if self.servicePath:
			current = self.servicePath[-1]
			self.setRoot(current, justSet)
			if not justSet:
				self.setCurrentSelection(prev)
		return prev

	def isBasePathEqual(self, ref):
		if len(self.servicePath) > 1 and self.servicePath[0] == ref:
			return True
		return False

	def isPrevPathEqual(self, ref):
		length = len(self.servicePath)
		if length > 1 and self.servicePath[length-2] == ref:
			return True
		return False

	def preEnterPath(self, refstr):
		return False

	def showAllServices(self):
		self.hdsAlesDeOm = time.time()  # list chosen by the user (FAV, colors): shown even if empty
		if not self.pathChangeDisabled:
			refstr = '%s ORDER BY name'%(self.service_types)
			if not self.preEnterPath(refstr):
				ref = eServiceReference(refstr)
				currentRoot = self.getRoot()
				if currentRoot is None or currentRoot != ref:
					ales = self.getCurrentSelection()
					self.clearPath()
					self.enterPath(ref)
					self.hdsToateLaCanal(ales)

	def hdsToateLaCanal(self, ales):
		"""RED "All" (CR4, 0.7.8, tfrc LinuxSat 164191, TODO 18.11 17:38): the list of all channels remains on the selected channel,
		not on the first channel of all satellites. First the previously selected channel (from bouquet, satellite, provider),
		then the running channel (like in OE-Alliance); a folder, a marker, or a channel not in the list skips."""
		alese = []
		if ales is not None and ales.valid() and not (ales.flags & (eServiceReference.isDirectory | eServiceReference.isMarker)):
			alese.append(ales)
		try:
			ruleaza = self.session.nav.getCurrentlyPlayingServiceOrGroup()
		except Exception:
			ruleaza = None
		if ruleaza is not None and ruleaza.valid():
			alese.append(ruleaza)
		for r in alese:
			self.setCurrentSelection(r)
			acum = self.getCurrentSelection()
			if acum is not None and acum == r:
				return True
		return False

	def showSatellites(self, changeMode=False):
		"""GREEN key and "Satellites" pill at the list head: classic satellite list, all closed (including the current
		channel's), with the cursor on the current channel's satellite row; OK opens one. Opening the list and returning
		from a folder remain with the current channel's satellite open (hdsArataSateliti). changeMode:
		argument from OE-Alliance (there, on the already opened satellite list, it changes the row format). Plugins
		written for OE-Alliance send it (FreeChannels, FreeChannelsUi: showSatellites(self, changeMode)); without it they
		crashed with TypeError (ASF0312A, 03.12.2026, a tester with SF8008). Our list has a single format: the second press on the
		opened satellite list closes them all, as above, so the argument is received and that's it."""
		self.hdsArataSateliti(inchise=True)

	def hdsArataSateliti(self, inchise=False):
		self.hdsAlesDeOm = time.time()  # list chosen by the user (FAV, colors): shown even if empty
		if inchise and self.hdsPeRadacinaSateliti():
			# already in the satellite list: all close, cursor on the current channel's satellite row
			self.hdsDeschise = set()
			self.hdsRefaSateliti()
			return
		if not self.pathChangeDisabled:
			refstr = self.hdsSatelitiRefStr()
			if not self.preEnterPath(refstr):
				ref = eServiceReference(refstr)
				justSet=False
				prev = None

				if self.isBasePathEqual(ref):
					if self.isPrevPathEqual(ref):
						justSet=True
					prev = self.pathUp(justSet)
				else:
					currentRoot = self.getRoot()
					if currentRoot is None or currentRoot != ref:
						justSet=True
						self.clearPath()
						self.enterPath(ref, True)
				if justSet:
					self.hdsUmpleSateliti(ref, prev, inchise=inchise)

	# HDSatelit: "Satellites" list with cable and terrestrial at the top and on the current channel's satellite; the
	# remembered location empty, missing, or without channels opens "Satellites" instead of an empty list (see hds_cale_de_pornire)
	def hdsSatelitiRefStr(self):
		return '%s FROM SATELLITES ORDER BY satellitePosition'%(self.service_types)

	@_hdsUmplereAtomica
	def hdsUmpleSateliti(self, ref, prev=None, canonic=None, cursor=None, canal=None, inchise=False):
		"""Fills the "Satellites" list (ref root, placed with justSet), list by groups: first row ("Open all channels
		on all satellites" / "Close other satellites", when there are at least two locations), then one header per location
		(cable, terrestrial, satellites by position), with the opened location channels under the header, then DAB+ / DVB-T2
		folders from the satellite. "Current transponder" stays before everything, first row. The order is set here: finishFill() would re-sort in the kernel.
		canonical (default when not provided): only the current channel's location open; otherwise the locations opened by the
		user remain. Cursor: on cursor, if in the list; otherwise on prev (returning from a folder); otherwise on channel
		(default current channel), or on its location row."""
		inceput = time.monotonic()
		cpu_inceput = time.thread_time()
		self.hdsSemnIptvUmplut = self.hdsSemnIptv()
		numere_gata = True
		try:
			from Components import HdsVarianteCanal as V
			self.hdsNumereVedere = V.numere_pregatite('radio' if self.mode == MODE_RADIO else 'tv')
			if getattr(V, '_proces_separat', lambda: False)():
				numere_gata = self.hdsNumereVedere is not None
				if not numere_gata:
					V.porneste()
		except (ImportError, AttributeError):
			self.hdsNumereVedere = None
		# List identities are separated by the selected channel and transponder.
		try:
			from Components import HdsIndexCanale as X
			sem_liste = X.semnatura_liste_rapida()
		except ImportError:
			sem_liste = hds_semnatura_lamedb()
		sem = (sem_liste, self.mode, self.hdsFurnizoriNou(), self.hdsSemnLocuri(),
			self.hdsSemnIptv())
		memo = getattr(self, "_hdsSatelitiMemo", None)
		if memo is None or memo['sem'] != sem:
			memo = self._hdsSatelitiMemo = {'sem': sem, 'canale': {}}

		if canonic is None:
			canonic = prev is None
		if canal is None:
			canal = self.hdsCanalulCurent()
		if "grupe" not in memo:
			intrari = [ ]
			cu_extra = self.hdsFurnizoriNou()
			extra = { }
			serviceHandler = eServiceCenter.getInstance()
			servicelist = serviceHandler.list(ref)
			if servicelist is not None:
				while True:
					service = servicelist.getNext()
					if not service.valid(): #check if end of list
						break
					fel = hds_fel_extra(service.getPath())
					if fel is not None:
						# providers and new channels of the location: without setting, a single row per location (providers: yellow
						# key); with the setting, rows under the location header
						if cu_extra:
							extra.setdefault(service.getUnsignedData(4) >> 16, [ ]).append((fel, service))
						continue
					unsigned_orbpos = service.getUnsignedData(4) >> 16
					intrari.append((unsigned_orbpos, (unsigned_orbpos, service, self.hdsNumeLoc(service))))
			iptv = self.hdsAntetIptv()
			if iptv is not None:
				intrari.append((HDS_POZ_IPTV, (HDS_POZ_IPTV, iptv, "IPTV")))
			for poz, antet, nume_loc in self.hdsAnteteLocuri():
				intrari.append((poz, (poz, antet, nume_loc)))
			grupe = hds_ordoneaza_sateliti(intrari)
			memo.update(grupe=grupe, extra=extra)
		grupe, extra = memo['grupe'], memo['extra']
		if numere_gata and ('radio' not in memo or memo.get('radio_vedere') is not self.hdsNumereVedere):
			memo.update(radio=tuple(self.hdsLocuriNumaiRadio(grupe)), radio_vedere=self.hdsNumereVedere)
		numai_radio = list(memo.get('radio', ()))
		self.hdsIntrariSateliti = [(poz, service) for poz, service, nume in grupe]
		if inchise:
			# GREEN: classic list, all satellites closed
			self.hdsDeschise = set()
		elif canonic:
			self.hdsDeschise = self.hdsDeschiseCanonic(canal)
		cascada = bool(getattr(self, "hdsCascada", None))
		if cascada:
			# CSL1812A: the Cascade view never opens a location under its header (the middle column would show the whole
			# tree); OK enters it instead (hdsIntraDirectInLoc). Only a location that cannot be entered keeps the old way.
			self.hdsDeschise = set(poz for poz in self.hdsDeschise if not self.hdsIntraDirectInLoc(self.hdsAntetLoc(poz), poz))
		numere = self.hdsNumerePeLocuri() if grupe and numere_gata else {}
		neprinse = hds_pozitii_neprinse([poz for poz, service, nume in grupe if poz != HDS_POZ_IPTV and not hds_e_poz_loc(poz)])
		# folders that are bouquets (DVB-T2 / DAB+ from satellite, current transponder) stay in the bouquet
		# list (hdsRanduriBuchete); here only without "multiple bouquets", when the bouquet list does not exist. Network
		# lists remain here even with multiple bouquets when the setting removes them from Bouquets.
		cu_dosare = self.hdsDosareInSateliti()
		self.hdsBlocuri = [ ]
		self.hdsRandToate = None
		n = 0
		# "Current transponder" FIRST, at the top (tfrc, LinuxSat 164122 #970392, like in the bouquet list): channels
		# of the current channel's transponder. Without "multiple bouquets" as before, for any channel; with them only DVB.
		# With "Current transponder row" = No (Channel list settings), without it (LST, tamiciav7)
		tp = self.hdsTransponderulRandului(numaiDvb=not cu_dosare)
		if tp is not None:
			self.servicelist.addService(tp)
			n += 1
		# in Cascade the "Open all channels on all satellites" row would open the tree again: the All tab does that there
		if len(grupe) > 1 and not cascada:
			toate = all(poz in self.hdsDeschise for poz, service, nume in grupe)
			rand = eServiceReference(HDS_REF_TOATE)
			rand.setName(_("Închide ceilalți sateliți") if toate else _("Deschide toate canalele pe toți sateliții"))
			self.servicelist.addService(rand)
			self.hdsRandToate = rand
			n += 1
		for poz, service, nume in grupe:
			# positions only with radio, each in its place between satellites
			while numai_radio and hds_cheie_satelit(numai_radio[0][0]) < hds_cheie_satelit(poz):
				self.servicelist.addService(numai_radio.pop(0)[1])
				n += 1
			deschis = poz in self.hdsDeschise
			if poz == HDS_POZ_IPTV:
				# under the header are the provider groups (or channels, when the list has no groups); the number is of the channels
				canale = self.hdsRanduriIptv(service) if deschis else [ ]
				numar = self.hdsNumarIptv()
			elif hds_e_poz_loc(poz):
				canale = self.hdsRanduriLoc(service) if deschis else [ ]
				numar = None
			else:
				canale = self.hdsCanaleLoc(service) if deschis else [ ]
				numar = len(canale) if deschis else numere.get(poz, 0 if numere_gata else None)
			service.setName(hds_text_antet(nume, numar, deschis, self.hdsTextNumar, poz in neprinse))
			self.servicelist.addService(service)
			randuri_extra = hds_randuri_extra(extra.get(poz, [ ]))
			for fel, dosar in randuri_extra:
				dosar.setName(hds_nume_extra(nume, fel))
				self.servicelist.addService(dosar)
			# network lists of the location (cable: operator network), in operator number order, under the header
			randuri_retele = self.hdsDosareRetele(poz) if cu_dosare or not self.hdsArataDosareleInBuchete() else [ ]
			for dosar in randuri_retele:
				self.servicelist.addService(dosar)
			k = len(randuri_extra) + len(randuri_retele)
			for c in canale:
				self.servicelist.addService(c)
			self.hdsBlocuri.append((poz, n, n + 1 + k, n + k + len(canale)))
			n += 1 + k + len(canale)
		for _poz, rand in numai_radio:
			self.servicelist.addService(rand)
			n += 1
		# DAB+ / DVB-T2 from satellite: bouquet folder (stations are not in lamedb, so they don't have a satellite here); references
		# are kept even when folders are in the bouquet list (arrows on the bar enter the current station's bouquet)
		self.hdsIntrariFluxuri = self.hdsAdaugaBucheteFluxuri(adauga=cu_dosare)
		# FillFinished without sort(): the order above remains (finishFill = FillFinished + kernel sorting)
		self.servicelist.l.FillFinished()
		# DVB-I labels of the channels placed above (ServiceList.hdsEticheteDvbI)
		if hasattr(self.servicelist, "hdsEticheteDvbI"):
			self.servicelist.hdsEticheteDvbI()
		self.hdsSemnUmplere = self.hdsSemnaturaUmplerii()
		if cursor is not None and self.hdsInLista(cursor) and self.hdsPuneCursorul(cursor):
			pass
		elif prev is not None:
			# returning from an IPTV group with the block closed (GREEN): group is not in the list, cursor on the header
			if hds_e_dosar_iptv(prev.getPath()) and HDS_POZ_IPTV not in self.hdsDeschise:
				prev = self.hdsAntetIptv() or prev
			elif hds_e_dosar_loc(prev.getPath()):
				poz_loc = self.hdsPozDosarLoc(prev.getPath())
				if poz_loc is not None and poz_loc not in self.hdsDeschise:
					prev = self.hdsAntetLoc(poz_loc) or prev
			# a folder that is no longer here (moved to the bouquet list): cursor on the channel location
			if not self.hdsPuneCursorul(prev):
				self.hdsCursorPeCanal(canal)
		else:
			# and returning from a folder that is no longer here (moved to the bouquet list): on the channel location
			self.hdsCursorPeCanal(canal)
		durata = (time.monotonic() - inceput) * 1000
		self.hdsTimpiSateliti = (durata, (time.thread_time() - cpu_inceput) * 1000, n)
		if durata >= 25:
			print("[ChannelSelection] lista pe sateliti: %d randuri, %d locuri deschise, %.1f ms cpu_fir=%.1f ms" % (n,
				len(self.hdsDeschise), durata, self.hdsTimpiSateliti[1]))

	def hdsFurnizoriNou(self):
		"""'Providers and New at each satellite' setting (config.usage.hds_lista_furnizori_nou, off by default)."""
		setare = getattr(getattr(config, "usage", None), "hds_lista_furnizori_nou", None)
		return bool(setare is not None and setare.value)

	def hdsSemnaturaUmplerii(self):
		"""What changes the satellite list without the user touching it: lamedb, 'Providers' / 'New' row setting
		and the network file (network list folders, hdsDosareRetele)."""
		generatie = None
		if HdsRetele is not None:
			try:
				generatie = HdsRetele.generatie()
			except Exception as e:
				print("[ChannelSelection] fisierul retelelor: %s" % e)
		variante = None
		try:
			from Components import HdsVarianteCanal
			variante = HdsVarianteCanal.stare().versiune
		except Exception:
			pass
		# and the current channel's transponder: the "Current transponder" row at the top is rebuilt after a zap to another transponder
		# and after changing the setting that hides it (hdsTransponderulRandului, LST)
		tp = self.hdsTransponderulRandului(numaiDvb=not self.hdsDosareInSateliti())
		return (hds_semnatura_lamedb(), self.hdsFurnizoriNou(), generatie, self.hdsSemnIptv(), self.hdsSemnLocuri(), variante,
			tp.getPath() if tp is not None else None)

	# ---------------------------------------------------------------- locations added by extensions (Components/HdsLocuriLista.py)
	# Same as 'IPTV': a row like Astra or Cable, with extension folders under it. Nothing here knows what extension it is.

	def hdsModLoc(self):
		return "radio" if self.mode == MODE_RADIO else "tv"

	def hdsLocuri(self):
		"""Locations of this list (TV or radio), with their position. An uninstalled extension loses its row and bouquets here."""
		try:
			from Components import HdsLocuriLista as L
			L.pregateste(getattr(self, "hdsLocuriActualizate", None))
			return [(HDS_POZ_LOC + i, d) for i, d in enumerate(L.locuri(self.hdsModLoc())[:HDS_LOCURI_MAX])]
		except Exception as e:
			print("[ChannelSelection] locurile extensiilor: %s" % e)
			return [ ]

	def hdsLocuriActualizate(self):
		"""Registry snapshot arrived; the same root and the same cursor remain in front."""
		if not self.execing or getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return
		cursor = self.getCurrentSelection()
		self.servicelist.hdsSemne()
		if self.hdsPeRadacinaSateliti():
			self.hdsRefaSateliti(cursor=cursor)
		elif self.hdsPeListaBuchetelor():
			self.setRoot(self.getRoot())
			if cursor is not None and cursor.valid():
				self.setCurrentSelection(cursor)

	def hdsAnteteLocuri(self):
		# an extension problem does not break the list: it is rebuilt at every opening
		try:
			from Components import HdsLocuriLista as L
			L.curataOrfane()
			return [(poz, eServiceReference(L.refRadacina(d)), d["nume"]) for poz, d in self.hdsLocuri()]
		except Exception as e:
			print("[ChannelSelection] locurile extensiilor: %s" % e)
			return []

	def hdsAntetLoc(self, poz):
		for p, intrare in self.hdsIntrariSateliti:
			if p == poz:
				return intrare
		return None

	def hdsSemnLocuri(self):
		try:
			from Components import HdsLocuriLista as L
			L.pregateste(getattr(self, "hdsLocuriActualizate", None))
			return L.semnatura(self.hdsModLoc())
		except Exception:
			return None

	def hdsRanduriLoc(self, antet):
		"""Rows under the header, in extension order: folders, markers, or channels."""
		try:
			lista = eServiceCenter.getInstance().list(antet)
			randuri = (lista.getContent("R", False) or [ ]) if lista is not None else [ ]
			for r in randuri:
				if r.flags & eServiceReference.isDirectory:
					r.setName(r.getName() or ServiceReference(r).getServiceName())
			return randuri
		except Exception as e:
			print("[ChannelSelection] randurile locului: %s" % e)
			return [ ]

	def hdsPozDosarLoc(self, cale):
		from Components import HdsLocuriLista as L
		d = L.locDosar(cale, self.hdsModLoc())
		if d is not None:
			for poz, x in self.hdsLocuri():
				if x["id"] == d["id"]:
					return poz
		return None

	def hdsPozLocCanal(self, canal):
		"""Position of a channel's location, by its address; None for any other channel."""
		if canal is None or not canal.valid() or not canal.getPath() or canal.flags & (eServiceReference.isDirectory | eServiceReference.isMarker):
			return None
		try:
			from Components import HdsLocuriLista as L
			d = L.locCanal(canal.getPath(), self.hdsModLoc())
		except Exception:
			return None
		if d is not None:
			for poz, x in self.hdsLocuri():
				if x["id"] == d["id"]:
					return poz
		return None

	def hdsDosarLoc(self, canal, poz):
		"""Folder under the header that has the channel (and one level lower); the header, when it is not in any."""
		antet = self.hdsAntetLoc(poz)
		if antet is None:
			return None
		cale = canal.getPath()
		sc = eServiceCenter.getInstance()
		dedesubt = [ ]
		for rand in self.hdsRanduriLoc(antet):
			if rand.flags & eServiceReference.isDirectory:
				lista = sc.list(rand)
				randuri = (lista.getContent("R", False) or [ ]) if lista is not None else [ ]
				if any(c.getPath() == cale for c in randuri):
					return rand
				dedesubt += [r for r in randuri if r.flags & eServiceReference.isDirectory]
		for rand in dedesubt:
			lista = sc.list(rand)
			if lista is not None and any(c.getPath() == cale for c in (lista.getContent("R", False) or [ ])):
				return rand
		return antet

	def hdsDupaIntrareLoc(self, ref):
		"""The extension changed the `ref` group (it filled up or gave an error): if the list is still on it, it is shown again."""
		try:
			if not self.execing:
				return
			root = self.getRoot()
			if root is not None and root.valid() and root == ref:
				cursor = self.getCurrentSelection()
				self.setRoot(root)
				if cursor is not None and cursor.valid():
					self.setCurrentSelection(cursor)
			self.hdsPuneListaGoala()
		except Exception as e:
			print("[ChannelSelection] grupa locului: %s" % e)

	# ---------------------------------------------------------------- 'IPTV' in the satellite list (Components/HdsIptvSurse.py) A
	# row like Astra or Cable, with provider groups under it. Channels stay only in their bouquets, so they don't enter 'All' nor the
	# user's bouquets unless they put them there. In the radio list, the row is missing.

	def hdsAntetIptv(self):
		if self.mode != MODE_TV:
			return None
		try:
			from Components import HdsIptvSurse as I
			return eServiceReference(I.refRadacina())
		except Exception as e:
			print("[ChannelSelection] IPTV: %s" % e)
			return None

	def hdsNumarIptv(self):
		try:
			from Components import HdsIptvSurse as I
			# and channels from the user's internet bouquets, shown under the header (I.bucheteOm)
			return I.numarCanale() + I.numarCanaleOm()
		except Exception as e:
			print("[ChannelSelection] IPTV: %s" % e)
			return 0

	def hdsSemnIptv(self):
		try:
			from Components import HdsIptvSurse as I
			return (I.semnaturaRadacina(), I.semnaturaOm())
		except Exception:
			return None

	def hdsIptvAreSurse(self):
		try:
			from Components import HdsIptvSurse as I
			return I.radacinaInLista() or bool(I.bucheteOm())
		except Exception:
			return False

	def hdsRanduriIptv(self, antet):
		"""Rows under the header, in provider order: groups, with their channel count, source markers (when there are more)
		or channels of a list without groups; then the user's internet bouquets (made on PC, Bouquet Maker), as groups with the
		bouquet name (Gpiupiu, forum 801 #2537; I.bucheteOm)."""
		try:
			from Components import HdsIptvSurse as I
			if not I.radacinaInLista():
				return self.hdsRanduriIptvOm()
			lista = eServiceCenter.getInstance().list(antet)
			randuri = (lista.getContent("R", False) or [ ]) if lista is not None else [ ]
			randuri = list(randuri) + self.hdsRanduriIptvOm()
			numere = I.numarDupaFisier()
			for r in randuri:
				if r.flags & eServiceReference.isDirectory:
					cale = r.getPath()
					fisier = cale.split('FROM BOUQUET "', 1)[-1].split('"', 1)[0]
					nume = r.getName() or ServiceReference(r).getServiceName()
					if fisier in numere:
						nume = u"%s \u00b7 %s" % (nume, self.hdsTextNumar(numere[fisier]))
					r.setName(nume)
			return randuri
		except Exception as e:
			print("[ChannelSelection] randurile IPTV: %s" % e)
			return [ ]

	def hdsRanduriIptvOm(self, limit=None):
		"""Folders of the user's internet bouquets under the 'IPTV' header (no number; hdsRanduriIptv puts it)."""
		try:
			from Components import HdsIptvSurse as I
			randuri = [ ]
			for fisier, nume, n in I.bucheteOm():
				if limit is not None and len(randuri) >= limit:
					break
				r = eServiceReference(I.refBuchetOm(fisier))
				r.setName(u"%s · %s" % (nume, self.hdsTextNumar(n)))
				randuri.append(r)
			return randuri
		except Exception as e:
			print("[ChannelSelection] buchetele IPTV ale omului: %s" % e)
			return [ ]

	def hdsDosarIptv(self, canal):
		"""Group an IPTV channel belongs to; the header, when it is not in any group (list without groups, source deleted)."""
		antet = self.hdsAntetIptv()
		if antet is None:
			return None
		from Components import HdsIptvSurse as I
		if not I.radacinaInLista():
			return None
		fisier = I.grupaCanalului(canal.getPath())
		if fisier:
			semn = 'FROM BOUQUET "%s"' % fisier
			for rand in self.hdsRanduriIptv(antet):
				if semn in rand.getPath():
					return rand
		return antet

	def hdsECanalIptv(self, canal):
		return canal is not None and canal.valid() and HdsCapLista is not None and \
			HdsCapLista.felul(canal.type, canal.flags, canal.getUnsignedData(0), canal.getPath()) == "iptv"

	def hdsEDosarDeIntrat(self, intrare):
		"""Folder the list enters, to stay on the channel: DAB+ / DVB-T2 folders from satellite and 'IPTV' folders."""
		return intrare is not None and (hds_e_dosar_iptv(intrare.getPath()) or hds_e_dosar_loc(intrare.getPath()) or
			any(intrare == f for f in self.hdsIntrariFluxuri.values()))

	def hdsDeschideIptv(self):
		"""OK on 'IPTV' without any source: the screen where the user adds their list or account."""
		from Screens.IptvSetup import IptvSetup
		self.session.openWithCallback(self.hdsDupaIptv, IptvSetup)

	def hdsDupaIptv(self, *rezultat):
		if self.hdsPeRadacinaSateliti():
			self.hdsDeschise.add(HDS_POZ_IPTV)
			self.hdsRefaSateliti(cursor=self.hdsAntetIptv())

	def hdsNumeLoc(self, service):
		"""Name of a folder's location from "Satellites": the satellite from the tuner list, "Cable", "Terrestrial", or the position."""
		unsigned_orbpos = service.getUnsignedData(4) >> 16
		orbpos = service.getData(4) >> 16
		if orbpos < 0:
			orbpos += 3600
		try:
			nume = str(nimmanager.getSatDescription(orbpos))
		except:
			nume = None
		if nume is not None:
			# name with position in front, written like in the rest of the image (Components/HdsGrade.numeSatelit): '19.2E Astra
			# 1N/1P' from satellites.xml becomes '19,2°E Astra 1N/1P'; position from the name, when the name has it
			try:
				from Components.HdsGrade import numeSatelit
				return numeSatelit(orbpos, nume) or nume
			except ImportError:
				return nume
		else:
			if unsigned_orbpos == 0xFFFF: #Cable
				return _("Cable")
			elif unsigned_orbpos == 0xEEEE: #Terrestrial
				return _("Terrestrial")
			# position in the menu language, like in the rest of the image (Components/HdsGrade.py)
			try:
				from Components.HdsGrade import pozitieOrbitala
				return pozitieOrbitala(orbpos) or str(orbpos)
			except ImportError:
				return str(orbpos)

	def hdsTextNumar(self, n):
		try:
			from Components.HdsIndexCanale import text_numar
			return text_numar(n)
		except Exception:
			return str(n)

	def hdsNumePozitie(self, poz):
		"""Name of a satellite position, like on headers; only the position when the satellite is not in the tuner list."""
		try:
			nume = str(nimmanager.getSatDescription(poz))
		except Exception:
			nume = None
		try:
			from Components.HdsGrade import numeSatelit, pozitieOrbitala
		except ImportError:
			return nume or str(poz)
		return (numeSatelit(poz, nume) if nume else pozitieOrbitala(poz)) or str(poz)

	def hdsLocuriNumaiRadio(self, grupe):
		"""TV list on satellites: position rows only with radio -> [(position, row)]. Numbers come from the same remembered reading
		as the header numbers, so opening the list no longer requests anything from the kernel when lamedb has not changed. OK on the
		row leads to the radio list (hdsOkPeSateliti). Only in the TV list that knows how to lead there."""
		self.hdsRanduriRadio = [ ]
		if self.mode != MODE_TV or not hasattr(self, "hdsTastaRadio"):
			return [ ]
		rez = [ ]
		pozitii_tv = set(poz for poz, service, nume in grupe)
		for poz, n in hds_locuri_numai_radio(pozitii_tv, self.hdsNumerePeLocuri(service_types_radio)):
			rand = eServiceReference(HDS_REF_NUMAI_RADIO % (poz + 1))
			rand.setName(hds_text_numai_radio(self.hdsNumePozitie(poz), n))
			rez.append((poz, rand))
		self.hdsRanduriRadio = [rand for poz, rand in rez]
		return rez

	def hdsEsteRandRadio(self, ref):
		"""ref is the row of a position with only radio from the satellite list."""
		if ref is None or not self.hdsRanduriRadio or not ref.valid() or not (ref.flags & eServiceReference.isMarker):
			return False
		return self.hdsPeRadacinaSateliti() and any(ref == rand for rand in self.hdsRanduriRadio)

	def hdsNumerePeLocuri(self, tipuri=None):
		"""{loc: number of channels} for closed headers, from the 'All' list of the mode (or given types; one request
		to the kernel, then only reference texts); remembered until lamedb changes (file date and size)."""
		tipuri = tipuri or self.service_types
		try:
			from Components import HdsVarianteCanal as V
			if tipuri in (service_types_tv, service_types_radio):
				pr = V.numere_pregatite("radio" if tipuri == service_types_radio else "tv")
				if pr is not None:
					return pr
		except (ImportError, AttributeError):
			pass
		sem = hds_semnatura_lamedb()
		cheie = (tipuri, sem)
		if sem is not None and cheie in _hds_numere:
			return _hds_numere[cheie]
		inceput = time.time()
		texte = [ ]
		try:
			lista = eServiceCenter.getInstance().list(eServiceReference("%s ORDER BY name" % tipuri))
			if lista is not None:
				# excluding unnamed and placeholder services (".", ".1."), as an open list (hdsCanaleLoc): the number does
				# not change upon opening
				texte = [s for s, nume in (lista.getContent("SN", False) or [ ]) if not hds_nume_de_umplutura(nume)]
		except Exception as e:
			print("[ChannelSelection] numerele locurilor: %s" % e)
		numere = hds_numara_pe_pozitii(texte)
		# variants of the same channel are shown only once (Components/HdsVarianteCanal.py): the closed header states how many
		# rows the open location has
		try:
			from Components import HdsVarianteCanal
			tip = "radio" if tipuri == service_types_radio else "tv"
			for poz, n in HdsVarianteCanal.ascunse_pe_pozitii(tip).items():
				if numere.get(poz, 0) > n:
					numere[poz] -= n
		except Exception as e:
			print("[ChannelSelection] variantele locurilor: %s" % e)
		if sem is not None:
			for k in [k for k in _hds_numere if k[1] != sem]:
				del _hds_numere[k]
			_hds_numere[cheie] = numere
		durata = (time.time() - inceput) * 1000
		if durata >= 100:
			print("[ChannelSelection] numerele locurilor: %d canale in %.0f ms" % (len(texte), durata))
		return numere

	def hdsCanaleLoc(self, service):
		"""Location channels, kept until sources change; variants remain updated."""
		t0 = time.monotonic()
		memo = getattr(self, "_hdsSatelitiMemo", None)
		cheie = service.toCompareString() if hasattr(service, 'toCompareString') else service.toString()
		canale = memo['canale'].get(cheie) if memo is not None else None
		if canale is None:
			try:
				sc = eServiceCenter.getInstance()
				lista = sc.list(service)
				canale = (lista.getContent("R", True) or [ ]) if lista is not None else [ ]
				while canale and hds_fara_nume(sc, canale[-1]):
					canale.pop()
				# CSL1812A: placeholder names (".", ".1." on Astra 19.2E, sorted first) are left out too; their references
				# are read once per lamedb version (HdsIndexCanale.texte_de_umplutura)
				try:
					from Components.HdsIndexCanale import texte_de_umplutura
					toate = "%s || %s ORDER BY name" % (service_types_tv, service_types_radio.split(":")[-1])
					fara = texte_de_umplutura(lambda: sc.list(eServiceReference(toate)).getContent("SN", False))
				except Exception as e:
					print("[ChannelSelection] numele de umplutura: %s" % e)
					fara = ()
				if fara:
					canale = [r for r in canale if r.toString() not in fara]
			except Exception as e:
				print("[ChannelSelection] canalele locului: %s" % e)
				return [ ]
			if memo is not None:
				memo['canale'][cheie] = canale
		t1 = time.monotonic()
		fara = getattr(self.servicelist, "hdsFaraVariante", None)
		rez = fara(canale) if fara is not None else canale
		t2 = time.monotonic()
		if t2 - t0 >= .025:
			print("[ChannelSelection] canalele locului: %d randuri, citire=%.1f ms variante=%.1f ms" % (
				len(canale), (t1 - t0) * 1000, (t2 - t1) * 1000))
		return rez

	def hdsPozCanal(self, canal):
		"""The location of a DVB channel from lamedb (namespace >> 16), or None (folder, marker, stream, DAB+ / DVB-T2 station)."""
		if canal is None or not canal.valid() or canal.type != 1 or canal.getPath():
			return None
		if canal.flags & (eServiceReference.isDirectory | eServiceReference.isMarker):
			return None
		return canal.getUnsignedData(4) >> 16

	def hdsDeschiseCanonic(self, canal=None):
		"""State upon opening the list: only the channel location is open (default is the current one; none for a channel
		without a location)."""
		canal = canal if canal is not None else self.hdsCanalulCurent()
		poz = self.hdsPozLocCanal(canal)
		if poz is None:
			poz = HDS_POZ_IPTV if self.hdsECanalIptv(canal) else self.hdsPozCanal(canal)
		if poz is not None and any(p == poz for p, intrare in self.hdsIntrariSateliti):
			# Cascade: a location entered on OK is never opened under its header (CSL1812A)
			if getattr(self, "hdsCascada", None) and self.hdsIntraDirectInLoc(self.hdsAntetLoc(poz), poz):
				return set()
			return set([poz])
		return set()

	def hdsPuneCursorul(self, ref):
		"""Cursor on ref, if it is in the list. setCurrent on a missing reference moves the cursor to the end of the list, so it
		is checked. -> True if the cursor is on ref."""
		if ref is None or not ref.valid():
			return False
		self.servicelist.setCurrent(ref)
		return self.getCurrentSelection() == self.hdsRandulLui(ref)

	def hdsRandulLui(self, ref):
		"""The row that holds the channel location in the current list (variant shown instead of a hidden one); otherwise ref."""
		aratat = getattr(self.servicelist, "hdsAratat", None)
		return aratat(ref) if aratat is not None else ref

	def hdsInLista(self, ref):
		"""ref can be in the current satellite list: a fixed row (first row, a header, a folder) or a channel of an open location
		(without this, setCurrent would move the cursor to the end of the list)."""
		if ref is None or not ref.valid():
			return False
		if ref.flags & (eServiceReference.isDirectory | eServiceReference.isMarker):
			return True
		if self.hdsECanalIptv(ref):
			return HDS_POZ_IPTV in self.hdsDeschise
		poz_loc = self.hdsPozLocCanal(ref)
		if poz_loc is not None:
			return poz_loc in self.hdsDeschise
		poz = self.hdsPozCanal(ref)
		return poz is not None and poz in self.hdsDeschise

	def hdsCursorPeCanal(self, canal):
		"""Cursor on the channel, if its location is open; otherwise on the location row (header, DAB+ / DVB-T2 folder),
		otherwise on the first row."""
		poz = self.hdsPozCanal(canal)
		if poz is not None and poz in self.hdsDeschise and self.hdsPuneCursorul(canal):
			return
		intrare = self.hdsIntrareSatelit(canal)
		if self.hdsECanalIptv(canal):
			# the channel stays under the header only in a list without groups; with 'IPTV' closed, cursor on the header
			if HDS_POZ_IPTV not in self.hdsDeschise:
				intrare = self.hdsAntetIptv()
			elif intrare is not None and intrare == self.hdsAntetIptv() and self.hdsPuneCursorul(canal):
				return
		poz_loc = self.hdsPozLocCanal(canal)
		if poz_loc is not None and poz_loc not in self.hdsDeschise:
			intrare = self.hdsAntetLoc(poz_loc)
		if intrare is not None:
			self.setCurrentSelection(intrare)
		else:
			self.hdsMutaLaRand(0)

	def hdsMutaLaRand(self, i):
		try:
			self.servicelist.moveToIndex(i)
		except Exception as e:
			print("[ChannelSelection] cursorul pe randul %d: %s" % (i, e))

	def hdsIndexCurent(self):
		try:
			return self.servicelist.getCurrentIndex()
		except Exception:
			return -1

	def hdsRefaSateliti(self, cursor=None):
		"""Satellite list rebuilt on the spot (after OK on a header or the first row), with currently open locations."""
		ref = eServiceReference(self.hdsSatelitiRefStr())
		self.servicelist.setRoot(ref, True)
		self.hdsUmpleSateliti(ref, canonic=False, cursor=cursor)
		self.hdsReimprospateazaAles()

	def hdsReimprospateazaAles(self):
		"""Right panel after rebuilding the list: the chosen header has a different name (status sign, number), but the same reference,
		and ServiceEvent sources do not announce a reference equal to the previous one; with the cursor on the same row, the list
		does not even announce a new selection."""
		for nume in ("ServiceEvent", "Service", "Event"):
			sursa = self.get(nume)
			if sursa is not None and hasattr(sursa, "newService"):
				sursa.newService(None)
		actualizeaza = getattr(self, "updateEventInfo", None)
		if actualizeaza is not None and getattr(self, "execing", False):
			actualizeaza()

	def hdsEsteRandulToate(self, ref):
		"""ref is the first row of the satellite list ("Open all channels on all satellites")."""
		if ref is None or self.hdsRandToate is None or not ref.valid() or not (ref.flags & eServiceReference.isMarker):
			return False
		return ref == self.hdsRandToate and self.hdsPeRadacinaSateliti()

	def hdsLocAntet(self, ref):
		"""The location whose header is ref, in the satellite list; otherwise None."""
		if ref is None or not ref.valid() or not (ref.flags & eServiceReference.isDirectory):
			return None
		if not self.hdsPeRadacinaSateliti():
			return None
		for poz, intrare in self.hdsIntrariSateliti:
			if intrare == ref:
				return poz
		return None

	def hdsOkPeSateliti(self):
		"""OK in the satellite list: on a header it opens or closes the location, on the first row it opens them all (or
		closes the others); the cursor remains on the pressed row. -> True if OK did this (does not start anything)."""
		if getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return False
		cur = self.getCurrentSelection()
		if self.hdsEsteRandulToate(cur):
			locuri = set(poz for poz, intrare in self.hdsIntrariSateliti)
			if locuri and locuri <= self.hdsDeschise:
				self.hdsDeschise = self.hdsDeschiseCanonic()
			else:
				self.hdsDeschise = locuri
			self.hdsRefaSateliti(cursor=cur)
			return True
		if self.hdsEsteRandRadio(cur):
			self.hdsTastaRadio()
			return True
		poz = self.hdsLocAntet(cur)
		if poz is None:
			return False
		if poz == HDS_POZ_IPTV and not self.hdsIptvAreSurse():
			self.hdsDeschideIptv()
			return True
		if (self.hdsIntraDirectInLoc(cur, poz) if getattr(self, "hdsCascada", None)
				else hdsSatelitDirect() and hdsDosarCanaleSatelit(cur)):
			if not self.pathChangeDisabled:
				self.enterPath(cur)
			return True
		if poz in self.hdsDeschise:
			self.hdsDeschise.discard(poz)
		else:
			self.hdsDeschise.add(poz)
		self.hdsRefaSateliti(cursor=cur)
		return True

	def hdsIntraDirectInLoc(self, antet, poz):
		"""OK on the header of location `poz` enters its channels, like a provider or a bouquet, instead of opening them under
		the header: satellites with the "Open satellite channels directly" setting; in the Cascade view always (CSL1812A,
		Eduard 18.12.2026: the middle column shows only the chosen source's channels) for satellites, cable, terrestrial
		and the IPTV row whose groups are all in its bouquet. Locations added by extensions keep the old way (their groups
		are filled when the user enters them, HdsLocuriLista.laIntrare)."""
		if antet is None or poz is None:
			return False
		if not getattr(self, "hdsCascada", None):
			return hdsSatelitDirect() and hdsDosarCanaleSatelit(antet)
		if hdsDosarCanaleLoc(antet):
			return True
		if poz == HDS_POZ_IPTV:
			try:
				from Components import HdsIptvSurse as I
				# the user's own internet bouquets are shown only under the header, not inside the IPTV bouquet
				return bool(I.radacinaInLista()) and not I.bucheteOm()
			except Exception as e:
				print("[ChannelSelection] IPTV in Cascada: %s" % e)
		return False

	def hdsCascadaIntra(self, canal=None, antet=None, inapoi=True):
		"""Cascade, on the root of "Satellites": the list enters location `antet` (a header row), or the location of `canal`,
		and puts the cursor on `canal` (CSL1812A). When the channel is not there, the list goes back to the locations, with
		the cursor on the header (inapoi=False: it stays inside, a remembered location). -> True if the list entered and the
		cursor is on the channel (or no channel was asked)."""
		if not getattr(self, "hdsCascada", None) or self.pathChangeDisabled or not self.hdsPeRadacinaSateliti():
			return False
		if antet is None:
			antet = self.hdsIntrareSatelit(canal)
		poz = self.hdsLocAntet(antet)
		if poz is None or not self.hdsIntraDirectInLoc(antet, poz):
			return False
		self.enterPath(antet)
		if canal is None or not canal.valid():
			return True
		if self.hdsPuneCursorul(canal):
			return True
		if inapoi:
			self.keyGoUp()
		return False

	def hdsArataCanalul(self, canal):
		"""Satellite list: channel location opened (if it was closed) and cursor on the channel. -> True if it reached it."""
		poz = self.hdsPozCanal(canal)
		if poz is None or not self.hdsPeRadacinaSateliti() or not any(p == poz for p, i in self.hdsIntrariSateliti):
			return False
		if getattr(self, "hdsCascada", None) and self.hdsIntraDirectInLoc(self.hdsAntetLoc(poz), poz):
			# Cascade: the channel is shown inside its location, never under an opened header
			return self.hdsCascadaIntra(canal=canal, antet=self.hdsAntetLoc(poz))
		if poz not in self.hdsDeschise:
			self.hdsDeschise.add(poz)
			self.hdsRefaSateliti(cursor=canal)
			return self.getCurrentSelection() == self.hdsRandulLui(canal)
		if self.hdsPuneCursorul(canal):
			return True
		# the channel is missing from the open location (e.g., added after filling): cursor on the location header
		intrare = self.hdsIntrareSatelit(canal)
		if intrare is not None:
			self.setCurrentSelection(intrare)
		return False

	def hdsNormalizeaza(self):
		"""First use after closing the list (opening it, arrows and P+/P- on the bar): on the satellite list, only the
		current channel's location remains open, with the cursor on the channel (the list is rebuilt only if something
		else was open or lamedb changed). Returning from a screen opened over the list changes nothing."""
		if not self.hdsProaspata:
			return
		self.hdsProaspata = False
		if not self.hdsPeRadacinaSateliti() or getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return
		canal = self.hdsCanalulCurent()
		canonic = self.hdsDeschiseCanonic()
		if canonic != self.hdsDeschise or self.hdsSemnUmplere != self.hdsSemnaturaUmplerii():
			self.hdsDeschise = canonic
			self.hdsRefaSateliti(cursor=canal)
		else:
			self.hdsCursorPeCanal(canal)

	def hdsMutaInBloc(self, directie):
		"""Closed satellite list (arrows and P+/P- on the bar): next / previous channel in the location under the cursor,
		with wrapping from last to first. -> True if it moved."""
		i = self.hdsIndexCurent()
		for poz, antet, prim, ultim in self.hdsBlocuri:
			j = hds_pas_in_bloc(i, prim, ultim, directie)
			if j is not None:
				self.hdsMutaLaRand(j)
				return True
		return False

	def hdsSariLaAntet(self, directie):
		"""CH+ / CH- in the satellite list: cursor on the next / previous location header."""
		a = hds_antet_vecin([antet for poz, antet, prim, ultim in self.hdsBlocuri], self.hdsIndexCurent(), directie)
		if a is not None:
			self.hdsMutaLaRand(a)

	def close(self, *retval):
		# list closed: at the next use, only the current channel's location is open again (hdsNormalizeaza)
		self.hdsProaspata = True
		# OKP6: preview lasts until the list is closed, it is not lost when returning from a screen opened
		# over it (parental code, menu, EPG, search); hdsTastaExit and channelSelected use it before close
		self.hdsPrevOriginal = None
		Screen.close(self, *retval)

	def hdsCanalulCurent(self):
		"""The channel after which the satellite is chosen in "Satellites": the one currently playing, otherwise the last one remembered."""
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is not None and ref.valid():
			return ref
		ultimul = getattr(self, "lastservice", None)
		if ultimul is not None and ultimul.value:
			ref = eServiceReference(ultimul.value)
			if ref.valid():
				return ref
		return None

	def hdsIntrareSatelit(self, canal):
		"""The "<satellite> - Channels" row of the channel's location (cable and terrestrial have one each) from the last filling
		of the "Satellites" list; None for a channel without a location in it (e.g., an internet stream)."""
		if canal is None or not canal.valid():
			return None
		if HdsCapLista is not None:
			# a DAB+ / DVB-T2 station from satellite: its bouquet folder in "Satellites" (hdsAdaugaBucheteFluxuri)
			fel = HdsCapLista.felul(canal.type, canal.flags, canal.getUnsignedData(0), canal.getPath())
			if fel in ("dab", "t2"):
				return getattr(self, "hdsIntrariFluxuri", {}).get(fel)
			if fel == "iptv":
				return self.hdsDosarIptv(canal)
			if fel == "loc":
				poz_loc = self.hdsPozLocCanal(canal)
				return self.hdsDosarLoc(canal, poz_loc) if poz_loc is not None else None
		poz = self.hdsPozCanal(canal)
		for p, intrare in self.hdsIntrariSateliti:
			if poz is not None and p == poz:
				return intrare
		return None

	def hdsPeRadacinaSateliti(self):
		return len(self.servicePath) == 1 and self.servicePath[0] == eServiceReference(self.hdsSatelitiRefStr())

	def hdsPeSatelitDirect(self, cale=None):
		cale = self.servicePath if cale is None else cale
		if len(cale) != 2 or cale[0] != eServiceReference(self.hdsSatelitiRefStr()):
			return False
		if getattr(self, "hdsCascada", None):
			# Cascade enters every DVB location (satellite, cable, terrestrial) on OK (CSL1812A)
			return hdsDosarCanaleLoc(cale[1])
		return hdsDosarCanaleSatelit(cale[1]) and hdsSatelitDirect()

	def hdsAreCanale(self, ref):
		try:
			return hds_lista_are_canale(eServiceCenter.getInstance(), ref)
		except Exception as e:
			print("[ChannelSelection] nu am putut citi lista %s: %s" % (ref is not None and ref.toString(), e))
			return False

	def hdsAreCanaleText(self, refstr):
		return self.hdsAreCanale(eServiceReference(refstr))

	def hdsDeschideSateliti(self, canal=None, loc=None, intra=True):
		""""Satellites" list (group list) with the channel location open (default is the current one) and the cursor on it. The remembered
		location does not change: it remains the old one until the user chooses a channel (zap -> saveRoot).
		Cascade (CSL1812A): the list goes inside that location instead (or inside `loc`, a remembered location folder), so
		the middle column shows only its channels and the left column every location (intra=False: a caller that enters
		another folder of the list itself stays on the locations)."""
		ref = eServiceReference(self.hdsSatelitiRefStr())
		self.clearPath()
		self.enterPath(ref, True)
		self.hdsUmpleSateliti(ref, canal=canal)
		if intra and getattr(self, "hdsCascada", None):
			if canal is None:
				canal = self.hdsCanalulCurent()
			antet = None
			if loc is not None:
				antet = next((r for p, r in self.hdsIntrariSateliti if r == loc), None)
			if antet is not None:
				self.hdsCascadaIntra(canal=canal, antet=antet, inapoi=False)
			else:
				self.hdsCascadaIntra(canal=canal)

	def hdsRefaLocul(self, locul):
		"""restoreRoot (TV and radio): remembered location, if the list at its end has channels; otherwise "Satellites"."""
		self.clearPath()
		cale = hds_cale_de_pornire(locul, self.hdsAreCanaleText)
		# a folder from "Satellites" moved to the bouquet list (a network's list, DVB-T2 / DAB+, transponder): it
		# reopens under the bouquet list, so that EXIT from it leads there
		mutata = self.hdsCaleMutata(cale)
		if mutata is not None:
			cale = mutata
		sateliti = eServiceReference(self.hdsSatelitiRefStr())
		# a location from "Satellites" remembered by the previous list ("Satellites;<satellite> - Channels;", and
		# the satellite's providers or new channels) opens the group list, with the channel location open; DAB+ / DVB-T2
		# folders from satellite and "Current transponder" remain two-level paths
		direct = self.hdsPeSatelitDirect([eServiceReference(c) for c in cale]) if cale else False
		if direct and getattr(self, "hdsCascada", None):
			# Cascade: the satellite list is filled first, so the left column knows every location (CSL1812A)
			self.hdsDeschideSateliti(loc=eServiceReference(cale[1]))
			return
		if cale is None or eServiceReference(cale[-1]) == sateliti or (not direct and
				(eServiceReference(cale[0]) == sateliti and any(hds_e_loc_de_satelit(eServiceReference(c).getPath()) for c in cale[1:]))):
			if cale is None:
				print("[ChannelSelection] locul tinut minte e gol, lipseste sau nu are canale: deschid Sateliti")
			self.hdsDeschideSateliti()
			return
		for i in cale:
			self.servicePath.append(eServiceReference(i))
		path = self.servicePath.pop()
		self.enterPath(path)

	def hdsCursorLaDeschidere(self):
		"""Only opening with arrows: requested service, then the played one; no zap.
		Current bouquet has priority, then the current mode's bouquets. An alternative is
		selected via its group. If there is no longer a visible row, the previous location
		and cursor remain, without jumping to the first row and without an additional move.
		"""
		from Components.HdsSageti import cursor_pe_canal
		if not cursor_pe_canal():
			return False
		for nume in ("hdsAsiguraRadacina", "hdsReteaLaZi", "hdsNormalizeaza"):
			pregateste = getattr(self, nume, None)
			if pregateste is not None:
				pregateste()
		ceruta = getattr(self.session.nav, "getCurrentServiceReferenceOriginal", None)
		refs = []
		for ref in (ceruta() if ceruta is not None else None,
				self.session.nav.getCurrentlyPlayingServiceReference()):
			if ref is None or not ref.valid():
				continue
			radio = ref.getUnsignedData(0) in (2, 10)
			if radio == (self.mode == MODE_RADIO) and not any(ref == r for r in refs):
				refs.append(ref)
		if not refs:
			return False
		vechi = self.getCurrentSelection()
		cale = self.servicePath[:]
		centru = eServiceCenter.getInstance()

		def randuri(root):
			lista = centru.list(root) if root is not None and root.valid() else None
			return (lista.getContent("R", False) or []) if lista is not None else []

		def vizibil(ref):
			if ref.flags & eServiceReference.isMarker:
				return False
			if ref.flags & eServiceReference.isGroup:
				return True
			if ref.flags & eServiceReference.isDirectory:
				return False
			return bool(ref.type != eServiceReference.idDVB or ref.getPath()
				or not (eDVBDB.getInstance().getFlag(ref) & 2))

		def gaseste(intrari, ref):
			for rand in intrari:
				if rand == ref and vizibil(rand):
					return rand
			for rand in intrari:
				if rand.flags & eServiceReference.isGroup and any(ref == r for r in randuri(rand)):
					return rand
			return None

		def pune(ref):
			self.setCurrentSelection(ref)
			return self.getCurrentSelection() == self.hdsRandulLui(ref)

		# setCurrent on an absent reference changes the cursor; we do not use it as a
		# membership test. The satellite list opens only the channel's location.
		root = self.getRoot()
		afisate = self.servicelist.getList()
		buchete = None
		citite = {}
		for ref in refs:
			rand = gaseste(afisate, self.hdsRandulLui(ref))
			if rand is not None and pune(rand):
				return True
			if self.hdsPeRadacinaSateliti():
				deschise = self.hdsDeschise.copy()
				if vizibil(ref) and self.hdsArataCanalul(ref):
					return True
				self.hdsDeschise = deschise
				self.hdsRefaSateliti(cursor=vechi)
			if buchete is None:
				buchete = self.getBouquetList() or []
			for _nume, buchet in buchete:
				if root is not None and buchet == root:
					continue
				cheie = buchet.toCompareString()
				if cheie not in citite:
					citite[cheie] = randuri(buchet)
				intrari = citite[cheie]
				rand = gaseste(intrari, ref)
				if rand is None:
					continue
				self.clearPath()
				if buchet != self.bouquet_root:
					self.enterPath(self.bouquet_root)
				self.enterPath(buchet)
				if pune(rand):
					return True
		# We only rebuild the context changed by an unsuccessful attempt, not the history or
		# the last saved channel. Subsequent navigation remains that of the list.
		if self.servicePath != cale:
			self.clearPath()
			for loc in cale:
				self.enterPath(loc)
		if vechi is not None and vechi.valid():
			self.setCurrentSelection(vechi)
		return False

	def hdsSelecteazaCanalul(self, ref):
		"""Cursor on the channel. On the satellite list, the channel location opens (if it was closed); a channel without a location
		in it (a stream, a DAB+ / DVB-T2 station) leaves the cursor on the row set at filling: setCurrent on a reference that is not
		in the list puts the cursor on the first row (Components/ServiceList.py)."""
		if ref is None or not ref.valid():
			return
		if self.hdsPeRadacinaSateliti():
			self.hdsArataCanalul(ref)
			return
		self.setCurrentSelection(ref)

	# ---- variants of the same channel on the same satellite (Components/HdsVarianteCanal.py): MENU, "Other variants (N)"
	def hdsListaCuVariante(self):
		"""The current list shows a single variant of each channel: a list from lamedb or the satellite list."""
		if getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return False
		if self.hdsPeRadacinaSateliti():
			return True
		este = getattr(self.servicelist, "hdsListaDinLamedb", None)
		return este is not None and este(self.getRoot())

	def hdsVarianteleRandului(self, ref):
		"""Variants hidden in the current list behind the row (Components/ServiceList.hdsAscunse), in order; [] in
		bouquets, on folders and in move / edit."""
		if ref is None or not ref.valid() or ref.flags & (eServiceReference.isDirectory | eServiceReference.isMarker):
			return []
		if ref.type != 1 or ref.getPath() or not self.hdsListaCuVariante():
			return []
		ascunse = getattr(self.servicelist, "hdsAscunse", None) or {}
		if not ascunse:
			return []
		try:
			from Components import HdsVarianteCanal
			return [v for v in HdsVarianteCanal.alternative(ref.toCompareString())
				if ascunse.get(v.ref) is not None and ascunse[v.ref] == ref]
		except Exception as e:
			print("[ChannelSelection] variantele: %s" % e)
			return []

	def hdsCateVariante(self, ref):
		return len(self.hdsVarianteleRandului(ref))

	def hdsAlegeVarianta(self):
		ref = self.getCurrentSelection()
		alte = self.hdsVarianteleRandului(ref)
		if not alte:
			return
		from Components import HdsVarianteCanal
		acum = self.session.nav.getCurrentlyPlayingServiceReference()
		acum = acum.toCompareString() if acum is not None and acum.valid() else ""
		lista = [(HdsVarianteCanal.text_varianta(v, acum=(v.ref == acum)), v.ref) for v in alte]
		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(self.hdsVariantaAleasa, ChoiceBox, title=_("Alte variante ale canalului"),
			list=lista)

	def hdsVariantaAleasa(self, ales=None):
		"""Chosen variant: from now on it is shown in lists (remembered), the backup does not replace it until the next zap, the
		list is set on it and the channel starts as with OK."""
		if not ales:
			return
		from Components import HdsVarianteCanal
		HdsVarianteCanal.alege(ales[1])
		try:
			import sys
			R = sys.modules.get("Components.HdsDvbIRezerva")
			if R is not None:
				R.alesDeOm(ales[1])
		except Exception as e:
			print("[ChannelSelection] varianta aleasa: %s" % e)
		ref = eServiceReference(ales[1])
		if self.hdsPeRadacinaSateliti():
			self.hdsRefaSateliti(cursor=ref)
		else:
			root = self.getRoot()
			if root is not None:
				self.setRoot(root)
			self.setCurrentSelection(ref)
		if self.getCurrentSelection() == ref:
			self.channelSelected()

	def showProviders(self):
		self.hdsAlesDeOm = time.time()  # list chosen by the user (FAV, colors): shown even if empty
		if not self.pathChangeDisabled:
			refstr = '%s FROM PROVIDERS ORDER BY name'%(self.service_types)
			if not self.preEnterPath(refstr):
				ref = eServiceReference(refstr)
				if self.isBasePathEqual(ref):
					self.pathUp()
				else:
					currentRoot = self.getRoot()
					if currentRoot is None or currentRoot != ref:
						self.clearPath()
						self.enterPath(ref)

	def changeBouquet(self, direction):
		if not self.pathChangeDisabled:
			if self.hdsPeRadacinaSateliti() and self.hdsBlocuri:
				# satellite list: next / previous location header
				self.hdsSariLaAntet(direction)
				return
			if len(self.servicePath) > 1:
				#when enter satellite root list we must do some magic stuff..
				ref = eServiceReference('%s FROM SATELLITES ORDER BY satellitePosition'%(self.service_types))
				if self.isBasePathEqual(ref):
					# from a folder of the satellite list (DAB+, DVB-T2, current transponder): back to the list, on the
					# folder; the neighboring row can be a header or a channel, which is not entered
					self.hdsArataSateliti()
					return
				else:
					plecat = self.pathUp()
				if direction < 0:
					self.moveUp()
				else:
					self.moveDown()
				ref = self.getCurrentSelection()
				# in the bouquet list, groups and transponder are not bouquets: CH+ / CH- skip over them
				pasi = 0
				while self.hdsSariInBuchete(ref) and pasi < 10:
					if direction < 0:
						self.moveUp()
					else:
						self.moveDown()
					ref = self.getCurrentSelection()
					pasi += 1
				if self.hdsSariInBuchete(ref):
					ref = plecat
				self.enterPath(ref)

	def hdsSariInBuchete(self, ref):
		"""ref is a group or transponder from the bouquet list (CH+ / CH- do not enter them)."""
		return self.hdsGrupaRandului(ref) is not None or (self.hdsRandInPlus(ref) and "(channelID ==" in (ref.getPath() or ""))

	def inBouquet(self):
		if self.servicePath and self.servicePath[0] == self.bouquet_root:
			return True
		return False

	def atBegin(self):
		return self.servicelist.atBegin()

	def atEnd(self):
		return self.servicelist.atEnd()

	def nextBouquet(self):
		self.changeBouquet(+1)

	def prevBouquet(self):
		self.changeBouquet(-1)

	def showFavourites(self):
		self.hdsAlesDeOm = time.time()  # list chosen by the user (FAV, colors): shown even if empty
		if not self.pathChangeDisabled:
			if not self.preEnterPath(self.bouquet_rootstr):
				if self.isBasePathEqual(self.bouquet_root):
					self.pathUp()
				else:
					currentRoot = self.getRoot()
					if currentRoot is None or currentRoot != self.bouquet_root:
						self.clearPath()
						self.enterPath(self.bouquet_root)

	def keyNumberGlobal(self, number):
		hdsCapLaLista(self)
		# network list: current file numbers, not those from filling (a scan or a file added in the meantime)
		self.hdsReteaLaZi()
		if getattr(self, "hdsNumereRetea", None):
			# network list: digits move the cursor to the operator number (2, then 3 = 23), not to a letter
			self.hdsCifraRetea(number)
			return
		if self.hdsCifreLaNumar():
			# 0.7.8 (NUM1, tamiciav7, LinuxSat 232449 #501006): "Digits lead to channel number" setting enabled
			self.hdsCifraCanal(number)
			return
		unichar = self.numericalTextInput.getKey(number)
		if len(unichar.encode("utf-8")) == 1:
			self.hdsLiteraTema(unichar)
			self.servicelist.moveToChar(unichar)

	def keyAsciiCode(self):
		hdsCapLaLista(self)
		unichar = chr(getPrevAsciiCode())
		if len(unichar.encode("utf-8")) == 1:
			self.hdsLiteraTema(unichar)
			self.servicelist.moveToChar(unichar)

	def getRoot(self):
		# until the first opening of the list, the list has no root; plugins (AJPanel, VFDControl) request toString() on it
		radacina = self.servicelist.getRoot()
		if radacina is None:
			radacina = getattr(self, "bouquet_root", None)
		return radacina

	def getCurrentSelection(self):
		return self.servicelist.getCurrent()

	def setCurrentSelection(self, service):
		self.servicelist.setCurrent(service)

	def hdsNumeBuchetAfisat(self, nume, ref=None):
		"""Shown name of a bouquet in bouquet selection: Favorites with the default name from the file ("Favourites (TV)")
		translated, as in the title and in the bouquet list; a name chosen by the user remains."""
		if ref is not None and HdsFavorite is not None:
			return HdsFavorite.nume_buchet(ref.toString(), nume)
		return _("Favourites") if nume in ("Favourites (TV)", "Favourites (Radio)", "Favourites") else nume

	def getBouquetList(self):
		bouquets = [ ]
		serviceHandler = eServiceCenter.getInstance()
		if config.usage.multibouquet.value:
			if HdsFavorite is not None:
				randuri = HdsFavorite.buchete_numite(self.bouquet_root.toString())
				return None if randuri is None else [(n, eServiceReference(r)) for r, n in randuri]
			list = serviceHandler.list(self.bouquet_root)
			if list:
				while True:
					s = list.getNext()
					if not s.valid():
						break
					if s.flags & eServiceReference.isDirectory:
						info = serviceHandler.info(s)
						if info:
							bouquets.append((self.hdsNumeBuchetAfisat(info.getName(s), s), s))
				return bouquets
		else:
			info = serviceHandler.info(self.bouquet_root)
			if info:
				if HdsFavorite is not None:
					r = self.bouquet_root.toString()
					nume = HdsFavorite.nume_buchet(r, HdsFavorite._nume_brut(r, HdsFavorite._f()))
					bouquets.append((nume, self.bouquet_root))
				else:
					bouquets.append((self.hdsNumeBuchetAfisat(info.getName(self.bouquet_root), self.bouquet_root), self.bouquet_root))
			return bouquets
		return None

	def getBouquetListCooperant(self, gata, esuat=None):
		"""Cancellable preparation; the caller keeps the returned function for cancellation."""
		if HdsFavorite is None:
			gata(self.getBouquetList())
			return lambda: None
		radacina = self.bouquet_root.toString()
		multiple = bool(config.usage.multibouquet.value)
		furnizor = HdsFavorite._f()
		def referinte():
			if not multiple:
				if eServiceCenter.getInstance().info(self.bouquet_root) is None:
					raise LookupError(radacina)
				return iter((radacina,))
			return (r for r in furnizor.referinte(radacina) if HdsFavorite.steaguri(r) & HdsFavorite.DOSAR)
		pasi = HdsFavorite.pregateste_nume(referinte, F=furnizor, radacina=radacina if multiple else None)
		ceas = eTimer()
		activ = [True]
		def anuleaza():
			if activ[0]:
				activ[0] = False
				ceas.stop()
				pasi.close()
				if anuleaza in self.onClose:
					self.onClose.remove(anuleaza)
		def pas():
			if not activ[0]:
				return
			if (self.bouquet_root.toString() != radacina or bool(config.usage.multibouquet.value) != multiple or
					HdsFavorite._f() is not furnizor):
				anuleaza()
				return
			try:
				next(pasi)
			except StopIteration as rezultat:
				anuleaza()
				gata([(n, eServiceReference(r)) for r, n in rezultat.value])
				return
			except LookupError:
				anuleaza()
				gata(None if multiple else [])
				return
			except Exception as eroare:
				anuleaza()
				if esuat is not None:
					esuat(eroare)
				else:
					HdsFavorite._jurnal(eroare)
					gata(None)
				return
			ceas.start(1, True)
		ceas.callback.append(pas)
		self.onClose.append(anuleaza)
		ceas.start(1, True)
		return anuleaza

	HDS_CIFRE_MS = 1500     # how long to wait for the next digit of an operator number in the network list

	def hdsCifraRetea(self, cifra):
		"""A digit in the network list: the number typed so far (at most 4 digits, as many as radio stations have) moves the cursor to the
		channel with that operator number; a digit that does not continue an existing number starts a new one. After HDS_CIFRE_MS
		without a digit, the number is forgotten."""
		text = (getattr(self, "hdsCifreText", "") + str(cifra))[-4:]
		ref = self.hdsNumarInRetea(int(text))
		if ref is None and len(text) > 1:
			text = str(cifra)
			ref = self.hdsNumarInRetea(cifra)
		self.hdsCifreText = text
		if ref is not None:
			self.setCurrentSelection(ref)
		ceas = getattr(self, "hdsCeasCifre", None)
		if ceas is None:
			ceas = self.hdsCeasCifre = eTimer()
			ceas.callback.append(self.hdsUitaCifrele)
		self.hdsCifreGratii = 0
		self.hdsCifrePornit = (time.monotonic(), self.HDS_CIFRE_MS)
		ceas.start(self.HDS_CIFRE_MS, True)

	def hdsUitaCifrele(self):
		# HBV1312A: timer comes before keys in the queue (lib/base/ebase.cpp); after an interface freeze
		# (delayed timer), digits in the queue are read first, as in the NumberZap window on the bar
		pornit = getattr(self, "hdsCifrePornit", None)
		gratii = getattr(self, "hdsCifreGratii", 0)
		if pornit is not None and gratii < 5:
			ceas = getattr(self, "hdsCeasCifre", None)
			intarziere = (time.monotonic() - pornit[0]) * 1000 - pornit[1]
			# first time a short pass anyway (keys already arrived), then only if the timer arrived late
			if ceas is not None and (gratii == 0 or intarziere > 150):
				self.hdsCifreGratii = gratii + 1
				self.hdsCifrePornit = (time.monotonic(), 200)
				ceas.start(200, True)
				return
		self.hdsCifreText = ""

	def hdsCifreLaNumar(self):
		"""0.7.8 (NUM1, tamiciav7, LinuxSat 232449 #501006, Octagon SF8008 0.7.7): config.usage.hds_lista_cifre_numar
		(Components/HdsListaSetari, Channel list and web settings /settings?id=hds_lista_canale). Yes: digits in the list move the
		cursor to the channel with that number (same numbering as in the list and on the bar). No (factory default, as before):
		digits jump to the first letter of the key (NumericalTextInput). When moving a channel, digits remain as before."""
		s = getattr(config.usage, "hds_lista_cifre_numar", None)
		if s is None or s.value is not True:
			return False
		return not getattr(self, "movemode", False)

	def hdsCifraCanal(self, cifra):
		"""A digit in the list with the setting enabled: the number typed so far (at most 4 digits, like the NumberZap window on the bar) moves
		the cursor to the channel with that number, in its bouquet (the list enters the bouquet, like zapToNumber, but without zap: OK
		starts the channel). A digit that does not continue an existing number starts a new one; a number without a channel does not move the
		cursor. After HDS_CIFRE_MS without a digit, the number is forgotten."""
		text = (getattr(self, "hdsCifreText", "") + str(cifra))[-4:]
		ref, buchet = self.hdsCautaNumarCanal(int(text))
		# a number without a channel (missing or Fast Scan numbered mark) remains a number start as long as there is a channel with a longer
		# number (12 mark, 123 channel: 1, 2, 3 = 123); otherwise the digit starts a new number
		if ref is None and len(text) > 1 and not self.hdsNumarPoateContinua(text):
			text = str(cifra)
			ref, buchet = self.hdsCautaNumarCanal(cifra)
		self.hdsCifreText = text.lstrip("0")
		if ref is not None:
			self.hdsMergiLaCanal(ref, buchet)
		ceas = getattr(self, "hdsCeasCifre", None)
		if ceas is None:
			ceas = self.hdsCeasCifre = eTimer()
			ceas.callback.append(self.hdsUitaCifrele)
		self.hdsCifreGratii = 0
		self.hdsCifrePornit = (time.monotonic(), self.HDS_CIFRE_MS)
		ceas.start(self.HDS_CIFRE_MS, True)

	def hdsCautaNumarCanal(self, numar):
		"""The channel with number `numar` and its bouquet, without marks. First in the shown bouquet, with the numbers to the left of
		the rows (getBouquetNumOffset: extension folders and groups start from 1), then in the entire numbering, as on the
		bar (hdsCanalLaNumar). -> (ref or None, bouquet or None)."""
		if numar <= 0:
			return None, None
		try:
			root = self.getRoot()
			if root is not None and getattr(self.servicelist, "mode", None) == ServiceList.MODE_FAVOURITES:
				k = numar - self.getBouquetNumOffset(root)
				if k > 0:
					ref, rest = hds_canal_in_buchet(eServiceCenter.getInstance(), root, k)
					if not rest:
						# the number belongs to a row in the shown bouquet: the channel, or (None, 0) a Fast Scan numbered mark, which holds the
						# number without starting anything; the list remains here (does not switch to another bouquet with the same number)
						if ref is not None and ref.valid() and not (ref.flags & eServiceReference.isMarker):
							return ref, None
						return None, None
			ref, buchet = self.hdsCanalLaNumar(numar)
		except Exception as e:
			print("[ChannelSelection] cifrele in lista: %r" % (e,))
			return None, None
		if ref is None or not ref.valid() or (ref.flags & eServiceReference.isMarker):
			return None, None
		return ref, buchet

	def hdsNumarPoateContinua(self, text):
		"""True when `text` (typed digits) can still become the number of a channel with one more digit: under 4 digits and at least
		int(text) * 10 numbered channels, in the shown bouquet (with the numbers to its left) or in the entire numbering. Bouquets
		are counted only up to the threshold (hds_numara_urmatorul, with the count remembered), not all at each digit."""
		if len(text) >= 4:
			return False
		prag = int(text) * 10
		try:
			serviceHandler = eServiceCenter.getInstance()
			root = self.getRoot()
			if root is not None and getattr(self.servicelist, "mode", None) == ServiceList.MODE_FAVOURITES:
				if self.getBouquetNumOffset(root) + hds_numar_canale(serviceHandler, root) >= prag:
					return True
			if not config.usage.multibouquet.value:
				return hds_numar_canale(serviceHandler, self.bouquet_root) >= prag
			if getattr(config.usage, "alternative_number_mode", None) and config.usage.alternative_number_mode.value:
				return root is not None and hds_numar_canale(serviceHandler, root) >= prag
			stare = hds_stare_numerotare(self.bouquetNumOffsetCache, serviceHandler, self.bouquet_root)
			while stare["n"] < prag and stare["i"] < len(stare["buchete"]):
				hds_numara_urmatorul(self.bouquetNumOffsetCache, serviceHandler, stare)
			return stare["n"] >= prag
		except Exception as e:
			print("[ChannelSelection] cifrele in lista, numarul mai lung: %r" % (e,))
			return False

	def hdsMergiLaCanal(self, ref, buchet):
		"""Cursor on `ref`; if the list shows a different location than its bouquet, the list first enters the bouquet (like zapToNumber)."""
		if buchet is not None:
			root = self.getRoot()
			if root is None or root != buchet:
				self.clearPath()
				if self.bouquet_root != buchet:
					self.enterPath(self.bouquet_root)
				self.enterPath(buchet)
		self.setCurrentSelection(ref)

	def keyNumber0(self, num):
		hdsCapLaLista(self)
		self.hdsReteaLaZi()
		if getattr(self, "hdsNumereRetea", None) and getattr(self, "hdsCifreText", ""):
			# network list: 0 after another digit is part of the number (10, 20, 1001)
			self.hdsCifraRetea(0)
			return
		if getattr(self, "hdsCifreText", "") and self.hdsCifreLaNumar():
			# "Digits lead to channel number" setting: 0 after another digit is part of the number (10, 20, 100)
			self.hdsCifraCanal(0)
			return
		if len(self.servicePath) > 1:
			self.keyGoUp()
		else:
			self.keyNumberGlobal(num)

	# HDSatelit: EXIT works as BACK (hdsTastaExit, linked in TV list, radio list and simple selection): in a folder (bouquet,
	# satellite, provider, network list, transponder) the list goes up one level, with the cursor on the folder it exited
	# from (keyGoUp, like the 0 key); in the top list EXIT closes the list, as before. In IPTV groups, going up is
	# done by hdsUrcaDinIptv. In move and edit, EXIT only finishes the move/edit (ChannelSelectionEditActionMap).
	def hdsInapoi(self):
		"""EXIT in a folder: the list goes up one level. -> False in the top list, in move and in edit."""
		if self.pathChangeDisabled or getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return False
		if len(self.servicePath) <= 1:
			return False
		self.keyGoUp()
		return True

	def hdsTastaExit(self):
		"""EXIT and Back go up one level; only the top list closes. With "EXIT in the channel list" = "Close the list"
		(config.usage.hds_exit_lista) or the Neutrino key layout, EXIT closes the list from any level."""
		direct = getattr(self, "hdsPeSatelitDirect", None)
		if direct is not None and direct() and self.hdsInapoi():
			return
		if sens_tasta("channel_list", "exit", config=config) != "close_list":
			urca_iptv = getattr(self, "hdsUrcaDinIptv", None)
			if urca_iptv is not None and urca_iptv():
				return
			if self.hdsInapoi():
				return
		anuleaza = getattr(self, "hdsAnuleazaPrevizualizarea", None)
		if anuleaza is not None:
			anuleaza()
		inchide = getattr(self, "cancel", None)
		if inchide is None:
			inchide = self.close
		inchide()

	def keyGoUp(self):
		if len(self.servicePath) > 1:
			if self.isBasePathEqual(self.bouquet_root):
				self.showFavourites()
			else:
				ref = eServiceReference('%s FROM SATELLITES ORDER BY satellitePosition'%(self.service_types))
				if self.isBasePathEqual(ref):
					self.hdsArataSateliti()
				else:
					ref = eServiceReference('%s FROM PROVIDERS ORDER BY name'%(self.service_types))
					if self.isBasePathEqual(ref):
						self.showProviders()
					else:
						self.showAllServices()

	def nextMarker(self):
		hdsCapLaLista(self)
		self.servicelist.moveToNextMarker()

	def prevMarker(self):
		hdsCapLaLista(self)
		self.servicelist.moveToPrevMarker()

	# HDSatelit: channel search (TEXT key or MENU > Channel search) Search
	# remembers text, filters and cursor (memory in Screens/HdsCautareCanale.py, one for the TV list and one for the radio
	# list). After a channel is started from the results, the next opening of the list reopens the search
	# (hdsRedeschideCautarea), with the cursor on the channel; EXIT from it leads to the regular list, with filters kept for TEXT.
	def hdsCautareTasta(self):
		if sens_tasta("channel_list", "text", config=config) == "search_channels":
			self.hdsCautare()
		else:
			from Screens.InfoBar import hdsTeletextSauMesaj
			hdsTeletextSauMesaj(self)
		return 1

	def hdsCautare(self, redeschisa=False):
		if getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return
		from Screens.HdsCautareCanale import HdsCautareCanale
		# in the radio list, the small radio bar (RadioInfoBar, self.info) would remain drawn over the bottom of the
		# search: it is hidden while the search is open and returns upon return, as with RassInteractive
		info = getattr(self, "info", None)
		self.hdsInfoAscuns = isinstance(info, RadioInfoBar) and info.shown
		if self.hdsInfoAscuns:
			info.hide()
		self.session.openWithCallback(self.hdsCautareGata, HdsCautareCanale, self.mode == MODE_RADIO,
			refCurent=self.hdsRefPornita(), redeschisa=redeschisa)

	def hdsCautareGata(self, canal=None):
		if getattr(self, "hdsInfoAscuns", False):
			self.hdsInfoAscuns = False
			self.info.show()
		if canal is not None:
			self.hdsTineMinteZapul(canal)
			self.hdsLaCanal(canal)
		# the search reopened by hdsRedeschideCautarea opened before the list was shown, and Session.popCurrent restores the
		# state from then (hidden) upon return: after EXIT from the search, the list is shown here. A list that has just
		# closed (chosen channel) is no longer executing.
		if getattr(self, "execing", False) and not getattr(self, "shown", True):
			self.show()

	def hdsRefPornita(self):
		"""Reference (text) of the currently started channel, or None."""
		try:
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			return ref.toString() if ref is not None and ref.valid() else None
		except Exception:
			return None

	def hdsTineMinteZapul(self, canal):
		"""The channel chosen in the search results starts and the list closes: at its next opening, the search
		reopens (Screens/HdsCautareCanale.dupa_zap). Not in simple channel selection (timer: nothing starts), not
		in move or bouquet editing (hdsLaCanal does nothing then) and not for a TV channel chosen in the radio
		list search (the user switches to TV, the radio list is no longer its place)."""
		if not hasattr(self, "doContext") or getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return
		radio = self.mode == MODE_RADIO
		if radio and not getattr(canal, "radio", True):
			return
		if not eServiceReference(canal.ref).valid():
			return
		try:
			from Screens.HdsCautareCanale import dupa_zap
		except ImportError:
			return
		dupa_zap(radio, canal.ref)

	def hdsRedeschideCautarea(self, alesDeOm=False):
		"""Upon opening the list (onExecBegin), after a channel started from search results: the search reopens over the
		list, with the same filters and the cursor on the channel; the list is no longer shown in the meantime (Session.execBegin
		does not show it when its execBegin opened another screen). de_redeschis clears the mark at the first question, so
		returning to the list after EXIT from the search does not reopen it. Not when the user requested a list group
		right then (FAV, colored keys on the bar), in move or in bouquet
		editing. Runs from onExecBegin (Session.execBegin): an exception here would exit from execBegin and stop the interface,
		so any error is written to the log, the search memory is forgotten (not attempted at the next opening) and the
		list remains open as usual."""
		try:
			from Screens.HdsCautareCanale import de_redeschis
		except Exception as e:
			# not only ImportError: any error loading the module would also exit from execBegin
			if not isinstance(e, ImportError):
				print("[ChannelSelection] redeschiderea cautarii: %s: %s" % (e.__class__.__name__, e))
			return
		radio = self.mode == MODE_RADIO
		try:
			if not de_redeschis(radio, self.hdsRefPornita()) or alesDeOm or not self.hdsPoateCauta():
				return
			self.hdsCautare(redeschisa=True)
		except Exception as e:
			print("[ChannelSelection] redeschiderea cautarii: %s: %s" % (e.__class__.__name__, e))
			try:
				from Screens.HdsCautareCanale import uita_cautarea
				uita_cautarea(radio)
			except Exception:
				pass

	def hdsPunePeLista(self, ref, canal):
		"""Puts the list on the found channel: in the current list if it is there (e.g., in favorites), otherwise in
		the stream's bouquet (T2 / DAB+ / internet) or in its satellite from "Satellites" ("All" only for a channel without
		a location there), so that up/down from InfoBar can go further from
		there. A channel that no list shows (e.g., a service type missing from service_types) leaves the list
		untouched. -> True if the list reached the channel."""
		# setCurrent moves the cursor to the end of the list when it does not find the reference: the old cursor is put back
		vechi = self.getCurrentSelection()
		self.servicelist.setCurrent(ref)
		if self.getCurrentSelection() == ref:
			return True
		if canal.buchet and config.usage.multibouquet.value and canal.buchet.endswith(".radio") == (self.mode == MODE_RADIO):
			bref = eServiceReference('1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % (2 if canal.buchet.endswith(".radio") else 1, canal.buchet))
			self.clearPath()
			self.enterPath(self.bouquet_root)
			self.enterPath(bref)
		elif canal.buchet and canal.buchet.endswith(".radio") == (self.mode == MODE_RADIO) and self.hdsBuchetInSateliti(canal.buchet):
			# "more bouquets" off: the DAB+ / DVB-T2 bouquet from satellite stays as a folder in "Satellites"
			self.hdsDeschideSateliti(intra=False)
			intrare = self.hdsIntrareSatelit(ref)
			if intrare is None:
				return False
			self.enterPath(intrare)
		elif not canal.buchet and ("(type == %d)" % canal.stype) in self.service_types:
			# HDSatelit: in the "Satellites" list, with the channel location open (satellite, cable
			# or terrestrial), not in "All": the list is remembered at zap, and the down arrow reopens it there
			self.hdsDeschideSateliti(canal=ref)
			if self.getCurrentSelection() == ref:
				return True
			if self.hdsIntrareSatelit(ref) is None:
				self.showAllServices()
		else:
			if vechi is not None and vechi.valid():
				self.servicelist.setCurrent(vechi)
			return False
		self.servicelist.setCurrent(ref)
		return self.getCurrentSelection() == ref

	def hdsLaCanal(self, canal):
		ref = eServiceReference(canal.ref)
		if ref.valid():
			self.hdsPunePeLista(ref, canal)

	def hdsBuchetInSateliti(self, fisier):
		"""The DAB+ / DVB-T2 bouquet from satellite `fisier` has a folder in "Satellites" (it exists and is in bouquets.*)."""
		try:
			from Components import HdsIndexCanale as X
			lista = "radio" if fisier.endswith(".radio") else "tv"
			return any(f == fisier for _fel, f in X.buchete_fluxuri(lista))
		except Exception:
			return False

	# ---------------------------------------------------------------- List header (Components/HdsCapLista.py)
	# "TV | Radio" tab, list group row (All, Satellites, Providers, Favorites, Menu) and "Search channel..." row above
	# the list, plus long-press OK = search. Only initialized by ChannelSelection, ChannelSelectionRadio and
	# SimpleChannelSelection (hdsPornesteCapul, with the same `type(self) is ...` guard as skinName), not by plugin
	# classes derived from them or from ChannelSelectionBase: the key map here takes OK before their maps. The header
	# is only visible in image skin screens (HdsListaCanale*, requested first via skinName); with a skin lacking
	# them, nothing is drawn (hdsCapInSkin): arrows remain for the list, long-press OK still opens search. The header
	# is built from text sources (StaticText), not labels: a GUI component missing from the skin still gets an instance
	# and writes "skin is missing element" to the log (Components/GUISkin.py), and a second list (eListbox) would bind
	# arrows itself (ListboxActions, lib/gui/elistbox.cpp) and the first one created would take the channel list's arrows
	# too. Sources have text only when their element is visible (ConditionalShowHide in skin): hdsCapFond = header
	# backgrounds (empty during move and bouquet editing, when the header is not used), hdsCapFocus* = focused
	# row, hdsCap<Tv|Radio>Selected = current list pill, hdsCap<Tv|Radio> = other list pill, hdsCapG<i> = group pill,
	# hdsCapG<i>Selected = current list group pill (with "‹ " in front when the list is in its own folder: OK
	# goes up), hdsCapG<i>Cursor = line below the pill where the group row cursor is.

	# Three sources for each of the HDS_CAP_GRUPE pills in the group row (hdsCapG<i>, ...Selected, ...Cursor); the last one's
	# background (Menu) has its own source, hdsCapG4Fond: simple channel selection does not have the list menu.
	CAP_SURSE = ("hdsCapFond", "hdsCapFocusFila", "hdsCapFocusGrupe", "hdsCapFocusCauta", "hdsCapTv", "hdsCapTvAles",
		"hdsCapRadio", "hdsCapRadioAles", "hdsCapCauta", "hdsCapIndiciu",
		"hdsCapG0", "hdsCapG0Ales", "hdsCapG0Cursor", "hdsCapG1", "hdsCapG1Ales", "hdsCapG1Cursor",
		"hdsCapG2", "hdsCapG2Ales", "hdsCapG2Cursor", "hdsCapG3", "hdsCapG3Ales", "hdsCapG3Cursor",
		"hdsCapG4", "hdsCapG4Ales", "hdsCapG4Cursor", "hdsCapG4Fond")

	def hdsPornesteCapul(self):
		if HdsCapLista is None:
			return
		self.hdsCap = HdsCapLista.Cap()
		# Extra rows for the bouquet list (hdsRanduriBuchete), requested by the list on every fill.
		self.servicelist.hdsEcran = weakref.ref(self)
		# Simple channel selection (SimpleChannelSelection) does not have the list menu: no last pill.
		self.hdsCap.grupe = HDS_CAP_GRUPE if hasattr(self, "doContext") else HDS_CAP_GRUPE - 1
		self.hdsCapDesenat = None
		for nume in self.CAP_SURSE:
			self[nume] = StaticText("")
		self["hdsCapCauta"].setText(_("Caută canal…"))
		self["hdsCapIndiciu"].setText(self.hdsIndiciuCautare())
		self["hdsFelAles"] = StaticText("")
		self["hdsAcumEticheta"] = StaticText("")
		self["hdsAcumNume"] = StaticText("")
		# DAB+ / DVB-T2 bouquets from satellite: text over the list when the bouquet is empty and their folder text in the right
		# panel (instead of the program, which a folder does not have).
		self["hdsListaGoala"] = StaticText("")
		self["hdsDespreAles"] = StaticText("")
		self["hdsDespreAles2"] = StaticText("")
		self["HdsCapActions"] = HdsTacutActionMap(["HdsListaCanaleActions"],
			{
				"okApasat": self.hdsCapOkApasat,
				"okLung": self.hdsCapOkLung,
				"okEliberat": self.hdsCapOkEliberat,
				"sus": self.hdsCapSus,
				"jos": self.hdsCapJos,
				"stanga": self.hdsCapStanga,
				"dreapta": self.hdsCapDreapta,
				"repetat": self.hdsCapRepetat,
			}, -1)
		self.hdsCapPornit = True
		self.onLayoutFinish.append(self.hdsCapLaLayout)

	def hdsAspectEcrane(self):
		""""Large list" chosen: theme's HdsListaCanaleMare... screen before the standard one (Components/HdsAspectLista)."""
		try:
			from Components.HdsAspectLista import ecrane
			self.skinName = ecrane(list(self.skinName))
		except Exception as e:
			print("[ChannelSelection] aspectul listei: %s" % e)

	def hdsGestMouse(self, fel, x=None, y=None, clicuri=1, **kwargs):
		"""Route the visible header and Cascade labels through the native actions."""
		if (fel not in ("clic", "dublu") or x is None or y is None
				or not getattr(self, "hdsCapPornit", False) or not self.hdsCapActiv()):
			return None
		from Components.HdsMouseEcran import _widgeturi, _dreptunghi
		cascade = getattr(self, "hdsCascada", None)
		for name, component, inst in _widgeturi(self):
			if not name or not name.startswith(("hdsCap", "columns_", "list")) or not inst.isVisible():
				continue
			left, top, width, height = _dreptunghi(inst)
			if not (left <= x < left + width and top <= y < top + height):
				continue
			if name == "list":
				# Let the standard mouse handler select, scroll or confirm the row.
				if self.hdsCap.focus is not HdsCapLista.LISTA:
					self.hdsCapInLista()
				return None
			if name.startswith("columns_") and cascade:
				return cascade.click(name, fel == "dublu" or clicuri >= 2)
			if not name.startswith("hdsCap") or not self[name].getText():
				continue
			key = name[6:].removesuffix("Ales")
			if key not in ("Tv", "Radio", "Cauta") and key not in ("G0", "G1", "G2", "G3", "G4"):
				continue
			result = {"facut": "buton", "ecran": type(self).__name__, "nume": name}
			self.hdsCapInLista()
			if key == "Cauta":
				self.hdsCautare()
			elif key in ("Tv", "Radio"):
				if (self.mode == MODE_RADIO) != (key == "Radio"):
					self.hdsComutaLista(False)
			elif int(key[1]) < self.hdsCap.grupe:
				self.hdsAlegeGrupa(int(key[1]))
			return result
		return None

	def hdsCapLaLayout(self):
		self.hdsCapVazut = self.hdsCapInSkin() and self.servicelist.instance is not None
		self.hdsDeseneazaCapul()

	def hdsGestMouse(self, fel, x=None, y=None, pasi=0, **optiuni):
		if fel not in ("clic", "dublu") or not getattr(self, "hdsCapPornit", False) or not self.hdsCapActiv():
			return None
		from Components.HdsMouseEcran import punctInWidget
		zone = [("hdsCapTv", "tv"), ("hdsCapTvAles", "tv"),
			("hdsCapRadio", "radio"), ("hdsCapRadioAles", "radio"), ("hdsCapCauta", "cauta")]
		for i in range(self.hdsCap.grupe):
			zone.extend((key, i) for key in ("hdsCapG%d" % i, "hdsCapG%dAles" % i))
		for key, actiune in zone:
			sursa = self.get(key)
			for renderer in getattr(self, "renderer", ()):
				if getattr(renderer, "source", None) is sursa and sursa is not None and punctInWidget(renderer, x, y) is not None:
					if actiune in ("tv", "radio"):
						if (self.mode == MODE_RADIO) != (actiune == "radio"):
							self.hdsComutaLista()
					elif actiune == "cauta":
						self.hdsCautare()
					else:
						self.hdsAlegeGrupa(actiune)
					return {"facut": "ok", "ecran": type(self).__name__, "nume": key}
		return None

	def hdsCapInSkin(self):
		"""Screen skin draws the header (has an element bound to the search row source)."""
		sursa = self["hdsCapCauta"]
		return any(getattr(r, "source", None) is sursa for r in self.renderer)

	def hdsCapActiv(self):
		"""Arrows and OK reach the header: header is visible, and the list is not in move or bouquet editing mode."""
		return self.hdsCapVazut and self.hdsPoateCauta()

	def hdsPoateCauta(self):
		return not getattr(self, "movemode", False) and getattr(self, "bouquet_mark_edit", OFF) == OFF

	def hdsCapEtichete(self):
		"""Group row pill texts, like colored keys (same translations), then the list menu."""
		etichete = [_("All"), _("Satellites"), _("Provider"), hdsEtichetaBuchete(), _("Menu")]
		return etichete[:self.hdsCap.grupe]

	def hdsIndiciuCautare(self):
		text = sens_tasta("channel_list", "text", config=config) == "search_channels"
		lung = sens_tasta("channel_list", "ok", lung=True, config=config) == "search_channels" \
			and not self.hdsOkPrevizualizeaza()
		if text and lung:
			return _("TEXT sau OK ținut apăsat")
		if text:
			return _("TEXT sau MENU")
		if lung:
			return _("OK ținut apăsat sau MENU")
		return _("MENU sau OK pe Caută canal")

	def hdsGrupaCurenta(self):
		"""Group where the list is currently (index from HdsCapLista.GRUPE_LISTEI, after path root), or None."""
		if not self.servicePath:
			return None
		baza = self.servicePath[0]
		if baza == self.bouquet_root:
			return HdsCapLista.GRUPE_LISTEI.index("showFavourites")
		cale = baza.getPath() or ""
		if "FROM SATELLITES" in cale:
			return HdsCapLista.GRUPE_LISTEI.index("showSatellites")
		if "FROM PROVIDERS" in cale:
			return HdsCapLista.GRUPE_LISTEI.index("showProviders")
		if baza == eServiceReference("%s ORDER BY name" % self.service_types):
			return HdsCapLista.GRUPE_LISTEI.index("showAllServices")
		return None

	def hdsDeseneazaCapul(self):
		"""Focused row (colored bar), current list tab, group pills and list selection (off while focus is
		in the header). In move and bouquet editing mode, the header is not used: all sources empty."""
		self["key_text"].setText("TEXT  " + _("Căutare") if
			sens_tasta("channel_list", "text", config=config) == "search_channels" else "")
		if not self.hdsCapVazut:
			return
		vazut = self.hdsPoateCauta()
		focus = self.hdsCap.focus if vazut else HdsCapLista.LISTA
		radio = self.mode == MODE_RADIO
		curenta = self.hdsGrupaCurenta()
		inDosar = len(self.servicePath) > 1
		# In a network list, the hint says what digits do (operator number), not how to search.
		retea = bool(getattr(self, "hdsNumereRetea", None))
		indiciuCautare = self.hdsIndiciuCautare()
		stare = (vazut, focus, radio, curenta, inDosar, self.hdsCap.grupa, retea, indiciuCautare)
		if stare == self.hdsCapDesenat:
			return
		self.hdsCapDesenat = stare
		texte = {}
		if vazut:
			tv, rd = _("TV"), _("Radio")
			indiciu = _("Cifrele: numărul operatorului") if retea else indiciuCautare
			texte.update({"hdsCapFond": "1", "hdsCapCauta": _("Caută canal…"), "hdsCapIndiciu": indiciu,
				"hdsCapG4Fond": "1" if self.hdsCap.grupe > 4 else "",
				"hdsCapFocusFila": "1" if focus == HdsCapLista.FILA else "",
				"hdsCapFocusGrupe": "1" if focus == HdsCapLista.GRUPE else "",
				"hdsCapFocusCauta": "1" if focus == HdsCapLista.CAUTA else "",
				"hdsCapTvAles": "" if radio else tv, "hdsCapTv": tv if radio else "",
				"hdsCapRadioAles": rd if radio else "", "hdsCapRadio": "" if radio else rd})
			for i, eticheta in enumerate(self.hdsCapEtichete()):
				if i == curenta:
					texte["hdsCapG%dAles" % i] = ("‹ " + eticheta) if inDosar else eticheta
				else:
					texte["hdsCapG%d" % i] = eticheta
				if focus == HdsCapLista.GRUPE and i == self.hdsCap.grupa:
					texte["hdsCapG%dCursor" % i] = "1"
		for nume in self.CAP_SURSE:
			text = texte.get(nume, "")
			if self[nume].getText() != text:
				self[nume].setText(text)
		self.servicelist.instance.setSelectionEnable(1 if focus is HdsCapLista.LISTA else 0)

	def hdsCapInLista(self):
		self.hdsCap.inLista()
		self.hdsDeseneazaCapul()

	def hdsCapLaDeschidere(self):
		"""List opens with the cursor inside it, or on the tab when arrived here from the other list's tab."""
		self.hdsCap.inLista()
		self.hdsCap.okApasat = False
		if hds_cap_urmator_ia() == HdsCapLista.FILA and self.hdsCapActiv():
			self.hdsCap.focus = HdsCapLista.FILA
		self.hdsDeseneazaCapul()
		self.hdsActualizeazaAcum()

	def hdsCapLaInceput(self):
		try:
			return self.servicelist.getCurrentIndex() <= 0
		except Exception:
			return False

	def hdsCapFapta(self, fapta):
		"""Does what the header decided. -> 0 when the key remains for the list (priority map -1 leaves it further)."""
		if fapta == HdsCapLista.TRECE:
			return 0
		if fapta == HdsCapLista.MUTAT:
			self.hdsDeseneazaCapul()
		elif fapta == HdsCapLista.COMUTA:
			self.hdsComutaLista()
		elif fapta == HdsCapLista.CAUTARE:
			self.hdsCautare()
		elif fapta == HdsCapLista.GRUPA:
			self.hdsAlegeGrupa(self.hdsCap.grupa)
		elif fapta == HdsCapLista.OK_LISTA:
			self.hdsDeseneazaCapul()
			self.channelSelected()
		return 1

	def hdsAlegeGrupa(self, i):
		"""OK on a group row pill: chosen group (like a colored key), list menu (like MENU), or, on the group where the list
		already is and from one of its folders (a satellite, a provider, a bouquet), going back up to the group (like key 0).
		After selection, the cursor is in the list."""
		if i == HdsCapLista.MENIU:
			if hasattr(self, "doContext"):
				self.doContext()
			return
		if i == self.hdsGrupaCurenta() and len(self.servicePath) > 1:
			self.keyGoUp()
		else:
			getattr(self, HdsCapLista.GRUPE_LISTEI[i])()
		self.hdsCapInLista()

	def hdsCapSus(self):
		self.hdsLateralBuchetApasat = False
		if self.hdsNeutrinoInLista():
			return 0
		return self.hdsCapFapta(self.hdsCap.sus(self.hdsCapActiv(), self.hdsCapLaInceput(), self.hdsGrupaCurenta()))

	def hdsCapJos(self):
		self.hdsLateralBuchetApasat = False
		if self.hdsNeutrinoInLista():
			return 0
		return self.hdsCapFapta(self.hdsCap.jos(self.hdsCapActiv(), self.hdsGrupaCurenta()))

	def hdsCapStanga(self):
		self.hdsNeutrinoInLista()
		self.hdsLateralBuchetApasat = self.hdsLateralBuchet(-1)
		if self.hdsLateralBuchetApasat:
			return 1
		fapta = self.hdsCap.lateral(self.hdsCapActiv(), -1)
		if fapta == HdsCapLista.TRECE and self.hdsPaginaPesteCapat(-1):
			return 1
		return self.hdsCapFapta(fapta)

	def hdsCapDreapta(self):
		self.hdsNeutrinoInLista()
		self.hdsLateralBuchetApasat = self.hdsLateralBuchet(1)
		if self.hdsLateralBuchetApasat:
			return 1
		fapta = self.hdsCap.lateral(self.hdsCapActiv(), 1)
		if fapta == HdsCapLista.TRECE and self.hdsPaginaPesteCapat(1):
			return 1
		return self.hdsCapFapta(fapta)

	def hdsNeutrinoInLista(self):
		from Components.HdsTasteRapide import asezare_neutrino
		if not asezare_neutrino(config) or not self.hdsPoateCauta():
			return False
		if self.hdsCap.focus is not HdsCapLista.LISTA:
			self.hdsCapInLista()
		return True

	def hdsLateralBuchet(self, pas):
		from Components.HdsTasteRapide import optiune
		if optiune("hds_asezare_taste", config) != "neutrino_buchete" or not self.hdsPoateCauta():
			return False
		self.hdsCapInLista()
		if pas < 0:
			self.prevBouquet()
		else:
			self.nextBouquet()
		return True

	def hdsPaginaPesteCapat(self, pas):
		"""HDSatelit (request from 16:35): LEFT / RIGHT in the list (focus inside) page up / down; from the first
		row LEFT goes to the last, and from the last RIGHT goes to the first, like UP / DOWN. On the first / last page,
		the key first takes you to the first / last row (0.7.7, BQT, hds_trece_peste_capat). Only on press: key held
		down ("repeated") remains for the list, which stops at the end, so the jump happens once per press. ->
		True if the page moved here (list no longer receives the key)."""
		if self.hdsCap.focus is not HdsCapLista.LISTA or not self.hdsPoateCauta():
			return False
		inst = getattr(self.servicelist, "instance", None)
		if inst is None:
			return False
		try:
			sus = inst.getTopIndex()
		except AttributeError:
			sus = None
		try:
			if sus is None:
				# A enigma2 without getTopIndex: only from the first / last row.
				if (pas < 0 and inst.getCurrentIndex() == 0) or (pas > 0 and inst.atEnd()):
					inst.moveSelection(inst.moveEnd if pas < 0 else inst.moveTop)
					return True
				return False
			inainte = inst.getCurrentIndex()
			inst.moveSelection(inst.pageUp if pas < 0 else inst.pageDown)
			if hds_trece_peste_capat(inainte, inst.getCurrentIndex()):
				inst.moveSelection(inst.moveEnd if pas < 0 else inst.moveTop)
			return True
		except AttributeError as e:
			print("[ChannelSelection] pagina peste capat: %s" % e)
			return False

	def hdsCapLateral(self):
		"""LEFT / RIGHT without direction: like RIGHT, without mode switching."""
		return self.hdsCapDreapta()

	def hdsCapRepetat(self):
		from Components.HdsTasteRapide import optiune
		if (getattr(self, "hdsLateralBuchetApasat", False) and
				optiune("hds_asezare_taste", config) == "neutrino_buchete" and self.hdsPoateCauta()):
			# One bouquet per press; holding should not start paging.
			return 1
		return self.hdsCapFapta(self.hdsCap.repetat(self.hdsCapActiv()))

	def hdsCapOkApasat(self):
		self.hdsNeutrinoInLista()
		self.hdsCap.okApasare()
		return 1

	def hdsCapOkLung(self):
		if self.hdsOkPrevizualizeaza() and self.hdsPoateCauta() and self.hdsCap.okApasat and not self.hdsCap.okLung \
			and self.hdsCap.ok(self.hdsCapActiv()) == HdsCapLista.OK_LISTA:
			# OKP6 (yazoo, forum 1936): with preview, long OK makes the chosen channel the current channel and closes
			# the list; release after does nothing (okLung).
			self.hdsCap.okLung = True
			self.hdsDeseneazaCapul()
			self.hdsFaraPrevizualizare = True
			try:
				self.channelSelected()
			finally:
				self.hdsFaraPrevizualizare = False
			return 1
		poate = self.hdsPoateCauta() and sens_tasta("channel_list", "ok", lung=True,
			config=config) == "search_channels"
		return self.hdsCapFapta(self.hdsCap.okTinut(poate))

	def hdsOkPrevizualizeaza(self):
		"""OKP6: "OK previews channel in channel list" (config.usage.hds_ok_previzualizare, Not factory default),
		only in the bar list (ChannelSelection); other lists (radio, simple selection) remain as before."""
		return False

	def hdsCapOkEliberat(self):
		return self.hdsCapFapta(self.hdsCap.okEliberare(self.hdsCapActiv()))

	def hdsOkDirect(self):
		"""OK from OkCancelActions: ENTER from a keyboard (remote control OK key passes through HdsCapActions)."""
		if self.hdsCapPornit:
			self.hdsNeutrinoInLista()
			self.hdsCapFapta(self.hdsCap.ok(self.hdsCapActiv()))
		else:
			self.channelSelected()

	def hdsComutaLista(self, dinFila=True):
		"""The other list (TV <-> Radio) in the same screen, with focus kept (on the tab, if requested from there). dinFila:
		requested from the header tab (otherwise from the list menu)."""
		self.hdsComutare = True
		try:
			if self.mode == MODE_RADIO:
				self.setModeTv()
			else:
				self.setModeRadio()
		finally:
			self.hdsComutare = False
		self.hdsDeseneazaCapul()

	def hdsPuneFelul(self, ref):
		"""Below the chosen channel name, in the right panel: its type (not the current channel's)."""
		fel = None
		dosar, despre, despre2 = "", "", ""
		if ref is not None and ref.valid():
			fel = HdsCapLista.felul(ref.type, ref.flags, ref.getUnsignedData(0), ref.getPath())
			if fel is None and self.hdsPeRadacinaSateliti():
				# List on satellites: what OK does on a header or on the first row.
				dosar = self.hdsIndiciuSateliti(ref)
			if fel is None and not dosar and ref.flags & eServiceReference.isDirectory:
				dosar, despre, despre2 = self.hdsDespreDosar(ref)
		text = {"tv": _("Canal TV"), "radio": _("Post de radio"), "flux": _("Flux de internet"),
			"date": _("Serviciu de date"), "dab": _("Post DAB+ din satelit"),
			"t2": _("Program DVB-T2 din satelit"), "iptv": _("Canal IPTV")}.get(fel, dosar)
		if fel == "loc":
			from Components import HdsLocuriLista as L
			d = L.locCanal(ref.getPath())
			text = d.get("fel", "") if d else ""
		if self["hdsFelAles"].getText() != text:
			self["hdsFelAles"].setText(text)
		if self["hdsDespreAles"].getText() != despre:
			self["hdsDespreAles"].setText(despre)
		if self["hdsDespreAles2"].getText() != despre2:
			self["hdsDespreAles2"].setText(despre2)

	def hdsIndiciuSateliti(self, ref):
		"""Below the chosen row name in the list on satellites: what OK does on a header or on the first row; "" otherwise."""
		if self.hdsEsteRandulToate(ref):
			return _("OK deschide sau închide toți sateliții")
		poz = self.hdsLocAntet(ref)
		if poz is None:
			return ""
		if poz == HDS_POZ_IPTV and not self.hdsIptvAreSurse():
			return _("OK adaugă lista sau contul tău")
		return _("OK ascunde canalele") if poz in self.hdsDeschise else _("OK arată canalele")

	# ---------------------------------------------------------------- DAB+ / DVB-T2 bouquets from satellite.
	# Their stations are not in lamedb, so they have no place in "All", "Satellites" or "Providers", and with "more bouquets" off
	# (default) the bouquet is not visible either. "Satellites" receives their folder (hdsAdaugaBucheteFluxuri), only for
	# bouquets that exist and are listed in bouquets.tv / bouquets.radio (Components/HdsIndexCanale.buchete_fluxuri). An empty
	# bouquet shows over the list what it is and how to fill it, and OK inside it starts the search (hdsOkPeBuchetGol).

	def hdsNumaraCanale(self, ref):
		n = 0
		lista = eServiceCenter.getInstance().list(ref)
		if lista is None:
			return 0
		while True:
			s = lista.getNext()
			if not s.valid():
				return n
			if not (s.flags & (eServiceReference.isMarker | eServiceReference.isDirectory)):
				n += 1

	def hdsDespreDosar(self, ref):
		"""(type, top text, bottom text) for a DAB+ / DVB-T2 bouquet folder from satellite; ("", "", "")
		for any other folder. The two texts sit above and below the program bar in the right panel."""
		try:
			from Components import HdsIndexCanale as X
			fel = X.fel_buchet_flux(ref.getPath())
			if fel is None:
				return "", "", ""
			sus, jos = X.texte_dosar(fel, self.hdsNumaraCanale(ref))
			return X.fel_dosar_text(fel), sus, jos
		except Exception as e:
			print("[ChannelSelection] dosarul DAB+ / DVB-T2: %s" % e)
			return "", "", ""

	def hdsFelBuchetGol(self, root=None):
		"""'dab' / 't2' when the current list is the DAB+ / DVB-T2 bouquet from satellite and has no stations, otherwise None."""
		if root is None:
			root = self.getRoot()
		if root is None or not root.valid():
			return None
		try:
			from Components import HdsIndexCanale as X
			fel = X.fel_buchet_flux(root.getPath())
		except Exception:
			return None
		if fel is None or self.hdsAreCanale(root):
			return None
		return fel

	def hdsTextGolLoc(self, root=None):
		"""Over an empty group of a location added by an extension: "Loading..." or error."""
		if root is None:
			root = self.getRoot()
		if root is None or not root.valid() or not hds_e_dosar_loc(root.getPath()) or self.hdsAreCanale(root):
			return ""
		from Components import HdsLocuriLista as L
		return L.textGol(root.getPath())

	def hdsPuneListaGoala(self, root=None):
		"""Text over the list: what the DAB+ / DVB-T2 bouquet is and how to fill it, only while empty."""
		if not getattr(self, "hdsCapPornit", False):
			return
		fel = self.hdsFelBuchetGol(root)
		text = ""
		if fel is not None:
			from Components import HdsIndexCanale as X
			text = X.text_buchet_gol(fel)
		else:
			text = self.hdsTextGolLoc(root)
		if self["hdsListaGoala"].getText() != text:
			self["hdsListaGoala"].setText(text)

	def hdsOkPeBuchetGol(self):
		"""OK inside an empty DAB+ / DVB-T2 bouquet from satellite: station search (Screens/ScanerSatelit.py), instead of
		starting the last channel. -> True if it opened the search."""
		if getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return False
		cur = self.getCurrentSelection()
		if cur is not None and cur.valid():
			return False
		fel = self.hdsFelBuchetGol()
		if fel is None:
			return False
		if fel == "dvbi":
			# Empty "Internet channels (DVB-I)" bouquet: newest lists of the country searched now (registries, then reload);
			# when the country has no lists, choosing another country.
			from Components import HdsDvbISetari
			if HdsDvbISetari.faraListe()[0]:
				from Screens.HdsDvbI import HdsDvbISetup
				self.session.openWithCallback(self.hdsDupaCautareFluxuri, HdsDvbISetup)
				return True
			self.hdsCautaDvbI()
			return True
		from Screens.ScanerSatelit import ScanerSatelit
		self.session.openWithCallback(self.hdsDupaCautareFluxuri, ScanerSatelit, "dab" if fel == "dab" else "dvbt2")
		return True

	def hdsCautaDvbI(self):
		"""OK in empty DVB-I bouquet: list search (Components/HdsDvbISetari.cautaAcum); over the list it says it is
		searching, and at the end the list is read again (with found channels or country text without lists)."""
		try:
			from Components import HdsDvbISetari
		except Exception as e:
			print("[ChannelSelection] DVB-I: %s" % e)
			return
		pornita = HdsDvbISetari.cautaAcum(la_gata=self.hdsDupaCautareDvbI)
		if getattr(self, "hdsCapPornit", False):
			# A reload already in progress (started hourly or from web) does not call la_gata: text says so, and the list
			# is rebuilt on the next opening.
			self["hdsListaGoala"].setText(_("Caut cele mai noi liste DVB-I…") if pornita else _("O reîncărcare e deja în curs."))

	def hdsDupaCautareDvbI(self, succes=False, eroare=None):
		if getattr(self, "execing", False):
			self.hdsDupaCautareFluxuri()
		else:
			self.hdsPuneListaGoala()
		# Bouquet remained empty without registry response (no internet): a phrase above the text, so OK doesn't seem to
		# have done nothing.
		try:
			from Components import HdsDvbIRegistru, HdsDvbISetari
			if self.hdsFelBuchetGol() == "dvbi" and not HdsDvbISetari.faraListe()[0] and \
					not (HdsDvbIRegistru.incarca() or {}).get("liste") and getattr(self, "hdsCapPornit", False):
				text = self["hdsListaGoala"].getText()
				self["hdsListaGoala"].setText(_("Registrele DVB-I nu răspund acum. Verifică internetul receptorului și apasă din nou OK.") + "\n\n" + text)
		except Exception as e:
			print("[ChannelSelection] DVB-I dupa cautare: %s" % e)

	def hdsDupaCautareFluxuri(self, *rezultat):
		"""After search, the bouquet may have stations (bouquets reload on save): list is read again, with cursor
		on the started station, if it is in it."""
		root = self.getRoot()
		if root is None or not root.valid():
			return
		self.setRoot(root)
		acum = self.session.nav.getCurrentlyPlayingServiceReference()
		if acum is not None and acum.valid():
			self.setCurrentSelection(acum)

	# HDSatelit: network lists read at scan (Components/HdsRetele.py): each network with operator-given channel numbers
	# has a folder under its location header in "Satellites" (cable: "Targu Jiu Cable · 178 channels, by operator
	# numbers"). In it, channels are in number order, with the operator number in the number column, and digits (in the
	# list and on the bar, InfoBarGenerics.zapToNumber) lead to the operator number. User lists are not touched.

	def hdsReteaRadacinii(self, ref):
		"""Key of the network whose list is `ref` (eServiceReference), or None."""
		if HdsRetele is None or ref is None:
			return None
		try:
			return HdsRetele.retea_din_cale(ref.getPath())
		except Exception as e:
			print("[ChannelSelection] lista retelei: %s" % e)
			return None

	def hdsDosareRetele(self, poz=None):
		"""Folders of network lists for location `poz` (namespace >> 16: cable 0xFFFF, terrestrial 0xEEEE,
		orbital position; None = all locations), for the current mode (TV or radio); without channels of that mode, no
		folder."""
		if HdsRetele is None:
			return []
		loc = None if poz is None else "cablu" if poz == HDS_POZ_CABLU else "terestru" if poz == HDS_POZ_TERESTRU else poz % 3600
		rez = []
		try:
			radio = self.mode == MODE_RADIO
			HdsRetele.generatie()      # Current file, not the one viewed with up to 2 s ago (hdsSemnaturaUmplerii).
			for r in HdsRetele.retele_cu_lista(loc):
				numerotate = [x for x in self.hdsRanduriRetea(r["cheie"], radio) if x[0]]
				if not numerotate:
					continue
				dosar = eServiceReference(HdsRetele.cale_lista(r, self.service_types))
				nume = r.get("nume") or _("Rețeaua %d") % r.get("nid", 0)
				dosar.setName(u"%s · %s" % (nume, _("%s, după numerele operatorului") % self.hdsTextNumar(len(numerotate))))
				rez.append(dosar)
		except Exception as e:
			print("[ChannelSelection] listele retelelor in Sateliti: %s" % e)
		return rez

	def hdsAscundeListaRetea(self):
		"""Hides the chosen row, including after new scans, without changing any bouquet."""
		cheie = self.hdsReteaRadacinii(self.getCurrentSelection())
		if not cheie or not HdsRetele.ascunde_lista(cheie):
			return False
		self.hdsRefaRandulTransponderului()
		return True

	def hdsRanduriRetea(self, cheie, radio):
		"""Network list rows (Components/HdsRetele.randuri_lista) that are in lamedb: [(number or 0, reference)]. A channel read
		at scan and then removed from the channel list does not appear (not even in the number on the folder)."""
		centru = eServiceCenter.getInstance()
		rez = []
		for numar, refstr, _nume in HdsRetele.randuri_lista(cheie, radio):
			ref = eServiceReference(refstr)
			info = centru.info(ref)
			if info is not None and info.getName(ref):
				rez.append((numar, ref))
		return rez

	def hdsUmpleRetea(self, cheie):
		"""Network list `cheie` (root set with justSet): channels with number in operator number order, then network
		channels without number (by name); only channels that are in lamedb (a later scan might have removed
		them). Numbers go in the number column (ServiceList.hdsNumereOperator) and in self.hdsNumereRetea (digits)."""
		numere, adaugate = [], 0
		for numar, ref in self.hdsRanduriRetea(cheie, self.mode == MODE_RADIO):
			self.servicelist.addService(ref)
			adaugate += 1
			if numar:
				numere.append((ref, numar))
				self.hdsNumereRetea.setdefault(numar, ref)
		# FillFinished without sort(): number order remains (finishFill would sort by name in the kernel).
		self.servicelist.l.FillFinished()
		if hasattr(self.servicelist, "hdsNumereOperator"):
			self.servicelist.hdsNumereOperator(numere)
		canal = self.hdsCanalulCurent()
		if canal is not None and canal.valid():
			self.servicelist.setCurrent(canal)
			if self.getCurrentSelection() != canal:
				self.hdsMutaLaRand(0)
		print("[ChannelSelection] lista retelei %s: %d canale, %d cu numar" % (cheie, adaugate, len(numere)))

	def hdsNumarInRetea(self, numar):
		"""Channel with operator number `numar` from the current network list, or None (other list, missing number)."""
		return getattr(self, "hdsNumereRetea", {}).get(int(numar))

	HDS_VEGHE_RETEA_MS = 2000   # How often the network file is checked while the list is in front.

	def hdsGeneratieRetelei(self, root):
		"""Network file version (Components/HdsRetele.generation, viewed right now) when `root` is a network list, even
		if the network is no longer in the file; otherwise None."""
		if HdsRetele is None or root is None:
			return None
		try:
			if HdsRetele.e_cale_de_retea(root.getPath()):
				return HdsRetele.generatie()
		except Exception as e:
			print("[ChannelSelection] fisierul retelelor: %s" % e)
		return None

	def hdsReteaLaZi(self):
		"""Network list filled from a network file other than the current one (new scan, manually placed file,
		deleted one): it fills again (rows, numbers in number column, digits), with cursor on the same channel when
		still in the list and with focus where it was (in header or list). Called before using numbers: on list opening,
		on digits (in list and on bar), on CH+/CH- on the bar and, while the list is in front, from hdsVegheRetea.
		Without exiting the folder and without restart. -> True if the list was filled again."""
		try:
			root = self.getRoot()
			generatie = self.hdsGeneratieRetelei(root)
			if generatie is None or generatie == self.hdsGeneratieRetea:
				return False
			ales = self.getCurrentSelection()
			comutare = self.hdsComutare
			self.hdsComutare = True       # setRoot does not move focus from header to list.
			try:
				self.setRoot(root)
			finally:
				self.hdsComutare = comutare
			if ales is not None and ales.valid():
				pus = self.getCurrentSelection()
				self.servicelist.setCurrent(ales)
				if self.getCurrentSelection() != ales and pus is not None and pus.valid():
					self.servicelist.setCurrent(pus)
			print("[ChannelSelection] fisierul retelelor s-a schimbat: lista retelei umpluta din nou")
			return True
		except Exception as e:
			print("[ChannelSelection] lista retelei la zi: %s" % e)
			return False

	def hdsPornesteVeghea(self):
		"""On every entry of the list in front (onExecBegin): timer that keeps the network list up to date while the list is in front."""
		try:
			from Components import HdsReparaBuchete
			HdsReparaBuchete.cerere()
		except Exception:
			pass
		self.hdsBuchetLaZi()
		self.hdsCeasRetea.start(self.HDS_VEGHE_RETEA_MS, False)

	def hdsBuchetLaZi(self):
		"""After import/edit from web, the already open bouquet receives new content.
		Counting and content have different memories. Rebuilds only on new
		version, keeps chosen channel and postpones while user edits rows.
		"""
		versiune = getattr(hds_stare_numerotare_la_zi, "versiune", 0)
		if getattr(self, "hdsGeneratieBuchet", versiune) == versiune:
			return False
		if getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return False
		lista = self.servicelist
		root = lista.getRoot()
		# Networks and Satellites root have their own content constructor.
		if root is not None and "FROM BOUQUET" in root.toString():
			curent = lista.getCurrent()
			lista.resetRoot()
			if curent is not None and curent.valid():
				lista.setCurrent(curent)
		self.hdsGeneratieBuchet = versiune
		return True

	def hdsVegheRetea(self):
		"""List timer: while the list is in front, the network list fills again when the network file has changed;
		with the list closed or another screen over it, the timer stops (starts again on opening)."""
		if not self.execing:
			self.hdsCeasRetea.stop()
			return
		self.hdsBuchetLaZi()
		self.hdsReteaLaZi()
		try:
			from Components import HdsVarianteCanal as V
			# VDU1412A (15.12): list keeps number view (V.numere_pregatite, a dict from 9281e02b7), not V._NUMBERS tuple
			# as in 0.8.0; comparison with the tuple was always true and "Satellites" list rebuilt every 2 s while open
			# (5, 8-6, 5 s on interface thread on Zgemma H8.2H Plus). Now: only when thread published other numbers.
			numere = V.numere_pregatite('radio' if self.mode == MODE_RADIO else 'tv')
			if (numere is not None and numere is not getattr(self, "hdsNumereVedere", None) and self.hdsPeRadacinaSateliti()
					and not getattr(self, "movemode", False) and getattr(self, "bouquet_mark_edit", OFF) == OFF):
				self.hdsRefaSateliti(cursor=self.getCurrentSelection())
		except (ImportError, AttributeError):
			pass
		# IPTV memory can run out after the first list opening.
		if not getattr(self, "movemode", False) and getattr(self, "bouquet_mark_edit", OFF) == OFF and self.hdsPeRadacinaSateliti():
			if getattr(self, "hdsSemnIptvUmplut", None) != self.hdsSemnIptv():
				self.hdsRefaSateliti(cursor=self.getCurrentSelection())

	def hdsAdaugaBucheteFluxuri(self, adauga=True):
		"""DAB+ (radio list) / DVB-T2 (TV list) bouquet folders from satellite, at the end of "Satellites" list (only with
		`adauga`). -> {type: folder reference}."""
		rez = {}
		try:
			from Components import HdsIndexCanale as X
			for fel, fisier in X.buchete_fluxuri("radio" if self.mode == MODE_RADIO else "tv"):
				ref = eServiceReference(X.ref_buchet_flux(fisier))
				nume = X.nume_buchet_flux(fel)
				ref.setName(HdsFavorite.nume_buchet(ref.toString(), nume) if HdsFavorite is not None else _(nume))
				if adauga:
					self.servicelist.addService(ref)
				rez[fel] = ref
		except Exception as e:
			print("[ChannelSelection] buchetele DAB+ / DVB-T2 in Sateliti: %s" % e)
		return rez

	# ---------------------------------------------------------------- Bouquet list, place for all groups.
	# Channel list shows only channels; groups are chosen in the bouquet list (blue "Bouquets" key) and with their
	# colored keys. With "more bouquets" (default), the bouquet list has, after bouquets from file (Favorites first,
	# as in bouquets.tv / bouquets.radio, then DVB-T2 / DAB+ from satellite and DVB-I), network lists read at scan
	# (operator cable, in his number order), list groups ("All channels", "By satellite", "By provider"; OK = same list
	# as colored key) and, with a DVB channel started, its transponder. With "Show IPTV and other lists in Bouquets"
	# = No (hdsArataDosareleInBuchete), groups are not added, and IPTV folder and extension location folders are
	# hidden (hdsBucheteAscunse): header pills, colored keys and "Satellites" have them. Extra rows are only in memory
	# (Components/ServiceList.hdsNumeleBuchetelor), only in image lists and not in move or edit mode. Without "more
	# bouquets" (BLUE = Favorites), folders remain in "Satellites", as before. EXIT works like BACK
	# (hdsTastaExit): in a folder (bouquet, network list, provider, transponder) the list goes up one level, with
	# cursor on the folder it exited from (keyGoUp, like key 0); in the top list (bouquets, "Satellites",
	# "Provider", "All") EXIT closes the list.

	def hdsDosareInSateliti(self):
		"""Folders that are bouquets stay in "Satellites" only when the bouquet list does not exist."""
		return not config.usage.multibouquet.value

	def hdsGrupeBuchete(self):
		"""[(reference, method)] of group rows in the bouquet list, for the current mode."""
		toate = eServiceReference('%s ORDER BY name' % self.service_types)
		toate.setName(_("Toate canalele"))
		sateliti = eServiceReference(self.hdsSatelitiRefStr())
		sateliti.setName(_("După satelit"))
		furnizori = eServiceReference('%s FROM PROVIDERS ORDER BY name' % self.service_types)
		furnizori.setName(_("După furnizor"))
		return [(toate, "showAllServices"), (sateliti, "showSatellites"), (furnizori, "showProviders")]

	def hdsTransponderulDeAcum(self, numaiDvb=True):
		"""Folder with transponder channels of the currently started channel ("Current Transponder"), or None. numaiDvb:
		only for a DVB channel (bouquet list); in "Satellites" (without bouquet list) as before, for any channel."""
		cur_ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if not cur_ref:
			return None
		if numaiDvb and (not cur_ref.valid() or cur_ref.type != 1 or cur_ref.getPath()):
			return None
		pos = self.service_types.rfind(':')
		refstr = '%s (channelID == %08x%04x%04x) && %s ORDER BY name' %(self.service_types[:pos+1],
			cur_ref.getUnsignedData(4), # NAMESPACE
			cur_ref.getUnsignedData(2), # TSID
			cur_ref.getUnsignedData(3), # ONID
			self.service_types[pos+1:])
		tp = eServiceReference(refstr)
		tp.setName(_("Current Transponder"))
		return tp

	def hdsArataTransponderul(self):
		"""0.7.7 (LST, tamiciav7, LinuxSat 164182 #970755): "Current Transponder row" setting from Channel list settings
		(config.usage.hds_lista_transponder, Components/HdsListaSetari.py, Yes factory default). No: the top row in the
		bouquet list and in "Satellites" is no longer added; "Current Transponder" hotkey (hdsDeschideTransponderul) works."""
		setare = getattr(getattr(config, "usage", None), "hds_lista_transponder", None)
		return setare is None or bool(setare.value)

	def hdsTransponderulRandului(self, numaiDvb=True):
		""""Current Transponder" row of lists (hdsTransponderulDeAcum), or None when the setting hides it."""
		return self.hdsTransponderulDeAcum(numaiDvb) if self.hdsArataTransponderul() else None

	def hdsRefaRandulTransponderului(self):
		"""Row setting changed (Channel list settings on TV or in web; Components/HdsListaSetari.py announces it here): row
		appears or disappears on the spot in the open list (bouquet list or "Satellites"), cursor remains on the same row;
		in other lists there is nothing to rebuild. Not in move and not in edit mode (there the row is not shown)."""
		if getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return
		try:
			acum = self.getCurrentSelection()
			if self.hdsPeRadacinaSateliti():
				self.hdsRefaSateliti(cursor=acum)
			elif self.hdsPeListaBuchetelor():
				self.servicelist.setRoot(self.getRoot())
				if acum is not None and acum.valid():
					self.servicelist.setCurrent(acum)
		except Exception as e:
			print("[ChannelSelection] randul transponderului: %s" % e)

	def hdsRanduriBuchete(self, root):
		"""Extra rows of the bouquet list `root` (Components/ServiceList.hdsNumeleBuchetelor): [] outside
		image lists, without "more bouquets", in move and edit mode."""
		if not getattr(self, "hdsCapPornit", False) or root is None or root != self.bouquet_root:
			return []
		if self.hdsDosareInSateliti() or getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return []
		rez = list(self.hdsDosareRetele()) if self.hdsArataDosareleInBuchete() else []
		# "All channels", "By satellite", "By provider": only with "Show IPTV and other lists in Bouquets" = Yes (factory
		# default, as in 0.7.4; hdsArataDosareleInBuchete). With No they are not added: list header (hdsCapPornit) already has
		# their pills (HdsCapLista.GRUPE_LISTEI, like colored keys), so they would duplicate (tester request, 768 forum
		# #2186). hdsGrupeBuchete recognizes rows anyway (OK = group list, hdsGrupaRandului).
		if self.hdsArataDosareleInBuchete():
			rez += [ref for ref, metoda in self.hdsGrupeBuchete()]
		# "Current Transponder" is the FIRST row of the list (Components/ServiceList.py places it before bouquets; tfrc,
		# LinuxSat 164122 #970392); network lists remain at the end. With "Current Transponder row" = No, it is excluded (LST).
		tp = self.hdsTransponderulRandului()
		if tp is not None:
			rez.insert(0, tp)
		return rez

	def hdsArataDosareleInBuchete(self):
		"""0.7.7 (OBU): "Show IPTV and other lists in Bouquets" setting from Channel List Settings
		(config.usage.hds_lista_dosare_buchete, Components/HdsListaSetari.py; in web /settings?id=hds_lista_canale).
		Yes (factory default, as in 0.7.4): the bouquet list includes the IPTV folder, extension location folders,
		and "All channels", "By satellite", "By provider" rows. No: only bouquets (tester request, 768 forum #2186);
		IPTV and locations remain in "Satellites", groups on tuner tabs and color buttons."""
		setare = getattr(getattr(config, "usage", None), "hds_lista_dosare_buchete", None)
		return setare is None or bool(setare.value)

	def hdsBucheteAscunse(self, root):
		"""Bouquet files in bouquets.tv / bouquets.radio not shown in the `root` bouquet list
		(Components/ServiceList.hdsNumeleBuchetelor), only with "Show IPTV and other lists in Bouquets" = No
		(hdsArataDosareleInBuchete): "IPTV" root and roots of locations added by extensions
		(Components/HdsLocuriLista.py). They are locations in "Satellites" (IPTV header, location headers), with groups
		underneath, so they would duplicate the tab here (tester request, 768 forum #2186; /channels web page does not have the IPTV
		list in the box then). They remain linked from the index so the core loads them. With Yes (factory default) nothing is
		hidden: after adding a .m3u list, the user looks for it in the bouquet list (FAV), like in other Enigma2 images
		(683 forum #2961). Same conditions as extra rows: only image lists, with "more bouquets", not in move or edit mode
		(where everything in the file is visible)."""
		if not getattr(self, "hdsCapPornit", False) or root is None or root != self.bouquet_root:
			return frozenset()
		if self.hdsDosareInSateliti() or getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return frozenset()
		if self.hdsArataDosareleInBuchete():
			return frozenset()
		rez = set()
		if self.hdsAntetIptv() is not None:
			try:
				from Components import HdsIptvSurse as I
				rez.add(I.BUCHET_RADACINA)
			except Exception as e:
				print("[ChannelSelection] radacina IPTV: %s" % e)
		try:
			for _poz, d in self.hdsLocuri():
				rez.add(d["buchet"])
		except Exception as e:
			print("[ChannelSelection] radacinile locurilor: %s" % e)
		return frozenset(rez)

	def hdsDeschideTransponderul(self):
		""""Current Transponder" action of keys (Components/HdsTasteRapide.py, Screens/InfoBar.hdsFaActiuneaLunga): list enters
		directly into the current channel's transponder folder. The path is that of the row: bouquet list with "more bouquets",
		otherwise "Satellites"; EXIT goes up there, with cursor on the row. -> False without DVB channel (IPTV, movie)."""
		if self.pathChangeDisabled or getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return False
		if not getattr(self, "hdsModPus", False):
			# list not yet opened since boot: mode first (TV / radio), as on first opening (hdsAsiguraRadacina).
			self.hdsAsiguraRadacina()
		tp = self.hdsTransponderulDeAcum()
		if tp is None:
			return False
		if self.hdsDosareInSateliti():
			radacina = eServiceReference(self.hdsSatelitiRefStr())
		else:
			radacina = self.bouquet_root
		self.hdsAlesDeOm = time.time()  # user-selected list: shown even if empty.
		self.clearPath()
		self.servicePath.append(radacina)
		self.enterPath(tp)
		return True

	def hdsPeListaBuchetelor(self):
		root = self.getRoot()
		return root is not None and root == self.bouquet_root and config.usage.multibouquet.value

	def hdsGrupaRandului(self, ref):
		"""Group method ("showAllServices", "showSatellites", "showProviders") of the ref row from the bouquet list,
		or None."""
		if ref is None or not ref.valid() or not self.hdsPeListaBuchetelor():
			return None
		for r, metoda in self.hdsGrupeBuchete():
			if ref == r:
				return metoda
		return None

	def hdsRandInPlus(self, ref):
		"""ref is a row added by the image in the bouquet list (a network list, a group, the transponder), not a bouquet from
		the file."""
		if ref is None or not ref.valid() or not self.hdsPeListaBuchetelor() or self.hdsDosareInSateliti():
			return False
		cale = ref.getPath() or ""
		if self.hdsGrupaRandului(ref) is not None or "(channelID ==" in cale:
			return True
		return HdsRetele is not None and HdsRetele.e_cale_de_retea(cale)

	def hdsOkPeBuchete(self):
		"""OK on a group in the bouquet list: its list, like a color button. -> True if performed."""
		if getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return False
		metoda = self.hdsGrupaRandului(self.getCurrentSelection())
		if metoda is None:
			return False
		getattr(self, metoda)()
		return True

	def hdsDosarMutat(self, cale):
		"""The folder with path `cale` stays in the bouquet list (a network list, DAB+ / DVB-T2 bouquet from satellite,
		transponder), not in "Satellites"."""
		cale = cale or ""
		if "(channelID ==" in cale:
			return True
		if HdsRetele is not None and HdsRetele.e_cale_de_retea(cale):
			return self.hdsArataDosareleInBuchete()
		try:
			from Components import HdsIndexCanale as X
			return X.fel_buchet_flux(cale) is not None
		except Exception:
			return False

	def hdsCaleMutata(self, cale):
		"""A location remembered from "Satellites" in a folder moved to the bouquet list ([Satellites, folder]) -> same folder
		under the bouquet list ([bouquets, folder], texts); otherwise None."""
		if not cale or len(cale) != 2 or self.hdsDosareInSateliti():
			return None
		if eServiceReference(cale[0]) != eServiceReference(self.hdsSatelitiRefStr()):
			return None
		if not self.hdsDosarMutat(eServiceReference(cale[1]).getPath()):
			return None
		return [self.bouquet_rootstr, cale[1]]

	def hdsLoculEInBuchete(self, locul):
		"""The remembered location (text) is a folder moved from "Satellites" to the bouquet list: GREEN button no longer
		reopens it (shows "Satellites")."""
		return self.hdsCaleMutata([x for x in (locul or "").split(";") if x != ""]) is not None

	def hdsActualizeazaAcum(self, oprit=False):
		"""List video window shows the ON channel; with a radio station on, instead of the image it says "Now on receiver"
		and the station name, so it doesn't look like the channel type chosen in the list. off: at evEnd (nothing on)."""
		if not self.hdsCapPornit:
			return
		ref = None if oprit else self.hdsRefPornit()
		pornit = ref is not None and ref.valid()
		# and a radio station on stream (service type is still radio).
		radio = pornit and ref.getUnsignedData(0) in HdsCapLista.TIPURI_RADIO
		eticheta = _("Acum pe receptor") if radio else ""
		nume = ServiceReference(ref).getServiceName() if radio else ""
		if not pornit and self.mode == MODE_RADIO:
			# radio list without any station on (last station missing): window states this, does not remain empty.
			nume = _("Niciun post pornit")
		if self["hdsAcumEticheta"].getText() != eticheta:
			self["hdsAcumEticheta"].setText(eticheta)
		if self["hdsAcumNume"].getText() != nume:
			self["hdsAcumNume"].setText(nume)

	def hdsRefPornit(self):
		"""Reference of the active service. At evStart Navigation.playService has not put it in
		currentlyPlayingServiceReference yet (it puts it after pnav.playService returns), so it is read from the service."""
		service = self.session.nav.getCurrentService()
		info = service and service.info()
		if info:
			refstr = info.getInfoString(iServiceInformation.sServiceref)
			if refstr:
				return eServiceReference(refstr)
		return self.session.nav.getCurrentlyPlayingServiceReference()

	# ---------------------------------------------------------------- One-touch Favorites (Components/HdsFavorite.py) No
	# button for Favorites was visible in the list (only MENU > "add to favorites").
	# FAV button, only in the image's TV and radio lists (not in simple channel selection, e.g., for a timer): short press
	# = chosen channel enters Favorites (TV or radio, depending on list), and if it is already there a short prompt
	# removes it; long press = choose bouquet (with "more bouquets" on and at least two own bouquets, otherwise like
	# short press). Short press works on release: on press it is not yet known if it will be long (flagLong comes after
	# 4 repeats, main/enigma.cpp). MENU has the same row, the first after search. Below, next to "TEXT
	# Search", the drawn button says what FAV does on the chosen channel (source hdsFavTasta: empty on a folder, on a
	# marker, in move and edit mode, when FAV does nothing). After change, a strip over the bottom of the list (hdsFavMesaj)
	# says what was done and disappears after 2,5 s without stopping keys; with a skin without a strip, a window that
	# closes itself after 2 s or at any key. When the list
	# is right on the changed bouquet, it is re-read (removed channel disappears, cursor moves to the next); same for
	# the bar list after a change made from web or with FAV long-pressed on the bar (HdsFavorite.listen).

	def hdsPornesteFavorite(self):
		if HdsFavorite is None:
			return
		self["hdsFavTasta"] = StaticText("")
		self["hdsFavMesaj"] = StaticText("")
		self.hdsFavLung = False
		self.hdsFavApasata = False
		self.hdsFavVazut = False
		self.hdsFavDinLista = False
		self.hdsFavCeas = eTimer()
		self.hdsFavCeas.callback.append(self.hdsFavStingeMesajul)
		self["HdsFavoriteActions"] = HdsTacutActionMap(["HdsListaFavoriteActions"],
			{
				"favApasat": self.hdsFavApasat,
				"favLung": self.hdsFavTinut,
				"favEliberat": self.hdsFavEliberat,
			}, -1)
		self.hdsFavPornit = True
		self.onLayoutFinish.append(self.hdsFavLaLayout)
		HdsFavorite.asculta(self.hdsFavAltaSchimbare)
		self.onClose.append(self.hdsFavLaInchidere)

	def hdsFavLaLayout(self):
		# message strip is in the skin (an element linked to its source); otherwise the message is a window.
		sursa = self["hdsFavMesaj"]
		self.hdsFavVazut = any(getattr(r, "source", None) is sursa for r in getattr(self, "renderer", ()))
		self.hdsFavTastaMarita()
		self.hdsFavEticheta()

	def hdsFavTastaMarita(self):
		"""Enlarged text (Text size over 100 %, Components/HdsMarireText): FAV button box (background and text)
		widens to the left enough to fit the longer of the two texts (at 115 % "FAV Add to Favorites" was exiting the
		272 px box, at 130 % the first and last letters were lost); to the left is free space up to the color buttons.
		At 100 % nothing changes."""
		try:
			from Components import HdsMarireText as M
			if not M.marit():
				return
			from enigma import ePoint, eSize
			sursa = self["hdsFavTasta"]

			def dela(r):
				# background has the ConditionalShowHide converter between it and the source: it climbs the source chain.
				s = getattr(r, "source", None)
				for _i in range(3):
					if s is sursa:
						return True
					s = getattr(s, "source", None)
				return False
			ale = [r for r in getattr(self, "renderer", ()) if dela(r) and getattr(r, "instance", None) is not None]
			text = [r.instance for r in ale if r.__class__.__name__ == "Label"]
			ale = [r.instance for r in ale]
			if not text:
				return
			et = text[0]
			lat = 0
			for t in (_("Adaugă la Favorite"), _("Scoate din Favorite"), _("Buchete / Favorite")):
				et.setText("FAV  " + t)
				lat = max(lat, M.latimeText(et))
			et.setText(sursa.getText())
			p, s = et.position(), et.size()
			dx = min(120, lat + 24 - s.width())
			if dx <= 0:
				return
			for i in ale:
				q, z = i.position(), i.size()
				i.move(ePoint(q.x() - dx, q.y()))
				i.resize(eSize(z.width() + dx, z.height()))
		except Exception as e:
			print("[ChannelSelection] tasta FAV marita: %s" % e)

	def hdsFavLaInchidere(self):
		HdsFavorite.nu_mai_asculta(self.hdsFavAltaSchimbare)
		self.hdsFavCeas.stop()

	def hdsFavTip(self):
		return HdsFavorite.RADIO if self.mode == MODE_RADIO else HdsFavorite.TV

	def hdsFavCanal(self, ref=None):
		"""Text of the chosen channel reference, when FAV has something to do on it; otherwise None (folder, marker, move, edit)."""
		if not self.hdsFavPornit or getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return None
		if ref is None:
			ref = self.getCurrentSelection()
		if ref is None or not ref.valid() or ref.flags & (eServiceReference.isDirectory | eServiceReference.isMarker):
			return None
		text = ref.toString()
		return text if HdsFavorite.se_poate(text) else None

	def hdsFavText(self, ref=None):
		""""Add to Favorites" / "Remove from Favorites" for the chosen channel, or "" when FAV has nothing to do."""
		text = self.hdsFavCanal(ref)
		if text is None:
			return ""
		try:
			inauntru = HdsFavorite.este_in(text, tip=self.hdsFavTip())
		except Exception as e:
			print("[ChannelSelection] Favorite: %s" % e)
			return ""
		return _("Scoate din Favorite") if inauntru else _("Adaugă la Favorite")

	def hdsFavEticheta(self, ref=None):
		if not self.hdsFavPornit:
			return
		text = self.hdsFavText(ref) if sens_tasta("channel_list", "fav", config=config) == "favorite_toggle" else _("Buchete / Favorite")
		if text:
			text = "FAV  " + text
		if self["hdsFavTasta"].getText() != text:
			self["hdsFavTasta"].setText(text)

	def hdsFavNume(self, ref=None):
		if ref is None:
			ref = self.getCurrentSelection()
		try:
			return ServiceReference(ref).getServiceName() or ref.getName() or ""
		except Exception:
			return ""

	def hdsFavApasat(self):
		self.hdsFavLung = False
		self.hdsFavApasata = True
		return 1

	def hdsFavTinut(self):
		if not self.hdsFavApasata or self.hdsFavLung:
			return 1
		self.hdsFavLung = True
		self.hdsFavAlegeBuchet()
		return 1

	def hdsFavEliberat(self):
		if not self.hdsFavApasata:
			return 1
		self.hdsFavApasata = False
		if self.hdsFavLung:
			# long press already worked.
			self.hdsFavLung = False
			return 1
		if sens_tasta("channel_list", "fav", config=config) == "favorite_toggle":
			self.hdsFavComuta()
		elif not self.pathChangeDisabled:
			# FAV is navigation: bouquet root, including when the cursor was already on it.
			hdsCapLaLista(self)
			self.clearPath()
			self.enterPath(self.bouquet_root)
		return 1

	def hdsFavComuta(self, ref_b=None):
		"""MENU, or short FAV with option active: channel in bouquet; it is already there: short prompt "Remove
		... from ...?", with Yes chosen (OK removes it)."""
		hdsCapLaLista(self)
		text = self.hdsFavCanal()
		if text is None:
			return
		tip = self.hdsFavTip()
		if ref_b is None:
			ref_b = HdsFavorite.ref_favorite(tip)
		nume = self.hdsFavNume()
		if HdsFavorite.este_in(text, ref_b):
			def raspuns(da=False):
				if da:
					self.hdsFavFa(HdsFavorite.scoate, text, ref_b, tip, nume)
			self.session.openWithCallback(raspuns, MessageBox, HdsFavorite.intrebare_scoatere(nume, ref_b),
				MessageBox.TYPE_YESNO)
			return
		self.hdsFavFa(HdsFavorite.adauga, text, ref_b, tip, nume)

	def hdsFavAlegeBuchet(self):
		"""FAV long press: the bouquet in which the chosen channel enters (or from which it exits). Single bouquet: like short FAV."""
		hdsCapLaLista(self)
		text = self.hdsFavCanal()
		if text is None:
			return
		anuleaza = getattr(self, "hdsFavNumeAnuleaza", None)
		if anuleaza is not None:
			anuleaza()
		def gata(_buchete):
			if self.hdsFavCanal() == text:
				self.hdsFavAlegeBuchetGata(text)
		self.hdsFavNumeAnuleaza = self.getBouquetListCooperant(gata)

	def hdsFavAlegeBuchetGata(self, text):
		buchete = HdsFavorite.buchete_proprii(self.hdsFavTip())
		if len(buchete) < 2:
			self.hdsFavComuta()
			return
		lista = []
		for ref_b, nume_b in buchete:
			eticheta = _("%s: scoate") if HdsFavorite.este_in(text, ref_b) else _("%s: adaugă")
			lista.append((eticheta % nume_b, ref_b))
		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(self.hdsFavBuchetAles, ChoiceBox,
			title=_("Alege buchetul pentru %s") % self.hdsFavNume(), list=lista)

	def hdsFavBuchetAles(self, ales=None):
		if ales:
			self.hdsFavComuta(ales[1])

	def hdsFavFa(self, functie, text, ref_b, tip, nume):
		"""Change (HdsFavorite.add / remove), then list, drawn button, and message."""
		self.hdsFavDinLista = True
		try:
			rez = functie(text, ref_b, tip, nume)
		except Exception as e:
			print("[ChannelSelection] Favorite: %s: %s" % (e.__class__.__name__, e))
			rez = HdsFavorite.Rezultat(False, canal=nume)
		finally:
			self.hdsFavDinLista = False
		if rez.ok and rez.fapta is not None:
			self.bouquetNumOffsetCache = { }
			self.hdsFavReimprospateaza(rez.fisier, rez.ref if rez.fapta == HdsFavorite.SCOS else None)
		self.hdsFavDupaLista()
		self.hdsFavArata(rez.mesaj())
		return rez

	def hdsFavDupaLista(self):
		"""Right panel (chosen channel and program) and drawn button, after list is re-read: when the last channel of the list
		exits, the selection no longer announces the change and the panel would remain on the removed channel."""
		actualizeaza = getattr(self, "updateEventInfo", None)
		if actualizeaza is not None:
			actualizeaza()
		else:
			self.hdsFavEticheta()

	def hdsFavReimprospateaza(self, fisier, scos=None):
		"""List is re-read when it is right on the `fisier` bouquet. Channel removed from under the cursor disappears
		with removeCurrent (cursor remains in its place, i.e., on the next channel); otherwise cursor remains on the chosen channel.
		-> True if list was on bouquet."""
		root = self.getRoot()
		if root is None or not root.valid() or not fisier or HdsFavorite.fisier_din_ref(root.getPath()) != fisier:
			return False
		cur = self.getCurrentSelection()
		if scos is not None and cur is not None and cur.valid() and HdsFavorite.cheie(cur.toString()) == HdsFavorite.cheie(scos):
			self.servicelist.removeCurrent()
		else:
			self.setRoot(root)
			if cur is not None and cur.valid():
				self.servicelist.setCurrent(cur)
		return True

	def hdsFavAltaSchimbare(self, fisier, scos=None):
		"""A bouquet changed elsewhere (other list, bar, web page): list is re-read if it is on it. Not in
		move and not in edit: there the list keeps the bouquet open for its changes."""
		if self.hdsFavDinLista or getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return
		self.bouquetNumOffsetCache = { }
		if self.hdsFavReimprospateaza(fisier, scos):
			self.hdsFavDupaLista()
		else:
			self.hdsFavEticheta()

	def hdsFavArata(self, text):
		if not text:
			return
		if self.hdsFavVazut:
			self["hdsFavMesaj"].setText(text)
			self.hdsFavCeas.start(2500, True)
		else:
			self.session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=2, close_on_any_key=True)

	def hdsFavStingeMesajul(self):
		if self["hdsFavMesaj"].getText():
			self["hdsFavMesaj"].setText("")

HISTORYSIZE = 20
HDS_ISTORIC_TV = "/etc/enigma2/hds_istoric_canale.json"
HDS_ISTORIC_RADIO = "/etc/enigma2/hds_istoric_radio.json"


def _hds_citeste_istoric(fisier):
	"""Each line is a reference path, the last being the channel. Can also be a channel without bouquet."""
	import json
	try:
		with open(fisier, encoding="utf-8") as f:
			date = json.load(f)
	except (OSError, ValueError, RecursionError):
		return []
	istoric = []
	if isinstance(date, list):
		for cale in date[-HISTORYSIZE:]:
			if not isinstance(cale, list) or not cale or not all(isinstance(x, str) and x for x in cale):
				continue
			try:
				refs = [eServiceReference(x) for x in cale]
				if all(r.valid() for r in refs):
					istoric.append(refs)
			except (ValueError, TypeError, IndexError, OverflowError):
				continue
	return istoric


# MNV1812B (18.12.2026, coordinator 13:40, PC cost gate PCV1812A): the history file was written at EVERY zap on the
# interface thread (temporary file + replace in /etc/enigma2, a flash write). Now the zap only remembers what is to
# be written; the write happens on a thread after ISTORIC_SCRIERE_DUPA_MS without another change (one write for many
# zaps, as Components/HdsCanalTinut.py does for the channel) and at the end of the session (hdsScrieIstoriculAcum,
# from mytest._hdsIncheieSesiunea), so the history still survives a restart (FAY1612B, AS1168).
# FLH2112A: ten minutes, not ten seconds: a power cut can only cost the list of the last channels, not the channel itself
ISTORIC_SCRIERE_DUPA_MS = 600000
_hdsIstoricDeScris = {}
_hdsIstoricCeas = [None]
import threading as _hdsFire
_hdsIstoricLacat = _hdsFire.Lock()
# ZAP1812A: files whose last write failed; the next history change writes them again even with the same content (as
# FAY1612B did, which noted the saved copy only after a good write)
_hdsIstoricEsuat = set()


def _hds_scrie_fisier_istoric(fisier, date):
	"""Atomic write of one history file. A disk error is only logged."""
	import json
	from tempfile import NamedTemporaryFile
	tmp = None
	try:
		with NamedTemporaryFile("w", dir=os.path.dirname(fisier), encoding="utf-8", delete=False) as f:
			tmp = f.name
			f.write(json.dumps(date, ensure_ascii=False, separators=(",", ":")))
		os.replace(tmp, fisier)
		return True
	except Exception as e:
		if tmp:
			try:
				os.unlink(tmp)
			except OSError:
				pass
		print("[ChannelSelection] istoricul nesalvat: %s" % type(e).__name__)
		return False


def _hds_scrie_istoricul_amanat():
	"""Writes what is waiting (the latest state of each file), one writer at a time; on any thread."""
	with _hdsIstoricLacat:
		while _hdsIstoricDeScris:
			fisier, date = _hdsIstoricDeScris.popitem()
			if _hds_scrie_fisier_istoric(fisier, date):
				_hdsIstoricEsuat.discard(fisier)
			else:
				_hdsIstoricEsuat.add(fisier)


def _hds_scrie_istoricul_pe_fir():
	try:
		_hdsFire.Thread(target=_hds_scrie_istoricul_amanat, name="HdsIstoricCanale", daemon=True).start()
	except Exception:
		_hds_scrie_istoricul_amanat()


def hdsScrieIstoriculAcum():
	"""At the end of the session (mytest) and before a shutdown: what is waiting, written now, on this thread."""
	if _hdsIstoricCeas[0] is not None:
		_hdsIstoricCeas[0].stop()
	_hds_scrie_istoricul_amanat()


def _hds_scrie_istoric(fisier, istoric, salvate):
	"""At a history change (zap, back/next): remembers the new content; written later (see above). A disk error does
	not interrupt channel change."""
	try:
		date = [[r if isinstance(r, str) else r.toString() for r in cale]
			for cale in istoric[-HISTORYSIZE:] if cale]
		# Back and forward change only position. Selection from list and 0 key change order.
		if salvate.get(fisier) == date and fisier not in _hdsIstoricEsuat:
			return
		salvate[fisier] = date
		_hdsIstoricDeScris[fisier] = date
		if _hdsIstoricCeas[0] is None:
			_hdsIstoricCeas[0] = eTimer()
			_hdsIstoricCeas[0].callback.append(_hds_scrie_istoricul_pe_fir)
		_hdsIstoricCeas[0].start(ISTORIC_SCRIERE_DUPA_MS, True)
	except Exception as e:
		print("[ChannelSelection] istoricul nesalvat: %s" % type(e).__name__)


#config for lastservice
config.tv = ConfigSubsection()
config.tv.lastservice = ConfigText()
config.tv.lastroot = ConfigText()
config.radio = ConfigSubsection()
config.radio.lastservice = ConfigText()
config.radio.lastroot = ConfigText()
config.servicelist = ConfigSubsection()
config.servicelist.lastmode = ConfigText(default = "tv")

class ChannelSelection(ChannelSelectionBase, ChannelSelectionEdit, ChannelSelectionEPG, SelectionEventInfo):
	# OE-Alliance: bar channel list, for plugins (EPGSearch switches through it to the found channel).
	instance = None

	def hdsLeagaPoster(self, element=None):
		if self.execing and config.usage.hds_postere.value and getattr(self, "hdsPosterLista", None) is None:
			from Screens.HdsPoster import leagaLista
			self.hdsPosterLista = leagaLista(self)
			self.hdsPosterLista.arata()

	def __init__(self, session):
		ChannelSelectionBase.__init__(self,session)
		if type(self) is ChannelSelection and ChannelSelection.instance is None:
			ChannelSelection.instance = self
		ChannelSelectionEdit.__init__(self)
		ChannelSelectionEPG.__init__(self)
		SelectionEventInfo.__init__(self)
		self.hdsPornestePrevizCursor()
		if type(self) is ChannelSelection:
			self.onShown.append(self.hdsLeagaPoster)
			config.usage.hds_postere.addNotifier(self.hdsLeagaPoster, initial_call=False)
			self.onClose.append(lambda: config.usage.hds_postere.removeNotifier(self.hdsLeagaPoster))
			# image skin screen (with list head), then the usual one of any skin.
			self.skinName = ["HdsListaCanale", "ChannelSelection"]
			# "Large list" (config.usage.hds_aspect_lista, Components/HdsAspectLista): theme's large screen first.
			self.hdsAspectEcrane()
			# foreign theme with list style chosen in its settings (config.channelSelection.screenStyle, as in standard):
			# that theme screen first (Components/HdsServiceListSablon); factory empty, so unchanged.
			try:
				from Components.HdsServiceListSablon import sablonAles
				_sablon, _ecran = sablonAles()
				if _ecran:
					self.skinName.insert(0, _ecran)
				# only this screen's list can be drawn by template (Components/ServiceList.hdsSablonActualizeaza).
				self.servicelist.hdsSablonPermis = True
			except Exception as e:
				print("[ChannelSelection] stilul listei: %s" % e)
			self.hdsPornesteCapul()
			self.hdsPornesteFavorite()
			if SystemInfo.get("HdsTemaSimplu", False):
				from Screens.HdsCascada import Cascada
				self.hdsCascada = Cascada(self)
			if hasattr(config.usage, "hds_lista_postere"):
				from Screens.HdsPoster import LeagaPostereLista
				self.hdsPostereLista = LeagaPostereLista(self)

		# keyRadio: setModeRadio changes the list only with "separate radio mode" on; otherwise radio has its own screen,
		# opened by the bar (hdsTastaRadio)
		# HdsListaCanaleTastaturaActions: Backspace from a USB keyboard exits the list, like Esc (data/keymap.xml).
		self["actions"] = ActionMap(["OkCancelActions", "TvRadioActions", "HdsListaCanaleTastaturaActions"],
			{
				"cancel": self.hdsTastaExit,
				"ok": self.hdsOkDirect,
				"keyRadio": self.hdsTastaRadio,
				"keyTV": self.setModeTv,
			})

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evStart: self.__evServiceStart,
				iPlayableService.evEnd: self.__evServiceEnd
			})

		if type(self) is ChannelSelection:
			from Components.HdsAspectLista import leagaLateral
			leagaLateral(self)
		self.lastChannelRootTimer = eTimer()
		self.lastChannelRootTimer.callback.append(self.__onCreate)
		self.lastChannelRootTimer.start(100,True)
		# PRF0212C: list receives root and fills in idle, after boot, not at the first key (hdsPregatesteLista).
		self.hdsPregatireTimer = eTimer()
		self.hdsPregatireTimer.callback.append(self.hdsPregatesteLista)
		self.hdsPregatireTimer.start(HDS_PREGATIRE_LISTA_MS, True)

		self.history_tv = _hds_citeste_istoric(HDS_ISTORIC_TV)
		self.history_radio = _hds_citeste_istoric(HDS_ISTORIC_RADIO)
		self.history = self.history_tv
		self.history_pos = max(0, len(self.history) - 1)
		self.hdsPozitieRadio = max(0, len(self.history_radio) - 1)
		self.hdsPozitieTV = self.history_pos
		self.hdsIstoricActiv = False
		self.hdsIstoriceSalvate = {}

		self.lastservice = config.tv.lastservice
		self.lastroot = config.tv.lastroot
		self.revertMode = None
		config.usage.multibouquet.addNotifier(self.multibouquet_config_changed)
		self.new_service_played = False
		self.onExecBegin.append(self.asciiOn)
		# HDSatelit: list receives root at first opening (see hdsAsiguraRadacina).
		self.onExecBegin.append(self.hdsLaDeschidere)
		# HDSatelit: setModeTv/setModeRadio have run at least once (see hdsAsiguraRadacina).
		self.hdsModPus = False
		# HDSatelit: exact resolution and codec of watched channels, for channel search filters.
		try:
			from Screens.HdsCautareCanale import porneste_masuratori
			porneste_masuratori(session)
		except Exception as e:
			print("[ChannelSelection] masuratorile cautarii de canale nu au pornit: %s" % e)

	# HDSatelit: at boot on "last channel" InfoBarGenerics suppresses __onCreate (hds_startup_suprimat),
	# so the list received no root: down/up arrow, OK or P+/P- hit an empty list (seen in emulator). Root is now
	# set at first use. Any root is not enough:
	# FAV button (InfoBar.hdsFavorite), digit keys (zapToNumber) and guide (zapToService) set root without
	# mode, so without "(TV)" in title and on a different path than servicePathTV. The flag set by
	# setModeTv/setModeRadio is checked; FAV and color buttons pass through here from preEnterPath.
	def hdsAsiguraRadacina(self):
		if getattr(self, "hdsModPus", False) and self.getRoot() is not None:
			# a root that exists, but without channels (boot on empty Favorites after flash
			# or after importing settings), still opened an empty list; then it switches to "Satellites".
			# The list chosen right then by the user (flag set by show* with at most 2 s before: FAV opens list immediately)
			# is shown as is, even empty. The boot chain also chooses Favorites, but long before the first arrow. The
			# bouquet list always has the groups (All channels, By satellite, By provider), even with all bouquets empty:
			# it is not an empty list (return from MENU or from move remains on it).
			if time.time() - (getattr(self, "hdsAlesDeOm", 0) or 0) < 2 or self.hdsPeRadacinaSateliti() or \
					(self.hdsPeListaBuchetelor() and not self.hdsDosareInSateliti()) or self.hdsAreCanale(self.getRoot()):
				return
			print("[ChannelSelection] radacina fara canale: deschid Sateliti")
			self.hdsDeschideSateliti()
			return
		print("[ChannelSelection] lista fara mod sau fara radacina: pun modul si refac locul tinut minte")
		if config.usage.e1like_radio_mode.value and config.servicelist.lastmode.value == "radio":
			self.setModeRadio()
		else:
			self.setModeTv()

	def hdsPregatesteLista(self):
		"""PRF0212C: at boot on "last channel" the list has no root until first use (hdsAsiguraRadacina), so the first key
		filled the list on satellites with everything it requests (measured on .129: first opening 1,14-1,25 s, subsequent
		0,26-0,50 s). As in OE-Alliance images, where the list fills at boot, the root is set here, once, in idle, at
		HDS_PREGATIRE_LISTA_MS after screen creation (after boot, index and guide); nothing if the list is already open
		or has received the mode in the meantime."""
		try:
			if getattr(self, "execing", False) or getattr(self, "hdsModPus", False):
				return
			inceput = time.time()
			self.hdsAsiguraRadacina()
			pregateste = getattr(self.session, "hdsPregatesteRezumat", None)
			if pregateste is not None:
				pregateste(self)
			print("[ChannelSelection] lista pregatita in repaus: %d ms" % ((time.time() - inceput) * 1000))
		except Exception as e:
			print("[ChannelSelection] pregatirea listei: %s: %s" % (type(e).__name__, e))

	def hdsLaDeschidere(self):
		# a group requested by the user right now (FAV, color buttons on the bar): its list, not search reopened.
		alesDeOm = time.time() - (getattr(self, "hdsAlesDeOm", 0) or 0) < 2
		self.hdsAsiguraRadacina()
		# network list opened again: with current file numbers (a scan or a file added in the meantime).
		self.hdsReteaLaZi()
		# satellite list opened again: only current channel location, cursor on channel.
		self.hdsNormalizeaza()
		self.hdsAlesDeOm = 0
		if self.hdsCapPornit:
			self.hdsCapLaDeschidere()
		# last step: opening search stops the onExecBegin string here (Screen.execBegin).
		self.hdsRedeschideCautarea(alesDeOm)

	def hdsTastaRadio(self):
		"""RADIO button in TV list (both "Radio" tab and list menu): radio list. With "separate radio mode" on it is the
		same list (setModeRadio). Off (default), radio has its own screen (ChannelSelectionRadio, opened by
		InfoBar.showRadio), and setModeRadio changes nothing: TV list closes like on EXIT and the bar opens the radio as soon
		as it returns to the front."""
		if config.usage.e1like_radio_mode.value:
			self.setModeRadio()
			return
		if self.movemode or self.bouquet_mark_edit != OFF:
			return
		if hds_dupa_inchidere(lambda infobar: infobar.showRadio()):
			self.cancel()

	def hdsComutaLista(self, dinFila=True):
		if config.usage.e1like_radio_mode.value:
			ChannelSelectionBase.hdsComutaLista(self, dinFila)
			return
		if dinFila:
			hds_cap_urmator_pune(HdsCapLista.FILA)
		self.hdsTastaRadio()

	def hdsTineCursorul(self, directie):
		"""Up/down coming from InfoBar (list closed: arrows that open the list and P+/P-) when the list is on
		"Satellites": the list is first the one from opening (only current channel location, cursor on channel), then the
		cursor moves to the next/previous channel in the same location, with wrap-around from last to first (headers are
		location boundaries). A DAB+ / DVB-T2 station from satellite: list enters its bouquet, like after OK on folder, and
		arrow goes there. -> True if done here."""
		self.hdsAsiguraRadacina()
		if self.execing or not self.hdsPeRadacinaSateliti():
			return False
		self.hdsNormalizeaza()
		canal = self.hdsCanalulCurent()
		intrare = self.hdsIntrareSatelit(canal)
		if self.hdsEDosarDeIntrat(intrare):
			if not self.hdsDosareInSateliti() and any(intrare == f for f in self.hdsIntrariFluxuri.values()):
				# DVB-T2 / DAB+ bouquet stays in the bouquet list: EXIT from it leads there (IPTV and locations remain in "Satellites").
				self.clearPath()
				self.servicePath.append(self.bouquet_root)
			self.enterPath(intrare)
			self.setCurrentSelection(canal)
			return False
		self.hdsMutaInBloc(directie)
		return True

	def moveUp(self):
		self.hdsReteaLaZi()   # network list: neighbor channel according to current file numbers.
		if not self.hdsTineCursorul(-1):
			ChannelSelectionBase.moveUp(self)

	def moveDown(self):
		self.hdsReteaLaZi()
		if not self.hdsTineCursorul(+1):
			ChannelSelectionBase.moveDown(self)

	def inBouquet(self):
		self.hdsAsiguraRadacina()
		return ChannelSelectionBase.inBouquet(self)

	def hdsIntraInSatelitulCanalului(self, canal):
		"""Channel started from zap() with list on "Satellites" (e.g., last channel, from TV or RADIO button): its location
		opens in the group list and cursor moves to it; a DAB+ / DVB-T2 station from satellite leads the list into its
		bouquet, like after OK on folder. A channel without location (internet stream) leaves the list as is."""
		if not self.hdsPeRadacinaSateliti():
			return
		if self.hdsArataCanalul(canal):
			return
		intrare = self.hdsIntrareSatelit(canal)
		if self.hdsEDosarDeIntrat(intrare):
			if not self.hdsDosareInSateliti() and any(intrare == f for f in self.hdsIntrariFluxuri.values()):
				# DVB-T2 / DAB+ bouquet stays in the bouquet list: EXIT from it leads there (IPTV and locations remain in "Satellites").
				self.clearPath()
				self.servicePath.append(self.bouquet_root)
			self.enterPath(intrare)
			self.setCurrentSelection(canal)

	def asciiOn(self):
		rcinput = eRCInput.getInstance()
		rcinput.setKeyboardMode(rcinput.kmAscii)

	def asciiOff(self):
		rcinput = eRCInput.getInstance()
		rcinput.setKeyboardMode(rcinput.kmNone)

	def execEnd(self):
		# HDSatelit: screens opened over the list (list menu, bouquet choice, guide) do not write text, so USB keyboard
		# exits ASCII mode as long as the list is not in front: there Backspace = Exit and right digits = digits, like in
		# the rest of screens without text. A screen with text sets ASCII mode itself (after this step), and the list
		# sets it back when it returns to the front (asciiOn, at execBegin).
		self.asciiOff()
		ChannelSelectionBase.execEnd(self)

	def multibouquet_config_changed(self, val):
		self.recallBouquetMode()
		# blue button now opens the bouquet list or only Favorites: its text and the tab head text.
		if "key_blue" in self:
			self["key_blue"].setText(hdsEtichetaBuchete())
		self.hdsCapDesenat = None
		if getattr(self, "hdsCapVazut", False):
			self.hdsDeseneazaCapul()

	def __evServiceStart(self):
		self.hdsAlesDeOm = 0  # boot chain: empty Favorites no longer remain list.
		service = self.session.nav.getCurrentService()
		if service:
			info = service.info()
			if info:
				refstr = info.getInfoString(iServiceInformation.sServiceref)
				self.servicelist.setPlayableIgnoreService(eServiceReference(refstr))
		self.hdsRedeseneazaDupaCanalVechi()
		if self.execing:
			self.hdsActualizeazaAcum()

	def hdsRedeseneazaDupaCanalVechi(self):
		"""Recheck frontend availability after the old channel's three-second cache expires.
		Only a changed tuner mask needs the delayed repaint; without TunerInfo keep the old behavior."""
		generatie = self.hdsGeneratieGri = getattr(self, "hdsGeneratieGri", 0) + 1
		try:
			self.hdsMascaGri = self.session.screen["TunerInfo"].getTunerUseMask()
		except (AttributeError, KeyError, TypeError):
			self.hdsMascaGri = None
		ceas = getattr(self, "hdsCeasGri", None)
		if ceas is None:
			ceas = self.hdsCeasGri = eTimer()
		ceas.callback[:] = [lambda: self.hdsRedeseneazaGri(generatie)]
		ceas.start(3500, True)

	def hdsRedeseneazaGri(self, generatie=None):
		# A callback from a previous zap must not publish over the current service.
		if generatie is not None and generatie != getattr(self, "hdsGeneratieGri", 0):
			return
		if generatie is not None:
			self.hdsGeneratieGri = generatie + 1
		if not getattr(self, "execing", True):
			return
		try:
			masca = self.session.screen["TunerInfo"].getTunerUseMask()
		except (AttributeError, KeyError, TypeError):
			masca = None
		# Releasing a frontend changes availability; an unchanged mask needs no repaint.
		if masca is not None and masca == getattr(self, "hdsMascaGri", None):
			return
		ref = eServiceReference()
		service = self.session.nav.getCurrentService()
		info = service and service.info()
		if info:
			ref = eServiceReference(info.getInfoString(iServiceInformation.sServiceref))
		self.servicelist.setPlayableIgnoreService(ref)

	def __evServiceEnd(self):
		self.hdsGeneratieGri = getattr(self, "hdsGeneratieGri", 0) + 1
		self.servicelist.setPlayableIgnoreService(eServiceReference())
		if self.execing:
			self.hdsActualizeazaAcum(oprit=True)

	def setMode(self):
		self.rootChanged = True
		self.restoreRoot()
		lastservice=eServiceReference(self.lastservice.value)
		if lastservice.valid():
			self.hdsSelecteazaCanalul(lastservice)

	def setModeTv(self):
		self.hdsModPus = True
		if self.revertMode is None and config.servicelist.lastmode.value == "radio":
			self.revertMode = MODE_RADIO
		if self.history is not self.history_tv:
			self.hdsPozitieRadio = self.history_pos
			self.history = self.history_tv
			self.history_pos = self.hdsPozitieTV
		self.lastservice = config.tv.lastservice
		self.lastroot = config.tv.lastroot
		config.servicelist.lastmode.value = "tv"
		self.setTvMode()
		self.setMode()

	def setModeRadio(self):
		if self.revertMode is None and config.servicelist.lastmode.value == "tv":
			self.revertMode = MODE_TV
		if config.usage.e1like_radio_mode.value:
			self.hdsModPus = True
			if self.history is not self.history_radio:
				self.hdsPozitieTV = self.history_pos
				self.history = self.history_radio
				self.history_pos = self.hdsPozitieRadio
			self.lastservice = config.radio.lastservice
			self.lastroot = config.radio.lastroot
			config.servicelist.lastmode.value = "radio"
			self.setRadioMode()
			self.setMode()

	def __onCreate(self):
		# bug corrected a second time after a real
		# capture showing empty "Favorites" even when the boot chain log clearly said it found
		# content (Satellites/All): the guard was placed AFTER setModeTv()/setModeRadio(), so only
		# the internal zap() was suppressed -- setModeTv() itself still ran and, through
		# setTvMode() -> recallBouquetMode()/restoreRoot(), reset the root back to config.tv.lastroot
		# (Favorites), overwriting the correct root set a moment before by startupService(). Verified
		# directly: `__onCreate` triggers in the middle of the chain (between "allsat" attempt
		# and "all" in log), so the run really happens at every boot, not just theoretically. The
		# guard must stop ALL __onCreate (not just the zap part), as startupService()/_hdsBootAttempt()
		# calls setModeTv()/setModeRadio() itself for each attempt -- this old mechanism really
		# must be completely suppressed when HDSatelit controls the boot, not just halfway.
		if getattr(self, "hds_startup_suprimat", False):
			print("[ChannelSelection] __onCreate: suprimat complet (startupService are controlul)")
			return
		if config.usage.e1like_radio_mode.value:
			if config.servicelist.lastmode.value == "tv":
				self.setModeTv()
			else:
				self.setModeRadio()
		else:
			self.setModeTv()
		lastservice=eServiceReference(self.lastservice.value)
		if lastservice.valid():
			print("[ChannelSelection] __onCreate: zap intern NESUPRIMAT, pornesc pe lastservice=%r" % self.lastservice.value)
			self.zap()

	def channelSelected(self):
		if self.hdsOkPeSateliti() or self.hdsOkPeBuchetGol() or self.hdsOkPeBuchete():
			return
		ref = self.getCurrentSelection()
		if self.movemode:
			self.toggleMoveMarked()
		elif (ref.flags & 7) == 7:
			self.enterPath(ref)
		elif self.bouquet_mark_edit != OFF:
			if not (self.bouquet_mark_edit == EDIT_ALTERNATIVES and ref.flags & eServiceReference.isGroup):
				self.doMark()
		elif not (ref.flags & eServiceReference.isMarker): # no marker
			root = self.getRoot()
			if not root or not (root.flags & eServiceReference.isGroup):
				if self.hdsPrevizualizeaza(ref):
					return
				if self.zap(ref=ref) is False:
					return
				self.asciiOff()
				# a radio station (even the one already playing) appears on full screen, with the radio screen.
				hds_ecran_radio_dupa_ok()
				self.close(ref)

	# OKP6 (21.11.2026, yazoo, 1936 forum, Vu+ Zero4K): "OK previews channel in channel list"
	# (config.usage.hds_ok_previzualizare, No factory default; Channel List Settings, in web /settings?id=hds_lista_canale).
	# Yes: short OK starts the chosen channel with zap(preview_zap=True), list remains open; second OK on the playing
	# channel or long OK makes it current channel (last channel, history) and closes the list; EXIT that closes the
	# list returns the previous channel. Parental control and recording conflicts remain playService's, as with any zap.
	hdsPrevOriginal = None
	hdsFaraPrevizualizare = False

	def hdsOkPrevizualizeaza(self):
		try:
			return bool(config.usage.hds_ok_previzualizare.value)
		except (AttributeError, KeyError):
			return False

	def hdsPornestePrevizCursor(self):
		self.hdsPrevCursorRef = None
		self.hdsPrevCursorTimer = eTimer()
		self.hdsPrevCursorTimer.callback.append(self.hdsPrevCursorAcum)
		self.servicelist.connectSelChanged(self.hdsCursorSchimbat)
		self.onExecEnd.append(self.hdsOprestePrevCursor)
		self.onClose.append(self.hdsOprestePrevCursor)

	def hdsCursorPermis(self):
		# CSL1812A (Eduard, 18.12.2026): moving the cursor never starts a channel by itself, in any theme (Cascade forced
		# it, and every pause on a row tuned the receiver, so up/down became slow); only the setting
		# "Preview channel under cursor" (No from factory) does it. OK, a double click or a click on the chosen row starts it.
		try:
			return bool(config.usage.hds_cursor_previzualizare.value and self.execing and
				not self.movemode and self.bouquet_mark_edit == OFF and not self.dopipzap)
		except (AttributeError, KeyError):
			return False

	def hdsOprestePrevCursor(self):
		self.hdsPrevCursorTimer.stop()
		self.hdsPrevCursorRef = None

	def hdsCursorSchimbat(self):
		self.hdsOprestePrevCursor()
		ref = self.getCurrentSelection()
		if self.hdsCursorPermis() and ref is not None and ref.valid() and not \
				(ref.flags & (eServiceReference.isDirectory | eServiceReference.isMarker)):
			self.hdsPrevCursorRef = ref
			self.hdsPrevCursorTimer.start(450, True)

	def hdsPrevCursorAcum(self):
		ref = self.hdsPrevCursorRef
		self.hdsPrevCursorRef = None
		if ref is not None and self.hdsCursorPermis() and self.getCurrentSelection() == ref:
			self.hdsPrevizualizeaza(ref, automat=True)

	def hdsPrevizualizeaza(self, ref, automat=False):
		"""short OK with preview: starts channel without closing the list. True when it started it."""
		if self.hdsFaraPrevizualizare or (not automat and not self.hdsOkPrevizualizeaza()) or self.dopipzap:
			return False
		curent = self.session.nav.getCurrentlyPlayingServiceReference()
		if curent is not None and curent == ref:
			return False
		# a row with alternatives: started is the child, requested (and row in list) is the group.
		ceruta = getattr(self.session.nav, "getCurrentServiceReferenceOriginal", None)
		ceruta = ceruta() if ceruta is not None else None
		if ceruta is not None and ceruta == ref:
			return False
		if hds_cere_pin(ref):
			# the PIN window needs the bar: OK chooses the channel and closes the list, the cursor alone does not ask
			return False
		if self.hdsPrevOriginal is None:
			self.hdsPrevOriginal = curent if curent is not None else eServiceReference()
		self.zap(preview_zap=True, ref=ref)
		return True

	def hdsConfirmaPrevizualizarea(self, previzualizat):
		"""List closes with a chosen channel. previewed: chosen channel was the previewed one, so zap() did not start it again
		and did not set it as last channel: it is set here. Otherwise zap() already did everything."""
		self.hdsPrevOriginal = None
		if not previzualizat:
			return
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is not None and ref.valid():
			self.saveRoot()
			self.saveChannel(ref)
			config.servicelist.lastmode.save()
			self.addToHistory(ref)

	def hdsAnuleazaPrevizualizarea(self):
		"""EXIT closes the list: the channel from before preview starts again (without other parental code)."""
		inainte = self.hdsPrevOriginal
		self.hdsPrevOriginal = None
		if inainte is None:
			return
		curent = self.session.nav.getCurrentlyPlayingServiceReference()
		if not inainte.valid():
			if curent is not None:
				self.session.nav.stopService()
		elif curent is None or curent != inainte:
			self.session.nav.playService(inainte, checkParentalControl=False)

	#called from infoBar and channelSelected
	# HDSatelit: arguments used by plugins written for other images (AutoCamSetup replaces it and calls the zap from here
	# with five arguments; their MediaPlayer returns enable_pipzap=True). Without them, everything works as before.
	#   enable_pipzap the channel starts in the PiP window when PiP is open and the list is set to PiP (dopipzap; the image
	#                         doesn't do it by itself, only a plugin): hdsZapInPip
	#   preview_zap the channel starts, but does not become the last channel and does not enter the history (preview)
	#   checkParentalControl False: the channel starts without parental code (the caller already requested
	#   it) ref the given channel, instead of the one chosen in the
	#   list doPlay False: the list, last channel and history are set, the channel does not start (the caller starts it)
	#   recordingHandoff tuner handover from a recording, from other images; it doesn't exist for us, so it is only told
	#                         if the channel has changed (finish)
	def zap(self, enable_pipzap=False, preview_zap=False, checkParentalControl=True, ref=None, doPlay=True, recordingHandoff=None):
		self.revertMode=None
		ales = ref
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		nref = ales if ales is not None else self.getCurrentSelection()
		if nref is not None and nref.valid() and (nref.flags & (eServiceReference.isDirectory|eServiceReference.isMarker)):
			# HDSatelit: a folder (satellite, bouquet), a header or the first row of the satellite list
			# and a marker do not start: it goes to "last channel", like HEAD (TV key, RADIO key in e1like mode, P+
			# with a stream running); guard ref != nref below does not restart the running channel.
			nref = None
		if enable_pipzap and self.dopipzap and getattr(self.session, "pipshown", False):
			schimbat = self.hdsZapInPip(nref, checkParentalControl)
			if recordingHandoff is not None and hasattr(recordingHandoff, "finish"):
				recordingHandoff.finish(schimbat)
			return
		if (nref is None or not nref.valid()) and self.lastservice.value:
			lastservice = eServiceReference(self.lastservice.value)
			if lastservice.valid():
				nref = lastservice
		if ref is not None and nref is not None and nref.valid() and ref != nref and hds_inlocuit_de_varianta(nref, ref):
			# reserve switched by itself to a working channel variant (Components/HdsDvbIRezerva.py): OK on the
			# channel does not start it again
			nref = ref
		schimbat = False
		acceptat = True
		cazut = getattr(self.session.nav, "hdsAcordareCazuta", None)
		if nref is not None and nref.valid() and (ref is None or ref != nref):
			self.hdsIntraInSatelitulCanalului(nref)
			self.new_service_played = True
			if doPlay and checkParentalControl:
				cere_pin = hds_cere_pin(nref)
				acceptat = self.session.nav.playService(nref) != 1 or cere_pin
			elif doPlay:
				acceptat = self.session.nav.playService(nref, checkParentalControl=False) != 1
			schimbat = acceptat
		elif nref is not None and nref.valid() and doPlay and cazut is not None and cazut() is True:
			# the running channel, but its tuning failed (tuner busy, no signal): OK on it starts it again
			# (Navigation._hdsReiaCazut); last channel and history remain as they were
			if checkParentalControl:
				cere_pin = hds_cere_pin(nref)
				acceptat = self.session.nav.playService(nref) != 1 or cere_pin
			else:
				acceptat = self.session.nav.playService(nref, checkParentalControl=False) != 1
			schimbat = acceptat
		if acceptat and not preview_zap and nref is not None and nref.valid():
			# OK confirms the channel already started by scan or preview. The
			# same zap from web finalizes the preview, without returning to EXIT.
			self.saveRoot()
			if ref is None or ref != nref or getattr(self, "hdsPrevOriginal", None) is not None or self.lastservice.value != nref.toString():
				self.saveChannel(nref)
				config.servicelist.lastmode.save()
				self.addToHistory(nref)
			self.hdsPrevOriginal = None
		if recordingHandoff is not None and hasattr(recordingHandoff, "finish"):
			recordingHandoff.finish(schimbat)
		if not acceptat:
			return False

	def hdsZapInPip(self, nref, checkParentalControl=True):
		"""zap(enable_pipzap=True) with list set to PiP: the channel starts in the small window; the large screen, last channel and
		history remain as they were. True when it started."""
		pip = getattr(self.session, "pip", None)
		if pip is None or nref is None or not nref.valid():
			return False
		curent = pip.getCurrentService()
		if curent is not None and curent == nref:
			return False
		if checkParentalControl:
			from Components.ParentalControl import parentalControl
			if not parentalControl.isServicePlayable(nref, lambda ref=nref: self.zap(enable_pipzap=True, checkParentalControl=False, ref=ref)):
				return False
		return bool(pip.playService(nref))

	def hdsLaCanal(self, canal):
		"""Channel chosen in search: the list is set to it, then like zap() + channelSelected(), but with the chosen reference (zap()
		reads the selection from the list, and a channel from another mode or another bouquet might be missing from it)."""
		ref = eServiceReference(canal.ref)
		if not ref.valid() or self.movemode or self.bouquet_mark_edit != OFF:
			return
		self.hdsPornesteGasit(canal, ref)
		self.asciiOff()
		hds_ecran_radio_dupa_ok()
		self.close(ref)

	def hdsPornesteGasit(self, canal, ref=None):
		"""Starts the channel found in search, without closing the list (the radio list requests it for a TV channel found in
		its search, with the TV list closed)."""
		if ref is None:
			ref = eServiceReference(canal.ref)
		if not ref.valid():
			return
		playing = self.session.nav.getCurrentlyPlayingServiceReference()
		if canal.radio and not config.usage.e1like_radio_mode.value:
			# radio from TV list, when radio has its own list (RADIO key): the station starts, but does not
			# become "last TV channel" (otherwise at the next boot the receiver would start on a radio station in TV mode)
			if playing is None or playing != ref:
				if self.session.nav.playService(ref) != 1:
					self.hdsIstoricRadio(ref)
			return
		if canal.radio:
			if self.mode != MODE_RADIO:
				self.setModeRadio()
		elif self.mode != MODE_TV:
			self.setModeTv()
		self.hdsPunePeLista(ref, canal)
		self.revertMode = None
		if playing is None or playing != ref:
			self.new_service_played = True
			self.session.nav.playService(ref)
			self.saveRoot()
			self.saveChannel(ref)
			config.servicelist.lastmode.save()
			self.addToHistory(ref)

	def newServicePlayed(self):
		ret = self.new_service_played
		self.new_service_played = False
		return ret

	def hdsIstoricRadio(self, ref, cale=()):
		"""Channel confirmed in separate radio screen, without moving TV list."""
		if self.history_radio and self.history_radio[-1][-1] == ref:
			return
		self.history_radio.append(list(cale) + [ref])
		del self.history_radio[:-HISTORYSIZE]
		self.hdsPozitieRadio = len(self.history_radio) - 1
		_hds_scrie_istoric(HDS_ISTORIC_RADIO, self.history_radio, self.hdsIstoriceSalvate)

	def hdsSalveazaIstoric(self):
		self.hdsIstoricActiv = True
		fisier = HDS_ISTORIC_RADIO if self.history is self.history_radio else HDS_ISTORIC_TV
		_hds_scrie_istoric(fisier, self.history, self.hdsIstoriceSalvate)

	def addToHistory(self, ref):
		if self.servicePath is not None:
			tmp=self.servicePath[:]
			tmp.append(ref)
			try:
				del self.history[self.history_pos+1:]
			except:
				pass
			self.history.append(tmp)
			hlen = len(self.history)
			if hlen > HISTORYSIZE:
				del self.history[0]
				hlen -= 1
			self.history_pos = hlen-1
			if hasattr(self, "hdsSalveazaIstoric"):
				self.hdsSalveazaIstoric()

	def hdsIstoricPornire(self, ref):
		"""Bar starts channel directly, without zap(). We put it after restored history, once. Entry
		path is remembered position (lastroot), from which it restores its position and first list opening; without
		remembered position, or with a position from satellite list remembered on two levels (from before group
		list), satellite list, as hdsRefaLocul. No list reads or root changes here.
		-> True if it placed entry."""
		if self.hdsIstoricActiv or ref is None or not ref.valid():
			return False
		sateliti = eServiceReference(self.hdsSatelitiRefStr())
		cale = [eServiceReference(x) for x in (self.lastroot.value or "").split(";") if x]
		if not cale or (cale[0] == sateliti and any(hds_e_loc_de_satelit(c.getPath()) for c in cale[1:])):
			cale = [sateliti]
		self.hdsIstoricActiv = True
		if self.history and self.history[-1][-1] == ref:
			return True
		self.history.append(cale + [ref])
		del self.history[:-HISTORYSIZE]
		self.history_pos = len(self.history) - 1
		self.hdsSalveazaIstoric()
		return True

	def historyBack(self):
		hlen = len(self.history)
		if hlen > 1 and self.history_pos > 0:
			self.history_pos -= 1
			self.setHistoryPath()

	def historyNext(self):
		hlen = len(self.history)
		if hlen > 1 and self.history_pos < (hlen-1):
			self.history_pos += 1
			self.setHistoryPath()

	def setHistoryPath(self):
		path = self.history[self.history_pos][:]
		self.hdsSalveazaIstoric()
		ref = path.pop()
		if not path:
			# an entry without a location (added while the list didn't have a path yet, e.g., the channel chosen in mosaic before the
			# first opening of the list): only the channel, the list remains where it is; path[-1] below would crash with IndexError
			self.session.nav.playService(ref)
			self.saveChannel(ref)
			return
		del self.servicePath[:]
		self.servicePath += path
		self.saveRoot()
		root = path[-1]
		cur_root = self.getRoot()
		# HDSatelit: "Satellites" is filled with its name and order (hdsUmpleSateliti); setRoot would take it from the
		# kernel, with nameless rows and the cable at the end (there, a channel without a satellite remains in the history, e.g., a stream)
		sateliti = self.hdsPeRadacinaSateliti()
		if cur_root and cur_root != root and not sateliti:
			self.setRoot(root)
		self.session.nav.playService(ref)
		if sateliti:
			if cur_root is None or cur_root != root:
				self.hdsDeschideSateliti(canal=ref)
			else:
				# the channel from history (usually with the list closed): like a new opening, only its location opened
				self.hdsProaspata = True
				self.hdsNormalizeaza()
		else:
			self.setCurrentSelection(ref)
		self.saveChannel(ref)

	def saveRoot(self):
		path = ''
		for i in self.servicePath:
			path += i.toString()
			path += ';'
		if path and path != self.lastroot.value:
			self.lastroot.value = path
			self.lastroot.save()

	def restoreRoot(self):
		tmp = [x for x in self.lastroot.value.split(';') if x != '']
		current = [x.toString() for x in self.servicePath]
		if tmp != current or self.rootChanged or not self.hdsAreCanale(self.getRoot()):
			self.hdsRefaLocul(self.lastroot.value)
			self.rootChanged = False

	def preEnterPath(self, refstr):
		# HDSatelit: FAV and color keys first set the mode (see hdsAsiguraRadacina); the location remembered under
		# the key is restored only if it has channels, otherwise the key shows what it requests (BLUE: bouquet list or
		# Favorites), not "Satellites", where restoreRoot would lead
		self.hdsAsiguraRadacina()
		if self.servicePath and self.servicePath[0] != eServiceReference(refstr):
			pathstr = self.lastroot.value
			if pathstr is not None and pathstr.find(refstr) == 0 and hds_cale_de_pornire(pathstr, self.hdsAreCanaleText) is not None 					and not self.hdsLoculEInBuchete(pathstr):
				self.restoreRoot()
				lastservice=eServiceReference(self.lastservice.value)
				if lastservice.valid():
					self.hdsSelecteazaCanalul(lastservice)
				return True
		return False

	def saveChannel(self, ref):
		if ref is not None:
			try:
				from Components.HdsCanalTinut import e_film
				if e_film(ref):
					return          # the receiver starts on the last channel, not on a movie
			except ImportError:
				pass
			refstr = ref.toString()
		else:
			refstr = ""
		if refstr != self.lastservice.value:
			self.lastservice.value = refstr
			self.lastservice.save()
			# HDSatelit: the channel, in its small file, after remaining on screen for a minute (a single write for
			# multiple zaps), so that a shutdown without clean exit (watchdog, power) starts on the channel you were
			# watching (Components/HdsCanalTinut.py)
			try:
				from Components.HdsCanalTinut import programeaza_scrierea
				programeaza_scrierea()
			except Exception as e:
				print("[ChannelSelection] HdsCanalTinut: %r" % (e,))

	def setCurrentServicePath(self, path):
		if self.history:
			self.history[self.history_pos] = path
		else:
			self.history.append(path)
		self.setHistoryPath()

	def getCurrentServicePath(self):
		if self.history:
			return self.history[self.history_pos]
		return None

	def recallPrevService(self):
		hlen = len(self.history)
		if hlen > 1:
			if self.history_pos == hlen-1:
				tmp = self.history[self.history_pos]
				self.history[self.history_pos] = self.history[self.history_pos-1]
				self.history[self.history_pos-1] = tmp
			else:
				tmp = self.history[self.history_pos+1]
				self.history[self.history_pos+1] = self.history[self.history_pos]
				self.history[self.history_pos] = tmp
			self.setHistoryPath()

	def hdsUrcaDinIptv(self):
		"""EXIT in an IPTV group (a country): one step up, in the list where the group is visible, with the cursor on it: the satellite list with the
		IPTV row open (country list) or the IPTV folder in the bouquet list. There are many groups, and the user browses them; only from there does
		EXIT go up further or close the list. The group can also be reached by another path: from search or from web zap (path Bouquets -> group),
		from their remembered location, from a path with the group alone. Then the step above does not have the group in it (the bouquet list placed
		the cursor on the last row, and the single group closed the list at the first EXIT), so EXIT leads to the country list, like the green key.
		-> True if it went up."""
		if getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF or self.pathChangeDisabled:
			return False
		root = self.getRoot()
		if root is None or not self.servicePath or not hds_e_dosar_iptv(root.getPath()):
			return False
		radacina = self.hdsAntetIptv()
		if radacina is None:
			# without the IPTV folder (radio list, missing module): nothing to compare (in enigma2 == None it throws ValueError)
			return False
		sateliti = eServiceReference(self.hdsSatelitiRefStr())
		sus = self.servicePath[-2] if len(self.servicePath) > 1 else None
		if sus is not None and (sus == radacina or (len(self.servicePath) == 2 and sus == sateliti) or root == radacina):
			# the step above shows the group (IPTV folder, satellite list) or is the IPTV folder itself, moved up from the bouquet list
			prev = self.pathUp(True)
			if self.hdsPeRadacinaSateliti():
				self.hdsDeschise.add(HDS_POZ_IPTV)
				self.hdsUmpleSateliti(sus, prev, canonic=False)
			else:
				self.setRoot(sus)
				self.setCurrentSelection(prev)
			return True
		if root == radacina:
			# IPTV folder alone in path: it's not a country; EXIT goes further as in any top list
			return False
		# a country entered by another path: country list (Satellites with IPTV open), cursor on the country; the remembered location does not change
		self.clearPath()
		self.enterPath(sateliti, True)
		self.hdsDeschise = set([HDS_POZ_IPTV])
		self.hdsUmpleSateliti(sateliti, root, canonic=False)
		return True

	def cancel(self):
		# closing the list. Going up from an IPTV group is for the EXIT key (hdsTastaExit): cancel() called from code (after channel
		# menu, after an archive show, when the list switches to radio) closes the list even from a group, it does not go up a step
		if self.revertMode is None:
			self.restoreRoot()
			lastservice=eServiceReference(self.lastservice.value)
			if lastservice.valid() and self.getCurrentSelection() != lastservice:
				self.hdsSelecteazaCanalul(lastservice)
		elif self.revertMode == MODE_TV:
			self.setModeTv()
		elif self.revertMode == MODE_RADIO:
			self.setModeRadio()
		self.revertMode = None
		self.asciiOff()
		self.close(None)

class RadioInfoBar(Screen):
	def __init__(self, session):
		Screen.__init__(self, session)
		self["RdsDecoder"] = RdsDecoder(self.session.nav)

class ChannelSelectionRadio(ChannelSelectionBase, ChannelSelectionEdit, ChannelSelectionEPG, SelectionEventInfo, InfoBarBase):
	ALLOW_SUSPEND = True

	def __init__(self, session, infobar, faraPornire=False):
		ChannelSelectionBase.__init__(self, session)
		ChannelSelectionEdit.__init__(self)
		ChannelSelectionEPG.__init__(self)
		SelectionEventInfo.__init__(self)
		InfoBarBase.__init__(self)
		self.infobar = infobar
		# faraPornire: only the list (up arrow on the TV bar); the current service runs until a station is chosen with OK
		self.hdsFaraPornire = faraPornire
		# a service started while the list was at the top of the bar stack (__evServiceStart): on closing, the bar chooses the tracks
		self.hdsPornitInLista = False
		if type(self) is ChannelSelectionRadio:
			self.skinName = ["HdsListaCanaleRadio", "ChannelSelectionRadio"]
			self.hdsAspectEcrane()
			self.hdsPornesteCapul()
			self.hdsPornesteFavorite()
			if SystemInfo.get("HdsTemaSimplu", False):
				from Screens.HdsCascada import Cascada
				self.hdsCascada = Cascada(self)
		self.onLayoutFinish.append(self.onCreate)
		# the radio list is a new screen at each opening: search reopened after a station started from it, at the first execution
		# (after onCreate, when the started station has already started)
		self.onExecBegin.append(self.hdsRedeschideCautarea)

		self.info = session.instantiateDialog(RadioInfoBar) # our simple infobar

		# TV = TV list (hdsTastaTV), like RADIO in TV list; RADIO remains in the radio list (cursor on the started station); EXIT
		# closes the list and leaves the radio station running (__onClose)
		self["actions"] = ActionMap(["OkCancelActions", "TvRadioActions"],
			{
				"keyTV": self.hdsTastaTV,
				"keyRadio": self.hdsTastaRadio,
				"cancel": self.hdsTastaExit,
				"ok": self.hdsOkDirect,
			})

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evStart: self.__evServiceStart,
				iPlayableService.evEnd: self.__evServiceEnd
			})

########## RDS Radiotext / Rass Support BEGIN
		self.infobar = infobar # reference to real infobar (the one and only)
		self["RdsDecoder"] = self.info["RdsDecoder"]
		self["RdsActions"] = HelpableActionMap(self, "InfobarRdsActions",
		{
			"startRassInteractive": (self.startRassInteractive, _("View Rass interactive..."))
		},-1)
		self["RdsActions"].setEnabled(False)
		infobar.rds_display.onRassInteractivePossibilityChanged.append(self.RassInteractivePossibilityChanged)
		self.onClose.append(self.__onClose)

	def __onClose(self):
		# The list can also be closed via Screen.close (station chosen from an extension), without cancel().
		# The listener must not remain attached to the destroyed screen at the next RDS message.
		ascultatori = self.infobar.rds_display.onRassInteractivePossibilityChanged
		if self.RassInteractivePossibilityChanged in ascultatori:
			ascultatori.remove(self.RassInteractivePossibilityChanged)
		# EXIT leaves the radio station running: the previous TV channel does not start (the antenna does not move). TV starts
		# only when the user chooses it: TV key, "TV" tab and "Switch to TV list" (hdsTastaTV: bar opens TV list with InfoBar.showTv,
		# which starts the last TV channel) or a TV channel chosen in search (hdsLaCanal). InfoBarBase.__close
		# (called before, from the same onClose) removed the list from the ServiceEventTracker stack and noted the started
		# station as the old service: its events would no longer reach the bar. The station now remains the bar's (the same
		# tool as for the movie player closed by a channel). The evStart and track list (evUpdatedInfo) of the
		# services started while the list was open were received by the list, which does not choose the tracks: the bar now chooses
		# the audio and subtitle, like after a zap. Otherwise, the station remained on the default track (not the one chosen
		# manually and remembered), and a TV channel started from web over the list remained without subtitles, until the
		# next zap.
		ServiceEventTracker.hdsPreiaServiciul()
		if self.hdsPornitInLista:
			alege = getattr(self.infobar, "hdsAlegeDinNou", None)
			if alege is not None:
				try:
					alege()
				except Exception as e:
					print("[ChannelSelectionRadio] pistele dupa lista radio: %s" % e)
		# Small bar (RadioInfoBar) is made with instantiateDialog, so only the list closes it. Without deleteDialog,
		# its window disappears along with the list, but its elements (logo, station name) remain linked to common
		# sources (CurrentService): at the next started station they draw in a widget without a parent and enigma2 stops
		# (ASSERT in ewidget.cpp). Source RdsDecoder is also the list's (self["RdsDecoder"]) and the list destroys it
		# in doClose, so it is removed from the bar first, so it is not destroyed twice.
		info = self.info
		if info is not None:
			self.info = None
			if isinstance(info, dict) and "RdsDecoder" in info:
				del info["RdsDecoder"]
			self.session.deleteDialog(info)

	def hdsBaraMicaPesteLista(self):
		"""The radio's small bar (RadioInfoBar) is shown over the radio list only with a skin without the image screen:
		in HdsListaCanaleRadio it would cover the color key row and the last rows of the list, and the started
		station, show and RDS text are in the right window."""
		return not self.hdsCapVazut

	def startRassInteractive(self):
		self.info.hide();
		self.infobar.rass_interactive = self.session.openWithCallback(self.RassInteractiveClosed, RassInteractive)

	def RassInteractiveClosed(self):
		if self.hdsBaraMicaPesteLista():
			self.info.show()
		self.infobar.rass_interactive = None
		self.infobar.RassSlidePicChanged()

	def RassInteractivePossibilityChanged(self, state):
		self["RdsActions"].setEnabled(state)
########## RDS Radiotext / Rass Support END

	def cancel(self):
		self.info.hide()
		#set previous tv service
		self.close(None)

	def __evServiceStart(self):
		self.hdsAlesDeOm = 0  # boot chain: empty Favorites no longer remain list.
		self.hdsPornitInLista = True
		service = self.session.nav.getCurrentService()
		if service:
			info = service.info()
			if info:
				refstr = info.getInfoString(iServiceInformation.sServiceref)
				self.servicelist.setPlayableIgnoreService(eServiceReference(refstr))
		self.hdsRedeseneazaDupaCanalVechi()
		if self.execing:
			self.hdsActualizeazaAcum()

	def hdsRedeseneazaDupaCanalVechi(self):
		"""Recheck frontend availability after the old channel's three-second cache expires.
		Only a changed tuner mask needs the delayed repaint; without TunerInfo keep the old behavior."""
		generatie = self.hdsGeneratieGri = getattr(self, "hdsGeneratieGri", 0) + 1
		try:
			self.hdsMascaGri = self.session.screen["TunerInfo"].getTunerUseMask()
		except (AttributeError, KeyError, TypeError):
			self.hdsMascaGri = None
		ceas = getattr(self, "hdsCeasGri", None)
		if ceas is None:
			ceas = self.hdsCeasGri = eTimer()
		ceas.callback[:] = [lambda: self.hdsRedeseneazaGri(generatie)]
		ceas.start(3500, True)

	def hdsRedeseneazaGri(self, generatie=None):
		# A callback from a previous zap must not publish over the current service.
		if generatie is not None and generatie != getattr(self, "hdsGeneratieGri", 0):
			return
		if generatie is not None:
			self.hdsGeneratieGri = generatie + 1
		if not getattr(self, "execing", True):
			return
		try:
			masca = self.session.screen["TunerInfo"].getTunerUseMask()
		except (AttributeError, KeyError, TypeError):
			masca = None
		# Releasing a frontend changes availability; an unchanged mask needs no repaint.
		if masca is not None and masca == getattr(self, "hdsMascaGri", None):
			return
		ref = eServiceReference()
		service = self.session.nav.getCurrentService()
		info = service and service.info()
		if info:
			ref = eServiceReference(info.getInfoString(iServiceInformation.sServiceref))
		self.servicelist.setPlayableIgnoreService(ref)

	def __evServiceEnd(self):
		self.hdsGeneratieGri = getattr(self, "hdsGeneratieGri", 0) + 1
		self.servicelist.setPlayableIgnoreService(eServiceReference())
		if self.execing:
			self.hdsActualizeazaAcum(oprit=True)

	def saveRoot(self):
		path = ''
		for i in self.servicePathRadio:
			path += i.toString()
			path += ';'
		if path and path != config.radio.lastroot.value:
			config.radio.lastroot.value = path
			config.radio.lastroot.save()

	def restoreRoot(self):
		tmp = [x for x in config.radio.lastroot.value.split(';') if x != '']
		current = [x.toString() for x in self.servicePath]
		if tmp != current or self.rootChanged or not self.hdsAreCanale(self.getRoot()):
			self.hdsRefaLocul(config.radio.lastroot.value)
			self.rootChanged = False

	def hdsCanalulCurent(self):
		# in radio list, the satellite of the last radio station; without it, of the currently started channel
		ref = eServiceReference(config.radio.lastservice.value)
		if ref.valid():
			return ref
		return ChannelSelectionBase.hdsCanalulCurent(self)

	def preEnterPath(self, refstr):
		if self.servicePathRadio and self.servicePathRadio[0] != eServiceReference(refstr):
			pathstr = config.radio.lastroot.value
			# HDSatelit: as in ChannelSelection.preEnterPath, location remembered only if it has channels
			if pathstr is not None and pathstr.find(refstr) == 0 and hds_cale_de_pornire(pathstr, self.hdsAreCanaleText) is not None 					and not self.hdsLoculEInBuchete(pathstr):
				self.restoreRoot()
				lastservice=eServiceReference(config.radio.lastservice.value)
				if lastservice.valid():
					self.hdsSelecteazaCanalul(lastservice)
				return True
		return False

	def onCreate(self):
		self.setRadioMode()
		self.restoreRoot()
		lastservice=eServiceReference(config.radio.lastservice.value)
		if self.hdsFaraPornire:
			# cursor on the last radio station, without starting and without stopping: EXIT leaves the current channel untouched
			if lastservice.valid():
				self.hdsSelecteazaCanalul(lastservice)
		elif lastservice.valid():
			self.hdsSelecteazaCanalul(lastservice)
			if self.session.nav.playService(lastservice) != 1:
				self.hdsRetinePost(lastservice)
		else:
			self.session.nav.stopService()
		if self.hdsBaraMicaPesteLista():
			self.info.show()
		if self.hdsCapPornit:
			self.hdsCapLaDeschidere()

	def hdsTastaTV(self):
		"""TV key (and "TV" tab, and list menu) in radio list: TV list. Radio list closes, and the bar opens the TV list
		as soon as it returns to the front (InfoBar.showTv starts the last TV channel). Without the bar (TV list cannot
		be opened), the previous TV channel starts here, so the user can still reach the TV."""
		if self.movemode or self.bouquet_mark_edit != OFF:
			return
		if not hds_dupa_inchidere(lambda infobar: infobar.showTv()):
			tv = eServiceReference(config.tv.lastservice.value)
			if tv.valid():
				self.session.nav.playService(tv)
		self.cancel()

	def hdsTastaRadio(self):
		"""RADIO key in radio list: list remains (radio does not stop); cursor moves to the started station, like TV
		key in TV list."""
		if self.movemode or self.bouquet_mark_edit != OFF:
			return
		hdsCapLaLista(self)
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None or not ref.valid() or not self.hdsEPostRadio(ref):
			# nothing started or a TV channel (list opened with up arrow from TV bar): last radio station
			ref = eServiceReference(config.radio.lastservice.value)
		if not ref.valid():
			return
		if self.hdsPeRadacinaSateliti():
			# on satellite list: location of the opened station and cursor on the station; a station without location (DAB+ from
			# satellite): cursor on its folder
			if not self.hdsArataCanalul(ref):
				intrare = self.hdsIntrareSatelit(ref)
				if intrare is not None:
					self.setCurrentSelection(intrare)
		elif self.getCurrentSelection() != ref:
			self.hdsSelecteazaCanalul(ref)

	def hdsComutaLista(self, dinFila=True):
		if dinFila:
			hds_cap_urmator_pune(HdsCapLista.FILA)
		self.hdsTastaTV()

	def hdsEPostRadio(self, ref):
		if HdsCapLista is None:
			return True
		return HdsCapLista.e_radio(ref.type, ref.getUnsignedData(0))

	def channelSelected(self): # just return selected service
		if self.hdsOkPeSateliti() or self.hdsOkPeBuchetGol() or self.hdsOkPeBuchete():
			return
		ref = self.getCurrentSelection()
		if self.movemode:
			self.toggleMoveMarked()
		elif (ref.flags & 7) == 7:
			self.enterPath(ref)
		elif self.bouquet_mark_edit != OFF:
			if not (self.bouquet_mark_edit == EDIT_ALTERNATIVES and ref.flags & eServiceReference.isGroup):
				self.doMark()
		elif not (ref.flags & eServiceReference.isMarker): # no marker
			cur_root = self.getRoot()
			if not cur_root or not (cur_root.flags & eServiceReference.isGroup):
				playingref = self.session.nav.getCurrentlyPlayingServiceReference()
				cazut = hds_flux_cazut()
				if playingref is None or playingref != ref or cazut:
					if self.session.nav.playService(ref, forceRestart=cazut) != 1:
						self.hdsRetinePost(ref)
					config.radio.lastservice.value = ref.toString()
					config.radio.lastservice.save()
				self.saveRoot()
				# OK on a station (and on the one already running): list closes and the station remains full screen, with the
				# radio screen, like OK in TV list; before, the list remained open and OK seemed to do nothing
				hds_ecran_radio_dupa_ok()
				self.cancel()

	def hdsRetinePost(self, ref):
		retine = getattr(getattr(self.infobar, "servicelist", None), "hdsIstoricRadio", None)
		if retine:
			retine(ref, self.servicePathRadio)

	def hdsLaCanal(self, canal):
		# a station found in search: like OK in list (sets to it, starts it, list closes, radio screen)
		ref = eServiceReference(canal.ref)
		if not ref.valid() or self.movemode or self.bouquet_mark_edit != OFF:
			return
		if not getattr(canal, "radio", True):
			# a TV channel chosen in the search from the radio list: the user chose TV. Radio list closes, and the bar's TV
			# list starts it like a channel found there (last TV channel, location in list, history); the radio station does
			# not become the last station with a TV channel
			if hds_dupa_inchidere(lambda infobar: infobar.servicelist.hdsPornesteGasit(canal)):
				self.cancel()
			return
		self.hdsPunePeLista(ref, canal)
		playingref = self.session.nav.getCurrentlyPlayingServiceReference()
		if playingref is None or playingref != ref:
			if self.session.nav.playService(ref) != 1:
				self.hdsRetinePost(ref)
			config.radio.lastservice.value = ref.toString()
			config.radio.lastservice.save()
		self.saveRoot()
		hds_ecran_radio_dupa_ok()
		self.cancel()

class SimpleChannelSelection(ChannelSelectionBase, SelectionEventInfo):
	# OE-Alliance: third argument currentBouquet (AutoTimer, EPGRefresh, EPGSearch, OFDb give it positionally): True = list opens
	# in the current bouquet of the channel list, on the running channel (hdsLaBuchetulDeAcum). Without it, as before.
	def __init__(self, session, title, currentBouquet=False, *args, **kwargs):
		self.currentBouquet = bool(currentBouquet)
		ChannelSelectionBase.__init__(self, session)
		SelectionEventInfo.__init__(self)
		if type(self) is SimpleChannelSelection:
			self.skinName = ["HdsListaCanaleSimpla", "SimpleChannelSelection"]
			self.hdsAspectEcrane()
			self.hdsPornesteCapul()
		self["actions"] = ActionMap(["OkCancelActions", "TvRadioActions"],
			{
				"cancel": self.hdsTastaExit,
				"ok": self.hdsOkDirect,
				"keyRadio": self.setModeRadio,
				"keyTV": self.setModeTv,
			})
		self.title = title
		self.onLayoutFinish.append(self.layoutFinished)

	def layoutFinished(self):
		self.setModeTv()
		if self.currentBouquet:
			self.hdsLaBuchetulDeAcum()
		if self.hdsCapPornit:
			self.hdsCapLaDeschidere()

	def hdsLaBuchetulDeAcum(self):
		"""currentBouquet=True: the bouquet where the bar's channel list is (TV or radio, like it) and the running channel. Without the
		bar or without the bouquet, the list remains as setModeTv opened it. Does not throw."""
		try:
			from Screens.InfoBar import InfoBar
			lista = getattr(InfoBar.instance, "servicelist", None)
			ref = lista.getRoot() if lista is not None else None
			if ref is None or not ref.valid():
				return
			# an empty bouquet does not: the choice remains as setModeTv (hdsFaraListaGoala) opened it
			if not self.hdsAreCanale(ref):
				return
			if getattr(lista, "mode", MODE_TV) == MODE_RADIO and self.mode != MODE_RADIO:
				self.setModeRadio()
			if self.servicelist.getRoot() != ref:
				self.clearPath()
				if ref != self.bouquet_root:
					self.enterPath(self.bouquet_root)
				self.enterPath(ref)
			acum = self.session.nav.getCurrentlyPlayingServiceOrGroup()
			if acum is not None and acum.valid():
				self.setCurrentSelection(acum)
		except Exception as e:
			print("[SimpleChannelSelection] buchetul de acum:", e)

	def channelSelected(self): # just return selected service
		if self.hdsOkPeSateliti() or self.hdsOkPeBuchete():
			return
		ref = self.getCurrentSelection()
		if (ref.flags & 7) == 7:
			self.enterPath(ref)
		elif not (ref.flags & eServiceReference.isMarker):
			ref = self.getCurrentSelection()
			self.close(ref)

	def hdsLaCanal(self, canal):
		# choosing a channel (e.g., for a timer): the found channel returns directly
		ref = eServiceReference(canal.ref)
		if ref.valid():
			self.close(ref)

	def setModeTv(self):
		self.setTvMode()
		self.showFavourites()
		self.hdsFaraListaGoala()

	def setModeRadio(self):
		self.setRadioMode()
		self.showFavourites()
		self.hdsFaraListaGoala()

	# HDSatelit: in simple selection (channel for CI module, for a timer) the keys that change the list (colors, CH+ / CH-, TV /
	# RADIO) bring focus to the list even when the list remains in place (GREEN on "Satellites" restores it without setRoot):
	# otherwise the focus remained at the top of the list, with the selection off, and OK pressed the tab (TV <-> Radio)
	# or a group instead of choosing the channel (darog69, Vu+ Duo4K, 0.7.3). Same after OK on TV | Radio tab: simple selection
	# is a single choice, so after switching the cursor is on a channel and the next OK chooses it (until 0.7.5 the focus
	# remained on the tab, as in the main list, and the second OK returned the list to TV; TODO 10.11 17:33).
	def hdsListaCeruta(self):
		hdsCapLaLista(self)

	def showAllServices(self):
		ChannelSelectionBase.showAllServices(self)
		self.hdsListaCeruta()

	def showSatellites(self, changeMode=False):
		ChannelSelectionBase.showSatellites(self, changeMode)
		self.hdsListaCeruta()

	def showProviders(self):
		ChannelSelectionBase.showProviders(self)
		self.hdsListaCeruta()

	def showFavourites(self):
		if self.servicelist.getRoot() is None and not self.pathChangeDisabled and \
				not self.preEnterPath(self.bouquet_rootstr):
			# first fill: the list doesn't have a root yet, and getRoot() gives the bouquet root (for plugins), so
			# showFavourites would think the list is already on bouquets and would leave it empty; with bouquets that have
			# channels, even hdsFaraListaGoala didn't open the Satellites list: channel selection opened empty (0.7.3, test receiver and darog69)
			self.hdsAlesDeOm = time.time()
			self.clearPath()
			self.enterPath(self.bouquet_root)
		else:
			ChannelSelectionBase.showFavourites(self)
		self.hdsListaCeruta()

	def nextBouquet(self):
		ChannelSelectionBase.nextBouquet(self)
		self.hdsListaCeruta()

	def prevBouquet(self):
		ChannelSelectionBase.prevBouquet(self)
		self.hdsListaCeruta()

	def hdsFaraListaGoala(self):
		# HDSatelit: choosing a channel (e.g., for a timer) no longer starts on empty Favorites
		if not self.hdsAreCanale(self.getRoot()):
			self.hdsDeschideSateliti()


class ChannelSelectionSetup(object):
	"""OE-Alliance name requested by theme settings plugins (ChannelSelectionSetup.updateSettings(session, force=True) after writing
	the theme; TOT batch, 12.11.2026). The image keeps its channel list settings in its screens and applies them itself, so
	updateSettings has nothing to change; opened as a screen, it shows Settings > Preferences (setup "usage")."""

	def __new__(cls, session, *argumente, **chei):
		from Screens.Setup import Setup
		return Setup(session, "usage")

	@staticmethod
	def updateSettings(session, force=False):
		return None

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['ChannelSelection.__init__'])
