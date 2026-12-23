# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Native channel list view. The optional IPTV browser has its own lifecycle."""
import time

from enigma import eTimer, eServiceReference
from Components.Label import Label
from Tools.ScaledSkin import scaledSkin


def skinCascada():
	"""A single native service list moves between the two equal navigation panes."""
	xml = ['<screen name="HdsCascada" position="0,0" size="1920,1080" flags="wfNoBorder" backgroundColor="#080e1c">']
	def box(x, y, w, h, color="#151c2d", source=None):
		tag = 'widget source="%s" render="FixedLabel"' % source if source else 'eLabel'
		xml.append('<%s position="%d,%d" size="%d,%d" backgroundColor="%s" cornerRadius="12" zPosition="1"' %
			(tag, x, y, w, h, color))
		xml.append('><convert type="ConditionalShowHide" /></widget>' if source else ' />')
	def label(name, x, y, w, h, size=32, color="#f0f3ff", source=False, extra=""):
		attr = 'source="%s" render="Label"' % name if source else 'name="%s"' % name
		xml.append('<widget %s position="%d,%d" size="%d,%d" font="HdsRegular;%d" foregroundColor="%s" '
			'transparent="1" valign="center" noWrap="1" zPosition="4"%s />' % (attr, x, y, w, h, size, color, extra))
	box(60, 42, 1800, 84)
	box(60, 954, 1800, 80)
	for i, (name, x, w) in enumerate((("Tv", 90, 72), ("Radio", 170, 140), ("G0", 326, 202),
			("G1", 540, 244), ("G2", 796, 252), ("G3", 1060, 260), ("G4", 1332, 166))):
		key = "hdsCap" + name
		label(key, x, 48, w, 66, 30, "#c8d3e8", True)
		label(key + "Ales", x, 48, w, 66, 30, "#7edcff", True)
		if i >= 2:
			box(x, 109, w - 24, 5, "#7edcff", key + "Cursor")
	label("hdsCapCauta", 1510, 48, 330, 66, 30, "#c8d3e8", True)
	box(90, 109, 200, 5, "#7edcff", "hdsCapFocusFila")
	box(1510, 109, 310, 5, "#7edcff", "hdsCapFocusCauta")
	for x, key in zip((60, 666, 1272), ("sources", "channels", "selected")):
		box(x, 150, 588, 780)
		# a long source or channel name ("Canale de pe Ku-band Eutelsat 10B") gets smaller letters instead of being cut
		label("columns_" + key, x + 24, 162, 540, 76, 36, extra=' fontScale="size;-12"')
		box(x + 24, 238, 540, 2, "#33415e")
	for i in range(6):
		xml.append('<widget name="columns_focus%d" position="684,%d" size="552,108" backgroundColor="#374ea1" cornerRadius="12" zPosition="2" />' % (i, 258 + 108*i))
		# CSC1912A: "1,5°E Ku-band Belintersat 1 · 68 canale" was cut at the right edge; smaller letters instead
		label("columns_side%d" % i, 90, 258 + 108*i, 528, 108, extra=' fontScale="size;-12"')
		label("columns_next%d" % i, 696, 258 + 108*i, 528, 108)
	xml.append('<widget name="list" position="684,258" size="552,648" serviceItemHeight="108" serviceNumberFont="HdsCond;28" '
		'serviceNameFont="HdsRegular;34" serviceInfoFont="HdsRegular;27" foregroundColor="#e9efff" backgroundColor="#151c2d" '
		'backgroundColorSelected="#374ea1" foregroundColorSelected="white" itemCornerRadiusSelected="12" '
		'itemBorderColorSelected="#849cfa" itemBorderWidthSelected="2" scrollbarMode="showOnDemand" scrollbarWidth="6" zPosition="3" />')
	label("hdsListaGoala", 696, 264, 524, 98, 28, "#c8d3e8", True)
	xml.append('<widget source="session.VideoPicture" render="Pig" position="1296,258" size="540,304" backgroundColor="transparent" zPosition="3" />')
	for i in range(4):
		label("columns_event%d" % i, 1296, 580 + i*81, 540, 78, 30, "#7df6ba" if not i else "#d9e3fa")
	for i, color in enumerate(("#ff7f86", "#65dfa0", "#ffdb67", "#89adff")):
		x = 90 + 345*i
		box(x, 984, 20, 20, color)
		label("key_" + ("red", "green", "yellow", "blue")[i], x + 36, 962, 294, 64, 30)
	label("key_text", 1470, 962, 368, 64, 28, "#c8d3e8", True)
	xml.append("</screen>")
	return scaledSkin("".join(xml), 1920)


class Cascada:
	"""View of ChannelSelection. No key map, zap, source catalogue or saved path."""
	def __init__(self, screen):
		self.screen = screen
		self.context = None
		self.side = self.middle = ()
		self.folder = None
		self.timer = None
		self.numbers = None
		self.translation = None
		screen.skinName = ["HdsCascada"]
		screen.skin = skinCascada()
		screen.servicelist.hdsCascada = True
		screen["columns_sources"] = Label(_("Surse"))
		screen["columns_channels"] = Label(_("Canale"))
		screen["columns_selected"] = Label("")
		for prefix, n in (("side", 6), ("next", 6), ("event", 4)):
			for i in range(n):
				screen["columns_%s%d" % (prefix, i)] = Label("")
		for i in range(6):
			screen["columns_focus%d" % i] = Label("")
			screen["columns_focus%d" % i].hide()
		screen.servicelist.connectSelChanged(self.changed)
		screen.onShown.append(self.opened)
		screen.onHide.append(self.closed)
		screen.onClose.append(self.closed)

	def closed(self):
		if self.translation is not None:
			for element in (self.translation.epg, self.translation.epg_lista):
				element.removeNotifier(self.hdsTraducereEpg)
			self.translation = None
		if self.timer is not None:
			self.timer.stop()
			self.timer.callback.remove(self.draw)
			self.timer = None
		self.context = self.folder = None
		self.side = self.middle = ()

	def opened(self):
		self.context = None
		if self.translation is None:
			try:
				from Components.config import config
				s = config.hds_traducere
			except (ImportError, AttributeError, KeyError):
				s = None
			if getattr(s, "epg_lista", None) is not None:
				self.translation = s
				for element in (s.epg, s.epg_lista):
					element.addNotifier(self.hdsTraducereEpg, initial_call=False)
		if self.timer is None:
			self.timer = eTimer()
			self.timer.callback.append(self.draw)
		# CSC1912A: onShown runs in execBegin, before the session shows the window, so the columns are filled now and the
		# first frame is already complete (the 45 ms timer drew them ~250 ms after the empty frame on a Zgemma H8.2H Plus:
		# two paints, the second one visible). Cursor moves keep the timer (changed).
		if self.screen.execing:
			self.timer.stop()
			self.draw()
		else:
			self.changed()

	def changed(self):
		if self.timer is not None and self.screen.execing:
			self.timer.start(45, True)

	def rows(self, prefix, names, count=6, selected=-1):
		for i in range(count):
			item = self.screen["columns_%s%d" % (prefix, i)]
			item.setText(("›  " if selected == i else "") + (names[i] or "") if i < len(names) else "")

	def children(self, ref):
		s = self.screen
		from Screens.ChannelSelection import hdsDosarCanaleLoc, hds_nume_de_umplutura
		if s.hdsLocAntet(ref) is not None and hdsDosarCanaleLoc(ref):
			# a satellite, cable or terrestrial header already read (hdsCanaleLoc, kept until lamedb changes): the same
			# rows, in the same order, as after OK enters it (CSL1812A)
			memo = getattr(s, "_hdsSatelitiMemo", None) or {}
			cheie = ref.toCompareString() if hasattr(ref, "toCompareString") else ref.toString()
			gata = memo.get("canale", {}).get(cheie)
			if gata is not None:
				return [(s.getServiceName(r), r) for r in gata[:6]]
		# Never ask getContent for all the channels in a large folder.
		from enigma import eServiceCenter
		it = eServiceCenter.getInstance().list(ref)
		items = []
		if it is not None:
			for i in range(64):
				child = it.getNext()
				if not child.valid():
					break
				if child.flags & eServiceReference.isMarker:
					continue
				name = s.getServiceName(child)
				# rows without a usable name (".", ".1.", none) are not shown in lists made from lamedb either
				if not child.flags & eServiceReference.isDirectory and hds_nume_de_umplutura(name):
					continue
				items.append((name, child))
				if len(items) == 6:
					break
		return items

	def title(self, ref, folder):
		"""Middle column title: the source whose channels are shown (CSL1812A, Eduard 18.12.2026: "Canale de pe Hotbird",
		"de pe cablu"). The highlighted folder while choosing, the entered folder inside it, plain "Canale" otherwise."""
		s = self.screen
		source = ref if folder else (s.servicePath[-1] if len(s.servicePath) > 1 else None)
		if source is None or not source.valid() or not source.flags & eServiceReference.isDirectory:
			return _("Canale")
		from Screens.ChannelSelection import HDS_POZ_CABLU, HDS_POZ_TERESTRU, hdsDosarCanaleLoc
		if hdsDosarCanaleLoc(source):
			poz = source.getUnsignedData(4) >> 16
			if poz == HDS_POZ_CABLU:
				return _("Canale de pe cablu")
			if poz == HDS_POZ_TERESTRU:
				return _("Canale terestre")
			return _("Canale de pe %s") % self.satelliteName(poz)
		# header rows carry an open/closed sign and the channel count: only the name stays
		name = (s.getServiceName(source) or "").lstrip("+-\u2212 ").split(" \u00b7 ")[0].strip()
		if not name:
			return _("Canale")
		if "(provider ==" in source.getPath():
			return _("Canale de la %s") % name
		return _("Canale din %s") % name

	@staticmethod
	def satelliteName(poz):
		"""Short satellite name for the title: 'Hotbird 13F/13G' from '13.0E Hotbird 13F/13G'; the position when the
		tuner list has no name for it."""
		from Components.HdsGrade import pozitieDinNume, pozitieOrbitala
		try:
			from Components.NimManager import nimmanager
			desc = nimmanager.getSatDescription(poz)
		except Exception:
			desc = None
		if desc:
			try:
				rest = pozitieDinNume(desc)[1]
			except Exception:
				rest = desc
			if rest and rest.strip():
				return rest.strip()
		return pozitieOrbitala(poz) or str(poz)

	def sources(self, root):
		s = self.screen
		self.numbers = None
		action = "satellite"
		if s.hdsPeRadacinaSateliti():
			pos = s.hdsIndexCurent()
			current = next((p for p, start, first, last in s.hdsBlocuri if start <= pos <= last), None)
			items = [(r.getName().lstrip("+-− "), p) for p, r in s.hdsIntrariSateliti]
		elif len(s.servicePath) == 2 and s.hdsIntrariSateliti and s.servicePath[0] == eServiceReference(s.hdsSatelitiRefStr()):
			# inside a location of "Satellites" (CSL1812A): the left column keeps every location, the entered one marked;
			# a click enters another one (action "parent": up to the locations, then OK on that header)
			action = "parent"
			current = root
			items = [(self.locationName(p, r), r) for p, r in s.hdsIntrariSateliti]
		elif len(s.servicePath) > 1:
			action = "parent"
			current = root
			items = self.children(s.servicePath[-2])
			if not any(r == root for name, r in items):
				items = items[:5] + [(s.getServiceName(root), root)]
		else:
			action = "all"
			current = root
			items = [(_("All"), root)] if root is not None else []
			if root is not None:
				from Screens.ChannelSelection import hds_fel_extra, hds_ordoneaza_sateliti
				sat = eServiceReference(s.hdsSatelitiRefStr())
				places = []
				from enigma import eServiceCenter
				it = eServiceCenter.getInstance().list(sat)
				for attempt in range(12):
					if it is None or len(places) == 3:
						break
					r = it.getNext()
					if not r.valid():
						break
					if hds_fel_extra(r.getPath()) is None:
						places.append((r.getUnsignedData(4) >> 16, (s.hdsNumeLoc(r), r)))
				items.extend(hds_ordoneaza_sateliti(places))
		index = next((i for i, (_, r) in enumerate(items) if r == current), -1)
		start = max(0, min(index - 2, len(items) - 6))
		visible = items[start:start+6]
		names = [name for name, r in visible]
		self.side = [(action, r) for name, r in visible]
		if len(s.servicePath) == 1:
			for name, group in ((_("Favorite"), 3), (_("Radio") if s.mode == 0 else _("TV"), None),
					(_("Provider"), 2), (_("Satellites"), 1)):
				if name not in names and len(names) < 6:
					names.append(name)
					self.side.append(("group", group))
		self.rows("side", names, selected=index - start)

	def locationName(self, poz, ref):
		"""Left column inside a location: the name and the channel count read now (the header rows keep the text of the
		last fill of the satellite list, which may be from before the numbers were ready at boot or before a scan)."""
		s = self.screen
		from Screens.ChannelSelection import hdsDosarCanaleLoc
		if not hdsDosarCanaleLoc(ref):
			return ref.getName().lstrip("+-\u2212 ")
		name = s.hdsNumeLoc(ref)
		if self.numbers is None:
			try:
				self.numbers = s.hdsNumerePeLocuri() or {}
			except Exception as e:
				print("[HdsCascada] numerele locurilor: %s" % e)
				self.numbers = {}
		n = self.numbers.get(poz)
		return u"%s \u00b7 %s" % (name, s.hdsTextNumar(n)) if n is not None else name

	def satellite(self, ref):
		# Use the native expanded block directly. Fall back to the real widget for
		# edited, filtered or mixed blocks where indices no longer match.
		s = self.screen
		if getattr(s, "movemode", False) or getattr(s, "bouquet_mark_edit", 0):
			return None
		memo = getattr(s, "_hdsSatelitiMemo", None)
		if not memo:
			return None
		pos = s.hdsIndexCurent()
		for place, header, first, last in s.hdsBlocuri:
			if not (first <= pos <= last or pos == header < last):
				continue
			group = next((r for p, r in s.hdsIntrariSateliti if p == place), None)
			if group is None:
				break
			key = group.toCompareString() if hasattr(group, "toCompareString") else group.toString()
			items = memo["canale"].get(key)
			index = pos - first if pos != header else -1
			if not items or len(items) != last-first+1 or (index >= 0 and items[index] != ref):
				break
			begin = max(0, min(index-2, len(items)-6))
			self.middle = items[begin:begin+6]
			return [s.getServiceName(r) for r in self.middle], index-begin
		return None

	def click(self, name, double):
		"""Only the visible references are retained. The native list owns navigation."""
		s = self.screen
		result = {"facut": "nimic", "ecran": type(s).__name__, "lista": "list"}
		if self.timer is None or s.pathChangeDisabled or not s.execing:
			return result
		s.hdsCapInLista()
		if name.startswith("columns_event"):
			if s[name].getText() and hasattr(s, "showEPGList"):
				s.showEPGList()
				result["facut"] = "buton"
			return result
		if name.startswith("columns_side"):
			i = int(name[-1])
			if i >= len(self.side):
				return result
			action, target = self.side[i]
			if action == "group":
				if target is None:
					s.hdsComutaLista(False)
				else:
					s.hdsAlegeGrupa(target)
			elif action == "parent":
				if len(s.servicePath) < 2 or not target.flags & eServiceReference.isDirectory:
					return result
				if target == s.getRoot():
					# the source already shown in the middle
					result["facut"] = "buton"
					return result
				s.keyGoUp()
				if s.hdsPuneCursorul(target):
					s.channelSelected()
			elif action == "all" and target == s.getRoot():
				s.showAllServices()
			else:
				if action == "all":
					target = target.getUnsignedData(4) >> 16
					s.showSatellites()
					if len(s.servicePath) > 1 and s.hdsPeSatelitDirect():
						# GREEN reopened the remembered location: back to the locations, then into the chosen one
						s.keyGoUp()
				header = next((r for place, r in s.hdsIntrariSateliti if place == target), None)
				if s.hdsPuneCursorul(header) and target not in s.hdsDeschise:
					s.channelSelected()
			result["facut"] = "buton"
		elif name.startswith(("columns_next", "columns_focus")):
			i = int(name[-1])
			if i >= len(self.middle):
				return result
			ref = self.middle[i]
			current = s.getCurrentSelection()
			if self.folder is not None:
				if current != self.folder:
					return result
				s.channelSelected()
				if not s.execing:
					return result
			if s.hdsPuneCursorul(ref):
				result.update(facut="selectie", rand=s.hdsIndexCurent())
				if double or current == ref:
					s.channelSelected()
					result["facut"] = "ok"
		return result

	def hdsTraducereEpg(self, element=None):
		# A reply may belong to a previous selection. Resolve the visible channel again.
		if self.translation is None or self.timer is None or not self.screen.execing:
			return
		if element is None and not (self.translation.epg.value and self.translation.epg_lista.value):
			return
		ref = self.screen.getCurrentSelection()
		if ref is not None and ref.valid() and not ref.flags & (eServiceReference.isDirectory | eServiceReference.isMarker):
			self.rows("event", self.schedule(ref), 4)

	def schedule(self, ref):
		from enigma import eEPGCache
		cache = eEPGCache.getInstance()
		event = cache.lookupEventTime(ref, -1, 0)
		if event is None:
			event = cache.lookupEventTime(ref, -1, 1)
		rows = []
		while event is not None and len(rows) < 4:
			begin = event.getBeginTime()
			title = event.getEventName()
			s = self.translation
			if not rows and title and s is not None and s.epg_lista.value and s.epg.value and begin <= time.time() < begin + event.getDuration():
				from Components import HdsTraducereEpg
				title = HdsTraducereEpg.text("titlu", title, self)
			rows.append(time.strftime("%H:%M", time.localtime(begin)) + "   " + title)
			event = cache.lookupEventTime(ref, begin, 1)
			if event is not None and event.getBeginTime() <= begin:
				break
		return rows or [_("Fără program în ghid")]

	def draw(self):
		s = self.screen
		if not s.execing or s.servicelist.instance is None:
			return
		from enigma import ePoint
		ref = s.getCurrentSelection()
		valid = ref is not None and ref.valid()
		directory = valid and bool(ref.flags & eServiceReference.isDirectory)
		channel = valid and not directory and not (ref.flags & eServiceReference.isMarker)
		# Expanded satellite groups contain headers and services in the same list.
		# Keep that live list in the middle, so services never appear in both panes.
		expanded = s.hdsPeRadacinaSateliti() and any(first <= end for _, _, first, end in s.hdsBlocuri)
		self.middle = ()
		self.folder = None
		block = self.satellite(ref) if expanded and valid else None
		folder = (directory or s.hdsEsteRandulToate(ref)) and not expanded
		for i in range(6):
			focus = s["columns_focus%d" % i]
			if block and i == block[1]:
				focus.show()
			else:
				focus.hide()
		if block:
			s.servicelist.hide()
		else:
			s.servicelist.show()
		w = s.instance.size().width()
		s.servicelist.instance.move(ePoint(round((78 if folder else 684)*w/1920), round(258*w/1920)))
		s["columns_selected"].setText(s.getServiceName(ref) if channel else _("Previzualizare"))
		s["columns_channels"].setText(self.title(ref if valid else None, folder))
		if folder:
			self.context = None
			self.side = ()
			self.folder = ref
			self.rows("side", [])
			if s.hdsEsteRandulToate(ref):
				ref = eServiceReference(s.service_types + " ORDER BY name")
			from Screens.ChannelSelection import HDS_POZ_IPTV
			if s.hdsLocAntet(ref) == HDS_POZ_IPTV:
				# Use the same sources as OK, including manually linked bouquets.
				from Components import HdsIptvSurse
				children = self.children(ref) if HdsIptvSurse.radacinaInLista() else []
				if len(children) < 6:
					children.extend((s.getServiceName(r), r) for r in s.hdsRanduriIptvOm(6-len(children)))
			else:
				children = self.children(ref)
			self.middle = [r for name, r in children]
			self.rows("next", [name for name, r in children])
		else:
			self.rows("next", block[0] if block else [], selected=block[1] if block else -1)
			root = s.getRoot()
			path = root.toString() if root is not None else ""
			if s.hdsPeRadacinaSateliti() or self.context != path:
				self.sources(root)
				self.context = path
		self.rows("event", self.schedule(ref) if channel else [], 4)
		if channel and self.timer is not None:
			self.timer.start(60000, True)
