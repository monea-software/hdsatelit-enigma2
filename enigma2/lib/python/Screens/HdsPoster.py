# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Optional poster beside the selected programme; lookup never blocks the UI."""
from enigma import eTimer, ePoint, eSize, getDesktop
from Screens.Screen import Screen
from Components.Pixmap import Pixmap
from Components.Label import Label
from Components import HdsDespreFilm as D, HdsPostere as P


def spatiuPostere(bara, desktop):
	"""Return the usable left, top, right and bottom edges in desktop pixels."""
	width, height = desktop.width(), desktop.height()
	pos, size = bara.instance.position(), bara.instance.size()
	x, y = pos.x(), pos.y()
	if 0 < size.height() <= height // 2 and x < width and x + size.width() > 0 and size.width() > 0:
		# A compact bar can be moved to the top by the user.
		end = y + size.height()
		top, bottom = (0, y) if y >= height - end else (end, height)
		return max(0, x), max(0, top), min(width, x + size.width()), min(height, bottom)

	# The full-screen bar is transparent between its panel backgrounds.
	# Widget coordinates already include skin scaling, but not the window offset.
	margin = round(width * 72 / 1920)
	left, right = margin, width - margin
	top, bottom = 0, height
	for widget in getattr(bara, "additionalWidgets", None) or ():
		inst = getattr(widget, "instance", None)
		attrs = dict(getattr(widget, "skinAttributes", None) or ())
		if inst is None or attrs.get("backgroundColor") != "hdsPanelDialog" or attrs.get("transparent") == "1":
			continue
		p, s = inst.position(), inst.size()
		start, end = max(0, x + p.x()), min(width, x + p.x() + s.width())
		if s.height() <= 0 or start >= end:
			continue
		if p.y() + s.height() <= size.height() // 2:
			top = max(top, y + p.y() + s.height())
		elif s.width() >= size.width() // 2 and y + p.y() < bottom:
			left, right = start, end
			bottom = y + p.y()
	if top >= bottom:
		top, bottom = 0, height
	return left, top, right, bottom


class HdsPoster(Screen):
	factor = 1.0

	def __init__(self, session, sigla=False):
		f = self.factor * getDesktop(0).size().height() / 1080.0
		self.marime = (int(240*f), int(408*f))
		# FAE1612R title logo: False = poster alone (unchanged), "banda" = transparent strip left of the poster
		# (information bar), "peste" = over the lower edge of the poster (lists: nothing may cover the list)
		self.cuSigla = sigla if sigla in ("banda", "peste") else False
		self.stanga = 0
		w, h, afis_h = self.marime[0], self.marime[1], int(360*f)
		if not self.cuSigla:
			self.skin = '<screen name="HdsPoster" position="0,0" size="%d,%d" flags="wfNoBorder" zPosition="4" backgroundColor="#00101828"><widget name="afis" position="0,0" size="%d,%d" scale="1" alphatest="blend"/><widget name="sursa" position="0,%d" size="%d,%d" font="Regular;%d" halign="center"/></screen>' % (self.marime + (int(240*f), int(360*f), int(364*f), int(240*f), int(44*f), int(18*f)))
		elif self.cuSigla == "peste":
			sl, sh = w, w * 120 // 300
			self.skin = '<screen name="HdsPosterSiglaPeste" position="0,0" size="%d,%d" flags="wfNoBorder" zPosition="4" backgroundColor="#00101828"><widget name="afis" position="0,0" size="%d,%d" scale="1" alphatest="blend"/><widget name="sursa" position="0,%d" size="%d,%d" font="Regular;%d" halign="center"/><widget name="sigla" position="0,%d" size="%d,%d" scale="1" alphatest="blend" zPosition="2"/></screen>' % (
				w, h, w, afis_h, int(364*f), w, int(44*f), int(18*f), afis_h - sh - int(8*f), sl, sh)
		else:
			sl, sh = int(300*f), int(120*f)
			self.stanga = x = sl + int(16*f)
			self.skin = '<screen name="HdsPosterSigla" position="0,0" size="%d,%d" flags="wfNoBorder" zPosition="4" backgroundColor="#ff000000"><eLabel position="%d,0" size="%d,%d" backgroundColor="#00101828"/><widget name="afis" position="%d,0" size="%d,%d" scale="1" alphatest="blend" zPosition="1"/><widget name="sursa" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" backgroundColor="#00101828" zPosition="1"/><widget name="sigla" position="0,%d" size="%d,%d" scale="1" alphatest="blend" zPosition="2"/></screen>' % (
				x + w, h, x, w, h, x, w, afis_h, x, int(364*f), w, int(44*f), int(18*f), afis_h - sh, sl, sh)
		Screen.__init__(self, session)
		self["afis"] = Pixmap()
		self["sursa"] = Label("")
		if self.cuSigla:
			self["sigla"] = Pixmap()

	def puneSigla(self, px):
		if not self.cuSigla:
			return
		if px is None or self["sigla"].instance is None:
			self["sigla"].hide()
			return
		self["sigla"].instance.setPixmap(px)
		self["sigla"].show()


class LeagaPoster:
	tipDialog = HdsPoster

	def __init__(self, ecran, eveniment, lista=None):
		self.ecran, self.eveniment, self.lista = ecran, eveniment, lista
		self.dialog = None
		self.viu = False
		self.in_lucru = False
		self.versiune = 0
		self.latime = None
		self.ceas = eTimer()
		self.ceas.callback.append(self._cauta)
		ecran.onShow.append(self.arata)
		getattr(ecran, "onShown", []).append(self.arata)
		getattr(ecran, "onExecEnd", []).append(self.ascunde)
		ecran.onHide.append(self.ascunde)
		ecran.onClose.append(self.inchide)
		self._optiune = None
		self._aspect = None
		self._adaugiri = None
		self._notificare = lambda _element: self.schimba()
		try:
			from Components.config import config
			self._optiune = config.usage.hds_postere
			self._optiune.addNotifier(self._notificare, initial_call=False)
			if not self.lista:
				self._aspect = getattr(config.usage, "hds_aspect_postere", None)
				if self._aspect is not None:
					self._aspect.addNotifier(self._notificare, initial_call=False)
		except (ImportError, AttributeError):
			self._optiune = None
		if self._optiune is not None:
			from Components.HdsTemaTv import optiuneAdaugiri
			self._adaugiri = optiuneAdaugiri(config)
			if self._adaugiri is not None:
				self._adaugiri.addNotifier(self._notificare, initial_call=False)

	def _activ(self):
		return P.activ() and (self._adaugiri is None or self._adaugiri.value)

	def arata(self):
		self.viu = True
		self.schimba()

	def _schimbaVersiune(self):
		# A previous worker may still be waiting for the network.
		self.versiune += 1
		self.in_lucru = False

	def schimba(self):
		self._schimbaVersiune()
		self.ceas.stop()
		if self.dialog:
			if hasattr(self.dialog, "geometrie"):
				self.dialog.opreste()
			self.dialog.hide()
		if self.viu and self._activ():
			self.ceas.start(600 if self.lista else 90, True)
		elif self.lista and self.latime is not None:
			w = self.ecran[self.lista].instance
			if w:
				w.resize(eSize(self.latime, w.size().height()))

	def _cauta(self):
		if not self.viu or not self._activ():
			return
		if self._aspect is not None:
			aspect = P.aspect()
			if aspect != "standard":
				self._panouri(aspect)
				return
			if self.dialog is not None and hasattr(self.dialog, "geometrie"):
				self.ecran.session.deleteDialog(self.dialog)
				self.dialog = None
		if self.in_lucru:
			self.ceas.start(800, True)
			return
		info = D.dinEveniment(self.eveniment())
		if not info:
			return
		v = self.versiune
		self.in_lucru = True
		def gata(rez):
			if v != self.versiune:
				return
			self.in_lucru = False
			if not self.viu or not self._activ():
				return
			if rez is None:
				self.ceas.start(800, True)
			elif isinstance(rez, dict) and rez.get("cale"):
				self._afiseaza(rez)
		D.Cautare(gata).porneste(P.cauta, info)

	def _panouri(self, aspect):
		from Screens.HdsPanouriPostere import HdsPanouriPostere
		left, top, right, bottom = spatiuPostere(self.ecran, getDesktop(0).size())
		geometry = aspect, right - left, bottom - top
		if self.dialog is not None and getattr(self.dialog, "geometrie", None) != geometry:
			self.ecran.session.deleteDialog(self.dialog)
			self.dialog = None
		if self.dialog is None:
			self.dialog = self.ecran.session.instantiateDialog(HdsPanouriPostere, *geometry)
		self.dialog.actualizeaza(self, left, top, bottom)

	def _afiseaza(self, rez):
		sigla = ("peste" if self.lista else "banda") if P.activSigla() else False
		if self.dialog is not None and getattr(self.dialog, "cuSigla", None) != sigla:
			self.ecran.session.deleteDialog(self.dialog)
			self.dialog = None
		if self.dialog is None:
			self.dialog = self.ecran.session.instantiateDialog(self.tipDialog, sigla) if sigla else self.ecran.session.instantiateDialog(self.tipDialog)
		from Tools.LoadPixmap import LoadPixmap
		px = LoadPixmap(rez["cale"])
		if px is None:
			return
		w, h = self.dialog.marime
		desktop = getDesktop(0).size()
		loc = self._pozitie(w, h, desktop)
		if loc is None:
			return
		# the title logo (FAE1612R) reserves a strip on the left of the poster
		self.dialog.instance.move(ePoint(max(0, loc[0] - self.dialog.stanga), loc[1]))
		self.dialog["afis"].instance.setPixmap(px)
		self.dialog["sursa"].setText(rez.get("surse", ""))
		if self.dialog.cuSigla:
			self.dialog.puneSigla(LoadPixmap(rez["sigla"]) if rez.get("sigla") else None)
		self.dialog.show()

	def _pozitie(self, w, h, desktop):
		if self.lista and self.ecran[self.lista].instance:
			l = self.ecran[self.lista].instance
			if self.latime is None:
				self.latime = l.size().width()
			if self.latime < w + 400:
				return
			p, ep = l.position(), self.ecran.instance.position()
			x, y = ep.x() + p.x() + self.latime - w, ep.y() + p.y()
			l.resize(eSize(self.latime - w - 20, l.size().height()))
			recalc = getattr(self.ecran[self.lista], "recalcEntrySize", None)
			if recalc:
				recalc()
		else:
			_left, top, right, bottom = spatiuPostere(self.ecran, desktop)
			x = max(0, right - w)
			y = max(0, (top + bottom - h) // 2)
		return min(x, desktop.width()-w), min(y, desktop.height()-h)

	def ascunde(self):
		self.viu = False
		self._schimbaVersiune()
		self.ceas.stop()
		if self.dialog:
			if hasattr(self.dialog, "geometrie"):
				self.dialog.opreste()
			self.dialog.hide()
			if hasattr(self.dialog, "geometrie"):
				self.ecran.session.deleteDialog(self.dialog)
				self.dialog = None

	def inchide(self):
		self.ascunde()
		if self._aspect is not None:
			self._aspect.removeNotifier(self._notificare)
			self._aspect = None
		if self._adaugiri is not None:
			self._adaugiri.removeNotifier(self._notificare)
			self._adaugiri = None
		if self._optiune is not None:
			self._optiune.removeNotifier(self._notificare)
			self._optiune = None
		if self.dialog:
			self.ecran.session.deleteDialog(self.dialog)
			self.dialog = None


class PostereLista(Screen):
	"""Cards for the selected channel, inside the active programme panel."""
	def __init__(self, session, numar, w, h, dreapta=False):
		self.format = numar, w, h
		self.dreapta = dreapta
		# Cascade draws its guide directly behind the cards.
		fond = "#00101828" if dreapta else "#0D10162A"
		self.skin = '<screen position="0,0" size="%d,%d" flags="wfNoBorder" zPosition="5" backgroundColor="%s">' % (w, h, fond)
		compact = numar == 4 and not dreapta
		if compact:
			# Put the captions beside each portrait in the shallow strip below the synopsis.
			scale = h / 108.0
			gap = max(1, round(4*scale))
			pw = min((h-2*gap)*2//3, w//10)
			labels = (("ora", 0, 42, 13, "#0059d5fa"), ("titlu", 42, 90, 14, "#00ffffff"),
				("sursa", 90, 108, 11, "#00aebed0"))
		elif dreapta:
			scale = h / 344.0
			gap = max(1, round(3*scale))
			pw = min(round(150*scale), w//4-2*gap)
			labels = (("ora", 0, 48, 16, "#0059d5fa"), ("titlu", 277, 326, 16, "#00ffffff"),
				("sursa", 326, 344, 11, "#00aebed0"))
		else:
			scale = h / 356.0
			gap = 3
			pw = round(168*scale)
			labels = (("ora", 0, 42, 16, "#0059d5fa"), ("titlu", 297, 339, 15, "#00ffffff"),
				("sursa", 339, 356, 12, "#00aebed0"))
		font_scale = min(scale, w/624.0) if numar == 4 else scale
		ph = round(pw*1.5)
		if dreapta:
			# Centre each portrait between the two-line captions.
			y = (round(325*scale)-ph)//2
		else:
			y = (h-ph)//2 if compact else round(296*scale)-ph
		for i in range(numar):
			left, right = i*w//numar, (i+1)*w//numar
			x = left+gap if compact else (left+right-pw)//2
			self.skin += '<widget name="afis%d" position="%d,%d" size="%d,%d" scale="1" alphatest="blend"/>' % (i, x, y, pw, ph)
			tx = x+pw+gap if compact else left+gap
			for name, top, bottom, font, color in labels:
				ty = round(top*scale)
				self.skin += ('<widget name="%s%d" position="%d,%d" size="%d,%d" font="Regular;%d" '
					'foregroundColor="%s" transparent="1" halign="center" valign="center"/>') % (
					name, i, tx, ty, right-tx-gap, round(bottom*scale)-ty, round(font*font_scale), color)
		self.skin += '</screen>'
		Screen.__init__(self, session)
		for i in range(numar):
			self["afis%d" % i] = Pixmap()
			for name in ("ora", "titlu", "sursa"):
				self[name + str(i)] = Label("")


def _programeLista(ecran, ref, numar):
	"""Read each native event into plain values before looking up its successor."""
	from enigma import eEPGCache
	from time import localtime, strftime
	cache = eEPGCache.getInstance()
	nav = ecran.session.nav
	playing = nav.getCurrentlyPlayingServiceReference()
	live = nav.getCurrentService() if playing and playing.toString() == ref.toString() else None
	info = live.info() if live else None
	rows = []
	last = -1
	for i in range(numar):
		event = info.getEvent(i) if info and i < 2 else None
		if not event or event.getBeginTime() <= last:
			event = cache.lookupEventTime(ref, last, int(i > 0)) if cache else None
		if not event or event.getBeginTime() <= last:
			break
		last = event.getBeginTime()
		end = last + event.getDuration()
		hours = "%s - %s" % (strftime("%H:%M", localtime(last)), strftime("%H:%M", localtime(end)))
		rows.append((event.getEventName(), hours, D.dinEveniment(event)))
	return rows


class LeagaPostereLista(LeagaPoster):
	def __init__(self, ecran):
		from Components.config import config
		self.alegere = config.usage.hds_lista_postere
		self.ascunse = []
		self.rezervare = None
		self.coada = []
		self.ultima = None
		super().__init__(ecran, None)
		self.optiuni = [self.alegere]
		for key in ("hds_lista_rand_tehnic", "hds_lista_panou_stanga", "hds_lista_frecventa_pro", "hds_lista_descriere_extinsa"):
			opt = getattr(config.usage, key, None)
			if opt is not None:
				self.optiuni.append(opt)
		for opt in self.optiuni:
			opt.addNotifier(self._notificare, initial_call=False)
		ecran.servicelist.connectSelChanged(self.schimba)

	def _activ(self):
		mod = self.alegere.value
		if mod not in ("3", "4", "4_dreapta") or not P.activ():
			return False
		if mod != "3":
			return True
		from Components import HdsTemaTv
		return HdsTemaTv.activa() == "pro"

	def _elibereazaDreapta(self):
		# ChannelSelection survives EXIT. Release the four decoded portraits with the panel.
		if self.dialog and self.dialog.dreapta:
			self.ecran.session.deleteDialog(self.dialog)
			self.dialog = None

	def _reface(self):
		if self.rezervare:
			r, inst, initial, redus = self.rezervare
			self.rezervare = None
			if getattr(r, "instance", None) is inst and inst.size().height() == redus:
				self._inaltime(r, initial)
		# Only mask native widgets. The renderer still owns its logical visibility.
		for renderer, inst in self.ascunse:
			if getattr(renderer, "instance", None) is inst and renderer.visible:
				inst.show()
				if type(renderer).__name__ == "RunningText":
					renderer.onShow()
		self.ascunse.clear()
		self.coada.clear()
		self.ultima = None

	def schimba(self):
		self._schimbaVersiune()
		self.ceas.stop()
		if self.dialog:
			self.dialog.hide()
		self._reface()
		if self.viu and self._activ():
			self.ceas.start(90, True)
		else:
			self._elibereazaDreapta()

	def ascunde(self):
		super().ascunde()
		self._reface()
		self._elibereazaDreapta()

	def inchide(self):
		self.ecran.servicelist.disconnectSelChanged(self.schimba)
		for opt in self.optiuni:
			opt.removeNotifier(self._notificare)
		super().inchide()

	def _inaltime(self, r, h):
		inst = r.instance
		w = inst.size().width()
		inst.resize(eSize(w, h))
		# SelectionEventInfo must not adopt a temporary viewport as a skin edit.
		aplicat = getattr(self.ecran, "_hdsPanouAplicat", {})
		if r in aplicat and aplicat[r][0] is inst:
			aplicat[r] = (inst, aplicat[r][1][:3] + (h,))
		r._layout()

	def _subDescriere(self):
		ecran = self.ecran
		f = getDesktop(0).size().height() / 1080.0
		# The optional expanded synopsis is painted last, over the key legend.
		for r in reversed(ecran.renderer):
			source = getattr(r, "source", None)
			extins = type(source).__name__ == "ConditionalShowHide" and type(source.source).__name__ == "HdsListaDescriere"
			if extins:
				source = source.source.source
			if (type(source).__name__ != "EventName" or source.source is not ecran.get("Event")
					or source.converter_arguments not in ("FullDescription", "ExtendedDescription")
					or not r.visible or not hasattr(r, "_layout") or r.instance is None):
				continue
			inst = r.instance
			p, size = inst.position(), inst.size()
			x, y, w, h = p.x(), p.y(), size.width(), size.height()
			if self.rezervare and self.rezervare[1] is inst and h == self.rezervare[3]:
				h = self.rezervare[2]
			lista = ecran.servicelist.instance
			if lista is None:
				return None
			if hasattr(lista, "position"):
				limita = lista.position().x() + lista.size().width() + round(12*f)
				w -= max(0, limita-x)
				x = max(x, limita)
			initial = h
			tehnic = ecran.get("hdsTpAles")
			if not extins and tehnic is not None:
				for other in ecran.renderer:
					if getattr(other, "source", None) is tehnic and other.visible and other.instance is not None:
						top = other.instance.position().y()
						if top > y:
							h = min(h, top-y-round(4*f))
			# Keep complete lines of scrolling text and the original bottom margin.
			rand = max(1, round(38*f))
			interval = round(6*f)
			inaltime = max(1, (h-interval-round(100*f))//rand)*rand
			banda = h-inaltime-interval
			if banda < round(96*f) or w < round(540*f):
				return None
			return (x, y+inaltime+interval, w, banda), (r, inst, initial, inaltime)

	def _caseta(self):
		# Use the original title box, even when the description was shifted towards the list.
		ecran = self.ecran
		f = getDesktop(0).size().height() / 1080.0
		for r in ecran.renderer:
			source = getattr(r, "source", None)
			if type(source).__name__ != "EventName" or source.converter_arguments != "Name" or source.source is not ecran["Event"]:
				continue
			box = getattr(ecran, "_hdsPanouGeometrie", {}).get(r)
			if not box or r.instance is None:
				continue
			x, y, w, _h = box
			# The full-screen list reserves more space at the bottom for its colour keys.
			if abs(w-round(624*f)) <= 1:
				return x, y-round(6*f), w, round(336*f)
			if abs(w-round(640*f)) <= 1:
				return x-round(4*f), y-round(6*f), w, round(356*f)

	def _dreapta(self):
		"""Replace the guide below the preview without resizing the service list."""
		ecran = self.ecran
		lista = ecran.servicelist.instance
		if lista is None:
			return None
		f = getDesktop(0).size().height() / 1080.0
		if getattr(ecran, "hdsCascada", None):
			# The guide in the third column has four labels instead of EventName renderers.
			first = getattr(ecran.get("columns_event0"), "instance", None)
			last = getattr(ecran.get("columns_event3"), "instance", None)
			if first is None or last is None:
				return None
			x, y = first.position().x(), first.position().y()
			w = first.size().width()
			h = last.position().y() + last.size().height() - y
		else:
			box = self._caseta()
			if not box:
				return None
			x, y, w, h = box
			if abs(w-round(640*f)) <= 1:
				# Cover the shifted synopsis too, leaving the colour keys below.
				x, y = x-round(24*f), y+round(10*f)
				w, h = round(672*f), round(344*f)
		left = max(x, lista.position().x()+lista.size().width()+round(4*f))
		right = min(x+w, ecran.instance.size().width())
		if right-left >= round(520*f) and y >= 0 and h >= round(300*f) and y+h <= ecran.instance.size().height():
			return left, y, right-left, h

	def _acopera(self, x, y, w, h):
		surse = [self.ecran[k] for k in ("Event", "hdsDespreAles", "hdsDespreAles2", "hdsTpAles") if k in self.ecran]
		for r in self.ecran.renderer:
			inst = r.instance
			if inst is None or not r.visible:
				continue
			p, s = inst.position(), inst.size()
			if p.x() < x+w and p.x()+s.width() > x and p.y() < y+h and p.y()+s.height() > y:
				source = r.source
				while source is not None:
					if any(source is item for item in surse):
						inst.hide()
						self.ascunse.append((r, inst))
						break
					source = getattr(source, "source", None)

	def _cauta(self):
		if not self.viu or not self._activ():
			return
		ref = self.ecran.getCurrentSelection()
		dreapta = self.alegere.value == "4_dreapta"
		numar = 4 if dreapta else int(self.alegere.value)
		if dreapta:
			box, rezervare = self._dreapta(), None
		elif numar == 4:
			box, rezervare = self._subDescriere() or (None, None)
		else:
			box, rezervare = self._caseta(), None
		if not box or not ref or not ref.valid() or ref.flags & (ref.isDirectory | ref.isMarker):
			self._schimbaVersiune()
			self._reface()
			if self.dialog:
				self.dialog.hide()
			return
		rows = _programeLista(self.ecran, ref, numar)
		self.ceas.start(15000, True)
		p = self.ecran.instance.position()
		key = ref.toString(), box, numar, rows, rezervare, p.x(), p.y()
		if self.ultima == key:
			self._pas()
			return
		self._schimbaVersiune()
		self._reface()
		if not rows:
			if self.dialog:
				self.dialog.hide()
			return
		x, y, w, h = box
		if self.dialog and (self.dialog.format != (numar, w, h) or self.dialog.dreapta != dreapta):
			self.ecran.session.deleteDialog(self.dialog)
			self.dialog = None
		if not self.dialog:
			self.dialog = self.ecran.session.instantiateDialog(PostereLista, numar, w, h, dreapta)
		if self.dialog is None:
			return
		self.ultima = key
		for i in range(numar):
			title, hours, info = rows[i] if i < len(rows) else ("", "", None)
			label = _("Acum") if i == 0 else _("Urmează") + (" +%d" % (i-1) if i > 1 else "")
			self.dialog["ora%d" % i].setText(label + "\n" + (hours.replace(" - ", "-") if numar == 4 else hours))
			self.dialog["titlu%d" % i].setText(title or _("Fără date"))
			self.dialog["sursa%d" % i].setText("")
			self.dialog["afis%d" % i].hide()
			if info:
				self.coada.append((i, info))
		# A single full lookup already checks local storage first.
		self.locale = len(self.coada) if len(self.coada) > 1 else 0
		self.dialog.instance.move(ePoint(p.x()+x, p.y()+y))
		if rezervare:
			self.rezervare = rezervare
			self._inaltime(rezervare[0], rezervare[3])
		else:
			self._acopera(*box)
		self.dialog.show()
		self._pas()

	def _pas(self):
		if not self.coada or self.in_lucru:
			return
		i, info = self.coada[0]
		v = self.versiune
		local = self.locale > 0
		self.in_lucru = True

		def gata(rez):
			if v != self.versiune:
				return
			self.in_lucru = False
			if not self.viu or not self._activ():
				return
			if local:
				self.locale -= 1
				if not rez or not rez.get("cale"):
					# Keep missing slots in order behind the remaining local reads.
					self.coada.append(self.coada.pop(0))
					self._pas()
					return
			elif rez is None:
				self.ceas.start(800, True)
				return
			self.coada.pop(0)
			if rez.get("cale"):
				from Tools.LoadPixmap import LoadPixmap
				px = LoadPixmap(rez["cale"])
				if px is not None:
					afis = self.dialog["afis%d" % i]
					afis.instance.setPixmap(px)
					afis.show()
					self.dialog["sursa%d" % i].setText(rez.get("surse", ""))
			self._pas()

		D.Cautare(gata).porneste(P.cautaLocal if local else P.cauta, info)


def leagaLista(ecran):
	def eveniment():
		ref = ecran.getCurrentSelection()
		if not ref or not ref.valid() or ref.flags & (ref.isDirectory | ref.isMarker):
			return None
		try:
			nav = ecran.session.nav
			activ = nav.getCurrentlyPlayingServiceReference()
			if activ and ref.toString() == activ.toString():
				service = nav.getCurrentService()
				info = service.info() if service else None
				live = info.getEvent(0) if info else None
				if live and not P.titluFaraInformatii(live.getEventName()):
					return live
		except (AttributeError, RuntimeError):
			# The player can disappear during a preview switch. Keep the row's EPG.
			pass
		event = ecran["ServiceEvent"].event
		if event and not P.titluFaraInformatii(event.getEventName()):
			return event
	return PosterCanale(ecran, eveniment)


class AfisCanale(HdsPoster):
	# Leave the channel name and the bottom key legend visible.
	factor = 0.8


class PosterCanale(LeagaPoster):
	tipDialog = AfisCanale

	def __init__(self, ecran, eveniment):
		from Components.config import config
		self.rezervate = []
		super().__init__(ecran, eveniment, "canale")
		self.optiuni = []
		for key in ("hds_lista_postere", "hds_aspect_postere"):
			opt = getattr(config.usage, key, None)
			if opt is not None:
				opt.addNotifier(self._notificare, initial_call=False)
				self.optiuni.append(opt)

	def _cauta(self):
		# Explicit multi-poster layouts own the same area.
		from Components.config import config
		if getattr(getattr(config.usage, "hds_lista_postere", None), "value", "0") != "0":
			return
		panouri = getattr(P, "panouri", None) or getattr(P, "lateral", None)
		if panouri and panouri(lista=True):
			return
		super()._cauta()

	def schimba(self):
		self._reface()
		super().schimba()

	def ascunde(self):
		self._reface()
		super().ascunde()

	def inchide(self):
		for opt in self.optiuni:
			opt.removeNotifier(self._notificare)
		super().inchide()

	def _reface(self):
		for r, inst, pos, size, nx, nw in self.rezervate:
			if getattr(r, "instance", None) is not inst:
				continue
			# A reskin may already have replaced the temporary geometry.
			if inst.position().x() == nx and inst.size().width() == nw:
				if nx != pos.x():
					inst.move(ePoint(pos.x(), inst.position().y()))
				inst.resize(eSize(size.width(), inst.size().height()))
				if callable(getattr(r, "_layout", None)):
					r._layout()
		self.rezervate.clear()

	def _pozitie(self, w, h, desktop):
		"""Anchor to the description in both native list sizes, below the video and channel name."""
		self._reface()
		renderers = self.ecran.renderer
		def argument(r):
			return getattr(getattr(r, "source", None), "converter_arguments", "")
		desc = next((r.instance for r in renderers if getattr(r, "instance", None) is not None
			and argument(r) in ("FullDescription", "ExtendedDescription")), None)
		if desc is None or desc.size().width() < 2 * w:
			return
		f = desktop.height() / 1080.0
		offset = self.ecran.instance.position()
		x = desc.position().x() + desc.size().width() - w
		y = desc.position().y() - round(144 * f)
		px, py = offset.x() + x, offset.y() + y
		if px < 0 or py < 0 or px + w > desktop.width() or py + h > desktop.height():
			return
		right = x - round(16 * f)
		for r in renderers:
			inst = getattr(r, "instance", None)
			if inst is None or not (hasattr(inst, "calculateSize") or callable(getattr(r, "_layout", None))
					or type(r).__name__ == "Progress"):
				continue
			p, s = inst.position(), inst.size()
			if p.x() >= x + w or p.x() + s.width() <= right or p.y() >= y + h or p.y() + s.height() <= y:
				continue
			# Keep the remaining time on the same row as start time and duration.
			nx = p.x()
			if argument(r) == "Remaining":
				nx = max(desc.position().x() + round(216 * f), right - s.width())
			if nx >= right:
				continue
			nw = right - nx
			self.rezervate.append((r, inst, p, s, nx, nw))
			if nx != p.x():
				inst.move(ePoint(nx, p.y()))
			inst.resize(eSize(nw, s.height()))
			if callable(getattr(r, "_layout", None)):
				r._layout()
		return px, py
