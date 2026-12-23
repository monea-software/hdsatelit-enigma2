# -*- coding: utf-8 -*-
# (c) 2006 Stephan Reichholf
# This Software is Free, use it where you want, when you want for whatever you want and modify it if you want but don't remove my copyright!
# Modified by moneasoftware.com and hdsatelit.com, 2026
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

import os
_citireInventarTeme = None


def _alegereaTemei():
	return (HdsSkinuri.numeDinValoare(HdsSkinuri.skinPornit()) or HdsSkinuri.DOSAR_IMAGINE,
		HdsSkinuri.curent(config))


def _ecranStergereTema():
	"""Same confirmation screen; only theme verification is prepared on worker."""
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


# MNV1812B (coordinator 15:55-16:08, Eduard; Viper 4K V20 and Zgemma H8.2H SE 0.8.1: the theme list appeared 6.2-6.6 s
# after EVERY opening, with only two themes): the inventory of the last reading is kept with a cheap key (folders of
# the themes and opkg state, only stat) and given back at once when nothing changed; deleting a theme still checks its
# plan again on a worker (HdsTemaStergere.pregateste), so a kept inventory only decides the RED label.
_inventarTinut = [None, None]


def _cheieInventar(root, activa, aleasa):
	"""stat of the theme folders and of the opkg state (installing or removing a theme changes them); None on error."""
	try:
		from Components import HdsPachete as P
		conf = P.citeste_configurarea("/")
		parti = [activa, aleasa]
		for cale in (root, P._cale("/", conf.status_file), P._cale("/", conf.info_dir), P._cale("/", conf.lists_dir)):
			try:
				st = os.stat(cale)
				parti.append((cale, st.st_mtime_ns, st.st_size))
			except OSError:
				parti.append((cale, None))
		for n in sorted(os.listdir(root)):
			cale = os.path.join(root, n)
			if os.path.isdir(cale):
				st = os.stat(cale)
				parti.append((n, st.st_mtime_ns))
		return tuple(parti)
	except Exception:
		return None


def _pornesteInventarTeme(root, activa, aleasa, traducere):
	"""Single inventory per process, including closing and reopening the window."""
	global _citireInventarTeme
	if _citireInventarTeme is not None and not _citireInventarTeme["gata"]:
		return None
	cheie = _cheieInventar(root, activa, aleasa)
	if cheie is not None and _inventarTinut[0] == cheie:
		lista, incomplete, planuri = _inventarTinut[1]
		return {"gata": True, "date": (list(lista), list(incomplete), dict(planuri)), "eroare": None, "locale": list(lista)}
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
			if cheie is not None and cheie == _cheieInventar(root, activa, aleasa):
				_inventarTinut[:] = [cheie, (list(lista), list(incomplete), dict(planuri))]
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
	_inchisTeme = True  # Screen.doClose deletes instance attributes; delayed callback remains inert.
	root = eEnv.resolve("${datadir}/enigma2/")

	def __init__(self, session, args = None):

		Screen.__init__(self, session)
		# HDSatelit: window title = name of menu entry (data/menu.xml, skin_setup) and of web page /skin
		self.setTitle(_("Aspectul ecranelor"))

		self.previewPath = ""
		# HDSatelit 0.7.5: at end of list, incomplete themes (folders left without skin.xml, Components/HdsTemaStergere.py),
		# with "incomplete" flag; can only be deleted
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

		# HDSatelit 0.7.5: RED deletes selected theme (like in Extensions); closing remains on EXIT. Label is empty on themes
		# that cannot be deleted (image theme, those on which another package depends); reason is stated on
		# press (Components/HdsTemaStergere.py, same decision as web page /skin)
		self["key_red"] = StaticText("")
		self.planuriStergere = {}
		# Explicit actions: OK/GREEN applies now; BLUE keeps for next boot.
		self["key_green"] = StaticText(_("Aplică acum"))
		self["key_blue"] = StaticText(_("La următoarea pornire"))
		# HDSatelit: chosen skin loads at next boot (skin.py, Components/HdsSkinuri.py); if it didn't start,
		# reason for return to HDSatelit stays here until a new choice
		refuz = HdsSkinuri.refuzDeSpus()
		if refuz:
			self["introduction"] = StaticText(HdsSkinuri.textRefuz(refuz, _))
		else:
			# Keep warnings about the running theme ahead of the normal two-line hint.
			self["introduction"] = StaticText(HdsSkinuri.textStareTema(_) or (
				_("Pentru HD Satelit, deschide „%s” sau „%s”.") % (_("Tema interfeței"), _("Theme settings")) +
				"\n" + _("Aplică acum repornește interfața. La următoarea pornire păstrează alegerea fără repornire.")))
		self["SkinList"] = MenuList(self.skinlist)
		self["Preview"] = Pixmap()
		# API1 (0.8.0): themes designed for other images provide the selection screen with a "skins" list (row template: 1 =
		# name, 2 = mark), "preview" image, and "description" text (Aglare-FHD, Luka-FHD, MaxyPro, CreamLineFHD:
		# ~35 receivers switched to our screen). They are kept up to date with ours; the screen works with the list drawn
		# by the theme (hdsListeEchivalente, Components/HdsTemaExterna.motivEcran).
		self["skins"] = List(self._randuriTema())
		self._sincronizeazaTeme = False
		self._indiceTeme = 0
		self._catalogSelectat = False
		self["SkinList"].onSelectionChanged.append(lambda: self._selectieTemei(False))
		self["skins"].onSelectionChanged.append(lambda: self._selectieTemei(True))
		self["preview"] = Pixmap()
		# MNV1812B: two pictures of the theme in the right column, the menu and the channel bar over the picture
		# (skin: PreviewMeniu above PreviewOsd); a theme with only one picture keeps the large Preview
		self["PreviewMeniu"] = Pixmap()
		self["PreviewOsd"] = Pixmap()
		self._pozeOferte = None
		self["description"] = StaticText(self["introduction"].getText())
		self._mesajTeme = self["introduction"].getText()
		# HDSatelit: menu layout (list or tiles) on the yellow key; the menu remains a list for now (Screens/Menu.py)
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
		# 0 sort key, 1 name, 2 mark, 3 folder, 4 file, 5 resolution, 6 image, 7 name with mark (the form from there)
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
		"""GUIcreate also creates backups without XML. We only look for widgets drawn by the theme."""
		de_vazut, vazute = [element], set()
		while de_vazut:
			el = de_vazut.pop(0)
			if id(el) in vazute:
				continue
			vazute.add(id(el))
			inst = getattr(el, "instance", None)
			if (inst is not None and getattr(el, "skinAttributes", None) is not None and getattr(el, "visible", True)
					and (not lista or (hasattr(inst, "getCurrentIndex") and hasattr(inst, "moveSelection")))):
				# In the layout, the parent is not yet shown, so isVisible on the child would reject all lists.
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
		# Only an explicit move to the extra row should select the catalog.
		if idx != len(self.skinlist):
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
		# The action belongs to the two views, never to the directory inventory.
		nume = list(self.skinlist)
		randuri = self._randuriTema()
		if nume:
			titlu = _("Mai multe teme")
			nume.append(titlu)
			randuri.append((titlu, titlu, "", "", "", "", "", titlu))
		self._sincronizeazaTeme = True
		try:
			self["SkinList"].setList(nume)
			self["skins"].setList(randuri)
		finally:
			self._sincronizeazaTeme = False

	def _peCatalog(self):
		return bool(self.skinlist) and self._index() == len(self.skinlist)

	def _curent(self):
		"""(the theme folder from the chosen row is incomplete)"""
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
		"""API1: a theme that draws both forms (HD theme Satelit has SkinList and skins, Preview and preview,
		introduction and description, each with a conditional) would show the list, image, and text twice: our form remains."""
		def ascunde(element, vazute):
			if id(element) in vazute:
				return
			vazute.add(id(element))
			if getattr(element, "instance", None) is not None and hasattr(element, "hide"):
				element.hide()
			for jos in getattr(element, "downstream_elements", ()):
				ascunde(jos, vazute)
		# The choice between two widgets exists only when the parent is visible. onShow follows after instance.show().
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
		if getattr(self, "_pozeOferte", None) is not None:
			self._pozeOferte.inchide()
		if self._planTema is not None:
			self._planTema.cancel()
			self._planTema = None
		if self._timerTeme is not None:
			self._timerTeme.stop()
			self._timerTeme.callback.remove(self._preiaListaTemelor)
		self._citireTeme = None

	# ------------------------------------------------------------ deleting the theme (HDSatelit 0.7.5)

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
			# theme from the package: confirmation and progress of Extensions (opkg remove), in a single window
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
			# theme on screen: the interface switches to the next theme, and the theme is deleted at boot (HdsTemaStergere.laPornire)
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
		"""the list is rebuilt, the selection moves to the adjacent row"""
		self._indexDupaCitire = self._index()
		if mesaj:
			self._mesajTeme = mesaj
		self._cereListaTemelor()

	def _mutaSelectia(self, directie):
		widget = self._widgetTema(self._lista_activa(), True)
		if widget is None or not self.skinlist:
			return
		# A source can have multiple renderers, with the master hidden. We move the visible list itself.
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
		if self._peCatalog():
			if acum:
				from Screens.HdsExtensii import HdsExtensii
				self.session.openWithCallback(lambda *args: self._cereListaTemelor(), HdsExtensii, fila="disponibile", fel="skins")
			return
		# Offer rows (themes from the feed) open the download in Extensions.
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
		if "description" in self:  # API1: text of the themes screen from other images
			self["description"].setText(text)
		if acum:
			self.restartGUI(True)

	def laPornire(self):
		self.ok(acum=False)

	def loadPreview(self):
		if not self.skinlist:
			return
		self._actualizeazaRosu()
		catalog = self._peCatalog()
		oferta = not catalog and self._ales() in self._oferte
		if catalog != self._catalogSelectat:
			self._catalogSelectat = catalog
			self._text(_("Apasă OK pentru a vedea temele disponibile.") if catalog else self._mesajTeme)
		# Green/blue follow the row: catalog, offer to download, or installed theme.
		self["key_green"].setText(_("Mai multe teme") if catalog else (_("Descarcă") if oferta else _("Aplică acum")))
		self["key_blue"].setText("" if (catalog or oferta) else _("La următoarea pornire"))
		lipsa = resolveFilename(SCOPE_PLUGINS, HdsSkinuri.POZA_LIPSA)
		pngpath = lipsa if (catalog or oferta) else HdsSkinuri.previzualizare(self.root, self._curent()[0], lipsa)
		osd = None
		if oferta:
			# MNV1812B: a theme not downloaded yet shows the pictures we made for it (from our server, asked once)
			pachet = self._oferte.get(self._ales())
			meniu, osd = HdsSkinuri.pozeOferta(pachet)
			if meniu:
				pngpath = meniu
			elif not HdsSkinuri.pozeOfertaCerute(pachet):
				self._cerePozeOferta(pachet)
		elif not catalog:
			osd = HdsSkinuri.previzualizareOsd(self.root, self._curent()[0])

		if self.previewPath != pngpath:
			self.previewPath = pngpath

		# HDSatelit: on a screen that is not 1920x1080 (another skin chosen), the image at its size multiplied by the screen
		# factor, as a window scaled by skin.py (skin.factorHds); on 1920x1080 as before
		poza = None
		try:
			import skin
			fx, fy, _ff = skin.factorHds()
			m = skin.marimeImagine(self.previewPath) if (fx, fy) != (1.0, 1.0) else None
			if m:
				poza = skin.incarcaPixmapScalat(self.previewPath, max(1, int(round(m[0] * fx))), max(1, int(round(m[1] * fy))))
		except Exception as e:
			print("[SkinSelector] poza skinului ramane la marimea ei: %s" % e)
		# MNV1812B: menu and channel bar one above the other, when the theme has both pictures and our skin both windows
		if osd and self._douaPoze(poza, osd):
			return
		self._douaPoze(None, None)
		# API1: image in the window the theme has (Preview for us, preview for themes of other images)
		ordine = ("preview", "Preview") if self._peTema() else ("Preview", "preview")
		fereastra = self._widgetTema(self[ordine[0]]) or self._widgetTema(self[ordine[1]])
		if fereastra is None:
			return
		if poza is not None:
			fereastra.setPixmap(poza)
		else:
			fereastra.setPixmapFromFile(self.previewPath)

	def _douaPoze(self, poza, osd):
		"""MNV1812B: the two pictures in PreviewMeniu and PreviewOsd (the large Preview hidden). With osd None: the two
		windows hidden. -> True when both pictures are shown."""
		# only windows the skin draws (skinAttributes): GUIcreate also makes windows without XML, without geometry (a theme of
		# another image as the active skin, an older HDSatelit skin)
		sus = self["PreviewMeniu"].instance if getattr(self["PreviewMeniu"], "skinAttributes", None) is not None else None
		jos = self["PreviewOsd"].instance if getattr(self["PreviewOsd"], "skinAttributes", None) is not None else None
		if osd is None or sus is None or jos is None:
			for nume in ("PreviewMeniu", "PreviewOsd"):
				if getattr(self[nume], "instance", None) is not None:
					self[nume].hide()
			# the large window hidden for two pictures comes back (only the one hidden here: _ascundeDubluri keeps its double hidden)
			for nume in getattr(self, "_previzualizariAscunse", ()):
				self[nume].show()
			self._previzualizariAscunse = ()
			return False
		if poza is not None:
			sus.setPixmap(poza)
		else:
			sus.setPixmapFromFile(self.previewPath)
		jos.setPixmapFromFile(osd)
		self["PreviewMeniu"].show()
		self["PreviewOsd"].show()
		ascunse = list(getattr(self, "_previzualizariAscunse", ()))
		for nume in ("Preview", "preview"):
			if getattr(self[nume], "instance", None) is not None and self[nume].visible:
				self[nume].hide()
				ascunse.append(nume)
		self._previzualizariAscunse = tuple(ascunse)
		return True

	def _cerePozeOferta(self, pachet):
		"""The pictures of a feed theme from our server, on a worker; the preview is redrawn if the row is still chosen."""
		if self._pozeOferte is None:
			from Components.HdsDateFundal import Citire
			self._pozeOferte = Citire(HdsSkinuri.descarcaPozeOferta, self._pozeOfertaGata)
		self._pozeOferte.cere(pachet)

	def _pozeOfertaGata(self, rezultat, eroare):
		if self._inchisTeme or not rezultat or not rezultat[0]:
			return
		if self._oferte.get(self._ales()) is not None:
			self.loadPreview()

	def restartGUI(self, answer = False):
		# HDSatelit: closed question without an answer (e.g., from a test) = No, without TypeError in the callback
		if answer is True:
			self.session.open(TryQuitMainloop, 3)

def SkinSelMain(session, **kwargs):
	session.open(SkinSelector)


class _Pornire(object):
	ceas = None


def _pornireReusita():
	_Pornire.ceas = None
	HdsSkinuri.pornireReusita()
	# the 2K interface of the HD Satelit theme worked: the test mark is deleted (Components/HdsRezolutieTv.py)
	try:
		from Components import HdsRezolutieTv
		HdsRezolutieTv.pornireReusita()
	except Exception as eroare:
		print("[SkinSelector] proba 2K: %s" % eroare)
	# external theme: the report and message for what could not be done in it, once per theme version
	try:
		valoare = HdsSkinuri.skinPornit()
		if valoare != HdsSkinuri.SKIN_IMAGINE:
			import skin
			from Components import HdsTemaExterna
			HdsTemaExterna.dupaProba(HdsSkinuri.numeDinValoare(valoare) or valoare, skin.raportTema, skin.warnings)
	except Exception as eroare:
		print("[SkinSelector] raportul temei: %s" % eroare)
	# foreign theme with optional parts (allScreens/, like Nacht 7.0): its settings plugin (AtileHD) comes automatically from our feed
	# (Components/HdsPartiTema.py, 0.7.6)
	try:
		from Components import HdsPartiTema
		HdsPartiTema.dupaPornire(HdsSkinuri.skinPornit())
	except Exception as eroare:
		print("[SkinSelector] pluginul de setari al temei: %s" % eroare)


def laPornireaSesiunii(reason, session = None, **kwargs):
	"""HDSatelit: after the interface starts. If skin.py returned to HDSatelit, the setting is saved (configfile) and the user
	is informed once why; after HdsSkinuri.PROBA_S seconds of running, the test mark of the chosen skin is deleted (boot with
	it succeeded)."""
	if reason != 0:
		return
	# a theme deleted from another panel or command line: the image files it had overwritten are restored
	# (Components/HdsTemeSuprascrise.py; on a thread, only if copies exist)
	try:
		from Components import HdsTemeSuprascrise
		HdsTemeSuprascrise.laPornire()
	except Exception as eroare:
		print("[SkinSelector] fisierele imaginii suprascrise de teme: %s" % eroare)
	# theme deleted while on screen: the interface started with another theme, now it is deleted (Components/HdsTemaStergere.py)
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
			# the team finds out about the withdrawn theme; the user sees the reason and the server's response in a single message
			from Components import HdsTemaExterna
			HdsTemaExterna.dupaRefuz(refuz, HdsSkinuri.textRefuz(refuz, _))
	except Exception as eroare:
		print("[SkinSelector] mesajul skinului: %s" % eroare)
	# 2K interface reverted itself to 1080p (the board rejected it, old driver, a crash at boot): once, why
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
	# MNV1812B: the theme inventory read once in the background after the boot gate (Components/HdsDateFundal), so the
	# first opening of "Aspectul ecranelor" finds it kept (_inventarTinut) instead of waiting 4-6 s for the list
	try:
		from Components import HdsDateFundal
		HdsDateFundal.dupaPornire(_preincalzesteInventarul, "SkinSelector.inventar")
	except Exception as eroare:
		print("[SkinSelector] inventarul temelor dupa pornire: %s" % eroare)


def _preincalzesteInventarul():
	"""sessionstart runs before mytest starts the boot gate, so dupaPornire calls this at once: the reading waits on its
	own thread until the gate is started and then open (at most HdsDateFundal.PORNIRE_MAX_S), never during the boot."""
	alegere = _alegereaTemei()

	def asteapta():
		import time
		from Components import HdsDateFundal
		for _i in range(600):
			if HdsDateFundal._stare.get("pornita"):
				break
			time.sleep(0.1)
		HdsDateFundal.asteaptaPornirea()
		_pornesteInventarTeme(SkinSelector.root, alegere[0], alegere[1], _)
	try:
		_pornesteFirTeme(asteapta, ())
	except Exception as eroare:
		print("[SkinSelector] inventarul temelor dupa pornire: %s" % type(eroare).__name__)


def Plugins(**kwargs):
	# 0.2.6: skin selection is in the menu, Settings > Interface and appearance (data/menu.xml,
	# via Screens/SkinSelector.py). The old WHERE_MENU hook required the "system" menu, which does not exist in the image's
	# menu.xml, so it did not appear anywhere. Here, only the session start remains (safe boot with the chosen skin).
	from Plugins.Plugin import PluginDescriptor
	return [PluginDescriptor(name = "SkinSelector", where = PluginDescriptor.WHERE_SESSIONSTART, fnc = laPornireaSesiunii)]

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['_pornireReusita'])
