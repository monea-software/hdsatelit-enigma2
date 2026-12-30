# Modified by moneasoftware.com and hdsatelit.com, 2026
from .HTMLComponent import HTMLComponent
from .GUIComponent import GUIComponent
from skin import parseColor, parseFont, skinWarning

from enigma import eListboxServiceContent, eListbox, eServiceCenter, eServiceReference, gFont, eRect
from Tools.LoadPixmap import LoadPixmap

from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN

from Components.config import config
# 0.7.5 (LCS): new list settings (numbers, separate sizes, percentage, logos, access system, type, columns)
try:
	from Components import HdsListaSetari
except ImportError as e:
	HdsListaSetari = None
	print("[ServiceList] HdsListaSetari: %s" % e)

import os
import time


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: text is translated upon use."""
	return text

# sign of channels currently streamed over the network (Components/HdsTransmisie.py), icon from skin
PICTOGRAMA_TRANSMIS = "liste/transmis.png"


def hds_fisier_buchet(cale):
	"""Filename from the path of a bouquet folder (FROM BOUQUET "userbouquet.x.tv" ...), or ""."""
	cale = cale or ""
	if 'FROM BOUQUET "' not in cale:
		return ""
	return cale.split('FROM BOUQUET "', 1)[1].split('"', 1)[0]


def _cauta_sigla_lista(sref, nume):
	if HdsListaSetari is not None and not HdsListaSetari.sigleContext("lista"):
		return ""
	from Tools.PiconResolver import cauta_sigla_fundal as cauta_sigla
	gasita = cauta_sigla(sref, nume=nume or None)
	# 0.7.5 (LCS, tfrc LinuxSat 164126): with "Logo for channels without logo" enabled, the row without a logo receives the "missing"
	# logo, thus the same space as the others, and the name stays in the row with them (the core leaves space only when it has an image)
	if not gasita and HdsListaSetari is not None:
		gasita = HdsListaSetari.sigla_implicita(sref)
	return gasita


def refs_inregistrate(nav=None):
	"""Channels currently recording, as reference strings, sorted: scheduled recordings and those started with REC that are
	running (RecordTimer, 'running' state), excluding those just for starting the channel (justplay). () without navigation."""
	if nav is None:
		try:
			import NavigationInstance
			nav = NavigationInstance.instance
		except Exception:
			nav = None
	rez = set()
	try:
		for t in nav.RecordTimer.timer_list:
			if getattr(t, "justplay", False) or not t.isRunning():
				continue
			ref = getattr(getattr(t, "service_ref", None), "ref", None)
			if ref is not None and ref.valid():
				rez.add(ref.toString())
	except Exception:
		pass
	return tuple(sorted(rez))



def __getattr__(nume):
	"""getTextBoundarySize: ThamerNavyBlue takes it from this module, where other images import it; without it the information bar was not made."""
	if nume == "getTextBoundarySize":
		from Tools.TextBoundary import getTextBoundarySize
		return getTextBoundarySize
	raise AttributeError("module %r has no attribute %r" % (__name__, nume))


class ServiceList(HTMLComponent, GUIComponent):
	MODE_NORMAL = 0
	MODE_FAVOURITES = 1

	def __init__(self, serviceList=None):
		# serviceList: the channel list screen holding it; foreign plugins provide it (ServiceList(self)), our list does not use it
		GUIComponent.__init__(self)
		self.l = eListboxServiceContent()
		# OE-Alliance: numbered markers are not visible in the list (they are counted); config.usage.hide_number_markers, Factory default Yes
		self.l.setHideNumberMarker(getattr(config.usage, "hide_number_markers", None) is None or config.usage.hide_number_markers.value)

		pic = LoadPixmap(panaLaSchimbare=True, path=resolveFilename(SCOPE_CURRENT_SKIN, "skin_default/icons/folder.png"))
		if pic:
			self.l.setPixmap(self.l.picFolder, pic)

		pic = LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, "skin_default/icons/marker.png"), panaLaSchimbare=True)
		self.picMarker = pic
		self.marcajFaraIcon = False
		if pic:
			self.l.setPixmap(self.l.picMarker, pic)

		pic = LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, "ico_dvb_s-fs8.png"), panaLaSchimbare=True)
		if pic:
			self.l.setPixmap(self.l.picDVB_S, pic)

		pic = LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, "ico_dvb_c-fs8.png"), panaLaSchimbare=True)
		if pic:
			self.l.setPixmap(self.l.picDVB_C, pic)

		pic = LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, "ico_dvb_t-fs8.png"), panaLaSchimbare=True)
		if pic:
			self.l.setPixmap(self.l.picDVB_T, pic)

		pic = LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, "ico_service_group-fs8.png"), panaLaSchimbare=True)
		if pic:
			self.l.setPixmap(self.l.picServiceGroup, pic)

		# label on the right of the row for DAB+ / DVB-T2 stations from satellite, after their path (Components/HdsCapLista.py)
		try:
			from Components.HdsCapLista import ETICHETE_CAI
			for marcaj, eticheta in ETICHETE_CAI:
				self.l.setPathLabel(marcaj, eticheta)
		except (ImportError, AttributeError) as e:
			print("[ServiceList] etichetele fluxurilor: %s" % e)

		self.root = None
		self.mode = self.MODE_NORMAL
		self.ItemHeight = 28
		self.ServiceNameFont = parseFont("Regular;22", ((1,1),(1,1)))
		self.ServiceInfoFont = parseFont("Regular;18", ((1,1),(1,1)))
		self.ServiceNumberFont = parseFont("Regular;20", ((1,1),(1,1)))
		self.onSelectionChanged = [ ]
		# channels currently recording, as known by the list core (hdsInregistrari)
		self.hdsInregistrate = ()
		self.hdsCeasInregistrari = None
		# channels currently streamed over the network, as known by the list core (hdsTransmiseAcum): sign on the right of the row
		self.hdsTransmise = ()
		# DVB-I row labels (hdsEticheteDvbI): what was last given to the list core, and rows added with addService over
		# the root ("Satellites" list by groups adds them this way, not through the root)
		self.hdsEticheteDate = {}
		self.hdsAdaugate = []
		# bouquet paths shown in the list of all bouquets with the translated name (hdsNumeleBuchetelor)
		self.hdsNumite = set()
		self.hdsSigleCeas = None
		self.hdsSigleStare = None
		self.hdsSigleRapide = 0
		self.hdsSigleReverifica = 0.0
		self.hdsCuloriProgresTema = {}
		self.hdsSigleCai = False
		if HdsListaSetari is not None:
			HdsListaSetari.inregistreazaListaSigle(self)
		# image channel list screen (weakref), set by Screens/ChannelSelection.py: provides extra rows for the bouquet
		# list (hdsRanduriBuchete); without it (other screens with ServiceList) the bouquet list is the one from the file
		self.hdsEcran = None
		# variants of the same channel on the same satellite removed from the current list (hdsVarianteUnice, hdsFaraVariante):
		# hidden reference (toCompareString) -> reference shown in its place, for setCurrent
		self.hdsAscunse = {}
		if hasattr(self.l, "addStreamed"):
			self.hdsPictogramaTransmis(resolveFilename(SCOPE_CURRENT_SKIN, PICTOGRAMA_TRANSMIS))
			self.l.setStreamedLabel(_("În rețea"))

	COLOR_ATTRIBUTES = {
		"foregroundColorMarked": eListboxServiceContent.markedForeground,
		"foregroundColorMarkedSelected": eListboxServiceContent.markedForegroundSelected,
		"backgroundColorMarked": eListboxServiceContent.markedBackground,
		"backgroundColorMarkedSelected": eListboxServiceContent.markedBackgroundSelected,
		"foregroundColorServiceNotAvail": eListboxServiceContent.serviceNotAvail,
		"colorEventProgressbar": eListboxServiceContent.serviceEventProgressbarColor,
		"colorEventProgressbarSelected": eListboxServiceContent.serviceEventProgressbarColorSelected,
		"colorEventProgressbarBorder": eListboxServiceContent.serviceEventProgressbarBorderColor,
		"colorEventProgressbarBorderSelected": eListboxServiceContent.serviceEventProgressbarBorderColorSelected,
		"colorServiceDescription": eListboxServiceContent.serviceDescriptionColor,
		"colorServiceDescriptionSelected": eListboxServiceContent.serviceDescriptionColorSelected,
		# newer skins name the color of the current event text like this
		"foregroundColorEvent": eListboxServiceContent.serviceDescriptionColor,
		"foregroundColorEventSelected": eListboxServiceContent.serviceDescriptionColorSelected,
	}
	# color of channels currently recording (number and name, on unselected rows): only with kernel that draws it;
	# with an older one attribute remains in ATRIBUTE_NEDESENATE, received without effect
	if hasattr(eListboxServiceContent, "serviceRecorded"):
		COLOR_ATTRIBUTES["colorServiceRecorded"] = eListboxServiceContent.serviceRecorded
		COLOR_ATTRIBUTES["colorServiceRecording"] = eListboxServiceContent.serviceRecorded
	# sign of channels currently streamed (its text, on unselected and selected rows): only with the core that draws it
	if hasattr(eListboxServiceContent, "serviceStreamed"):
		COLOR_ATTRIBUTES["colorServiceStreamed"] = eListboxServiceContent.serviceStreamed
		COLOR_ATTRIBUTES["colorServiceStreamedSelected"] = eListboxServiceContent.serviceStreamedSelected
	# colors of channels coming through a fallback receiver (tuner fallback): only with a kernel that draws them; otherwise
	# they remain in ATRIBUTE_NEDESENATE (THM0512A)
	for _atribut, _culoare in (("colorFallbackItem", "serviceItemFallback"),
			("colorServiceSelectedFallback", "serviceSelectedFallback"),
			("colorServiceDescriptionFallback", "serviceDescriptionColorFallback"),
			("colorServiceDescriptionSelectedFallback", "serviceDescriptionColorSelectedFallback")):
		if hasattr(eListboxServiceContent, _culoare):
			COLOR_ATTRIBUTES[_atribut] = getattr(eListboxServiceContent, _culoare)
	del _atribut, _culoare

	def applySkinAttribute(self, attrib, value):
		"""applies one list attribute; returns False when it belongs to the generic widget attributes"""
		if attrib in self.COLOR_ATTRIBUTES:
			if attrib in ("colorEventProgressbar", "colorEventProgressbarSelected"):
				self.hdsCuloriProgresTema[attrib] = parseColor(value)
			self.l.setColor(self.COLOR_ATTRIBUTES[attrib], parseColor(value))
		elif attrib == "picServiceEventProgressbar":
			pic = LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, value))
			if pic:
				self.l.setPixmap(self.l.picServiceEventProgressbar, pic)
		elif attrib == "picServiceStreamed":
			self.hdsPictogramaTransmis(resolveFilename(SCOPE_CURRENT_SKIN, value))
		elif attrib == "progressbarHeight":
			# kept for list text size (setMode, config.usage.hds_marime_text_lista)
			self.hdsProgresInaltime = int(value)
			self.l.setProgressbarHeight(self.hdsProgresInaltime)
		elif attrib == "progressbarBorderWidth":
			self.l.setProgressbarBorderWidth(int(value))
		elif attrib == "serviceItemHeight":
			self.ItemHeight = int(value)
		elif attrib == "serviceNameFont":
			self.ServiceNameFont = parseFont(value, ((1,1),(1,1)))
		elif attrib == "serviceInfoFont":
			self.ServiceInfoFont = parseFont(value, ((1,1),(1,1)))
		elif attrib == "serviceNumberFont":
			self.ServiceNumberFont = parseFont(value, ((1,1),(1,1)))
		elif attrib == "itemsDistances" and hasattr(self.l, "setItemsDistances"):
			self.l.setItemsDistances(int(value))
		elif attrib == "nonplayableMargins" and hasattr(self.l, "setNonplayableMargins"):
			self.l.setNonplayableMargins(int(value))
		elif attrib in self.ATRIBUTE_NEDESENATE:
			pass
		else:
			return False
		return True

	def hdsCuloareProgres(self):
		"""Same color for bar and percentage; theme remains factory default."""
		aleasa = getattr(getattr(config.usage, "hds_lista_culoare_progres", None), "value", "tema")
		if aleasa not in ("tema", "fca311", "ffffff", "4fd18b", "9fb4ff", "ff6b5e", "f1c40f"):
			aleasa = "tema"
		for atribut in ("colorEventProgressbar", "colorEventProgressbarSelected"):
			culoare = self.hdsCuloriProgresTema.get(atribut)
			if aleasa != "tema":
				culoare = parseColor("#00" + aleasa)
			if culoare is not None:
				self.l.setColor(self.COLOR_ATTRIBUTES[atribut], culoare)

	# skin attributes made for multiple images, which this list does not draw: received without effect (eListbox
	# does not have them; if reached, the log would write 'attribute ... is not supported yet').
	# colorServiceRecorded reaches here only with a core without eListboxServiceContent.serviceRecorded (see
	# above). THM0512A (Obsidian-FHD on 87d60ab6, 06.12.2026): list attributes of themes made for multiple images,
	# which this list does not yet position (margins, space between columns, bar and percentage width, two-line
	# row and its border, gap between rows, separator row margin) and Fallback colors without the core that
	# knows them: received without effect, so the log does not write them at every list opening.
	ATRIBUTE_NEDESENATE = frozenset(("colorServiceRecorded", "colorServiceStreamed", "colorServiceStreamedSelected",
		"picServiceStreamed", "itemsDistances", "fieldMargins", "nonplayableMargins", "progressBarWidth",
		"progressPercentWidth", "sidesMargin", "itemHeightTwoLine", "selectionPixmapLarge", "colorFallbackItem",
		"colorServiceSelectedFallback", "colorServiceDescriptionFallback", "colorServiceDescriptionSelectedFallback"))

	# ---- channels currently recording
	def hdsInregistrari(self):
		"""Give the list the channels currently recording (refs_inregistrate); the list writes their name in
		colorServiceRecorded and redraws only when the set has changed. Without the core that knows them
		(addRecorded), nothing."""
		l = self.l
		if not hasattr(l, "addRecorded"):
			return
		refs = refs_inregistrate()
		if refs == self.hdsInregistrate:
			return
		self.hdsInregistrate = refs
		l.clearRecorded()
		for text in refs:
			l.addRecorded(eServiceReference(text))

	def hdsLaInregistrare(self, serviciu=None, eveniment=None):
		"""A recording event (navigation, record_event): start, stop, tune. Timer state switches to
		'running' only after the recording has started, so the set is rebuilt slightly later."""
		try:
			if self.hdsCeasInregistrari is None:
				from enigma import eTimer
				self.hdsCeasInregistrari = eTimer()
				self.hdsCeasInregistrari.callback.append(self.hdsInregistrari)
			self.hdsCeasInregistrari.start(1000, True)
		except Exception as e:
			print("[ServiceList] inregistrarile: %s" % e)

	def hdsLeagaInregistrarile(self, leaga):
		"""Listen (bind True) or stop listening to recording events."""
		try:
			import NavigationInstance
			nav = NavigationInstance.instance
			if nav is None:
				return
			if leaga:
				if self.hdsLaInregistrare not in nav.record_event:
					nav.record_event.append(self.hdsLaInregistrare)
			elif self.hdsLaInregistrare in nav.record_event:
				nav.record_event.remove(self.hdsLaInregistrare)
		except Exception as e:
			print("[ServiceList] evenimentele inregistrarilor: %s" % e)
		if not leaga and self.hdsCeasInregistrari is not None:
			self.hdsCeasInregistrari.stop()

	# ---- channels currently transmitted on network (Components/HdsTransmisie.py, CHANNEL LIST AND SIGN)
	def hdsPictogramaTransmis(self, cale):
		"""Sign icon (picStreamed), if the core knows it and the file exists."""
		l = self.l
		if not hasattr(l, "picStreamed") or not cale or not os.path.isfile(cale):
			return
		pic = LoadPixmap(cale)
		if pic:
			l.setPixmap(l.picStreamed, pic)

	def hdsTransmiseAcum(self):
		"""Give the list the channels currently streamed (Manager.transmise: same recordings that yield on zap); the list
		redraws only when the set has changed. Without the core that knows them (addStreamed), nothing."""
		l = self.l
		if not hasattr(l, "addStreamed"):
			return
		try:
			from Components import HdsTransmisie
			refs = HdsTransmisie.manager().transmise()
		except Exception as e:
			print("[ServiceList] transmisiile: %s" % e)
			refs = ()
		if refs == self.hdsTransmise:
			return
		self.hdsTransmise = refs
		l.clearStreamed()
		for text in refs:
			l.addStreamed(eServiceReference(text))

	# ---- DVB-I: "DVB-I" on satellite channel that also has internet variant, and in DVB-I bouquet the
	# status of channel attempted from home ("stopped in your country", "dead address", "no response"). Data
	# comes from Components/HdsDvbIDate (written by DVB-I plugin); list kernel draws them as label at end of row (setRefLabel,
	# lib/service/listboxservice.cpp). Without kernel that knows them, nothing.
	ETICHETE_STARI_DVBI = {"oprit_tara": N_("oprit în țara ta"), "adresa_moarta": N_("adresă moartă"),
		"nu_raspunde": N_("nu răspunde"), "drm": N_("protejat (DRM)")}


	def _hdsOprestePasi(self, nume=None):
		pasi = getattr(self, "_hdsPasi", {})
		for k in list(pasi) if nume is None else [nume]:
			vechi = pasi.pop(k, None)
			if vechi is not None:
				vechi[0].stop()
				vechi[0].callback[:] = []
				vechi[1].close()

	def _hdsPornestePasi(self, nume, pasi):
		"""At most 32 entries or 8 ms between two returns to the interface loop."""
		from enigma import eTimer
		from time import monotonic
		self._hdsOprestePasi(nume)
		if not hasattr(self, "_hdsPasi"):
			self._hdsPasi = {}
		ceas = eTimer()
		lucrare = (ceas, pasi)
		self._hdsPasi[nume] = lucrare
		root, lista, widget = self.root, self.l, self.instance

		def pas():
			if self._hdsPasi.get(nume) is not lucrare:
				return
			if self.root is not root or self.l is not lista or self.instance is not widget:
				self._hdsOprestePasi(nume)
				return
			inceput = monotonic()
			try:
				for _ in range(32):
					next(pasi)
					if monotonic() - inceput >= 0.008:
						break
			except StopIteration:
				self._hdsOprestePasi(nume)
				return
			except Exception as e:
				self._hdsOprestePasi(nume)
				print("[ServiceList] %s: %s" % (nume, e))
				return
			ceas.start(1, True)
		ceas.callback.append(pas)
		pas()

	def hdsEticheteDvbI(self):
		self._hdsPornestePasi("etichete", self._hdsEticheteDvbIPasi())

	def hdsNumeleFurnizorilor(self):
		self._hdsPornestePasi("furnizori", self._hdsNumeleFurnizorilorPasi())

	def _hdsDateDvbIPasi(self, iptv=False):
		"""Import and state reading are pure; a single active read on the list."""
		import _thread
		lectura = getattr(self, "_hdsDvbILectura", None)
		if lectura is None:
			lectura = self._hdsDvbILectura = {"activ": False, "rezultat": None}
		cerere = object()
		gol = (None, None, {}, None, None) if iptv else (None, {}, set())
		while True:
			rezultat = lectura["rezultat"]
			if rezultat is not None and rezultat[0] is cerere:
				if rezultat[2] is not None:
					print("[ServiceList] datele DVB-I: %s" % rezultat[2])
				return rezultat[1]
			if not lectura["activ"]:
				lectura["activ"] = True
				def citeste():
					try:
						if iptv:
							from Components import HdsIptvSurse as I, HdsIptv4K as K
							date = (I, K, I.nefunctionale(), I.porniri() if I.optiune("timp_pornire") else None, K.rezultate() or None)
						else:
							from Components import HdsDvbIDate as DD
							date = (DD, DD.legaturi(), set(c.get("url", "") for c in DD.canale()))
						lectura["rezultat"] = (cerere, date, None)
					except Exception as e:
						lectura["rezultat"] = (cerere, gol, e)
					finally:
						lectura["activ"] = False
				try:
					_thread.start_new_thread(citeste, ())
				except Exception as e:
					lectura["rezultat"] = (cerere, gol, e)
					lectura["activ"] = False
			yield

	def _hdsEticheteDvbIPasi(self):
		l = self.l
		if not hasattr(l, "setRefLabel") or self.root is None:
			return
		DD, legaturi, urluri = yield from self._hdsDateDvbIPasi()
		noi = {}
		# internet channels that did not start last time (Components/HdsIptvSurse.py, a small file): only in bouquets
		# plus the start time of those that work and what "4K" channels actually send (0.7.5, each with Yes/No)
		semne = {}
		timpi = verificate = None
		try:
			if "FROM BOUQUET" in self.root.getPath():
				I, K, semne, timpi, verificate = yield from self._hdsDateDvbIPasi(iptv=True)
		except Exception as e:
			print("[ServiceList] semnele IPTV: %s" % e)
		if legaturi or urluri or semne or timpi or verificate:
			randuri = []
			lista = eServiceCenter.getInstance().list(self.root)
			while lista is not None:
				s = lista.getNext()
				if not s.valid():
					break
				randuri.append(s)
				yield
			for s in randuri + list(self.hdsAdaugate):
				yield
				if s.flags & (eServiceReference.isMarker | eServiceReference.isDirectory):
					continue
				if s.type == 1 and legaturi:
					ns = s.getUnsignedData(4)
					cheie = "%X:%X:%X:%X" % (s.getUnsignedData(1), s.getUnsignedData(2), s.getUnsignedData(3), ns & 0xFFFF0000)
					if cheie in legaturi:
						noi[s.toString()] = (s, "DVB-I")
				elif s.type in (4097, 5001, 5002) and semne and I.eNefunctional(s.getPath(), semne=semne):
					motiv, codec = I.motivNefunctional(s.getPath(), semne=semne)
					text = _("n-a pornit: %s") % _(I.MOTIVE[motiv]) if motiv else _("IPTV: n-a pornit")
					noi[s.toString()] = (s, text + (" (%s)" % codec if codec else ""))
				elif s.type == 4097 and (timpi or verificate) and I.desparteCale(s.getPath())[0] is not None:
					eticheta = K.eticheta(s.getPath(), verificate=verificate) if verificate else ""
					tp = I.timpPornire(s.getPath(), timpi=timpi) if timpi else None
					if tp is not None:
						eticheta = (eticheta + " · " if eticheta else "") + (_("~%s s") % ("%.1f" % tp).replace(".", ","))
					if eticheta:
						noi[s.toString()] = (s, eticheta)
				elif s.type == 4097 and urluri:
					url = s.getPath()
					if url in urluri:
						stare, cod_http, _ora = DD.stareUrl(url)
						# DVI2: stopped for country, with list country when known ("works only in Germany")
						tara = DD.doarIn(url, stare=stare, cod=cod_http) if stare == "oprit_tara" and hasattr(DD, "doarIn") else ""
						if tara:
							noi[s.toString()] = (s, _(DD.T_DOAR_IN) % tara)
						elif DD.accesRefuzat(url, cod_http):
							noi[s.toString()] = (s, _(DD.T_ACCES_REFUZAT))
						elif stare in self.ETICHETE_STARI_DVBI:
							noi[s.toString()] = (s, _(self.ETICHETE_STARI_DVBI[stare]))
		vechi = self.hdsEticheteDate
		if dict((k, v[1]) for k, v in noi.items()) == vechi:
			return
		l.clearRefLabels()
		for text, (s, eticheta) in noi.items():
			l.setRefLabel(s, eticheta)
		self.hdsEticheteDate = dict((k, v[1]) for k, v in noi.items())

	def hdsLeagaDvbI(self, leaga):
		"""Find out (bind True) or stop finding out when the DVB-I plugin has written new data (reload, attempts)."""
		if not hasattr(self.l, "setRefLabel"):
			return
		try:
			from Plugins.SystemPlugins.HdsDvbI import plugin as P
			if leaga:
				if self.hdsEticheteDvbI not in P.ASCULTATORI:
					P.ASCULTATORI.append(self.hdsEticheteDvbI)
			elif self.hdsEticheteDvbI in P.ASCULTATORI:
				P.ASCULTATORI.remove(self.hdsEticheteDvbI)
		except Exception as e:
			print("[ServiceList] DVB-I: %s" % e)

	def hdsLeagaTransmise(self, leaga):
		"""Find out (bind True) or stop finding out when streams start and stop."""
		if not hasattr(self.l, "addStreamed"):
			return
		try:
			from Components import HdsTransmisie
			m = HdsTransmisie.manager()
			if leaga:
				m.urmaresteTransmise(self.hdsTransmiseAcum)
			else:
				m.renuntaTransmise(self.hdsTransmiseAcum)
		except Exception as e:
			print("[ServiceList] transmisiile: %s" % e)

	def applySkin(self, desktop, parent):
		attribs = [ ]
		if self.skinAttributes is not None:
			for (attrib, value) in self.skinAttributes:
				# a wrong value is reported and skipped; the rest of the list still gets its skin
				try:
					if not self.applySkinAttribute(attrib, value):
						attribs.append((attrib, value))
				except Exception as e:
					skinWarning("ServiceList: attribute %s=\"%s\" not applied (%s)" % (attrib, value, e))
		self.skinAttributes = attribs
		# screen scale (theme's resolution=), for the list drawn by template (hdsSablonActualizeaza)
		self.hdsScara = getattr(parent, "hdsScara", None)
		rezultat = GUIComponent.applySkin(self, desktop, parent)
		if self.instance is not None:
			self.hdsDimensiuneTema = (self.instance.size().width(), self.instance.size().height())
			self.setMode(self.mode)
		return rezultat

	def connectSelChanged(self, fnc):
		if not fnc in self.onSelectionChanged:
			self.onSelectionChanged.append(fnc)

	def disconnectSelChanged(self, fnc):
		if fnc in self.onSelectionChanged:
			self.onSelectionChanged.remove(fnc)

	def selectionChanged(self):
		if getattr(self, "hdsFiltrareVariante", False):
			return
		self.hdsSigleRapide = 20
		self.hdsSigle()
		for x in self.onSelectionChanged:
			x()

	def hdsSigle(self):
		"""Local picons in rows; only the viewport requests IPTV logos on worker."""
		if self.instance is not None and self.hdsSablon is not None:
			self.hdsActualizeazaRanduriSablon()
		if self.instance is None or not hasattr(self.l, "addPiconPath"):
			return
		pornite = False
		try:
			from Tools.PiconResolver import dosare_sigle, generatie_sigle, sigle_pornite, revizie_fundal
			from Components import HdsIptvSigle as S
			pornite = sigle_pornite()
			if HdsListaSetari is not None:
				pornite = pornite and HdsListaSetari.sigleContext("lista")
			if pornite and not self.hdsSigleCai:
				if hasattr(self.l, "setPiconResolver"):
					self.l.setPiconResolver(_cauta_sigla_lista)
				else:
					for cale in dosare_sigle() + [S.dosar()]:
						self.l.addPiconPath(cale)
				self.hdsSigleCai = True
			self.l.setPiconsEnabled(pornite)
			# SGL0712A: and index in memory (logos with names written differently, ready on small receivers only after ~10 s): when
			# published, rows left without a logo are requested again and find it, without waiting for a move or channel change
			try:
				from Tools.PiconResolver import revizie_index
				index = revizie_index()
			except ImportError:
				index = 0
			stare = (pornite, generatie_sigle(), S.generatie(), revizie_fundal(), index)
			acum = time.monotonic()
			# And missing ones remain in native memory. Once a minute we request them again from the resolver:
			# TTL or re-reads in the background and logos placed on disk without notification.
			if stare != self.hdsSigleStare or (pornite and acum - self.hdsSigleReverifica >= 60):
				self.hdsSigleStare = stare
				self.hdsSigleReverifica = acum
				if self.hdsSablon is None:
					self.l.invalidatePicons()
				else:
					try:
						self.l.invalidatePicons(False)
					except TypeError:
						# Older native lists have no optional redraw argument.
						self.l.invalidatePicons()
			if not pornite or self.root is None:
				return
			S.cereReferinte(self.l.takePiconRequests().splitlines())
		except Exception as e:
			print("[ServiceList] siglele: %s" % type(e).__name__)
		finally:
			ceas = self.hdsSigleCeas
			if ceas is not None and ceas.isActive():
				ceas.start(100 if pornite and self.hdsSigleRapide > 0 else 1500, False)

	def hdsSigleTic(self):
		"""Only ticks consume the fast window; a delayed callback does not revive the list."""
		ceas = getattr(self, "hdsSigleCeas", None)
		if ceas is None or not ceas.isActive() or self.instance is None:
			return
		self.hdsSigleRapide = max(0, self.hdsSigleRapide - 1)
		self.hdsSigle()

	def hdsOpresteSigle(self):
		ceas = getattr(self, "hdsSigleCeas", None)
		if ceas is not None:
			ceas.stop()
			if self.hdsSigleTic in ceas.callback:
				ceas.callback.remove(self.hdsSigleTic)
			self.hdsSigleCeas = None
		self.hdsSigleRapide = 0

	# ---- Favorites bouquet in list of all bouquets: its default name from file ("Favourites (TV)", English text
	# put by enigma2) is shown translated, as in list title (ChannelSelection.getServiceName: "Favorite"). Bouquet
	# file remains untouched. Row receives a reference with same path and name: for a bouquet reference with name,
	# eServiceFactoryDVB::info gives reference name (eStaticServiceDVBInformation), not #NAME from file. Towards
	# rest of code (getCurrent, getMarked) reference from file exits, without name.
	NUME_FAVORITE = ("Favourites (TV)", "Favourites (Radio)", "Favourites")

	def hdsNumeleBuchetelor(self):
		self.hdsNumite = set()
		root = self.root
		if root is None or self.instance is None or 'FROM BOUQUET "bouquets.' not in (root.getPath() or ""):
			return
		try:
			handler = eServiceCenter.getInstance()
			lista = handler.list(root)
			randuri = []
			while lista is not None:
				s = lista.getNext()
				if not s.valid():
					break
				randuri.append(s)
			numite = {}
			for i, s in enumerate(randuri):
				if not (s.flags & eServiceReference.isDirectory) or s.getName():
					continue
				info = handler.info(s)
				if info is not None:
					from Components.HdsFavorite import nume_buchet
					nume = info.getName(s)
					tradus = nume_buchet(s.toString(), nume)
					if tradus != nume:
						numite[i] = tradus
			# extra rows of the receiver's bouquet list (Screens/ChannelSelection.py, hdsRanduriBuchete):
			# network lists, then list groups (All channels, By satellite, By provider)
			slab = getattr(self, "hdsEcran", None)
			ecran = slab() if slab is not None else None
			in_plus = ecran.hdsRanduriBuchete(root) if ecran is not None else []
			# with "Show IPTV and other lists in Bouquets" = No, IPTV root and extension location roots in "Satellites"
			# are not shown here (Screens/ChannelSelection.py, hdsBucheteAscunse); with Yes (factory default) they are shown, as folders
			ascunse_de = getattr(ecran, "hdsBucheteAscunse", None)
			fisiere_ascunse = ascunse_de(root) if ascunse_de is not None else ()
			ascunse = set(i for i, s in enumerate(randuri)
				if fisiere_ascunse and s.flags & eServiceReference.isDirectory and hds_fisier_buchet(s.getPath()) in fisiere_ascunse)
			if not numite and not in_plus and not ascunse:
				return
			acum = self.getCurrent()
			# as with lists made from Python (ChannelSelection: setRoot(..., True), addService, FillFinished)
			self.l.setRoot(root, True)
			for i, s in enumerate(randuri):
				if i in ascunse:
					continue
				if i in numite:
					s = eServiceReference(s.toString())
					s.setName(numite[i])
					self.hdsNumite.add(s.getPath())
				self.l.addService(s)
			self.l.FillFinished()
			self.l.sort()
			if in_plus:
				# after sorting: "Current transponder" (folder "(channelID ==") FIRST, before bouquets (sort() moved
				# the cursor to the first row, so addService(..., True) puts it before it; tfrc, LinuxSat 164122 #970392);
				# other extra rows (network lists) remain at the end, in their order
				for s in in_plus:
					self.l.addService(s, "(channelID ==" in (s.getPath() or ""))
				self.l.FillFinished()
			if acum.valid():
				self.l.setCurrent(acum)
		except Exception as e:
			print("[ServiceList] numele buchetelor: %s" % e)

	# ---- "Provider" list: groups created by transponder scan ("DVB-S2 8PSK 11250H 51.5°E") are shown after the
	# transponder operator or as "Satelit 51,5°E, 11250 H", the core group without a provider ("Unknown") as "No provider"
	# (Components/HdsFurnizori.py), then the list is sorted for the user: providers by name, transponders from west to east,
	# and finally those without a provider. Row name only: the path of ((provider == "...")) remains that of the core.

	def _hdsNumeleFurnizorilorPasi(self):
		root = self.root
		if root is None or self.instance is None or "FROM PROVIDERS" not in (root.getPath() or ""):
			return
		try:
			from Components import HdsFurnizori
		except ImportError:
			return
		try:
			lista = eServiceCenter.getInstance().list(root)
			randuri = []
			while lista is not None:
				s = lista.getNext()
				if not s.valid():
					break
				nume = s.getName()
				aratat = HdsFurnizori.nume_aratat(nume)
				if aratat != nume:
					s = eServiceReference(s.toString())
					s.setName(aratat)
				randuri.append((HdsFurnizori.cheie_ordine(nume, aratat), s))
				yield
			if not randuri:
				return
			randuri.sort(key=lambda x: x[0])
			# cursor on the first row (FillFinished), as for a new list; returning from a provider then puts it on it
			acum = self.getCurrent()
			self.l.setRoot(root, True)
			for _cheie, s in randuri:
				self.l.addService(s)
			self.l.FillFinished()
			if acum is not None and acum.valid():
				self.l.setCurrent(acum)
		except Exception as e:
			print("[ServiceList] numele furnizorilor: %s" % e)

	# ---- variants of the same channel on the same satellite (Components/HdsVarianteCanal.py): in lists created from lamedb
	# (All, one satellite, one provider, new channels, current transponder) only one variant is shown; the others are removed only
	# from the memory list, and hdsAscunse takes their place (setCurrent on a hidden variant places the cursor on the shown
	# one). Bouquets (and their numbers) remain as the user created them.

	def hdsListaDinLamedb(self, root):
		"""root is a channel list made by the core from lamedb (not a bouquet, not the satellite or provider list)."""
		if root is None or getattr(root, "type", None) != 1:
			return False
		cale = root.getPath() or ""
		return bool(cale) and "FROM " not in cale and "ORDER BY" in cale

	def hdsVarianteUnice(self, ascunse_gata=None):
		if getattr(self, "_hdsVarianteAsteapta", None) is not None:
			self._hdsAnuleazaVariante()
		root = self.root
		if self.instance is None or (ascunse_gata is None and not self.hdsListaDinLamedb(root)):
			return
		try:
			from Components import HdsVarianteCanal
		except ImportError:
			return

		def scoate(texte):
			# Moving to each hidden row emits selectionChanged twice per removal. The intermediate rows are not
			# user selections: only notify after the final cursor and the hidden-to-visible map are ready.
			filtrare_veche = getattr(self, "hdsFiltrareVariante", False)
			self.hdsFiltrareVariante = True
			try:
				# OPT1 (0.8.0): same rows removed in one pass, in C++ (eListboxServiceContent.hdsRemoveServices),
				# without moving the cursor row by row (receiver logs: interface thread held here up to 54 s);
				# without method (enigma2 older than Python), as before
				scoate_nativ = getattr(l, "hdsRemoveServices", None)
				ramase = texte
				if scoate_nativ is not None and not any("\n" in s for s in texte):
					try:
						scoate_nativ("\n".join(texte))
						ramase = ()
					except Exception as e:
						# old loop: a reference already removed is no longer found (setCurrent), so nothing removed twice
						print("[ServiceList] variantele, intr-o trecere: %s" % e)
				for s in ramase:
					r = eServiceReference(s)
					l.setCurrent(r)
					c = eServiceReference()
					l.getCurrent(c)
					if c.valid() and c == r:
						l.removeCurrent()
			finally:
				self.hdsFiltrareVariante = filtrare_veche

		try:
			l = self.l
			umplutura = []
			if ascunse_gata is None:
				lista = eServiceCenter.getInstance().list(root)
				texte = (lista.getContent("S", False) or []) if lista is not None else []
				# CSL1812A: services without a usable name (none, or a placeholder such as "." / ".1." on Astra 19.2E,
				# which sorts first) are removed like hidden variants; their references are read once per lamedb version
				try:
					from Components.HdsIndexCanale import texte_de_umplutura
					from Screens.ChannelSelection import service_types_tv, service_types_radio
					toate = "%s || %s ORDER BY name" % (service_types_tv, service_types_radio.split(":")[-1])
					fara = texte_de_umplutura(lambda: eServiceCenter.getInstance().list(eServiceReference(toate)).getContent("SN", False))
					if fara:
						umplutura = [s for s in texte if s in fara]
				except Exception as e:
					print("[ServiceList] numele de umplutura: %s" % e)
				try:
					cauta = getattr(HdsVarianteCanal, "ascunseGata", HdsVarianteCanal.ascunse)
					ascunse = cauta(texte)
				except HdsVarianteCanal.VarianteInLucru:
					if umplutura:
						scoate(umplutura)
						l.FillFinished()
					self._hdsAmanaVariante(texte)
					return
			else:
				ascunse = ascunse_gata
			if not ascunse and not umplutura:
				return
			scoase = set(umplutura)
			scoate(umplutura + [s for s in ascunse if s not in scoase])
			if ascunse:
				self.hdsAscunse = dict((s, eServiceReference(a)) for s, a in ascunse.items() if a)
			# cursor on the first row, as after a new fill (whoever opens the list then puts it where it needs to be)
			l.FillFinished()
		except Exception as e:
			print("[ServiceList] variantele: %s" % e)

	def _hdsAnuleazaVariante(self):
		self._hdsVarianteAsteapta = None
		ceas = getattr(self, "_hdsVarianteCeas", None)
		if ceas is not None:
			ceas.stop()

	def _hdsAmanaVariante(self, texte):
		if getattr(self, "_hdsVarianteCeas", None) is None:
			from enigma import eTimer
			self._hdsVarianteCeas = eTimer()
			self._hdsVarianteCeas.callback.append(self._hdsReiaVariante)
		self._hdsVarianteAsteapta = (self.root, self.instance, tuple(texte))
		self._hdsVarianteCeas.start(100, True)

	def _hdsReiaVariante(self):
		cerere = getattr(self, "_hdsVarianteAsteapta", None)
		self._hdsVarianteAsteapta = None
		if not cerere or self.instance is None or self.instance is not cerere[1] or self.root is not cerere[0]:
			return
		from Components import HdsVarianteCanal as V
		try:
			ascunse = V.ascunseGata(cerere[2])
		except V.VarianteInLucru:
			self._hdsAmanaVariante(cerere[2])
			return
		except Exception as eroare:
			print("[ServiceList] variantele: %s" % eroare)
			return
		curent = self.getCurrent()
		self.hdsVarianteUnice(ascunse_gata=ascunse)
		if curent is not None and curent.valid():
			self.setCurrent(curent)

	def hdsFaraVariante(self, refs):
		"""Channels of a block put from Python ("Satellites" list, ChannelSelection.hdsCanaleLoc) without hidden variants;
		their place is kept in hdsAscunse."""
		if getattr(self, "_hdsVarianteAsteapta", None) is not None:
			self._hdsAnuleazaVariante()
		if not refs:
			return refs
		try:
			from Components import HdsVarianteCanal
			sem = (HdsVarianteCanal.stare().versiune, id(HdsVarianteCanal._stiute()),
				HdsVarianteCanal._noteRezerva(), HdsVarianteCanal.toateVariantele(),
				HdsVarianteCanal._sem_lamedb(None)[1])
			memo = getattr(self, "_hdsFaraVarianteMemo", None)
			if memo is None:
				memo = self._hdsFaraVarianteMemo = {}
			vechi = memo.get(id(refs))
			if vechi is not None and vechi[0] is refs and vechi[1] == sem:
				self.hdsAscunse.update(vechi[3])
				return vechi[2]
			# VIT1412A: same list texts persist even when index not ready (VarianteInLucru OOM): on .133,
			# first minute after UI appears, each list open rebuilds toCompareString on 933 refs (HdsApelLent
			# 14.12 03:07:35, stack ServiceList hdsFaraVariante, "variants=100-360 ms" on open)
			tinute = getattr(self, "_hdsTexteMemo", None)
			if tinute is not None and tinute[0] is refs and len(tinute[1]) == len(refs):
				texte = tinute[1]
			else:
				texte = [r.toCompareString() for r in refs]
				self._hdsTexteMemo = (refs, texte)
			try:
				cauta = getattr(HdsVarianteCanal, "ascunseGata", HdsVarianteCanal.ascunse)
				ascunse = cauta(texte)
			except HdsVarianteCanal.VarianteInLucru:
				self._hdsAmanaVariante(texte)
				return refs
		except Exception as e:
			print("[ServiceList] variantele: %s" % e)
			return refs
		locuri = {s: eServiceReference(a) for s, a in ascunse.items() if a}
		self.hdsAscunse.update(locuri)
		rez = [r for r, s in zip(refs, texte) if s not in ascunse] if ascunse else refs
		if len(memo) >= 32:
			memo.clear()
		memo[id(refs)] = (refs, sem, rez, locuri)
		return rez

	def hdsAratat(self, ref):
		"""The row that holds the reference's place in the current list: shown variant, for a hidden one; otherwise ref."""
		if ref is None or not self.hdsAscunse:
			return ref
		try:
			return self.hdsAscunse.get(ref.toCompareString(), ref)
		except Exception:
			return ref

	def hdsFaraNume(self, ref):
		"""Reference from file for a row with translated name (hdsNumeleBuchetelor); others remain as they are."""
		numite = getattr(self, "hdsNumite", None)
		if numite and ref.getName() and ref.getPath() in numite:
			ref.setName("")
		return ref

	def setCurrent(self, ref):
		# a hidden variant (e.g., started alone by backup): cursor on the variant shown in its place
		ref = self.hdsAratat(ref)
		self.l.setCurrent(ref)
		# searched service is not in the list (e.g., current station, from another bouquet): cursor remained after the last row, and
		# the selection bar was drawn over the entire empty space below the stations; we put it on the first row
		if self.instance is not None and not self.getCurrent().valid():
			self.instance.moveSelectionTo(0)

	def getCurrent(self):
		r = eServiceReference()
		self.l.getCurrent(r)
		return self.hdsFaraNume(r)

	def hdsCurentAfisat(self):
		"""Selected row as drawn in the list (with translated bouquet name, hdsNumeleBuchetelor): for the
		selected row name panel. The rest of the code uses getCurrent (file reference)."""
		r = eServiceReference()
		self.l.getCurrent(r)
		return r

	def atBegin(self):
		return self.instance.atBegin()

	def atEnd(self):
		return self.instance.atEnd()

	def moveUp(self):
		self.instance.moveSelection(self.instance.moveUp)

	def moveDown(self):
		self.instance.moveSelection(self.instance.moveDown)

	def moveToChar(self, char):
		# TODO fill with life
		print("Next char: ")
		index = self.l.getNextBeginningWithChar(char)
		indexup = self.l.getNextBeginningWithChar(char.upper())
		if indexup != 0:
			if (index > indexup or index == 0):
				index = indexup

		self.instance.moveSelectionTo(index)
		print("Moving to character " + str(char))

	def moveToNextMarker(self):
		idx = self.l.getNextMarkerPos()
		self.instance.moveSelectionTo(idx)

	def moveToPrevMarker(self):
		idx = self.l.getPrevMarkerPos()
		self.instance.moveSelectionTo(idx)

	def moveToIndex(self, index):
		self.instance.moveSelectionTo(index)

	def getCurrentIndex(self):
		return self.instance.getCurrentIndex()

	GUI_WIDGET = eListbox
	
	def postWidgetCreate(self, instance):
		instance.setWrapAround(True)
		instance.setContent(self.l)
		instance.selectionChanged.get().append(self.selectionChanged)
		self.setMode(self.mode)
		self.hdsLeagaInregistrarile(True)
		self.hdsInregistrari()
		self.hdsLeagaTransmise(True)
		self.hdsTransmiseAcum()
		self.hdsLeagaDvbI(True)
		self.hdsNumeleBuchetelor()
		self.hdsNumeleFurnizorilor()
		self.hdsVarianteUnice()
		if hasattr(self.l, "addPiconPath"):
			from enigma import eTimer
			self.hdsSigleCeas = eTimer()
			self.hdsSigleCeas.callback.append(self.hdsSigleTic)
			self.hdsSigleRapide = 20
			self.hdsSigleCeas.start(100, False)
			self.hdsSigle()

	def preWidgetRemove(self, instance):
		if getattr(self, "_hdsSetariEpg", None):
			self._hdsDezleagaEpg()
		self._hdsOprestePasi()
		instance.setContent(None)
		instance.selectionChanged.get().remove(self.selectionChanged)
		self.hdsLeagaInregistrarile(False)
		self.hdsLeagaTransmise(False)
		self.hdsLeagaDvbI(False)
		self.hdsOpresteSigle()
		if hasattr(self.l, "setPiconResolver"):
			self.l.setPiconResolver(None)
		self.hdsSigleCai = False

	def destroy(self):
		if getattr(self, "_hdsSetariEpg", None):
			self._hdsDezleagaEpg()
		self.hdsOpresteSigle()
		GUIComponent.destroy(self)

	def onShow(self):
		GUIComponent.onShow(self)
		s = getattr(config, "hds_traducere", None)
		if getattr(s, "epg_lista", None) is not None and not getattr(self, "_hdsSetariEpg", None):
			self._hdsSetariEpg = s
			for element in (s.epg, s.epg_lista):
				element.addNotifier(self._hdsSchimbaEpg, initial_call=False)
			self._hdsSchimbaEpg()
		if self.instance is not None:
			self.setMode(self.mode)
		if self.hdsSigleCeas is not None:
			# Reopening does not change logos; invalidation comes from the resolver. SGL0712A: logo folders (only them, not the
			# index) are rechecked on the background thread, so a stick mounted after the first list is visible upon opening, like in
			# 0.7.9 (only when the last state had list logos enabled).
			stare = getattr(self, "hdsSigleStare", None)
			if stare and stare[0]:
				try:
					from Tools.PiconResolver import reverifica_dosare
				except ImportError:
					pass
				else:
					try:
						reverifica_dosare()
					except Exception as e:
						print("[ServiceList] dosarele siglelor: %s" % type(e).__name__)
			self.hdsSigleRapide = 20
			self.hdsSigleCeas.start(100, False)
			self.hdsSigle()

	def onHide(self):
		GUIComponent.onHide(self)
		if getattr(self, "_hdsSetariEpg", None):
			self._hdsDezleagaEpg()
		if self.hdsSigleCeas is not None:
			self.hdsSigleCeas.stop()

	def _hdsDezleagaEpg(self):
		s = self._hdsSetariEpg
		for element in (s.epg, s.epg_lista):
			element.removeNotifier(self._hdsSchimbaEpg)
		self._hdsSetariEpg = None
		self._hdsSchimbaEpg()

	def _hdsSchimbaEpg(self, element=None):
		s = self._hdsSetariEpg
		activ = bool(s and s.epg.value and s.epg_lista.value)
		if activ != getattr(self, "_hdsTitluri", False):
			self._hdsTitluri = activ
			if hasattr(self.l, "setEventTitleFunc"):
				self.l.setEventTitleFunc(self._hdsTitluEpg if activ else None)
			if s and self.instance is not None:
				self.instance.invalidate()

	def _hdsTitluEpg(self, titlu, cere=True):
		if not self.visible or not getattr(self, "_hdsTitluri", False):
			return titlu
		from Components import HdsTraducereEpg
		return HdsTraducereEpg.text("titlu", titlu, self, inlocuieste=False, cere=cere)

	def hdsTraducereEpg(self):
		if getattr(self, "_hdsTitluri", False) and self.visible and self.instance is not None:
			self.instance.invalidate()

	def getRoot(self):
		return self.root

	def getList(self):
		"""Row references, in displayed order, without changing the selection."""
		return self.l.getList()

	def getRootServices(self):
		serviceHandler = eServiceCenter.getInstance()
		list = serviceHandler.list(self.root)
		dest = [ ]
		if list is not None:
			while 1:
				s = list.getNext()
				if s.valid():
					dest.append(s.toString())
				else:
					break
		return dest

	def setNumberOffset(self, offset):
		self.l.setNumberOffset(offset)

	def setHideNumberMarker(self, value):
		# OE-Alliance: numbered marks hidden (True) or shown (moving); visible at the next list fill (setRoot).
		self.l.setHideNumberMarker(value)

	def setPlayableIgnoreService(self, ref):
		self.hdsSigleUltimulZap = time.monotonic()
		self.l.setIgnoreService(ref)

	def resetRoot(self):
		# HDSatelit: names from other images (RefreshBouquet): current bouquet re-read, with cursor in the same place.
		if self.root is None:
			return
		index = self.getCurrentIndex()
		self.setRoot(self.root, False)
		self.moveToIndex(index)

	def setRoot(self, root, justSet=False):
		self._hdsOprestePasi()
		if getattr(self, "_hdsVarianteAsteapta", None) is not None:
			self._hdsAnuleazaVariante()
		self._hdsRanduriSablon = {}
		self.root = root
		self.hdsAdaugate = []
		if hasattr(self.l, "invalidatePicons"):
			self.l.invalidatePicons()
		self.hdsAscunse = {}
		self.iconitaMarcaj(root)
		self.hdsInregistrari()
		self.l.setRoot(root, justSet)
		self.hdsSablonActualizeaza()
		if not justSet:
			self.l.sort()
			self.hdsNumeleBuchetelor()
			self.hdsNumeleFurnizorilor()
			self.hdsVarianteUnice()
		else:
			self.hdsNumite = set()
		self.hdsEticheteDvbI()
		self.hdsSemne()
		# Same root can come with different content (edited bouquet, reloaded bouquets): measured again.
		self.hdsColoanaCheie = None
		self.hdsColoanaInfo()
		if not justSet:
			self.selectionChanged()

	# LAN0112A: program column (setMode puts it in hdsColoana when 'Program on separate column' is Yes).
	hdsColoana = None
	hdsColoanaCheie = None

	def hdsNumeRadacina(self):
		"""Channel names in the open list, without folders and marks (those use the full row width)."""
		if self.root is None:
			return []
		lista = eServiceCenter.getInstance().list(self.root)
		rez = []
		for ref, nume in (lista.getContent("SN", True) if lista is not None else None) or []:
			try:
				if int(str(ref).split(":")[1]) & (eServiceReference.isMarker | eServiceReference.isDirectory):
					continue
			except (ValueError, IndexError):
				continue
			if nume:
				rez.append(nume)
		return rez

	def hdsColoanaInfo(self):
		"""Program column immediately after the longest name in the open list, measured with the name font, at most
		at 45% (Components/HdsListaSetari.coloanaProgram). Measured once per root and size."""
		if self.hdsColoana is None or not hasattr(self.l, "setInfoColumn"):
			return
		start, maxim, font, inaltime, scara = self.hdsColoana
		cheie = (self.root.toString() if self.root is not None else "", self.hdsColoana[:2], font.pointSize, inaltime, scara,
			HdsListaSetari.sigleContext("lista") if HdsListaSetari is not None else True)
		if cheie == self.hdsColoanaCheie:
			return
		self.hdsColoanaCheie = cheie
		x = maxim
		try:
			from enigma import eLabel, eSize
			# Logo position in the row, as in the core (listboxservice.cpp, celServiceName): slot + 8.
			sigla = 0
			if getattr(self.l, "setPiconsEnabled", None) is not None:
				try:
					from Tools.PiconResolver import sigle_pornite
					if sigle_pornite() and (HdsListaSetari is None or HdsListaSetari.sigleContext("lista")):
						sigla = min(96 * scara // 100, inaltime * 2 * scara // 100) + 8
				except ImportError:
					pass

			def masoara(text):
				return eLabel.calculateTextSize(font, text, eSize(4000, max(1, inaltime)), True).width()
			if HdsListaSetari is not None:
				x = HdsListaSetari.coloanaProgram(start + sigla, maxim, self.hdsNumeRadacina(), masoara, max(12, font.pointSize // 2))
		except Exception as e:
			print("[ServiceList] coloana emisiunii: %s" % e)
		self.hdsColoanaX = x
		self.l.setInfoColumn(x)

	# Marks on the right of the row (config.usage.hds_semne_lista): setting value -> core bits.
	SEMNE = {"ambele": 3, "codat": 1, "sursa": 2, "niciunul": 0}

	def hdsSemne(self):
		"""DVB row icons, by setting: $ for encrypted channels and source (Satelit, Cable, Terrestrial), drawn by
		the core when the row has no other label (lib/service/listboxservice.cpp, serviceMarks). At each new root: the
		core does not redraw if nothing has changed, and a changed setting takes effect at the next opening."""
		l = self.l
		if not hasattr(l, "setServiceMarks"):
			return
		try:
			semne = self.SEMNE.get(config.usage.hds_semne_lista.value, 3)
		except AttributeError:
			semne = 3
		# 0.7.5 (LCS, Ozgur): access system instead of $ (bit 4) and service type (bit 8), with the new core.
		if hasattr(l, "setServiceTypeLabels"):
			u = config.usage
			if semne & 1 and getattr(getattr(u, "hds_lista_criptare", None), "value", "semn") == "sistem":
				semne |= 4
			if getattr(getattr(u, "hds_lista_tip", None), "value", False):
				semne |= 8
			l.setServiceTypeLabels(_("SD"), _("HD"), _("UHD"), _("Radio"), _("Serviciu date"))
		if getattr(getattr(config.usage, "hds_lista_sursa_pictograme", None), "value", False):
			semne |= 16
		l.setServiceMarks(semne, "$", _("Satelit"), _("Cablu"), _("Terestru"))
		# Positions added by extensions: their label, after the channel address; here, so an extension installed now is visible without reboot.
		try:
			from Components.HdsLocuriLista import etichete
			for marcaj, eticheta in etichete():
				l.setPathLabel(marcaj, eticheta)
		except (ImportError, AttributeError) as e:
			print("[ServiceList] etichetele locurilor: %s" % e)

	def iconitaMarcaj(self, root):
		"""In DAB+ / DVB-T2 bouquets from satellite, marks are the assembly headers ("MUX DAB+: DR Deutschland") and are
		shown without the mark icon (paperclip); in other lists, the icon remains. An empty pixmap (gPixmapPtr()) is
		not drawn (listboxservice.cpp: if (pixmap))."""
		try:
			from Components.HdsCapLista import buchet_cu_capete
			fara = buchet_cu_capete(root.getPath() if root is not None else "")
		except Exception as e:
			print("[ServiceList] iconita marcajului: %s" % e)
			return
		if fara == self.marcajFaraIcon:
			return
		try:
			if fara:
				from enigma import gPixmapPtr
				self.l.setPixmap(self.l.picMarker, gPixmapPtr())
			elif self.picMarker:
				self.l.setPixmap(self.l.picMarker, self.picMarker)
			self.marcajFaraIcon = fara
		except Exception as e:
			print("[ServiceList] iconita marcajului: %s" % e)

	def removeCurrent(self):
		self.l.removeCurrent()

	def addService(self, service, beforeCurrent=False):
		self.l.addService(service, beforeCurrent)
		if service is not None and len(self.hdsAdaugate) < 20000:
			self.hdsAdaugate.append(service)

	def finishFill(self):
		self.l.FillFinished()
		self.l.sort()
		self.hdsEticheteDvbI()
		self.hdsSigle()

# stuff for multiple marks (edit mode / later multiepg)
	def clearMarks(self):
		self.l.initMarked()

	def isMarked(self, ref):
		return self.l.isMarked(ref)

	def addMarked(self, ref):
		self.l.addMarked(ref)

	def removeMarked(self, ref):
		self.l.removeMarked(ref)

	def getMarked(self):
		i = self.l
		i.markedQueryStart()
		ref = eServiceReference()
		marked = [ ]
		while i.markedQueryNext(ref) == 0:
			marked.append(self.hdsFaraNume(ref).toString())
			ref = eServiceReference()
		return marked

#just for movemode.. only one marked entry..
	def setCurrentMarked(self, state):
		self.l.setCurrentMarked(state)

	def setItemsPerPage(self):
		# API1 (0.8.0): names from OE-Alliance (in their new list, still without effect). For us, row height is determined by the
		# skin and list settings (setMode, HdsListaSetari); plugins wrapping it no longer crash.
		pass

	def setMode(self, mode):
		if hasattr(self.l, "setFallbackEnabled"):
			u = config.usage
			self.l.setFallbackEnabled(bool(getattr(getattr(u, "remote_fallback_enabled", None), "value", False)
				and getattr(getattr(u, "remote_fallback", None), "value", "")))
		self.mode = mode
		latime = self.instance.size().width()
		inaltime_lista = getattr(self, "hdsDimensiuneTema", (latime, None))[1]
		randuri = getattr(getattr(config.usage, "hds_randuri_lista", None), "value", "tema")
		aspect = getattr(getattr(config.usage, "hds_aspect_lista", None), "value", "obisnuit")
		doua = not getattr(self, "hdsCascada", False) and aspect in ("doua_randuri", "mare_doua_randuri", "mediu_doua_randuri")
		font_nume, font_info, font_numar = self.ServiceNameFont, self.ServiceInfoFont, self.ServiceNumberFont
		inaltime = self.ItemHeight
		if doua:
			# LAN0112A: 'Medium list, two rows' has a row height 1.5 times the skin row (more channels per page).
			inaltime = inaltime * 3 // 2 if aspect == "mediu_doua_randuri" else inaltime * 2
		# HDSatelit 0.7.5: text size (config.usage.hds_marime_text_lista), 10% per step relative to the skin: 100 for
		# "By skin", 70..200 for -3..+10.
		marime = getattr(getattr(config.usage, "hds_marime_text_lista", None), "value", "tema")
		try:
			procent = 100 if marime == "tema" else min(200, max(70, 100 + 10 * int(marime)))
		except ValueError:
			procent = 100
		u = config.usage

		# 0.7.5 (LCS, Ozgur email 6323): name, description, and progress bar with their size, separate from list text
		# (If list text = percentage above; otherwise 10% per step, 70..200).
		def _procent(nume):
			v = getattr(getattr(u, nume, None), "value", "text")
			if v in (None, "", "text"):
				return procent
			try:
				return min(200, max(70, 100 + 10 * int(v)))
			except (TypeError, ValueError):
				return procent
		p_nume, p_info, p_bara = _procent("hds_lista_marime_nume"), _procent("hds_lista_marime_info"), _procent("hds_lista_marime_bara")
		procente = (p_nume, p_info, procent)
		numere = mode != self.MODE_NORMAL and getattr(getattr(u, "hds_lista_numere", None), "value", True) is not False
		if randuri in tuple(str(n) for n in range(1, 41)):
			if inaltime_lista is None:
				inaltime_lista = self.instance.size().height()
			visible = int(randuri)
			if doua and max(procente) > 100:
				# Only enlarged, visible fields may reduce the requested channel count.
				# Invert the font limit below, rounding up for both lines.
				largest = max(font_nume.pointSize * p_nume if p_nume > 100 else 0,
					font_info.pointSize * p_info if p_info > 100 else 0,
					font_numar.pointSize * procent if numere and procent > 100 else 0) // 100
				if largest:
					min_height = 2 * (4 + (largest * 10 + 6) // 7)
					visible = max(1, min(visible, inaltime_lista // min_height))
			inaltime = max(1, inaltime_lista // visible)
			inaltime_lista = inaltime * visible
			# Allow room for accents and descenders.
			limita_font = max(1, ((inaltime // 2 if doua else inaltime) - 4) * 7 // 10)
			font_nume, font_info, font_numar = (gFont(f.family, max(1, min(f.pointSize * pr // 100, limita_font)))
				for f, pr in zip((font_nume, font_info, font_numar), procente))
		elif max(procente) != 100 or min(procente) != 100:
			# Rows by skin: row grows or shrinks with the largest text (and logo, which takes row height); list remains
			# within the skin border, with as many full rows as fit.
			inaltime = max(1, inaltime * max(procente) // 100)
			if inaltime_lista is None:
				inaltime_lista = self.instance.size().height()
			inaltime_lista = max(inaltime, inaltime_lista // inaltime * inaltime)
			font_nume, font_info, font_numar = (gFont(f.family, max(1, f.pointSize * pr // 100))
				for f, pr in zip((font_nume, font_info, font_numar), procente))
		if doua:
			if inaltime_lista is None:
				inaltime_lista = self.instance.size().height()
			inaltime = max(1, min(inaltime, inaltime_lista))
			inaltime_lista = max(inaltime, inaltime_lista // inaltime * inaltime)
			limita = max(1, (inaltime // 2 - 4) * 7 // 10)
			font_nume, font_info, font_numar = (gFont(f.family, min(f.pointSize, limita))
				for f in (font_nume, font_info, font_numar))
		self.hdsInaltimeCeruta = inaltime if randuri != "tema" else None
		if inaltime_lista is not None and self.instance.size().height() != inaltime_lista:
			from enigma import eSize
			self.instance.resize(eSize(latime, inaltime_lista))
		self.l.setItemHeight(inaltime)
		self.l.setVisualMode(eListboxServiceContent.visModeComplex)
		latime = self.instance.size().width()
		# 0.7.5 (LCS, tfrc LinuxSat 164126): Channel numbers No = no number column (core draws no
		# 0-wide space), name starts at edge; number kept for digit keys.
		# Number column still sufficient for operator numbers.
		nr = getattr(self, "hdsLatimeNumar", 50) if numere else 0
		if numere:
			# Even standard numbering can have four digits, for example on internet channels.
			nr = max(nr, 4 * font_numar.pointSize * 62 // 100 + 8)
		inceput = nr + 10 if numere else 0
		progres = config.usage.show_event_progress_in_servicelist.value
		dreapta = progres and getattr(getattr(u, "hds_progres_lista_pozitie", None),
			"value", "stanga") == "dreapta"
		# 0.7.5 (LCS, tfrc): program percentage instead of the bar, with the new core (setProgressPercent); its position: "100%" in the
		# description font.
		ca_procent = bool(progres and hasattr(self.l, "setProgressPercent") and getattr(getattr(u,
			"hds_lista_progres_forma", None), "value", "bara") == "procent")
		if hasattr(self.l, "setProgressPercent"):
			self.l.setProgressPercent(ca_procent)
		self.hdsCuloareProgres()
		self.hdsCuloareTitlu = -1
		if hasattr(u, "hds_lista_culoare_epg"):
			from Components.HdsAspectLista import culoareTitlu
			self.hdsCuloareTitlu = culoareTitlu(u.hds_lista_culoare_epg)
		if getattr(self, "hdsCascada", False) and self.hdsEcran:
			from Components.HdsAspectLista import culoriCascada
			screen = self.hdsEcran()
			if screen is not None:
				culoriCascada(screen, self.hdsCuloareTitlu)
		if hasattr(self.l, "setEventTitleColor"):
			self.l.setEventTitleColor(self.hdsCuloareTitlu)
		latime_bara = font_info.pointSize * 5 // 2 + 8 if ca_procent else 52 * p_bara // 100
		bara = min(latime_bara, max(0, latime - inceput - 10)) if progres else 0
		if hasattr(self.l, "setProgressbarHeight"):
			self.l.setProgressbarHeight(max(1, getattr(self, "hdsProgresInaltime", 6) * p_bara // 100))
		self.l.setElementPosition(self.l.celServiceEventProgressbar,
			eRect(latime - bara if dreapta else inceput, 0, bara, inaltime) if bara else eRect(inceput, 0, 0, 0))
		if mode != self.MODE_NORMAL:
			self.l.setElementFont(self.l.celServiceNumber, font_numar)
			self.l.setElementPosition(self.l.celServiceNumber, eRect(0, 0, nr, inaltime))
		centrat = getattr(getattr(u, "hds_lista_nume_centrat", None), "value", False)
		if hasattr(self.l, "setNameCentered"):
			self.l.setNameCentered(bool(centrat))
		self.l.setElementFont(self.l.celServiceName, font_nume)
		latime_nume = max(0, latime - inceput - (bara + 10 if dreapta else 0))
		self.l.setElementPosition(self.l.celServiceName, eRect(inceput, 0, latime_nume, inaltime))
		self.l.setElementFont(self.l.celServiceInfo, font_info)
		# 0.7.5 (LCS, Ozgur): logo and program column size, with the new core.
		scara_sigle = 100
		if hasattr(self.l, "setPiconScale"):
			marimi = {"mica": 70, "tema": 100, "mare": 130, "foarte_mare": 160}
			scara_sigle = marimi.get(getattr(getattr(u, "hds_lista_marime_sigle", None), "value", "tema"), 100)
			self.l.setPiconScale(scara_sigle)
		self.hdsColoana = None
		if hasattr(self.l, "setInfoColumn"):
			# Program at most from 45% of the name space (after the left bar, when present); 0 = immediately after the name.
			start = inceput + (bara + 10 if bara and not dreapta else 0)
			coloane = getattr(getattr(u, "hds_lista_coloane", None), "value", False)
			maxim = start + max(0, inceput + latime_nume - start) * 45 // 100
			if coloane:
				# LAN0112A: after the longest name of the open list, with the name font (hdsColoanaInfo, at each root).
				self.l.setInfoColumn(maxim)
				self.hdsColoana = (start, maxim, font_nume, inaltime, scara_sigle)
				self.hdsColoanaCheie = None
				self.hdsColoanaInfo()
			else:
				self.l.setInfoColumn(maxim if centrat else 0)
		self.hdsDouaRanduri = None
		if getattr(self, "hdsCascada", False):
			from Components.HdsAspectLista import sablonDouaRanduri
			self.hdsDouaRanduri = sablonDouaRanduri(latime, inaltime, (font_nume, font_info, font_numar), nr, False, compact=True)
		elif doua:
			from Components.HdsAspectLista import sablonDouaRanduri
			self.hdsDouaRanduri = sablonDouaRanduri(latime, inaltime,
				(font_nume, font_info, font_numar), nr, progres)
		self.hdsSablonActualizeaza()

	# Skin progress bar height (progressbarHeight; 6 = core list height, when the skin does not provide it).
	hdsProgresInaltime = 6

	# HDSatelit 0.7.4: row drawn after the skin's channel list template (Components/HdsServiceListSablon), only when the foreign
	# skin and its settings choose a style; otherwise (and with our skin) classic list, unchanged.
	hdsSablon = None
	hdsModSablon = "services"
	hdsSablonPermis = False
	hdsCuloareTitlu = -1

	def hdsSablonActualizeaza(self):
		if not hasattr(self.l, "setTemplateBuildFunc"):
			return False
		try:
			from Components.HdsServiceListSablon import sablonAles, SablonListaCanale, felulListei
			# Only the main channel list (ChannelSelection sets hdsSablonPermis); simple lists (channel selection from plugins,
			# guide, PiP) remain classic, as in the standard.
			element = getattr(self, "hdsDouaRanduri", None)
			if element is None:
				element, _ecran = sablonAles() if self.instance is not None and self.hdsSablonPermis else (None, None)
			if element is None:
				if self.hdsSablon is not None:
					self.hdsSablon = None
					self.l.setTemplateBuildFunc(None)
					self.setMode(self.mode)
				return False
			latime = self.instance.size().width()
			ceruta = getattr(self, "hdsInaltimeCeruta", None)
			if (self.hdsSablon is None or self.hdsSablon.element is not element or self.hdsSablon.latime != latime
				or self.hdsSablon.culoareTitlu != self.hdsCuloareTitlu
				or getattr(self, "hdsSablonInaltime", None) != ceruta):
				self.hdsSablon = SablonListaCanale(element, latime,
					None if getattr(self, "hdsDouaRanduri", None) is not None else getattr(self, "hdsScara", None),
					self.hdsCuloareTitlu)
				self.hdsSablonInaltime = ceruta
				if ceruta and getattr(self, "hdsDouaRanduri", None) is None:
					from Components.HdsAspectLista import potrivesteSablon
					potrivesteSablon(self.hdsSablon, ceruta)
				for i, f in enumerate(self.hdsSablon.fonturi):
					self.l.setTemplateFont(i, f)
			self.hdsModSablon = felulListei(getattr(self, "root", None))
			inaltime, _t = self.hdsSablon.mod(self.hdsModSablon)
			if inaltime:
				self.l.setItemHeight(inaltime)
			cheie = (self.hdsSablon, self.hdsModSablon, inaltime)
			if getattr(self, "_hdsSablonPublicat", None) != cheie:
				self._hdsRanduriSablon = {}
				self.l.setTemplateBuildFunc(self.hdsRandSablon)
				self._hdsSablonPublicat = cheie
			return True
		except Exception as e:
			print("[ServiceList] lista dupa sablon: %s" % e)
			self.hdsSablon = None
			self.l.setTemplateBuildFunc(None)
			return False

	def hdsRandSablon(self, ref, steaguri, numar):
		if getattr(self, "_hdsTitluri", False):
			rand = self.hdsSablon.rand(self.hdsModSablon, ref, steaguri, numar, traduce=self._hdsTitluEpg)
		else:
			rand = self.hdsSablon.rand(self.hdsModSablon, ref, steaguri, numar)
		memo = getattr(self, "_hdsRanduriSablon", None)
		if memo is None:
			memo = self._hdsRanduriSablon = {}
		cheie = ref.toString()
		memo.pop(cheie, None)
		memo[cheie] = (ref, steaguri, numar, rand)
		limita = max(2, self.instance.getItemsPerPage() * 2) if self.instance is not None else 64
		while len(memo) > limita:
			memo.pop(next(iter(memo)))
		return rand

	def hdsActualizeazaRanduriSablon(self):
		"""Dynamic data does not change list geometry or content."""
		sablon, root = self.hdsSablon, self.root
		memo = getattr(self, "_hdsRanduriSablon", {})
		for cheie, (ref, steaguri, numar, vechi) in list(memo.items()):
			try:
				# The memo may contain rows from the previous page. Only paint may queue work.
				if getattr(self, "_hdsTitluri", False):
					nou = sablon.rand(self.hdsModSablon, ref, steaguri, numar, traduce=lambda t: self._hdsTitluEpg(t, False))
				else:
					nou = sablon.rand(self.hdsModSablon, ref, steaguri, numar)
			except Exception as e:
				print("[ServiceList] actualizarea randului: %s" % type(e).__name__)
				continue
			if self.hdsSablon is not sablon or self.root is not root or memo is not getattr(self, "_hdsRanduriSablon", None):
				return
			if nou != vechi:
				memo[cheie] = (ref, steaguri, numar, nou)
				self.l.invalidateService(ref)

	# HDSatelit: operator numbers in a cable network list (Components/HdsRetele.py, Screens/ChannelSelection.py
	# hdsUmpleRetea): in the number column, each channel has the number given by the operator (23 = TVR 1, with its
	# gaps), not the row position (lib/service/listboxservice.cpp, setRefNumber). Other lists remain with row numbering.
	HDS_LATIME_NUMAR = 50

	def hdsNumereOperator(self, numere):
		"""Numbers: [(reference, number)] for the current list, or None (other list: row numbering). ->
		True if the core can show them."""
		l = self.l
		if not hasattr(l, "setRefNumber"):
			return False
		l.clearRefNumbers()
		latime = self.HDS_LATIME_NUMAR
		if numere:
			for ref, numar in numere:
				l.setRefNumber(ref, int(numar))
			cifre = len(str(max(int(n) for _r, n in numere)))
			try:
				marime = int(self.ServiceNumberFont.pointSize)
			except Exception:
				marime = 28
			latime = max(latime, cifre * marime * 62 // 100 + 8)
		if latime != getattr(self, "hdsLatimeNumar", self.HDS_LATIME_NUMAR):
			self.hdsLatimeNumar = latime
			if getattr(self, "mode", None) is not None and self.mode != self.MODE_NORMAL and self.instance is not None:
				self.setMode(self.mode)
		return True

def refreshServiceList(configElement=None):
	"""Name requested by plugins: channel list is rebuilt."""
	from Screens.InfoBar import InfoBar
	if InfoBar.instance is not None and InfoBar.instance.servicelist:
		InfoBar.instance.servicelist.setMode()


class PiconLoader:
	# Name requested at import; logos are searched via the image's existing mechanism.
	def getPicon(self, service):
		from Tools.PiconResolver import getPiconName, sigle_pornite
		if not sigle_pornite() or (HdsListaSetari is not None and not HdsListaSetari.sigleContext("lista")):
			return None
		cale = getPiconName(service)
		return LoadPixmap(path=cale, cached=True) if cale else None

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['ServiceList.setMode', 'ServiceList.hdsSigle'])
