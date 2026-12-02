# Modificat de moneasoftware.com si hdsatelit.com, 2026
from xml.sax import make_parser
from xml.sax.handler import ContentHandler

from os import environ, unlink, symlink
from os.path import isfile
from functools import lru_cache
import time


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
	"""Lista istorica si cautare a zonelor IANA reale dupa aria geografica."""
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
		# Implicit Romania (Bucuresti) sau Berlin / Europa Centrala
		preferate = ("Europe/Bucharest", "Europe/Berlin", "Europe/Rome", "Europe/Paris", "Europe/Athens")
		for pref in preferate:
			for (a, b) in self.timezones:
				if b == pref:
					return a
		# Daca nu gaseste exact, cauta orice zona europeana
		for (a, b) in self.timezones:
			if b.startswith("Europe/"):
				return a
		# Niciodata Samoa / Pago Pago: cauta UTC sau primul
		for (a, b) in self.timezones:
			if b == "UTC":
				return a
		return self.timezones[0][0]

	# Fusul dupa internet nu mai e aici (intreba ip-api.com o data, la pornirea interfetei, si suprascria si fusul ales
	# de om): Components/HdsFusTara.py, de la serverul nostru, numai cat config.timezone.automat e Da. Numele vechi ramane
	# pentru cine il cheama: aceeasi aflare, nu alta cerere.
	def autoDetectTimezone(self):
		try:
			from Components import HdsFusTara
			HdsFusTara.porneste()
		except Exception as e:
			print("[Timezones] fusul dupa internet: %r" % (e,))

timezones = Timezones()

