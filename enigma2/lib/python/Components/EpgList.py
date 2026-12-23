# Modified by moneasoftware.com and hdsatelit.com, 2026
from .HTMLComponent import HTMLComponent
from .GUIComponent import GUIComponent

from enigma import eEPGCache, eListbox, eListboxPythonMultiContent, \
	RT_HALIGN_LEFT, RT_HALIGN_RIGHT, RT_HALIGN_CENTER, RT_VALIGN_CENTER


from time import localtime, time
from ServiceReference import ServiceReference
from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN
import skin
from skin import getListFont, hasListFont, getParameterFromSkin
from Components.HdsGhidStil import Stil, oraSeara

# the titles of the rows go through the automatic translation of the guide (Components/HdsTraducereEpg.py, "Tradu
# EPG"): only the rows being drawn are built here, so only the visible rows are translated; the translation from
# memory or the original at once, and the list is drawn again when a translation arrives (hdsTraducereEpg)
try:
	from Components import HdsTraducereEpg as _E
except Exception:
	_E = None

# the old OE-Alliance names of two guide settings, read by plugins (EPGSearch: the event font size and the rows per
# page of its list); the guide of the image does not use them
from Components.config import config, ConfigSubsection, ConfigSelectionNumber
if not hasattr(config, "epgselection"):
	config.epgselection = ConfigSubsection()
if not hasattr(config.epgselection, "enhanced_eventfs"):
	config.epgselection.enhanced_eventfs = ConfigSelectionNumber(default=0, stepwidth=1, min=-8, max=10, wraparound=True)
if not hasattr(config.epgselection, "enhanced_itemsperpage"):
	config.epgselection.enhanced_itemsperpage = ConfigSelectionNumber(default=16, stepwidth=1, min=0, max=40, wraparound=True)

# The rows are drawn here; the skin can set their look (defaults = the 2011 look):
#   <alias name="EPGList0"/>: font of the events and row height (HDSatelit name); on the widget, as other skins write it,
#   EventFontSingle= (one channel and similar events) and EventFontMulti= (all channels) replace that font
#   <alias name="EPGList1"/>: font of the start and end time in the list of all channels
#   <hdsparameters>: EPGListIcon (x,y,w,h of the timer clock; x from the start of its column, the text moves
#   right of it; in the list of all channels the clock sits at the right end of the channel column) and
#   EPGListProgress (the height of the progress bar, centered in the row), EPGListSingleColumns and
#   EPGListMultiColumns (left margin, width of the day or channel column, width of the time column, space between
#   columns) and EPGListImage (the timer clocks). With EPGList0 in the skin the texts are centered in the row.

EPG_TYPE_SINGLE = 0
EPG_TYPE_MULTI = 1
EPG_TYPE_SIMILAR = 2

class Rect:
	def __init__(self, x, y, width, height):
		self.__left = x
		self.__top = y
		self.__width = width
		self.__height = height

	def left(self):
		return self.__left

	def top(self):
		return self.__top

	def height(self):
		return self.__height

	def width(self):
		return self.__width

	# the OE-Alliance names (plugins that draw their own rows, EPGSearch: r.x, r.w)
	x = property(left)
	y = property(top)
	w = property(width)
	h = property(height)

class EPGList(HTMLComponent, GUIComponent):
	def __init__(self, type=EPG_TYPE_SINGLE, selChangedCB=None, timer = None):
		self.days = (_("Mon"), _("Tue"), _("Wed"), _("Thu"), _("Fri"), _("Sat"), _("Sun"))
		self.timer = timer
		self.onSelChanged = [ ]
		if selChangedCB is not None:
			self.onSelChanged.append(selChangedCB)
		GUIComponent.__init__(self)
		self.type=type
		self.l = eListboxPythonMultiContent()
		font, height = getListFont("EPGList0", ("Regular", 22))
		self.l.setFont(0, font)
		self.l.setFont(1, getListFont("EPGList1", ("Regular", 16))[0])
		if height:
			self.l.setItemHeight(height)
		# with the fonts of the skin the texts are centered in the row
		self.valign = hasListFont("EPGList0") and RT_VALIGN_CENTER or 0
		if type == EPG_TYPE_SINGLE:
			self.l.setBuildFunc(self.buildSingleEntry)
		elif type == EPG_TYPE_MULTI:
			self.l.setBuildFunc(self.buildMultiEntry)
		else:
			assert(type == EPG_TYPE_SIMILAR)
			self.l.setBuildFunc(self.buildSimilarEntry)
		self.epgcache = eEPGCache.getInstance()
		# the timer clocks: <hdsparameters> EPGListImage ("...%s.png", %s = epgclock, epgclock_add, epgclock_pre,
		# epgclock_post, epgclock_prepost), else the 2011 ones
		def clock(key):
			return skin.getListPixmap("EPGListImage", key, resolveFilename(SCOPE_CURRENT_SKIN, 'skin_default/icons/%s.png' % key))
		self.clock_pixmap, from_skin = clock('epgclock')
		self.clock_type = from_skin and eListboxPythonMultiContent.TYPE_PIXMAP_ALPHABLEND or eListboxPythonMultiContent.TYPE_PIXMAP_ALPHATEST
		self.clock_add_pixmap = clock('epgclock_add')[0]
		self.clock_pre_pixmap = clock('epgclock_pre')[0]
		self.clock_post_pixmap = clock('epgclock_post')[0]
		self.clock_prepost_pixmap = clock('epgclock_prepost')[0]
		# the OE-Alliance list of the clocks, indexed by getPixmapForEntry (0 add, 1 pre, 2 the whole event, 3 pre and
		# post, 4 post; then the same for zap and zap+record timers, disabled, fallback): plugin rows (EPGSearchList)
		cinci = [self.clock_add_pixmap, self.clock_pre_pixmap, self.clock_pixmap, self.clock_prepost_pixmap, self.clock_post_pixmap]
		self.clocks = cinci * 3 + [self.clock_pixmap, self.clock_pixmap]
		self.selclocks = self.clocks
		self.wasEntryAutoTimer = False
		self.wasEntryIceTV = False
		# the OE-Alliance name of the event font size (plugins compute their columns from it)
		self.eventFontSizeSingle = getattr(font, "pointSize", 22) or 22
		# the clock box (x from the start of its column) and the space it takes from the text
		(self.clock_x, self.clock_y, self.clock_w, self.clock_h), skinned = getParameterFromSkin("EPGListIcon", (0, 0, 21, 21))
		self.clock_skinned = skinned

	def getEventFromId(self, service, eventid):
		event = None
		if self.epgcache is not None and eventid is not None:
			event = self.epgcache.lookupEventId(service.ref, eventid)
		return event

	def getCurrentChangeCount(self):
		if self.type == EPG_TYPE_MULTI and self.l.getCurrentSelection() is not None:
			return self.l.getCurrentSelection()[0]
		return 0

	def getCurrent(self):
		idx=0
		if self.type == EPG_TYPE_MULTI:
			idx += 1
		tmp = self.l.getCurrentSelection()
		if tmp is None:
			return ( None, None )
		eventid = tmp[idx+1]
		service = ServiceReference(tmp[idx])
		event = self.getEventFromId(service, eventid)
		return ( event, service )

	def moveUp(self):
		self.instance.moveSelection(self.instance.moveUp)

	def moveDown(self):
		self.instance.moveSelection(self.instance.moveDown)

	def connectSelectionChanged(self, func):
		if not self.onSelChanged.count(func):
			self.onSelChanged.append(func)

	def disconnectSelectionChanged(self, func):
		self.onSelChanged.remove(func)

	def selectionChanged(self):
		for x in self.onSelChanged:
			if x is not None:
				x()
#				try:
#					x()
#				except: # FIXME!!!
#					print "FIXME in EPGList.selectionChanged"
#					pass

	GUI_WIDGET = eListbox

	def applySkin(self, desktop, parent):
		self.hdsStil = Stil()
		# the event font on the widget, with the names other skins use (the other attributes go to the list box)
		mine = self.type == EPG_TYPE_MULTI and "EventFontMulti" or "EventFontSingle"
		if self.skinAttributes is not None:
			attribs = [ ]
			for (attrib, value) in self.skinAttributes:
				try:
					primit = self.hdsStil.primeste(attrib, value, skin.parseColor)
				except (ValueError, TypeError, KeyError, skin.SkinError) as e:
					skin.skinWarning('EPGList: %s=%s (%s)' % (attrib, value, e))
					primit = True
				if primit:
					continue
				if attrib in ("EventFontSingle", "EventFontMulti"):
					if attrib == mine:
						try:
							self.l.setFont(0, skin.parseFont(value, ((1, 1), (1, 1))))
						except Exception as e:
							skin.skinWarning("EPGList: %s=\"%s\" not applied (%s)" % (attrib, value, e))
				else:
					attribs.append((attrib, value))
			self.skinAttributes = attribs
		for nume, index in (('EventFontVertical', 0), ('TimeFontVertical', 2), ('ServiceFontInfobar', 3),
				('EntryFontInfobar', 0), ('EventFontInfobar', 0)):
			font = self.hdsStil.valori.get(nume)
			if font:
				self.l.setFont(index, skin.parseFont('%s;%d' % font, ((1, 1), (1, 1))))
		return GUIComponent.applySkin(self, desktop, parent)

	def hdsStilRand(self, res, inceput, durata, service, eventId):
		stil = getattr(self, 'hdsStil', None)
		if stil is None or not stil.valori or inceput is None:
			return res
		acum = time()
		from Components import HdsGhidGrila as G
		fel = G.felTemporizator(G.marcajeTemporizatoare(getattr(self.timer, 'timer_list', ())),
			G.cheie(service), (eventId, inceput, durata or 0, ''))
		for i, rand in enumerate(res):
			if not isinstance(rand, tuple) or rand[0] != eListboxPythonMultiContent.TYPE_TEXT:
				continue
			r = list(rand) + [None] * max(0, 12 - len(rand))
			fond, text = stil.emisiune(inceput, durata or 0, acum, False, fel, r[10], r[8])
			fondAles, textAles = stil.emisiune(inceput, durata or 0, acum, True, fel, r[11], r[9])
			if self.type != EPG_TYPE_MULTI and rand[1] < self.descr_rect.left():
				if 'TimeFontVertical' in stil.valori:
					r[5] = 2
				seara = oraSeara(inceput)
				prefix = 'PrimeTime' if inceput <= seara < inceput + (durata or 0) else 'Time'
				fond = stil.culoare(prefix + 'BackgroundColor', fond)
				text = stil.culoare(prefix + 'ForegroundColor', text)
			elif self.type == EPG_TYPE_MULTI and rand[1] == self.service_rect.left():
				fond = stil.culoare('ServiceBackgroundColor', fond)
				text = stil.culoare('ServiceForegroundColor', text)
				if 'ServiceFontInfobar' in stil.valori:
					r[5] = 3
			r[8:12] = [text, textAles, fond, fondAles]
			res[i] = tuple(r)
		return res

	def hdsTraducereEpg(self):
		"""Components/HdsTraducereEpg.py: a translation arrived (or the original was asked for): draw the rows again"""
		if getattr(self, "instance", None) is not None:
			self.l.invalidate()

	def hdsTitle(self, name):
		if _E is None or not name:
			return name
		return _E.text("titlu", name, self, False)

	def postWidgetCreate(self, instance):
		instance.setWrapAround(True)
		instance.selectionChanged.get().append(self.selectionChanged)
		instance.setContent(self.l)

	def preWidgetRemove(self, instance):
		instance.selectionChanged.get().remove(self.selectionChanged)
		instance.setContent(None)

	def recalcEntrySize(self):
		esize = self.l.getItemSize()
		width = esize.width()
		height = esize.height()
		# the columns from <hdsparameters>: EPGListSingleColumns (one channel and similar events) and
		# EPGListMultiColumns (all channels) = left margin, width of the day or channel column, width of the time
		# column, space between columns; the last column takes the rest of the row. Without them: the 2011 split.
		if self.type == EPG_TYPE_MULTI:
			cols, skinned = getParameterFromSkin("EPGListMultiColumns", (0, 0, 0, 0))
		else:
			cols, skinned = getParameterFromSkin("EPGListSingleColumns", (0, 0, 0, 0))
		if skinned:
			left, w1, w2, gap = cols
			x2 = left + w1 + gap
			x3 = x2 + w2 + gap
			first, second, third = Rect(left, 0, w1, height), Rect(x2, 0, w2, height), Rect(x3, 0, max(0, width - x3 - left), height)
			if self.type == EPG_TYPE_MULTI:
				self.service_rect, self.start_end_rect, self.descr_rect = first, second, third
				progress, skinned = getParameterFromSkin("EPGListProgress", 0)
				if not (skinned and 0 < progress < height):
					progress = max(1, height - 8)
				self.progress_rect = Rect(x2, (height - progress) // 2, w2, progress)
			else:
				self.weekday_rect, self.datetime_rect = first, second
				if self.type == EPG_TYPE_SINGLE:
					self.descr_rect = third
				else:
					self.service_rect = third
		elif self.type == EPG_TYPE_SINGLE:
			self.weekday_rect = Rect(0, 0, width//20*2-10, height)
			self.datetime_rect = Rect(width//20*2, 0, width//20*5-15, height)
			self.descr_rect = Rect(width//20*7, 0, width//20*13, height)
		elif self.type == EPG_TYPE_MULTI:
			xpos = 0;
			w = width//10*3;
			self.service_rect = Rect(xpos, 0, w-10, height)
			xpos += w;
			w = width//10*2;
			self.start_end_rect = Rect(xpos, 0, w-10, height)
			progress, skinned = getParameterFromSkin("EPGListProgress", 0)
			if skinned and 0 < progress < height:
				self.progress_rect = Rect(xpos, (height - progress) // 2, w-10, progress)
			else:
				self.progress_rect = Rect(xpos, 4, w-10, height-8)
			xpos += w
			w = width//10*5;
			self.descr_rect = Rect(xpos, 0, width, height)
		else: # EPG_TYPE_SIMILAR
			self.weekday_rect = Rect(0, 0, width//20*2-10, height)
			self.datetime_rect = Rect(width//20*2, 0, width//20*5-15, height)
			self.service_rect = Rect(width//20*7, 0, width//20*13, height)

	def getClockPixmap(self, refstr, beginTime, duration, eventId):
		return self.clocks[self.hdsClockType(refstr, beginTime, duration, eventId)]

	def hdsClockType(self, refstr, beginTime, duration, eventId):
		"""the clock of a row with a timer, as an index in self.clocks (the OE-Alliance numbers)"""
		pre_clock = 1
		post_clock = 2
		clock_type = 0
		endTime = beginTime + duration
		for x in self.timer.timer_list:
			if x.service_ref.ref.toString() == refstr:
				if x.eit == eventId:
					return 2
				beg = x.begin
				end = x.end
				if beginTime > beg and beginTime < end and endTime > end:
					clock_type |= pre_clock
				elif beginTime < beg and endTime > beg and endTime < end:
					clock_type |= post_clock
		if clock_type == 0:
			return 0
		elif clock_type == pre_clock:
			return 1
		elif clock_type == post_clock:
			return 4
		else:
			return 3
		
	def hdsPixmapForEntry(self, service, eventId, beginTime, duration):
		"""(clock pixmap or None, rec) for the rows of this list"""
		index = self.getPixmapForEntry(service, eventId, beginTime, duration)
		if index is None:
			return (None, False)
		return (self.clocks[index], True)

	def getPixmapForEntry(self, service, eventId, beginTime, duration):
		"""as in OE-Alliance: the index of the clock in self.clocks, None without a timer"""
		self.wasEntryAutoTimer = False
		self.wasEntryIceTV = False
		rec = beginTime and (self.timer.isInTimer(eventId, beginTime, duration, service))
		if not rec:
			return None
		return self.hdsClockType(service, beginTime, duration, eventId)

	def buildSingleEntry(self, service, eventId, beginTime, duration, EventName):
		EventName = self.hdsTitle(EventName)
		(clock_pic, rec) = self.hdsPixmapForEntry(service, eventId, beginTime, duration)
		r1=self.weekday_rect
		r2=self.datetime_rect
		r3=self.descr_rect
		t = localtime(beginTime)
		res = [
			None, # no private data needed
			(eListboxPythonMultiContent.TYPE_TEXT, r1.left(), r1.top(), r1.width(), r1.height(), 0, RT_HALIGN_RIGHT | self.valign, self.days[t[6]]),
			(eListboxPythonMultiContent.TYPE_TEXT, r2.left(), r2.top(), r2.width(), r1.height(), 0, RT_HALIGN_RIGHT | self.valign, "%02d.%02d, %02d:%02d"%(t[2],t[1],t[3],t[4]))
		]
		if rec:
			icon, tx, tw = self.clockAndText(r3, clock_pic)
			res.extend((
				icon,
				(eListboxPythonMultiContent.TYPE_TEXT, tx, r3.top(), tw, r3.height(), 0, RT_HALIGN_LEFT | self.valign, EventName)
			))
		else:
			res.append((eListboxPythonMultiContent.TYPE_TEXT, r3.left(), r3.top(), r3.width(), r3.height(), 0, RT_HALIGN_LEFT | self.valign, EventName))
		return self.hdsStilRand(res, beginTime, duration, service, eventId)

	def clockAndText(self, rect, clock_pic):
		"""(the clock entry, x and width of the text) for a column that starts with the timer clock"""
		if self.clock_skinned:
			x, y, w, h = skin.centerPixmap((rect.left() + self.clock_x, rect.top() + self.clock_y, self.clock_w, self.clock_h), clock_pic)
			shift = self.clock_x + self.clock_w + 12
			return (self.clock_type, x, y, w, h, clock_pic), rect.left() + shift, max(0, rect.width() - shift)
		return (self.clock_type, rect.left(), rect.top(), 21, 21, clock_pic), rect.left() + 25, rect.width()

	def buildSimilarEntry(self, service, eventId, beginTime, service_name, duration):
		(clock_pic, rec) = self.hdsPixmapForEntry(service, eventId, beginTime, duration)
		r1=self.weekday_rect
		r2=self.datetime_rect
		r3=self.service_rect
		t = localtime(beginTime)
		res = [
			None,  # no private data needed
			(eListboxPythonMultiContent.TYPE_TEXT, r1.left(), r1.top(), r1.width(), r1.height(), 0, RT_HALIGN_RIGHT | self.valign, self.days[t[6]]),
			(eListboxPythonMultiContent.TYPE_TEXT, r2.left(), r2.top(), r2.width(), r1.height(), 0, RT_HALIGN_RIGHT | self.valign, "%02d.%02d, %02d:%02d"%(t[2],t[1],t[3],t[4]))
		]
		if rec:
			icon, tx, tw = self.clockAndText(r3, clock_pic)
			res.extend((
				icon,
				(eListboxPythonMultiContent.TYPE_TEXT, tx, r3.top(), tw, r3.height(), 0, RT_HALIGN_LEFT | self.valign, service_name)
			))
		else:
			res.append((eListboxPythonMultiContent.TYPE_TEXT, r3.left(), r3.top(), r3.width(), r3.height(), 0, RT_HALIGN_LEFT | self.valign, service_name))
		return self.hdsStilRand(res, beginTime, duration, service, eventId)

	def buildMultiEntry(self, changecount, service, eventId, beginTime, duration, EventName, nowTime, service_name):
		EventName = self.hdsTitle(EventName)
		(clock_pic, rec) = self.hdsPixmapForEntry(service, eventId, beginTime, duration)
		r1=self.service_rect
		r2=self.progress_rect
		r3=self.descr_rect
		r4=self.start_end_rect
		res = [ None ] # no private data needed
		if rec:
			if self.clock_skinned:
				# the clock at the right end of the channel column, the name stops before it
				tw = max(0, r1.width() - self.clock_w - 8)
				x, y, w, h = skin.centerPixmap((r1.left() + r1.width() - self.clock_w, r1.top() + self.clock_y, self.clock_w, self.clock_h), clock_pic)
			else:
				tw = r1.width()-21
				x, y, w, h = r1.left()+r1.width()-16, r1.top(), 21, 21
			res.extend((
				(eListboxPythonMultiContent.TYPE_TEXT, r1.left(), r1.top(), tw, r1.height(), 0, RT_HALIGN_LEFT | self.valign, service_name),
				(self.clock_type, x, y, w, h, clock_pic)
			))
		else:
			res.append((eListboxPythonMultiContent.TYPE_TEXT, r1.left(), r1.top(), r1.width(), r1.height(), 0, RT_HALIGN_LEFT | self.valign, service_name))
		if beginTime is not None:
			if nowTime < beginTime:
				begin = localtime(beginTime)
				end = localtime(beginTime+duration)
#				print "begin", begin
#				print "end", end
				res.extend((
					(eListboxPythonMultiContent.TYPE_TEXT, r4.left(), r4.top(), r4.width(), r4.height(), 1, RT_HALIGN_CENTER|RT_VALIGN_CENTER, "%02d.%02d - %02d.%02d"%(begin[3],begin[4],end[3],end[4])),
					(eListboxPythonMultiContent.TYPE_TEXT, r3.left(), r3.top(), r3.width(), r3.height(), 0, RT_HALIGN_LEFT | self.valign, EventName)
				))
			else:
				percent = int((nowTime - beginTime) * 100 / duration)
				res.extend((
					(eListboxPythonMultiContent.TYPE_PROGRESS, r2.left(), r2.top(), r2.width(), r2.height(), percent),
					(eListboxPythonMultiContent.TYPE_TEXT, r3.left(), r3.top(), r3.width(), r3.height(), 0, RT_HALIGN_LEFT | self.valign, EventName)
				))
		return self.hdsStilRand(res, beginTime, duration, service, eventId)

	def queryEPG(self, list, buildFunc=None):
		if self.epgcache is not None:
			if buildFunc is not None:
				return self.epgcache.lookupEvent(list, buildFunc)
			else:
				return self.epgcache.lookupEvent(list)
		return [ ]

	def fillMultiEPG(self, services, stime=-1):
		#t = time()
		test = [ (service.ref.toString(), 0, stime) for service in services ]
		test.insert(0, 'X0RIBDTCn')
		self.list = self.queryEPG(test)
		self.l.setList(self.list)
		#print time() - t
		self.selectionChanged()

	def updateMultiEPG(self, direction):
		#t = time()
		test = [ x[3] and (x[1], direction, x[3]) or (x[1], direction, 0) for x in self.list ]
		test.insert(0, 'XRIBDTCn')
		tmp = self.queryEPG(test)
		cnt=0
		for x in tmp:
			changecount = self.list[cnt][0] + direction
			if changecount >= 0:
				if x[2] is not None:
					self.list[cnt]=(changecount, x[0], x[1], x[2], x[3], x[4], x[5], x[6])
			cnt+=1
		self.l.setList(self.list)
		#print time() - t
		self.selectionChanged()

	def fillSingleEPG(self, service):
		#t = time()
		test = [ 'RIBDT', (service.ref.toString(), 0, -1, -1) ]
		self.list = self.queryEPG(test)
		self.l.setList(self.list)
		#print time() - t
		self.selectionChanged()

	def sortSingleEPG(self, type):
		list = self.list
		if list:
			event_id = self.getSelectedEventId()
			if type == 1:
				list.sort(key=lambda x: (x[4] and x[4].lower(), x[2]))
			else:
				assert(type == 0)
				list.sort(key=lambda x: x[2])
			self.l.invalidate()
			self.moveToEventId(event_id)

	def getSelectedEventId(self):
		x = self.l.getCurrentSelection()
		return x and x[1]

	def moveToService(self,serviceref):
		if not serviceref:
			return
		index = 0
		refstr = serviceref.toString()
		for x in self.list:
			if x[1] == refstr:
				self.instance.moveSelectionTo(index)
				break
			index += 1
			
	def moveToEventId(self, eventId):
		if not eventId:
			return
		index = 0
		for x in self.list:
			if x[1] == eventId:
				self.instance.moveSelectionTo(index)
				break
			index += 1

	def fillSimilarList(self, refstr, event_id):
		t = time()
	 # search similar broadcastings
		if event_id is None:
			return
		l = self.epgcache.search(('RIBND', 1024, eEPGCache.SIMILAR_BROADCASTINGS_SEARCH, refstr, event_id))
		if l and len(l):
			l.sort(key=lambda x: x[2])
		self.l.setList(l)
		self.selectionChanged()
		print(time() - t)
