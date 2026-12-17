# Modificat de moneasoftware.com si hdsatelit.com, 2026
from .HTMLComponent import HTMLComponent
from .GUIComponent import GUIComponent
from skin import parseColor, parseFont, skinWarning

from enigma import eListboxServiceContent, eListbox, eServiceCenter, eServiceReference, gFont, eRect
from Tools.LoadPixmap import LoadPixmap

from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN

from Components.config import config
# 0.7.5 (LCS): setarile noi ale listei (numerele, marimile separate, procentul, siglele, sistemul de acces, tipul, coloanele)
try:
	from Components import HdsListaSetari
except ImportError as e:
	HdsListaSetari = None
	print("[ServiceList] HdsListaSetari: %s" % e)

import os
import time


def N_(text):
	"""Marcaj pentru xgettext (--keyword=N_), fara efect: textul se traduce la folosire."""
	return text

# semnul canalelor transmise acum in retea (Components/HdsTransmisie.py), pictograma din skin
PICTOGRAMA_TRANSMIS = "liste/transmis.png"


def hds_fisier_buchet(cale):
	"""Numele fisierului din calea unui dosar de buchet (FROM BOUQUET "userbouquet.x.tv" ...), sau ""."""
	cale = cale or ""
	if 'FROM BOUQUET "' not in cale:
		return ""
	return cale.split('FROM BOUQUET "', 1)[1].split('"', 1)[0]


def _cauta_sigla_lista(sref, nume):
	if HdsListaSetari is not None and not HdsListaSetari.sigleContext("lista"):
		return ""
	from Tools.PiconResolver import cauta_sigla_fundal as cauta_sigla
	gasita = cauta_sigla(sref, nume=nume or None)
	# 0.7.5 (LCS, tfrc LinuxSat 164126): cu Siglă pentru canalele fără siglă pornita, randul fara sigla primeste sigla
	# lipsei, deci acelasi loc ca celelalte, iar numele sta in rand cu ele (nucleul lasa locul numai cand are o imagine)
	if not gasita and HdsListaSetari is not None:
		gasita = HdsListaSetari.sigla_implicita(sref)
	return gasita


def refs_inregistrate(nav=None):
	"""Canalele care se inregistreaza acum, ca texte de referinta, sortate: inregistrarile programate si cele pornite
	cu REC care merg (RecordTimer, starea 'ruleaza'), fara cele numai de pornit canalul (justplay). () fara navigare."""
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


class ServiceList(HTMLComponent, GUIComponent):
	MODE_NORMAL = 0
	MODE_FAVOURITES = 1

	def __init__(self, serviceList=None):
		# serviceList: ecranul listei de canale care o tine; pluginurile straine il dau (ServiceList(self)), lista noastra nu-l foloseste
		GUIComponent.__init__(self)
		self.l = eListboxServiceContent()
		# OE-Alliance: semnele numerotate nu se vad in lista (se numara); config.usage.hide_number_markers, Da din fabrica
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

		# eticheta din dreapta randului la posturile DAB+ / DVB-T2 din satelit, dupa calea lor (Components/HdsCapLista.py)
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
		# canalele care se inregistreaza acum, cum le stie nucleul listei (hdsInregistrari)
		self.hdsInregistrate = ()
		self.hdsCeasInregistrari = None
		# canalele transmise acum in retea, cum le stie nucleul listei (hdsTransmiseAcum): semnul din dreapta randului
		self.hdsTransmise = ()
		# etichetele DVB-I ale randurilor (hdsEticheteDvbI): ce s-a dat ultima oara nucleului listei, si randurile puse cu
		# addService peste radacina (lista "Sateliti" pe grupe le pune asa, nu prin radacina)
		self.hdsEticheteDate = {}
		self.hdsAdaugate = []
		# drumurile buchetelor aratate in lista tuturor buchetelor cu numele tradus (hdsNumeleBuchetelor)
		self.hdsNumite = set()
		self.hdsSigleCeas = None
		self.hdsSigleStare = None
		self.hdsSigleRapide = 0
		self.hdsSigleReverifica = 0.0
		self.hdsCuloriProgresTema = {}
		self.hdsSigleCai = False
		if HdsListaSetari is not None:
			HdsListaSetari.inregistreazaListaSigle(self)
		# ecranul listei de canale al imaginii (weakref), pus de Screens/ChannelSelection.py: da randurile in plus ale
		# listei buchetelor (hdsRanduriBuchete); fara el (alte ecrane cu ServiceList) lista buchetelor e cea din fisier
		self.hdsEcran = None
		# variantele aceluiasi canal pe acelasi satelit scoase din lista de acum (hdsVarianteUnice, hdsFaraVariante):
		# referinta ascunsa (toCompareString) -> referinta aratata in locul ei, pentru setCurrent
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
	# culoarea canalelor care se inregistreaza acum (numarul si numele, pe randurile nealese): numai cu nucleul care o
	# deseneaza; cu unul mai vechi atributul ramane in ATRIBUTE_NEDESENATE, primit fara efect
	if hasattr(eListboxServiceContent, "serviceRecorded"):
		COLOR_ATTRIBUTES["colorServiceRecorded"] = eListboxServiceContent.serviceRecorded
		COLOR_ATTRIBUTES["colorServiceRecording"] = eListboxServiceContent.serviceRecorded
	# semnul canalelor transmise acum (textul lui, pe randurile nealese si pe cel ales): numai cu nucleul care il deseneaza
	if hasattr(eListboxServiceContent, "serviceStreamed"):
		COLOR_ATTRIBUTES["colorServiceStreamed"] = eListboxServiceContent.serviceStreamed
		COLOR_ATTRIBUTES["colorServiceStreamedSelected"] = eListboxServiceContent.serviceStreamedSelected
	# culorile canalelor venite printr-un receptor de rezerva (tuner fallback): numai cu un nucleu care le deseneaza;
	# altfel raman in ATRIBUTE_NEDESENATE (THM0512A)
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
			# pastrata pentru marimea textului din lista (setMode, config.usage.hds_marime_text_lista)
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
		"""Aceeasi culoare pentru bara si procent; tema ramane alegerea din fabrica."""
		aleasa = getattr(getattr(config.usage, "hds_lista_culoare_progres", None), "value", "tema")
		if aleasa not in ("tema", "fca311", "ffffff", "4fd18b", "9fb4ff", "ff6b5e", "f1c40f"):
			aleasa = "tema"
		for atribut in ("colorEventProgressbar", "colorEventProgressbarSelected"):
			culoare = self.hdsCuloriProgresTema.get(atribut)
			if aleasa != "tema":
				culoare = parseColor("#00" + aleasa)
			if culoare is not None:
				self.l.setColor(self.COLOR_ATTRIBUTES[atribut], culoare)

	# atribute ale skinurilor facute pentru mai multe imagini, pe care lista de aici nu le deseneaza: se primesc fara
	# efect (eListbox nu le are; ajunse la el, jurnalul ar scrie 'attribute ... is not supported yet').
	# colorServiceRecorded ajunge aici numai cu un nucleu fara eListboxServiceContent.serviceRecorded (vezi mai sus).
	# THM0512A (Obsidian-FHD pe 87d60ab6, 06.12.2026): atributele de lista ale temelor facute pentru mai multe imagini, pe
	# care lista de aici inca nu le aseaza (marginile, spatiul dintre coloane, latimea barei si a procentului, randul pe
	# doua randuri si chenarul lui, golul dintre randuri, marginea randurilor de separare) si culorile Fallback fara
	# nucleul care le stie: primite fara efect, ca jurnalul sa nu le mai scrie la fiecare deschidere a listei.
	ATRIBUTE_NEDESENATE = frozenset(("colorServiceRecorded", "colorServiceStreamed", "colorServiceStreamedSelected",
		"picServiceStreamed", "itemsDistances", "fieldMargins", "nonplayableMargins", "progressBarWidth",
		"progressPercentWidth", "sidesMargin", "itemHeightTwoLine", "selectionPixmapLarge", "colorFallbackItem",
		"colorServiceSelectedFallback", "colorServiceDescriptionFallback", "colorServiceDescriptionSelectedFallback"))

	# ---- canalele care se inregistreaza acum
	def hdsInregistrari(self):
		"""Da listei canalele care se inregistreaza acum (refs_inregistrate); lista le scrie numele in culoarea
		colorServiceRecorded si se redeseneaza numai cand multimea s-a schimbat. Fara nucleul care le stie
		(addRecorded), nimic."""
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
		"""Un eveniment al unei inregistrari (navigarea, record_event): pornire, oprire, acord. Starea temporizatorului
		trece pe 'ruleaza' abia dupa ce inregistrarea a pornit, deci multimea se reface putin mai tarziu."""
		try:
			if self.hdsCeasInregistrari is None:
				from enigma import eTimer
				self.hdsCeasInregistrari = eTimer()
				self.hdsCeasInregistrari.callback.append(self.hdsInregistrari)
			self.hdsCeasInregistrari.start(1000, True)
		except Exception as e:
			print("[ServiceList] inregistrarile: %s" % e)

	def hdsLeagaInregistrarile(self, leaga):
		"""Asculta (leaga True) sau nu mai asculta evenimentele inregistrarilor."""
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

	# ---- canalele transmise acum in retea (Components/HdsTransmisie.py, LISTA DE CANALE SI SEMNUL)
	def hdsPictogramaTransmis(self, cale):
		"""Pictograma semnului (picStreamed), daca nucleul o stie si fisierul exista."""
		l = self.l
		if not hasattr(l, "picStreamed") or not cale or not os.path.isfile(cale):
			return
		pic = LoadPixmap(cale)
		if pic:
			l.setPixmap(l.picStreamed, pic)

	def hdsTransmiseAcum(self):
		"""Da listei canalele transmise acum (Manager.transmise: aceleasi inregistrari care cedeaza la zap); lista se
		redeseneaza numai cand multimea s-a schimbat. Fara nucleul care le stie (addStreamed), nimic."""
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

	# ---- DVB-I: "DVB-I" pe canalul de satelit care are si varianta de internet, iar in buchetul DVB-I
	# starea canalului incercat din casa ("oprit in tara ta", "adresa moarta", "nu raspunde"). Datele vin din
	# Components/HdsDvbIDate (scrise de pluginul DVB-I); nucleul listei le deseneaza ca eticheta de la capatul randului
	# (setRefLabel, lib/service/listboxservice.cpp). Fara nucleul care le stie, nimic.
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
		"""Cel mult 32 intrari sau 8 ms intre doua reveniri la bucla interfetei."""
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
		"""Importul si citirea starii sunt pure; o singura citire activa pe lista."""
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
		# canalele de internet care n-au pornit ultima data (Components/HdsIptvSurse.py, un fisier mic): numai in buchete
		# plus timpul de pornire al celor care merg si ce trimit de fapt canalele „4K” verificate (0.7.5, fiecare cu Da/Nu)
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
				elif s.type == 4097 and semne and I.eNefunctional(s.getPath(), semne=semne):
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
						# DVI2: oprit pentru tara, cu tara listei cand se stie ("merge doar în Germania")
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
		"""Afla (leaga True) sau nu mai afla cand pluginul DVB-I a scris date noi (reincarcare, incercari)."""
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
		"""Afla (leaga True) sau nu mai afla cand pornesc si se opresc transmisiile."""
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
		# scara ecranului (resolution= al temei), pentru lista desenata dupa sablon (hdsSablonActualizeaza)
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
		"""Piconurile locale din randuri; numai viewportul cere sigle IPTV pe worker."""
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
			# SGL0712A: si indexul din memorie (sigle cu nume scrise altfel, gata pe receptoarele mici abia dupa ~10 s): cand e
			# publicat, randurile ramase fara sigla se cer iar si il gasesc, fara sa astepte o mutare sau o schimbare de canal
			try:
				from Tools.PiconResolver import revizie_index
				index = revizie_index()
			except ImportError:
				index = 0
			stare = (pornite, generatie_sigle(), S.generatie(), revizie_fundal(), index)
			acum = time.monotonic()
			# Si lipsurile raman in memoria nativa. O data pe minut le cerem iar resolverului:
			# TTL-ul sau reciteste in fundal si siglele puse pe disc fara notificare.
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
		"""Numai ticurile consuma fereastra rapida; un callback intarziat nu reinvie lista."""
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

	# ---- buchetul Favorite in lista tuturor buchetelor: numele lui implicit din fisier ("Favourites (TV)", textul
	# englezesc pus de enigma2) se arata tradus, ca in titlul listei (ChannelSelection.getServiceName: "Favorite").
	# Fisierul buchetului ramane neatins. Randul primeste o referinta cu acelasi drum si cu nume: pentru o referinta de
	# buchet cu nume, eServiceFactoryDVB::info da numele referintei (eStaticServiceDVBInformation), nu #NAME din fisier.
	# Spre restul codului (getCurrent, getMarked) iese referinta din fisier, fara nume.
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
			# randurile in plus ale listei buchetelor de pe receptor (Screens/ChannelSelection.py, hdsRanduriBuchete):
			# listele retelelor, apoi grupele listei (Toate canalele, După satelit, După furnizor)
			slab = getattr(self, "hdsEcran", None)
			ecran = slab() if slab is not None else None
			in_plus = ecran.hdsRanduriBuchete(root) if ecran is not None else []
			# cu "Afișează IPTV și alte liste în Buchete" = Nu, radacina IPTV si radacinile locurilor extensiilor din
			# "Sateliți" nu se arata aici (Screens/ChannelSelection.py, hdsBucheteAscunse); cu Da (din fabrica) se arata, ca dosare
			ascunse_de = getattr(ecran, "hdsBucheteAscunse", None)
			fisiere_ascunse = ascunse_de(root) if ascunse_de is not None else ()
			ascunse = set(i for i, s in enumerate(randuri)
				if fisiere_ascunse and s.flags & eServiceReference.isDirectory and hds_fisier_buchet(s.getPath()) in fisiere_ascunse)
			if not numite and not in_plus and not ascunse:
				return
			acum = self.getCurrent()
			# ca la listele facute din Python (ChannelSelection: setRoot(..., True), addService, FillFinished)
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
				# dupa sortare: "Transponder curent" (dosarul "(channelID ==") PRIMUL, inaintea buchetelor (sort() a dus
				# cursorul pe primul rand, deci addService(..., True) il pune inaintea lui; tfrc, LinuxSat 164122 #970392);
				# celelalte randuri in plus (listele retelelor) raman la coada, in ordinea lor
				for s in in_plus:
					self.l.addService(s, "(channelID ==" in (s.getPath() or ""))
				self.l.FillFinished()
			if acum.valid():
				self.l.setCurrent(acum)
		except Exception as e:
			print("[ServiceList] numele buchetelor: %s" % e)

	# ---- lista "Furnizor": grupele facute de scanare din transponder ("DVB-S2 8PSK 11250H 51.5°E") se arata dupa
	# operatorul transponderului sau ca "Satelit 51,5°E, 11250 H", grupa nucleului fara furnizor ("Unknown") ca "Fără
	# furnizor" (Components/HdsFurnizori.py), apoi lista se sorteaza pentru om: furnizorii dupa nume, transponderele de la
	# vest la est, la urma cele fara furnizor. Numai numele randului: drumul lui ((provider == "...")) ramane al nucleului.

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
			# cursorul pe primul rand (FillFinished), ca la o lista noua; intoarcerea dintr-un furnizor il pune apoi pe el
			acum = self.getCurrent()
			self.l.setRoot(root, True)
			for _cheie, s in randuri:
				self.l.addService(s)
			self.l.FillFinished()
			if acum is not None and acum.valid():
				self.l.setCurrent(acum)
		except Exception as e:
			print("[ServiceList] numele furnizorilor: %s" % e)

	# ---- variantele aceluiasi canal pe acelasi satelit (Components/HdsVarianteCanal.py): in listele facute din lamedb
	# (Toate, un satelit, un furnizor, canalele noi, transponderul de acum) se arata o singura varianta; celelalte se scot
	# numai din lista din memorie, iar hdsAscunse tine locul lor (setCurrent pe o varianta ascunsa pune cursorul pe cea
	# aratata). Buchetele (si numerele lor) raman cum le-a facut omul.

	def hdsListaDinLamedb(self, root):
		"""root e o lista de canale facuta de nucleu din lamedb (nu un buchet, nu lista satelitilor sau a furnizorilor)."""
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
		try:
			if ascunse_gata is None:
				lista = eServiceCenter.getInstance().list(root)
				texte = (lista.getContent("S", False) or []) if lista is not None else []
				try:
					cauta = getattr(HdsVarianteCanal, "ascunseGata", HdsVarianteCanal.ascunse)
					ascunse = cauta(texte)
				except HdsVarianteCanal.VarianteInLucru:
					self._hdsAmanaVariante(texte)
					return
			else:
				ascunse = ascunse_gata
			if not ascunse:
				return
			l = self.l
			# Moving to each hidden row emits selectionChanged twice per removal. The intermediate rows are not
			# user selections: only notify after the final cursor and the hidden-to-visible map are ready.
			filtrare_veche = getattr(self, "hdsFiltrareVariante", False)
			self.hdsFiltrareVariante = True
			try:
				# OPT1 (0.8.0): aceleasi randuri scoase dintr-o trecere, in C++ (eListboxServiceContent.hdsRemoveServices),
				# fara mutarea cursorului rand cu rand (jurnalele receptoarelor: firul interfetei tinut aici pana la 54 s);
				# fara metoda (enigma2 mai vechi decat Python-ul), ca inainte
				scoate = getattr(l, "hdsRemoveServices", None)
				ascunse_ramase = ascunse
				if scoate is not None and not any("\n" in s for s in ascunse):
					try:
						scoate("\n".join(ascunse))
						ascunse_ramase = ()
					except Exception as e:
						# bucla veche: o referinta deja scoasa nu mai e gasita (setCurrent), deci nimic scos de doua ori
						print("[ServiceList] variantele, intr-o trecere: %s" % e)
				for s in ascunse_ramase:
					r = eServiceReference(s)
					l.setCurrent(r)
					c = eServiceReference()
					l.getCurrent(c)
					if c.valid() and c == r:
						l.removeCurrent()
			finally:
				self.hdsFiltrareVariante = filtrare_veche
			self.hdsAscunse = dict((s, eServiceReference(a)) for s, a in ascunse.items() if a)
			# cursorul pe primul rand, ca dupa o umplere noua (cine deschide lista il pune apoi unde trebuie)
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
		"""Canalele unui bloc pus din Python (lista "Sateliți", ChannelSelection.hdsCanaleLoc) fara variantele ascunse;
		locul lor se tine in hdsAscunse."""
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
			texte = [r.toCompareString() for r in refs]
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
		"""Randul care tine locul referintei in lista de acum: varianta aratata, pentru una ascunsa; altfel ref."""
		if ref is None or not self.hdsAscunse:
			return ref
		try:
			return self.hdsAscunse.get(ref.toCompareString(), ref)
		except Exception:
			return ref

	def hdsFaraNume(self, ref):
		"""Referinta din fisier pentru un rand cu numele tradus (hdsNumeleBuchetelor); celelalte raman cum sunt."""
		numite = getattr(self, "hdsNumite", None)
		if numite and ref.getName() and ref.getPath() in numite:
			ref.setName("")
		return ref

	def setCurrent(self, ref):
		# o varianta ascunsa (de pilda pornita singura de rezerva): cursorul pe varianta aratata in locul ei
		ref = self.hdsAratat(ref)
		self.l.setCurrent(ref)
		# serviciul cautat nu e in lista (de pilda postul de acum, din alt buchet): cursorul ramanea dupa ultimul rand,
		# iar bara de selectie se desena peste tot locul gol de sub posturi; il punem pe primul rand
		if self.instance is not None and not self.getCurrent().valid():
			self.instance.moveSelectionTo(0)

	def getCurrent(self):
		r = eServiceReference()
		self.l.getCurrent(r)
		return self.hdsFaraNume(r)

	def hdsCurentAfisat(self):
		"""Randul ales cum e desenat in lista (cu numele tradus al buchetului Favorite, hdsNumeleBuchetelor): pentru
		panoul cu numele randului ales. Restul codului foloseste getCurrent (referinta din fisier)."""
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
		self.hdsOpresteSigle()
		GUIComponent.destroy(self)

	def onShow(self):
		GUIComponent.onShow(self)
		if self.instance is not None:
			self.setMode(self.mode)
		if self.hdsSigleCeas is not None:
			# Redeschiderea nu schimba siglele; invalidarea vine de la resolver. SGL0712A: dosarele de sigle (numai ele, nu
			# indexul) se reverifica pe firul de fundal, ca un stick montat dupa prima lista sa se vada la deschidere, ca in 0.7.9
			# (numai cand ultima stare avea siglele listei pornite)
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
		if self.hdsSigleCeas is not None:
			self.hdsSigleCeas.stop()

	def getRoot(self):
		return self.root

	def getList(self):
		"""Referintele randurilor, in ordinea afisata, fara schimbarea selectiei."""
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
		# OE-Alliance: semnele numerotate ascunse (True) sau aratate (mutarea); se vede la urmatoarea umplere a listei (setRoot)
		self.l.setHideNumberMarker(value)

	def setPlayableIgnoreService(self, ref):
		self.hdsSigleUltimulZap = time.monotonic()
		self.l.setIgnoreService(ref)

	def resetRoot(self):
		# HDSatelit: numele din alte imagini (RefreshBouquet): buchetul de acum citit din nou, cu cursorul pe acelasi loc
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
		# aceeasi radacina poate veni cu alt continut (buchet editat, buchete reincarcate): se masoara din nou
		self.hdsColoanaCheie = None
		self.hdsColoanaInfo()
		if not justSet:
			self.selectionChanged()

	# LAN0112A: coloana emisiunii (setMode o pune in hdsColoana cand 'Program pe coloana separata' e Da)
	hdsColoana = None
	hdsColoanaCheie = None

	def hdsNumeRadacina(self):
		"""Numele canalelor din lista deschisa, fara dosare si marcaje (acelea folosesc toata latimea randului)."""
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
		"""Coloana emisiunii imediat dupa cel mai lung nume al listei deschise, masurat cu fontul numelui, cel mult la 45%
		(Components/HdsListaSetari.coloanaProgram). Se masoara o data pe radacina si pe marime."""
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
			# locul siglei din rand, ca in nucleu (listboxservice.cpp, celServiceName): slot + 8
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

	# semnele din dreapta randului (config.usage.hds_semne_lista): valoarea setarii -> bitii nucleului
	SEMNE = {"ambele": 3, "codat": 1, "sursa": 2, "niciunul": 0}

	def hdsSemne(self):
		"""Semnele randurilor DVB, dupa setare: $ la canalele codate si sursa (Satelit, Cablu, Terestru), desenate de
		nucleu cand randul n-are alta eticheta (lib/service/listboxservice.cpp, serviceMarks). La fiecare radacina noua:
		nucleul nu redeseneaza daca nimic nu s-a schimbat, iar o setare schimbata intra la urmatoarea deschidere."""
		l = self.l
		if not hasattr(l, "setServiceMarks"):
			return
		try:
			semne = self.SEMNE.get(config.usage.hds_semne_lista.value, 3)
		except AttributeError:
			semne = 3
		# 0.7.5 (LCS, Ozgur): sistemul de acces in locul lui $ (bitul 4) si tipul serviciului (bitul 8), cu nucleul nou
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
		# locurile adaugate de extensii: eticheta lor, dupa adresa canalului; aici, ca o extensie instalata acum sa se vada fara repornire
		try:
			from Components.HdsLocuriLista import etichete
			for marcaj, eticheta in etichete():
				l.setPathLabel(marcaj, eticheta)
		except (ImportError, AttributeError) as e:
			print("[ServiceList] etichetele locurilor: %s" % e)

	def iconitaMarcaj(self, root):
		"""In buchetele DAB+ / DVB-T2 din satelit marcajele sunt capetele ansamblurilor („MUX DAB+: DR Deutschland”) si
		se arata fara iconita marcajului (agrafa); in celelalte liste iconita ramane. Un pixmap gol (gPixmapPtr()) nu se
		deseneaza (listboxservice.cpp: if (pixmap))."""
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
		# API1 (0.8.0): numele din OE-Alliance (in lista lor noua, tot fara efect). La noi inaltimea randului o dau tema si
		# setarile listei (setMode, HdsListaSetari); pluginurile care o invelesc nu mai cad.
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
			# LAN0112A: 'Lista medie, două rânduri' are randul de 1,5 ori randul temei (mai multe canale pe pagina)
			inaltime = inaltime * 3 // 2 if aspect == "mediu_doua_randuri" else inaltime * 2
		# HDSatelit 0.7.5: marimea textului (config.usage.hds_marime_text_lista), 10% pe pas fata de tema: 100 la
		# „După temă”, 70..200 la -3..+10
		marime = getattr(getattr(config.usage, "hds_marime_text_lista", None), "value", "tema")
		try:
			procent = 100 if marime == "tema" else min(200, max(70, 100 + 10 * int(marime)))
		except ValueError:
			procent = 100
		u = config.usage

		# 0.7.5 (LCS, Ozgur e-mailul 6323): numele, descrierea si bara de progres cu marimea lor, separat de textul listei
		# (Ca textul listei = procentul de mai sus; altfel 10% pe pas, 70..200)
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
		if randuri in tuple(str(n) for n in range(1, 41)):
			if inaltime_lista is None:
				inaltime_lista = self.instance.size().height()
			inaltime = max(1, inaltime_lista // int(randuri))
			inaltime_lista = inaltime * int(randuri)
			# Loc pentru accente si literele care coboara sub rand, inclusiv chirilice.
			limita_font = max(1, ((inaltime // 2 if doua else inaltime) - 4) * 7 // 10)
			# randul e dat de numarul ales: textul creste numai cat incape in el
			font_nume, font_info, font_numar = (gFont(f.family, max(1, min(f.pointSize * pr // 100, limita_font)))
				for f, pr in zip((font_nume, font_info, font_numar), procente))
		elif max(procente) != 100 or min(procente) != 100:
			# randurile dupa tema: randul creste sau scade cu textul cel mai mare (si sigla, care ia inaltimea randului);
			# lista ramane in chenarul temei, cu cate randuri intregi incap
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
		# 0.7.5 (LCS, tfrc LinuxSat 164126): Numerele canalelor Nu = fara coloana numarului (nucleul nu deseneaza un loc de
		# latime 0), numele incepe la margine; numarul ramane pentru tastele cu cifre
		numere = mode != self.MODE_NORMAL and getattr(getattr(u, "hds_lista_numere", None), "value", True) is not False
		# Coloana numarului ramane suficienta si pentru numerele operatorului.
		nr = getattr(self, "hdsLatimeNumar", 50) if numere else 0
		if numere:
			# Si numerotarea obisnuita poate avea patru cifre, de pilda la canalele de internet.
			nr = max(nr, 4 * font_numar.pointSize * 62 // 100 + 8)
		inceput = nr + 10 if numere else 0
		progres = config.usage.show_event_progress_in_servicelist.value
		dreapta = progres and getattr(getattr(u, "hds_progres_lista_pozitie", None),
			"value", "stanga") == "dreapta"
		# 0.7.5 (LCS, tfrc): procentul emisiunii in locul barei, cu nucleul nou (setProgressPercent); locul lui: "100%" in
		# fontul descrierii
		ca_procent = bool(progres and hasattr(self.l, "setProgressPercent") and getattr(getattr(u,
			"hds_lista_progres_forma", None), "value", "bara") == "procent")
		if hasattr(self.l, "setProgressPercent"):
			self.l.setProgressPercent(ca_procent)
		self.hdsCuloareProgres()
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
		# 0.7.5 (LCS, Ozgur): marimea siglelor din lista si coloana emisiunii, cu nucleul nou
		scara_sigle = 100
		if hasattr(self.l, "setPiconScale"):
			marimi = {"mica": 70, "tema": 100, "mare": 130, "foarte_mare": 160}
			scara_sigle = marimi.get(getattr(getattr(u, "hds_lista_marime_sigle", None), "value", "tema"), 100)
			self.l.setPiconScale(scara_sigle)
		self.hdsColoana = None
		if hasattr(self.l, "setInfoColumn"):
			# emisiunea cel mult de la 45% din locul numelui (dupa bara din stanga, cand e acolo); 0 = imediat dupa nume
			start = inceput + (bara + 10 if bara and not dreapta else 0)
			coloane = getattr(getattr(u, "hds_lista_coloane", None), "value", False)
			maxim = start + max(0, inceput + latime_nume - start) * 45 // 100
			if coloane:
				# LAN0112A: dupa cel mai lung nume al listei deschise, cu fontul numelui (hdsColoanaInfo, la fiecare radacina)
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

	# inaltimea barei de progres a temei (progressbarHeight; 6 = cea a nucleului listei, cand tema n-o da)
	hdsProgresInaltime = 6

	# HDSatelit 0.7.4: randul desenat dupa sablonul listei de canale al temei (Components/HdsServiceListSablon), numai cand
	# tema straina si setarile ei aleg un stil; altfel (si cu tema noastra) lista clasica, neschimbata
	hdsSablon = None
	hdsModSablon = "services"
	hdsSablonPermis = False

	def hdsSablonActualizeaza(self):
		if not hasattr(self.l, "setTemplateBuildFunc"):
			return False
		try:
			from Components.HdsServiceListSablon import sablonAles, SablonListaCanale, felulListei
			# numai lista principala de canale (ChannelSelection pune hdsSablonPermis); listele simple (alegerea canalului din
			# pluginuri, ghid, PiP) raman clasice, ca in standard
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
				or getattr(self, "hdsSablonInaltime", None) != ceruta):
				self.hdsSablon = SablonListaCanale(element, latime,
					None if getattr(self, "hdsDouaRanduri", None) is not None else getattr(self, "hdsScara", None))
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
		"""Datele dinamice nu schimba geometria sau continutul listei."""
		sablon, root = self.hdsSablon, self.root
		memo = getattr(self, "_hdsRanduriSablon", {})
		for cheie, (ref, steaguri, numar, vechi) in list(memo.items()):
			try:
				nou = sablon.rand(self.hdsModSablon, ref, steaguri, numar)
			except Exception as e:
				print("[ServiceList] actualizarea randului: %s" % type(e).__name__)
				continue
			if self.hdsSablon is not sablon or self.root is not root or memo is not getattr(self, "_hdsRanduriSablon", None):
				return
			if nou != vechi:
				memo[cheie] = (ref, steaguri, numar, nou)
				self.l.invalidateService(ref)

	# HDSatelit: numerele operatorului in lista unei retele de cablu (Components/HdsRetele.py, Screens/ChannelSelection.py
	# hdsUmpleRetea): in coloana numarului fiecare canal are numarul dat de operator (23 = TVR 1, cu golurile lui), nu
	# locul randului (lib/service/listboxservice.cpp, setRefNumber). Celelalte liste raman cu numaratoarea randurilor.
	HDS_LATIME_NUMAR = 50

	def hdsNumereOperator(self, numere):
		"""numere: [(referinta, numarul)] pentru lista de acum, sau None (alta lista: numaratoarea randurilor).
		-> True daca nucleul le poate arata."""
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
	"""Numele cerut de pluginuri: lista de canale se reface."""
	from Screens.InfoBar import InfoBar
	if InfoBar.instance is not None and InfoBar.instance.servicelist:
		InfoBar.instance.servicelist.setMode()


class PiconLoader:
	# Numele cerut la import; siglele se cauta prin mecanismul existent al imaginii.
	def getPicon(self, service):
		from Tools.PiconResolver import getPiconName, sigle_pornite
		if not sigle_pornite() or (HdsListaSetari is not None and not HdsListaSetari.sigleContext("lista")):
			return None
		cale = getPiconName(service)
		return LoadPixmap(path=cale, cached=True) if cale else None

# Duratele de pornire separa asteptarea de CPU, fara texte sau argumente private.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['ServiceList.setMode', 'ServiceList.hdsSigle'])
