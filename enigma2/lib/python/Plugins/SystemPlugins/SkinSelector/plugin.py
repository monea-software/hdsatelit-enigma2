# -*- coding: utf-8 -*-
# (c) 2006 Stephan Reichholf
# This Software is Free, use it where you want, when you want for whatever you want and modify it if you want but don't remove my copyright!
# Modificat de moneasoftware.com si hdsatelit.com, 2026
from Screens.Screen import Screen
from Screens.Standby import TryQuitMainloop
from Screens.MessageBox import MessageBox
from Components.ActionMap import NumberActionMap
from Components.Pixmap import Pixmap
from Components.Sources.StaticText import StaticText
from Components.MenuList import MenuList
from Components.Sources.List import List
from Components.config import config, configfile
# the list, the preview, the choice, the safe start and the menu layout are shared with the web interface (/skin):
# Components/HdsSkinuri.py
from Components import HdsSkinuri
from Tools.Directories import resolveFilename, SCOPE_PLUGINS
from enigma import eEnv
from _thread import start_new_thread as _pornesteFirTeme

_citireInventarTeme = None


def _alegereaTemei():
	return (HdsSkinuri.numeDinValoare(HdsSkinuri.skinPornit()) or HdsSkinuri.DOSAR_IMAGINE,
		HdsSkinuri.curent(config))


def _ecranStergereTema():
	"""Acelasi ecran de confirmare; doar verificarea temei este pregatita pe lucrator."""
	from Screens.HdsExtensii import HdsExtensiiActiune
	from Components import HdsTemaStergere as T
	class ActiuneTema(HdsExtensiiActiune):
		def __init__(self, session, plan, tema, root):
			self._temaConfirmata, self._rootTema = tema, root
			self._verificareTema = None
			self._temaInchisa = False
			HdsExtensiiActiune.__init__(self, session, plan)

		def _porneste(self):
			if self._verificareTema is not None:
				return
			from Components.Ipkg import opkgArguments
			alegere = _alegereaTemei()
			d = T.peFir(lambda: T.pregateste(self._temaConfirmata['nume'], self._rootTema, '/',
				alegere[0], alegere[1], _, opkgArguments))
			self._verificareTema = d
			def preia(rez):
				if self._temaInchisa:
					return
				self._verificareTema = None
				p, pl, eroare = rez
				if (alegere != _alegereaTemei() or not T.acelasiPlan(self._temaConfirmata, p) or pl is None
						or p.get('_generatie') != T._P()._generatie_strofe):
					self.session.open(MessageBox, _(T._PLAN_SCHIMBAT), MessageBox.TYPE_ERROR)
					self.close(False)
					return
				self.plan = pl
				self.lucrare.plan = pl
				if not T.rezervaLucrare(self.lucrare, p['nume'], self._rootTema):
					return
				HdsExtensiiActiune._porneste(self)
				if self.faza != 'lucru' and self.lucrare.rezultat is None:
					T.elibereazaStergerea(p['nume'], self._rootTema)
			def esec(f):
				self._verificareTema = None
				if not self._temaInchisa:
					self['nota'].setText(_("Lista temelor nu poate fi verificată acum. Încearcă din nou."))
			d.addCallbacks(preia, esec)

		def _laInchidere(self):
			self._temaInchisa = True
			if self._verificareTema is not None:
				self._verificareTema.cancel()
				self._verificareTema = None
			HdsExtensiiActiune._laInchidere(self)
	return ActiuneTema


def _pornesteInventarTeme(root, activa, aleasa, traducere):
	"""Un singur inventar pe proces, inclusiv la inchiderea si redeschiderea ferestrei."""
	global _citireInventarTeme
	if _citireInventarTeme is not None and not _citireInventarTeme["gata"]:
		return None
	cerere = {"gata": False, "date": None, "eroare": None}
	_citireInventarTeme = cerere
	def citeste():
		try:
			lista = HdsSkinuri.lista(root)
			cerere["locale"] = lista
			from Components import HdsTemaStergere
			incomplete = HdsTemaStergere.incomplete(root)
			planuri = HdsTemaStergere.planuri(lista + incomplete, root, "/", activa, aleasa, traducere)
			cerere["date"] = (lista, incomplete, planuri)
		except Exception as eroare:
			cerere["eroare"] = type(eroare).__name__
		finally:
			cerere["gata"] = True
	try:
		_pornesteFirTeme(citeste, ())
	except Exception:
		_citireInventarTeme = None
		raise
	return cerere

class SkinSelector(Screen):
	# for i18n:
	# _("Choose your Skin")
	skinlist = []
	_inchisTeme = True  # Screen.doClose sterge atributele instantei; callbackul intarziat ramane inert.
	root = eEnv.resolve("${datadir}/enigma2/")

	def __init__(self, session, args = None):

		Screen.__init__(self, session)
		# HDSatelit: titlul ferestrei = numele intrarii din meniu (data/menu.xml, skin_setup) si al paginii web /skin
		self.setTitle(_("Aspectul ecranelor"))

		self.previewPath = ""
		# HDSatelit 0.7.5: la coada listei, temele incomplete (dosare ramase fara skin.xml, Components/HdsTemaStergere.py),
		# cu semnul „incompletă”; se pot numai sterge
		self.incomplete = {}
		self._oferte = {}
		self._feedTeme = None
		self.skinlist = []
		self._citireTeme = None
		self._timerTeme = None
		self._inchisTeme = False
		self._planTema = None
		self._indexDupaCitire = None
		self._eroareTeme = None
		self.onClose.append(self._opresteCitireaTemelor)

		# HDSatelit 0.7.5: ROSU sterge tema selectata (ca in Extensii); inchiderea ramane pe EXIT. Eticheta e goala pe temele
		# care nu se pot sterge (tema imaginii, cele de care depinde alt pachet); motivul se spune la apasare
		# (Components/HdsTemaStergere.py, aceeasi hotarare ca pagina web /skin)
		self["key_red"] = StaticText("")
		self.planuriStergere = {}
		# Actiuni explicite: OK/VERDE aplica acum; ALBASTRU pastreaza pentru pornirea urmatoare.
		self["key_green"] = StaticText(_("Aplică acum"))
		self["key_blue"] = StaticText(_("La următoarea pornire"))
		# HDSatelit: skinul ales se incarca la pornirea urmatoare (skin.py, Components/HdsSkinuri.py); daca n-a pornit,
		# motivul intoarcerii pe HDSatelit sta aici pana la o alegere noua
		refuz = HdsSkinuri.refuzDeSpus()
		if refuz:
			self["introduction"] = StaticText(HdsSkinuri.textRefuz(refuz, _))
		else:
			# tema externa de pe ecran: ce nu merge din ea, cat timp e ceva de spus
			self["introduction"] = StaticText(HdsSkinuri.textStareTema(_) or _("Aplică acum repornește interfața. La următoarea pornire păstrează alegerea fără repornire."))
		self["SkinList"] = MenuList(self.skinlist)
		self["Preview"] = Pixmap()
		# API1 (0.8.0): temele facute pentru alte imagini dau ecranul de alegere cu lista "skins" (sablon pe randuri: 1 = numele,
		# 2 = semnul), poza "preview" si textul "description" (Aglare-FHD, Luka-FHD, MaxyPro, CreamLineFHD: ~35 de
		# receptoare treceau pe ecranul nostru). Se tin la zi impreuna cu ale noastre; ecranul lucreaza cu lista pe care o
		# deseneaza tema (hdsListeEchivalente, Components/HdsTemaExterna.motivEcran).
		self["skins"] = List(self._randuriTema())
		self._sincronizeazaTeme = False
		self._indiceTeme = 0
		self["SkinList"].onSelectionChanged.append(lambda: self._selectieTemei(False))
		self["skins"].onSelectionChanged.append(lambda: self._selectieTemei(True))
		self["preview"] = Pixmap()
		self["description"] = StaticText(self["introduction"].getText())
		self._mesajTeme = self["introduction"].getText()
		# HDSatelit: aspectul meniului (lista sau dale) pe tasta galbena; meniul ramane deocamdata lista (Screens/Menu.py)
		self["key_yellow"] = StaticText("")
		self._actualizeazaAspectMeniu()

		self["actions"] = NumberActionMap(["WizardActions", "InputActions", "EPGSelectActions", "ColorActions"],
		{
			"ok": self.ok,
			"green": self.ok,
			"blue": self.laPornire,
			"back": self.close,
			"red": self.sterge,
			"yellow": self.comutaAspectMeniu,
			"up": self.up,
			"down": self.down,
			"left": self.left,
			"right": self.right,
			"info": self.info,
		}, -1)

		self.onLayoutFinish.append(self.layoutFinished)
		self.onShow.append(self._ascundeDubluri)

	def _lista(self):
		lista = HdsSkinuri.lista(self.root)
		self.incomplete = {}
		try:
			from Components import HdsTemaStergere
			for nume in HdsTemaStergere.incomplete(self.root):
				eticheta = HdsTemaStergere.etichetaIncompleta(nume, _)
				self.incomplete[eticheta] = nume
				lista.append(eticheta)
		except Exception as e:
			print("[SkinSelector] temele incomplete: %s" % e)
		return lista

	hdsListeEchivalente = (("SkinList", "skins"),)

	def _randuriTema(self):
		# 0 cheia de ordine, 1 numele, 2 semnul, 3 dosarul, 4 fisierul, 5 rezolutia, 6 poza, 7 numele cu semnul (forma de acolo)
		rez = []
		activa, aleasa = _alegereaTemei()
		for x in self.skinlist:
			nume = self.incomplete.get(x, x)
			try:
				fisier = HdsSkinuri.fisier(nume)
			except Exception:
				fisier = ""
			semne = []
			if nume == activa:
				semne.append(_("Tema actuală"))
			if nume == HdsSkinuri.DOSAR_IMAGINE:
				semne.append(_("Tema imaginii"))
			if nume == aleasa and nume != activa:
				semne.append(_("Aleasă pentru pornire"))
			rez.append((str(x).upper(), x, " · ".join(semne), nume, fisier, "", "", x))
		return rez

	def _widgetTema(self, element, lista=False):
		"""GUIcreate face si rezerve fara XML. Cautam numai widgeturi desenate de tema."""
		de_vazut, vazute = [element], set()
		while de_vazut:
			el = de_vazut.pop(0)
			if id(el) in vazute:
				continue
			vazute.add(id(el))
			inst = getattr(el, "instance", None)
			if (inst is not None and getattr(el, "skinAttributes", None) is not None and getattr(el, "visible", True)
					and (not lista or (hasattr(inst, "getCurrentIndex") and hasattr(inst, "moveSelection")))):
				# In layout parintele nu este inca aratat, deci isVisible pe copil ar refuza toate listele.
				parinte = getattr(self, "instance", None)
				if parinte is None or not parinte.isVisible() or inst.isVisible():
					marime = inst.size()
					if marime.width() > 0 and marime.height() > 0:
						return inst
			de_vazut.extend(getattr(el, "downstream_elements", ()))
		return None

	def _peTema(self):
		return self._widgetTema(self["SkinList"], True) is None and self._widgetTema(self["skins"], True) is not None

	def _lista_activa(self):
		return self["skins"] if self._peTema() else self["SkinList"]

	def _index(self):
		widget = self._widgetTema(self._lista_activa(), True)
		return widget.getCurrentIndex() if widget is not None else 0

	def _laIndex(self, idx):
		if not self.skinlist:
			return
		idx = max(0, min(idx, len(self.skinlist) - 1))
		self._indiceTeme = idx
		self._sincronizeazaTeme = True
		try:
			self["SkinList"].moveToIndex(idx)
			self["skins"].setIndex(idx)
			widget = self._widgetTema(self._lista_activa(), True)
			if widget is not None and widget.getCurrentIndex() != idx:
				widget.moveSelectionTo(idx)
		finally:
			self._sincronizeazaTeme = False

	def _selectieTemei(self, peTema):
		if self._inchisTeme or self._sincronizeazaTeme or peTema != self._peTema():
			return
		self._laIndex(self._index())
		self.loadPreview()

	def _ales(self):
		if self._widgetTema(self._lista_activa(), True) is None:
			return None
		idx = self._index()
		return self.skinlist[idx] if 0 <= idx < len(self.skinlist) else None

	def _text(self, text):
		self["introduction"].setText(text)
		self["description"].setText(text)

	def _listaNoua(self):
		self._sincronizeazaTeme = True
		try:
			self["SkinList"].setList(self.skinlist)
			self["skins"].setList(self._randuriTema())
		finally:
			self._sincronizeazaTeme = False

	def _curent(self):
		"""(dosarul temei de pe randul ales, e incompleta)"""
		x = self._ales()
		if x in self.incomplete:
			return self.incomplete[x], True
		return x, False

	def _actualizeazaAspectMeniu(self):
		eticheta = {"dale": _("Dale"), "coloane": _("Coloane")}.get(HdsSkinuri.aspect(config), _("Listă"))
		self["key_yellow"].setText(_("Aspect meniu") + ": " + eticheta)

	def comutaAspectMeniu(self):
		HdsSkinuri.comutaAspect(config)
		self._actualizeazaAspectMeniu()

	def _ascundeDubluri(self):
		"""API1: o tema care deseneaza ambele forme (tema HD Satelit are SkinList si skins, Preview si preview,
		introduction si description, fiecare cu conditional) ar arata lista, poza si textul de doua ori: ramane forma noastra."""
		def ascunde(element, vazute):
			if id(element) in vazute:
				return
			vazute.add(id(element))
			if getattr(element, "instance", None) is not None and hasattr(element, "hide"):
				element.hide()
			for jos in getattr(element, "downstream_elements", ()):
				ascunde(jos, vazute)
		# Alegerea intre doua widgeturi exista abia cand parintele se vede. onShow urmeaza dupa instance.show().
		parinte = getattr(self, "instance", None)
		if parinte is not None and not parinte.isVisible():
			return
		if self._widgetTema(self["SkinList"], True) is not None:
			for nume in ("skins", "description"):
				ascunde(self[nume], set())
		elif self._widgetTema(self["skins"], True) is not None:
			self["SkinList"].hide()
		if self._widgetTema(self["Preview"]) is not None and self._widgetTema(self["preview"]) is not None:
			(self["Preview"] if self._peTema() else self["preview"]).hide()
		self._laIndex(self._indiceTeme)

	def layoutFinished(self):
		try:
			self._ascundeDubluri()
		except Exception as e:
			print("[SkinSelector] formele duble: %s" % e)
		self._cereListaTemelor()

	def _cereListaTemelor(self):
		if self._inchisTeme:
			return
		# The active theme is known before any disk or package operations.
		self._citireTeme = None
		self._oferte = {}
		self.incomplete = {}
		self.planuriStergere = {}
		activa = _alegereaTemei()[0]
		self.skinlist = [activa]
		self._listaNoua()
		self._laIndex(0)
		self._text(self._mesajTeme)
		from Components.HdsDateFundal import Citire
		if self._feedTeme is None:
			self._feedTeme = Citire(HdsSkinuri.temeDisponibile, self._oferteGata)
		self._feedTeme.cere()
		if self._timerTeme is None:
			from enigma import eTimer
			self._timerTeme = eTimer()
			self._timerTeme.callback.append(self._preiaListaTemelor)
		self._preiaListaTemelor()

	def _umpleTeme(self, locale, selectat=None):
		self.skinlist = (locale or [_alegereaTemei()[0]]) + list(self.incomplete) + list(self._oferte)
		self._listaNoua()
		if selectat in self.skinlist:
			self._laIndex(self.skinlist.index(selectat))
		else:
			self._laIndex(0)

	def _oferteGata(self, oferte, eroare):
		if self._inchisTeme or not oferte:
			return
		selectat = self._ales()
		locale = [x for x in self.skinlist if x not in self.incomplete and x not in self._oferte]
		self._oferte = {_("Descarcă") + " · " + titlu + " (" + nume + ")": nume for nume, titlu in oferte}
		self._umpleTeme(locale, selectat)

	def _preiaListaTemelor(self):
		if self._inchisTeme:
			return
		if self._citireTeme is None:
			try:
				self._citireTeme = _pornesteInventarTeme(self.root,
					HdsSkinuri.numeDinValoare(HdsSkinuri.skinPornit()) or HdsSkinuri.DOSAR_IMAGINE,
					HdsSkinuri.curent(config), _)
			except Exception as eroare:
				self._eroareCitireTeme(type(eroare).__name__)
				return
		cerere = self._citireTeme
		if cerere and "locale" in cerere:
			selectat = self._ales() if self._oferte else None
			self._umpleTeme(cerere.pop("locale"), selectat if selectat in self._oferte else HdsSkinuri.curent(config))
			self.loadPreview()
		if cerere is None or not cerere["gata"]:
			self._timerTeme.start(50, True)
			return
		self._citireTeme = None
		if cerere["eroare"]:
			self._eroareCitireTeme(cerere["eroare"])
			return
		lista, incomplete, self.planuriStergere = cerere["date"]
		from Components import HdsTemaStergere
		self.incomplete = {HdsTemaStergere.etichetaIncompleta(nume, _): nume for nume in incomplete}
		self._umpleTeme(lista, self._ales())
		if self._indexDupaCitire is not None and self.skinlist:
			self._laIndex(max(0, min(self._indexDupaCitire, len(self.skinlist) - 1)))
		self._indexDupaCitire = None
		self._laIndex(self._index())
		self._eroareTeme = None
		self._text(self._mesajTeme)
		self.loadPreview()

	def _eroareCitireTeme(self, fel):
		if self._eroareTeme != fel:
			print("[SkinSelector] inventarul temelor: %s" % fel)
			self._eroareTeme = fel

	def _opresteCitireaTemelor(self):
		self._inchisTeme = True
		if getattr(self, "_feedTeme", None) is not None:
			self._feedTeme.inchide()
		if self._planTema is not None:
			self._planTema.cancel()
			self._planTema = None
		if self._timerTeme is not None:
			self._timerTeme.stop()
			self._timerTeme.callback.remove(self._preiaListaTemelor)
		self._citireTeme = None

	# ------------------------------------------------------------ stergerea temei (HDSatelit 0.7.5)

	def _planuriStergere(self):
		try:
			from Components import HdsTemaStergere
			self.planuriStergere = HdsTemaStergere.planuri([self.incomplete.get(x, x) for x in self.skinlist], self.root, "/",
				HdsSkinuri.numeDinValoare(HdsSkinuri.skinPornit()) or HdsSkinuri.DOSAR_IMAGINE, HdsSkinuri.curent(config), _)
		except Exception as e:
			print("[SkinSelector] stergerea temelor: %s" % e)
			self.planuriStergere = {}

	def _actualizeazaRosu(self):
		p = self.planuriStergere.get(self._curent()[0])
		self["key_red"].setText(_("Șterge") if p and p["poate"] else "")

	def sterge(self):
		nume = self._curent()[0]
		if not nume or nume in getattr(self, "_oferte", {}):
			return
		from Components import HdsTemaStergere
		self._cerePlanTema(nume, self._arataStergereTema)

	def _cerePlanTema(self, nume, gata):
		if self._planTema is not None or self._inchisTeme:
			return
		from Components import HdsTemaStergere as T
		from Components.Ipkg import opkgArguments
		alegere = _alegereaTemei()
		self._text(_("Se încarcă lista de teme..."))
		d = T.peFir(lambda: T.pregateste(nume, self.root, '/', alegere[0], alegere[1], _, opkgArguments))
		self._planTema = d
		def preia(rez):
			if self._planTema is not d or self._inchisTeme:
				return
			self._planTema = None
			if alegere != _alegereaTemei() or rez[0].get('_generatie') != T._P()._generatie_strofe:
				self._text(_(T._PLAN_SCHIMBAT))
				return
			gata(rez)
		def eroare(f):
			if self._planTema is d:
				self._planTema = None
				if not self._inchisTeme:
					self._text(_("Lista temelor nu poate fi verificată acum. Încearcă din nou."))
		d.addCallbacks(preia, eroare)

	def _arataStergereTema(self, rez):
		from Components import HdsTemaStergere
		p, plan, eroare = rez
		if not p["poate"]:
			self._text(p["motiv"])
			return
		self.deSters = p
		if p["fel"] == HdsTemaStergere.FEL_PACHET and not p["pe_ecran"]:
			# tema din pachet: confirmarea si progresul Extensiilor (opkg remove), intr-o singura fereastra
			from Components import HdsExtensiiLucru as L
			motiv = L.motivOcupat(None)
			if motiv is not None:
				self._text(motiv[0])
				return
			if plan is None:
				self._text(eroare[0])
				return
			self.session.openWithCallback(self._dupaPachet, _ecranStergereTema(), plan, p, self.root)
			return
		text = "\n".join([p["intrebare"]] + p["detalii"])
		self.session.openWithCallback(self._confirmaStergerea, MessageBox, text, MessageBox.TYPE_YESNO, default=False)

	def _confirmaStergerea(self, da=False):
		p = getattr(self, "deSters", None)
		if da is not True or not p:
			return
		self._cerePlanTema(p['nume'], lambda rez: self._stergeTemaVerificata(p, rez))

	def _stergeTemaVerificata(self, vechi, rez):
		from Components import HdsTemaStergere
		p = rez[0]
		if not HdsTemaStergere.acelasiPlan(vechi, p):
			self._text(_(HdsTemaStergere._PLAN_SCHIMBAT))
			return
		if p["pe_ecran"]:
			# tema de pe ecran: interfata trece pe tema urmatoare, iar tema se sterge la pornire (HdsTemaStergere.laPornire)
			if not HdsTemaStergere.programeaza(p, config):
				self._text(HdsSkinuri.textMotiv(HdsSkinuri.MOTIV_SCRIERE, "", _))
				return
			configfile.save()
			self.session.open(TryQuitMainloop, 3)
			return
		if not HdsTemaStergere.rezervaStergere(p['nume'], self.root):
			return
		d = HdsTemaStergere.peFir(lambda: HdsTemaStergere.stergePregatit(p, self.root, traducere=_))
		def gata(rez):
			HdsTemaStergere.elibereazaStergerea(p['nume'], self.root)
			bun, mesaj = rez
			if bun:
				HdsTemaStergere._lasaAlegerea(p['nume'], config, p.get('urmatoarea'))
				configfile.save()
			if not self._inchisTeme:
				self._dupaStergere(mesaj)
		def esec(f):
			HdsTemaStergere.elibereazaStergerea(p['nume'], self.root)
			if not self._inchisTeme:
				self._text(_("Lista temelor nu poate fi verificată acum. Încearcă din nou."))
		d.addCallbacks(gata, esec)

	def _dupaPachet(self, schimbat=False):
		p = getattr(self, "deSters", None)
		if not p:
			return
		from Components import HdsTemaStergere
		if HdsTemaStergere.dupaPachet(p["nume"], config, self.root):
			configfile.save()
			self._dupaStergere(_("Tema %s a fost ștearsă.") % p["nume"])
		elif schimbat:
			self._dupaStergere("")

	def _dupaStergere(self, mesaj):
		"""lista se reface, selectia trece pe randul vecin"""
		self._indexDupaCitire = self._index()
		if mesaj:
			self._mesajTeme = mesaj
		self._cereListaTemelor()

	def _mutaSelectia(self, directie):
		widget = self._widgetTema(self._lista_activa(), True)
		if widget is None or not self.skinlist:
			return
		# O sursa poate avea mai multe renderere, cu masterul ascuns. Miscam chiar lista vizibila.
		widget.moveSelection(getattr(widget, directie))
		self._laIndex(self._index())
		self.loadPreview()

	def up(self):
		self._mutaSelectia("moveUp")

	def down(self):
		self._mutaSelectia("moveDown")

	def left(self):
		self._mutaSelectia("pageUp")

	def right(self):
		self._mutaSelectia("pageDown")

	def info(self):
		aboutbox = self.session.open(MessageBox,_("Enigma2 Skinselector\n\nIf you experience any problems please contact\nstephan@reichholf.net\n\n© 2006 - Stephan Reichholf"), MessageBox.TYPE_INFO)
		aboutbox.setTitle(_("About..."))


	def ok(self, acum=True):
		pachet = getattr(self, "_oferte", {}).get(self._ales())
		if pachet:
			from Screens.HdsExtensii import HdsExtensii
			self.session.openWithCallback(lambda *args: self._cereListaTemelor(), HdsExtensii, cautare=pachet)
			return
		from Components import HdsTemaStergere as T
		if T.stergereInCurs(self._curent()[0], self.root):
			self._text(_(T._PLAN_SCHIMBAT))
			return
		if not self.skinlist:
			return
		nume = self._ales()
		if not nume:
			return
		incomplete = getattr(self, "incomplete", None) or {}
		if nume in incomplete:
			text = _("Tema %s e incompletă: lipsește skin.xml, deci nu se mai poate folosi. Tasta "
				"roșie șterge ce a rămas din ea.") % incomplete[nume]
			self["introduction"].setText(text)
			if "description" in self:
				self["description"].setText(text)
			return
		print("Skinselector: Selected Skin: " + self.root + HdsSkinuri.fisier(nume))
		bun, mesaj, avertisment = HdsSkinuri.alege(nume, config, self.root, _)
		if not bun:
			self.session.open(MessageBox, mesaj, MessageBox.TYPE_ERROR)
			return
		configfile.save()
		text = _("Skinul %s este păstrat pentru următoarea pornire a interfeței.") % nume
		text = (avertisment + "\n" + text) if avertisment else text
		self["introduction"].setText(text)
		if "description" in self:  # API1: textul ecranului temelor altor imagini
			self["description"].setText(text)
		if acum:
			self.restartGUI(True)

	def laPornire(self):
		self.ok(acum=False)

	def loadPreview(self):
		if not self.skinlist:
			return
		self._actualizeazaRosu()
		oferta = self._ales() in self._oferte
		self["key_green"].setText(_("Descarcă") if oferta else _("Aplică acum"))
		self["key_blue"].setText("" if oferta else _("La următoarea pornire"))
		pngpath = resolveFilename(SCOPE_PLUGINS, HdsSkinuri.POZA_LIPSA) if oferta else HdsSkinuri.previzualizare(self.root, self._curent()[0],
			resolveFilename(SCOPE_PLUGINS, HdsSkinuri.POZA_LIPSA))

		if self.previewPath != pngpath:
			self.previewPath = pngpath

		# HDSatelit: pe un ecran care nu e 1920x1080 (alt skin ales), poza la marimea ei inmultita cu factorul ecranului,
		# ca fereastra scalata de skin.py (skin.factorHds); pe 1920x1080 ca inainte
		poza = None
		try:
			import skin
			fx, fy, _ff = skin.factorHds()
			m = skin.marimeImagine(self.previewPath) if (fx, fy) != (1.0, 1.0) else None
			if m:
				poza = skin.incarcaPixmapScalat(self.previewPath, max(1, int(round(m[0] * fx))), max(1, int(round(m[1] * fy))))
		except Exception as e:
			print("[SkinSelector] poza skinului ramane la marimea ei: %s" % e)
		# API1: poza in fereastra pe care o are tema (Preview la noi, preview la temele altor imagini)
		ordine = ("preview", "Preview") if self._peTema() else ("Preview", "preview")
		fereastra = self._widgetTema(self[ordine[0]]) or self._widgetTema(self[ordine[1]])
		if fereastra is None:
			return
		if poza is not None:
			fereastra.setPixmap(poza)
		else:
			fereastra.setPixmapFromFile(self.previewPath)

	def restartGUI(self, answer = False):
		# HDSatelit: intrebarea inchisa fara raspuns (de pilda de o proba) = Nu, fara TypeError in callback
		if answer is True:
			self.session.open(TryQuitMainloop, 3)

def SkinSelMain(session, **kwargs):
	session.open(SkinSelector)


class _Pornire(object):
	ceas = None


def _pornireReusita():
	_Pornire.ceas = None
	HdsSkinuri.pornireReusita()
	# interfata 2K a temei HD Satelit a mers: semnul probei se sterge (Components/HdsRezolutieTv.py)
	try:
		from Components import HdsRezolutieTv
		HdsRezolutieTv.pornireReusita()
	except Exception as eroare:
		print("[SkinSelector] proba 2K: %s" % eroare)
	# tema externa: raportul si mesajul pentru ce nu s-a putut din ea, o singura data pe versiune de tema
	try:
		valoare = HdsSkinuri.skinPornit()
		if valoare != HdsSkinuri.SKIN_IMAGINE:
			import skin
			from Components import HdsTemaExterna
			HdsTemaExterna.dupaProba(HdsSkinuri.numeDinValoare(valoare) or valoare, skin.raportTema, skin.warnings)
	except Exception as eroare:
		print("[SkinSelector] raportul temei: %s" % eroare)
	# tema straina cu parti la alegere (allScreens/, ca Nacht 7.0): pluginul ei de setari (AtileHD) vine singur din feedul nostru
	# (Components/HdsPartiTema.py, 0.7.6)
	try:
		from Components import HdsPartiTema
		HdsPartiTema.dupaPornire(HdsSkinuri.skinPornit())
	except Exception as eroare:
		print("[SkinSelector] pluginul de setari al temei: %s" % eroare)


def laPornireaSesiunii(reason, session = None, **kwargs):
	"""HDSatelit: dupa pornirea interfetei. Daca skin.py s-a intors pe HDSatelit, setarea se salveaza (configfile) si
	omul afla o data de ce; dupa HdsSkinuri.PROBA_S secunde de mers, semnul probei skinului ales se sterge (pornirea cu
	el a reusit)."""
	if reason != 0:
		return
	# o tema stearsa din alt panou sau din linia de comanda: fisierele imaginii pe care le suprascrisese se pun la loc
	# (Components/HdsTemeSuprascrise.py; pe un fir, numai daca exista copii)
	try:
		from Components import HdsTemeSuprascrise
		HdsTemeSuprascrise.laPornire()
	except Exception as eroare:
		print("[SkinSelector] fisierele imaginii suprascrise de teme: %s" % eroare)
	# tema stearsa cand era pe ecran: interfata a pornit cu alta tema, acum se sterge (Components/HdsTemaStergere.py)
	try:
		from Components import HdsTemaStergere
		HdsTemaStergere.laPornire(traducere=_)
	except Exception as eroare:
		print("[SkinSelector] stergerea temei la pornire: %s" % eroare)
	try:
		refuz = HdsSkinuri.deAratat()
		if refuz:
			from Components.config import configfile
			configfile.save()
			# echipa afla de tema retrasa; omul vede motivul si raspunsul serverului intr-un singur mesaj
			from Components import HdsTemaExterna
			HdsTemaExterna.dupaRefuz(refuz, HdsSkinuri.textRefuz(refuz, _))
	except Exception as eroare:
		print("[SkinSelector] mesajul skinului: %s" % eroare)
	# interfata 2K intoarsa singura pe 1080p (placa a refuzat-o, driverul vechi, o oprire la pornire): o data, de ce
	try:
		from Components import HdsRezolutieTv
		HdsRezolutieTv.laPornireaSesiunii(_)
	except Exception as eroare:
		print("[SkinSelector] mesajul rezolutiei: %s" % eroare)
	try:
		from enigma import eTimer
		_Pornire.ceas = eTimer()
		_Pornire.ceas.callback.append(_pornireReusita)
		_Pornire.ceas.start(HdsSkinuri.PROBA_S * 1000, True)
	except Exception as eroare:
		print("[SkinSelector] ceasul probei: %s" % eroare)


def Plugins(**kwargs):
	# 0.2.6: alegerea skinului e in meniu, Setari > Interfata si aspect (data/menu.xml,
	# prin Screens/SkinSelector.py). Carligul vechi WHERE_MENU cerea meniul "system", care nu exista in menu.xml-ul
	# imaginii, deci nu aparea nicaieri. Aici ramane numai pornirea sesiunii (pornirea sigura cu skinul ales).
	from Plugins.Plugin import PluginDescriptor
	return [PluginDescriptor(name = "SkinSelector", where = PluginDescriptor.WHERE_SESSIONSTART, fnc = laPornireaSesiunii)]

# Duratele de pornire separa asteptarea de CPU, fara texte sau argumente private.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['_pornireReusita'])
