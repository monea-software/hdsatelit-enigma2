# Modified by moneasoftware.com and hdsatelit.com, 2026
import os

from Tools.HardwareInfo import HardwareInfo
from Tools.BoundFunction import boundFunction

from .config import config, ConfigSubsection, ConfigSelection, ConfigFloat, \
	ConfigSatlist, ConfigYesNo, ConfigInteger, ConfigSubList, ConfigNothing, \
	ConfigSubDict, ConfigOnOff, ConfigDateTime, ConfigText

from enigma import eDVBSatelliteEquipmentControl as secClass, \
	eDVBSatelliteLNBParameters as lnbParam, \
	eDVBSatelliteDiseqcParameters as diseqcParam, \
	eDVBSatelliteSwitchParameters as switchParam, \
	eDVBSatelliteRotorParameters as rotorParam, \
	eDVBResourceManager, eDVBDB, eEnv

from time import localtime, mktime
from datetime import datetime
from Tools.BoundFunction import boundFunction

from Tools import Directories
from Tools.Unicable import readUnicableProducts


def hdsAlegeriTunerPreferat(nimmgr):
	"""Slots with supported reception systems, without assumptions based on letters."""
	choices = [("-1", _("Automată"))]
	for slot in nimmgr.nim_slots:
		if not slot.empty and slot.isSupported() and any(slot.isCompatible(t) for t in ("DVB-S", "DVB-C", "DVB-T", "ATSC")):
			choices.append((str(slot.slot), slot.friendly_full_description))
	return choices


def hdsConfigTunerPreferat(nimmgr):
	"""Keeps the missing preference visible, without change or write."""
	choices = hdsAlegeriTunerPreferat(nimmgr)
	if "usage" not in config.content.items:
		config.usage = ConfigSubsection()
	if "frontend_priority" in config.usage.content.items:
		element = config.usage.frontend_priority
		value = element.value
	else:
		element = None
		value = config.usage.content.stored_values.get("frontend_priority", "-1")
	if value not in [c[0] for c in choices]:
		choices.append((value, _("Slot %s (indisponibil)") % value))
	if element is None:
		config.usage.frontend_priority = ConfigSelection(choices=choices, default="-1")
		element = config.usage.frontend_priority
	else:
		element.setChoices(choices, default="-1")
	return element


def _traduTunerPreferat():
	# A live selector may still cache the previous language after a web language change.
	try:
		hdsConfigTunerPreferat(nimmanager)
	except Exception as error:
		print("[NimManager] preferred tuner translation: %s" % error)


def hdsAplicaTunerPreferat():
	"""Applies only the confirmed choice; plugins do not change the saved value."""
	element = config.usage.frontend_priority
	value = element.default if element.saved_value is None else element.saved_value
	manager = eDVBResourceManager.getInstance()
	setter = getattr(manager, "setPreferredTuner", None)
	if setter is not None:
		try:
			setter(int(value))
		except (TypeError, ValueError, OverflowError):
			setter(-1)


def getUnicableConfig(section):
	if section.unicable.value == "unicable_user":
		return (section.satcrformat, section.satcruser,
			section.satcrvcouser, int(section.satcrpositions.value))
	if section.unicable.value == "unicable_matrix":
		manufacturer = section.unicableMatrix[
			section.unicableMatrixManufacturer.value]
	else:
		manufacturer = section.unicableLnb[
			section.unicableLnbManufacturer.value]
	product = manufacturer.product.value
	return (manufacturer.format[product], manufacturer.scr[product],
		manufacturer.vco[product], manufacturer.positions[product][0].value)


def updateUnicablePositionChoices(section):
	positions = getUnicableConfig(section)[3]
	choices = [("0", _("Auto"))]
	for position in range(1, positions + 1):
		label = ("A (1)" if position == 1 else
			"B (2)" if position == 2 else str(position))
		choices.append((str(position), label))
	section.satcrposition.setChoices(choices, default="0")


def initUnicableUser(section):
	# Keys and the first eight frequencies remain the old ones.
	section.satcrformat = ConfigSelection(
		[("EN50494", _("Unicable I (EN50494)")),
		 ("EN50607", _("Unicable II (JESS, EN50607)"))], "EN50494")
	max_bands = 32 if section.satcrformat.value == "EN50607" else 8
	max_positions = 64 if max_bands == 32 else 2
	section.satcrpositions = ConfigSelection(
		[str(n) for n in range(1, max_positions + 1)], "1")
	section.satcruser = ConfigSelection(
		[(str(n), "SCR %d" % n) for n in range(1, max_bands + 1)], "1")
	section.satcrvcouser = ConfigSubList()
	frequencies = [1284, 1400, 1516, 1632, 1748, 1864, 1980, 2096]
	for frequency in frequencies + [1210] * 24:
		section.satcrvcouser.append(
			ConfigInteger(default=frequency, limits=(950, 2150)))
	section.satcrpinEnabled = ConfigYesNo(default=False)
	section.satcrpin = ConfigInteger(default=0, limits=(0, 255))
	section.satcrposition = ConfigSelection(
		[str(n) for n in range(65)], "0")

	def formatChanged(element):
		bands = 32 if element.value == "EN50607" else 8
		positions = 64 if bands == 32 else 2
		section.satcruser.setChoices(
			[(str(n), "SCR %d" % n) for n in range(1, bands + 1)], "1")
		section.satcrpositions.setChoices(
			[str(n) for n in range(1, positions + 1)], "1")
		updateUnicablePositionChoices(section)

	section.satcrformat.addNotifier(formatChanged)
	section.satcrpositions.addNotifier(
		lambda element: updateUnicablePositionChoices(section))


def fillUnicableConf(sectionDict, products, vco_null_check):
	for name in products:
		names = sorted(products[name])
		# Adding JESS does not change the default product of the old list.
		legacy = [n for n in names if products[name][n]["format"] == "EN50494"]
		manufacturer = ConfigSubsection()
		manufacturer.product = ConfigSelection(
			names, legacy[0] if legacy else names[0])
		for key in ("scr", "vco", "positions", "lofl", "lofh", "loft", "format"):
			setattr(manufacturer, key, ConfigSubDict())
		for product in names:
			data = products[name][product]
			choices = []
			manufacturer.vco[product] = ConfigSubList()
			for band, frequency in enumerate(data["frequencies"], 1):
				label = "SCR %d" % band
				if not frequency and vco_null_check:
					label += " " + _("not used")
				choices.append((str(band), label))
				manufacturer.vco[product].append(ConfigInteger(
					default=frequency, limits=(frequency, frequency)))
			manufacturer.scr[product] = ConfigSelection(choices, choices[0][0])
			for key, source in (("positions", "positions"), ("lofl", "lofl"),
					("lofh", "lofh"), ("loft", "threshold")):
				value = data[source]
				getattr(manufacturer, key)[product] = ConfigSubList()
				getattr(manufacturer, key)[product].append(
					ConfigInteger(default=value, limits=(value, value)))
			label = (_("Unicable II (JESS, EN50607)")
				if data["format"] == "EN50607" else _("Unicable I (EN50494)"))
			manufacturer.format[product] = ConfigSelection(
				[(data["format"], label)], data["format"])
			# Product data comes only from the catalog.
			manufacturer.format[product].save_disabled = True
		sectionDict[name] = manufacturer


def setupUnicable(sec, section):
	format_element, band, frequencies, positions = getUnicableConfig(section)
	sec.setLNBSatCRformat(1 if format_element.value == "EN50607" else 0)
	sec.setLNBSatCR(band.index)
	sec.setLNBSatCRvco(frequencies[band.index].value * 1000)
	sec.setLNBSatCRpositions(positions)
	sec.setLNBSatCRposition(int(section.satcrposition.value))
	sec.setLNBSatCRpin(section.satcrpin.value
		if section.satcrpinEnabled.value else -1)
	if section.unicable.value == "unicable_user":
		sec.setLNBLOFL(section.lofl.value * 1000)
		sec.setLNBLOFH(section.lofh.value * 1000)
		sec.setLNBThreshold(section.threshold.value * 1000)
		return
	if section.unicable.value == "unicable_matrix":
		config_manufacturer = section.unicableMatrixManufacturer
		manufacturer = section.unicableMatrix[config_manufacturer.value]
	else:
		config_manufacturer = section.unicableLnbManufacturer
		manufacturer = section.unicableLnb[config_manufacturer.value]
	product = manufacturer.product.value
	sec.setLNBLOFL(manufacturer.lofl[product][0].value * 1000)
	sec.setLNBLOFH(manufacturer.lofh[product][0].value * 1000)
	sec.setLNBThreshold(manufacturer.loft[product][0].value * 1000)
	config_manufacturer.save_forced = True
	manufacturer.product.save_forced = True
	frequencies[band.index].save_forced = True


def cancelUnicable(section):
	# Format and number of positions redo choices before values.
	for name in ("satcrformat", "satcrpositions", "satcrposition",
			"satcruser", "satcrpinEnabled", "satcrpin"):
		getattr(section, name).cancel()
	updateUnicablePositionChoices(section)
	for frequency in section.satcrvcouser:
		frequency.cancel()


def getConfigSatlist(orbpos, satlist):
	default_orbpos = None
	for x in satlist:
		if x[0] == orbpos:
			default_orbpos = orbpos
			break
	return ConfigSatlist(satlist, default_orbpos)

def hdsNeighborChoices(primary, position):
	"""Other known positions within one degree of the selected satellite."""
	base = int(position)
	if not 0 <= base < 3600:
		return []
	return [(value, name) for value, name in primary.choices.choices
		if 0 <= int(value) < 3600 and 0 < abs((int(value) - base + 1800) % 3600 - 1800) <= 10]


def hdsResetNeighbor(primary):
	neighbor = primary.hdsNeighbor
	if neighbor.hdsBase != primary.value:
		neighbor.hdsBase = primary.value
		neighbor.value = "3601"
		neighbor.setChoices([("3601", _("No"))] + hdsNeighborChoices(primary, primary.value))


def hdsNeighbor(nim, port):
	"""Create the optional selector only for a saved pair or an open tuner editor."""
	primary = getattr(nim, "diseqc" + port)
	if not hasattr(primary, "hdsNeighbor"):
		neighbor = ConfigSelection([("3601", _("No"))] + hdsNeighborChoices(primary, primary.value))
		neighbor.hdsBase = primary.value
		setattr(nim, "diseqcNeighbor" + port, neighbor)
		primary.hdsNeighbor = neighbor
		primary.addNotifier(hdsResetNeighbor, initial_call=False)
	return primary.hdsNeighbor


def hdsPortPositions(primary):
	positions = [primary.orbital_position]
	neighbor = getattr(primary, "hdsNeighbor", None)
	if neighbor is not None and neighbor.value != "3601":
		positions.append(int(neighbor.value))
	return positions


def tryOpen(filename):
	try:
		procFile = open(filename)
	except IOError:
		return None
	return procFile


def hdsNimSocketsPC():
	"""LNX3112A: a computer (HD Satelit Linux, HD Satelit OS) has no /proc/bus/nim_sockets: the same rows from the tuners the kernel knows, or None."""
	try:
		from Components.HdsTunerePC import sistemPC, textNimSockets
		if sistemPC():
			text = textNimSockets(sisteme=hdsSistemeNucleu, multistream=hdsMultistreamNucleu)
			if text:
				from io import StringIO
				return StringIO(text)
	except Exception as e:
		print("[NimManager] tunerele calculatorului: %r" % (e,))
	return None


def inputPowerSlotForNim(nim):
	"""LNB current is read by the kernel according to the tuner slot
	number. Image tuners do not have a slot remapping for this measurement.
	"""
	return int(nim)


def canMeasureInputPowerForNim(slotid, nimmgr=None):
	"""Motor current measurement (rotation seen via LNB current) is used only on receivers that can read it for this tuner.
	Idea from OE-Alliance enigma2 (NimManager.canMeasureInputPowerForNim, GPL-2.0), new code: same sources as eDVBFrontend::readInputpower
	(lib/dvb/frontend.cpp): /proc/stb/frontend/N/lnb_sense, /proc/stb/fp/lnb_senseN or the front processor /dev/dbox/fp0
	(when the kernel can read it). Without these, readInputpower returns -1, motor start is not detected, and the sequence
	skips the wait: the first tune starts while the dish is still moving and fails with no signal (Octagon SF8008, 14.11.2026:
	19,2E -> 39,0E no signal after 7,7 s). The powerMeasurement default is Yes and remains unwritten when the motor
	is set from the web, from the wizard, or from another image's settings, so the gate is here, not just in Satconfig."""
	slot = inputPowerSlotForNim(slotid)
	for cale in ("/proc/stb/frontend/%d/lnb_sense" % slot, "/proc/stb/fp/lnb_sense%d" % slot):
		if os.path.exists(cale):
			return True
	if os.path.exists("/dev/dbox/fp0"):
		try:
			return bool(eDVBResourceManager.getInstance().canMeasureFrontendInputPower())
		except Exception:
			return False
	return False

class SecConfigure:
	def getConfiguredSats(self):
		return self.configuredSatellites

	def addSatellite(self, sec, orbpos):
		sec.addSatellite(orbpos)
		self.configuredSatellites.add(orbpos)

	def hdsLocStabilitCitit(self):
		"""Dish location (Components/HdsLocul.py); if it cannot be read, it is considered unset: USALS motor does not start."""
		try:
			from Components import HdsLocul
			return HdsLocul.stabilit()
		except Exception as e:
			print("[NimManager] locul antenei nu se poate citi: %r" % (e,))
			return False

	def hdsFaraLoc(self, slotid, orbitale):
		"""Satellites requiring USALS calculation with unset location: do not reach the kernel (no tune rotates the dish based on an
		invented location), but remain in configured satellites, otherwise Tuner settings would propose deleting their channels."""
		for orbital in orbitale:
			self.configuredSatellites.add(orbital)
		if slotid not in self.hdsFaraLocSloturi:
			self.hdsFaraLocSloturi.append(slotid)
			print("[NimManager] locul antenei nu e stabilit: satelitii USALS ai tunerului %s nu se dau nucleului (antena nu se roteste)" % chr(ord("A") + slotid))

	def hdsLocCitit(self):
		"""(lat_mii, lon_mii) of the dish location (Components/HdsLocul.py) when set, otherwise None."""
		try:
			from Components import HdsLocul
			return HdsLocul.locul() if HdsLocul.stabilit() else None
		except Exception as e:
			print("[NimManager] locul antenei nu se poate citi: %r" % (e,))
			return None

	def hdsVizibil(self, orbital):
		"""False only when the location is set and the satellite is below the horizon from it (Components/HdsLocul.vizibilDinLoc, same calculation
		as the kernel): towards it, the USALS command would send the dish to the end of the travel range (support 681415, location written
		with swapped hemispheres: "always moving", no signal)."""
		if self.hdsLoc is None:
			return True
		try:
			from Components import HdsLocul
			return HdsLocul.vizibilDinLoc(orbital, self.hdsLoc)
		except Exception as e:
			print("[NimManager] vizibilitatea satelitului %s: %r" % (orbital, e))
			return True

	def hdsSubOrizont(self, slotid, orbitale):
		"""USALS satellites below the horizon from the set location: do not reach the kernel (no command sent to them), but remain in configured
		satellites (their channels are not proposed for deletion); zapping to them explains why (Components/HdsEcranNegru.py)."""
		for orbital in orbitale:
			self.configuredSatellites.add(orbital)
		lista = self.hdsSubOrizontSloturi.setdefault(slotid, [])
		lista.extend(o for o in orbitale if o not in lista)

	def addLNBSimple(self, sec, slotid, diseqcmode, toneburstmode = diseqcParam.NO, diseqcpos = diseqcParam.SENDNO, orbpos = 0, longitude = 0, latitude = 0, loDirection = 0, laDirection = 0, turningSpeed = rotorParam.FAST, useInputPower=True, inputPowerDelta=50, fastDiSEqC = False, setVoltageTone = True, diseqc13V = False):
		positions = hdsPortPositions(orbpos) if isinstance(orbpos, ConfigSatlist) else [orbpos]
		if positions[0] is None or positions[0] == 3601:
			return
		#simple defaults
		sec.addLNB()
		tunermask = 1 << slotid
		if slotid in self.equal:
			for slot in self.equal[slotid]:
				tunermask |= (1 << slot)
		if slotid in self.linked:
			for slot in self.linked[slotid]:
				tunermask |= (1 << slot)
		sec.setLNBSatCR(-1)
		sec.setLNBNum(1)
		sec.setLNBLOFL(9750000)
		sec.setLNBLOFH(10600000)
		sec.setLNBThreshold(11700000)
		sec.setLNBLofByPolarisation(False)
		sec.setLNBIncreasedVoltage(lnbParam.OFF)
		sec.setRepeats(0)
		sec.setFastDiSEqC(fastDiSEqC)
		sec.setSeqRepeat(0)
		sec.setCommandOrder(0)

		#user values
		sec.setDiSEqCMode(diseqcmode)
		sec.setToneburst(toneburstmode)
		sec.setCommittedCommand(diseqcpos)
		sec.setUncommittedCommand(0) # SENDNO
		#print "set orbpos to:" + str(orbpos)

		if 0 <= diseqcmode < 3:
			for position in positions:
				self.addSatellite(sec, position)
				if setVoltageTone:
					sec.setVoltageMode(switchParam.HV_13 if diseqc13V else switchParam.HV)
					sec.setToneMode(switchParam.HILO)
				else:
					sec.setVoltageMode(switchParam._14V)
					sec.setToneMode(switchParam.OFF)
		elif (diseqcmode == 3): # diseqc 1.2
			if slotid in self.satposdepends:
				for slot in self.satposdepends[slotid]:
					tunermask |= (1 << slot)
			sec.setLatitude(latitude)
			sec.setLaDirection(laDirection)
			sec.setLongitude(longitude)
			sec.setLoDirection(loDirection)
			sec.setUseInputpower(useInputPower)
			sec.setInputpowerDelta(inputPowerDelta)
			sec.setRotorTurningSpeed(turningSpeed)

			for x in self.NimManager.satList:
				if not self.hdsVizibil(int(x[0])):
					# Below the horizon from the dish location: no USALS command sent to it (hdsSubOrizont); continue before the
					# settings below, which apply to the satellite set last in the kernel.
					self.hdsSubOrizont(slotid, [int(x[0])])
					continue
				print("Add sat " + str(x[0]))
				self.addSatellite(sec, int(x[0]))
				if diseqc13V:
					sec.setVoltageMode(switchParam.HV_13)
				else:
					sec.setVoltageMode(switchParam.HV)
				sec.setToneMode(switchParam.HILO)
				sec.setRotorPosNum(0) # USALS
		
		sec.setLNBSlotMask(tunermask)

	def setSatposDepends(self, sec, nim1, nim2):
		print("tuner", nim1, "depends on satpos of", nim2)
		sec.setTunerDepends(nim1, nim2)
		
	def linkInternally(self, slotid):
		nim = self.NimManager.getNim(slotid)
		if nim.internallyConnectableTo is not None:
			nim.setInternalLink()

	def linkNIMs(self, sec, nim1, nim2):
		print("link tuner", nim1, "to tuner", nim2)
		if nim2 == (nim1 - 1):
			self.linkInternally(nim1)
		# Each tuner has a single next in the kernel. An FBC set is linked in a chain.
		nod = nim2
		pe_slot = {t.slot: t for t in self.NimManager.nim_slots}
		sursa, tinta = pe_slot.get(nim1), pe_slot.get(nim2)
		set_id = getattr(sursa, "fbc_set_id", None)
		if set_id is not None and set_id >= 0 and getattr(tinta, "fbc_set_id", None) == set_id:
			urmator = getattr(self, "hdsUrmator", {})
			vazute = {nim1}
			while nod in urmator:
				if nod in vazute:
					print("[HdsFbc] legatura circulara refuzata: %d spre %d" % (nim1, nim2))
					return
				vazute.add(nod)
				nod = urmator[nod]
			if nod in vazute:
				return
		legatura = sec.setTunerLinked(nim1, nod)
		if legatura in (0, None):
			# The next in the kernel chain (sec.cpp setTunerLinked holds a single LINKED_NEXT_PTR per tuner).
			urmator = getattr(self, "hdsUrmator", None)
			if urmator is not None:
				urmator[nod] = nim1
			from Components.HdsFbc import ruteaza
			try:
				# The jack belongs to the physical head (HdsFbc.capulLantului: stops at the second cable, "equal to"); without FBC, getRoot.
				radacina = self.hdsCapFbc(nim1)
				ruteaza(self.NimManager.nim_slots, nim1, self.getRoot(nim1, nim2) if radacina is None else radacina)
			except (ValueError, KeyError, IndexError) as eroare:
				print("[HdsFbc] legatura %d spre %d nu are radacina valida: %s" %
					(nim1, nim2, eroare))

	def hdsCapFbc(self, slotid):
		"""FBC root whose jack is used by the linked tuner `slotid` (Components/HdsFbc.capulLantului), or None."""
		from Components.HdsFbc import capulLantului

		def mod(s):
			try:
				return self.NimManager.getNimConfig(s).configMode.value
			except (KeyError, IndexError, AttributeError):
				return None

		def legatDe(s):
			try:
				return int(self.NimManager.getNimConfig(s).connectedTo.value)
			except (KeyError, IndexError, AttributeError, TypeError, ValueError):
				return None

		def legatUnicable(s):
			try:
				avansat = self.NimManager.getNimConfig(s).advanced
				if avansat.unicableconnected.value:
					return int(avansat.unicableconnectedTo.value)
			except (KeyError, IndexError, AttributeError, TypeError, ValueError):
				pass
			return None

		return capulLantului(self.NimManager.nim_slots, slotid, mod, legatDe, legatUnicable)

	def hdsCapLegareFbc(self, slotid):
		"""Head to which a linked demodulator set to "equal to" / "second cable" is connected in the kernel, or None. Not a
		"second cable of motorized LNB" head: if connected to it, the demodulator would send the motor command on the second cable (in sec.cpp
		only the tuner with its own SATPOS_DEPENDS_PTR stops them); it remains as before there."""
		cap = self.hdsCapFbc(slotid)
		if cap is None or self.NimManager.getNimConfig(cap).configMode.value == "satposdepends":
			return None
		return cap

	def hdsLeagaFbc(self, sec, slotid):
		"""FBC demodulator linked `slotid` set to "equal to" / "second cable of motorized LNB" (HdsFbc.legatInNucleu): linked in the
		kernel to the tail of its head's chain, like a "loopthrough", then set to the head's jack. At the tail, not the head: sec.cpp
		holds a single next per tuner, and canTune and closeFrontend only see the chain this way. Returns the head or None."""
		cap = self.hdsCapLegareFbc(slotid)
		if cap is None:
			return None
		coada, vazute = cap, set([cap])
		while coada in self.hdsUrmator and self.hdsUrmator[coada] not in vazute:
			coada = self.hdsUrmator[coada]
			vazute.add(coada)
		print("[HdsFbc] tunerul %s (%s) legat in nucleu de %s, pe mufa lui %s" % (chr(ord("A") + slotid),
			self.NimManager.getNimConfig(slotid).configMode.value, chr(ord("A") + coada), chr(ord("A") + cap)))
		legatura = sec.setTunerLinked(slotid, coada)
		if legatura not in (0, None):
			return None
		self.hdsUrmator[coada] = slotid
		from Components.HdsFbc import ruteaza
		ruteaza(self.NimManager.nim_slots, slotid, cap)
		return cap
		
	def getRoot(self, slotid, connto):
		visited = []
		while (self.NimManager.getNimConfig(connto).configMode.value in ("satposdepends", "equal", "loopthrough")):
			connto = int(self.NimManager.getNimConfig(connto).connectedTo.value)
			if connto in visited: # prevent endless loop
				return slotid
			visited.append(connto)
		return connto

	def update(self, probe=None):
		if hdsFbcOcupat():
			if getattr(self, 'hdsFbcReconfig', None) is None:
				from enigma import eTimer
				self.hdsFbcReconfig = eTimer()
				self.hdsFbcReconfig.callback.append(self.hdsReincearcaFbc)
				print('[NimManager] FBC reconfiguration deferred until active leases are released')
			self.hdsFbcReconfig.start(2000, True)
			return False
		if getattr(self, 'hdsFbcReconfig', None) is not None:
			self.hdsFbcReconfig.stop()
			self.hdsFbcReconfig.callback.remove(self.hdsReincearcaFbc)
			self.hdsFbcReconfig = None
		sec = secClass.getInstance()
		self.configuredSatellites = set()
		self.hdsLocStabilit = self.hdsLocStabilitCitit()
		self.hdsFaraLocSloturi = []
		self.hdsLoc = self.hdsLocCitit() if self.hdsLocStabilit else None
		self.hdsSubOrizontSloturi = {}
		for slotid in self.NimManager.getNimListOfType("DVB-S"):
			if self.NimManager.nimInternallyConnectableTo(slotid) is not None:
				self.NimManager.nimRemoveInternalLink(slotid)
		# HDSatelit: clear() also forgets the motor dish position; it is given back at the end if the motor settings are the same.
		from Components import HdsMotorPozitie
		hds_perechi = HdsMotorPozitie.inainteDeReconfigurare(self.NimManager.getNimListOfType("DVB-S"))
		sec.clear() ## this do unlinking NIMs too !!
		print("sec config cleared")

		self.linked = { }
		self.satposdepends = { }
		self.equal = { }
		self.hdsUrmator = { }

		nim_slots = self.NimManager.nim_slots
		from Components.HdsFbc import ruteazaIndependente, legatInNucleu
		ruteazaIndependente(nim_slots)
		# Linked FBC demodulators (C..H) set to "equal to" / "second cable", with the head in the same set: linked in the kernel.
		hds_fbc_legate = [slot.slot for slot in nim_slots if slot.isCompatible("DVB-S")
			and legatInNucleu(slot, slot.config.configMode.value) and self.hdsCapLegareFbc(slot.slot) is not None]

		used_nim_slots = [ ]

		for slot in nim_slots:
			if slot.type is not None:
				used_nim_slots.append((slot.slot, slot.description, slot.config.configMode.value != "nothing" and True or False, slot.isCompatible("DVB-S2"), slot.frontend_id is None and -1 or slot.frontend_id))
		try:
			eDVBResourceManager.getInstance().setFrontendSlotInformations(used_nim_slots)
		except Exception as e:
			print("[NimManager] %s" % e)
		hdsTrimiteTipuriAlese(nim_slots)

		for slot in nim_slots:
			x = slot.slot
			nim = slot.config
			if slot.isCompatible("DVB-S"):
				# save what nim we link to/are equal to/satposdepends to.
				# this is stored in the *value* (not index!) of the config list
				if x in hds_fbc_legate:
					# Root LNBs receive it in the mask (like a loopthrough); the kernel link is made at the end.
					connto = self.getRoot(x, int(nim.connectedTo.value))
					if connto not in self.linked:
						self.linked[connto] = []
					self.linked[connto].append(x)
				elif nim.configMode.value == "equal":
					connto = self.getRoot(x, int(nim.connectedTo.value))
					if connto not in self.equal:
						self.equal[connto] = []
					self.equal[connto].append(x)
				elif nim.configMode.value == "loopthrough":
					self.linkNIMs(sec, x, int(nim.connectedTo.value))
					connto = self.getRoot(x, int(nim.connectedTo.value))
					if connto not in self.linked:
						self.linked[connto] = []
					self.linked[connto].append(x)
				elif nim.configMode.value == "satposdepends":
					self.setSatposDepends(sec, x, int(nim.connectedTo.value))
					connto = self.getRoot(x, int(nim.connectedTo.value))
					if connto not in self.satposdepends:
						self.satposdepends[connto] = []
					self.satposdepends[connto].append(x)

		for slot in nim_slots:
			x = slot.slot
			nim = slot.config
			hw = HardwareInfo()
			if slot.isCompatible("DVB-S"):
				print("slot: " + str(x) + " configmode: " + str(nim.configMode.value))
				if slot.isFBCLink() and nim.configMode.value == "advanced" and hdsEroareFbc(self.NimManager, x):
					continue
				if nim.configMode.value in ( "loopthrough", "satposdepends", "nothing", "automatic" ) or x in hds_fbc_legate:
					pass
				else:
					sec.setSlotNotLinked(x)
					if nim.configMode.value == "equal":
						pass
					elif nim.configMode.value == "simple":		#simple config
						print("diseqcmode: ", nim.diseqcMode.value)
						if nim.diseqcMode.value == "single":			#single
							if nim.simpleSingleSendDiSEqC.value:
								self.addLNBSimple(sec, slotid = x, orbpos = nim.diseqcA, toneburstmode = diseqcParam.NO, diseqcmode = diseqcParam.V1_0, diseqcpos = diseqcParam.AA, diseqc13V = nim.diseqc13V.value)
							else:
								self.addLNBSimple(sec, slotid = x, orbpos = nim.diseqcA, toneburstmode = diseqcParam.NO, diseqcmode = diseqcParam.NONE, diseqcpos = diseqcParam.SENDNO, diseqc13V = nim.diseqc13V.value)
						elif nim.diseqcMode.value == "toneburst_a_b":		#Toneburst A/B
							self.addLNBSimple(sec, slotid = x, orbpos = nim.diseqcA, toneburstmode = diseqcParam.A, diseqcmode = diseqcParam.V1_0, diseqcpos = diseqcParam.SENDNO, diseqc13V = nim.diseqc13V.value)
							self.addLNBSimple(sec, slotid = x, orbpos = nim.diseqcB, toneburstmode = diseqcParam.B, diseqcmode = diseqcParam.V1_0, diseqcpos = diseqcParam.SENDNO, diseqc13V = nim.diseqc13V.value)
						elif nim.diseqcMode.value == "diseqc_a_b":		#DiSEqC A/B
							# Route the raw probe in SEC only. Saving settings during a tune
							# must never persist an unverified port.
							orb_a, orb_b = nim.diseqcA, nim.diseqcB
							if probe is not None and probe[0] == x:
								orb_a, orb_b = probe[1]
							fastDiSEqC = nim.simpleDiSEqCOnlyOnSatChange.value
							setVoltageTone = nim.simpleDiSEqCSetVoltageTone.value
							self.addLNBSimple(sec, slotid = x, orbpos = orb_a, toneburstmode = diseqcParam.NO, diseqcmode = diseqcParam.V1_0, diseqcpos = diseqcParam.AA, fastDiSEqC = fastDiSEqC, setVoltageTone = setVoltageTone, diseqc13V = nim.diseqc13V.value)
							self.addLNBSimple(sec, slotid = x, orbpos = orb_b, toneburstmode = diseqcParam.NO, diseqcmode = diseqcParam.V1_0, diseqcpos = diseqcParam.AB, fastDiSEqC = fastDiSEqC, setVoltageTone = setVoltageTone, diseqc13V = nim.diseqc13V.value)
						elif nim.diseqcMode.value == "diseqc_a_b_c_d":		#DiSEqC A/B/C/D
							fastDiSEqC = nim.simpleDiSEqCOnlyOnSatChange.value
							setVoltageTone = nim.simpleDiSEqCSetVoltageTone.value
							self.addLNBSimple(sec, slotid = x, orbpos = nim.diseqcA, toneburstmode = diseqcParam.NO, diseqcmode = diseqcParam.V1_0, diseqcpos = diseqcParam.AA, fastDiSEqC = fastDiSEqC, setVoltageTone = setVoltageTone, diseqc13V = nim.diseqc13V.value)
							self.addLNBSimple(sec, slotid = x, orbpos = nim.diseqcB, toneburstmode = diseqcParam.NO, diseqcmode = diseqcParam.V1_0, diseqcpos = diseqcParam.AB, fastDiSEqC = fastDiSEqC, setVoltageTone = setVoltageTone, diseqc13V = nim.diseqc13V.value)
							self.addLNBSimple(sec, slotid = x, orbpos = nim.diseqcC, toneburstmode = diseqcParam.NO, diseqcmode = diseqcParam.V1_0, diseqcpos = diseqcParam.BA, fastDiSEqC = fastDiSEqC, setVoltageTone = setVoltageTone, diseqc13V = nim.diseqc13V.value)
							self.addLNBSimple(sec, slotid = x, orbpos = nim.diseqcD, toneburstmode = diseqcParam.NO, diseqcmode = diseqcParam.V1_0, diseqcpos = diseqcParam.BB, fastDiSEqC = fastDiSEqC, setVoltageTone = setVoltageTone, diseqc13V = nim.diseqc13V.value)
						elif nim.diseqcMode.value == "positioner":		#Positioner
							if not self.hdsLocStabilit:
								# Dish location unset (Components/HdsLocul.py): simple motor mode is only USALS.
								self.hdsFaraLoc(x, [int(s[0]) for s in self.NimManager.satList])
								continue
							if nim.latitudeOrientation.value == "north":
								laValue = rotorParam.NORTH
							else:
								laValue = rotorParam.SOUTH
							if nim.longitudeOrientation.value == "east":
								loValue = rotorParam.EAST
							else:
								loValue = rotorParam.WEST
							inputPowerDelta=nim.powerThreshold.value
							useInputPower=False
							turning_speed=0
							if nim.powerMeasurement.value and canMeasureInputPowerForNim(x, self.NimManager):
								useInputPower=True
								turn_speed_dict = { "fast": rotorParam.FAST, "slow": rotorParam.SLOW }
								if nim.turningSpeed.value in turn_speed_dict:
									turning_speed = turn_speed_dict[nim.turningSpeed.value]
								else:
									beg_time = localtime(nim.fastTurningBegin.value)
									end_time = localtime(nim.fastTurningEnd.value)
									turning_speed = ((beg_time.tm_hour+1) * 60 + beg_time.tm_min + 1) << 16
									turning_speed |= (end_time.tm_hour+1) * 60 + end_time.tm_min + 1
							self.addLNBSimple(sec, slotid = x, diseqcmode = 3,
								longitude = nim.longitude.float,
								loDirection = loValue,
								latitude = nim.latitude.float,
								laDirection = laValue,
								turningSpeed = turning_speed,
								useInputPower = useInputPower,
								inputPowerDelta = inputPowerDelta,
								diseqc13V = nim.diseqc13V.value)
					elif nim.configMode.value == "advanced": #advanced config
						self.updateAdvanced(sec, x)
		# After all user links (loopthrough, Unicable linked), so that each enters at the tail of the chain, not over it.
		for x in hds_fbc_legate:
			self.hdsLeagaFbc(sec, x)
		manager = eDVBResourceManager.getInstance()
		if hasattr(manager, 'setHdsFbcAuto'):
			for slot in nim_slots:
				roots = hdsRadaciniAuto(self.NimManager, slot.slot) if slot.config.configMode.value == 'automatic' else []
				manager.setHdsFbcAuto(slot.slot, sum(1 << n for n in roots))
		HdsMotorPozitie.dupaReconfigurare(hds_perechi)
		# HDSatelit: tuner settings in hds-tuner.log (Components/HdsJurnalTuner.py), only when they have changed.
		try:
			from Components import HdsJurnalTuner
			HdsJurnalTuner.configurare(self.NimManager)
		except Exception:
			pass
		for slotid, orbitale in sorted(self.hdsSubOrizontSloturi.items()):
			print("[NimManager] tunerul %s: %d sateliti USALS sub orizont din locul antenei nu se dau nucleului (%s)" % (
				chr(ord("A") + slotid), len(orbitale), " ".join(str(o) for o in sorted(orbitale)[:40])))
		print("sec config completed")

	def hdsReincearcaFbc(self):
		try:
			self.update()
		except Exception as e:
			print('[NimManager] deferred FBC reconfiguration failed: %s' % type(e).__name__)

	def updateAdvanced(self, sec, slotid):
		try:
			if config.Nims[slotid].advanced.unicableconnected is not None:
				if config.Nims[slotid].advanced.unicableconnected.value == True:
					config.Nims[slotid].advanced.unicableconnectedTo.save_forced = True
					self.linkNIMs(sec, slotid, int(config.Nims[slotid].advanced.unicableconnectedTo.value))
					connto = self.getRoot(slotid, int(config.Nims[slotid].advanced.unicableconnectedTo.value))
					if connto not in self.linked:
						self.linked[connto] = []
					self.linked[connto].append(slotid)
				else:
					config.Nims[slotid].advanced.unicableconnectedTo.save_forced = False
		except:
			pass

		lnbSat = {}
		for x in range(1,37):
			lnbSat[x] = []

		#wildcard for all satellites ( for rotor )
		for x in range(3601, 3605):
			lnb = int(config.Nims[slotid].advanced.sat[x].lnb.value)
			if lnb != 0:
				for x in self.NimManager.satList:
					print("add", x[0], "to", lnb)
					lnbSat[lnb].append(x[0])

		for x in self.NimManager.satList:
			if x[0] not in config.Nims[slotid].advanced.sat:
				# New satellite in satellites.xml without an entry in tuner settings (reload from PC): skipped, not KeyError.
				print("[NimManager] tunerul %s: pozitia %d nu are setari avansate, sarita" % (chr(ord("A") + slotid), x[0]))
				continue
			lnb = int(config.Nims[slotid].advanced.sat[x[0]].lnb.value)
			if lnb != 0:
				print("add", x[0], "to", lnb)
				lnbSat[lnb].append(x[0])

		for x in range(1,37):
			if len(lnbSat[x]) > 0:
				currLnb = config.Nims[slotid].advanced.lnb[x]
				sec.addLNB()

				if x < 33:
					sec.setLNBNum(x)

				tunermask = 1 << slotid
				if slotid in self.equal:
					for slot in self.equal[slotid]:
						tunermask |= (1 << slot)
				if slotid in self.linked:
					for slot in self.linked[slotid]:
						tunermask |= (1 << slot)

				if currLnb.lof.value != "unicable":
					sec.setLNBSatCR(-1)
				sec.setLNBLofByPolarisation(currLnb.lof.value == "c_band_bandstacked")
				if currLnb.lof.value == "c_band_5150_5750":
					sec.setLNBLofByPolarisationMode(2)

				if currLnb.lof.value == "universal_lnb":
					sec.setLNBLOFL(9750000)
					sec.setLNBLOFH(10600000)
					sec.setLNBThreshold(11700000)
				elif currLnb.lof.value == "unicable":
					setupUnicable(sec, currLnb)
				elif currLnb.lof.value == "c_band":
					sec.setLNBLOFL(5150000)
					sec.setLNBLOFH(5150000)
					sec.setLNBThreshold(5150000)
				elif currLnb.lof.value == "c_band_5750":
					sec.setLNBLOFL(5750000)
					sec.setLNBLOFH(5750000)
					sec.setLNBThreshold(5750000)
				elif currLnb.lof.value == "c_band_bandstacked":
					sec.setLNBLOFL(5150000)
					sec.setLNBLOFH(5750000)
					sec.setLNBThreshold(0)
				elif currLnb.lof.value == "c_band_5150_5750":
					sec.setLNBLOFL(5750000)
					sec.setLNBLOFH(5150000)
					sec.setLNBThreshold(0)
				elif currLnb.lof.value == "user_defined":
					sec.setLNBLOFL(currLnb.lofl.value * 1000)
					sec.setLNBLOFH(currLnb.lofh.value * 1000)
					sec.setLNBThreshold(currLnb.threshold.value * 1000)

#				if currLnb.output_12v.value == "0V":
#					pass # nyi in drivers
#				elif currLnb.output_12v.value == "12V":
#					pass # nyi in drivers

				if currLnb.increased_voltage.value:
					sec.setLNBIncreasedVoltage(lnbParam.ON)
				else:
					sec.setLNBIncreasedVoltage(lnbParam.OFF)

				dm = currLnb.diseqcMode.value
				if dm == "none":
					sec.setDiSEqCMode(diseqcParam.NONE)
				elif dm == "1_0":
					sec.setDiSEqCMode(diseqcParam.V1_0)
				elif dm == "1_1":
					sec.setDiSEqCMode(diseqcParam.V1_1)
				elif dm == "1_2":
					sec.setDiSEqCMode(diseqcParam.V1_2)

					if slotid in self.satposdepends:
						for slot in self.satposdepends[slotid]:
							tunermask |= (1 << slot)

				if dm != "none":
					if currLnb.toneburst.value == "none":
						sec.setToneburst(diseqcParam.NO)
					elif currLnb.toneburst.value == "A":
						sec.setToneburst(diseqcParam.A)
					elif currLnb.toneburst.value == "B":
						sec.setToneburst(diseqcParam.B)

					# Committed Diseqc Command
					cdc = currLnb.commitedDiseqcCommand.value

					c = { "none": diseqcParam.SENDNO,
						"AA": diseqcParam.AA,
						"AB": diseqcParam.AB,
						"BA": diseqcParam.BA,
						"BB": diseqcParam.BB }

					if cdc in c:
						sec.setCommittedCommand(c[cdc])
					else:
						sec.setCommittedCommand(int(cdc))

					sec.setFastDiSEqC(currLnb.fastDiseqc.value)

					sec.setSeqRepeat(currLnb.sequenceRepeat.value)

					if currLnb.diseqcMode.value == "1_0":
						currCO = currLnb.commandOrder1_0.value
						sec.setRepeats(0)
					else:
						currCO = currLnb.commandOrder.value

						udc = int(currLnb.uncommittedDiseqcCommand.value)
						if udc > 0:
							sec.setUncommittedCommand(0xF0|(udc-1))
						else:
							sec.setUncommittedCommand(0) # SENDNO

						sec.setRepeats({"none": 0, "one": 1, "two": 2, "three": 3}[currLnb.diseqcRepeats.value])

					setCommandOrder = False

					# 0 "committed, toneburst",
					# 1 "toneburst, committed",
					# 2 "committed, uncommitted, toneburst",
					# 3 "toneburst, committed, uncommitted",
					# 4 "uncommitted, committed, toneburst"
					# 5 "toneburst, uncommitted, commmitted"
					order_map = {"ct": 0, "tc": 1, "cut": 2, "tcu": 3, "uct": 4, "tuc": 5}
					sec.setCommandOrder(order_map[currCO])

				if dm == "1_2":
					latitude = currLnb.latitude.float
					sec.setLatitude(latitude)
					longitude = currLnb.longitude.float
					sec.setLongitude(longitude)
					if currLnb.latitudeOrientation.value == "north":
						sec.setLaDirection(rotorParam.NORTH)
					else:
						sec.setLaDirection(rotorParam.SOUTH)
					if currLnb.longitudeOrientation.value == "east":
						sec.setLoDirection(rotorParam.EAST)
					else:
						sec.setLoDirection(rotorParam.WEST)

					if currLnb.powerMeasurement.value and canMeasureInputPowerForNim(slotid, self.NimManager):
						sec.setUseInputpower(True)
						sec.setInputpowerDelta(currLnb.powerThreshold.value)
						turn_speed_dict = { "fast": rotorParam.FAST, "slow": rotorParam.SLOW }
						if currLnb.turningSpeed.value in turn_speed_dict:
							turning_speed = turn_speed_dict[currLnb.turningSpeed.value]
						else:
							beg_time = localtime(currLnb.fastTurningBegin.value)
							end_time = localtime(currLnb.fastTurningEnd.value)
							turning_speed = ((beg_time.tm_hour + 1) * 60 + beg_time.tm_min + 1) << 16
							turning_speed |= (end_time.tm_hour + 1) * 60 + end_time.tm_min + 1
						sec.setRotorTurningSpeed(turning_speed)
					else:
						sec.setUseInputpower(False)

				sec.setLNBSlotMask(tunermask)

				sec.setLNBPrio(int(currLnb.prio.value))

				# finally add the orbital positions
				for y in lnbSat[x]:
					if x > 32:
						satpos = x > 32 and (3604-(36 - x)) or y
					else:
						satpos = y
					currSat = config.Nims[slotid].advanced.sat[satpos]
					if dm == "1_2" and not self.hdsLocStabilit and (currSat.usals.value or x >= 34):
						# USALS calculation with unset location (Components/HdsLocul.py; same rule as setRotorPosNum below: LNB 33
						# without USALS and satellites without USALS go to the memorized position). continue before the
						# settings below: they apply to the satellite set last in the kernel (sec.cpp, m_curSat), i.e., another one.
						self.hdsFaraLoc(slotid, [y])
						continue
					if dm == "1_2" and (currSat.usals.value or x >= 34) and not self.hdsVizibil(y):
						# Below the horizon from the set location: no USALS command sent to it (hdsSubOrizont), as above.
						self.hdsSubOrizont(slotid, [y])
						continue
					self.addSatellite(sec, y)
					if currSat.voltage.value == "polarization":
						if config.Nims[slotid].diseqc13V.value:
							sec.setVoltageMode(switchParam.HV_13)
						else:
							sec.setVoltageMode(switchParam.HV)
					elif currSat.voltage.value == "13V":
						sec.setVoltageMode(switchParam._14V)
					elif currSat.voltage.value == "18V":
						sec.setVoltageMode(switchParam._18V)

					if currSat.tonemode.value == "band":
						sec.setToneMode(switchParam.HILO)
					elif currSat.tonemode.value == "on":
						sec.setToneMode(switchParam.ON)
					elif currSat.tonemode.value == "off":
						sec.setToneMode(switchParam.OFF)
						
					if not currSat.usals.value and x < 34:
						sec.setRotorPosNum(currSat.rotorposition.value)
					else:
						sec.setRotorPosNum(0) #USALS

	def __init__(self, nimmgr):
		self.NimManager = nimmgr
		self.configuredSatellites = set()
		self.update()

# Types reported by new kernels, equated to those the motor knows.
NIM_TYPE_ALIASES = {
	"DVB-S2X": "DVB-S2",
	"DVB-T2": "DVB-T",
	"DVB-C/T": "DVB-C/T",
	"DVB-C/T2": "DVB-C/T",
	"DVB-C,T/T2": "DVB-C/T",
	"DVB-C,T": "DVB-C/T",
}

def normalizeNimType(type):
	return NIM_TYPE_ALIASES.get(type, type)

# HDSatelit (vtuner bridge, lib/dvb/hdsvtuner.cpp): USB DVB tuners linked at interface startup, one row per tuner:
# "<virtual frontend on adapter0>\t<USB frontend>\t<name>\t<systems>". Missing when no USB tuner is in the jack.
TUNERE_USB = "/tmp/hds_tunere_usb"

SISTEME_CABLU = (1, 18)      # SYS_DVBC_ANNEX_A, SYS_DVBC_ANNEX_C (linux/dvb/frontend.h)
SISTEME_TERESTRU = (3, 16)   # SYS_DVBT, SYS_DVBT2
SISTEME_SATELIT = (4, 5, 6, 17)  # SYS_DSS, SYS_DVBS, SYS_DVBS2, SYS_TURBO


def hdsMasinaMips():
	"""True on MIPS processors (Dreambox DM820, DM7080, DM520, Vu+ Solo SE, Duo2...): there, ioctl numbers are encoded
	differently than on ARM and x86. False when the machine cannot be read (tests on PC)."""
	try:
		return str(os.uname()[4]).lower().startswith("mips")
	except (AttributeError, OSError, IndexError):
		return False


def hdsIoctlCitireDvb(numar, marime, mips=None):
	"""The request number _IOR('o', number, size) of the DVB API, by processor. On ARM and x86, the direction has 2 bits
	from bit 30 (read = 2): FE_GET_INFO = 0x80A86F3D. On MIPS, it has 3 bits from bit 29 (read = 2): FE_GET_INFO =
	0x40A86F3D, and the ARM number is a write request there, refused on a frontend opened only for reading ("Operation
	not permitted", read on a Dreambox DM820): the driver's response would no longer reach the image."""
	if mips is None:
		mips = hdsMasinaMips()
	return (0x40000000 if mips else 0x80000000) | (marime << 16) | (0x6f << 8) | numar


def hdsSistemeNucleu(frontend, adaptor=0):
	"""Frontend delivery systems, as provided by the kernel (FE_GET_PROPERTY with DTV_ENUM_DELSYS, same read as the
	C++ part, eDVBFrontend): list of SYS_* numbers, or [] on any error (missing frontend, refused ioctl). Opened only
	for reading; the kernel responds from frontend data, without tuning and without touching the LNB power."""
	import array
	import struct
	try:
		import fcntl
	except ImportError:  # Tests on PC (Windows).
		return []
	p = struct.calcsize("P")
	# struct dtv_property (packed): cmd, reserved[3], union u (largest member: buffer = data[32], len,
	# reserved1[3], pointer), result.
	prop = array.array("B", bytes(4 + 12 + 32 + 4 + 12 + p + 4))
	struct.pack_into("<I", prop, 0, 44)  # DTV_ENUM_DELSYS
	# struct dtv_properties: num, then the pointer to the properties vector (aligned to 8 on 64-bit).
	props = bytearray(struct.pack("<I" + ("I" if p == 4 else "4xQ"), 1, prop.buffer_info()[0]))
	# FE_GET_PROPERTY, for now with the number used so far and on MIPS (there the request is refused and the function
	# returns []): with the correct number, a cable or terrestrial tuner without "Mode" rows of a MIPS receiver could change its
	# type to DVB-C/T at startup (hdsCabluSiTerestruDinNucleu), and the user would lose their settings. Switching to the
	# number by processor after reading /proc/bus/nim_sockets and DTV_ENUM_DELSYS on such a receiver.
	cerere = hdsIoctlCitireDvb(83, len(props), mips=False)
	try:
		fd = os.open("/dev/dvb/adapter%d/frontend%d" % (adaptor, frontend), os.O_RDONLY | os.O_NONBLOCK)
	except OSError:
		return []
	try:
		fcntl.ioctl(fd, cerere, props, True)
	except (OSError, ValueError):
		return []
	finally:
		os.close(fd)
	numar = struct.unpack_from("<I", prop, 16 + 32)[0]
	return list(prop[16:16 + min(numar, 32)])


FE_CAN_MULTISTREAM = 0x4000000   # enum fe_caps (linux/dvb/frontend.h); in C++: lib/dvb/hdsmultistream.h CAP_MULTISTREAM


def hdsMultistreamNucleu(frontend, adaptor=0):
	"""MST9 (0.8.0): True when the driver reports FE_CAN_MULTISTREAM in caps (FE_GET_INFO, same read as eDVBFrontend
	in C++, m_multistream). For satellite tuners that do not write the "Multistream:" row in /proc/bus/nim_sockets
	(Dreambox DM900/DM920, BCM45308X/BCM45208, and DM820, Si2166D: only "Type: DVB-S2"). False on any error.
	A read-only open and an ioctl at nim_sockets reading (startup and changing the type of a multiType tuner),
	without tuning and without LNB power. Request number by processor (hdsIoctlCitireDvb): DM820 is MIPS."""
	import struct
	try:
		import fcntl
	except ImportError:  # Tests on PC (Windows).
		return False
	# struct dvb_frontend_info: name[128], type, frequency_min/max/stepsize/tolerance, symbol_rate_min/max/tolerance,
	# notifier_delay, caps -> 168 bytes, caps at 164; FE_GET_INFO = _IOR('o', 61, struct dvb_frontend_info)
	cerere = hdsIoctlCitireDvb(61, 168)
	info = bytearray(168)
	try:
		fd = os.open("/dev/dvb/adapter%d/frontend%d" % (adaptor, frontend), os.O_RDONLY | os.O_NONBLOCK)
	except OSError:
		return False
	try:
		fcntl.ioctl(fd, cerere, info, True)
	except (OSError, ValueError):
		return False
	finally:
		os.close(fd)
	return bool(struct.unpack_from("=I", info, 164)[0] & FE_CAN_MULTISTREAM)


def hdsCabluSiTerestruDinNucleu(frontend):
	"""True when the kernel says the frontend knows both cable (DVB-C) and terrestrial (DVB-T/T2), but not satellite: a tuner
	that also knows satellite (Si2169C/D on Dreambox) chooses its type via multiType (hds_dinamic), not from here."""
	sisteme = set(hdsSistemeNucleu(frontend))
	return (bool(sisteme.intersection(SISTEME_CABLU)) and bool(sisteme.intersection(SISTEME_TERESTRU))
		and not sisteme.intersection(SISTEME_SATELIT))


def tunereUsb(cale=None, split=None):
	"""{virtual frontend: (name, [systems])} for USB tuners linked by the bridge; {} without them or with a corrupted list.
	The name from /proc/bus/nim_sockets of a virtual frontend is written by the board's vtuner driver (differs from board
	to board, sometimes only "VTUNER"), so the stick's real name and its systems are taken from here."""
	rezultat = {}
	try:
		with open(cale or TUNERE_USB) as f:
			for rand in f:
				campuri = rand.rstrip("\n").split("\t")
				if len(campuri) < 4:
					continue
				try:
					fe = int(campuri[0])
				except ValueError:
					continue
				sisteme = [x.strip() for x in campuri[3].split(",") if x.strip()]
				# Only an explicitly paired second input can switch device nodes.
				if split is not None and len(campuri) == 5 and "DVB-S2" in sisteme:
					import re
					if (re.fullmatch(r"/dev/dvb/adapter[1-9][0-9]*/frontend0", campuri[1])
							and campuri[4] == campuri[1][:-1] + "1"):
						split.add(fe)
				rezultat[fe] = (campuri[2].strip(), sisteme)
	except (IOError, OSError):
		pass
	return rezultat

def tipDinSisteme(sisteme):
	"""RTL2012A: tuner type from the systems of the USB stick (list of the vtuner bridge), for a vtuner driver that leaves
	Type empty in nim_sockets (Dreambox One/Two on 0.8.0 and older: AS1287, 18.12.2026); None when nothing is known."""
	sisteme = sisteme or []
	for sistem, tip in (("DVB-S2", "DVB-S2"), ("DVB-S", "DVB-S"), ("DVB-T2", "DVB-T2"), ("DVB-T", "DVB-T"), ("DVB-C", "DVB-C"), ("ATSC", "ATSC")):
		if sistem in sisteme:
			return tip
	return None

def numeTunerUsb(nume, tip, sisteme):
	"""(name shown in Tuner settings, type) for a USB tuner: stick name with "(USB)"; a cable and terrestrial
	stick (e.g., Vu+ Turbo, DVB-T/C) becomes combined, "DVB-C/T", like the board's combined tuners. An empty type
	from the vtuner driver is taken from the stick's systems (RTL2012A)."""
	if not tip:
		tip = tipDinSisteme(sisteme)
	nume = (nume or "").strip()
	if not nume or nume.lower() == "usb frontend":  # Stick does not report its name (hdsvtuner.cpp sets "USB frontend").
		nume = "USB"
	elif not nume.upper().endswith("(USB)"):
		nume = "%s (USB)" % nume
	cablu = "DVB-C" in sisteme
	terestru = "DVB-T" in sisteme or "DVB-T2" in sisteme
	if cablu and terestru and tip in ("DVB-C", "DVB-T"):
		tip = "DVB-C/T"
	return nume, tip

def hdsLegaturaImplicita(nimmgr, slot):
	"""Default of connectedTo ("equal to", "loopthrough to", "second cable of") for tuner `slot`: for an FBC tuner, the first
	root of its NIM (same fbc_set_id). Vu+ Ultimo 4K with two FBC NIMs of 8 each: J..P receive I, not A, which is on another
	NIM and another cable (internal FBC link is only in the same NIM). The first root itself, ordinary tuners, and FBC
	tuners without fbc_set_id remain with None: the first tuner in the list, as before (on the first NIM that is A)."""
	try:
		if not slot.isFBCTuner() or slot.fbc_set_id is None:
			return None
		radacini = sorted(t.slot for t in nimmgr.nim_slots
			if t.isFBCRoot() and t.fbc_set_id == slot.fbc_set_id and t.isCompatible("DVB-S"))
		if radacini and radacini[0] != slot.slot:
			return str(radacini[0])
	except Exception as e:
		print("[NimManager] legatura implicita %s: %s" % (getattr(slot, "slot", "?"), e))
	return None


def hdsTinteleFbc(manager, slotid):
	"""Physical inputs in the same FBC group, identified by driver capabilities."""
	slot = manager.nim_slots[slotid]
	if not slot.isFBCLink():
		return []
	return [n.slot for n in manager.nim_slots if n.isFBCRoot()
		and n.fbc_set_id == slot.fbc_set_id and n.isCompatible("DVB-S")
		and (slot.fbc_set_id is not None or (n.description or "").strip().lower() == (slot.description or "").strip().lower())]


def hdsFbcOcupat():
	manager = eDVBResourceManager.getInstance()
	return bool(manager and hasattr(manager, 'hdsFbcAutoOcupat') and manager.hdsFbcAutoOcupat())


def hdsRadaciniAuto(manager, slotid):
	"""First supported lease profile: confirmed FBC group, independent fixed LNBs."""
	from Components.HdsFbc import _grupa
	slot = manager.nim_slots[slotid]
	if not slot.isFBCLink() or slot.fbc_set_id is None or not _grupa(manager.nim_slots, slot.fbc_set_id):
		return []
	return [n for n in hdsTinteleFbc(manager, slotid) if 0 <= n < 31
		and manager.nim_slots[n].config.configMode.value == 'simple'
		and manager.nim_slots[n].config.diseqcMode.value in ('single', 'toneburst_a_b', 'diseqc_a_b', 'diseqc_a_b_c_d')]


def hdsAlegeriModTuner(manager, slotid):
	"""Shared TV/web choices. Advanced on a linked demodulator requires SCR."""
	slot = manager.nim_slots[slotid]
	if slot.isFBCLink():
		choices = {"nothing": _("not configured"), "advanced": _("Avansat (numai Unicable / JESS)")}
		if hdsRadaciniAuto(manager, slotid):
			choices['automatic'] = _('Automat, între intrările fixe FBC')
		if hdsTinteleFbc(manager, slotid):
			choices["equal"] = _("equal to")
			choices["loopthrough"] = _("loopthrough to")
		return choices
	choices = {"nothing": _("not configured"), "simple": _("simple"), "advanced": _("advanced")}
	for mode, targets, text in (("equal", manager.canEqualTo, _("equal to")),
			("satposdepends", manager.canDependOn, _("second cable of motorized LNB")),
			("loopthrough", manager.canConnectTo, _("loopthrough to"))):
		if targets(slotid):
			choices[mode] = text
	return choices


def hdsPastreazaAlegerea(element, choices):
	"""Keep a legacy invalid value visible without changing or saving it."""
	choices = dict(choices)
	if element.value not in choices:
		choices[element.value] = _("Configurație incompatibilă: %s") % element.value
	element.setChoices(choices, default=element.default)
	element._descr = None


def hdsEroareFbc(manager, slotid):
	"""Validate active settings only; never migrate the user's stored values."""
	slot = manager.nim_slots[slotid]
	if not slot.isFBCLink() or not slot.isCompatible("DVB-S"):
		return ""
	cfg = slot.config
	mode = cfg.configMode.value
	if mode == "nothing":
		return ""
	if mode == 'automatic':
		return '' if hdsRadaciniAuto(manager, slotid) else _('Modul automat cere o intrare FBC configurată pentru antenă fixă.')
	if mode in ("equal", "loopthrough"):
		if cfg.connectedTo.value in [str(n) for n in hdsTinteleFbc(manager, slotid)]:
			return ""
		return _("Alege o intrare cu mufă din același grup FBC.")
	if mode != "advanced":
		return _("Acest demodulator FBC nu are mufă. Leagă-l la o intrare cu mufă sau folosește modul avansat cu Unicable / JESS.")
	try:
		active = {sat[0] for sat in manager.satList} | set(range(3601, 3605))
		used = {int(s.lnb.value) for pos, s in cfg.advanced.sat.items() if pos in active and int(s.lnb.value)}
		if not used or any(cfg.advanced.lnb[n].lof.value != "unicable" for n in used):
			return _("Pe un demodulator FBC fără mufă, modul avansat cere Unicable / JESS la fiecare LNB folosit.")
		if any(cfg.advanced.lnb[n].diseqcMode.value == "1_2" for n in used):
			return _("Motorul se configurează pe intrarea FBC cu mufă. Demodulatorul legat nu trimite comenzi de motor.")
		if (getattr(cfg.advanced, "unicableconnected", None) is not None
				and cfg.advanced.unicableconnected.value
				and cfg.advanced.unicableconnectedTo.value not in [str(n) for n in hdsTinteleFbc(manager, slotid)]):
			return _("Alege o intrare cu mufă din același grup FBC.")
	except (AttributeError, KeyError, TypeError, ValueError):
		return _("Configurația avansată FBC este incompletă. Alege LNB-ul Unicable / JESS.")
	return ""


HDS_MODURI_SATELIT = ("simple", "advanced", "equal", "satposdepends", "loopthrough", "automatic")  # satellite configMode
HDS_MASCA_TIP = {"DVB-S": 1, "DVB-S2": 1, "DVB-C": 2, "DVB-T": 4, "DVB-C/T": 6, "ATSC": 8}  # 1 << feSatellite/feCable/feTerrestrial/feATSC


def hdsMastiTipuri(nim_slots, peSatelit=None):
	"""For settings help we simulate satellite selection on a single tuner."""
	masti = {}
	for slot in nim_slots:
		masca = -1
		try:
			if getattr(slot.config.multiType, "hds_dinamic", False):
				tip = "DVB-S" if slot is peSatelit else slot.getType()
				masca = HDS_MASCA_TIP.get(tip, -1)
		except (AttributeError, KeyError, IndexError):
			pass
		masti[slot.slot] = masca
	if not any(m > 0 and m & 6 for m in masti.values()):
		return dict((slot, -1) for slot in masti)
	return masti


def hdsAjutorTipTuner(manager, slot):
	"""Channels in the list can use automatic tuning, even if a scan type is selected."""
	if not getattr(slot.config.multiType, "hds_dinamic", False) or slot.config_mode == "nothing":
		return ""
	tipuri = slot.getMultiTypeList().values()
	if "DVB-T" not in tipuri and "DVB-C/T" not in tipuri:
		return ""
	satelit = slot.getType()
	if satelit not in ("DVB-S2", "DVB-S"):
		satelit = next((tip for tip in ("DVB-S2", "DVB-S") if tip in tipuri), None)
	if not satelit or hdsMastiTipuri(manager.nim_slots, slot)[slot.slot] != -1:
		return ""
	return _("Poți lăsa %s și pentru canalele DVB-T din listă.") % satelit


def hdsTrimiteTipuriAlese(nim_slots):
	"""DMV6: the C++ side only knows what the kernel can do (DTV_ENUM_DELSYS), so on a multi-system tuner without
	/proc/stb/frontend/N/mode (Dreambox DM900/DM920/DM7080, Si2169C/D) a terrestrial channel went to the first tuner, even
	the one set up for satellite. Tell it the type of each such tuner (the person's choice or the driver type, the same
	one the tuner setup and the scan use); every other tuner gets -1, the old choice. When no such tuner is set for cable
	or terrestrial, every tuner gets -1 too: an untouched receiver keeps playing cable/terrestrial channels as before.
	The enigma.py of an older image (a test package replaces only the binary) lacks the method: then it is taken from the
	binary module itself; an older binary without it is left as it was."""
	manager = eDVBResourceManager.getInstance()
	trimite = getattr(manager, "setHdsTipuriAlese", None)
	if trimite is None:
		try:
			import _enigma
			for nume in ("eDVBResourceManager_setHdsTipuriAlese", "eDVBResourceManagerPtr_setHdsTipuriAlese"):
				functie = getattr(_enigma, nume, None)
				if functie is not None:
					trimite = lambda slot, masca, _f=functie: _f(manager, slot, masca)
					break
		except Exception as e:
			print("[NimManager] tipurile tunerelor: %r" % (e,))
	if trimite is None:
		return
	masti = hdsMastiTipuri(nim_slots)
	print("[NimManager] tipurile tunerelor: %s" % masti)
	for slot, masca in sorted(masti.items()):
		try:
			trimite(slot, masca)
		except Exception as e:
			print("[NimManager] tipurile tunerului %s: %r" % (slot, e))


def hdsTipSalvatDeOm(manager, slotid):
	"""Called only by an explicit save (TV Satconfig.keySave, web tuner save), never by a change or a cancel: on a
	tuner without /proc/stb/frontend/N/mode the default follows the driver, so the saved choice is written even when it
	equals the current default. Returns the previous save_forced, for a rollback; None when nothing applies."""
	try:
		slot = manager.nim_slots[slotid]
		if not slot.isMultiType():
			return None
		element = slot.config.multiType
	except (AttributeError, KeyError, IndexError):
		return None
	if not getattr(element, "hds_dinamic", False):
		return None
	if _otherUsbInput(element, element.value):
		hdsSwapUsbModes(slot)
	vechi = element.save_forced
	element.save_forced = True
	return vechi


def _otherUsbInput(element, choice):
	return getattr(element, "hds_usb_split", False) and choice != (element.saved_value or element.default)


def hdsSwapUsbModes(slot):
	"""Exchange the saved modes on explicit save or rollback, never on preview."""
	stored = slot.config.content.stored_values
	mode = slot.config.configMode
	current = mode.saved_value
	mode.saved_value = stored.pop("hdsOtherInputMode", None)
	if current is not None:
		stored["hdsOtherInputMode"] = current


def hdsAplicaTipTuner(manager, slotid, valoare):
	"""Use the same notifier and configuration rebuild for TV and web."""
	slot = manager.nim_slots[slotid]
	if not slot.isMultiType() or valoare not in slot.config.multiType.choices:
		raise ValueError(_("Tip de tuner necunoscut."))
	element = slot.config.multiType
	old = element.value
	# Materialize saved settings before InitNimManager replaces their elements.
	config.Nims.saved_value
	try:
		if old != valoare:
			element.value = valoare
		if _otherUsbInput(element, valoare):
			# Build the form with the other input's mode. Unrelated settings
			# writes must still serialize the saved type and its original mode.
			stored = slot.config.content.stored_values
			saved = stored.get("configMode")
			if saved is not None or "hdsOtherInputMode" in stored:
				stored["configMode"] = stored.get("hdsOtherInputMode")
			try:
				InitNimManager(manager)
			finally:
				slot.config.configMode.saved_value = saved
				slot.config.saved_value
		else:
			InitNimManager(manager)
	except Exception:
		try:
			element.value = old
			InitNimManager(manager)
		except Exception:
			raise RuntimeError(_("Tipul tunerului nu s-a putut restabili. Verifică setările tunerului."))
		raise


# ATS0312A (0.8.0): ATSC lists (North America, South Korea) from atsc.xml, read here, without kernel. First the user list
# (/etc/enigma2/atsc.xml), then the image list (/etc/tuxbox/atsc.xml), as in OE-Alliance. Values: lib/dvb/hdsatsc.h (frequency in Hz;
# modulation 0 Auto, 1-5 16QAM..256QAM, 6 8VSB, 7 16VSB; system 0 ATSC, 1 American cable). atsc.xml does not have the system
# attribute: the system is taken by modulation (QAM = American cable, annex B), so the user does not have to choose anything.
CAI_ATSC = ("/etc/enigma2/atsc.xml", "/etc/tuxbox/atsc.xml")
ATSC_MOD_AUTO, ATSC_MOD_VSB8, ATSC_MOD_VSB16 = 0, 6, 7
ATSC_SISTEM_ATSC, ATSC_SISTEM_ANEXA_B = 0, 1
ATSC_INV_AUTO = 2


def atscSistem(sistem, modulatie):
	"""System kept when it is a known one, otherwise by modulation (same rule as hdsatsc::sistemNormalizat)."""
	if sistem in (ATSC_SISTEM_ATSC, ATSC_SISTEM_ANEXA_B):
		return sistem
	return ATSC_SISTEM_ANEXA_B if 1 <= modulatie <= 5 else ATSC_SISTEM_ATSC


def citesteAtsc(cai=None):
	"""([(name, flags)], {name: [(3, frequency, modulation, inversion, system)]}) from the first readable atsc.xml; ([],
	{}) without a file or with a corrupted one. Entries without frequency are skipped (does not tune to 0 Hz)."""
	import xml.etree.ElementTree as ET
	for cale in cai or CAI_ATSC:
		try:
			radacina = ET.parse(cale).getroot()
		except (IOError, OSError, ET.ParseError):
			continue
		lista, transpondere = [], {}
		for furnizor in radacina.iter("atsc"):
			nume = (furnizor.get("name") or "").strip()
			if not nume:
				continue
			try:
				steaguri = int(furnizor.get("flags") or 0, 0)
			except ValueError:
				steaguri = 0
			tps = []
			for tp in furnizor.iter("transponder"):
				def numar(cheie, implicit):
					try:
						return int(tp.get(cheie))
					except (TypeError, ValueError):
						return implicit
				frecventa = numar("frequency", 0)
				if frecventa <= 0:
					continue
				modulatie = numar("modulation", ATSC_MOD_AUTO)
				if not 0 <= modulatie <= ATSC_MOD_VSB16:
					modulatie = ATSC_MOD_AUTO
				inversare = numar("inversion", ATSC_INV_AUTO)
				if inversare not in (0, 1):
					inversare = ATSC_INV_AUTO
				tps.append((3, frecventa, modulatie, inversare, atscSistem(numar("system", -1), modulatie)))
			if nume not in transpondere:
				lista.append((nume, steaguri))
				transpondere[nume] = tps
		print("[NimManager] %s: %d liste ATSC" % (cale, len(lista)))
		return lista, transpondere
	return [], {}


class NIM(object):
	def isFBCLink(self):
		return self.fbc_role == 2

	def isFBCRoot(self):
		return self.fbc_role == 1

	def isFBCTuner(self):
		return self.fbc_role != 0

	def canBeCompatible(self, what):
		return self.isCompatible(what)

	def __init__(self, slot, type, description, has_outputs = True, internally_connectable = None, multi_type = {}, frontend_id = None, i2c = None, is_empty = False, multistream = False, s2x = False, supports_blind_scan = False):
		self.slot = slot
		# RPA0612A (AS562): tuner has blind scan in the driver ("Supports_Blind_Scan: yes" in /proc/bus/nim_sockets,
		# e.g., avl62x1 on Novaler 4K PRO); OE-A Blindscan plugin (dmmBlindScan) calls supportsBlindScan() on open.
		self.supports_blind_scan = bool(supports_blind_scan)
		# Stream filter (ISI) and DVB-S2 PLS: tuners that announce themselves as "DVB-S2X" or "Multistream: yes".
		self.multistream = bool(multistream)
		# Tuner announces itself as "Type: DVB-S2X" in /proc/bus/nim_sockets (the type remains DVB-S2, as in the rest of the image);
		# only for what Information > Tuners shows ("Can receive").
		self.s2x = bool(s2x)

		if type not in ("DVB-S", "DVB-C", "DVB-T", "DVB-S2", "DVB-C/T", "ATSC", None):
			print("warning: unknown NIM type %s, not using." % type)
			type = None

		self.type = type
		self.description = description
		self.has_outputs = has_outputs
		self.internally_connectable = internally_connectable
		self.multi_type = multi_type
		self.i2c = i2c
		self.frontend_id = frontend_id
		self.__is_empty = is_empty
		self.fbc_role = 0
		self.fbc_set_id = None

	def isCompatible(self, what):
		if not self.isSupported():
			return False
		compatible = {
				None: (None,),
				"DVB-S": ("DVB-S", None),
				"DVB-C": ("DVB-C", None),
				"DVB-T": ("DVB-T", None),
				"DVB-S2": ("DVB-S", "DVB-S2", None),
				"DVB-C/T": ("DVB-C", "DVB-T", None),
				"ATSC": ("ATSC", None),
			}
		return what in compatible[self.type]
	
	def getType(self):
		return self.type
	
	def connectableTo(self):
		connectable = {
				"DVB-S": ("DVB-S", "DVB-S2"),
				"DVB-C": ("DVB-C",),
				"DVB-T": ("DVB-T",),
				"DVB-S2": ("DVB-S", "DVB-S2"),
				"DVB-C/T": ("DVB-C", "DVB-T"),
				"ATSC": ("ATSC",),
			}
		return connectable[self.type]

	def supportsBlindScan(self):
		return self.supports_blind_scan

	def getSlotName(self):
		# get a friendly description for a slot name.
		# we name them "Tuner A/B/C/...", because that's what's usually written on the back
		# of the device.
		return _("Tuner ") + chr(ord('A') + self.slot)

	slot_name = property(getSlotName)

	def getSlotID(self):
		return chr(ord('A') + self.slot)
	
	def getI2C(self):
		return self.i2c
	
	def hasOutputs(self):
		return self.has_outputs
	
	def internallyConnectableTo(self):
		return self.internally_connectable
	
	def setInternalLink(self):
		if self.internally_connectable is not None:
			print("setting internal link on frontend id", self.frontend_id)
			self.hdsScrieRfSwitch("internal")
		
	def removeInternalLink(self):
		if self.internally_connectable is not None:
			print("removing internal link on frontend id", self.frontend_id)
			self.hdsScrieRfSwitch("external")

	def hdsScrieRfSwitch(self, valoare):
		"""LNX3112A: on a computer with a kernel module that makes /proc/stb, the file belongs to root: the refusal stopped the program at start."""
		try:
			with open("/proc/stb/frontend/%d/rf_switch" % self.frontend_id, "w") as f:
				f.write(valoare)
		except OSError as e:
			print("[NimManager] rf_switch %s: %s" % (self.frontend_id, e))
	
	def isMultiType(self):
		return (len(self.multi_type) > 0)

	def isMultistream(self):
		"""Satellite tuner can choose a stream (ISI) and PLS sequence of a multistream DVB-S2 transponder."""
		return self.multistream and self.isCompatible("DVB-S2")

	@staticmethod
	def numeCuCabluSiTerestru(nume):
		"""True when the tuner name from /proc/bus/nim_sockets says both cable and terrestrial. Systems are taken from
		groups starting with "DVB-", separated by "/" or ",": "DVB-C,T/T2 NIM" (Viper 4K V20), "ATBM7821 DVB-T2/C" (combined
		tuner of Octagon SF8008 and SF8008 MINI), "MXL608 DVB-C/T/T2", "DVB-C/DVB-T2". No: "DVB-S2 NIM", "Si2166D", "Tuner
		DVB-T2", "DVB-C NIM". Why: the driver of
		these boards (hi-dvb.ko, proc_bus_nim_sockets_read) writes at "Type:" only the first system in its list (DVB-S2,
		DVB-S, DVB-T2, DVB-T, ..., DVB-C), so the combined tuner announces itself as "Type: DVB-T2", and the cable is
		only seen from the name. In "DVB-T2/C" the string "DVB-C" does not appear, and the old test below missed it."""
		import re
		cablu = terestru = False
		for grup in re.findall(r"DVB-([A-Z0-9]+(?:\s*[/,]\s*(?:DVB-)?[A-Z0-9]+)*)", (nume or "").upper()):
			for sistem in re.split(r"\s*[/,]\s*", grup):
				if sistem.startswith("DVB-"):
					sistem = sistem[4:]
				if sistem in ("C", "C2"):
					cablu = True
				elif sistem in ("T", "T2"):
					terestru = True
		return cablu and terestru

	def isEmpty(self):
		return self.__is_empty
	
	# empty tuners are supported!
	def isSupported(self):
		return (self.frontend_id is not None) or self.__is_empty
	
	# returns dict {<slotid>: <type>}
	def getMultiTypeList(self):
		return self.multi_type

	slot_id = property(getSlotID)

	def getFriendlyType(self):
		return {
			"DVB-S": "DVB-S", 
			"DVB-T": "DVB-T",
			"DVB-S2": "DVB-S2",
			"DVB-C": "DVB-C",
			"DVB-C/T": "DVB-C/T2",
			"ATSC": "ATSC",
			None: _("empty")
			}[self.type]

	friendly_type = property(getFriendlyType)

	def getFriendlyFullDescription(self):
		nim_text = self.slot_name + ": "
			
		if self.empty:
			nim_text += _("(empty)")
		elif not self.isSupported():
			nim_text += self.description + " (" + _("not supported") + ")"
		else:
			nim_text += self.description + " (" + self.friendly_type + ")"
		
		return nim_text

	friendly_full_description = property(getFriendlyFullDescription)
	config_mode = property(lambda self: config.Nims[self.slot].configMode.value)
	config = property(lambda self: config.Nims[self.slot])
	empty = property(lambda self: self.type is None)

class NimManager:
	def getConfiguredSats(self):
		return self.sec.getConfiguredSats()

	def getTransponders(self, pos):
		if pos in self.transponders:
			return self.transponders[pos]
		else:
			return []

	def getTranspondersCable(self, nim):
		nimConfig = config.Nims[nim]
		if nimConfig.configMode.value != "nothing" and nimConfig.cable.scan_type.value == "provider":
			return self.transponderscable[self.cablesList[nimConfig.cable.scan_provider.index][0]]
		return [ ]

	def getTranspondersTerrestrial(self, region):
		return self.transpondersterrestrial[region]

	# HDSatelit: name required by terrestrial scan of other images (TerrestrialScan, seen on a receiver): list of regions
	# from terrestrial.xml, the same one the image reads for tuner settings.
	def getTerrestrialsList(self):
		return self.terrestrialsList
	
	def getCableDescription(self, nim):
		return self.cablesList[config.Nims[nim].scan_provider.index][0]

	def getCableFlags(self, nim):
		return self.cablesList[config.Nims[nim].scan_provider.index][1]

	def getTerrestrialDescription(self, nim):
		return self.terrestrialsList[config.Nims[nim].terrestrial.index][0]

	def getTerrestrialFlags(self, nim):
		return self.terrestrialsList[config.Nims[nim].terrestrial.index][1]

	# ATS0312A: ATSC lists (atsc.xml, citesteAtsc), with the same names as for cable and terrestrial.
	def getTranspondersATSC(self, nim):
		try:
			nimConfig = config.Nims[nim]
			if nimConfig.configMode.value != "nothing" and self.atscList:
				return self.transpondersatsc[self.atscList[nimConfig.atsc.index][0]]
		except (AttributeError, IndexError, KeyError):
			pass
		return []

	def getATSCDescription(self, nim):
		return self.atscList[config.Nims[nim].atsc.index][0]

	def getATSCFlags(self, nim):
		return self.atscList[config.Nims[nim].atsc.index][1]

	def getSatDescription(self, pos):
		return self.satellites[pos]

	def sortFunc(self, x):
		orbpos = x[0]
		if orbpos > 1800:
			return orbpos - 3600
		else:
			return orbpos + 1800

	def readTransponders(self):
		# read initial networks from file. we only read files which we are interested in,
		# which means only these where a compatible tuner exists.
		self.satellites = { }
		self.transponders = { }
		self.transponderscable = { }
		self.transpondersterrestrial = { }
		self.transpondersatsc = { }
		db = eDVBDB.getInstance()
		if self.hasNimType("DVB-S"):
			# HDSatelit (SXP): a satellites.xml shortened by a foreign channel list receives back, from the image list, the satellites
			# on which the user has channels or has them on tuners (union, nothing deleted; Components/HdsSatelitiImagine.py).
			try:
				from Components.HdsSatelitiImagine import uneste_la_pornire
				uneste_la_pornire(la_baza_schimbata=db.reloadServicelist)
			except Exception as e:
				print("[NimManager] unirea cu lista satelitilor imaginii: %s" % e)
			print("Reading satellites.xml")
			db.readSatellites(self.satList, self.satellites, self.transponders)
			self.satList.sort(key = self.sortFunc) # sort by orbpos
			#print "SATLIST", self.satList
			#print "SATS", self.satellites
			#print "TRANSPONDERS", self.transponders

		if self.hasNimType("DVB-C"):
			print("Reading cables.xml")
			db.readCables(self.cablesList, self.transponderscable)
#			print "CABLIST", self.cablesList
#			print "TRANSPONDERS", self.transponders

		if self.hasNimType("DVB-T"):
			print("Reading terrestrial.xml")
			db.readTerrestrials(self.terrestrialsList, self.transpondersterrestrial)
#			print "TERLIST", self.terrestrialsList
#			print "TRANSPONDERS", self.transpondersterrestrial

		if self.hasNimType("ATSC"):
			print("Reading atsc.xml")
			self.atscList, self.transpondersatsc = citesteAtsc()

	def enumerateNIMs(self):
		# enum available NIMs. This is currently very dreambox-centric and uses the /proc/bus/nim_sockets interface.
		# the result will be stored into nim_slots.
		# the content of /proc/bus/nim_sockets looks like:
		# NIM Socket 0:
		#          Type: DVB-S
		#          Name: BCM4501 DVB-S2 NIM (internal)
		# NIM Socket 1:
		#          Type: DVB-S
		#          Name: BCM4501 DVB-S2 NIM (internal)
		# NIM Socket 2:
		#          Type: DVB-T
		#          Name: Philips TU1216
		# NIM Socket 3:
		#          Type: DVB-S
		#          Name: Alps BSBE1 702A
		
		#
		# Type will be either "DVB-S", "DVB-S2", "DVB-T", "DVB-C" or None.

		# nim_slots is an array which has exactly one entry for each slot, even for empty ones.
		self.nim_slots = [ ]

		nimfile = tryOpen("/proc/bus/nim_sockets") or hdsNimSocketsPC()

		if nimfile is None:
			return

		current_slot = None

		entries = {}
		for line in nimfile.readlines():
			if line == "":
				break
			if line.strip().startswith("NIM Socket"):
				parts = line.strip().split(" ")
				current_slot = int(parts[2][:-1])
				entries[current_slot] = {}
			elif line.strip().startswith("Type:"):
				tip = str(line.strip()[6:])
				entries[current_slot]["type"] = normalizeNimType(tip)
				entries[current_slot]["isempty"] = False
				if tip == "DVB-S2X":
					entries[current_slot]["multistream"] = True
					entries[current_slot]["s2x"] = True
			elif line.strip().startswith("Multistream:"):
				entries[current_slot]["multistream"] = line.strip()[len("Multistream:"):].strip().lower() == "yes"
			elif line.strip().startswith("Supports_Blind_Scan:"):
				entries[current_slot]["supports_blind_scan"] = line.strip()[len("Supports_Blind_Scan:"):].strip().lower() == "yes"
			elif line.strip().startswith("Name:"):
				entries[current_slot]["name"] = str(line.strip()[6:])
				entries[current_slot]["isempty"] = False
			elif line.strip().startswith("Has_Outputs:"):
				input = str(line.strip()[len("Has_Outputs:") + 1:])
				entries[current_slot]["has_outputs"] = (input == "yes")
			elif line.strip().startswith("Internally_Connectable:"):
				input = int(line.strip()[len("Internally_Connectable:") + 1:])
				entries[current_slot]["internally_connectable"] = input
			elif line.strip().startswith("Frontend_Device:"):
				input = int(line.strip()[len("Frontend_Device:") + 1:])
				entries[current_slot]["frontend_device"] = input
			elif  line.strip().startswith("Mode"):
				# "Mode 0: DVB-T" -> ["Mode 0", " DVB-T"]
				split = line.strip().split(":")
				# "Mode 0" -> ["Mode, "0"]
				split2 = split[0].split(" ")
				modes = entries[current_slot].get("multi_type", {})
				modes[split2[1]] = normalizeNimType(split[1].strip())
				entries[current_slot]["multi_type"] = modes
			elif line.strip().startswith("I2C_Device:"):
				input = int(line.strip()[len("I2C_Device:") + 1:])
				entries[current_slot]["i2c"] = input
			elif line.strip().startswith("empty"):
				entries[current_slot]["type"] = None
				entries[current_slot]["name"] = _("N/A")
				entries[current_slot]["isempty"] = True
		nimfile.close()
		
		from os import path
		split_usb = set()
		usb = tunereUsb(split=split_usb)
		
		for id, entry in list(entries.items()):
			if not ("name" in entry and "type" in entry):
				entry["name"] =  _("N/A")
				entry["type"] = None
			if entry.get("frontend_device") in split_usb:
				# Some boards give virtual slots an empty or fixed type.
				systems = usb[entry["frontend_device"]][1]
				entry["type"] = "DVB-C" if "DVB-C" in systems else "DVB-T"
				entry["isempty"] = False
			# RTL2012A: also with an empty Type line (the driver ignored the type sent by the bridge), not with an empty slot.
			if (entry.get("type") is not None or ("type" in entry and not entry.get("isempty"))) and entry.get("frontend_device") in usb:
				# USB DVB tuner, via vtuner bridge: stick name, not the one set by the vtuner driver.
				nume_usb, sisteme_usb = usb[entry["frontend_device"]]
				entry["name"], entry["type"] = numeTunerUsb(nume_usb, entry["type"], sisteme_usb)
				print("[NimManager] tuner USB pe slotul %d: %s (%s)" % (id, entry["name"], entry["type"]))
			name = entry.get("name", "")
			# Vu+ Duo 4K Lite (platform-util drivers): BCM3466 terrestrial tuner and BCM3148/BCM3158 cable tuner do not announce
			# themselves with their type; by name they receive the type and name of Vu+ tuners (same as on Duo 4K and Uno 4K SE).
			chip = next((c for c in ("3466", "3148", "3158") if c in name), None)
			if chip == "3466" and "DVB-T" in name:
				entry["type"], entry["name"] = "DVB-T", "Vuplus DVB-T NIM(BCM3466)"
				name = entry["name"]
			elif chip in ("3148", "3158") and "DVB-C" in name and "DVB-T" not in name and "T2" not in name:
				entry["type"], entry["name"] = "DVB-C", "Vuplus DVB-C NIM(BCM%s)" % chip
				name = entry["name"]
			if ("DVB-C" in name and ("DVB-T" in name or "T2" in name)) or ("DVB-C" in name and "T/T2" in name):
				entry["type"] = "DVB-C/T"
			elif entry["type"] in ("DVB-T", "DVB-C") and NIM.numeCuCabluSiTerestru(name):
				# SF8008 and SF8008 MINI: "Type: DVB-T2" + "Name: ATBM7821 DVB-T2/C" (see NIM.numeCuCabluSiTerestru).
				entry["type"] = "DVB-C/T"
			elif (entry["type"] in ("DVB-T", "DVB-C") and entry.get("frontend_device") is not None
					and entry.get("frontend_device") not in usb and not entry.get("multi_type")
					and hdsCabluSiTerestruDinNucleu(entry["frontend_device"])):
				# ZGEMMA H8.2H Plus: "Type: DVB-T2" + "Name: m88dm6000", the name does not state the systems; the kernel provides
				# DVB-T2, DVB-T and DVB-C (DTV_ENUM_DELSYS). Remained DVB-T, the tuner did not receive cable settings, and
				# cable channels did not start. Tuners with "Mode" rows (multiType, e.g., Dreambox) remain on their choice.
				entry["type"] = "DVB-C/T"
				print("[NimManager] slotul %d (%s): cablu si terestru, dupa sistemele din nucleu" % (id, name))
			if not ("i2c" in entry):
				entry["i2c"] = None
			if not ("has_outputs" in entry):
				entry["has_outputs"] = True
			if "frontend_device" in entry: # check if internally connectable
				if path.exists("/proc/stb/frontend/%d/rf_switch" % entry["frontend_device"]):
					entry["internally_connectable"] = entry["frontend_device"] - 1
				else:
					entry["internally_connectable"] = None
			else:
				entry["frontend_device"] = entry["internally_connectable"] = None
			# One virtual slot, two mutually exclusive physical inputs.
			split = entry["frontend_device"] in split_usb and entry["type"] in ("DVB-C/T", "DVB-C", "DVB-T")
			if split:
				entry["multi_type"] = {"0": entry["type"], "1": "DVB-S2"}
			if not ("multi_type" in entry):
				entry["multi_type"] = {}
			if ("multistream" not in entry and str(entry.get("type") or "").startswith("DVB-S")
					and entry.get("frontend_device") is not None and entry.get("frontend_device") not in usb):
				# MST9 (0.8.0): without the "Multistream:" row (Dreambox DM900/DM920) the driver is asked (FE_CAN_MULTISTREAM);
				# otherwise the scan skipped multistream muxes (9E 12303 PLS) and manual scan said the tuner could not choose the
				# stream. Whoever writes the row (HiSilicon, Vu+) remains on it.
				entry["multistream"] = hdsMultistreamNucleu(entry["frontend_device"])
				if entry["multistream"]:
					print("[NimManager] slotul %d (%s): multistream dupa driver (FE_CAN_MULTISTREAM)" % (id, entry.get("name")))
			self.nim_slots.append(NIM(slot = id, description = entry["name"], type = entry["type"], has_outputs = entry["has_outputs"], internally_connectable = entry["internally_connectable"], multi_type = entry["multi_type"], frontend_id = entry["frontend_device"], i2c = entry["i2c"], is_empty = entry["isempty"], multistream = entry.get("multistream", False), s2x = entry.get("s2x", False), supports_blind_scan = entry.get("supports_blind_scan", False)))
			if split:
				self.nim_slots[-1].hds_usb_split = True
		from Components.HdsFbc import descopera
		fbc = descopera(self.nim_slots)
		for tuner in self.nim_slots:
			tuner.hds_usb = tuner.frontend_id in usb
			tuner.fbc_role, tuner.fbc_set_id = fbc.get(tuner.frontend_id, (0, None))

	def hasNimType(self, chktype):
		for slot in self.nim_slots:
			if slot.isCompatible(chktype):
				return True
			for type in list(slot.getMultiTypeList().values()):
				if chktype == type or (getattr(slot, "hds_usb_split", False) and (
						(type == "DVB-S2" and chktype == "DVB-S") or (type == "DVB-C/T" and chktype in ("DVB-C", "DVB-T")))):
					return True
		return False
	
	def getNimType(self, slotid):
		return self.nim_slots[slotid].type
	
	def getNimDescription(self, slotid):
		return self.nim_slots[slotid].friendly_full_description
	
	def getNimName(self, slotid):
		return self.nim_slots[slotid].description
	
	def getNim(self, slotid):
		return self.nim_slots[slotid]
	
	def getI2CDevice(self, slotid):
		return self.nim_slots[slotid].getI2C()

	def getNimListOfType(self, type, exception = -1):
		# returns a list of indexes for NIMs compatible to the given type, except for 'exception'
		list = []
		for x in self.nim_slots:
			if x.isCompatible(type) and x.slot != exception:
				list.append(x.slot)
		return list

	def __init__(self):
		self.satList = [ ]
		self.cablesList = []
		self.terrestrialsList = []
		self.atscList = []
		self.enumerateNIMs()
		self.readTransponders()
		# ATS0312A: Scan > ATSC entry (data/menu.xml, requires="HdsTunerAtsc") only with an ATSC tuner in the receiver.
		try:
			from Components.SystemInfo import SystemInfo
			SystemInfo["HdsTunerAtsc"] = self.hasNimType("ATSC")
		except Exception as e:
			print("[NimManager] HdsTunerAtsc: %r" % (e,))
		InitNimManager(self)	#init config stuff

	# get a list with the friendly full description
	def nimList(self):
		list = [ ]
		for slot in self.nim_slots:
			list.append(slot.friendly_full_description)
		return list
	
	def getSlotCount(self):
		return len(self.nim_slots)
	
	def hasOutputs(self, slotid):
		return self.nim_slots[slotid].hasOutputs()
	
	def nimInternallyConnectableTo(self, slotid):
		return self.nim_slots[slotid].internallyConnectableTo()
	
	def nimRemoveInternalLink(self, slotid):
		self.nim_slots[slotid].removeInternalLink()
	
	def canConnectTo(self, slotid):
		slots = []
		if self.nim_slots[slotid].internallyConnectableTo() is not None:
			slots.append(self.nim_slots[slotid].internallyConnectableTo())
		for type in self.nim_slots[slotid].connectableTo(): 
			for slot in self.getNimListOfType(type, exception = slotid):
				if self.hasOutputs(slot):
					slots.append(slot)
		# remove nims, that have a conntectedTo reference on
		for testnim in slots[:]:
			for nim in self.getNimListOfType("DVB-S", slotid):
				nimConfig = self.getNimConfig(nim)
				if "configMode" in nimConfig.content.items and nimConfig.configMode.value == "loopthrough" and int(nimConfig.connectedTo.value) == testnim:
					slots.remove(testnim)
					break 
		slots.sort()
		
		return slots
	
	def canEqualTo(self, slotid):
		type = self.getNimType(slotid)
		if type == "DVB-S2":
			type = "DVB-S"
		nimList = self.getNimListOfType(type, slotid)
		for nim in nimList[:]:
			mode = self.getNimConfig(nim)
			if mode.configMode.value == "loopthrough" or mode.configMode.value == "satposdepends":
				nimList.remove(nim)
		return nimList

	def canDependOn(self, slotid):
		type = self.getNimType(slotid)
		if type == "DVB-S2":
			type = "DVB-S"
		nimList = self.getNimListOfType(type, slotid)
		positionerList = []
		for nim in nimList[:]:
			mode = self.getNimConfig(nim)
			nimHaveRotor = mode.configMode.value == "simple" and mode.diseqcMode.value == "positioner"
			if not nimHaveRotor and mode.configMode.value == "advanced":
				for x in range(3601, 3605):
					lnb = int(mode.advanced.sat[x].lnb.value)
					if lnb != 0:
						nimHaveRotor = True
						break
				if not nimHaveRotor:
					for sat in list(mode.advanced.sat.values()):
						lnb_num = int(sat.lnb.value)
						diseqcmode = lnb_num and mode.advanced.lnb[lnb_num].diseqcMode.value or ""
						if diseqcmode == "1_2":
							nimHaveRotor = True
							break
			if nimHaveRotor:
				alreadyConnected = False
				for testnim in nimList:
					testmode = self.getNimConfig(testnim)
					if testmode.configMode.value == "satposdepends" and int(testmode.connectedTo.value) == int(nim):
						alreadyConnected = True
						break
				if not alreadyConnected:
					positionerList.append(nim)
		return positionerList
	
	def getNimConfig(self, slotid):
		return config.Nims[slotid]
	
	def getSatName(self, pos):
		for sat in self.satList:
			if sat[0] == pos:
				return sat[1]
		return _("N/A")

	def getSatList(self):
		return self.satList
	
	# returns True if something is configured to be connected to this nim
	# if slotid == -1, returns if something is connected to ANY nim
	def somethingConnected(self, slotid = -1):
		if (slotid == -1):
			connected = False
			for id in range(self.getSlotCount()):
				if self.somethingConnected(id):
					connected = True
			return connected
		else:
			nim = config.Nims[slotid]
			configMode = nim.configMode.value
		
			if self.nim_slots[slotid].isCompatible("DVB-S") or self.nim_slots[slotid].isCompatible("DVB-T") or self.nim_slots[slotid].isCompatible("DVB-C") \
					or self.nim_slots[slotid].isCompatible("ATSC"):
				return not (configMode == "nothing")

	def getNimListForSat(self, orb_pos):
		"""DVB-S tuners (their numbers) that have set the satellite at position orb_pos (tenths of a degree); as in OE-Alliance,
		required by the FastScan plugin (the tuner on which the operator's fast scan can be performed)."""
		lista = []
		for nim in self.nim_slots:
			try:
				if nim.isCompatible("DVB-S") and orb_pos in [sat[0] for sat in self.getSatListForNim(nim.slot)]:
					lista.append(nim.slot)
			except Exception as e:
				print("[NimManager] getNimListForSat %s: %s" % (nim.slot, e))
		return lista

	def getSatListForNim(self, slotid):
		list = []
		if config.Nims[slotid].configMode.value == 'automatic':
			found = {}
			for root in hdsRadaciniAuto(self, slotid):
				for sat in self.getSatListForNim(root): found[sat[0]] = sat
			return [found[n] for n in sorted(found)]
		if self.nim_slots[slotid].isCompatible("DVB-S"):
			nim = config.Nims[slotid]
			#print "slotid:", slotid

			#print "self.satellites:", self.satList[config.Nims[slotid].diseqcA.index]
			#print "diseqcA:", config.Nims[slotid].diseqcA.value
			configMode = nim.configMode.value

			if configMode == "equal":
				slotid = int(nim.connectedTo.value)
				nim = config.Nims[slotid]
				configMode = nim.configMode.value
			elif configMode == "loopthrough":
				slotid = self.sec.getRoot(slotid, int(nim.connectedTo.value))
				nim = config.Nims[slotid]
				configMode = nim.configMode.value

			if configMode == "simple":
				dm = nim.diseqcMode.value
				ports = {"single": "A", "toneburst_a_b": "AB", "diseqc_a_b": "AB", "diseqc_a_b_c_d": "ABCD"}
				for port in ports.get(dm, ""):
					primary = getattr(nim, "diseqc" + port)
					if primary.orbital_position != 3601:
						list.append(self.satList[primary.index-1])
						neighbor = getattr(primary, "hdsNeighbor", None)
						if neighbor is not None and neighbor.value != "3601":
							list.append(self.satList[primary.choices.index(neighbor.value)-1])
				if dm == "positioner":
					for x in self.satList:
						list.append(x)
			elif configMode == "advanced":
				for x in range(3601, 3605):
					if int(nim.advanced.sat[x].lnb.value) != 0:
						for x in self.satList:
							list.append(x)
				if not list:
					for x in self.satList:
						if int(nim.advanced.sat[x[0]].lnb.value) != 0:
							list.append(x)
		return list

	def getRotorSatListForNim(self, slotid):
		list = []
		if self.nim_slots[slotid].isCompatible("DVB-S"):
			#print "slotid:", slotid
			#print "self.satellites:", self.satList[config.Nims[slotid].diseqcA.value]
			#print "diseqcA:", config.Nims[slotid].diseqcA.value
			configMode = config.Nims[slotid].configMode.value
			if configMode == "simple":
				if config.Nims[slotid].diseqcMode.value == "positioner":
					for x in self.satList:
						list.append(x)
			elif configMode == "advanced":
				nim = config.Nims[slotid]
				for x in range(3601, 3605):
					if int(nim.advanced.sat[x].lnb.value) != 0:
						for x in self.satList:
							list.append(x)
				if not list:
					for x in self.satList:
						lnbnum = int(nim.advanced.sat[x[0]].lnb.value)
						if lnbnum != 0:
							lnb = nim.advanced.lnb[lnbnum]
							if lnb.diseqcMode.value == "1_2":
								list.append(x)
		return list

def InitSecParams():
	config.sec = ConfigSubsection()

	x = ConfigInteger(default=25, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_AFTER_CONT_TONE_DISABLE_BEFORE_DISEQC, configElement.value))
	config.sec.delay_after_continuous_tone_disable_before_diseqc = x

	x = ConfigInteger(default=10, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_AFTER_FINAL_CONT_TONE_CHANGE, configElement.value))
	config.sec.delay_after_final_continuous_tone_change = x

	x = ConfigInteger(default=10, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_AFTER_FINAL_VOLTAGE_CHANGE, configElement.value))
	config.sec.delay_after_final_voltage_change = x

	x = ConfigInteger(default=120, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_BETWEEN_DISEQC_REPEATS, configElement.value))
	config.sec.delay_between_diseqc_repeats = x

	x = ConfigInteger(default=50, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_AFTER_LAST_DISEQC_CMD, configElement.value))
	config.sec.delay_after_last_diseqc_command = x

	x = ConfigInteger(default=50, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_AFTER_TONEBURST, configElement.value))
	config.sec.delay_after_toneburst = x

	x = ConfigInteger(default=20, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_SWITCH_CMDS, configElement.value))
	config.sec.delay_after_change_voltage_before_switch_command = x

	x = ConfigInteger(default=200, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_AFTER_ENABLE_VOLTAGE_BEFORE_SWITCH_CMDS, configElement.value))
	config.sec.delay_after_enable_voltage_before_switch_command = x

	x = ConfigInteger(default=700, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_BETWEEN_SWITCH_AND_MOTOR_CMD, configElement.value))
	config.sec.delay_between_switch_and_motor_command = x

	x = ConfigInteger(default=500, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_MEASURE_IDLE_INPUTPOWER, configElement.value))
	config.sec.delay_after_voltage_change_before_measure_idle_inputpower = x

	x = ConfigInteger(default=900, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_AFTER_ENABLE_VOLTAGE_BEFORE_MOTOR_CMD, configElement.value))
	config.sec.delay_after_enable_voltage_before_motor_command = x

	x = ConfigInteger(default=500, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_AFTER_MOTOR_STOP_CMD, configElement.value))
	config.sec.delay_after_motor_stop_command = x

	x = ConfigInteger(default=500, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_MOTOR_CMD, configElement.value))
	config.sec.delay_after_voltage_change_before_motor_command = x

	x = ConfigInteger(default=70, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_BEFORE_SEQUENCE_REPEAT, configElement.value))
	config.sec.delay_before_sequence_repeat = x

	x = ConfigInteger(default=360, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.MOTOR_RUNNING_TIMEOUT, configElement.value))
	config.sec.motor_running_timeout = x

	x = ConfigInteger(default=1, limits = (0, 5))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.MOTOR_COMMAND_RETRIES, configElement.value))
	config.sec.motor_command_retries = x

	x = ConfigInteger(default=50, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_AFTER_DISEQC_RESET_CMD, configElement.value))
	config.sec.delay_after_diseqc_reset_cmd = x

	x = ConfigInteger(default=150, limits = (0, 9999))
	x.addNotifier(lambda configElement: secClass.setParam(secClass.DELAY_AFTER_DISEQC_PERIPHERIAL_POWERON_CMD, configElement.value))
	config.sec.delay_after_diseqc_peripherial_poweron_cmd = x

# TODO add support for satpos depending nims to advanced nim configuration
# so a second/third/fourth cable from a motorized lnb can used behind a
# diseqc 1.0 / diseqc 1.1 / toneburst switch
# the C(++) part should can handle this
# the configElement should be only visible when diseqc 1.2 is disabled

# Combined DVB-T2/C tuner: default choice, from the channel list (once per startup).
_FEL_COMBINAT = []


def felCombinatImplicit(cale = "/etc/enigma2/lamedb"):
	"""'terrestrial' or 'cable' for the combined tuner when the user has not chosen: what the channel list
	has (terrestrial and cable transponder rows from lamedb); on a tie or without any, terrestrial (antenna, as
	the tuner comes from the factory). Read once at startup."""
	if _FEL_COMBINAT:
		return _FEL_COMBINAT[0]
	ter = cab = 0
	try:
		with open(cale, "rb") as f:
			for rand in f:
				if rand.startswith(b"\tt "):
					ter += 1
				elif rand.startswith(b"\tc "):
					cab += 1
	except (IOError, OSError):
		pass
	fel = "cablu" if cab > ter else "terestru"
	_FEL_COMBINAT.append(fel)
	return fel


# Legacy simple setups omitted these values when saving defaults.
SATELITI_IMPLICITI = (192, 130)


def satelitiDupaTara(tara, operatori=None):
	"""(A, B): orbital positions (in tenths of a degree, west as 3600 - x) for DiSEqC A and B of the given country."""
	if operatori is None:
		try:
			from Components import HdsOperatoriSatelit
			operatori = HdsOperatoriSatelit.incarca().get("operatori") or []
		except Exception as e:
			print("[NimManager] operatorii de satelit: %s" % e)
			operatori = []
	numar = {}
	ordine = []
	for op in operatori:
		try:
			poz = int(op.get("pozitie"))
		except (AttributeError, TypeError, ValueError):
			continue
		if tara and tara in (op.get("tari") or []):
			if poz not in numar:
				ordine.append(poz)
				numar[poz] = 0
			numar[poz] += 1
	if not ordine:
		return SATELITI_IMPLICITI
	a = sorted(ordine, key=lambda p: (-numar[p], ordine.index(p)))[0]
	return (a, 130 if a == 192 else 192)


def limbaReceptorului():
	"""Menu language ("ro_RO"): the setting, otherwise the one written in settings (the setting is made via NimManager), otherwise the
	active language."""
	try:
		return config.osd.language.value
	except Exception:
		pass
	try:
		limba = (config.content.stored_values.get("osd") or {}).get("language")
		if limba:
			return limba
	except Exception:
		pass
	try:
		from Components.Language import language
		return language.getLanguage()
	except Exception:
		return None


def taraReceptorului(limba=None):
	"""Country code (two letters) from menu language; "RO" when it cannot be found."""
	try:
		from Components import HdsOperatoriSatelit
		return HdsOperatoriSatelit.tara_din_limba(limba or limbaReceptorului()) or HdsOperatoriSatelit.TARA_IMPLICITA
	except Exception as e:
		print("[NimManager] tara receptorului: %s" % e)
		return "RO"


def satelitiReceptorului(satlist, limba=None):
	"""(A, B) by receiver country, only with satellites from the receiver's list (otherwise old defaults)."""
	pozitii = set(x[0] for x in satlist)
	a, b = satelitiDupaTara(taraReceptorului(limba))
	if a not in pozitii or b not in pozitii:
		return SATELITI_IMPLICITI
	return (a, b)


# HDSatelit (0.7.5, 15.11.2026, TNB): Tuner-saved satellites missing from satellites.xml. DiSEqC A..D selections (and advanced
# mode inputs) are handled via nimmgr.satList; a saved position missing at boot was silently replaced by the default (ConfigSelection.setValue),
# causing it to disappear from settings upon the first save. kegnkiwi (GigaBlue Quad 4K Pro, SatWorld 3925 #5697): Tuner B fixed
# on 28.2E started showing only 19.2E and 13.0E. Now, the position is added to satList with a name indicating it is missing from
# the satellite list: the user's value remains and the kernel receives the satellite. 0.7.7 (SAT, 16.11.2026,
# forum 1588 lme): The position is no longer preserved (a user-deleted satellite would return in selections); instead, its
# port becomes "nothing connected" / unused LNB, with an on-screen message (hdsSatelitiSalvatiLipsa); the default is not applied.
def _hdsPozitie(valoare):
	try:
		pozitie = int(str(valoare).strip())
	except (TypeError, ValueError):
		return None
	return pozitie if 0 <= pozitie < 3600 else None


def _hdsNumeSatelit(pozitie):
	if pozitie > 1800:
		return "%d.%dW" % ((3600 - pozitie) // 10, (3600 - pozitie) % 10)
	return "%d.%dE" % (pozitie // 10, pozitie % 10)


def _hdsReferinte(salvate, mod_implicit="nothing"):
	"""[(key, position)] actually used by the tuner (Components/HdsSatelitiImagine.referinte_tuner: only the
	active keys of its mode)."""
	try:
		from Components.HdsSatelitiImagine import referinte_tuner
	except ImportError:  # on PC, in tests
		from HdsSatelitiImagine import referinte_tuner
	return referinte_tuner(salvate, mod_implicit)


def hdsPozitiiSalvate(salvate, mod_implicit="simple"):
	"""Positions from a tuner's stored values (stored_values in config.Nims[N]): DiSEqC ports of the chosen simple mode
	and satellites with the chosen LNB in advanced mode (0.7.7, SAT: only active keys; diseqcA/diseqcB forced at first
	boot remain in settings even after switching to advanced mode, and in lme they would bring back 28.2E and
	19.2E). Bad values and "nothing connected" (3601) are ignored."""
	return set(p for _cheie, p in _hdsReferinte(salvate, mod_implicit))


def hdsSatelitiSalvatiLipsa(nimmgr):
	"""0.7.7 (SAT, 16.11.2026; replaces TNB preservation from 0.7.5): A position used by a satellite tuner (DiSEqC port of
	the chosen type, LNB from advanced mode) that is no longer in satellites.xml is removed from the tuner before InitNimManager
	selections: the port becomes "nothing connected" (3601), the satellite LNB unused; the rest of the tuner remains. The
	satellite no longer enters satList (a user-deleted satellite does not return), and the default is no longer silently
	applied (kegnkiwi, TNB). 0.8.0 (KGW9): A used position missing from the list and not deleted by the user reaches here
	only when the image list also lacks it: previously, in readTransponders, HdsSatelitiImagine.uneste_la_pornire would
	restore it (an installed channel list no longer removes tuner satellites). With an empty satList
	(satellites.xml missing or corrupted), nothing is touched. Removed items are reported on screen after boot
	(_hdsSpuneScoase). Returns [(slot, key, position)] removed."""
	nimmgr.hdsPozitiiPastrate = []
	try:
		nims = config.Nims
	except Exception:
		return []
	if not nimmgr.satList:
		return []
	cunoscute = set(x[0] for x in nimmgr.satList)
	primul = None
	for slot in nimmgr.nim_slots:
		if slot.isCompatible("DVB-S"):
			primul = slot.slot
			break
	scoase = []
	for slot in nimmgr.nim_slots:
		try:
			if not slot.isCompatible("DVB-S"):
				continue
			salvate = nims[slot.slot].content.stored_values
			references = _hdsReferinte(salvate, "simple" if slot.slot == primul else "nothing")
			for cheie, pozitie in references:
				if pozitie in cunoscute:
					continue
				if cheie.startswith("diseqc"):
					salvate[cheie] = "3601"
					if cheie in ("diseqcA", "diseqcB", "diseqcC", "diseqcD"):
						other = dict(references).get("diseqcNeighbor" + cheie[-1])
						if other in cunoscute:
							salvate[cheie] = str(other)
							salvate.pop("diseqcNeighbor" + cheie[-1], None)
				else:
					salvate["advanced"]["sat"][cheie.split(".", 2)[2]].pop("lnb", None)
				scoase.append((slot.slot, cheie, pozitie))
				print("[NimManager] tunerul %d: %s = %d nu mai e in satellites.xml: scos (nimic conectat / LNB nefolosit)" %
					(slot.slot, cheie, pozitie))
		except Exception as e:
			print("[NimManager] satelitii salvati ai tunerului %s: %s" % (getattr(slot, "slot", "?"), e))
	if scoase:
		_hdsSpuneScoase(nimmgr, scoase)
	return scoase


def _hdsSpuneScoase(nimmgr, scoase):
	"""Short on-screen message after boot (Notifications queue, from enigma2 loop: screens are not ready when NimManager is
	created)."""
	nimmgr.hdsScoaseLaPornire = list(scoase)

	def spune():
		try:
			from Components.HdsSatelitiImagine import text_scoase
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			text = _("Sateliți care nu mai sunt în lista sateliților, scoși de la tunere: %s.") % text_scoase(scoase)
			Notifications.AddPopup(text, MessageBox.TYPE_INFO, 15, "HdsSatelitiScosi")
		except Exception as e:
			print("[NimManager] mesajul satelitilor scosi: %s" % e)
	try:
		from enigma import eTimer
		nimmgr.hdsCeasScoase = eTimer()
		nimmgr.hdsCeasScoase.callback.append(spune)
		nimmgr.hdsCeasScoase.start(8000, True)
	except Exception as e:
		print("[NimManager] mesajul satelitilor scosi: %s" % e)


def _hdsPunePozitii(nimmgr, pozitii):
	"""Given positions not in satList are added to satList (ordered) and nimmgr.satellites (getSatDescription)."""
	cunoscute = set(x[0] for x in nimmgr.satList)
	puse = [p for p in sorted(pozitii) if p not in cunoscute]
	descrieri = getattr(nimmgr, "satellites", None)
	for pozitie in puse:
		nume = _("%s (lipsește din lista sateliților)") % _hdsNumeSatelit(pozitie)
		nimmgr.satList.append((pozitie, nume, 0))
		if isinstance(descrieri, dict):
			descrieri.setdefault(pozitie, nume)
		print("[NimManager] satelitul %d e salvat la un tuner, dar lipseste din satellites.xml: pastrat" % pozitie)
	if puse:
		nimmgr.satList.sort(key=nimmgr.sortFunc)
	return puse


def hdsPunePozitiilePastrate(nimmgr):
	"""After a re-reading of satellites.xml on the spot (aplicatii_web, /web/servicelistreload?mode=3,
	via hdsCompleteazaSatelitiAvansati): positions kept at startup are put back. Tuner choices (made at startup) and
	getSatListForNim (by index in satList) remain matched."""
	return _hdsPunePozitii(nimmgr, getattr(nimmgr, "hdsPozitiiPastrate", None) or ())


def _taraSchimbata(slot, implicite):
	"""Compatibility with older wizard callbacks. Language never selects a physical input."""
	return None


def InitNimManager(nimmgr):
	hw = HardwareInfo()
	addNimConfig = False
	try:
		config.Nims
	except:
		addNimConfig = True

	if addNimConfig:
		InitSecParams()
		config.Nims = ConfigSubList()
		for x in range(len(nimmgr.nim_slots)):
			config.Nims.append(ConfigSubsection())

	lnb_choices = {
		"universal_lnb": _("Universal LNB"),
		"unicable": _("Unicable"),
		"c_band": _("C-Band"),
		"c_band_5750": _("Banda C (5750)"),
		"c_band_5150_5750": _("Banda C 5150/5750 (L/H=5150, R/V=5750)"),
		"c_band_bandstacked": _("Banda C bandstacked (V=5150, H=5750)"),
		"user_defined": _("User defined")}

	lnb_choices_default = "universal_lnb"

	unicablelnbproducts, unicablematrixproducts = readUnicableProducts(
		eEnv.resolve("${datadir}/enigma2/unicable.xml"))

	UnicableLnbManufacturers = [*unicablelnbproducts.keys()]
	UnicableLnbManufacturers.sort()
	UnicableMatrixManufacturers = [*unicablematrixproducts.keys()]
	UnicableMatrixManufacturers.sort()

	unicable_choices = {
		"unicable_lnb": _("Unicable LNB"),
		"unicable_matrix": _("Unicable Martix"),
		"unicable_user": "Unicable "+_("User defined")}
	unicable_choices_default = "unicable_lnb"

	prio_list = [ ("-1", _("Auto")) ]
	prio_list += [(str(prio), str(prio)) for prio in [*range(65)]+[*range(14000,14065)]+[*range(19000,19065)]]

	# Share labels across LNBs, keeping raw bytes distinct from automatic ports.
	advanced_lnb_csw_choices = {}

	def committedChoices(mode):
		motor = mode == "1_2"
		if motor not in advanced_lnb_csw_choices:
			from Components.HdsLnb import COMANDA_PORT, PORTURI, textPortBrut
			choices = [("none", _("None"))]
			choices.extend((COMANDA_PORT[p], _("%s (port %s)") % (COMANDA_PORT[p], p)) for p in PORTURI)
			choices.extend((str(b), textPortBrut(b, motor)) for b in range(0xF0, 0x100))
			advanced_lnb_csw_choices[motor] = choices
		return advanced_lnb_csw_choices[motor]

	advanced_lnb_ucsw_choices = [("0", _("None"))] + [(str(y), "Input " + str(y)) for y in range(1, 17)]

	diseqc_mode_choices = [
		("single", _("Single")), ("toneburst_a_b", _("Toneburst A/B")),
		("diseqc_a_b", _("DiSEqC A/B")), ("diseqc_a_b_c_d", _("DiSEqC A/B/C/D")),
		("positioner", _("Positioner"))]

	positioner_mode_choices = [("usals", _("USALS")), ("manual", _("manual"))]

	# HDSatelit: A satellite used by a tuner and missing from satellites.xml is removed from the tuner (hdsSatelitiSalvatiLipsa, 0.7.7).
	hdsSatelitiSalvatiLipsa(nimmgr)
	diseqc_satlist_choices = [(3601, _('nothing connected'), 1)] + nimmgr.satList
	
	longitude_orientation_choices = [("east", _("East")), ("west", _("West"))]
	latitude_orientation_choices = [("north", _("North")), ("south", _("South"))]
	turning_speed_choices = [("fast", _("Fast")), ("slow", _("Slow")), ("fast epoch", _("Fast epoch"))]
	
	advanced_satlist_choices = nimmgr.satList + [
		(3601, _('All Satellites')+' 1', 1), (3602, _('All Satellites')+' 2', 1),
		(3603, _('All Satellites')+' 3', 1), (3604, _('All Satellites')+' 4', 1)]
	# HDSatelit: Text is translated (advanced mode, LNB row of a satellite without a selected LNB).
	advanced_lnb_choices = [("0", _("not available"))] + [(str(y), "LNB " + str(y)) for y in range(1, 33)]
	advanced_voltage_choices = [("polarization", _("Polarization")), ("13V", _("13 V")), ("18V", _("18 V"))]
	advanced_tonemode_choices = [("band", _("Band")), ("on", _("On")), ("off", _("Off"))]
	advanced_lnb_toneburst_choices = [("none", _("None")), ("A", _("A")), ("B", _("B"))]
	advanced_lnb_allsat_diseqcmode_choices = [("1_2", _("1.2"))]
	advanced_lnb_diseqcmode_choices = [("none", _("None")), ("1_0", _("1.0")), ("1_1", _("1.1")), ("1_2", _("1.2"))]
	advanced_lnb_commandOrder1_0_choices = [("ct", "committed, toneburst"), ("tc", "toneburst, committed")]
	advanced_lnb_commandOrder_choices = [
		("ct", "committed, toneburst"), ("tc", "toneburst, committed"),
		("cut", "committed, uncommitted, toneburst"), ("tcu", "toneburst, committed, uncommitted"),
		("uct", "uncommitted, committed, toneburst"), ("tuc", "toneburst, uncommitted, commmitted")]
	advanced_lnb_diseqc_repeat_choices = [("none", _("None")), ("one", _("One")), ("two", _("Two")), ("three", _("Three"))]
	advanced_lnb_fast_turning_btime = mktime(datetime(1970, 1, 1, 7, 0).timetuple());
	advanced_lnb_fast_turning_etime = mktime(datetime(1970, 1, 1, 19, 0).timetuple());

	def configLOFChanged(configElement):
		if configElement.value == "unicable":
			x = configElement.slot_id
			lnb = configElement.lnb_id
			nim = config.Nims[x]
			lnbs = nim.advanced.lnb
			section = lnbs[lnb]
			if isinstance(section.unicable, ConfigNothing):
				if lnb == 1:
					section.unicable = ConfigSelection(unicable_choices, unicable_choices_default)
				elif lnb == 2:
					section.unicable = ConfigSelection(choices = {"unicable_matrix": _("Unicable Martix"),"unicable_user": "Unicable "+_("User defined")}, default = "unicable_matrix")
				else:
					section.unicable = ConfigSelection(choices = {"unicable_user": _("User defined")}, default = "unicable_user")

				if lnb < 3:
					print("MATRIX")
					section.unicableMatrix = ConfigSubDict()
					section.unicableMatrixManufacturer = ConfigSelection(UnicableMatrixManufacturers, UnicableMatrixManufacturers[0])
					fillUnicableConf(section.unicableMatrix, unicablematrixproducts, True)

				if lnb < 2:
					print("LNB")
					section.unicableLnb = ConfigSubDict()
					section.unicableLnbManufacturer = ConfigSelection(UnicableLnbManufacturers, UnicableLnbManufacturers[0])
					fillUnicableConf(section.unicableLnb, unicablelnbproducts, False)

				initUnicableUser(section)

				nim.advanced.unicableconnected = ConfigYesNo(default=False)
				nim.advanced.unicableconnectedTo = ConfigSelection([(str(id), nimmgr.getNimDescription(id)) for id in nimmgr.getNimListOfType("DVB-S") if id != x])
	
	def configDiSEqCModeChanged(configElement):
		section = configElement.section
		if "commitedDiseqcCommand" in section.content.items:
			section.commitedDiseqcCommand.setChoices(committedChoices(configElement.value))
		if configElement.value == "1_2" and isinstance(section.longitude, ConfigNothing):
			# Antenna location: default is neutral, values are written only by Components/HdsLocul.py (unique location).
			section.longitude = ConfigFloat(default = [0,0], limits = [(0,359),(0,999)])
			section.longitudeOrientation = ConfigSelection(longitude_orientation_choices, "east")
			section.latitude = ConfigFloat(default = [0,0], limits = [(0,359),(0,999)])
			section.latitudeOrientation = ConfigSelection(latitude_orientation_choices, "north")
			section.powerMeasurement = ConfigYesNo(default=True)
			section.powerThreshold = ConfigInteger(default=hw.get_device_name() == "dm7025" and 50 or 15, limits=(0, 100))
			section.turningSpeed = ConfigSelection(turning_speed_choices, "fast")
			section.fastTurningBegin = ConfigDateTime(default=advanced_lnb_fast_turning_btime, formatstring = _("%H:%M"), increment = 600)
			section.fastTurningEnd = ConfigDateTime(default=advanced_lnb_fast_turning_etime, formatstring = _("%H:%M"), increment = 600)
			# An LNB now switched to DiSEqC 1.2 takes the established location if it lacks its own keys in settings.
			from Components import HdsLocul
			HdsLocul.umpleGrup(section)

	def configLNBChanged(configElement):
		x = configElement.slot_id
		nim = config.Nims[x]
		if isinstance(configElement.value, tuple):
			lnb = int(configElement.value[0])
		else:
			lnb = int(configElement.value)
		lnbs = nim.advanced.lnb
		if lnb and lnb not in lnbs:
			section = lnbs[lnb] = ConfigSubsection()
			# New linked-FBC LNBs start with SCR. Stored configurations retain every value.
			fresh_fbc = (nimmgr.nim_slots[x].isFBCLink() and not section.content.stored_values
				and configElement.saved_value != str(lnb))
			section.lofl = ConfigInteger(default=9750, limits = (0, 99999))
			section.lofh = ConfigInteger(default=10600, limits = (0, 99999))
			section.threshold = ConfigInteger(default=11700, limits = (0, 99999))
#			section.output_12v = ConfigSelection(choices = [("0V", _("0 V")), ("12V", _("12 V"))], default="0V")
			section.increased_voltage = ConfigYesNo(False)
			section.toneburst = ConfigSelection(advanced_lnb_toneburst_choices, "none")
			section.longitude = ConfigNothing()
			if lnb > 32 and not nimmgr.nim_slots[x].isFBCLink():
				tmp = ConfigSelection(advanced_lnb_allsat_diseqcmode_choices, "1_2")
				tmp.section = section
				configDiSEqCModeChanged(tmp)
			else:
				tmp = ConfigSelection(advanced_lnb_diseqcmode_choices, "1_2" if lnb > 32 and not fresh_fbc else "none")
				tmp.section = section
				tmp.addNotifier(configDiSEqCModeChanged)
			tmp.save_forced = fresh_fbc and lnb > 32
			section.diseqcMode = tmp
			section.commitedDiseqcCommand = ConfigSelection(committedChoices(tmp.value))
			section.fastDiseqc = ConfigYesNo(False)
			section.sequenceRepeat = ConfigYesNo(False)
			section.commandOrder1_0 = ConfigSelection(advanced_lnb_commandOrder1_0_choices, "ct")
			section.commandOrder = ConfigSelection(advanced_lnb_commandOrder_choices, "ct")
			section.uncommittedDiseqcCommand = ConfigSelection(advanced_lnb_ucsw_choices)
			section.diseqcRepeats = ConfigSelection(advanced_lnb_diseqc_repeat_choices, "none")
			section.prio = ConfigSelection(prio_list, "-1")
			section.unicable = ConfigNothing()
			tmp = ConfigSelection(lnb_choices, "unicable" if fresh_fbc else lnb_choices_default)
			tmp.save_forced = fresh_fbc
			tmp.slot_id = x
			tmp.lnb_id = lnb
			tmp.addNotifier(configLOFChanged, initial_call = False)
			section.lof = tmp
			if fresh_fbc:
				configLOFChanged(tmp)

	def hdsSatAvansat(slot_id):
		"""Entry of a satellite into the advanced tuner settings `slot_id` (same when creating advanced settings and for
		satellites added after boot, hdsCompleteazaSatelitiAvansati)."""
		tmp = ConfigSubsection()
		tmp.voltage = ConfigSelection(advanced_voltage_choices, "polarization")
		tmp.tonemode = ConfigSelection(advanced_tonemode_choices, "band")
		tmp.usals = ConfigYesNo(True)
		tmp.rotorposition = ConfigInteger(default=1, limits=(1, 255))
		lnb = ConfigSelection(advanced_lnb_choices, "0")
		lnb.slot_id = slot_id
		lnb.addNotifier(configLNBChanged, initial_call = False)
		tmp.lnb = lnb
		return tmp

	def hdsCompleteazaSatelitiAvansati():
		"""After reloading satellites.xml with new positions (channel list sent from PC and /web/servicelistreload?mode=3,
		HdsWebControl/aplicatii_web.py), each tuner with advanced settings receives the new position entry so that Tuner
		Settings (GREEN) and SecConfigure.updateAdvanced no longer crash with KeyError (support 866218, Ustym 4K PRO, 14.11.2026:
		2310 = 129.0W from PC-imported satellites.xml). Values written in settings for these are taken as at boot.
		Returns the number of added entries."""
		# TNB: Satellites preserved at boot (saved to tuners, missing from satellites.xml) are restored after reread.
		hdsPunePozitiilePastrate(nimmgr)
		adaugate = 0
		for slot_id in range(len(nimmgr.nim_slots)):
			try:
				avansat = config.Nims[slot_id].advanced
			except Exception:
				continue
			if isinstance(avansat, ConfigNothing) or not hasattr(avansat, "sat"):
				continue
			for x in nimmgr.satList:
				if x[0] not in avansat.sat:
					avansat.sat[x[0]] = hdsSatAvansat(slot_id)
					adaugate += 1
		if adaugate:
			print("[NimManager] %d intrari noi in setarile avansate ale tunerelor (sateliti noi in satellites.xml)" % adaugate)
		return adaugate

	nimmgr.hdsCompleteazaSatelitiAvansati = hdsCompleteazaSatelitiAvansati

	def configModeChanged(configMode):
		slot_id = configMode.slot_id
		nim = config.Nims[slot_id]
		if configMode.value == "advanced" and isinstance(nim.advanced, ConfigNothing):
			# advanced config:
			nim.advanced = ConfigSubsection()
			nim.advanced.sat = ConfigSubDict()
			nim.advanced.sats = getConfigSatlist(192, advanced_satlist_choices)
			nim.advanced.lnb = ConfigSubDict()
			nim.advanced.lnb[0] = ConfigNothing()
			for x in nimmgr.satList:
				nim.advanced.sat[x[0]] = hdsSatAvansat(slot_id)
			for x in range(3601, 3605):
				tmp = ConfigSubsection()
				tmp.voltage = ConfigSelection(advanced_voltage_choices, "polarization")
				tmp.tonemode = ConfigSelection(advanced_tonemode_choices, "band")
				tmp.usals = ConfigYesNo(default=True)
				tmp.rotorposition = ConfigInteger(default=1, limits=(1, 255))
				lnbnum = 33+x-3601
				lnb = ConfigSelection([("0", _("not available")), (str(lnbnum), "LNB %d"%(lnbnum))], "0")
				lnb.slot_id = slot_id
				lnb.addNotifier(configLNBChanged, initial_call = False)
				tmp.lnb = lnb
				nim.advanced.sat[x] = tmp

	def toneAmplitudeChanged(configElement):
		fe_id = configElement.fe_id
		slot_id = configElement.slot_id
		if nimmgr.nim_slots[slot_id].description == 'Alps BSBE2':
			open("/proc/stb/frontend/%d/tone_amplitude" %(fe_id), "w").write(configElement.value)

	def tunerTypeChanged(nimmgr, configElement):
		if getattr(configElement, "hds_usb_split", False):
			return  # The virtual slot's mode file does not select a physical USB input.
		fe_id = configElement.fe_id

		mode_file = "/proc/stb/frontend/%d/mode" % (fe_id)
		try:
			with open(mode_file, "r") as fisier:
				cur_type = int(fisier.read())
		except FileNotFoundError:
			print("tunerTypeChanged: no %s available, handled dynamically" % mode_file)
			return

		if cur_type != int(configElement.value):
			print("tunerTypeChanged feid %d from %d to mode %d" % (fe_id, cur_type, int(configElement.value)))

			try:
				oldvalue = open("/sys/module/dvb_core/parameters/dvb_shutdown_timeout", "r").readline()
				open("/sys/module/dvb_core/parameters/dvb_shutdown_timeout", "w").write("0")
			except:
				print("[info] no /sys/module/dvb_core/parameters/dvb_shutdown_timeout available")

			try:
				channel = eDVBResourceManager.getInstance().allocateRawChannel(fe_id)
				frontend = channel.getFrontend() if channel is not None else None
				if frontend is None:
					raise RuntimeError(_("Tunerul este ocupat. Încearcă după oprirea înregistrării sau a redării."))
				frontend.closeFrontend()
				try:
					with open(mode_file, "w") as f:
						f.write(configElement.value)
					frontend.reopenFrontend()
				except Exception:
					try:
						with open(mode_file, "w") as f:
							f.write(str(cur_type))
					finally:
						frontend.reopenFrontend()
					raise
			finally:
				if "oldvalue" in locals():
					try:
						with open("/sys/module/dvb_core/parameters/dvb_shutdown_timeout", "w") as f:
							f.write(oldvalue)
					except OSError:
						print("[info] optional DVB shutdown timeout could not be restored")
			nimmgr.enumerateNIMs()
		else:
			print("tuner type is already already %d" %cur_type)

	empty_slots = 0
	for slot in nimmgr.nim_slots:
		x = slot.slot
		nim = config.Nims[x]
		addMultiType = False
		try:
			nim.multiType
		except:
			addMultiType = True
		if slot.isMultiType() and addMultiType:
			typeList = []
			for id in [*slot.getMultiTypeList().keys()]:
				type = slot.getMultiTypeList()[id]
				typeList.append((id, type))
			# HDSatelit: Tuners with multiple systems without /proc/stb/frontend/N/mode (Dreambox DM920/DM900/DM7080 with Si2169C/D:
			# DVB-C and DVB-T2 on the same frontend, chosen by the kernel based on the channel) do not have a mode to write; "Type:" in
			# nim_sockets is only the last used system (at boot DVB-C on DM920, AS78). Selection in Tuner Settings provides the tuner
			# type, and the default is the type currently reported by the driver, so a tuner untouched by the user remains exactly
			# as it was. An already written selection remains written (save_forced): the default moves with the driver, and a value
			# equal to it would be deleted from settings upon the first save. Boards with the mode file remain unchanged.
			from os import path
			split = getattr(slot, "hds_usb_split", False)
			dinamic = split or not path.exists("/proc/stb/frontend/%d/mode" % (x - empty_slots))
			implicit = "0"
			if dinamic:
				implicit = next((id for id, tip in typeList if tip == slot.type), None)
				dinamic = implicit is not None
				implicit = implicit or "0"
				# DMV6: "Type:" is the last used system, so it can move itself (DM900, AS106: tuner A with satellite set
				# in Settings started once as DVB-T and lost its satellite). A tuner untouched by the user, with a saved
				# satellite configuration, remains on the satellite; without it, it follows the driver as before.
				if (dinamic and "multiType" not in nim.content.stored_values
						and nim.content.stored_values.get("configMode") in HDS_MODURI_SATELIT):
					implicit = next((id for id, tip in typeList if tip in ("DVB-S2", "DVB-S")), implicit)
			nim.multiType = ConfigSelection(typeList, implicit)
			nim.multiType.hds_usb_split = split
			nim.multiType.hds_dinamic = dinamic
			if dinamic and "multiType" in nim.content.stored_values:
				nim.multiType.save_forced = True

			nim.multiType.fe_id = x - empty_slots
			nim.multiType.addNotifier(boundFunction(tunerTypeChanged, nimmgr))

	# HDSatelit: Tuner types based on user selection (and after change, via hdsAplicaTipTuner, which rebuilds
	# the configuration), on the current tuner list, before the settings of each type below.
	for slot in nimmgr.nim_slots:
		try:
			element = config.Nims[slot.slot].multiType
		except (AttributeError, KeyError, IndexError):
			continue
		if getattr(element, "hds_dinamic", False) and element.value in slot.getMultiTypeList():
			slot.type = slot.getMultiTypeList()[element.value]

	# Enable the first satellite tuner without assuming which satellites it receives.
	primul_satelit = None
	for slot in nimmgr.nim_slots:
		if slot.isCompatible("DVB-S"):
			primul_satelit = slot.slot
			break

	empty_slots = 0
	for slot in nimmgr.nim_slots:
		x = slot.slot
		nim = config.Nims[x]

		if slot.isCompatible("DVB-S"):
			nim.toneAmplitude = ConfigSelection([("11", "340mV"), ("10", "360mV"), ("9", "600mV"), ("8", "700mV"), ("7", "800mV"), ("6", "900mV"), ("5", "1100mV")], "7")
			nim.toneAmplitude.fe_id = x - empty_slots
			nim.toneAmplitude.slot_id = x
			nim.toneAmplitude.addNotifier(toneAmplitudeChanged)
			nim.diseqc13V = ConfigYesNo(False)
			nim.diseqcMode = ConfigSelection(diseqc_mode_choices, "diseqc_a_b")
			nim.connectedTo = ConfigSelection([(str(id), nimmgr.getNimDescription(id)) for id in nimmgr.getNimListOfType("DVB-S") if id != x],
				hdsLegaturaImplicita(nimmgr, slot))
			nim.simpleSingleSendDiSEqC = ConfigYesNo(False)
			nim.simpleDiSEqCSetVoltageTone = ConfigYesNo(True)
			nim.simpleDiSEqCOnlyOnSatChange = ConfigYesNo(False)
			# Older settings elided the default pair, even when only one port changed.
			# With no saved mode, leave unspecified ports disconnected.
			saved = nim.content.stored_values
			a, b = SATELITI_IMPLICITI if "configMode" in saved else (3601, 3601)
			nim.diseqcA = getConfigSatlist(a, diseqc_satlist_choices)
			nim.diseqcB = getConfigSatlist(b, diseqc_satlist_choices)
			# Save explicit choices even when they match the defaults. This does
			# not write anything until a setup is actually saved.
			nim.diseqcMode.save_forced = nim.diseqcA.save_forced = nim.diseqcB.save_forced = True
			nim.diseqcC = ConfigSatlist(list = diseqc_satlist_choices)
			nim.diseqcD = ConfigSatlist(list = diseqc_satlist_choices)
			for port in "ABCD":
				if "diseqcNeighbor" + port in nim.content.stored_values:
					hdsNeighbor(nim, port)
			nim.positionerMode = ConfigSelection(positioner_mode_choices, "usals")
			# Antenna location: default is neutral (until 0.2.4 it was 45.300 N / 23.270 E, used silently by USALS); values are written
			# only by Components/HdsLocul.py from the unique location, and migration preserves old values where a motor was used.
			nim.longitude = ConfigFloat(default=[0,0], limits=[(0,359),(0,999)])
			nim.longitudeOrientation = ConfigSelection(longitude_orientation_choices, "east")
			nim.latitude = ConfigFloat(default=[0,0], limits=[(0,359),(0,999)])
			nim.latitudeOrientation = ConfigSelection(latitude_orientation_choices, "north")
			nim.powerMeasurement = ConfigYesNo(True)
			nim.powerThreshold = ConfigInteger(default=hw.get_device_name() == "dm8000" and 15 or 50, limits=(0, 100))
			nim.turningSpeed = ConfigSelection(turning_speed_choices, "fast")
			btime = datetime(1970, 1, 1, 7, 0);
			nim.fastTurningBegin = ConfigDateTime(default = mktime(btime.timetuple()), formatstring = _("%H:%M"), increment = 900)
			etime = datetime(1970, 1, 1, 19, 0);
			nim.fastTurningEnd = ConfigDateTime(default = mktime(etime.timetuple()), formatstring = _("%H:%M"), increment = 900)
			config_mode_choices = [ ("nothing", _("nothing connected")),
				("simple", _("simple")), ("advanced", _("advanced"))]
			if len(nimmgr.getNimListOfType(slot.type, exception = x)) > 0:
				config_mode_choices.append(("equal", _("equal to")))
				config_mode_choices.append(("satposdepends", _("second cable of motorized LNB")))
			if len(nimmgr.canConnectTo(x)) > 0:
				config_mode_choices.append(("loopthrough", _("loopthrough to")))
			nim.advanced = ConfigNothing()
			choices = list(config_mode_choices)
			if slot.isFBCLink():
				choices.append(('automatic', _('Automat, între intrările fixe FBC')))
			tmp = ConfigSelection(choices, "simple" if x == primul_satelit else "nothing")
			# On the first tuner, the mode is always written to settings, even when it is the default: settings remain as
			# before (config.Nims.0.configMode=simple), and a copy or an older version with the "nothing" default reads it
			# the same way.
			tmp.save_forced = x == primul_satelit
			tmp.slot_id = x
			tmp.addNotifier(configModeChanged, initial_call = False)
			nim.configMode = tmp
			# Tuner B starts automatically if it has a signal (Components/HdsTunerB.py): status of the automatic probe
			# ("" untested, "half" caught once, "on", "failed"), transponder of the first probe, and the flag that the
			# user saved something for the tuner (then the probe no longer touches it).
			nim.hdsAuto = ConfigText(default = "", fixed_size = False)
			nim.hdsTpProba = ConfigText(default = "", fixed_size = False)
			nim.hdsAlesDeOm = ConfigYesNo(False)
		elif slot.isCompatible("DVB-C") or slot.isCompatible("DVB-T"):
			nim.configMode = ConfigSelection(
				choices = {
					"enabled": _("enabled"),
					"nothing": _("nothing connected"),
					},
				default = "enabled")
			if slot.isCompatible("DVB-C"):
				# HDSatelit: Not "list": the name made list a variable of InitNimManager, and fillUnicableConf
				# (list(...) above) caused NameError at boot with Unicable on an LNB, preventing enigma2 from starting.
				furnizori_cablu = [ ]
				n = 0
				for x in nimmgr.cablesList:
					furnizori_cablu.append((str(n), x[0]))
					n += 1
				nim.cable = ConfigSubsection()
				possible_scan_types = [("bands", _("Frequency bands")), ("steps", _("Frequency steps"))]
				if n:
					possible_scan_types.append(("provider", _("Provider")))
					nim.cable.scan_provider = ConfigSelection(default = "0", choices = furnizori_cablu)
				nim.cable.scan_type = ConfigSelection(default = "bands", choices = possible_scan_types)
				nim.cable.scan_band_EU_VHF_I = ConfigYesNo(default = True)
				nim.cable.scan_band_EU_MID = ConfigYesNo(default = True)
				nim.cable.scan_band_EU_VHF_III = ConfigYesNo(default = True)
				nim.cable.scan_band_EU_UHF_IV = ConfigYesNo(default = True)
				nim.cable.scan_band_EU_UHF_V = ConfigYesNo(default = True)
				nim.cable.scan_band_EU_SUPER = ConfigYesNo(default = True)
				nim.cable.scan_band_EU_HYPER = ConfigYesNo(default = True)
				nim.cable.scan_band_US_LOW = ConfigYesNo(default = False)
				nim.cable.scan_band_US_MID = ConfigYesNo(default = False)
				nim.cable.scan_band_US_HIGH = ConfigYesNo(default = False)
				nim.cable.scan_band_US_SUPER = ConfigYesNo(default = False)
				nim.cable.scan_band_US_HYPER = ConfigYesNo(default = False)
				nim.cable.scan_frequency_steps = ConfigInteger(default = 1000, limits = (1000, 10000))
				nim.cable.scan_mod_qam16 = ConfigYesNo(default = False)
				nim.cable.scan_mod_qam32 = ConfigYesNo(default = False)
				nim.cable.scan_mod_qam64 = ConfigYesNo(default = True)
				nim.cable.scan_mod_qam128 = ConfigYesNo(default = False)
				nim.cable.scan_mod_qam256 = ConfigYesNo(default = True)
				nim.cable.scan_sr_6900 = ConfigYesNo(default = True)
				nim.cable.scan_sr_6875 = ConfigYesNo(default = True)
				nim.cable.scan_sr_ext1 = ConfigInteger(default = 0, limits = (0, 7230))
				nim.cable.scan_sr_ext2 = ConfigInteger(default = 0, limits = (0, 7230))
			if slot.isCompatible("DVB-T"):
				regiuni_terestru = []
				n = 0
				for x in nimmgr.terrestrialsList:
					regiuni_terestru.append((str(n), x[0]))
					n += 1
				nim.terrestrial = ConfigSelection(choices = regiuni_terestru)
				nim.terrestrial_5V = ConfigOnOff()
			if slot.isCompatible("DVB-C") and slot.isCompatible("DVB-T"):
				# Combined tuner (DVB-T2/C, single input): the user specifies what is connected to it, and the tuner screen
				# shows appropriate settings. The tuner remains good for both (scanning, tuning), so nothing else depends
				# on the choice. Default: what the channel list has (felCombinatImplicit).
				nim.hds_fel = ConfigSelection(choices = [
					("terestru", _("Antenă terestră (DVB-T/T2)")),
					("cablu", _("Cablu (DVB-C)"))],
					default = felCombinatImplicit())
				# The default can change after scanning. The saved choice remains.
				nim.hds_fel.save_forced = True
		elif slot.isCompatible("ATSC"):
			# ATS0312A: ATSC tuner (USB sticks): enabled or nothing connected, like cable and terrestrial enabled from the
			# start. nim.atsc (list from atsc.xml) is not shown in Tuner Settings (list is chosen in Scan > ATSC); it remains
			# for plugins that read config.Nims[x].atsc and getTranspondersATSC.
			nim.configMode = ConfigSelection(
				choices = {
					"enabled": _("enabled"),
					"nothing": _("nothing connected"),
					},
				default = "enabled")
			liste_atsc = [(str(n), x[0]) for n, x in enumerate(nimmgr.atscList)]
			nim.atsc = ConfigSelection(choices = liste_atsc or [("0", _("Toată banda (canalele 2-51)"))], default = "0")
		else:
			empty_slots += 1
			nim.configMode = ConfigSelection(choices = { "nothing": _("disabled") }, default="nothing");
			if slot.type is not None:
				print("pls add support for this frontend type!", slot.type)
#			assert False

	# Antenna location (USALS motor): one-time migration, location taken from the written coordinates of a tuner, copies
	# without keys; before SecConfigure, which reads it (Components/HdsLocul.py).
	try:
		from Components import HdsLocul
		HdsLocul.laPornire()
	except Exception as e:
		print("[NimManager] locul antenei: %r" % (e,))

	preferinta_noua = ("usage" not in config.content.items
		or "frontend_priority" not in config.usage.content.items)
	hdsConfigTunerPreferat(nimmgr)
	if preferinta_noua:
		hdsAplicaTunerPreferat()
		try:
			from Components.Language import language
			language.addCallback(_traduTunerPreferat)
		except ImportError as error:
			print("[NimManager] preferred tuner language callback: %s" % error)
	nimmgr.sec = SecConfigure(nimmgr)

nimmanager = NimManager()
# Same object, with the name required by third-party plugins (FastScan: from Components.NimManager import nimManager).
nimManager = nimmanager
