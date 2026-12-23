# Modified by moneasoftware.com and hdsatelit.com, 2026
from xml.sax import make_parser
from xml.sax.handler import ContentHandler

from os import environ, unlink, symlink
from os.path import isfile
from functools import lru_cache
import time
import sys


@lru_cache(maxsize=1)
def _zoneInstalate():
	try:
		from zoneinfo import available_timezones
		zone = available_timezones()
		if zone:
			return tuple(sorted(zone))
	except (ImportError, OSError):
		pass
	zone = set()
	try:
		with open("/usr/share/zoneinfo/zone.tab", encoding="utf-8") as fisier:
			for rand in fisier:
				campuri = rand.split()
				if rand.startswith("#") or len(campuri) < 3:
					continue
				zona = campuri[2]
				if not zona.startswith("/") and all(parte not in ("", ".", "..") for parte in zona.split("/")) and isfile("/usr/share/zoneinfo/" + zona):
					zone.add(zona)
	except (OSError, UnicodeError):
		pass
	return tuple(sorted(zone))


class _ListaFusuri(list):
	"""Historical list and search of real IANA zones by geographic area."""
	def get(self, arie, implicit=None):
		disponibile = _zoneInstalate()
		zone = sorted({zona for zona in (disponibile or (z for n, z in self))
			if zona.partition("/")[0] == arie})
		return zone if zone else implicit


class Timezones:
	class parseTimezones(ContentHandler):
		def __init__(self, timezones):
			self.isPointsElement, self.isReboundsElement = 0, 0
			self.timezones = timezones
	
		def startElement(self, name, attrs):
			if (name == "zone"):
				self.timezones.append((attrs.get('name',""), attrs.get('zone',"")))
	
	def __init__(self):
		self.timezones = _ListaFusuri()
		
		self.readTimezonesFromFile()

	def readTimezonesFromFile(self):
		parser = make_parser()
		
		try:
			timezonesHandler = self.parseTimezones(self.timezones)
			parser.setContentHandler(timezonesHandler)
			parser.parse('/etc/timezone.xml')
		except:
			pass
		
		if len(self.timezones) == 0:
			self.timezones.append(("UTC", "UTC"))
		
	def activateTimezone(self, index):
		if sys.platform == "win32" or environ.get("HDS_PROGRAM") == "linux":
			# Programele de birou (Windows; Linux, PLO1312A) folosesc fusul sistemului, inclusiv regulile pentru ora de vara.
			# Un nume IANA in TZ este interpretat gresit de biblioteca Windows.
			environ.pop('TZ', None)
			from enigma import e_tzset
			e_tzset()
			return
		if len(self.timezones) <= index:
			return
		
		environ['TZ'] = self.timezones[index][1]
		try:
			unlink("/etc/localtime")
		except OSError:
			pass
		try:
			symlink("/usr/share/zoneinfo/%s" %(self.timezones[index][1]), "/etc/localtime")
		except OSError:
			pass
		try:
			time.tzset()
		except:
			from enigma import e_tzset
			e_tzset()
		
	def getTimezoneList(self):
		return [ str(x[0]) for x in self.timezones ]

	def getDefaultTimezone(self):
		# Default Romania (Bucharest) or Berlin / Central Europe.
		preferate = ("Europe/Bucharest", "Europe/Berlin", "Europe/Rome", "Europe/Paris", "Europe/Athens")
		for pref in preferate:
			for (a, b) in self.timezones:
				if b == pref:
					return a
		# If it doesn't find an exact match, search for any European zone.
		for (a, b) in self.timezones:
			if b.startswith("Europe/"):
				return a
		# Never Samoa / Pago Pago: search UTC or the first one.
		for (a, b) in self.timezones:
			if b == "UTC":
				return a
		return self.timezones[0][0]

	# Timezone by internet is no longer here (it used to query ip-api.com once, at interface startup, and overwrite the user's
	# chosen zone): Components/HdsFusTara.py, from our server, only while config.timezone.automat is Yes. The old name remains
	# for those who call it: same lookup, no new request.
	def autoDetectTimezone(self):
		try:
			from Components import HdsFusTara
			HdsFusTara.porneste()
		except Exception as e:
			print("[Timezones] fusul dupa internet: %r" % (e,))

timezones = Timezones()

