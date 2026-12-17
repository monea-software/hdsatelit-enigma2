# Modificat de moneasoftware.com si hdsatelit.com, 2026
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
	# capul listelor de canale (fila TV | Radio, randul „Caută canal…”, OK tinut apasat); fara el listele merg ca inainte
	from Components import HdsCapLista
except ImportError as e:
	HdsCapLista = None
	print("[ChannelSelection] capul listei lipseste: %s" % e)
try:
	# canalul ales pus in Favorite (sau scos) dintr-o apasare: tasta FAV si MENU; fara modul lista merge ca inainte
	from Components import HdsFavorite
except ImportError as e:
	HdsFavorite = None
	print("[ChannelSelection] Favorite dintr-o apasare lipseste: %s" % e)
try:
	# retelele citite la scanare (numele, numerele canalelor date de operator): lista retelei in ordinea numerelor
	from Components import HdsRetele
except ImportError as e:
	HdsRetele = None
	print("[ChannelSelection] retelele scanate lipsesc: %s" % e)
profile("ChannelSelection.py after imports")

FLAG_SERVICE_NEW_FOUND = 64 #define in lib/dvb/idvb.h as dxNewFound = 64
FLAG_IS_DEDICATED_3D = 128 # HDSatelit: numele din alte imagini (canal 3D), cerut de pluginurile lor


# EDC1312A-3 (13.12.2026, proba pe .133): dreamboxEDIT scrie in bouquets.tv/radio „#NAME User - bouquets (TV)”, E-Channelizer
# „#NAME User - Bouquets (tv)” (si pachetele care fac fisierul de la zero); ca „Bouquets (TV)” al imaginii, radacina se arata
# „Buchete”, nu cu numele in engleza al editorului.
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
	"""Setare locala listei; ConfigSubsection incarca si valoarea salvata anterior."""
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
	"""Numai dosarul DVB Canale al unui satelit, nu furnizori, relee sau alte surse."""
	if ref is None or not ref.valid() or not ref.flags & eServiceReference.isDirectory:
		return False
	cale = ref.getPath()
	return (0 <= ref.getUnsignedData(4) >> 16 < 3600 and hds_e_loc_de_satelit(cale)
		and "FROM" not in cale and hds_fel_extra(cale) is None)


def primaMare(text):
	"""Randul meniului listei cu prima litera mare: traducerile vechi ale randurilor incep cu litera mica in multe limbi
	(ro, en, fr, es, ru, tr...), iar randurile noi ale imaginii cu mare. In turca i mic devine I cu punct."""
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
	"""HDSatelit 0.7.0: None daca `ref` nu poate intra in Stream Relay (nu e un canal DVB), altfel True/False: trece prin
	releu, din lista sau singur (0.7.4, canalele cu ICAM), deci meniul spune ce se intampla cu adevarat
	(Components/HdsStreamRelay.py, incarcat abia la meniul listei)."""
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
			# primul rand al listei pe sateliti nu e nici canal, nici dosar: meniul fara randurile lor
			current = eServiceReference()
		elif getattr(csel, "hdsRandInPlus", None) is not None and csel.hdsRandInPlus(current):
			# un rand pus de imagine in lista buchetelor (o lista a retelei, Toate canalele, După satelit, După furnizor):
			# nu e un buchet din fisier, deci nici stergere, nici mutare pe el
			current = eServiceReference()
		current_root = csel.getRoot()
		current_sel_path = current.getPath()
		current_sel_flags = current.flags
		inBouquetRootList = current_root and current_root.getPath().find('FROM BOUQUET "bouquets.') != -1 #FIXME HACK
		inBouquet = csel.getMutableList() is not None
		haveBouquets = config.usage.multibouquet.value

		# cautarea de canale (ca tasta TEXT sau OK tinut apasat in lista) si trecerea pe lista cealalta (ca tastele
		# TV / RADIO), primele randuri: meniul listei le da si fara taste dedicate
		fav = ""
		if csel.bouquet_mark_edit == OFF and not csel.movemode:
			menu.append(ChoiceEntryComponent(text = (_("Caută canale"), self.hdsCautare)))
			if getattr(csel, "hdsCapPornit", False):
				if csel.mode == MODE_RADIO:
					menu.append(ChoiceEntryComponent(text = (_("Treci la lista TV"), self.hdsComuta)))
				else:
					menu.append(ChoiceEntryComponent(text = (_("Treci la lista radio"), self.hdsComuta)))
			# canalul ales in Favorite sau scos de acolo, ca tasta FAV (randul lipseste pe un dosar sau un marcaj)
			fav = csel.hdsFavText() if hasattr(csel, "hdsFavText") else ""
			if fav:
				menu.append(ChoiceEntryComponent(text = (fav, self.hdsFavorit)))
			# editorul de canale (Screens/HdsEditorCanale.py), deschis pe buchetul si canalul de acum
			if hds_editor_disponibil():
				# TODO 1904 (Eduard 29.10.2026): in lista buchetelor, un buchet nou dupa rezolutie, limba, subtitrari,
				# sunet... (filtrele editorului), apoi inapoi in lista buchetelor, pe el
				if inBouquetRootList:
					menu.append(ChoiceEntryComponent(text = (_("Creează buchet nou"), self.hdsBuchetNou)))
					# 0.7.6 (RBC, Pete29871 LinuxSat 164155): buchetul de sub cursor redenumit direct, fara drumul prin
					# Editor (Components/HdsRedenumireBuchet.py, aceeasi functie ca editorul; in web: /channels)
					if hds_buchet_de_redenumit(current):
						menu.append(ChoiceEntryComponent(text = (_("Redenumește buchetul"), self.hdsRedenumesteBuchet)))
				menu.append(ChoiceEntryComponent(text = (_("Editor"), self.hdsEditor)))
				menu.append(ChoiceEntryComponent(text = (_("Liste virtuale de rețea"), self.hdsListeRetele)))
			from Components.HdsTrisRezerva import pentruSetare as trisPotrivit
			if current is not None and trisPotrivit(current.toString()):
				menu.append(ChoiceEntryComponent(text = (_("TRIS: rezervă de internet"), self.hdsTrisRezerva)))
			# celelalte variante ale canalului pe acelasi satelit, ascunse in lista (Components/HdsVarianteCanal.py)
			n = csel.hdsCateVariante(current) if hasattr(csel, "hdsCateVariante") else 0
			if n:
				menu.append(ChoiceEntryComponent(text = (_("Alte variante (%d)") % n, self.hdsVariante)))
			# 0.7.5: emisiunile trecute ale unui canal de internet cu arhiva la furnizor (Screens/HdsIptvArhiva.py)
			if current_sel_path and "/tv/" in current_sel_path:
				try:
					from Screens.HdsIptvArhiva import canalCuArhiva
					if canalCuArhiva(current.toString()):
						menu.append(ChoiceEntryComponent(text = (_("Emisiunile trecute"), boundFunction(self.hdsArhiva, current))))
				except Exception as e:
					print("[ChannelContextMenu] arhiva: %s" % type(e).__name__)
			# 0.7.5 (LCS, orion_bilo, peretele LinuxSat 7480): canalul de pornire ales cu o apasare, pe canalul de sub cursor
			# (Components/HdsListaSetari.py; in web: /channels); pe canalul ales deja, randul il scoate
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
			# 0.7.5 (LCS, Ozgur e-mailul 6323): tot aspectul listei intr-un ecran, la vedere (data/setup.xml hds_lista_canale)
			menu.append(ChoiceEntryComponent(text = (_("Setări"), self.hdsSetari)))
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
					# HDSatelit 0.7.0: Stream Relay (Components/HdsStreamRelay.py), numai la canalele DVB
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
						# fara buchete multiple, "add service to favourites" face ce face randul FAV de sus ("Adaugă la
						# Favorite"): un singur rand, cel de sus; acesta ramane numai cand randul FAV lipseste
						if not inBouquet and not fav:
							append_when_current_valid(current, menu, (_("add service to favourites"), self.addServiceToBouquetSelected), level = 0)
				else:
					# HDSatelit: dosarul listei unei retele (numerele operatorului) nu e un satelit: nu se sterge si nu
					# se copiaza ca buchet (cererea nucleului din spatele lui are toate canalele locului)
					dosarRetea = HdsRetele is not None and HdsRetele.e_cale_de_retea(current_sel_path)
					# nici 'IPTV' si grupele lui: nu sunt sateliti, canalele nu stau in lamedb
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
					append_when_current_valid(current, menu, (_("remove entry"), self.removeBouquet), level = 0)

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
			# Operatiile vechi raman disponibile impreuna; Editor este drumul principal.
			operatii = (self.toggleMoveMode, self.showMarkerInputBox, self.bouquetMarkStart,
				self.editAlternativeServices, self.showAlternativeServices, self.removeAlternativeServices,
				self.addAlternativeServices, self.removeCurrentService, self.removeBouquet,
				self.copyCurrentToBouquetList, self.showBouquetInputBox, self.addServiceToBouquetSelected)
			self.hdsMeniuAvansat = [rand for rand in menu if rand[0][1] in operatii]
			menu = [rand for rand in menu if rand[0][1] not in operatii]
			# 0.7.7 (BQT, Ozgur e-mailul 6509): „Redenumește buchetul” si in Avansat, dupa „add bouquet” (ro „Adăugare
			# buchet”, tr „Yeni buket oluştur”; acolo l-a cautat el); ramane si in meniul principal, aceeasi functie
			if self.hdsMeniuAvansat and any(rand[0][1] == self.hdsRedenumesteBuchet for rand in menu):
				dupa = [i for i, rand in enumerate(self.hdsMeniuAvansat) if rand[0][1] == self.showBouquetInputBox]
				self.hdsMeniuAvansat.insert(dupa[0] + 1 if dupa else 0,
					ChoiceEntryComponent(text = (_("Redenumește buchetul"), self.hdsRedenumesteBuchet)))
			if self.hdsMeniuAvansat:
				menu.append(ChoiceEntryComponent(text = (_("Avansat"), self.hdsAvansat)))
		menu.append(ChoiceEntryComponent(text = (primaMare(_("back")), self.cancelClick)))
		self.hdsMeniuPrincipal = menu
		self["menu"] = ChoiceList(menu)
		# Sursele cerute de temele meniului. Numai albastru are aici o actiune colorata.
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
		# meniul se inchide intai; lista deschide cautarea din exitContext (o fereastra se inchide intarziat)
		self.close(("hdsCautare",))

	def hdsComuta(self):
		# la fel: lista trece pe cealalta (TV <-> Radio) abia dupa ce meniul s-a inchis
		self.close(("hdsComuta",))

	def hdsFavorit(self):
		# la fel: canalul in Favorite (sau intrebarea de scoatere) abia dupa ce meniul s-a inchis
		self.close(("hdsFavorit",))

	def hdsEditor(self):
		# la fel: editorul de canale se deschide din lista, dupa ce meniul s-a inchis
		self.close(("hdsEditor",))

	def hdsBuchetNou(self):
		# la fel: editorul pe filtre se deschide din lista, dupa ce meniul s-a inchis
		self.close(("hdsBuchetNou",))

	def hdsRedenumesteBuchet(self):
		# la fel: tastatura cu numele buchetului se deschide din lista, dupa ce meniul s-a inchis
		self.close(("hdsRedenumesteBuchet",))

	def hdsRedenumesteCanal(self):
		# the keyboard with the channel name opens from the list, after the menu has closed
		self.close(("hdsRedenumesteCanal",))

	def hdsTrisRezerva(self):
		self.close(("hdsTrisRezerva",))

	def hdsVariante(self):
		# la fel: alegerea variantei se deschide din lista, dupa ce meniul s-a inchis
		self.close(("hdsVariante",))

	def hdsSetari(self):
		"""0.7.5 (LCS): Setari lista de canale (data/setup.xml hds_lista_canale). Schimbarile se vad pe loc in lista
		(Components/HdsListaSetari.reface); la iesirea din setari meniul se inchide si ramane lista."""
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
		"""0.7.5 (LCS): receptorul porneste de acum pe canalul `ref_text` ("" = inapoi la ultimul canal urmarit)."""
		from Components.HdsListaSetari import alege_canal_pornire
		alege_canal_pornire(ref_text)
		if ref_text:
			text = _("Receptorul va porni pe acest canal după o repornire.")
		else:
			text = _("Receptorul va porni pe ultimul canal urmărit.")
		self.session.openWithCallback(lambda *a: self.close(False), MessageBox, text, MessageBox.TYPE_INFO, timeout=3)

	def hdsArhiva(self, service):
		"""0.7.5: emisiunile trecute ale canalului (Screens/HdsIptvArhiva.py). O emisiune pornita inchide meniul si lista (ca un zap, exitContext hdsArhiva);
		Inapoi intoarce in meniu."""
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
		"""HDSatelit 0.7.0: canalul pus in Stream Relay sau scos (Components/HdsStreamRelay.py); daca e canalul de pe
		televizor, porneste din nou, ca schimbarea sa se vada."""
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
			# Cablul si terestrul au selectori proprii in DB; API-ul primeste int32.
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
		# 0.7.5 (LCF, baderwabas LinuxSat 164126): satelitul, frecventa, polarizarea, rata de simboluri, FEC si sistemul
		# canalului ALES in lista (nu al celui pornit), din lista de canale, fara tuner (HdsCommon.rand_transponder_ales);
		# gol pe dosare, marcaje si canale de internet; tema il pune sub panoul din dreapta (hdsTpAles)
		self["hdsTpAles"] = StaticText("")
		self.servicelist.connectSelChanged(self.__selectionChanged)
		self.timer = eTimer()
		self.timer.callback.append(self.updateEventInfo)
		self.onShown.append(self.updateEventInfo)
		for el in (config.usage.hds_lista_rand_tehnic, config.usage.hds_lista_panou_stanga):
			el.addNotifier(self.hdsPanouAlegere, initial_call=False)
		self.onClose.append(self.hdsInchidePanouAlegere)
		self.hdsPastreazaRezumat = True

	def __selectionChanged(self):
		if self.execing:
			self.timer.start(30, True)

	def updateEventInfo(self):
		cur = self.getCurrentSelection()
		# panoul randului ales: randul cum e desenat in lista (numele tradus al buchetului Favorite)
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
		for el in (config.usage.hds_lista_rand_tehnic, config.usage.hds_lista_panou_stanga):
			el.removeNotifier(self.hdsPanouAlegere)
		self.__dict__.pop("_hdsPanouGeometrie", None)
		self.__dict__.pop("_hdsPanouAplicat", None)
		self.__dict__.pop("_hdsPanouSemn", None)
		self.__dict__.pop("_hdsPanouRapidSemn", None)
		self.__dict__.pop("_hdsPanouMonitor", None)
		rezumat = self.__dict__.pop("_hdsRezumat", None)
		if rezumat is not None:
			rezumat.doClose()

	def hdsPanouAlegere(self, element=None):
		"""Reface panoul numai la schimbarea optiunilor, a widgeturilor sau a geometriei temei."""
		from enigma import ePoint, eSize
		tehnic = config.usage.hds_lista_rand_tehnic.value
		stanga = config.usage.hds_lista_panou_stanga.value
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
		rapid = (tehnic, stanga, renderere, lista_box, dimensiune)
		if self.__dict__.get("_hdsPanouRapidSemn") == rapid:
			# Fara deplasare, numai descrierile si randul tehnic cer rearanjare.
			# Cu deplasare, tema poate muta orice widget peste marginea panoului.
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
					# Tema poate schimba numai latimea unui panou deja mutat/extins de noi.
					geometrie[renderer] = tuple(v if v != ultim else baza
						for v, ultim, baza in zip(box, vechi[1], geometrie[renderer]))
		for renderer in list(geometrie):
			if renderer not in actual:
				del geometrie[renderer]
				aplicat.pop(renderer, None)
		semn = (tehnic, stanga, tuple(actual.items()), lista_box)
		if self.__dict__.get("_hdsPanouSemn") == semn:
			self._hdsPanouRapidSemn = rapid
			return
		descrieri, tehnice = [], []
		for renderer, (inst, box) in actual.items():
			# Aceeasi referinta hraneste si pictograma: optiunea randului tehnic priveste textul.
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
		if not descrieri:
			self._hdsPanouSemn = semn
			self._hdsPanouRapidSemn = rapid
			self._hdsPanouMonitor = ()
			return
		left = min(geometrie[r][0] for r in descrieri)
		shift = 0
		if lista_box is not None:
			shift = min(32, max(0, left - lista_box[0] - lista_box[1] - 8))
		for renderer, (x, y, w, h) in list(geometrie.items()):
			inst = getattr(renderer, "instance", None)
			if inst is None:
				continue
			nx = x - shift if x >= left else x
			if actual[renderer][1][:2] != (nx, y):
				inst.move(ePoint(nx, y))
			if renderer in tehnice:
				(renderer.show if tehnic else renderer.hide)()
			if renderer in descrieri:
				bottom = max([y + h] + [geometrie[r][1] + geometrie[r][3] for r in tehnice
					if abs(geometrie[r][0] - x) <= 64 and geometrie[r][1] >= y + h])
				h = h if tehnic else bottom - y
				if actual[renderer][1][2:] != (w, h):
					inst.resize(eSize(w, h))
				layout = getattr(renderer, "_layout", None)
				if layout is not None:
					layout()
			aplicat[renderer] = (inst, (nx, y, w, h))
		self._hdsPanouSemn = (tehnic, stanga, tuple((r, aplicat[r]) for r in actual), lista_box)
		self._hdsPanouRapidSemn = rapid
		self._hdsPanouMonitor = tuple(actual) if shift else tuple(dict.fromkeys(descrieri + tehnice))

	def hdsPuneTransponderul(self, ref):
		"""Randul transponderului canalului ales (sursa hdsTpAles); o eroare lasa randul gol, lista merge mai departe."""
		sursa = self.get("hdsTpAles")
		if sursa is None:
			return
		try:
			from Components.Converter.HdsCommon import rand_transponder_ales
			text = rand_transponder_ales(ref)
		except Exception as eroare:
			print("[ChannelSelection] transponderul canalului ales: %s" % eroare)
			text = ""
		if sursa.getText() != text:
			sursa.setText(text)

class ChannelSelectionEPG:
	def __init__(self):
		# INFO (si EPG, aceeasi actiune in keymap.xml) trece prin infoKeyPressed, numele din OE-Alliance pe care il leaga
		# pluginurile de ghid ale temelor (AIFury / FuryEPG: "ChannelSelection has no attribute infoKeyPressed", Wlad,
		# forumul 948, TODO 16.11 FUR). Metoda se cauta la fiecare apasare, ca o legare facuta de plugin dupa deschiderea
		# listei sa se vada; fara plugin, INFO deschide ghidul canalului, ca pana acum.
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
					# HDSatelit: EXIT in mutare sau in editare termina numai mutarea/editarea (lista ramane deschisa);
					# altfel EXIT ajunge la lista (hdsTastaExit: inapoi un nivel, in lista de sus inchide)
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
				filename = eEnv.resolve('${sysconfdir}/enigma2/') + refstr[:pos]
		# HDSatelit: lista DVB-I scoasa de om nu se mai pune singura la loc (Components/HdsDvbISetari, semnul listei scoase)
		if filename is not None:
			try:
				from Components import HdsDvbISetari
				HdsDvbISetari.scoasaDeOm(filename)
			except Exception as e:
				print("[ChannelSelection] lista DVB-I scoasa:", e)
		self.removeCurrentService()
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
		hdsFavReface(self)  # in editare tasta FAV nu face nimic: tasta desenata dispare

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
		"""Buchetele personale scoase din Avansat raman scoase, cu copie pe fir."""
		from Components import HdsReparaBuchete as R
		root, ref = self.getRoot(), self.servicelist.getCurrent()
		if root is None or ref is None or not root.valid() or not ref.valid():
			return False
		parinte = R.O._nume_rand("#SERVICE " + root.toString())
		nume = next(iter(R._trimiteri("#SERVICE " + ref.toString())), None)
		# Listele generate si alternativele isi pastreaza gestionarii de pana acum.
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
				mutableList.flushChanges() #FIXME dont flush on each single removed service
				self.servicelist.removeCurrent()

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
			# lista buchetelor: cat tine mutarea are numai buchetele din fisier (randurile in plus nu se muta), dupa
			# mutare iar cu ele (hdsRanduriBuchete)
			ales = self.getCurrentSelection()
			self.servicelist.setRoot(cur_root)
			if ales is not None and ales.valid():
				self.servicelist.setCurrent(ales)
		if getattr(self, "hdsCapPornit", False):
			# in mutare capul listei nu se foloseste si nu se arata (hdsDeseneazaCapul)
			self.hdsCapInLista()
		hdsFavReface(self)  # in mutare tasta FAV nu face nimic: tasta desenata dispare

	def hdsSemneLaMutare(self, root):
		"""OE-Alliance: semnele numerotate ale unui buchet (randurile „-” puse de Fast Scan) se vad in mutare (se pot muta si
		sterge, iar locul fiecarui rand e cel din buchet), altfel nu (se numara). Lista se umple din nou NUMAI pentru un buchet
		care are asemenea semne: o lista fara ele ramane neatinsa. -> True cand a umplut-o."""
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
		# meniul lucreaza pe canalul ales: focusul trece intai in lista, cu selectia aratata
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
			# 0.7.5: o emisiune din arhiva a pornit (Screens/HdsIptvArhiva.py): lista se inchide ca dupa un zap (cancel ar urca
			# doar o treapta dintr-o grupa IPTV)
			self.revertMode = None
			self.asciiOff()
			self.close(None)
			return
		if close:
			self.cancel()

def _hdsUmplereAtomica(functie):
	"""Abonatii selectiei primesc numai lista completa, cu cursorul definitiv."""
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
# lista de canale nu se mai deschide goala. Cand locul tinut minte (config.tv.lastroot / config.radio.lastroot) e gol,
# nu mai exista sau duce la o lista fara canale (de ex. Favorite goale dupa flash), se deschide lista „Sateliți" pe
# satelitul canalului curent; in ea cablul si terestrul stau primele, sus, apoi satelitii de la vest la est.
# Hotararile sunt functiile de mai jos, fara nimic din enigma in ele, ca sa se poata proba pe PC
# (test_lista_canale_pornire.py).
HDS_POZ_CABLU = 0xFFFF
HDS_POZ_TERESTRU = 0xEEEE
# 'IPTV' in lista pe sateliti, ca un loc: nu vine din nucleu (canalele lui stau numai in buchete, Components/HdsIptvSurse.py)
HDS_POZ_IPTV = 0xFFFE
HDS_CALE_IPTV = 'hdsiptv'


def hds_numar_canale(serviceHandler, ref):
	"""HDSatelit 0.7.6 (FRZ): cate canale numerotate are buchetul ref (fara dosare si semne; semnele numerotate din Fast Scan
	se numara, ca in OE-Alliance). O singura lista din C++ (getContent "S": referintele ca text, al doilea camp e flags), nu un
	apel getNext/valid/flags pe fiecare canal: la buchetele mari de internet (zeci de mii de randuri) bucla veche tinea firul
	interfetei 10 s (raportul 2136)."""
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
	"""HDSatelit 0.7.6 (LP2, TODO 15.11 11:07 (LPN)): goleste numerotarea tinuta minte (ChannelSelection.bouquetNumOffsetCache:
	numerele din lista si cifrele tastate) cand buchetele s-au reincarcat de cand a fost facuta. Buchetele se reincarca si din
	afara listei (eDVBDB.reloadBouquets din sursele IPTV, editorul de canale, interfata web, Bouquet Maker, orice plugin):
	pana acum numerele ramaneau cele vechi pana la o editare in lista sau o repornire. Versiunea buchetelor sta pe aceasta
	functie (atributul versiune, crescut de invelisul pus de hds_numara_reincarcarile), iar numerotarea tine versiunea cu care
	a fost facuta (stare["versiune"]). Se cheama inainte de orice citire din cache: getBouquetNumOffset intoarce direct o
	cheie gasita, deci o cheie veche ar trece altfel. -> versiunea de acum."""
	versiune = getattr(hds_stare_numerotare_la_zi, "versiune", 0)
	if cache:
		stare = cache.get(None)
		if stare is None or stare.get("versiune") != versiune:
			cache.clear()
	return versiune


# HDSatelit 0.7.6 (LP2): metodele eDVBDB care schimba buchetele din memorie: reincarcarea si apelurile interfetei comune a
# pluginurilor (lib/dvb/db.h: addOrUpdateBouquet, appendServicesToBouquet, removeBouquet schimba buchetele fara reloadBouquets)
HDS_SCHIMBA_BUCHETELE = ("reloadBouquets", "loadBouquet", "addOrUpdateBouquet", "appendServicesToBouquet", "removeBouquet",
	"reloadServicelist", "loadServicelist")


def hds_numara_reincarcarile(clasa, nume=HDS_SCHIMBA_BUCHETELE):
	"""HDSatelit 0.7.6 (LP2): pune pe clasa eDVBDB un invelis peste fiecare metoda care schimba buchetele (reloadBouquets si
	apelurile de buchete ale pluginurilor): face acelasi lucru (metoda din C++, cu aceleasi argumente si acelasi rezultat) si
	apoi creste versiunea buchetelor (hds_stare_numerotare_la_zi). O singura poarta pentru toate reincarcarile, si ale
	pluginurilor straine: pe clasa, nu pe un obiect (eDVBDB.getInstance() da de fiecare data alt obiect Python; pluginurile il
	iau cu from enigma import eDVBDB, aceeasi clasa), fara cele 10 locuri din lib/python schimbate de mana. Fiecare metoda e
	invelita o singura data (semnul _hds_lp2); cele care lipsesc din nucleu se sar. -> numele metodelor invelite."""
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
	"""HDSatelit 0.7.6 (LP2): metoda `vechi` (din C++) invelita: acelasi rezultat, apoi versiunea buchetelor + 1 (si cand
	metoda cade). Functie separata, ca fiecare invelis sa-si tina metoda lui (o functie facuta in bucla le-ar lega pe toate de
	ultima)."""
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


# HDSatelit 0.7.6 (MIA, TODO 15.11 11:48 (LP2)): metodele listei editabile (eServiceCenter.list(buchet).startEdit(), clasa
# iMutableServiceListPtr din lib/service/iservice.h) care schimba buchetul din memorie pe loc, fara reloadBouquets; un plugin
# strain care adauga, scoate sau muta canale ori buchete asa lasa altfel numerele vechi. setListName si flushChanges nu schimba
# numerotarea. Acelasi invelis LP2, pe clasa SWIG (enigma2 e construit fara -builtin, deci clasa e o clasa Python).
HDS_SCHIMBA_LISTA_EDITABILA = ("addService", "removeService", "moveService")

try:
	from enigma import iMutableServiceListPtr
	hds_numara_reincarcarile(iMutableServiceListPtr, HDS_SCHIMBA_LISTA_EDITABILA)
except Exception as e:
	print("[ChannelSelection] versiunea buchetelor, lista editabila: %r" % (e,))


def hds_stare_numerotare(cache, serviceHandler, radacina):
	"""HDSatelit 0.7.6 (FRZ, LPN): starea numerotarii din cache (sub cheia None): lista buchetelor radacinii, cate s-au numarat
	si cate canale au. Facuta din nou cand lipseste (cache golit) sau cand radacina e alta (TV <-> Radio pe acelasi ecran).
	0.7.6 (LP2): si cand buchetele s-au reincarcat de atunci (hds_stare_numerotare_la_zi)."""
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
	"""HDSatelit 0.7.6 (LPN): numara buchetul de pe locul stare["i"] si trece la urmatorul. stare["locuri"][i] = cate canale
	sunt inaintea buchetului de pe locul i (dupa loc, nu dupa text: acelasi semn poate sta si in TV si in Radio)."""
	r = stare["buchete"][stare["i"]]
	cache.setdefault(r.toString(), stare["n"])
	stare["locuri"].append(stare["n"])
	stare["i"] += 1
	if r.flags & eServiceReference.isDirectory:
		stare["n"] += hds_numar_canale(serviceHandler, r)


def hds_numerotare_pana_la(cache, serviceHandler, radacina, tinta):
	"""HDSatelit 0.7.6 (FRZ): completeaza cache (ChannelSelection.bouquetNumOffsetCache: textul buchetului -> cate canale sunt
	inaintea lui) pana la buchetul tinta. Buchetele se numara in ordine si numai pana la tinta; unde s-a oprit se tine in cache,
	sub cheia None (golirea cache-ului, la orice editare, o ia de la capat). O tinta care nu e in lista buchetelor primeste
	numarul tuturor canalelor, ca inainte, si ramane in cache (inainte se numara din nou la fiecare cerere).
	0.7.6 (LPN): starea tine minte si radacina; TV <-> Radio pe acelasi ecran (setModeRadio nu goleste cache-ul) o ia de la capat
	pe lista buchetelor radacinii noi (altfel buchetele radio primeau numarul tuturor canalelor TV)."""
	stare = hds_stare_numerotare(cache, serviceHandler, radacina)
	buchete = stare["buchete"]
	while tinta not in cache and stare["i"] < len(buchete):
		r = buchete[stare["i"]]
		text = r.toString()
		cache.setdefault(text, stare["n"])
		if text == tinta:
			break           # canalele lui se numara abia cand se cere un buchet de dupa el
		hds_numara_urmatorul(cache, serviceHandler, stare)
	if tinta not in cache:
		cache[tinta] = stare["n"]
	return cache[tinta]


def hds_canal_in_buchet(serviceHandler, buchet, k):
	"""HDSatelit 0.7.6 (LPN, TODO 15.11 10:03 (FRZ)): al k-lea canal numerotat al buchetului, cu numaratoarea lui
	InfoBarGenerics.searchNumberHelper (dosarele si semnele nu se numara, semnele numerotate din Fast Scan da), dintr-o singura
	lista din C++ (getContent "S"), nu cu getNext/valid/flags pe fiecare canal pana la numar.
	-> (referinta, 0); (None, 0) cand numarul cade pe un semn numerotat (nu porneste nimic, ca in OE-Alliance);
	(None, cate canale lipsesc) cand buchetul are mai putine."""
	lista = serviceHandler.list(buchet) if k > 0 else None
	if lista is None:
		return None, k
	fara = eServiceReference.isDirectory | eServiceReference.isMarker
	numerotat = getattr(eServiceReference, "isNumberedMarker", 256)   # nucleul fals al unor probe nu-l are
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
	"""HDSatelit 0.7.6 (LPN, TODO 15.11 10:03 (FRZ)): canalul cu numarul `numar` tastat pe telecomanda, cu mai multe buchete
	(InfoBarGenerics.zapToNumber si fereastra cifrelor). Inainte se lua canal cu canal (searchNumberHelper: getNext pe fiecare
	canal al fiecarui buchet de dinaintea numarului, la fiecare cifra), ca bucla din getBouquetNumOffset de la FRZ. Acum
	locul fiecarui buchet vine din aceeasi numerotare tinuta minte (stare["locuri"], cu hds_numerotare_pana_la: buchetele
	numarate o data, fiecare dintr-o singura lista, si numai pana la cel cautat), iar in buchetul gasit se cauta o data
	(hds_canal_in_buchet).
	-> (referinta sau None, buchetul ei sau None)."""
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
	"""Calea unui dosar din 'IPTV': radacina lui sau o grupa a furnizorului."""
	return 'FROM BOUQUET' in (cale or "") and HDS_CALE_IPTV in cale


# locurile adaugate de extensii (Components/HdsLocuriLista.py), dupa IPTV: 0xFF00, 0xFF01, ... in ordinea registrului
HDS_POZ_LOC = 0xFF00
HDS_LOCURI_MAX = 0xFE


def hds_e_poz_loc(poz):
	return HDS_POZ_LOC <= poz < HDS_POZ_LOC + HDS_LOCURI_MAX


def hds_e_dosar_loc(cale):
	"""Calea unui dosar al unui loc adaugat de o extensie: radacina lui sau o grupa."""
	if 'FROM BOUQUET' not in (cale or ""):
		return False
	try:
		from Components import HdsLocuriLista as L
		return L.locDosar(cale) is not None
	except Exception as e:
		print("[ChannelSelection] locurile extensiilor: %s" % e)
		return False


def hds_cheie_satelit(poz):
	"""Locul unui rand din lista „Sateliți" dupa pozitia lui (namespace >> 16, fara semn): cablul primul, apoi
	terestrul, apoi IPTV, apoi satelitii dupa pozitie, ca in nucleu (vestul ca negativ: 30,0W, ..., 0,8W, 4,8E, ..., 42,0E)."""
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
	"""intrari: [(poz, rand)] in ordinea data de nucleu -> randurile in ordinea listei „Sateliți". Sortarea e stabila,
	deci „Canale / Furnizori / Nou" ale aceluiasi loc raman impreuna si in aceeasi ordine."""
	return [rand for poz, rand in sorted(intrari, key=lambda x: hds_cheie_satelit(x[0]))]


def hds_lista_are_canale(serviceHandler, ref, adancime=1):
	"""True daca lista data de ref are macar un canal (serviciu, nu marcaj si nu dosar). Un dosar (buchet, satelit)
	se deschide cel mult `adancime` niveluri. Se opreste la primul canal gasit, deci si pe „Toate" (17.000 de canale)
	citeste doar inceputul listei."""
	if ref is None or not ref.valid():
		return False
	cale = ref.getPath()
	if "FROM" in cale and not ("BOUQUET" in cale or "SATELLITES" in cale or "PROVIDERS" in cale):
		# eDVBDB::startQuery opreste enigma2 (eFatal) pe o cerere pe care nu o cunoaste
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
	"""locul: textul din config.tv.lastroot / config.radio.lastroot (referinte despartite prin ';').
	-> referintele (text) de refacut, sau None cand lista s-ar deschide goala: loc gol, loc care nu mai exista sau
	lista fara canale. are_canale(ref_text) spune daca lista de la capatul caii are ce arata."""
	cale = [x for x in (locul or "").split(";") if x != ""]
	if not cale or not are_canale(cale[-1]):
		return None
	return cale


# HDSatelit: lista „Sateliți” e o singura lista pe grupe. Primul rand
# deschide (sau inchide) toate grupele; fiecare loc (cablul, terestrul, apoi satelitii de la vest la est) are un
# rand-antet, inchis („+”) sau deschis („−”), cu numarul de canale; sub un antet deschis stau canalele locului, in
# ordinea dupa nume a dosarului lui. La fiecare deschidere a listei e deschis numai locul canalului de acum, cu cursorul
# pe canal; cautarea (HdsCautareCanale) cauta in toate canalele, oricare ar fi deschise. Antetul e dosarul „Canale” al
# locului, cu numele schimbat; furnizorii si canalele noi ale locului nu mai au rand aici (Furnizori are tasta galbena).
# Fonturile interfetei nu au triunghiuri, dar au „+” si „−” (U+2212). Hotararile fara enigma de mai jos se probeaza pe PC
# (test_lista_sateliti.py).
HDS_SEMN_INCHIS = "+"
HDS_SEMN_DESCHIS = u"\u2212"
# primul rand al listei pe sateliti: un marcaj cu nume (nu se intra in el si nucleul nu il citeste niciodata ca lista)
HDS_REF_TOATE = "1:64:0:0:0:0:0:0:0:0:"
# PRF0212C: dupa atat de la facerea listei, radacina ei se pune in repaus (ChannelSelection.hdsPregatesteLista): dupa API,
# indexul canalelor (~150 s pe .129) si ghidul IPTV din copie; la 60 s cadea in fereastra pornirii (API3 87 s fata de 66)
HDS_PREGATIRE_LISTA_MS = 300000
# randul unei pozitii numai cu radio in lista TV: tot un marcaj cu nume, unul pe pozitie (nu se intra in el)
HDS_REF_NUMAI_RADIO = "1:64:%X:0:0:0:0:0:0:0:"
HDS_LAMEDB = "/etc/enigma2/lamedb"


def hds_text_antet(nume, n, deschis, text_numar, neprins=False):
	"""Numele randului-antet al unui loc: semnul starii, numele locului si cate canale are; la o pozitie ale carei
	canale au venit din alta lista si pe care acest receptor n-a receptionat niciodata semnal
	(Components/HdsIstoricSemnal.aduse_fara_semnal), un semn scurt la sfarsit."""
	if n is None:  # un loc care nu stie cate canale are (lista se umple dosar cu dosar)
		return u"%s %s" % (HDS_SEMN_DESCHIS if deschis else HDS_SEMN_INCHIS, nume)
	text = u"%s %s \u00b7 %s" % (HDS_SEMN_DESCHIS if deschis else HDS_SEMN_INCHIS, nume, text_numar(n))
	return text + u" \u00b7 " + _("din altă listă, fără semnal aici") if neprins else text


def hds_locuri_numai_radio(pozitii_tv, numere_radio):
	"""Pozitiile de satelit cu posturi radio si fara niciun canal TV, in ordinea listei 'Sateliți' -> [(pozitia, cate
	posturi)]. Lista TV nu le-ar arata deloc (nucleul pune o pozitie in lista numai daca are un serviciu de felul listei),
	iar omul ar crede ca scanarea n-a gasit nimic acolo."""
	return sorted(((poz, n) for poz, n in numere_radio.items() if n and poz < 3600 and poz not in pozitii_tv),
		key=lambda x: hds_cheie_satelit(x[0]))


def hds_text_numai_radio(nume, n):
	"""Textul randului: pozitia, 'numai radio' si cate posturi."""
	try:
		from Components.HdsIndexCanale import ngettext as plural
	except ImportError:
		plural = lambda unu, multe, k: unu if k == 1 else multe
	return _("%(loc)s · numai radio, %(numar)s") % {"loc": nume, "numar": plural("%d post", "%d posturi", n) % n}


def hds_pozitii_neprinse(pozitii):
	"""Dintre locurile date (namespace >> 16, fara semn), pozitiile de satelit aduse din alta lista (importul, listele
	implicite) pe care acest receptor n-a receptionat niciodata semnal. Pozitiile scanate aici, cele cu originea
	nestiuta si un istoric necitit nu se semneaza (nimic nu se semneaza din nestiinta)."""
	try:
		from Components import HdsIstoricSemnal
		return HdsIstoricSemnal.aduse_fara_semnal(pozitii)
	except Exception as e:
		print("[ChannelSelection] istoricul semnalului: %s" % e)
		return set()


def hds_poz_din_text(text):
	"""Locul (namespace >> 16, fara semn) din textul unei referinte DVB (toString), sau None."""
	parti = (text or "").split(":")
	if len(parti) < 7:
		return None
	try:
		return int(parti[6] or "0", 16) >> 16
	except ValueError:
		return None


def hds_fara_nume(sc, ref):
	"""Serviciul DVB nu are nume in lamedb: eDVBService::getName da atunci „(...)”."""
	info = sc.info(ref)
	return info is not None and info.getName(ref) == "(...)"


def hds_numara_pe_pozitii(texte):
	"""[referinte ca text] -> {loc: cate canale}: numarul de pe antetele inchise, dintr-o singura cerere la nucleu."""
	numere = {}
	for t in texte:
		poz = hds_poz_din_text(t)
		if poz is not None:
			numere[poz] = numere.get(poz, 0) + 1
	return numere


def hds_pas_in_bloc(i, prim, ultim, directie):
	"""Randul de dupa (directie > 0) sau dinaintea lui i in blocul de canale [prim, ultim] al unui loc deschis, cu
	trecere de la un capat la celalalt (P+ / P- raman in satelitul canalului); None cand i nu e in bloc."""
	if prim > ultim or not prim <= i <= ultim:
		return None
	if directie > 0:
		return prim if i >= ultim else i + 1
	return ultim if i <= prim else i - 1


def hds_antet_vecin(antete, i, directie):
	"""CH+ / CH- in lista pe sateliti: antetul de dupa / dinaintea randului i (indicii antetelor, crescator), cu trecere
	de la capat la capat; None fara antete."""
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
	"""STANGA / DREAPTA in lista, dupa pagina mutata de lista: lista trece la celalalt capat numai cand cursorul n-a mai
	avut unde merge (era deja pe primul / ultimul rand care se poate alege). 0.7.7 (BQT, Ozgur e-mailul 6509): pe ultima
	pagina, si intr-o lista de o singura pagina (lista buchetelor din Favorite), DREAPTA duce intai pe ultimul rand
	(elistbox.cpp: pageDown peste capat = moveToEnd) si abia apasarea urmatoare la inceput; STANGA intai pe primul rand,
	apoi pe ultimul, ca in celelalte imagini. Pana in 0.7.6 trecerea se facea cand pagina de pe ecran ramanea aceeasi,
	deci DREAPTA sarea peste ultimul rand direct la inceput."""
	return index_inainte == index_dupa


def hds_e_loc_de_satelit(cale):
	"""Calea unui dosar care tine de un loc din „Sateliți” (canalele, furnizorii sau canalele noi ale unui satelit):
	un loc tinut minte de dinainte de lista pe grupe se deschide acum in lista pe grupe. Lista unei retele (in ordinea
	numerelor operatorului, Components/HdsRetele.py) nu e un loc: se redeschide ea."""
	if HdsRetele is not None and HdsRetele.e_cale_de_retea(cale):
		return False
	return "satellitePosition ==" in (cale or "")


# randurile 'Furnizori' si 'Nou' ale unui loc din 'Sateliți' (setarea config.usage.hds_lista_furnizori_nou), in ordinea
# lor sub antet
HDS_FURNIZORI = "furnizori"
HDS_NOU = "nou"
HDS_ORDINE_EXTRA = (HDS_FURNIZORI, HDS_NOU)


def hds_fel_extra(cale):
	"""Felul unui dosar din lista nucleului 'FROM SATELLITES': HDS_FURNIZORI (furnizorii locului), HDS_NOU (canalele
	noi ale locului) sau None (dosarul 'Canale', care devine antetul locului)."""
	cale = cale or ""
	if "FROM PROVIDER" in cale:
		return HDS_FURNIZORI
	if ("flags == %d" % FLAG_SERVICE_NEW_FOUND) in cale:
		return HDS_NOU
	return None


def hds_randuri_extra(extra):
	"""[(fel, dosar)] ale unui loc -> aceleasi, intai furnizorii, apoi canalele noi (cate unul din fiecare)."""
	rez = []
	for fel in HDS_ORDINE_EXTRA:
		for f, dosar in extra:
			if f == fel:
				rez.append((f, dosar))
				break
	return rez


def hds_nume_extra(nume_loc, fel):
	"""Numele randului: '19,2°E Astra 1N - Furnizori' / '... - Nou' (aceleasi texte ca lista de dinainte)."""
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
	"""Postul de pe internet care merge acum a cazut (Screens/HdsEcranRadio.py, laEroareFlux): OK pe el trebuie sa-l porneasca din nou."""
	try:
		from Screens.InfoBar import InfoBar
		return bool(getattr(getattr(InfoBar.instance, "hdsRadio", None), "flux_cazut", False))
	except Exception:
		return False


def hds_ecran_radio_dupa_ok():
	"""OK pe un post in lista: ecranul radio al barei (Screens/HdsEcranRadio.py, okDinLista) se arata pe tot ecranul
	daca merge un post de radio, si daca fusese ascuns cu EXIT. Un canal TV nu il schimba. Fara bara sau fara ecranul
	radio nu face nimic."""
	try:
		from Screens.InfoBar import InfoBar
		leg = getattr(InfoBar.instance, "hdsRadio", None)
		if leg is not None:
			leg.okDinLista()
	except Exception as e:
		print("[ChannelSelection] ecranul radio dupa OK: %s" % e)


def hds_inlocuit_de_varianta(canal, acum):
	"""Programul de acum e varianta pornita de rezerva in locul canalului (Components/HdsDvbIRezerva.inlocuitDe)."""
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
	"""Editorul de canale (Screens/HdsEditorCanale.py, cu partea comuna Components/HdsEditorCanale.py) e in imagine."""
	try:
		from Screens import HdsEditorCanaleLegatura
		return HdsEditorCanaleLegatura.disponibil()
	except Exception as e:
		print("[ChannelSelection] editorul de canale lipseste: %s" % e)
		return False


def hds_deschide_editorul(csel):
	"""Editorul de canale peste lista, pe buchetul si canalul de acum (lista TV sau radio). Dupa o salvare lista se
	reface pe acelasi loc (partea comuna reface si lista barii)."""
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
	"""„Creează buchet nou” (TODO 1904): editorul de canale direct pe filtre; dupa salvare lista buchetelor se reface,
	cu cursorul pe buchetul nou (fisierul lui il da editorul, in buchetCreat)."""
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
	"""Fisierul buchetului omului de sub cursor in lista buchetelor (userbouquet.x.tv), sau "" (nu e buchet din fisier:
	randurile puse de imagine, sateliti, furnizori, buchetele refacute automat). Components/HdsRedenumireBuchet."""
	try:
		if ref is None or not ref.valid() or not ref.flags & eServiceReference.isDirectory:
			return ""
		from Components.HdsRedenumireBuchet import fisier_din_ref, automat
		fisier = fisier_din_ref(ref.toString())
		# un buchet refacut de alt modul (DAB+ / DVB-T2, DVB-I, ultima scanare) si-ar pierde numele: fara intrare
		return fisier if fisier and not automat(fisier) else ""
	except Exception as e:
		print("[ChannelSelection] buchetul de redenumit: %s" % e)
		return ""


def hds_redenumeste_buchet(csel):
	"""MENU > Redenumește buchetul in lista buchetelor (0.7.6, RBC): tastatura cu numele de acum, apoi aceeasi
	redenumire ca editorul de canale (Components/HdsRedenumireBuchet.redenumeste: copia de siguranta, scrierea,
	reincarcarea buchetelor). Lista ramane pe acelasi buchet (fisierul nu se schimba, numai numele); numai o eroare
	(lista deschisa in interfata web, de pilda) se arata intr-o fereastra."""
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
	"""MENU > Redenumește canalul (0.8.0, FX1): the keyboard with the current name, then the editor's rename
	(Components/HdsRedenumireCanal.redenumeste): in a user bouquet only there, elsewhere in the receiver list. The list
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
	"""functie(infobar) imediat ce bara revine in fata, dupa ce lista de canale se inchide. Lista TV si lista radio
	(cu „mod radio separat” oprit) sunt ecrane diferite, deschise de bara (InfoBar.showTv / showRadio); o lista nu o
	deschide direct pe cealalta, ca EXIT din a doua sa duca tot la bara.
	Functia se pune PRIMA in InfoBar.onExecBegin, o singura data: Screen.execBegin opreste sirul dupa primul ecran
	deschis din el, iar alte functii ale barii pot deschide unul (de ex. un mesaj in asteptare, ca eroarea de zap);
	onFirstExecBegin ruleaza abia dupa ele si s-ar pierde. Mesajul ramane in asteptare si se arata la intoarcerea in
	bara. -> False fara bara."""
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
		# numai la intoarcerea de acum; bara revenita in fata mult mai tarziu (lista nu era chiar deasupra ei) nu
		# mai deschide nimic
		if abs(time.time() - cerut) < 3:
			functie(infobar)
	infobar.onExecBegin.insert(0, dupa)
	return True


class HdsTacutActionMap(ActionMap):
	"""ActionMap fara randul „action -> ...” din jurnal: harta capului listei (prioritatea -1) vede fiecare sageata si
	fiecare repetare inaintea listei si pe cele mai multe le lasa listei (intoarce 0); un rand in jurnal la fiecare ar fi
	numai zgomot pe eMMC. Actiunea necunoscuta se scrie in continuare."""
	def action(self, context, action):
		if action in self.actions:
			res = self.actions[action]()
			if res is not None:
				return res
			return 1
		print("unknown action %s/%s! typo in keymap?" % (context, action))
		return 0


# randul capului pe care se deschide lista urmatoare: FILA cand s-a trecut pe ea din fila celeilalte liste
# (o singura data, cel mult cateva secunde dupa cerere)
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
	"""Tastele care lucreaza pe canalul ales in lista (MENU, INFO, EPG, cifrele, marcajele): cu focusul in capul listei
	selectia e stinsa, deci focusul trece intai in lista, ca omul sa vada canalul pe care lucreaza tasta."""
	cap = getattr(ecran, "hdsCap", None)
	if getattr(ecran, "hdsCapPornit", False) and cap is not None and cap.focus is not HdsCapLista.LISTA:
		ecran.hdsCapInLista()


def hdsFavReface(ecran):
	"""Tasta FAV desenata jos in lista, dupa starea de acum (canalul ales, mutarea, editarea); nimic fara Favorite."""
	if getattr(ecran, "hdsFavPornit", False):
		ecran.hdsFavEticheta()


# numarul pastilelor randului grupelor din capul listei (Components/HdsCapLista.GRUPE_LISTEI)
HDS_CAP_GRUPE = 5


def hdsEtichetaBuchete():
	"""Textul tastei albastre (showFavourites) si al pastilei ei din capul listei. Cu mai multe buchete tasta deschide
	lista tuturor buchetelor, deci "Buchete" (text propriu); cu un singur buchet deschide chiar buchetul Favorite, deci
	numele lui. Traducerea lui "Favourites" ramane a buchetului, nu se schimba aici."""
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
	# numele cerut de pluginuri: zap-ul in fereastra PiP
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
		# HDSatelit: cautarea de canale (Screens/HdsCautareCanale.py), in bara de jos a skinului HDSatelit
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

		# HDSatelit: lista „Sateliți” pe grupe (hdsUmpleSateliti). hdsIntrariSateliti: [(loc,
		# antet)] din ultima umplere; hdsBlocuri: [(loc, randul antetului, primul canal, ultimul canal)]; hdsDeschise:
		# locurile deschise; hdsProaspata: lista s-a inchis de la ultima folosire, deci la urmatoarea (deschiderea sau
		# sagetile si P+/P- de pe bara) e deschis iar numai locul canalului de acum (hdsNormalizeaza)
		self.hdsIntrariSateliti = [ ]
		self.hdsIntrariFluxuri = { }
		self.hdsBlocuri = [ ]
		self.hdsDeschise = set()
		self.hdsRandToate = None
		self.hdsRanduriRadio = [ ]
		self.hdsSemnUmplere = None
		self.hdsProaspata = True

		# capul listei (hdsPornesteCapul): oprit pana il porneste una din listele imaginii
		self.hdsCapPornit = False
		self.hdsCapVazut = False
		self.hdsComutare = False
		# Favorite dintr-o apasare (hdsPornesteFavorite): numai lista TV si lista radio ale imaginii
		self.hdsFavPornit = False
		# lista unei retele (hdsReteaLaZi): hdsGeneratieRetea = versiunea fisierului retelelor de la umplere; cat lista e
		# in fata, fisierul se priveste la fiecare HDS_VEGHE_RETEA_MS (o scanare noua, un fisier pus de mana)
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
		# fara grupa (lista goala, scanare in curs): pluginurile afisajului, ca VFDControl, cer totusi numarul
		if bouquet is None or not config.usage.multibouquet.value:
			return 0
		# grupele unui loc adaugat de o extensie: numerele incep de la 1, ca pe ecranul radio
		if hds_e_dosar_loc(bouquet.getPath()):
			return 0
		str = bouquet.toString()
		# 0.7.6 (LP2): numerele facute inainte de o reincarcare a buchetelor (si din afara listei) nu se mai dau
		hds_stare_numerotare_la_zi(self.bouquetNumOffsetCache)
		if str not in self.bouquetNumOffsetCache:
			# HDSatelit 0.7.6 (FRZ, raportul 2136, SF8008 0.7.5, TODO 15.11 08:55): firul interfetei a stat 10,2 s aici la o tasta;
			# buchetele se numara numai pana la cel cerut (restul la cererile urmatoare, de unde a ramas), fiecare dintr-o singura
			# lista (hds_numar_canale), iar o grupa care nu e in lista buchetelor (sub-buchet, grupele omului) se tine minte si ea
			hds_numerotare_pana_la(self.bouquetNumOffsetCache, eServiceCenter.getInstance(), self.bouquet_root, str)
		return self.bouquetNumOffsetCache.get(str, 0)

	def hdsCanalLaNumar(self, numar):
		"""HDSatelit 0.7.6 (LPN, TODO 15.11 10:03 (FRZ)): canalul cu numarul tastat pe telecomanda si buchetul lui, pentru
		InfoBarGenerics.zapToNumber si fereastra cifrelor (hdsCanalDupaNumar), cu numerotarea din bouquetNumOffsetCache (aceeasi
		ca numerele din lista). -> (referinta sau None, buchetul sau None)."""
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
		"""Dupa recuperarea vizibilitatii, Favorite arata radacina filei; restul locurilor raman."""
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
		# versiunea fisierului retelelor INAINTEA umplerii (si cand reteaua nu mai e in fisier: poate reveni)
		self.hdsGeneratieRetea = self.hdsGeneratieRetelei(root)
		retea = self.hdsReteaRadacinii(root)
		self.hdsNumereRetea = {}
		if retea is not None:
			# HDSatelit: lista unei retele (cablul operatorului): canalele in ordinea numerelor operatorului, cu numarul
			# lui in coloana numarului; nucleul nu stie ordinea, deci lista se umple aici (hdsUmpleRetea)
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
			# alta lista (tastele colorate, FAV, CH+/-, intrarea intr-un dosar): cursorul e iar in ea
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
		# HDSatelit: lista unei retele are numele retelei din semnal (titlul: "Sateliți/Cablu Targu Jiu")
		retea = self.hdsReteaRadacinii(ref)
		if retea is not None:
			r = HdsRetele.retea(retea)
			return (r or {}).get("nume") or ref.getName() or _("Cable")
		# HDSatelit: o radacina fara nume care nu e buchet (Sateliți, Toate, Furnizori) nu se mai cere
		# nucleului: eServiceFactoryDVB::info o trimite la informatia de buchet, care nu o gaseste, scrie in jurnal
		# „getBouquet failed" si intoarce un nume gol; numele vine oricum din randurile de mai jos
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
			# radacina cu toate buchetele (#NAME Bouquets (TV) din bouquets.tv): acelasi text ca tasta albastra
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
		# un dosar al unui loc adaugat de o extensie: grupa se umple cand omul intra in ea (Components/HdsLocuriLista.py)
		if hds_e_dosar_loc(ref.getPath()):
			from Components import HdsLocuriLista as L
			if L.laIntrare(ref.getPath(), lambda r=ref: self.hdsDupaIntrareLoc(r)):
				return
		self.servicePath.append(ref)
		self.setRoot(ref, justSet)

	def enterUserbouquet(self, root, save_root=True):
		"""Lista se muta in buchetul `root`, pornind de la radacina buchetelor; ca in OE-Alliance, aceeasi semnatura. O
		cheama pluginurile de cautare rapida la sfarsit (PFastScan, Scan.py), ca lista sa arate buchetul facut de ele;
		save_root=True tine buchetul si dupa repornire (saveRoot, numai la listele care il au)."""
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
		self.hdsAlesDeOm = time.time()  # lista aleasa de om (FAV, culori): se arata si goala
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
		"""ROSU "Toate" (CR4, 0.7.8, tfrc LinuxSat 164191, TODO 18.11 17:38): lista tuturor canalelor ramane pe canalul ales,
		nu pe primul canal al tuturor satelitilor. Intai canalul de sub cursor dinainte (din buchet, satelit, furnizor),
		apoi canalul care ruleaza (ca in OE-Alliance); un dosar, un marcaj sau un canal care nu e in lista sare."""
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
		"""Tasta VERDE si pastila „Sateliți” din capul listei: lista clasica a satelitilor, toti inchisi (si cel al
		canalului de acum), cu cursorul pe randul satelitului canalului de acum; OK deschide unul. Deschiderea listei
		si intoarcerea dintr-un dosar raman cu satelitul canalului de acum deschis (hdsArataSateliti).
		changeMode: argumentul din OE-Alliance (acolo, pe lista satelitilor deja deschisa, schimba forma randurilor).
		Pluginurile scrise pentru OE-Alliance il trimit (FreeChannels, FreeChannelsUi: showSatellites(self, changeMode));
		fara el cadeau cu TypeError (ASF0312A, 03.12.2026, un tester cu SF8008). Lista noastra are o singura forma: a doua apasare pe
		lista satelitilor deschisa le inchide pe toate, ca mai sus, deci argumentul se primeste si atat."""
		self.hdsArataSateliti(inchise=True)

	def hdsArataSateliti(self, inchise=False):
		self.hdsAlesDeOm = time.time()  # lista aleasa de om (FAV, culori): se arata si goala
		if inchise and self.hdsPeRadacinaSateliti():
			# deja in lista pe sateliti: se inchid toate, cursorul pe randul satelitului canalului de acum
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

	# HDSatelit: lista „Sateliți" cu cablul si terestrul sus si pe satelitul canalului curent; locul tinut
	# minte gol, disparut sau fara canale deschide „Sateliți" in loc de o lista goala (vezi hds_cale_de_pornire)
	def hdsSatelitiRefStr(self):
		return '%s FROM SATELLITES ORDER BY satellitePosition'%(self.service_types)

	@_hdsUmplereAtomica
	def hdsUmpleSateliti(self, ref, prev=None, canonic=None, cursor=None, canal=None, inchise=False):
		"""Umple lista „Sateliți” (radacina ref, pusa cu justSet), lista pe grupe: primul rand („Deschide toate
		canalele pe toți sateliții” / „Închide ceilalți sateliți”, cand sunt cel putin doua locuri), apoi cate un antet
		pe loc (cablul, terestrul, satelitii dupa pozitie), cu canalele locurilor deschise sub antet, apoi dosarele
		DAB+ / DVB-T2 din satelit. "Transponder curent" sta inaintea tuturor, primul rand. Ordinea se pune aici: finishFill() ar sorta din nou in nucleu.
		canonic (implicit cand nu e prev): deschis numai locul canalului de acum; altfel raman locurile deschise de om.
		Cursorul: pe cursor, daca e in lista; altfel pe prev (intoarcerea dintr-un dosar); altfel pe canal (implicit
		canalul de acum), sau pe randul locului lui."""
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
		# Identitatile listei sunt separate de canalul si transponderul selectat.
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
						# furnizorii si canalele noi ale locului: fara setare, un singur rand pe loc (furnizorii: tasta
						# galbena); cu setarea, randuri sub antetul locului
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
			# VERDE: lista clasica, toti satelitii inchisi
			self.hdsDeschise = set()
		elif canonic:
			self.hdsDeschise = self.hdsDeschiseCanonic(canal)
		numere = self.hdsNumerePeLocuri() if grupe and numere_gata else {}
		neprinse = hds_pozitii_neprinse([poz for poz, service, nume in grupe if poz != HDS_POZ_IPTV and not hds_e_poz_loc(poz)])
		# dosarele care sunt buchete (DVB-T2 / DAB+ din satelit, transponderul de acum) stau in lista
		# buchetelor (hdsRanduriBuchete); aici numai fara "mai multe buchete", cand lista buchetelor nu exista
		# Listele retelelor raman aici si cu buchete multiple cand setarea le scoate din Buchete.
		cu_dosare = self.hdsDosareInSateliti()
		self.hdsBlocuri = [ ]
		self.hdsRandToate = None
		n = 0
		# "Transponder curent" PRIMUL, sus (tfrc, LinuxSat 164122 #970392, ca in lista buchetelor): canalele
		# transponderului canalului de acum. Fara "mai multe buchete" ca inainte, pentru orice canal; cu ele numai DVB.
		# Cu „Rândul Transponder curent” = Nu (Setări listă de canale), fara el (LST, tamiciav7)
		tp = self.hdsTransponderulRandului(numaiDvb=not cu_dosare)
		if tp is not None:
			self.servicelist.addService(tp)
			n += 1
		if len(grupe) > 1:
			toate = all(poz in self.hdsDeschise for poz, service, nume in grupe)
			rand = eServiceReference(HDS_REF_TOATE)
			rand.setName(_("Închide ceilalți sateliți") if toate else _("Deschide toate canalele pe toți sateliții"))
			self.servicelist.addService(rand)
			self.hdsRandToate = rand
			n += 1
		for poz, service, nume in grupe:
			# pozitiile numai cu radio, fiecare la locul ei intre sateliti
			while numai_radio and hds_cheie_satelit(numai_radio[0][0]) < hds_cheie_satelit(poz):
				self.servicelist.addService(numai_radio.pop(0)[1])
				n += 1
			deschis = poz in self.hdsDeschise
			if poz == HDS_POZ_IPTV:
				# sub antet stau grupele furnizorului (sau canalele, cand lista n-are grupe); numarul e al canalelor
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
			# listele retelelor locului (cablul: reteaua operatorului), in ordinea numerelor operatorului, sub antet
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
		# DAB+ / DVB-T2 din satelit: dosarul buchetului (posturile nu sunt in lamedb, deci nu au satelit aici); referintele
		# se tin si cand dosarele stau in lista buchetelor (sagetile de pe bara intra in buchetul postului de acum)
		self.hdsIntrariFluxuri = self.hdsAdaugaBucheteFluxuri(adauga=cu_dosare)
		# FillFinished fara sort(): ordinea de mai sus ramane (finishFill = FillFinished + sortarea din nucleu)
		self.servicelist.l.FillFinished()
		# etichetele DVB-I ale canalelor puse mai sus (ServiceList.hdsEticheteDvbI)
		if hasattr(self.servicelist, "hdsEticheteDvbI"):
			self.servicelist.hdsEticheteDvbI()
		self.hdsSemnUmplere = self.hdsSemnaturaUmplerii()
		if cursor is not None and self.hdsInLista(cursor) and self.hdsPuneCursorul(cursor):
			pass
		elif prev is not None:
			# intoarcerea dintr-o grupa IPTV cu blocul inchis (VERDE): grupa nu e in lista, cursorul pe antet
			if hds_e_dosar_iptv(prev.getPath()) and HDS_POZ_IPTV not in self.hdsDeschise:
				prev = self.hdsAntetIptv() or prev
			elif hds_e_dosar_loc(prev.getPath()):
				poz_loc = self.hdsPozDosarLoc(prev.getPath())
				if poz_loc is not None and poz_loc not in self.hdsDeschise:
					prev = self.hdsAntetLoc(poz_loc) or prev
			# un dosar care nu mai sta aici (mutat in lista buchetelor): cursorul pe locul canalului
			if not self.hdsPuneCursorul(prev):
				self.hdsCursorPeCanal(canal)
		else:
			# si intoarcerea dintr-un dosar care nu mai sta aici (mutat in lista buchetelor): pe locul canalului
			self.hdsCursorPeCanal(canal)
		durata = (time.monotonic() - inceput) * 1000
		self.hdsTimpiSateliti = (durata, (time.thread_time() - cpu_inceput) * 1000, n)
		if durata >= 25:
			print("[ChannelSelection] lista pe sateliti: %d randuri, %d locuri deschise, %.1f ms cpu_fir=%.1f ms" % (n,
				len(self.hdsDeschise), durata, self.hdsTimpiSateliti[1]))

	def hdsFurnizoriNou(self):
		"""Setarea 'Furnizori și Nou la fiecare satelit' (config.usage.hds_lista_furnizori_nou, oprita din fabrica)."""
		setare = getattr(getattr(config, "usage", None), "hds_lista_furnizori_nou", None)
		return bool(setare is not None and setare.value)

	def hdsSemnaturaUmplerii(self):
		"""Ce schimba lista pe sateliti fara ca omul sa o atinga: lamedb, setarea randurilor 'Furnizori' / 'Nou' si
		fisierul retelelor (dosarele listelor retelelor, hdsDosareRetele)."""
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
		# si transponderul canalului de acum: randul "Transponder curent" de sus se reface dupa un zap pe alt transponder
		# si dupa schimbarea setarii care il ascunde (hdsTransponderulRandului, LST)
		tp = self.hdsTransponderulRandului(numaiDvb=not self.hdsDosareInSateliti())
		return (hds_semnatura_lamedb(), self.hdsFurnizoriNou(), generatie, self.hdsSemnIptv(), self.hdsSemnLocuri(), variante,
			tp.getPath() if tp is not None else None)

	# ---------------------------------------------------------------- locurile adaugate de extensii (Components/HdsLocuriLista.py)
	# La fel ca 'IPTV': un rand ca Astra sau Cablu, cu dosarele extensiei sub el. Nimic de aici nu stie ce extensie e.

	def hdsModLoc(self):
		return "radio" if self.mode == MODE_RADIO else "tv"

	def hdsLocuri(self):
		"""Locurile acestei liste (TV sau radio), cu pozitia lor. O extensie dezinstalata isi pierde aici randul si buchetele."""
		try:
			from Components import HdsLocuriLista as L
			L.pregateste(getattr(self, "hdsLocuriActualizate", None))
			return [(HDS_POZ_LOC + i, d) for i, d in enumerate(L.locuri(self.hdsModLoc())[:HDS_LOCURI_MAX])]
		except Exception as e:
			print("[ChannelSelection] locurile extensiilor: %s" % e)
			return [ ]

	def hdsLocuriActualizate(self):
		"""Fotografia registrului a sosit; aceeasi radacina si acelasi cursor raman in fata."""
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
		# o problema a unei extensii nu strica lista: se reface la fiecare deschidere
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
		"""Randurile de sub antet, in ordinea extensiei: dosare, marcaje sau canale."""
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
		"""Pozitia locului unui canal, dupa adresa lui; None pentru orice alt canal."""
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
		"""Dosarul de sub antet care are canalul (si un nivel mai jos); antetul, cand nu e in niciunul."""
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
		"""Extensia a schimbat grupa `ref` (s-a umplut sau a dat eroare): daca lista e inca pe ea, se arata din nou."""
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

	# ---------------------------------------------------------------- 'IPTV' in lista pe sateliti (Components/HdsIptvSurse.py)
	# Un rand ca Astra sau Cablu, cu grupele furnizorului sub el. Canalele stau numai in buchetele lor, deci nu intra in 'Toate' si
	# nici in buchetele omului decat daca le pune el. In lista radio randul lipseste.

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
			# si canalele din buchetele de internet ale omului, aratate sub antet (I.bucheteOm)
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
		"""Randurile de sub antet, in ordinea furnizorului: grupele, cu numarul lor de canale, marcajele surselor (cand sunt mai
		multe) sau canalele unei liste fara grupe; apoi buchetele de internet ale omului (facute pe PC, Bouquet Maker), ca grupe cu
		numele buchetului (Gpiupiu, forum 801 #2537; I.bucheteOm)."""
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
		"""Dosarele buchetelor de internet ale omului de sub antetul 'IPTV' (fara numar; il pune hdsRanduriIptv)."""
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
		"""Grupa din care face parte un canal IPTV; antetul, cand nu e in nicio grupa (lista fara grupe, sursa stearsa)."""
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
		"""Dosarul in care intra lista, ca sa ramana pe canal: buchetele DAB+ / DVB-T2 din satelit si dosarele 'IPTV'."""
		return intrare is not None and (hds_e_dosar_iptv(intrare.getPath()) or hds_e_dosar_loc(intrare.getPath()) or
			any(intrare == f for f in self.hdsIntrariFluxuri.values()))

	def hdsDeschideIptv(self):
		"""OK pe 'IPTV' fara nicio sursa: ecranul unde omul isi adauga lista sau contul."""
		from Screens.IptvSetup import IptvSetup
		self.session.openWithCallback(self.hdsDupaIptv, IptvSetup)

	def hdsDupaIptv(self, *rezultat):
		if self.hdsPeRadacinaSateliti():
			self.hdsDeschise.add(HDS_POZ_IPTV)
			self.hdsRefaSateliti(cursor=self.hdsAntetIptv())

	def hdsNumeLoc(self, service):
		"""Numele locului unui dosar din „Sateliți”: satelitul din lista tunerelor, „Cablu”, „Terestru”, sau pozitia."""
		unsigned_orbpos = service.getUnsignedData(4) >> 16
		orbpos = service.getData(4) >> 16
		if orbpos < 0:
			orbpos += 3600
		try:
			nume = str(nimmanager.getSatDescription(orbpos))
		except:
			nume = None
		if nume is not None:
			# numele cu pozitia in fata, scrisa ca in restul imaginii (Components/HdsGrade.numeSatelit): '19.2E Astra
			# 1N/1P' din satellites.xml devine '19,2°E Astra 1N/1P'; pozitia din nume, cand numele o are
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
			# pozitia in limba meniului, ca in restul imaginii (Components/HdsGrade.py)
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
		"""Numele unei pozitii de satelit, ca pe antete; numai pozitia cand satelitul nu e in lista tunerelor."""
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
		"""Lista TV pe sateliti: randurile pozitiilor numai cu radio -> [(pozitia, randul)]. Numerele vin din aceeasi citire
		tinuta minte ca numerele antetelor, deci deschiderea listei nu mai cere nimic nucleului cand lamedb nu s-a schimbat.
		OK pe rand duce la lista radio (hdsOkPeSateliti). Numai in lista TV care stie sa duca acolo."""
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
		"""ref e randul unei pozitii numai cu radio din lista TV pe sateliti."""
		if ref is None or not self.hdsRanduriRadio or not ref.valid() or not (ref.flags & eServiceReference.isMarker):
			return False
		return self.hdsPeRadacinaSateliti() and any(ref == rand for rand in self.hdsRanduriRadio)

	def hdsNumerePeLocuri(self, tipuri=None):
		"""{loc: cate canale} pentru antetele inchise, din lista 'Toate' a modului (sau a tipurilor date; o singura cerere la
		nucleu, apoi numai textele referintelor); tinute minte pana se schimba lamedb (data si marimea fisierului)."""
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
				# fara serviciile fara nume, ca lista deschisa (hdsCanaleLoc): numarul nu se schimba la deschidere
				texte = [s for s, nume in (lista.getContent("SN", False) or [ ]) if nume != "(...)"]
		except Exception as e:
			print("[ChannelSelection] numerele locurilor: %s" % e)
		numere = hds_numara_pe_pozitii(texte)
		# variantele aceluiasi canal se arata o singura data (Components/HdsVarianteCanal.py): antetul inchis spune cate
		# randuri are locul deschis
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
		"""Canalele locului, pastrate pana se schimba sursele; variantele raman actualizate."""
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
		"""Locul unui canal DVB din lamedb (namespace >> 16), sau None (dosar, marcaj, flux, post DAB+ / DVB-T2)."""
		if canal is None or not canal.valid() or canal.type != 1 or canal.getPath():
			return None
		if canal.flags & (eServiceReference.isDirectory | eServiceReference.isMarker):
			return None
		return canal.getUnsignedData(4) >> 16

	def hdsDeschiseCanonic(self, canal=None):
		"""Starea de la deschiderea listei: deschis numai locul canalului (implicit cel de acum; niciunul pentru un
		canal fara loc)."""
		canal = canal if canal is not None else self.hdsCanalulCurent()
		poz = self.hdsPozLocCanal(canal)
		if poz is None:
			poz = HDS_POZ_IPTV if self.hdsECanalIptv(canal) else self.hdsPozCanal(canal)
		if poz is not None and any(p == poz for p, intrare in self.hdsIntrariSateliti):
			return set([poz])
		return set()

	def hdsPuneCursorul(self, ref):
		"""Cursorul pe ref, daca e in lista. setCurrent pe o referinta lipsa muta cursorul la capatul listei, deci se
		verifica. -> True daca cursorul e pe ref."""
		if ref is None or not ref.valid():
			return False
		self.servicelist.setCurrent(ref)
		return self.getCurrentSelection() == self.hdsRandulLui(ref)

	def hdsRandulLui(self, ref):
		"""Randul care tine locul canalului in lista de acum (varianta aratata in locul uneia ascunse); altfel ref."""
		aratat = getattr(self.servicelist, "hdsAratat", None)
		return aratat(ref) if aratat is not None else ref

	def hdsInLista(self, ref):
		"""ref poate fi in lista pe sateliti de acum: un rand fix (primul rand, un antet, un dosar) sau un canal al unui
		loc deschis (fara asta setCurrent ar muta cursorul la capatul listei)."""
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
		"""Cursorul pe canal, daca locul lui e deschis; altfel pe randul locului lui (antetul, dosarul DAB+ / DVB-T2),
		altfel pe primul rand."""
		poz = self.hdsPozCanal(canal)
		if poz is not None and poz in self.hdsDeschise and self.hdsPuneCursorul(canal):
			return
		intrare = self.hdsIntrareSatelit(canal)
		if self.hdsECanalIptv(canal):
			# canalul sta sub antet numai intr-o lista fara grupe; cu 'IPTV' inchis, cursorul pe antet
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
		"""Lista pe sateliti refacuta pe loc (dupa OK pe un antet sau pe primul rand), cu locurile deschise de acum."""
		ref = eServiceReference(self.hdsSatelitiRefStr())
		self.servicelist.setRoot(ref, True)
		self.hdsUmpleSateliti(ref, canonic=False, cursor=cursor)
		self.hdsReimprospateazaAles()

	def hdsReimprospateazaAles(self):
		"""Panoul din dreapta dupa refacerea listei: antetul ales are alt nume (semnul starii, numarul), dar aceeasi
		referinta, iar sursele ServiceEvent nu anunta o referinta egala cu cea de dinainte; cu cursorul pe acelasi rand
		lista nici nu anunta o selectie noua."""
		for nume in ("ServiceEvent", "Service", "Event"):
			sursa = self.get(nume)
			if sursa is not None and hasattr(sursa, "newService"):
				sursa.newService(None)
		actualizeaza = getattr(self, "updateEventInfo", None)
		if actualizeaza is not None and getattr(self, "execing", False):
			actualizeaza()

	def hdsEsteRandulToate(self, ref):
		"""ref e primul rand al listei pe sateliti („Deschide toate canalele pe toți sateliții”)."""
		if ref is None or self.hdsRandToate is None or not ref.valid() or not (ref.flags & eServiceReference.isMarker):
			return False
		return ref == self.hdsRandToate and self.hdsPeRadacinaSateliti()

	def hdsLocAntet(self, ref):
		"""Locul al carui antet e ref, in lista pe sateliti; altfel None."""
		if ref is None or not ref.valid() or not (ref.flags & eServiceReference.isDirectory):
			return None
		if not self.hdsPeRadacinaSateliti():
			return None
		for poz, intrare in self.hdsIntrariSateliti:
			if intrare == ref:
				return poz
		return None

	def hdsOkPeSateliti(self):
		"""OK in lista pe sateliti: pe un antet deschide sau inchide locul, pe primul rand le deschide pe toate (sau le
		inchide pe celelalte); cursorul ramane pe randul apasat. -> True daca OK a facut asta (nu porneste nimic)."""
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
		if hdsSatelitDirect() and hdsDosarCanaleSatelit(cur):
			if not self.pathChangeDisabled:
				self.enterPath(cur)
			return True
		if poz == HDS_POZ_IPTV and not self.hdsIptvAreSurse():
			self.hdsDeschideIptv()
			return True
		if poz in self.hdsDeschise:
			self.hdsDeschise.discard(poz)
		else:
			self.hdsDeschise.add(poz)
		self.hdsRefaSateliti(cursor=cur)
		return True

	def hdsArataCanalul(self, canal):
		"""Lista pe sateliti: locul canalului deschis (daca era inchis) si cursorul pe canal. -> True daca a ajuns."""
		poz = self.hdsPozCanal(canal)
		if poz is None or not self.hdsPeRadacinaSateliti() or not any(p == poz for p, i in self.hdsIntrariSateliti):
			return False
		if poz not in self.hdsDeschise:
			self.hdsDeschise.add(poz)
			self.hdsRefaSateliti(cursor=canal)
			return self.getCurrentSelection() == self.hdsRandulLui(canal)
		if self.hdsPuneCursorul(canal):
			return True
		# canalul lipseste din locul deschis (de pilda adaugat dupa umplere): cursorul pe antetul locului
		intrare = self.hdsIntrareSatelit(canal)
		if intrare is not None:
			self.setCurrentSelection(intrare)
		return False

	def hdsNormalizeaza(self):
		"""Prima folosire dupa inchiderea listei (deschiderea ei, sagetile si P+/P- de pe bara): pe lista pe sateliti
		ramane deschis numai locul canalului de acum, cu cursorul pe canal (lista se reface numai daca altceva era
		deschis sau s-a schimbat lamedb). Intoarcerea dintr-un ecran deschis peste lista nu schimba nimic."""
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
		"""Lista inchisa pe sateliti (sagetile si P+/P- de pe bara): canalul urmator / anterior in locul de sub cursor,
		cu trecere de la ultimul la primul. -> True daca s-a mutat."""
		i = self.hdsIndexCurent()
		for poz, antet, prim, ultim in self.hdsBlocuri:
			j = hds_pas_in_bloc(i, prim, ultim, directie)
			if j is not None:
				self.hdsMutaLaRand(j)
				return True
		return False

	def hdsSariLaAntet(self, directie):
		"""CH+ / CH- in lista pe sateliti: cursorul pe antetul locului urmator / anterior."""
		a = hds_antet_vecin([antet for poz, antet, prim, ultim in self.hdsBlocuri], self.hdsIndexCurent(), directie)
		if a is not None:
			self.hdsMutaLaRand(a)

	def close(self, *retval):
		# lista s-a inchis: la urmatoarea folosire e deschis iar numai locul canalului de acum (hdsNormalizeaza)
		self.hdsProaspata = True
		# OKP6: previzualizarea tine pana la inchiderea listei, nu se pierde la intoarcerea dintr-un ecran deschis peste
		# ea (codul parental, meniul, EPG-ul, cautarea); hdsTastaExit si channelSelected o folosesc inainte de close
		self.hdsPrevOriginal = None
		Screen.close(self, *retval)

	def hdsCanalulCurent(self):
		"""Canalul dupa care se alege satelitul in „Sateliți": cel pornit acum, altfel ultimul tinut minte."""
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
		"""Randul „<satelit> - Canale" al locului canalului (cablul si terestrul au cate unul) din ultima umplere a
		listei „Sateliți"; None pentru un canal fara loc in ea (de ex. un flux de internet)."""
		if canal is None or not canal.valid():
			return None
		if HdsCapLista is not None:
			# un post DAB+ / DVB-T2 din satelit: dosarul buchetului lui din „Sateliți” (hdsAdaugaBucheteFluxuri)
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
		return (len(cale) == 2 and cale[0] == eServiceReference(self.hdsSatelitiRefStr())
			and hdsDosarCanaleSatelit(cale[1]) and hdsSatelitDirect())

	def hdsAreCanale(self, ref):
		try:
			return hds_lista_are_canale(eServiceCenter.getInstance(), ref)
		except Exception as e:
			print("[ChannelSelection] nu am putut citi lista %s: %s" % (ref is not None and ref.toString(), e))
			return False

	def hdsAreCanaleText(self, refstr):
		return self.hdsAreCanale(eServiceReference(refstr))

	def hdsDeschideSateliti(self, canal=None):
		"""Lista „Sateliți” (lista pe grupe) cu locul canalului deschis (implicit al celui de acum) si cursorul pe el.
		Locul tinut minte nu se schimba: ramane cel vechi pana alege omul un canal (zap -> saveRoot)."""
		ref = eServiceReference(self.hdsSatelitiRefStr())
		self.clearPath()
		self.enterPath(ref, True)
		self.hdsUmpleSateliti(ref, canal=canal)

	def hdsRefaLocul(self, locul):
		"""restoreRoot (TV si radio): locul tinut minte, daca lista de la capatul lui are canale; altfel „Sateliți"."""
		self.clearPath()
		cale = hds_cale_de_pornire(locul, self.hdsAreCanaleText)
		# un dosar din "Sateliți" mutat in lista buchetelor (lista unei retele, DVB-T2 / DAB+, transponderul): se
		# redeschide sub lista buchetelor, ca EXIT din el sa duca acolo
		mutata = self.hdsCaleMutata(cale)
		if mutata is not None:
			cale = mutata
		sateliti = eServiceReference(self.hdsSatelitiRefStr())
		# un loc din „Sateliți” tinut minte de lista dinainte („Sateliți;<satelit> - Canale;”, si furnizorii
		# sau canalele noi ale satelitului) deschide lista pe grupe, cu locul canalului deschis; dosarele DAB+ / DVB-T2
		# din satelit si "Transponder curent" raman drumuri pe doua niveluri
		direct = self.hdsPeSatelitDirect([eServiceReference(c) for c in cale]) if cale else False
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
		"""Numai deschiderea cu sageti: serviciul cerut, apoi cel redat; fara zap.
		Buchetul curent are prioritate, apoi buchetele modului curent. O alternativa
		se selecteaza prin grupa ei. Daca nu mai exista un rand vizibil, raman locul
		si cursorul de dinainte, fara salt la primul rand si fara o mutare suplimentara.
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

		# setCurrent pe o referinta absenta schimba cursorul; nu o folosim ca test
		# de apartenenta. Lista pe sateliti isi deschide doar locul canalului.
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
		# Refacem numai contextul schimbat de o incercare nereusita, nu istoricul
		# sau ultimul canal salvat. Navigarea ulterioara ramane a listei.
		if self.servicePath != cale:
			self.clearPath()
			for loc in cale:
				self.enterPath(loc)
		if vechi is not None and vechi.valid():
			self.setCurrentSelection(vechi)
		return False

	def hdsSelecteazaCanalul(self, ref):
		"""Cursorul pe canal. Pe lista pe sateliti locul canalului se deschide (daca era inchis); un canal fara loc in
		ea (un flux, un post DAB+ / DVB-T2) lasa cursorul pe randul pus la umplere: setCurrent pe o referinta care nu e
		in lista pune cursorul pe primul rand (Components/ServiceList.py)."""
		if ref is None or not ref.valid():
			return
		if self.hdsPeRadacinaSateliti():
			self.hdsArataCanalul(ref)
			return
		self.setCurrentSelection(ref)

	# ---- variantele aceluiasi canal pe acelasi satelit (Components/HdsVarianteCanal.py): MENU, "Alte variante (N)"
	def hdsListaCuVariante(self):
		"""Lista de acum arata o singura varianta a fiecarui canal: o lista din lamedb sau lista pe sateliti."""
		if getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return False
		if self.hdsPeRadacinaSateliti():
			return True
		este = getattr(self.servicelist, "hdsListaDinLamedb", None)
		return este is not None and este(self.getRoot())

	def hdsVarianteleRandului(self, ref):
		"""Variantele ascunse in lista de acum in spatele randului (Components/ServiceList.hdsAscunse), in ordine; [] in
		buchete, pe dosare si in mutare / editare."""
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
		"""Varianta aleasa: de acum ea se arata in liste (tinuta minte), rezerva nu o inlocuieste pana la urmatorul zap,
		lista se pune pe ea si canalul porneste ca la OK."""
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
		self.hdsAlesDeOm = time.time()  # lista aleasa de om (FAV, culori): se arata si goala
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
				# lista pe sateliti: antetul locului urmator / anterior
				self.hdsSariLaAntet(direction)
				return
			if len(self.servicePath) > 1:
				#when enter satellite root list we must do some magic stuff..
				ref = eServiceReference('%s FROM SATELLITES ORDER BY satellitePosition'%(self.service_types))
				if self.isBasePathEqual(ref):
					# dintr-un dosar al listei pe sateliti (DAB+, DVB-T2, transponderul curent): inapoi in lista, pe
					# dosar; randul vecin poate fi un antet sau un canal, in care nu se intra
					self.hdsArataSateliti()
					return
				else:
					plecat = self.pathUp()
				if direction < 0:
					self.moveUp()
				else:
					self.moveDown()
				ref = self.getCurrentSelection()
				# in lista buchetelor grupele si transponderul nu sunt buchete: CH+ / CH- trec peste ele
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
		"""ref e o grupa sau transponderul din lista buchetelor (CH+ / CH- nu intra in ele)."""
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
		self.hdsAlesDeOm = time.time()  # lista aleasa de om (FAV, culori): se arata si goala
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
		# lista retelei: numerele fisierului de acum, nu cele de la umplere (o scanare sau un fisier pus intre timp)
		self.hdsReteaLaZi()
		if getattr(self, "hdsNumereRetea", None):
			# lista unei retele: cifrele duc cursorul la numarul operatorului (2, apoi 3 = 23), nu la o litera
			self.hdsCifraRetea(number)
			return
		if self.hdsCifreLaNumar():
			# 0.7.8 (NUM1, tamiciav7, LinuxSat 232449 #501006): setarea "Cifrele duc la numarul canalului" pornita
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
		# pana la prima deschidere a listei, lista n-are radacina; pluginurile (AJPanel, VFDControl) cer toString() pe ea
		radacina = self.servicelist.getRoot()
		if radacina is None:
			radacina = getattr(self, "bouquet_root", None)
		return radacina

	def getCurrentSelection(self):
		return self.servicelist.getCurrent()

	def setCurrentSelection(self, service):
		self.servicelist.setCurrent(service)

	def hdsNumeBuchetAfisat(self, nume, ref=None):
		"""Numele aratat al unui buchet in alegerea buchetului: Favorite cu numele implicit din fisier ("Favourites
		(TV)") tradus, ca in titlu si in lista buchetelor; un nume ales de om ramane."""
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
		"""Pregatire anulabila; apelantul pastreaza functia returnata pentru anulare."""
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

	HDS_CIFRE_MS = 1500     # cat se asteapta cifra urmatoare a unui numar de operator in lista retelei

	def hdsCifraRetea(self, cifra):
		"""O cifra in lista retelei: numarul tastat pana acum (cel mult 4 cifre, cat au posturile de radio) duce cursorul la
		canalul cu acel numar al operatorului; o cifra care nu continua un numar existent incepe unul nou. Dupa
		HDS_CIFRE_MS fara cifra, numarul se uita."""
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
		# HBV1312A: temporizatorul vine inaintea tastelor din coada (lib/base/ebase.cpp); dupa o blocare a interfetei
		# (temporizatorul intarziat), cifrele din coada se citesc intai, ca in fereastra NumberZap de pe bara
		pornit = getattr(self, "hdsCifrePornit", None)
		gratii = getattr(self, "hdsCifreGratii", 0)
		if pornit is not None and gratii < 5:
			ceas = getattr(self, "hdsCeasCifre", None)
			intarziere = (time.monotonic() - pornit[0]) * 1000 - pornit[1]
			# prima data o trecere scurta oricum (tastele deja sosite), apoi numai daca temporizatorul a venit tarziu
			if ceas is not None and (gratii == 0 or intarziere > 150):
				self.hdsCifreGratii = gratii + 1
				self.hdsCifrePornit = (time.monotonic(), 200)
				ceas.start(200, True)
				return
		self.hdsCifreText = ""

	def hdsCifreLaNumar(self):
		"""0.7.8 (NUM1, tamiciav7, LinuxSat 232449 #501006, Octagon SF8008 0.7.7): config.usage.hds_lista_cifre_numar
		(Components/HdsListaSetari, Setari lista de canale si web /settings?id=hds_lista_canale). Da: cifrele din lista duc
		cursorul la canalul cu acel numar (aceeasi numerotare ca in lista si ca pe bara). Nu (din fabrica, ca pana acum):
		cifrele sar la prima litera a tastei (NumericalTextInput). La mutarea unui canal cifrele raman ca pana acum."""
		s = getattr(config.usage, "hds_lista_cifre_numar", None)
		if s is None or s.value is not True:
			return False
		return not getattr(self, "movemode", False)

	def hdsCifraCanal(self, cifra):
		"""O cifra in lista cu setarea pornita: numarul tastat pana acum (cel mult 4 cifre, ca fereastra NumberZap de pe
		bara) duce cursorul la canalul cu acel numar, in buchetul lui (lista intra in buchet, ca zapToNumber, dar fara
		zap: OK porneste canalul). O cifra care nu continua un numar existent incepe unul nou; un numar fara canal nu muta
		cursorul. Dupa HDS_CIFRE_MS fara cifra, numarul se uita."""
		text = (getattr(self, "hdsCifreText", "") + str(cifra))[-4:]
		ref, buchet = self.hdsCautaNumarCanal(int(text))
		# un numar fara canal (lipsa sau semn numerotat Fast Scan) ramane inceput de numar cat timp exista un canal cu numar
		# mai lung (12 semn, 123 canal: 1, 2, 3 = 123); altfel cifra incepe un numar nou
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
		"""Canalul cu numarul `numar` si buchetul lui, fara semne. Intai in buchetul aratat, cu numerele din stanga randurilor
		(getBouquetNumOffset: dosarele extensiilor si grupele incep de la 1), apoi in toata numerotarea, ca pe bara
		(hdsCanalLaNumar). -> (ref sau None, buchet sau None)."""
		if numar <= 0:
			return None, None
		try:
			root = self.getRoot()
			if root is not None and getattr(self.servicelist, "mode", None) == ServiceList.MODE_FAVOURITES:
				k = numar - self.getBouquetNumOffset(root)
				if k > 0:
					ref, rest = hds_canal_in_buchet(eServiceCenter.getInstance(), root, k)
					if not rest:
						# numarul e al unui rand din buchetul aratat: canalul, sau (None, 0) un semn numerotat Fast Scan, care
						# tine numarul fara sa porneasca ceva; lista ramane aici (nu trece la alt buchet cu acelasi numar)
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
		"""True cand `text` (cifrele tastate) poate inca deveni numarul unui canal cu o cifra in plus: sub 4 cifre si cel putin
		int(text) * 10 canale numerotate, in buchetul aratat (cu numerele din stanga lui) sau in toata numerotarea. Buchetele
		se numara numai pana la prag (hds_numara_urmatorul, cu numaratoarea tinuta minte), nu toate la fiecare cifra."""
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
		"""Cursorul pe `ref`; daca lista arata alt loc decat buchetul lui, lista intra intai in buchet (ca zapToNumber)."""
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
			# lista retelei: 0 dupa alta cifra face parte din numar (10, 20, 1001)
			self.hdsCifraRetea(0)
			return
		if getattr(self, "hdsCifreText", "") and self.hdsCifreLaNumar():
			# setarea "Cifrele duc la numarul canalului": 0 dupa alta cifra face parte din numar (10, 20, 100)
			self.hdsCifraCanal(0)
			return
		if len(self.servicePath) > 1:
			self.keyGoUp()
		else:
			self.keyNumberGlobal(num)

	# HDSatelit: EXIT merge ca BACK (hdsTastaExit, legata in lista TV, lista radio si alegerea simpla): intr-un dosar
	# (buchet, satelit, furnizor, lista retelei, transponder) lista urca un nivel, cu cursorul pe dosarul din care a
	# iesit (keyGoUp, ca tasta 0); in lista de sus EXIT inchide lista, ca inainte. In grupele IPTV urcarea o face
	# hdsUrcaDinIptv. In mutare si in editare EXIT termina numai mutarea/editarea (ChannelSelectionEditActionMap).
	def hdsInapoi(self):
		"""EXIT intr-un dosar: lista urca un nivel. -> False in lista de sus, in mutare si in editare."""
		if self.pathChangeDisabled or getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return False
		if len(self.servicePath) <= 1:
			return False
		self.keyGoUp()
		return True

	def hdsTastaExit(self):
		"""EXIT si Inapoi urca un nivel; numai lista de sus se inchide."""
		direct = getattr(self, "hdsPeSatelitDirect", None)
		if direct is not None and direct() and self.hdsInapoi():
			return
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

	# HDSatelit: cautarea de canale (tasta TEXT sau MENU > Cautare canale)
	# Cautarea tine minte textul, filtrele si cursorul (memoria din Screens/HdsCautareCanale.py, una pentru lista TV si
	# una pentru lista radio). Dupa un canal pornit din rezultate, deschiderea urmatoare a listei redeschide cautarea
	# (hdsRedeschideCautarea), cu cursorul pe canal; EXIT din ea duce in lista obisnuita, cu filtrele pastrate pentru TEXT.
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
		# in lista radio bara mica a radioului (RadioInfoBar, self.info) ar ramane desenata peste partea de jos a
		# cautarii: se ascunde cat e deschisa cautarea si revine la intoarcere, ca la RassInteractive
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
		# cautarea redeschisa de hdsRedeschideCautarea s-a deschis inainte ca lista sa se arate, iar Session.popCurrent
		# reda la intoarcere starea de atunci (ascunsa): dupa EXIT din cautare lista se arata aici. O lista care tocmai
		# s-a inchis (canalul ales) nu mai e in executie.
		if getattr(self, "execing", False) and not getattr(self, "shown", True):
			self.show()

	def hdsRefPornita(self):
		"""Referinta (text) a canalului pornit acum, sau None."""
		try:
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			return ref.toString() if ref is not None and ref.valid() else None
		except Exception:
			return None

	def hdsTineMinteZapul(self, canal):
		"""Canalul ales in rezultatele cautarii porneste si lista se inchide: la deschiderea ei urmatoare cautarea se
		redeschide (Screens/HdsCautareCanale.dupa_zap). Nu in alegerea simpla a canalului (timer: nu porneste nimic),
		nu in mutare sau in editarea buchetelor (hdsLaCanal nu face nimic atunci) si nu pentru un canal TV ales in
		cautarea listei radio (omul trece la televizor, lista radio nu mai e locul lui)."""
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
		"""La deschiderea listei (onExecBegin), dupa un canal pornit din rezultatele cautarii: cautarea se redeschide
		peste lista, cu aceleasi filtre si cursorul pe canal; lista nu se mai arata intre timp (Session.execBegin nu o
		arata cand execBegin al ei a deschis alt ecran). de_redeschis sterge semnul la prima intrebare, deci intoarcerea
		in lista dupa EXIT din cautare nu o mai redeschide. Nu cand omul a cerut chiar atunci o grupa a listei (FAV,
		tastele colorate de pe bara), in mutare sau in editarea buchetelor.
		Ruleaza din onExecBegin (Session.execBegin): o exceptie de aici ar iesi din execBegin si ar opri interfata, deci
		orice eroare se scrie in jurnal, memoria cautarii se uita (nu se mai incearca la deschiderea urmatoare) si lista
		ramane deschisa ca de obicei."""
		try:
			from Screens.HdsCautareCanale import de_redeschis
		except Exception as e:
			# nu numai ImportError: orice eroare la incarcarea modulului ar iesi tot din execBegin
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
		"""Pune lista pe canalul gasit: in lista curenta daca e acolo (de ex. in favorite), altfel in buchetul
		fluxului (T2 / DAB+ / internet) sau in satelitul lui din „Sateliți" („Toate" doar pentru un canal fara loc
		acolo), ca sus/jos din InfoBar sa mearga de acolo mai departe.
		Un canal pe care nicio lista nu-l arata (de ex. un tip de serviciu lipsa din service_types) lasa lista
		neatinsa. -> True daca lista a ajuns pe canal."""
		# setCurrent muta cursorul la sfarsitul listei cand nu gaseste referinta: cursorul vechi se pune la loc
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
			# „mai multe buchete” oprit: buchetul DAB+ / DVB-T2 din satelit sta ca dosar in „Sateliți”
			self.hdsDeschideSateliti()
			intrare = self.hdsIntrareSatelit(ref)
			if intrare is None:
				return False
			self.enterPath(intrare)
		elif not canal.buchet and ("(type == %d)" % canal.stype) in self.service_types:
			# HDSatelit: in lista „Sateliți”, cu locul canalului deschis (satelit, cablu sau
			# terestru), nu in „Toate”: lista se tine minte la zap, iar sageata jos o redeschide acolo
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
		"""Buchetul DAB+ / DVB-T2 din satelit `fisier` are dosar in „Sateliți” (exista si e in bouquets.*)."""
		try:
			from Components import HdsIndexCanale as X
			lista = "radio" if fisier.endswith(".radio") else "tv"
			return any(f == fisier for _fel, f in X.buchete_fluxuri(lista))
		except Exception:
			return False

	# ---------------------------------------------------------------- capul listei (Components/HdsCapLista.py)
	# Fila „TV | Radio”, randul grupelor listei (Toate, Sateliți, Furnizori, Favorite, Meniu) si randul „Caută canal…”
	# deasupra listei, plus OK tinut apasat = cautarea. Il pornesc numai ChannelSelection, ChannelSelectionRadio si
	# SimpleChannelSelection (hdsPornesteCapul, cu aceeasi garda `type(self) is ...` ca skinName), nu si clasele
	# pluginurilor facute din ele sau din ChannelSelectionBase: harta tastelor de aici ia OK inaintea hartilor lor.
	# Capul se vede numai in ecranele skinului imaginii (HdsListaCanale*, cerute primele prin skinName); cu un skin
	# fara ele nu il deseneaza nimic (hdsCapInSkin): sagetile raman ale listei, OK tinut apasat deschide tot cautarea.
	# Capul e facut din surse de text (StaticText), nu din etichete: o componenta GUI lipsa din skin primeste totusi o
	# instanta si scrie in jurnal „skin is missing element” (Components/GUISkin.py), iar o a doua lista (eListbox) si-ar
	# lega singura sagetile (ListboxActions, lib/gui/elistbox.cpp) si prima creata le-ar lua si pe ale listei de canale.
	# Sursele au text numai cand elementul lor se vede (ConditionalShowHide in skin): hdsCapFond = fundalurile capului
	# (goale in mutare si in editarea buchetelor, cand capul nu se foloseste), hdsCapFocus* = randul cu focus,
	# hdsCap<Tv|Radio>Ales = pastila listei de acum, hdsCap<Tv|Radio> = pastila celeilalte, hdsCapG<i> = pastila unei
	# grupe, hdsCapG<i>Ales = pastila grupei listei de acum (cu „‹ ” in fata cand lista e intr-un dosar al ei: OK
	# urca), hdsCapG<i>Cursor = linia de sub pastila pe care e cursorul randului grupelor.

	# cate trei surse pentru fiecare din cele HDS_CAP_GRUPE pastile ale randului grupelor (hdsCapG<i>, ...Ales, ...Cursor);
	# fundalul ultimei (Meniu) are sursa lui, hdsCapG4Fond: alegerea simpla a canalului nu are meniul listei
	CAP_SURSE = ("hdsCapFond", "hdsCapFocusFila", "hdsCapFocusGrupe", "hdsCapFocusCauta", "hdsCapTv", "hdsCapTvAles",
		"hdsCapRadio", "hdsCapRadioAles", "hdsCapCauta", "hdsCapIndiciu",
		"hdsCapG0", "hdsCapG0Ales", "hdsCapG0Cursor", "hdsCapG1", "hdsCapG1Ales", "hdsCapG1Cursor",
		"hdsCapG2", "hdsCapG2Ales", "hdsCapG2Cursor", "hdsCapG3", "hdsCapG3Ales", "hdsCapG3Cursor",
		"hdsCapG4", "hdsCapG4Ales", "hdsCapG4Cursor", "hdsCapG4Fond")

	def hdsPornesteCapul(self):
		if HdsCapLista is None:
			return
		self.hdsCap = HdsCapLista.Cap()
		# randurile in plus ale listei buchetelor (hdsRanduriBuchete), cerute de lista la fiecare umplere
		self.servicelist.hdsEcran = weakref.ref(self)
		# alegerea simpla a canalului (SimpleChannelSelection) nu are meniul listei: fara ultima pastila
		self.hdsCap.grupe = HDS_CAP_GRUPE if hasattr(self, "doContext") else HDS_CAP_GRUPE - 1
		self.hdsCapDesenat = None
		for nume in self.CAP_SURSE:
			self[nume] = StaticText("")
		self["hdsCapCauta"].setText(_("Caută canal…"))
		self["hdsCapIndiciu"].setText(self.hdsIndiciuCautare())
		self["hdsFelAles"] = StaticText("")
		self["hdsAcumEticheta"] = StaticText("")
		self["hdsAcumNume"] = StaticText("")
		# buchetele DAB+ / DVB-T2 din satelit: textul peste lista cand buchetul e gol si textul dosarului lor in panoul
		# din dreapta (in locul emisiunii, pe care un dosar nu o are)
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
		"""„Lista mare” aleasa: ecranul HdsListaCanaleMare... al temei inaintea celui obisnuit (Components/HdsAspectLista)."""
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

	def hdsCapInSkin(self):
		"""Skinul ecranului deseneaza capul (are un element legat de sursa randului de cautare)."""
		sursa = self["hdsCapCauta"]
		return any(getattr(r, "source", None) is sursa for r in self.renderer)

	def hdsCapActiv(self):
		"""Sagetile si OK ajung la cap: capul se vede, iar lista nu e in mutare sau in editarea buchetelor."""
		return self.hdsCapVazut and self.hdsPoateCauta()

	def hdsPoateCauta(self):
		return not getattr(self, "movemode", False) and getattr(self, "bouquet_mark_edit", OFF) == OFF

	def hdsCapEtichete(self):
		"""Textele pastilelor randului grupelor, ca tastele colorate (aceleasi traduceri), apoi meniul listei."""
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
		"""Grupa in care e lista acum (indicele din HdsCapLista.GRUPE_LISTEI, dupa radacina drumului), sau None."""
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
		"""Randul cu focus (bara colorata), fila listei de acum, pastilele grupelor si selectia listei (stinsa cat
		focusul e in cap). In mutare si in editarea buchetelor capul nu se foloseste: toate sursele goale."""
		self["key_text"].setText("TEXT  " + _("Căutare") if
			sens_tasta("channel_list", "text", config=config) == "search_channels" else "")
		if not self.hdsCapVazut:
			return
		vazut = self.hdsPoateCauta()
		focus = self.hdsCap.focus if vazut else HdsCapLista.LISTA
		radio = self.mode == MODE_RADIO
		curenta = self.hdsGrupaCurenta()
		inDosar = len(self.servicePath) > 1
		# in lista unei retele indiciul spune ce fac cifrele (numarul operatorului), nu cum se cauta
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
		"""Lista se deschide cu cursorul in ea, sau pe fila cand s-a ajuns aici din fila celeilalte liste."""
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
		"""Face ce a hotarat capul. -> 0 cand tasta ramane a listei (harta de prioritate -1 o lasa mai departe)."""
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
		"""OK pe o pastila a randului grupelor: grupa aleasa (ca tasta colorata), meniul listei (ca MENU), sau, pe grupa
		in care e deja lista si dintr-un dosar al ei (un satelit, un furnizor, un buchet), urcarea inapoi in grupa (ca
		tasta 0). Dupa alegere cursorul e in lista."""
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
		"""HDSatelit (cererea de la 16:35): STANGA / DREAPTA in lista (focusul in ea) dau pagina sus / jos; de pe
		primul rand STANGA trece la ultimul, iar de pe ultimul DREAPTA trece la primul, ca SUS / JOS. Pe prima / ultima
		pagina tasta duce intai pe primul / ultimul rand (0.7.7, BQT, hds_trece_peste_capat). Numai la apasare: tasta
		tinuta apasat („repetat”) ramane a listei, care se opreste la capat, deci trecerea se face o data pe apasare.
		-> True daca pagina s-a mutat aici (lista nu mai primeste tasta)."""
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
				# un enigma2 fara getTopIndex: numai de pe primul / ultimul rand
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
		"""STANGA / DREAPTA fara directie: ca DREAPTA, fara comutarea modului."""
		return self.hdsCapDreapta()

	def hdsCapRepetat(self):
		from Components.HdsTasteRapide import optiune
		if (getattr(self, "hdsLateralBuchetApasat", False) and
				optiune("hds_asezare_taste", config) == "neutrino_buchete" and self.hdsPoateCauta()):
			# Un buchet pe apasare; tinerea nu trebuie sa porneasca paginarea.
			return 1
		return self.hdsCapFapta(self.hdsCap.repetat(self.hdsCapActiv()))

	def hdsCapOkApasat(self):
		self.hdsNeutrinoInLista()
		self.hdsCap.okApasare()
		return 1

	def hdsCapOkLung(self):
		if self.hdsOkPrevizualizeaza() and self.hdsPoateCauta() and self.hdsCap.okApasat and not self.hdsCap.okLung \
			and self.hdsCap.ok(self.hdsCapActiv()) == HdsCapLista.OK_LISTA:
			# OKP6 (yazoo, forum 1936): cu previzualizarea, OK lung face canalul ales canal curent si inchide lista;
			# eliberarea de dupa nu mai face nimic (okLung)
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
		"""OKP6: "OK previzualizeaza canalul in lista de canale" (config.usage.hds_ok_previzualizare, Nu din fabrica),
		numai in lista barei (ChannelSelection); celelalte liste (radio, alegerea simpla) raman ca inainte."""
		return False

	def hdsCapOkEliberat(self):
		return self.hdsCapFapta(self.hdsCap.okEliberare(self.hdsCapActiv()))

	def hdsOkDirect(self):
		"""OK din OkCancelActions: ENTER de la o tastatura (tasta OK a telecomenzii trece prin HdsCapActions)."""
		if self.hdsCapPornit:
			self.hdsNeutrinoInLista()
			self.hdsCapFapta(self.hdsCap.ok(self.hdsCapActiv()))
		else:
			self.channelSelected()

	def hdsComutaLista(self, dinFila=True):
		"""Lista cealalta (TV <-> Radio) in acelasi ecran, cu focusul pastrat (pe fila, daca de acolo s-a cerut).
		dinFila: cerut din fila capului (altfel din meniul listei)."""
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
		"""Sub numele canalului ales, in panoul din dreapta: felul lui (nu al celui pornit)."""
		fel = None
		dosar, despre, despre2 = "", "", ""
		if ref is not None and ref.valid():
			fel = HdsCapLista.felul(ref.type, ref.flags, ref.getUnsignedData(0), ref.getPath())
			if fel is None and self.hdsPeRadacinaSateliti():
				# lista pe sateliti: ce face OK pe un antet sau pe primul rand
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
		"""Sub numele randului ales in lista pe sateliti: ce face OK pe un antet sau pe primul rand; "" altfel."""
		if self.hdsEsteRandulToate(ref):
			return _("OK deschide sau închide toți sateliții")
		poz = self.hdsLocAntet(ref)
		if poz is None:
			return ""
		if poz == HDS_POZ_IPTV and not self.hdsIptvAreSurse():
			return _("OK adaugă lista sau contul tău")
		return _("OK ascunde canalele") if poz in self.hdsDeschise else _("OK arată canalele")

	# ---------------------------------------------------------------- buchetele DAB+ / DVB-T2 din satelit
	# Posturile lor nu sunt in lamedb, deci nu au loc in „Toate”, „Sateliți” sau „Furnizori”, iar cu „mai multe buchete”
	# oprit (implicit) nici buchetul nu se vede. „Sateliți” le primeste dosarul (hdsAdaugaBucheteFluxuri), numai pentru
	# buchetele care exista si sunt trecute in bouquets.tv / bouquets.radio (Components/HdsIndexCanale.buchete_fluxuri).
	# Un buchet gol arata peste lista ce e si cum se umple, iar OK in el porneste cautarea (hdsOkPeBuchetGol).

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
		"""(felul, textul de sus, textul de jos) pentru dosarul unui buchet DAB+ / DVB-T2 din satelit; ("", "", "")
		pentru orice alt dosar. Cele doua texte stau deasupra si dedesubtul barii emisiunii din panoul din dreapta."""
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
		"""'dab' / 't2' cand lista de acum e buchetul DAB+ / DVB-T2 din satelit si nu are niciun post, altfel None."""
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
		"""Peste o grupa goala a unui loc adaugat de o extensie: „Se incarca...” sau eroarea."""
		if root is None:
			root = self.getRoot()
		if root is None or not root.valid() or not hds_e_dosar_loc(root.getPath()) or self.hdsAreCanale(root):
			return ""
		from Components import HdsLocuriLista as L
		return L.textGol(root.getPath())

	def hdsPuneListaGoala(self, root=None):
		"""Textul peste lista: ce e buchetul DAB+ / DVB-T2 si cum se umple, numai cat e gol."""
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
		"""OK intr-un buchet DAB+ / DVB-T2 din satelit gol: cautarea posturilor (Screens/ScanerSatelit.py), in locul
		pornirii ultimului canal. -> True daca a deschis cautarea."""
		if getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return False
		cur = self.getCurrentSelection()
		if cur is not None and cur.valid():
			return False
		fel = self.hdsFelBuchetGol()
		if fel is None:
			return False
		if fel == "dvbi":
			# buchetul "Canale de pe internet (DVB-I)" gol: cele mai noi liste ale tarii cautate acum (registrele, apoi
			# reincarcarea); cand tara nu are liste, alegerea altei tari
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
		"""OK in buchetul DVB-I gol: cautarea listelor (Components/HdsDvbISetari.cautaAcum); peste lista scrie ca se
		cauta, iar la sfarsit lista se citeste din nou (cu canalele gasite sau cu textul tarii fara liste)."""
		try:
			from Components import HdsDvbISetari
		except Exception as e:
			print("[ChannelSelection] DVB-I: %s" % e)
			return
		pornita = HdsDvbISetari.cautaAcum(la_gata=self.hdsDupaCautareDvbI)
		if getattr(self, "hdsCapPornit", False):
			# o reincarcare deja in curs (pornita din ora in ora sau din web) nu cheama la_gata: textul o spune, iar lista
			# se reface la urmatoarea deschidere
			self["hdsListaGoala"].setText(_("Caut cele mai noi liste DVB-I…") if pornita else _("O reîncărcare e deja în curs."))

	def hdsDupaCautareDvbI(self, succes=False, eroare=None):
		if getattr(self, "execing", False):
			self.hdsDupaCautareFluxuri()
		else:
			self.hdsPuneListaGoala()
		# buchetul a ramas gol fara raspunsul registrelor (fara internet): o fraza deasupra textului, ca OK sa nu para
		# ca n-a facut nimic
		try:
			from Components import HdsDvbIRegistru, HdsDvbISetari
			if self.hdsFelBuchetGol() == "dvbi" and not HdsDvbISetari.faraListe()[0] and \
					not (HdsDvbIRegistru.incarca() or {}).get("liste") and getattr(self, "hdsCapPornit", False):
				text = self["hdsListaGoala"].getText()
				self["hdsListaGoala"].setText(_("Registrele DVB-I nu răspund acum. Verifică internetul receptorului și apasă din nou OK.") + "\n\n" + text)
		except Exception as e:
			print("[ChannelSelection] DVB-I dupa cautare: %s" % e)

	def hdsDupaCautareFluxuri(self, *rezultat):
		"""Dupa cautare buchetul poate avea posturi (buchetele se reincarca la salvare): lista se citeste din nou, cu
		cursorul pe postul pornit, daca e in ea."""
		root = self.getRoot()
		if root is None or not root.valid():
			return
		self.setRoot(root)
		acum = self.session.nav.getCurrentlyPlayingServiceReference()
		if acum is not None and acum.valid():
			self.setCurrentSelection(acum)

	# HDSatelit: listele retelelor citite la scanare (Components/HdsRetele.py): fiecare retea cu numerele canalelor date de
	# operator are un dosar sub antetul locului ei in "Sateliți" (cablul: "Cablu Targu Jiu · 178 de canale, după numerele
	# operatorului"). In ea canalele stau in ordinea numerelor, cu numarul operatorului in coloana numarului, iar cifrele
	# (in lista si pe bara, InfoBarGenerics.zapToNumber) duc la numarul operatorului. Listele omului nu se ating.

	def hdsReteaRadacinii(self, ref):
		"""Cheia retelei a carei lista e `ref` (eServiceReference), sau None."""
		if HdsRetele is None or ref is None:
			return None
		try:
			return HdsRetele.retea_din_cale(ref.getPath())
		except Exception as e:
			print("[ChannelSelection] lista retelei: %s" % e)
			return None

	def hdsDosareRetele(self, poz=None):
		"""Dosarele listelor retelelor locului `poz` (namespace >> 16: cablul 0xFFFF, terestrul 0xEEEE, pozitia
		orbitala; None = ale tuturor locurilor), pentru modul de acum (TV sau radio); fara canale de felul modului, fara
		dosar."""
		if HdsRetele is None:
			return []
		loc = None if poz is None else "cablu" if poz == HDS_POZ_CABLU else "terestru" if poz == HDS_POZ_TERESTRU else poz % 3600
		rez = []
		try:
			radio = self.mode == MODE_RADIO
			HdsRetele.generatie()      # fisierul de acum, nu cel privit cu pana la 2 s inainte (hdsSemnaturaUmplerii)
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
		"""Ascunde randul ales, inclusiv dupa scanari noi, fara a schimba vreun buchet."""
		cheie = self.hdsReteaRadacinii(self.getCurrentSelection())
		if not cheie or not HdsRetele.ascunde_lista(cheie):
			return False
		self.hdsRefaRandulTransponderului()
		return True

	def hdsRanduriRetea(self, cheie, radio):
		"""Randurile listei retelei (Components/HdsRetele.randuri_lista) care sunt in lamedb: [(numar sau 0, referinta)].
		Un canal citit la scanare si scos apoi din lista de canale nu apare (nici in numarul de pe dosar)."""
		centru = eServiceCenter.getInstance()
		rez = []
		for numar, refstr, _nume in HdsRetele.randuri_lista(cheie, radio):
			ref = eServiceReference(refstr)
			info = centru.info(ref)
			if info is not None and info.getName(ref):
				rez.append((numar, ref))
		return rez

	def hdsUmpleRetea(self, cheie):
		"""Lista retelei `cheie` (radacina pusa cu justSet): canalele cu numar in ordinea numerelor operatorului, apoi
		cele ale retelei fara numar (dupa nume); numai canalele care sunt in lamedb (o scanare de dupa le poate fi
		scos). Numerele merg in coloana numarului (ServiceList.hdsNumereOperator) si in self.hdsNumereRetea (cifrele)."""
		numere, adaugate = [], 0
		for numar, ref in self.hdsRanduriRetea(cheie, self.mode == MODE_RADIO):
			self.servicelist.addService(ref)
			adaugate += 1
			if numar:
				numere.append((ref, numar))
				self.hdsNumereRetea.setdefault(numar, ref)
		# FillFinished fara sort(): ordinea numerelor ramane (finishFill ar sorta dupa nume in nucleu)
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
		"""Canalul cu numarul operatorului `numar` din lista retelei de acum, sau None (alta lista, numar lipsa)."""
		return getattr(self, "hdsNumereRetea", {}).get(int(numar))

	HDS_VEGHE_RETEA_MS = 2000   # cat de des se priveste fisierul retelelor cat lista e in fata

	def hdsGeneratieRetelei(self, root):
		"""Versiunea fisierului retelelor (Components/HdsRetele.generatie, privit chiar acum) cand `root` e lista unei
		retele, chiar daca reteaua nu mai e in fisier; altfel None."""
		if HdsRetele is None or root is None:
			return None
		try:
			if HdsRetele.e_cale_de_retea(root.getPath()):
				return HdsRetele.generatie()
		except Exception as e:
			print("[ChannelSelection] fisierul retelelor: %s" % e)
		return None

	def hdsReteaLaZi(self):
		"""Lista unei retele umpluta din alt fisier al retelelor decat cel de acum (o scanare noua, un fisier pus de
		mana, unul sters): se umple din nou (randurile, numerele din coloana numarului, cifrele), cu cursorul pe acelasi
		canal cand e inca in lista si cu focusul unde era (in cap sau in lista). Se cheama inaintea folosirii numerelor:
		la deschiderea listei, la cifre (in lista si pe bara), la CH+/CH- de pe bara si, cat lista e in fata, din
		hdsVegheRetea. Fara iesire din dosar si fara repornire. -> True daca lista s-a umplut din nou."""
		try:
			root = self.getRoot()
			generatie = self.hdsGeneratieRetelei(root)
			if generatie is None or generatie == self.hdsGeneratieRetea:
				return False
			ales = self.getCurrentSelection()
			comutare = self.hdsComutare
			self.hdsComutare = True       # setRoot nu muta focusul din cap in lista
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
		"""La fiecare intrare a listei in fata (onExecBegin): ceasul care tine lista retelei la zi cat lista e in fata."""
		try:
			from Components import HdsReparaBuchete
			HdsReparaBuchete.cerere()
		except Exception:
			pass
		self.hdsBuchetLaZi()
		self.hdsCeasRetea.start(self.HDS_VEGHE_RETEA_MS, False)

	def hdsBuchetLaZi(self):
		"""Dupa import/editare din web, buchetul deja deschis primeste continutul nou.
		Numaratoarea si continutul au memorii diferite. Reface numai la versiune
		noua, pastreaza canalul ales si amana cat utilizatorul editeaza randuri.
		"""
		versiune = getattr(hds_stare_numerotare_la_zi, "versiune", 0)
		if getattr(self, "hdsGeneratieBuchet", versiune) == versiune:
			return False
		if getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return False
		lista = self.servicelist
		root = lista.getRoot()
		# Retelele si radacina Sateliti au propriul constructor al continutului.
		if root is not None and "FROM BOUQUET" in root.toString():
			curent = lista.getCurrent()
			lista.resetRoot()
			if curent is not None and curent.valid():
				lista.setCurrent(curent)
		self.hdsGeneratieBuchet = versiune
		return True

	def hdsVegheRetea(self):
		"""Ceasul listei: cat lista e in fata, lista retelei se umple din nou cand fisierul retelelor s-a schimbat; cu
		lista inchisa sau cu alt ecran peste ea ceasul se opreste (porneste din nou la deschidere)."""
		if not self.execing:
			self.hdsCeasRetea.stop()
			return
		self.hdsBuchetLaZi()
		self.hdsReteaLaZi()
		try:
			from Components import HdsVarianteCanal as V
			# VDU1412A (15.12): lista tine vederea numerelor (V.numere_pregatite, un dict din 9281e02b7), nu tuplul V._NUMERE
			# ca in 0.8.0; comparatia cu tuplul era mereu adevarata si lista "Sateliti" se refacea la fiecare 2 s cat era
			# deschisa (5,8-6,5 s pe firul interfetei pe Zgemma H8.2H Plus). Acum: numai cand firul a publicat alte numere.
			numere = V.numere_pregatite('radio' if self.mode == MODE_RADIO else 'tv')
			if (numere is not None and numere is not getattr(self, "hdsNumereVedere", None) and self.hdsPeRadacinaSateliti()
					and not getattr(self, "movemode", False) and getattr(self, "bouquet_mark_edit", OFF) == OFF):
				self.hdsRefaSateliti(cursor=self.getCurrentSelection())
		except (ImportError, AttributeError):
			pass
		# Memoria IPTV se poate termina dupa prima deschidere a listei.
		if not getattr(self, "movemode", False) and getattr(self, "bouquet_mark_edit", OFF) == OFF and self.hdsPeRadacinaSateliti():
			if getattr(self, "hdsSemnIptvUmplut", None) != self.hdsSemnIptv():
				self.hdsRefaSateliti(cursor=self.getCurrentSelection())

	def hdsAdaugaBucheteFluxuri(self, adauga=True):
		"""Dosarele buchetelor DAB+ (lista radio) / DVB-T2 (lista TV) din satelit, la coada listei "Sateliți" (numai cu
		`adauga`). -> {fel: referinta dosarului}."""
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

	# ---------------------------------------------------------------- lista buchetelor, locul tuturor grupelor
	# Lista de canale arata numai canale; grupele se aleg in lista buchetelor (tasta albastra "Buchete") si cu tastele
	# lor colorate. Cu "mai multe buchete" (implicit) lista buchetelor are, dupa buchetele din fisier (Favorite primul,
	# ca in bouquets.tv / bouquets.radio, apoi DVB-T2 / DAB+ din satelit si DVB-I), listele retelelor citite la scanare
	# (cablul operatorului, in ordinea numerelor lui), grupele listei ("Toate canalele", "După satelit", "După furnizor";
	# OK = aceeasi lista ca tasta colorata) si, cu un canal DVB pornit, transponderul lui. Cu "Afișează IPTV și alte
	# liste în Buchete" = Nu (hdsArataDosareleInBuchete) grupele nu se pun, iar dosarul IPTV si dosarele locurilor
	# extensiilor se ascund (hdsBucheteAscunse): le au pastilele capului, tastele colorate si "Sateliți". Randurile in plus
	# sunt numai in memorie (Components/ServiceList.hdsNumeleBuchetelor), numai in listele imaginii si nu in mutare sau
	# in editare. Fara "mai multe buchete" (ALBASTRU = Favorite) dosarele raman in "Sateliți", ca inainte.
	# EXIT merge ca BACK (hdsTastaExit): intr-un dosar (buchet, lista retelei, furnizor, transponder) lista urca un
	# nivel, cu cursorul pe dosarul din care a iesit (keyGoUp, ca tasta 0); in lista de sus (buchetele, "Sateliți",
	# "Furnizor", "Toate") EXIT inchide lista.

	def hdsDosareInSateliti(self):
		"""Dosarele care sunt buchete stau in "Sateliți" numai cand lista buchetelor nu exista."""
		return not config.usage.multibouquet.value

	def hdsGrupeBuchete(self):
		"""[(referinta, metoda)] ale randurilor grupelor din lista buchetelor, pentru modul de acum."""
		toate = eServiceReference('%s ORDER BY name' % self.service_types)
		toate.setName(_("Toate canalele"))
		sateliti = eServiceReference(self.hdsSatelitiRefStr())
		sateliti.setName(_("După satelit"))
		furnizori = eServiceReference('%s FROM PROVIDERS ORDER BY name' % self.service_types)
		furnizori.setName(_("După furnizor"))
		return [(toate, "showAllServices"), (sateliti, "showSatellites"), (furnizori, "showProviders")]

	def hdsTransponderulDeAcum(self, numaiDvb=True):
		"""Dosarul cu canalele transponderului canalului pornit acum ("Transponder curent"), sau None. numaiDvb: numai
		pentru un canal DVB (lista buchetelor); in "Sateliți" (fara lista buchetelor) ca inainte, pentru orice canal."""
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
		"""0.7.7 (LST, tamiciav7, LinuxSat 164182 #970755): setarea „Rândul Transponder curent” din Setări listă de canale
		(config.usage.hds_lista_transponder, Components/HdsListaSetari.py, Da din fabrica). Nu: randul de sus din lista
		buchetelor si din „Sateliți” nu se mai pune; tasta rapida „Current Transponder” (hdsDeschideTransponderul) merge."""
		setare = getattr(getattr(config, "usage", None), "hds_lista_transponder", None)
		return setare is None or bool(setare.value)

	def hdsTransponderulRandului(self, numaiDvb=True):
		"""Randul „Current Transponder” al listelor (hdsTransponderulDeAcum), sau None cand setarea il ascunde."""
		return self.hdsTransponderulDeAcum(numaiDvb) if self.hdsArataTransponderul() else None

	def hdsRefaRandulTransponderului(self):
		"""Setarea randului schimbata (Setări listă de canale pe TV sau in web; Components/HdsListaSetari.py o anunta aici):
		randul apare sau dispare pe loc in lista deschisa (lista buchetelor sau „Sateliți”), cursorul ramane pe acelasi
		rand; in celelalte liste nu e nimic de refacut. Nu in mutare si nu in editare (acolo randul nu se arata)."""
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
		"""Randurile in plus ale listei buchetelor `root` (Components/ServiceList.hdsNumeleBuchetelor): [] in afara
		listelor imaginii, fara "mai multe buchete", in mutare si in editare."""
		if not getattr(self, "hdsCapPornit", False) or root is None or root != self.bouquet_root:
			return []
		if self.hdsDosareInSateliti() or getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return []
		rez = list(self.hdsDosareRetele()) if self.hdsArataDosareleInBuchete() else []
		# "Toate canalele", "După satelit", "După furnizor": numai cu "Afișează IPTV și alte liste în Buchete" = Da (din
		# fabrica, ca in 0.7.4; hdsArataDosareleInBuchete). Cu Nu nu se pun: capul listei (hdsCapPornit) are deja pastilele
		# lor (HdsCapLista.GRUPE_LISTEI, ca tastele colorate), deci le dublau (cererea unui tester, forumul 768 #2186).
		# hdsGrupeBuchete recunoaste randurile oricum (OK = lista grupei, hdsGrupaRandului).
		if self.hdsArataDosareleInBuchete():
			rez += [ref for ref, metoda in self.hdsGrupeBuchete()]
		# "Transponder curent" e PRIMUL rand al listei (Components/ServiceList.py il pune inaintea buchetelor; tfrc,
		# LinuxSat 164122 #970392); listele retelelor raman la coada. Cu „Rândul Transponder curent” = Nu, fara el (LST)
		tp = self.hdsTransponderulRandului()
		if tp is not None:
			rez.insert(0, tp)
		return rez

	def hdsArataDosareleInBuchete(self):
		"""0.7.7 (OBU): setarea "Afișează IPTV și alte liste în Buchete" din Setări listă de canale
		(config.usage.hds_lista_dosare_buchete, Components/HdsListaSetari.py; in web /settings?id=hds_lista_canale).
		Da (din fabrica, ca in 0.7.4): lista buchetelor are si dosarul IPTV, dosarele locurilor extensiilor si randurile
		"Toate canalele", "După satelit", "După furnizor". Nu: numai buchetele (cererea unui tester, forumul 768 #2186);
		IPTV si locurile raman in "Sateliți", grupele pe pastilele capului si pe tastele colorate."""
		setare = getattr(getattr(config, "usage", None), "hds_lista_dosare_buchete", None)
		return setare is None or bool(setare.value)

	def hdsBucheteAscunse(self, root):
		"""Fisierele buchetelor din bouquets.tv / bouquets.radio care nu se arata in lista buchetelor `root`
		(Components/ServiceList.hdsNumeleBuchetelor), numai cu "Afișează IPTV și alte liste în Buchete" = Nu
		(hdsArataDosareleInBuchete): radacina "IPTV" si radacinile locurilor adaugate de extensii
		(Components/HdsLocuriLista.py). Ele sunt locuri in "Sateliți" (antetul IPTV, antetele locurilor), cu grupele sub
		ele, deci aici dublau fila (cererea unui tester, forumul 768 #2186; pagina web /channels nu are atunci lista IPTV in
		caseta). Raman legate din index, ca nucleul sa le incarce. Cu Da (din fabrica) nu se ascunde nimic: dupa ce isi pune
		o lista .m3u, omul o cauta in lista buchetelor (FAV), ca in celelalte imagini Enigma2 (forumul 683 #2961).
		Aceleasi conditii ca randurile in plus: numai listele imaginii, cu "mai multe buchete", nu in mutare sau in
		editare (acolo se vede tot ce e in fisier)."""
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
		"""Actiunea "Current Transponder" a tastelor (Components/HdsTasteRapide.py, Screens/InfoBar.hdsFaActiuneaLunga):
		lista intra direct in dosarul transponderului canalului de acum. Calea e cea a randului: lista buchetelor cu "mai
		multe buchete", altfel "Sateliți"; EXIT urca acolo, cu cursorul pe rand. -> False fara canal DVB (IPTV, film)."""
		if self.pathChangeDisabled or getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return False
		if not getattr(self, "hdsModPus", False):
			# lista inca nedeschisa de la pornire: intai modul (TV / radio), ca la prima deschidere (hdsAsiguraRadacina)
			self.hdsAsiguraRadacina()
		tp = self.hdsTransponderulDeAcum()
		if tp is None:
			return False
		if self.hdsDosareInSateliti():
			radacina = eServiceReference(self.hdsSatelitiRefStr())
		else:
			radacina = self.bouquet_root
		self.hdsAlesDeOm = time.time()  # lista aleasa de om: se arata si goala
		self.clearPath()
		self.servicePath.append(radacina)
		self.enterPath(tp)
		return True

	def hdsPeListaBuchetelor(self):
		root = self.getRoot()
		return root is not None and root == self.bouquet_root and config.usage.multibouquet.value

	def hdsGrupaRandului(self, ref):
		"""Metoda grupei ("showAllServices", "showSatellites", "showProviders") a randului ref din lista buchetelor,
		sau None."""
		if ref is None or not ref.valid() or not self.hdsPeListaBuchetelor():
			return None
		for r, metoda in self.hdsGrupeBuchete():
			if ref == r:
				return metoda
		return None

	def hdsRandInPlus(self, ref):
		"""ref e un rand pus de imagine in lista buchetelor (lista unei retele, o grupa, transponderul), nu un buchet
		din fisier."""
		if ref is None or not ref.valid() or not self.hdsPeListaBuchetelor() or self.hdsDosareInSateliti():
			return False
		cale = ref.getPath() or ""
		if self.hdsGrupaRandului(ref) is not None or "(channelID ==" in cale:
			return True
		return HdsRetele is not None and HdsRetele.e_cale_de_retea(cale)

	def hdsOkPeBuchete(self):
		"""OK pe o grupa din lista buchetelor: lista ei, ca tasta colorata. -> True daca a facut-o."""
		if getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return False
		metoda = self.hdsGrupaRandului(self.getCurrentSelection())
		if metoda is None:
			return False
		getattr(self, metoda)()
		return True

	def hdsDosarMutat(self, cale):
		"""Dosarul cu drumul `cale` sta in lista buchetelor (lista unei retele, buchetul DAB+ / DVB-T2 din satelit,
		transponderul), nu in "Sateliți"."""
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
		"""Un loc tinut minte din "Sateliți" intr-un dosar mutat in lista buchetelor ([Sateliți, dosar]) -> acelasi
		dosar sub lista buchetelor ([buchete, dosar], texte); altfel None."""
		if not cale or len(cale) != 2 or self.hdsDosareInSateliti():
			return None
		if eServiceReference(cale[0]) != eServiceReference(self.hdsSatelitiRefStr()):
			return None
		if not self.hdsDosarMutat(eServiceReference(cale[1]).getPath()):
			return None
		return [self.bouquet_rootstr, cale[1]]

	def hdsLoculEInBuchete(self, locul):
		"""Locul tinut minte (text) e un dosar mutat din "Sateliți" in lista buchetelor: tasta VERDE nu il mai
		redeschide (arata "Sateliți")."""
		return self.hdsCaleMutata([x for x in (locul or "").split(";") if x != ""]) is not None

	def hdsActualizeazaAcum(self, oprit=False):
		"""Fereastra video a listei arata canalul PORNIT; cu un post de radio pornit, in locul imaginii scrie „Acum pe
		receptor” si numele postului, ca sa nu para felul canalului ales in lista. oprit: la evEnd (nimic pornit)."""
		if not self.hdsCapPornit:
			return
		ref = None if oprit else self.hdsRefPornit()
		pornit = ref is not None and ref.valid()
		# si un post de radio pe flux (tipul de serviciu e tot radio)
		radio = pornit and ref.getUnsignedData(0) in HdsCapLista.TIPURI_RADIO
		eticheta = _("Acum pe receptor") if radio else ""
		nume = ServiceReference(ref).getServiceName() if radio else ""
		if not pornit and self.mode == MODE_RADIO:
			# lista radio fara niciun post pornit (ultimul post lipseste): fereastra spune asta, nu ramane goala
			nume = _("Niciun post pornit")
		if self["hdsAcumEticheta"].getText() != eticheta:
			self["hdsAcumEticheta"].setText(eticheta)
		if self["hdsAcumNume"].getText() != nume:
			self["hdsAcumNume"].setText(nume)

	def hdsRefPornit(self):
		"""Referinta serviciului pornit. La evStart Navigation.playService nu a pus-o inca in
		currentlyPlayingServiceReference (o pune dupa ce pnav.playService se intoarce), deci se citeste din serviciu."""
		service = self.session.nav.getCurrentService()
		info = service and service.info()
		if info:
			refstr = info.getInfoString(iServiceInformation.sServiceref)
			if refstr:
				return eServiceReference(refstr)
		return self.session.nav.getCurrentlyPlayingServiceReference()

	# ---------------------------------------------------------------- Favorite dintr-o apasare (Components/HdsFavorite.py)
	# In lista nu se vedea niciun buton pentru Favorite (numai MENU > „adauga in
	# favorite”). Tasta FAV, numai in lista TV si in lista radio ale imaginii (nu in alegerea simpla a canalului, de pilda
	# pentru un timer): scurt = canalul ales intra in Favorite (TV sau radio, dupa lista), iar daca e deja acolo o
	# intrebare scurta il scoate; tinut apasat = alege buchetul (cu „mai multe buchete” pornit si cel putin doua buchete
	# proprii, altfel ca apasarea scurta). Apasarea scurta lucreaza la eliberare: la apasare nu se stie inca daca va fi
	# lunga (flagLong vine dupa 4 repetari, main/enigma.cpp). MENU are acelasi rand, primul dupa cautare.
	# Jos, langa „TEXT  Căutare”, tasta desenata spune ce face FAV pe canalul ales (sursa hdsFavTasta: goala pe un dosar,
	# pe un marcaj, in mutare si in editare, cand FAV nu face nimic). Dupa schimbare, o fasie peste partea de jos a listei
	# (hdsFavMesaj) spune ce s-a facut si dispare dupa 2,5 s fara sa opreasca tastele; cu un skin fara fasie, o fereastra
	# care se inchide singura dupa 2 s sau la orice tasta.
	# Cand lista sta chiar pe buchetul schimbat, se citeste din nou (canalul scos dispare, cursorul trece pe urmatorul);
	# la fel lista barii dupa o schimbare facuta din web sau cu FAV tinut apasat pe bara (HdsFavorite.asculta).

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
		# fasia mesajului e in skin (un element legat de sursa ei); altfel mesajul e o fereastra
		sursa = self["hdsFavMesaj"]
		self.hdsFavVazut = any(getattr(r, "source", None) is sursa for r in getattr(self, "renderer", ()))
		self.hdsFavTastaMarita()
		self.hdsFavEticheta()

	def hdsFavTastaMarita(self):
		"""Textul marit (Marimea textului peste 100 %, Components/HdsMarireText): caseta tastei FAV (fundalul si textul)
		se lateste spre stanga cat sa incapa cel mai lung dintre cele doua texte (la 115 % "FAV  Adauga la Favorite" iesea
		din caseta de 272 px, la 130 % se pierdeau prima si ultima litera); la stanga e loc liber pana la tastele colorate.
		La 100 % nu se schimba nimic."""
		try:
			from Components import HdsMarireText as M
			if not M.marit():
				return
			from enigma import ePoint, eSize
			sursa = self["hdsFavTasta"]

			def dela(r):
				# fundalul are convertorul ConditionalShowHide intre el si sursa: se urca pe lantul surselor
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
		"""Textul referintei canalului ales, cand FAV are ce face pe el; altfel None (dosar, marcaj, mutare, editare)."""
		if not self.hdsFavPornit or getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF:
			return None
		if ref is None:
			ref = self.getCurrentSelection()
		if ref is None or not ref.valid() or ref.flags & (eServiceReference.isDirectory | eServiceReference.isMarker):
			return None
		text = ref.toString()
		return text if HdsFavorite.se_poate(text) else None

	def hdsFavText(self, ref=None):
		"""„Adaugă la Favorite” / „Scoate din Favorite” pentru canalul ales, sau "" cand FAV nu are ce face."""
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
			# apasarea lunga a lucrat deja
			self.hdsFavLung = False
			return 1
		if sens_tasta("channel_list", "fav", config=config) == "favorite_toggle":
			self.hdsFavComuta()
		elif not self.pathChangeDisabled:
			# FAV este navigare: radacina buchetelor, inclusiv cand cursorul era deja pe ea.
			hdsCapLaLista(self)
			self.clearPath()
			self.enterPath(self.bouquet_root)
		return 1

	def hdsFavComuta(self, ref_b=None):
		"""MENU, sau FAV scurt cu optiunea activa: canalul in buchet; e deja acolo: intrebarea scurta
		„Scoți ... din ...?”, cu Da ales (OK il scoate)."""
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
		"""FAV tinut apasat: buchetul in care intra (sau din care iese) canalul ales. Un singur buchet: ca FAV scurt."""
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
		"""Schimbarea (HdsFavorite.adauga / scoate), apoi lista, tasta desenata si mesajul."""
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
		"""Panoul din dreapta (canalul si emisiunea alese) si tasta desenata, dupa lista citita din nou: cand iese
		ultimul canal al listei, selectia nu mai anunta schimbarea si panoul ar ramane pe canalul scos."""
		actualizeaza = getattr(self, "updateEventInfo", None)
		if actualizeaza is not None:
			actualizeaza()
		else:
			self.hdsFavEticheta()

	def hdsFavReimprospateaza(self, fisier, scos=None):
		"""Lista se citeste din nou cand sta chiar pe buchetul `fisier`. Canalul scos de sub cursor dispare cu
		removeCurrent (cursorul ramane pe locul lui, adica pe canalul urmator); altfel cursorul ramane pe canalul ales.
		-> True daca lista era pe buchet."""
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
		"""Un buchet schimbat in alta parte (alta lista, bara, pagina web): lista se citeste din nou daca sta pe el.
		Nu in mutare si nu in editare: acolo lista tine buchetul deschis pentru schimbarile ei."""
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
	# OE-Alliance: lista canalelor barei, pentru pluginuri (EPGSearch comuta prin ea pe canalul gasit)
	instance = None

	def __init__(self, session):
		ChannelSelectionBase.__init__(self,session)
		if type(self) is ChannelSelection and ChannelSelection.instance is None:
			ChannelSelection.instance = self
		ChannelSelectionEdit.__init__(self)
		ChannelSelectionEPG.__init__(self)
		SelectionEventInfo.__init__(self)
		self.hdsPornestePrevizCursor()
		if type(self) is ChannelSelection:
			# ecranul skinului imaginii (cu capul listei), apoi cel obisnuit al oricarui skin
			self.skinName = ["HdsListaCanale", "ChannelSelection"]
			# „Lista mare” (config.usage.hds_aspect_lista, Components/HdsAspectLista): ecranul mare al temei primul
			self.hdsAspectEcrane()
			# tema straina cu stilul listei ales in setarile ei (config.channelSelection.screenStyle, ca in standard): ecranul
			# acela al temei primul (Components/HdsServiceListSablon); din fabrica gol, deci neschimbat
			try:
				from Components.HdsServiceListSablon import sablonAles
				_sablon, _ecran = sablonAles()
				if _ecran:
					self.skinName.insert(0, _ecran)
				# numai lista acestui ecran se poate desena dupa sablon (Components/ServiceList.hdsSablonActualizeaza)
				self.servicelist.hdsSablonPermis = True
			except Exception as e:
				print("[ChannelSelection] stilul listei: %s" % e)
			self.hdsPornesteCapul()
			self.hdsPornesteFavorite()
			if SystemInfo.get("HdsTemaSimplu", False):
				from Screens.HdsCascada import Cascada
				self.hdsCascada = Cascada(self)

		# keyRadio: setModeRadio schimba lista numai cu „mod radio separat” pornit; altfel radioul are ecranul lui,
		# deschis de bara (hdsTastaRadio)
		# HdsListaCanaleTastaturaActions: Backspace de pe o tastatura USB iese din lista, ca Esc (data/keymap.xml)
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

		self.lastChannelRootTimer = eTimer()
		self.lastChannelRootTimer.callback.append(self.__onCreate)
		self.lastChannelRootTimer.start(100,True)
		# PRF0212C: lista primeste radacina si se umple in repaus, dupa pornire, nu la prima tasta (hdsPregatesteLista)
		self.hdsPregatireTimer = eTimer()
		self.hdsPregatireTimer.callback.append(self.hdsPregatesteLista)
		self.hdsPregatireTimer.start(HDS_PREGATIRE_LISTA_MS, True)

		self.history_tv = [ ]
		self.history_radio = [ ]
		self.history = self.history_tv
		self.history_pos = 0

		self.lastservice = config.tv.lastservice
		self.lastroot = config.tv.lastroot
		self.revertMode = None
		config.usage.multibouquet.addNotifier(self.multibouquet_config_changed)
		self.new_service_played = False
		self.onExecBegin.append(self.asciiOn)
		# HDSatelit: lista primeste radacina la prima deschidere (vezi hdsAsiguraRadacina)
		self.onExecBegin.append(self.hdsLaDeschidere)
		# HDSatelit: setModeTv/setModeRadio au rulat macar o data (vezi hdsAsiguraRadacina)
		self.hdsModPus = False
		# HDSatelit: rezolutia exacta si codecul canalelor privite, pentru filtrele cautarii de canale
		try:
			from Screens.HdsCautareCanale import porneste_masuratori
			porneste_masuratori(session)
		except Exception as e:
			print("[ChannelSelection] masuratorile cautarii de canale nu au pornit: %s" % e)

	# HDSatelit: la pornirea pe „ultimul canal" InfoBarGenerics suprima __onCreate (hds_startup_suprimat),
	# deci lista nu primea nicio radacina: sageata jos/sus, OK sau P+/P- dadeau peste o lista goala (vazut in emulator).
	# Radacina se pune acum la prima folosire.
	# Nu ajunge o radacina oarecare: tasta FAV (InfoBar.hdsFavorite), tastele cu cifre (zapToNumber) si ghidul
	# (zapToService) pun radacina fara mod, deci fara „(TV)" in titlu si pe alta cale decat servicePathTV. Se verifica
	# semnul pus de setModeTv/setModeRadio; FAV si tastele colorate trec pe aici din preEnterPath.
	def hdsAsiguraRadacina(self):
		if getattr(self, "hdsModPus", False) and self.getRoot() is not None:
			# o radacina care exista, dar fara canale (pornire pe Favorite goale dupa flash
			# sau dupa importul setarilor), deschidea tot lista goala; atunci se trece pe „Sateliți”.
			# Lista aleasa chiar atunci de om (semnul pus de show* cu cel mult 2 s inainte: FAV deschide lista imediat) se
			# arata asa cum e, si goala. Lantul de pornire alege si el Favorite, dar cu mult inaintea primei sageti.
			# lista buchetelor are mereu grupele (Toate canalele, După satelit, După furnizor), chiar cu toate buchetele
			# goale: nu e o lista goala (intoarcerea din MENU sau din mutare ramane pe ea)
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
		"""PRF0212C: la pornirea pe „ultimul canal” lista nu are radacina pana la prima folosire (hdsAsiguraRadacina), deci
		prima tasta umplea lista pe sateliti cu tot ce cere (masurat pe .129: prima deschidere 1,14-1,25 s, urmatoarele
		0,26-0,50 s). Ca in imaginile OE-Alliance, unde lista se umple la pornire, radacina se pune aici, o data, in repaus,
		la HDS_PREGATIRE_LISTA_MS dupa facerea ecranului (dupa pornire, index si ghid); nimic daca lista e deja
		deschisa sau a primit modul intre timp."""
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
		# o grupa ceruta de om chiar acum (FAV, tastele colorate de pe bara): lista ei, nu cautarea redeschisa
		alesDeOm = time.time() - (getattr(self, "hdsAlesDeOm", 0) or 0) < 2
		self.hdsAsiguraRadacina()
		# lista retelei deschisa din nou: cu numerele fisierului de acum (o scanare sau un fisier pus intre timp)
		self.hdsReteaLaZi()
		# lista pe sateliti deschisa din nou: numai locul canalului de acum, cursorul pe canal
		self.hdsNormalizeaza()
		self.hdsAlesDeOm = 0
		if self.hdsCapPornit:
			self.hdsCapLaDeschidere()
		# ultimul pas: deschiderea cautarii opreste aici sirul onExecBegin (Screen.execBegin)
		self.hdsRedeschideCautarea(alesDeOm)

	def hdsTastaRadio(self):
		"""Tasta RADIO in lista TV (si fila „Radio”, si meniul listei): lista radio. Cu „mod radio separat” pornit e
		aceeasi lista (setModeRadio). Oprit (implicit), radioul are ecranul lui (ChannelSelectionRadio, deschis de
		InfoBar.showRadio), iar setModeRadio nu schimba nimic: lista TV se inchide ca la EXIT si bara deschide radioul
		imediat ce revine in fata."""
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
		"""Sus/jos venite din InfoBar (lista inchisa: sagetile care deschid lista si P+/P-) cand lista sta pe
		„Sateliți”: lista e intai cea de la deschidere (numai locul canalului de acum, cursorul pe canal), apoi cursorul
		trece pe canalul urmator / anterior din acelasi loc, cu trecere de la ultimul la primul (antetele sunt marginile
		locului). Un post DAB+ / DVB-T2 din satelit: lista intra in buchetul lui, ca dupa OK pe dosar, si sageata merge
		acolo. -> True daca s-a facut aici."""
		self.hdsAsiguraRadacina()
		if self.execing or not self.hdsPeRadacinaSateliti():
			return False
		self.hdsNormalizeaza()
		canal = self.hdsCanalulCurent()
		intrare = self.hdsIntrareSatelit(canal)
		if self.hdsEDosarDeIntrat(intrare):
			if not self.hdsDosareInSateliti() and any(intrare == f for f in self.hdsIntrariFluxuri.values()):
				# buchetul DVB-T2 / DAB+ sta in lista buchetelor: EXIT din el duce acolo (IPTV si locurile raman in "Sateliți")
				self.clearPath()
				self.servicePath.append(self.bouquet_root)
			self.enterPath(intrare)
			self.setCurrentSelection(canal)
			return False
		self.hdsMutaInBloc(directie)
		return True

	def moveUp(self):
		self.hdsReteaLaZi()   # lista retelei: canalul vecin dupa numerele fisierului de acum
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
		"""Canalul pornit din zap() cu lista pe „Sateliți” (de pilda ultimul canal, de la tasta TV sau RADIO): locul
		lui se deschide in lista pe grupe si cursorul trece pe el; un post DAB+ / DVB-T2 din satelit duce lista in
		buchetul lui, ca dupa OK pe dosar. Un canal fara loc (un flux de internet) lasa lista cum e."""
		if not self.hdsPeRadacinaSateliti():
			return
		if self.hdsArataCanalul(canal):
			return
		intrare = self.hdsIntrareSatelit(canal)
		if self.hdsEDosarDeIntrat(intrare):
			if not self.hdsDosareInSateliti() and any(intrare == f for f in self.hdsIntrariFluxuri.values()):
				# buchetul DVB-T2 / DAB+ sta in lista buchetelor: EXIT din el duce acolo (IPTV si locurile raman in "Sateliți")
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
		# HDSatelit: ecranele deschise peste lista (meniul listei, alegerea buchetului, ghidul) nu scriu text, deci
		# tastatura USB iese din modul ASCII cat lista nu e in fata: acolo Backspace = Iesire si cifrele din dreapta =
		# cifre, ca in restul ecranelor fara text. Un ecran cu text isi pune singur modul ASCII (dupa acest pas), iar
		# lista il pune la loc cand revine in fata (asciiOn, la execBegin).
		self.asciiOff()
		ChannelSelectionBase.execEnd(self)

	def multibouquet_config_changed(self, val):
		self.recallBouquetMode()
		# tasta albastra deschide acum lista buchetelor sau numai Favorite: textul ei si al pastilei din cap
		if "key_blue" in self:
			self["key_blue"].setText(hdsEtichetaBuchete())
		self.hdsCapDesenat = None
		if getattr(self, "hdsCapVazut", False):
			self.hdsDeseneazaCapul()

	def __evServiceStart(self):
		self.hdsAlesDeOm = 0  # lantul de pornire: Favorite goale nu mai raman lista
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
		self.history = self.history_tv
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
			self.history = self.history_radio
			self.lastservice = config.radio.lastservice
			self.lastroot = config.radio.lastroot
			config.servicelist.lastmode.value = "radio"
			self.setRadioMode()
			self.setMode()

	def __onCreate(self):
		# bug corectat a doua oara dupa o captura
		# reala care arata "Favorite" gol chiar si cand jurnalul lantului de pornire spunea clar ca a
		# gasit continut (Sateliti/Toate): garda era pusa DUPA setModeTv()/setModeRadio(), deci doar
		# zap()-ul intern era suprimat -- setModeTv() insusi tot rula si, prin setTvMode() ->
		# recallBouquetMode()/restoreRoot(), reseta radacina inapoi la config.tv.lastroot (Favorite),
		# calcand peste radacina corecta pusa cu o clipa inainte de startupService(). Verificat direct:
		# `__onCreate` se declanseaza in mijlocul lantului (intre incercarea "allsat" si "toate" in
		# jurnal), deci cursa chiar se intampla la fiecare pornire, nu doar teoretic. Garda trebuie sa
		# opreasca TOT __onCreate (nu doar partea de zap), caci startupService()/_hdsIncercarePornire()
		# isi cheama singur setModeTv()/setModeRadio() pentru fiecare incercare -- acest mecanism vechi
		# chiar trebuie suprimat complet cand HDSatelit controleaza pornirea, nu doar pe jumatate.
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
				# un post de radio (si cel care merge deja) apare pe tot ecranul, cu ecranul radio
				hds_ecran_radio_dupa_ok()
				self.close(ref)

	# OKP6 (21.11.2026, yazoo, forum 1936, Vu+ Zero4K): "OK previzualizeaza canalul in lista de canale"
	# (config.usage.hds_ok_previzualizare, Nu din fabrica; Setari lista de canale, in web /settings?id=hds_lista_canale).
	# Da: OK scurt porneste canalul ales cu zap(preview_zap=True), lista ramane deschisa; al doilea OK pe canalul care
	# merge sau OK lung il face canal curent (ultimul canal, istoric) si inchide lista; EXIT care inchide lista intoarce
	# canalul de dinainte. Controlul parental si conflictele cu inregistrarile raman ale lui playService, ca la orice zap.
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
		try:
			return bool((getattr(self, "hdsCascada", None) or config.usage.hds_cursor_previzualizare.value) and self.execing and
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
		"""OK scurt cu previzualizarea: porneste canalul fara sa inchida lista. True cand l-a pornit."""
		if self.hdsFaraPrevizualizare or (not automat and not self.hdsOkPrevizualizeaza()) or self.dopipzap:
			return False
		curent = self.session.nav.getCurrentlyPlayingServiceReference()
		if curent is not None and curent == ref:
			return False
		# un rand cu alternative: pornit e copilul, ceruta (si randul din lista) e grupa
		ceruta = getattr(self.session.nav, "getCurrentServiceReferenceOriginal", None)
		ceruta = ceruta() if ceruta is not None else None
		if ceruta is not None and ceruta == ref:
			return False
		if self.hdsPrevOriginal is None:
			self.hdsPrevOriginal = curent if curent is not None else eServiceReference()
		self.zap(preview_zap=True, ref=ref)
		return True

	def hdsConfirmaPrevizualizarea(self, previzualizat):
		"""Lista se inchide cu un canal ales. previzualizat: canalul ales era cel previzualizat, deci zap() nu l-a mai
		pornit si nu l-a pus ca ultimul canal: se pune aici. Altfel zap() a facut deja totul."""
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
		"""EXIT inchide lista: canalul de dinainte de previzualizare porneste din nou (fara alt cod parental)."""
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
	# HDSatelit: argumentele cu care il cheama pluginurile scrise pentru alte imagini (AutoCamSetup il inlocuieste si cheama
	# zap-ul de aici cu cinci argumente; MediaPlayer-ul lor da enable_pipzap=True). Fara ele, totul ca pana acum.
	#   enable_pipzap         canalul porneste in fereastra PiP, cand PiP e deschis si lista e pusa pe PiP (dopipzap; imaginea
	#                         nu o pune singura, numai un plugin): hdsZapInPip
	#   preview_zap           canalul porneste, dar nu devine ultimul canal si nu intra in istoric (previzualizarea)
	#   checkParentalControl  False: canalul porneste fara codul parental (cel care cheama l-a cerut deja)
	#   ref                   canalul dat, in locul celui ales in lista
	#   doPlay                False: lista, ultimul canal si istoricul se pun, canalul nu porneste (il porneste cine cheama)
	#   recordingHandoff      predarea tunerului de la o inregistrare, din alte imagini; la noi nu exista, deci i se spune
	#                         numai daca s-a schimbat canalul (finish)
	def zap(self, enable_pipzap=False, preview_zap=False, checkParentalControl=True, ref=None, doPlay=True, recordingHandoff=None):
		self.revertMode=None
		ales = ref
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		nref = ales if ales is not None else self.getCurrentSelection()
		if nref is not None and nref.valid() and (nref.flags & (eServiceReference.isDirectory|eServiceReference.isMarker)):
			# HDSatelit: un dosar (satelit, buchet), un antet sau primul rand al listei pe sateliti si un
			# marcaj nu se pornesc: se merge la „ultimul canal”, ca la HEAD (tasta TV, tasta RADIO in modul e1like, P+
			# cu un flux pornit); garda ref != nref de mai jos nu reporneste canalul care ruleaza.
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
			# rezerva a trecut singura pe o varianta a canalului care merge (Components/HdsDvbIRezerva.py): OK pe
			# canal nu il porneste din nou
			nref = ref
		schimbat = False
		acceptat = True
		cazut = getattr(self.session.nav, "hdsAcordareCazuta", None)
		if nref is not None and nref.valid() and (ref is None or ref != nref):
			self.hdsIntraInSatelitulCanalului(nref)
			self.new_service_played = True
			if doPlay and checkParentalControl:
				acceptat = self.session.nav.playService(nref) != 1
			elif doPlay:
				acceptat = self.session.nav.playService(nref, checkParentalControl=False) != 1
			schimbat = acceptat
		elif nref is not None and nref.valid() and doPlay and cazut is not None and cazut() is True:
			# canalul care ruleaza, dar acordarea lui a cazut (tuner ocupat, fara semnal): OK pe el il porneste din nou
			# (Navigation._hdsReiaCazut); ultimul canal si istoricul raman cum erau
			if checkParentalControl:
				acceptat = self.session.nav.playService(nref) != 1
			else:
				acceptat = self.session.nav.playService(nref, checkParentalControl=False) != 1
			schimbat = acceptat
		if acceptat and not preview_zap and nref is not None and nref.valid():
			# OK confirma si canalul pornit deja de scanare sau de previzualizare.
			# Acelasi zap din web finalizeaza previzualizarea, fara revenire la EXIT.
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
		"""zap(enable_pipzap=True) cu lista pusa pe PiP: canalul porneste in fereastra mica; ecranul mare, ultimul canal si
		istoricul raman cum erau. True cand a pornit."""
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
		"""Canalul ales in cautare: lista se pune pe el, apoi ca zap() + channelSelected(), dar cu referinta aleasa
		(zap() citeste selectia din lista, iar un canal din alt mod sau alt buchet poate lipsi din ea)."""
		ref = eServiceReference(canal.ref)
		if not ref.valid() or self.movemode or self.bouquet_mark_edit != OFF:
			return
		self.hdsPornesteGasit(canal, ref)
		self.asciiOff()
		hds_ecran_radio_dupa_ok()
		self.close(ref)

	def hdsPornesteGasit(self, canal, ref=None):
		"""Porneste canalul gasit in cautare, fara sa inchida lista (lista radio o cere pentru un canal TV gasit in
		cautarea ei, cu lista TV inchisa)."""
		if ref is None:
			ref = eServiceReference(canal.ref)
		if not ref.valid():
			return
		playing = self.session.nav.getCurrentlyPlayingServiceReference()
		if canal.radio and not config.usage.e1like_radio_mode.value:
			# radio din lista TV, cand radioul are lista lui (tasta RADIO): postul porneste, dar nu devine
			# „ultimul canal TV" (altfel la pornirea urmatoare receptorul ar incepe pe un post de radio in modul TV)
			if playing is None or playing != ref:
				self.session.nav.playService(ref)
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

	def hdsIstoricPornire(self, ref):
		"""Canalul pornit de lantul de pornire al barei (InfoBarGenerics._hdsIncercarePornire porneste canalul direct, fara
		zap(), fiindca __onCreate e suprimat) intra in istoric ca prima intrare, cum facea zap() din __onCreate. Fara ea
		istoricul incepea abia cu primul zap, iar 0 (canalul dinainte) si istoricul inapoi, care cer doua intrari, nu faceau
		nimic dupa primul zap de la pornire.
		Calea intrarii e locul tinut minte (lastroot), din care isi reface locul si prima deschidere a listei; fara loc tinut
		minte, sau cu un loc din lista pe sateliti tinut minte pe doua niveluri (de dinainte de lista pe grupe), lista pe
		sateliti, ca hdsRefaLocul. Fara citiri de liste aici. Se pune numai in istoricul gol (un istoric facut deja ramane cum
		e) si fara nimic altceva: lista nu primeste radacina aici, ca lantul de pornire sa ramana singurul care o pune.
		-> True daca a pus intrarea."""
		if self.history or ref is None or not ref.valid():
			return False
		sateliti = eServiceReference(self.hdsSatelitiRefStr())
		cale = [eServiceReference(x) for x in (self.lastroot.value or "").split(";") if x]
		if not cale or (cale[0] == sateliti and any(hds_e_loc_de_satelit(c.getPath()) for c in cale[1:])):
			cale = [sateliti]
		self.history.append(cale + [ref])
		self.history_pos = len(self.history) - 1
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
		ref = path.pop()
		if not path:
			# o intrare fara loc (pusa cat lista nu avea inca o cale, de pilda canalul ales in mozaic inainte de prima
			# deschidere a listei): numai canalul, lista ramane unde e; path[-1] de mai jos ar cadea cu IndexError
			self.session.nav.playService(ref)
			self.saveChannel(ref)
			return
		del self.servicePath[:]
		self.servicePath += path
		self.saveRoot()
		root = path[-1]
		cur_root = self.getRoot()
		# HDSatelit: „Sateliți" se umple cu numele si ordinea ei (hdsUmpleSateliti); setRoot ar lua-o din
		# nucleu, cu randuri fara nume si cablul la coada (acolo ramane in istoric un canal fara satelit, de ex. un flux)
		sateliti = self.hdsPeRadacinaSateliti()
		if cur_root and cur_root != root and not sateliti:
			self.setRoot(root)
		self.session.nav.playService(ref)
		if sateliti:
			if cur_root is None or cur_root != root:
				self.hdsDeschideSateliti(canal=ref)
			else:
				# canalul din istoric (de obicei cu lista inchisa): ca la o deschidere noua, numai locul lui deschis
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
		# HDSatelit: FAV si tastele colorate pun intai modul (vezi hdsAsiguraRadacina); locul tinut minte
		# sub tasta se reface doar daca are canale, altfel tasta arata ce cere (ALBASTRU: lista buchetelor sau
		# Favorite), nu „Sateliți", unde ar duce restoreRoot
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
			refstr = ref.toString()
		else:
			refstr = ""
		if refstr != self.lastservice.value:
			self.lastservice.value = refstr
			self.lastservice.save()
			# HDSatelit: canalul, in fisierul lui mic, dupa ce a ramas un minut pe ecran (o singura scriere pentru mai
			# multe zap-uri), ca si o oprire fara iesire curata (paznicul, curentul) sa porneasca pe canalul la care te
			# uitai (Components/HdsCanalTinut.py)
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
		"""EXIT intr-o grupa IPTV (o tara): o treapta in sus, in lista in care se vede grupa, cu cursorul pe ea: lista satelitilor cu randul
		IPTV deschis (lista tarilor) sau dosarul IPTV din lista buchetelor. Grupele sunt multe, iar omul le rasfoieste; abia de acolo EXIT
		urca mai departe sau inchide lista. In grupa se poate ajunge si pe alt drum: din cautare sau din zapul din web (calea Buchete ->
		grupa), din locul tinut minte de ele, dintr-o cale cu grupa singura. Atunci treapta de deasupra nu are grupa in ea (lista buchetelor
		punea cursorul pe ultimul rand, iar grupa singura inchidea lista la primul EXIT), deci EXIT duce in lista tarilor, ca tasta verde.
		-> True daca a urcat."""
		if getattr(self, "movemode", False) or getattr(self, "bouquet_mark_edit", OFF) != OFF or self.pathChangeDisabled:
			return False
		root = self.getRoot()
		if root is None or not self.servicePath or not hds_e_dosar_iptv(root.getPath()):
			return False
		radacina = self.hdsAntetIptv()
		if radacina is None:
			# fara dosarul IPTV (lista radio, modulul lipsa): nimic de comparat (in enigma2 == None arunca ValueError)
			return False
		sateliti = eServiceReference(self.hdsSatelitiRefStr())
		sus = self.servicePath[-2] if len(self.servicePath) > 1 else None
		if sus is not None and (sus == radacina or (len(self.servicePath) == 2 and sus == sateliti) or root == radacina):
			# treapta de deasupra arata grupa (dosarul IPTV, lista satelitilor) sau e chiar dosarul IPTV, urcat din lista buchetelor
			prev = self.pathUp(True)
			if self.hdsPeRadacinaSateliti():
				self.hdsDeschise.add(HDS_POZ_IPTV)
				self.hdsUmpleSateliti(sus, prev, canonic=False)
			else:
				self.setRoot(sus)
				self.setCurrentSelection(prev)
			return True
		if root == radacina:
			# dosarul IPTV singur in cale: nu e o tara; EXIT merge mai departe ca in orice lista de sus
			return False
		# o tara intrata pe alt drum: lista tarilor (Sateliti cu IPTV deschis), cursorul pe tara; locul tinut minte nu se schimba
		self.clearPath()
		self.enterPath(sateliti, True)
		self.hdsDeschise = set([HDS_POZ_IPTV])
		self.hdsUmpleSateliti(sateliti, root, canonic=False)
		return True

	def cancel(self):
		# inchiderea listei. Urcarea dintr-o grupa IPTV e a tastei EXIT (hdsTastaExit): cancel() chemat din cod (dupa meniul
		# canalului, dupa o emisiune din arhiva, cand lista trece pe radio) inchide lista si dintr-o grupa, nu urca o treapta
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
		# faraPornire: numai lista (sageata sus pe bara TV); serviciul de acum merge pana se alege un post cu OK
		self.hdsFaraPornire = faraPornire
		# un serviciu a pornit cat lista era in varful stivei barelor (__evServiceStart): la inchidere bara alege pistele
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
		# lista radio e un ecran nou la fiecare deschidere: cautarea redeschisa dupa un post pornit din ea, la prima
		# executie (dupa onCreate, cand postul de pornit a pornit deja)
		self.onExecBegin.append(self.hdsRedeschideCautarea)

		self.info = session.instantiateDialog(RadioInfoBar) # our simple infobar

		# TV = lista TV (hdsTastaTV), ca RADIO in lista TV; RADIO ramane in lista radio (cursorul pe postul pornit);
		# EXIT inchide lista si lasa postul de radio pornit (__onClose)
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
		# Lista se poate inchide si prin Screen.close (post ales dintr-o extensie), fara cancel().
		# Ascultatorul nu trebuie sa ramana legat de ecranul distrus la urmatorul mesaj RDS.
		ascultatori = self.infobar.rds_display.onRassInteractivePossibilityChanged
		if self.RassInteractivePossibilityChanged in ascultatori:
			ascultatori.remove(self.RassInteractivePossibilityChanged)
		# EXIT lasa postul de radio pornit: nu se mai porneste canalul TV de dinainte (antena nu se misca). TV porneste
		# numai cand omul il alege: tasta TV, fila „TV” si „Treci la lista TV” (hdsTastaTV: bara deschide lista TV cu
		# InfoBar.showTv, care porneste ultimul canal TV) sau un canal TV ales in cautare (hdsLaCanal).
		# InfoBarBase.__close (chemat inainte, din acelasi onClose) a scos lista din stiva ServiceEventTracker si a
		# notat postul pornit drept serviciu vechi: evenimentele lui nu ar mai ajunge la bara. Postul ramane acum al
		# barii (aceeasi unealta ca la playerul de filme inchis de un canal). evStart-ul si lista pistelor
		# (evUpdatedInfo) ale serviciilor pornite cat lista era deschisa le-a primit lista, care nu alege pistele: bara
		# alege acum sunetul si subtitrarea, ca dupa un zap. Altfel postul ramanea pe pista implicita (nu pe cea aleasa
		# de mana si tinuta minte), iar un canal TV pornit din web peste lista ramanea fara subtitrare, pana la zapul
		# urmator.
		ServiceEventTracker.hdsPreiaServiciul()
		if self.hdsPornitInLista:
			alege = getattr(self.infobar, "hdsAlegeDinNou", None)
			if alege is not None:
				try:
					alege()
				except Exception as e:
					print("[ChannelSelectionRadio] pistele dupa lista radio: %s" % e)
		# Bara mica (RadioInfoBar) e facuta cu instantiateDialog, deci o inchide numai lista. Fara deleteDialog,
		# fereastra ei dispare odata cu lista, dar elementele ei (sigla, numele postului) raman legate la sursele
		# comune (CurrentService): la urmatorul post pornit ele deseneaza intr-un widget fara parinte si enigma2 se
		# opreste (ASSERT in ewidget.cpp). Sursa RdsDecoder e si a listei (self["RdsDecoder"]) si o distruge lista
		# in doClose, deci se scoate intai din bara, ca sa nu fie distrusa de doua ori.
		info = self.info
		if info is not None:
			self.info = None
			if isinstance(info, dict) and "RdsDecoder" in info:
				del info["RdsDecoder"]
			self.session.deleteDialog(info)

	def hdsBaraMicaPesteLista(self):
		"""Bara mica a radioului (RadioInfoBar) se arata peste lista radio numai cu un skin fara ecranul imaginii: in
		HdsListaCanaleRadio ar acoperi randul tastelor colorate si ultimele randuri ale listei, iar postul pornit,
		emisiunea si textul RDS sunt in fereastra din dreapta."""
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
		self.hdsAlesDeOm = 0  # lantul de pornire: Favorite goale nu mai raman lista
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
		# in lista radio, satelitul ultimului post de radio; fara el, al canalului pornit acum
		ref = eServiceReference(config.radio.lastservice.value)
		if ref.valid():
			return ref
		return ChannelSelectionBase.hdsCanalulCurent(self)

	def preEnterPath(self, refstr):
		if self.servicePathRadio and self.servicePathRadio[0] != eServiceReference(refstr):
			pathstr = config.radio.lastroot.value
			# HDSatelit: ca in ChannelSelection.preEnterPath, locul tinut minte doar daca are canale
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
			# cursorul pe ultimul post de radio, fara pornire si fara oprire: EXIT lasa canalul de acum neatins
			if lastservice.valid():
				self.hdsSelecteazaCanalul(lastservice)
		elif lastservice.valid():
			self.hdsSelecteazaCanalul(lastservice)
			self.session.nav.playService(lastservice)
		else:
			self.session.nav.stopService()
		if self.hdsBaraMicaPesteLista():
			self.info.show()
		if self.hdsCapPornit:
			self.hdsCapLaDeschidere()

	def hdsTastaTV(self):
		"""Tasta TV (si fila „TV”, si meniul listei) in lista radio: lista TV. Lista radio se inchide, iar bara deschide
		lista TV imediat ce revine in fata (InfoBar.showTv porneste ultimul canal TV). Fara bara (nu se poate deschide
		lista TV), canalul TV de dinainte porneste aici, ca omul sa ajunga totusi la televizor."""
		if self.movemode or self.bouquet_mark_edit != OFF:
			return
		if not hds_dupa_inchidere(lambda infobar: infobar.showTv()):
			tv = eServiceReference(config.tv.lastservice.value)
			if tv.valid():
				self.session.nav.playService(tv)
		self.cancel()

	def hdsTastaRadio(self):
		"""Tasta RADIO in lista radio: lista ramane (radioul nu se opreste); cursorul merge pe postul pornit, ca tasta
		TV in lista TV."""
		if self.movemode or self.bouquet_mark_edit != OFF:
			return
		hdsCapLaLista(self)
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None or not ref.valid() or not self.hdsEPostRadio(ref):
			# nimic pornit sau un canal TV (lista deschisa cu sageata sus de pe bara TV): ultimul post de radio
			ref = eServiceReference(config.radio.lastservice.value)
		if not ref.valid():
			return
		if self.hdsPeRadacinaSateliti():
			# pe lista pe sateliti: locul postului deschis si cursorul pe post; un post fara loc (DAB+ din satelit):
			# cursorul pe dosarul lui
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
					self.session.nav.playService(ref, forceRestart=cazut)
					config.radio.lastservice.value = ref.toString()
					config.radio.lastservice.save()
				self.saveRoot()
				# OK pe un post (si pe cel care merge deja): lista se inchide si postul ramane pe tot ecranul, cu ecranul
				# radio, ca OK in lista TV; inainte lista ramanea deschisa si OK parea ca nu face nimic
				hds_ecran_radio_dupa_ok()
				self.cancel()

	def hdsLaCanal(self, canal):
		# un post gasit in cautare: ca OK in lista (se pune pe el, il porneste, lista se inchide, ecranul radio)
		ref = eServiceReference(canal.ref)
		if not ref.valid() or self.movemode or self.bouquet_mark_edit != OFF:
			return
		if not getattr(canal, "radio", True):
			# un canal TV ales in cautarea din lista radio: omul a ales TV. Lista radio se inchide, iar lista TV a
			# barii il porneste ca pe un canal gasit acolo (ultimul canal TV, locul in lista, istoricul); postul de
			# radio nu devine ultimul post cu un canal TV
			if hds_dupa_inchidere(lambda infobar: infobar.servicelist.hdsPornesteGasit(canal)):
				self.cancel()
			return
		self.hdsPunePeLista(ref, canal)
		playingref = self.session.nav.getCurrentlyPlayingServiceReference()
		if playingref is None or playingref != ref:
			self.session.nav.playService(ref)
			config.radio.lastservice.value = ref.toString()
			config.radio.lastservice.save()
		self.saveRoot()
		hds_ecran_radio_dupa_ok()
		self.cancel()

class SimpleChannelSelection(ChannelSelectionBase, SelectionEventInfo):
	# OE-Alliance: al treilea argument currentBouquet (AutoTimer, EPGRefresh, EPGSearch, OFDb il dau pozitional): True = lista se
	# deschide in buchetul de acum al listei de canale, pe canalul care ruleaza (hdsLaBuchetulDeAcum). Fara el, ca inainte.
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
		"""currentBouquet=True: buchetul in care sta lista de canale a barei (TV sau radio, ca ea) si canalul care ruleaza.
		Fara bara sau fara buchet, lista ramane cum a deschis-o setModeTv. Nu arunca."""
		try:
			from Screens.InfoBar import InfoBar
			lista = getattr(InfoBar.instance, "servicelist", None)
			ref = lista.getRoot() if lista is not None else None
			if ref is None or not ref.valid():
				return
			# un buchet gol nu: alegerea ramane cum a deschis-o setModeTv (hdsFaraListaGoala)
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
		# alegerea unui canal (de ex. pentru un timer): canalul gasit se intoarce direct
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

	# HDSatelit: in alegerea simpla (canalul pentru modulul CI, pentru un timer) tastele care schimba lista (culorile,
	# CH+ / CH-, TV / RADIO) aduc focusul in lista si cand lista ramane pe loc (VERDE pe „Sateliți” o reface fara
	# setRoot): altfel focusul ramanea in capul listei, cu selectia stinsa, si OK apasa fila (TV <-> Radio) sau o
	# grupa in loc sa aleaga canalul (darog69, Vu+ Duo4K, 0.7.3). La fel dupa OK pe fila TV | Radio: alegerea simpla e
	# o singura alegere, deci dupa comutare cursorul e pe un canal si urmatorul OK il alege (pana in 0.7.5 focusul
	# ramanea pe fila, ca in lista principala, iar al doilea OK intorcea lista pe TV; TODO 10.11 17:33).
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
			# prima umplere: lista n-are inca radacina, iar getRoot() da radacina buchetelor (pentru pluginuri), deci
			# showFavourites ar crede ca lista e deja pe buchete si ar lasa-o goala; cu buchete care au canale nici
			# hdsFaraListaGoala nu deschidea lista Sateliti: alegerea canalului se deschidea goala (0.7.3, receptorul de proba si darog69)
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
		# HDSatelit: alegerea unui canal (de ex. pentru un timer) nu mai incepe pe Favorite goale
		if not self.hdsAreCanale(self.getRoot()):
			self.hdsDeschideSateliti()


class ChannelSelectionSetup(object):
	"""Numele OE-Alliance cerut de pluginurile de setari ale temelor (ChannelSelectionSetup.updateSettings(session, force=True)
	dupa ce scrie tema; lotul TOT, 12.11.2026). Imaginea isi tine setarile listei de canale in ecranele ei si le aplica singura,
	deci updateSettings nu are ce schimba; deschis ca ecran, arata Setari > Preferinte (setup „usage”)."""

	def __new__(cls, session, *argumente, **chei):
		from Screens.Setup import Setup
		return Setup(session, "usage")

	@staticmethod
	def updateSettings(session, force=False):
		return None

# Duratele de pornire separa asteptarea de CPU, fara texte sau argumente private.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['ChannelSelection.__init__'])
