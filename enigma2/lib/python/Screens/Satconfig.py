# Modified by moneasoftware.com and hdsatelit.com, 2026
from enigma import eDVBDB
from .Screen import Screen
from Components.SystemInfo import SystemInfo
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.MenuList import MenuList
from Components.NimManager import nimmanager
from Components.config import getConfigListEntry, config, ConfigNothing, ConfigSelection, NoSave, updateConfigElement,\
	ConfigSatlist
from Components.Sources.List import List
from Components.Sources.StaticText import StaticText
from Components.Label import Label
from Components.HdsCursorLista import pune_randurile
from Screens.MessageBox import MessageBox
from Screens.ChoiceBox import ChoiceBox
from Screens.ServiceStopScreen import ServiceStopScreen

from time import mktime, localtime
from datetime import datetime


def hdsPorturiSimple(mod):
	return {"single": "A", "toneburst_a_b": "AB", "diseqc_a_b": "AB",
		"diseqc_a_b_c_d": "ABCD"}.get(mod, "")


def hdsDateAntenaSimpla(nim):
	"""Same simple configuration for screen and web page, without LNB conversion."""
	cfg = nim.config
	if (not nim.isCompatible("DVB-S") or nim.isFBCLink() or cfg.configMode.value != "simple"
			or not hdsPorturiSimple(cfg.diseqcMode.value)):
		return None
	from Components.NimManager import hdsNeighbor
	neighbors = {p: hdsNeighbor(cfg, p).value for p in "ABCD"}
	previous = [cfg.diseqcMode.value] + [getattr(cfg, "diseqc" + p).value for p in "ABCD"]
	if any(value != "3601" for value in neighbors.values()):
		previous.extend(neighbors.values())
	return {"mod": cfg.diseqcMode.value, "anterior": "|".join(previous),
		"etichetaVecin": _("Satelit vecin pe portul %s"), "faraVecin": _("No"),
		"alegeri": [{"valoare": v, "text": d} for v, d in cfg.diseqcMode.choices.choices if hdsPorturiSimple(v)],
		"porturi": [{"port": p, "vecin": neighbors[p], "valoare": getattr(cfg, "diseqc" + p).value,
			"alegeri": [{"valoare": v, "text": d} for v, d in getattr(cfg, "diseqc" + p).choices.choices]}
			for p in "ABCD"]}


class NimSetup(Screen, ConfigListScreen, ServiceStopScreen):
	def createSimpleSetup(self, list, mode):
		nim = self.nimConfig
		if mode == "single":
			list.append(getConfigListEntry(_("Satellite"), nim.diseqcA))
			list.append(getConfigListEntry(_("Send DiSEqC"), nim.simpleSingleSendDiSEqC))
		else:
			list.append(getConfigListEntry(_("Port A"), nim.diseqcA))

		if mode in ("toneburst_a_b", "diseqc_a_b", "diseqc_a_b_c_d"):
			list.append(getConfigListEntry(_("Port B"), nim.diseqcB))
			if mode == "diseqc_a_b_c_d":
				list.append(getConfigListEntry(_("Port C"), nim.diseqcC))
				list.append(getConfigListEntry(_("Port D"), nim.diseqcD))
			if mode != "toneburst_a_b":
				list.append(getConfigListEntry(_("Set Voltage and 22KHz"), nim.simpleDiSEqCSetVoltageTone))
				list.append(getConfigListEntry(_("Send DiSEqC only on satellite change"), nim.simpleDiSEqCOnlyOnSatChange))
		from Components.NimManager import hdsNeighbor
		for port in hdsPorturiSimple(mode):
			neighbor = hdsNeighbor(nim, port)
			if neighbor not in self.hdsInitialNeighbors:
				self.hdsInitialNeighbors.add(neighbor)
				self.hdsAntenaInitiala.append((neighbor, neighbor.value))
			if len(neighbor.choices) > 1:
				list.append(getConfigListEntry(_("Satelit vecin pe portul %s") % port, neighbor))

	def hdsRandLoc(self):
		"""„Dish location" row: the receiver's unique location (Components/HdsLocul.py), instead of the 4
		Longitude/Latitude rows for each tuner and LNB. Nothing to save here; OK opens location selection."""
		from Components import HdsLocul
		el = NoSave(ConfigSelection([("loc", HdsLocul.textLoc())], "loc"))
		el.hdsLoc = True
		return getConfigListEntry(_("Locul antenei"), el)

	def keyOk(self):
		cur = self["config"].getCurrent()
		if cur and getattr(cur[1], "hdsMotor", False):
			if self["config"].isChanged():
				self.session.open(MessageBox, _("Salvează setările tunerului înainte să deschizi rotirea antenei."), MessageBox.TYPE_INFO)
				return
			from Screens.HdsDishMotor import HdsDishMotorEcran
			self.session.open(HdsDishMotorEcran)
			return
		if cur and cur == getattr(self, "diseqcModeEntry", None):
			alegeri = self.nimConfig.diseqcMode.choices.choices
			self.session.openWithCallback(self.hdsAlegeConectarea, ChoiceBox,
				title=_("Conectarea antenei"), list=[(d, v) for v, d in alegeri],
				selection=self.nimConfig.diseqcMode.index)
			return
		if cur and getattr(cur[1], "hdsLoc", False):
			# the kernel receives the location upon saving (run) or exiting without saving (hdsLocLaNucleu), not now: otherwise it
			# would also receive unsaved changes from the screen
			from Screens.HdsLocul import deschide
			deschide(self.session, self.hdsLocAles, actualizeaza_sec=False)
			return
		self.keySave()

	def hdsAlegeConectarea(self, alegere):
		if alegere and alegere[1] in self.nimConfig.diseqcMode.choices:
			self.nimConfig.diseqcMode.value = alegere[1]
			self.createSetup()

	def hdsRandMotor(self):
		el = NoSave(ConfigSelection([("motor", _("OK"))], "motor"))
		el.hdsMotor = True
		return getConfigListEntry(_("Rotirea antenei") + " (DiSEqC 1.2)", el)

	def hdsLocAles(self, schimbat):
		if schimbat:
			self.hdsLocSchimbat = True
			self.createSetup()

	def hdsLocLaNucleu(self):
		if getattr(self, "hdsLocSchimbat", False):
			self.hdsLocSchimbat = False
			nimmanager.sec.update()

	def hdsRanduriLoc(self):
		from Components import HdsTunerAspect
		if not HdsTunerAspect.clasic():
			return [self.hdsRandLoc()]
		if getattr(self, "hdsLocDraft", None) is None:
			self.hdsLocDraft = HdsTunerAspect.LocDraft()
		return self.hdsLocDraft.randuri()

	def createPositionerSetup(self, list):
		nim = self.nimConfig
		list.extend(self.hdsRanduriLoc())
		if SystemInfo["CanMeasureFrontendInputPower"]:
			self.advancedPowerMeasurement = getConfigListEntry(_("Use Power Measurement"), nim.powerMeasurement)
			list.append(self.advancedPowerMeasurement)
			if nim.powerMeasurement.value:
				list.append(getConfigListEntry(_("Power threshold in mA"), nim.powerThreshold))
				self.turningSpeed = getConfigListEntry(_("Rotor turning speed"), nim.turningSpeed)
				list.append(self.turningSpeed)
				if nim.turningSpeed.value == "fast epoch":
					self.turnFastEpochBegin = getConfigListEntry(_("Begin time"), nim.fastTurningBegin)
					self.turnFastEpochEnd = getConfigListEntry(_("End time"), nim.fastTurningEnd)
					list.append(self.turnFastEpochBegin)
					list.append(self.turnFastEpochEnd)
		else:
			if nim.powerMeasurement.value:
				nim.powerMeasurement.value = False
				nim.powerMeasurement.save()
		
	def createConfigMode(self):
		if self.nim.isCompatible("DVB-S"):
			from Components.NimManager import hdsAlegeriModTuner, hdsPastreazaAlegerea
			choices = hdsAlegeriModTuner(nimmanager, self.slotid)
			# the default remains the one set by NimManager (first satellite tuner: "simple"): with "nothing" here, the user's "nothing"
			# choice would have been equal to the default, it wouldn't have been written to settings and after reboot the tuner would
			# have returned to enabled
			if self.nim.isFBCLink():
				hdsPastreazaAlegerea(self.nimConfig.configMode, choices)
			else:
				implicit = getattr(self.nimConfig.configMode, "default", "nothing")
				self.nimConfig.configMode.setChoices(choices, default=implicit if implicit in choices else "nothing")

	def hdsTintele(self, normale):
		"""Linked FBC demodulators can use physical inputs from their own group only."""
		if self.nim.isFBCLink():
			from Components.NimManager import hdsTinteleFbc
			return hdsTinteleFbc(nimmanager, self.slotid)
		return normale(self.slotid)

	def hdsCombinat(self):
		"""Combined DVB-T2/C tuner (Components/NimManager.py: hds_fel)."""
		return isinstance(getattr(self.nimConfig, "hds_fel", None), ConfigSelection)

	def hdsCablu(self):
		"""Cable settings on screen: cable tuner, or the combined one connected to cable."""
		if self.hdsCombinat():
			return self.nimConfig.hds_fel.value == "cablu"
		return self.nim.isCompatible("DVB-C")

	def hdsAdaugaFel(self):
		"""For combined tuner, enabled: "Connected to" row (terrestrial or cable), under "Configuration Mode"."""
		if self.hdsCombinat() and self.nimConfig.configMode.value == "enabled":
			self.hdsFelEntry = getConfigListEntry(_("Legat la"), self.nimConfig.hds_fel)
			self.list.append(self.hdsFelEntry)

	def createSetup(self):
		print("Creating setup")
		if getattr(nimmanager, "hdsContractTunerActiv", False):
			self.list = [getConfigListEntry(_("Setările se salvează acum. Încearcă din nou după terminare."), ConfigNothing())]
			self["config"].list = self.list
			self["config"].l.setList(self.list)
			return
		self.createConfigMode()
		self.list = [ ]
		from Components import HdsProbaPorturi
		proba = HdsProbaPorturi.text(self.slotid)
		if proba:
			self.list.append(getConfigListEntry(proba, ConfigNothing()))

		self.multiType = None
		self.configMode = None
		self.diseqcModeEntry = None
		self.advancedSatsEntry = None
		self.advancedLnbsEntry = None
		self.advancedDiseqcMode = None
		self.advancedUsalsEntry = None
		self.advancedLof = None
		self.advancedPowerMeasurement = None
		self.turningSpeed = None
		self.turnFastEpochBegin = None
		self.turnFastEpochEnd = None
		self.uncommittedDiseqcCommand = None
		self.cableScanType = None
		self.hdsFelEntry = None
		self.have_advanced = False
		self.advancedUnicable = None
		self.advancedType = None
		self.advancedManufacturer = None
		self.advancedSCR = None
		self.advancedConnected = None
		self.advancedUnicableFormat = None
		self.advancedUnicablePositions = None
		self.advancedUnicablePin = None
		
		if self.nim.isMultiType():
			from Components.NimManager import hdsAjutorTipTuner
			multiType = self.nimConfig.multiType
			self.multiType = getConfigListEntry(_("Tuner type"), multiType)
			self.list.append(self.multiType)
			ajutor = hdsAjutorTipTuner(nimmanager, self.nim)
			if ajutor:
				self.list.append(getConfigListEntry(ajutor, ConfigNothing()))

		if self.nim.isCompatible("DVB-S"):
			from Components.NimManager import hdsEroareFbc
			motiv = hdsEroareFbc(nimmanager, self.slotid)
			if motiv:
				self.list.append(getConfigListEntry(motiv, ConfigNothing()))
			self.configMode = getConfigListEntry(_("Configuration Mode"), self.nimConfig.configMode)
			self.list.append(self.configMode)

			if self.nimConfig.configMode.value == "simple" and not self.nim.isFBCLink():
				self.diseqcModeEntry = getConfigListEntry(_("Conectarea antenei"), self.nimConfig.diseqcMode,
					_("OK: alege un satelit, două porturi A/B, patru porturi A/B/C/D sau motor. VERDE salvează; EXIT renunță."))
				self.list.append(self.diseqcModeEntry)
				# HDSatelit (LOC, 14.11.2026, orion_bilo): in simple mode the kernel ALWAYS uses the universal LNB
				# (NimManager.py, SecConfigure: 9750/10600, threshold 11700); the row shows it, read-only, so the user
				# doesn't look for it (other type: LNB configuration or advanced mode). In web: scan page, tuner card.
				from Components import HdsLnb
				self.list.append(getConfigListEntry(_("LNB"), NoSave(ConfigSelection(
					[("universal", HdsLnb.textTip(HdsLnb.TIP_UNIVERSAL))], "universal"))))
				if self.nimConfig.diseqcMode.value in ("single", "toneburst_a_b", "diseqc_a_b", "diseqc_a_b_c_d"):
					self.createSimpleSetup(self.list, self.nimConfig.diseqcMode.value)
				if self.nimConfig.diseqcMode.value == "positioner":
					self.list.append(self.hdsRandMotor())
					self.createPositionerSetup(self.list)
			elif self.nimConfig.configMode.value == "equal":
				choices = []
				nimlist = self.hdsTintele(nimmanager.canEqualTo)
				for id in nimlist:
					#choices.append((str(id), str(chr(65 + id))))
					choices.append((str(id), nimmanager.getNimDescription(id)))
				from Components.NimManager import hdsPastreazaAlegerea
				if self.nim.isFBCLink():
					hdsPastreazaAlegerea(self.nimConfig.connectedTo, choices)
				else:
					self.nimConfig.connectedTo.setChoices(choices)
				#self.nimConfig.connectedTo = updateConfigElement(self.nimConfig.connectedTo, ConfigSelection(choices = choices))
				self.list.append(getConfigListEntry(_("Tuner"), self.nimConfig.connectedTo))
			elif self.nimConfig.configMode.value == "satposdepends":
				choices = []
				nimlist = nimmanager.canDependOn(self.nim.slot)
				for id in nimlist:
					#choices.append((str(id), str(chr(65 + id))))
					choices.append((str(id), nimmanager.getNimDescription(id)))
				self.nimConfig.connectedTo.setChoices(choices)
				#self.nimConfig.connectedTo = updateConfigElement(self.nimConfig.connectedTo, ConfigSelection(choices = choices))
				self.list.append(getConfigListEntry(_("Tuner"), self.nimConfig.connectedTo))
			elif self.nimConfig.configMode.value == "loopthrough":
				choices = []
				print("connectable to:", nimmanager.canConnectTo(self.slotid))
				connectable = self.hdsTintele(nimmanager.canConnectTo)
				for id in connectable:
					choices.append((str(id), nimmanager.getNimDescription(id)))
				from Components.NimManager import hdsPastreazaAlegerea
				if self.nim.isFBCLink():
					hdsPastreazaAlegerea(self.nimConfig.connectedTo, choices)
				else:
					self.nimConfig.connectedTo.setChoices(choices)
				#self.nimConfig.connectedTo = updateConfigElement(self.nimConfig.connectedTo, ConfigSelection(choices = choices))
				self.list.append(getConfigListEntry(_("Connected to"), self.nimConfig.connectedTo))
			elif self.nimConfig.configMode.value == "nothing":
				pass
			elif self.nimConfig.configMode.value == "advanced": # advanced
				# SATs
				self.advancedSatsEntry = getConfigListEntry(_("Satellite"), self.nimConfig.advanced.sats)
				self.list.append(self.advancedSatsEntry)
				cur_orb_pos = self.nimConfig.advanced.sats.orbital_position
				satlist = list(self.nimConfig.advanced.sat.keys())
				if cur_orb_pos is not None:
					if cur_orb_pos not in satlist:
						cur_orb_pos = satlist[0]
					currSat = self.nimConfig.advanced.sat[cur_orb_pos]
					self.fillListWithAdvancedSatEntrys(currSat)
				self.have_advanced = True
			if self.nim.description == "Alps BSBE2" and config.usage.setup_level.index >= 2: # expert
				self.list.append(getConfigListEntry(_("Tone Amplitude"), self.nimConfig.toneAmplitude))
		elif self.hdsCablu():
			self.configMode = getConfigListEntry(_("Configuration Mode"), self.nimConfig.configMode)
			self.list.append(self.configMode)
			self.hdsAdaugaFel()
			if self.nimConfig.configMode.value == "enabled":
				self.cableScanType=getConfigListEntry(_("Used service scan type"), self.nimConfig.cable.scan_type)
				self.list.append(self.cableScanType)
				if self.nimConfig.cable.scan_type.value == "provider":
					self.list.append(getConfigListEntry(_("Provider to scan"), self.nimConfig.cable.scan_provider))
				else:
					if self.nimConfig.cable.scan_type.value == "bands":
						self.list.append(getConfigListEntry(_("Scan band EU VHF I"), self.nimConfig.cable.scan_band_EU_VHF_I))
						self.list.append(getConfigListEntry(_("Scan band EU MID"), self.nimConfig.cable.scan_band_EU_MID))
						self.list.append(getConfigListEntry(_("Scan band EU VHF III"), self.nimConfig.cable.scan_band_EU_VHF_III))
						self.list.append(getConfigListEntry(_("Scan band EU UHF IV"), self.nimConfig.cable.scan_band_EU_UHF_IV))
						self.list.append(getConfigListEntry(_("Scan band EU UHF V"), self.nimConfig.cable.scan_band_EU_UHF_V))
						self.list.append(getConfigListEntry(_("Scan band EU SUPER"), self.nimConfig.cable.scan_band_EU_SUPER))
						self.list.append(getConfigListEntry(_("Scan band EU HYPER"), self.nimConfig.cable.scan_band_EU_HYPER))
						self.list.append(getConfigListEntry(_("Scan band US LOW"), self.nimConfig.cable.scan_band_US_LOW))
						self.list.append(getConfigListEntry(_("Scan band US MID"), self.nimConfig.cable.scan_band_US_MID))
						self.list.append(getConfigListEntry(_("Scan band US HIGH"), self.nimConfig.cable.scan_band_US_HIGH))
						self.list.append(getConfigListEntry(_("Scan band US SUPER"), self.nimConfig.cable.scan_band_US_SUPER))
						self.list.append(getConfigListEntry(_("Scan band US HYPER"), self.nimConfig.cable.scan_band_US_HYPER))
					elif self.nimConfig.cable.scan_type.value == "steps":
						self.list.append(getConfigListEntry(_("Frequency scan step size(khz)"), self.nimConfig.cable.scan_frequency_steps))
					self.list.append(getConfigListEntry(_("Scan QAM16"), self.nimConfig.cable.scan_mod_qam16))
					self.list.append(getConfigListEntry(_("Scan QAM32"), self.nimConfig.cable.scan_mod_qam32))
					self.list.append(getConfigListEntry(_("Scan QAM64"), self.nimConfig.cable.scan_mod_qam64))
					self.list.append(getConfigListEntry(_("Scan QAM128"), self.nimConfig.cable.scan_mod_qam128))
					self.list.append(getConfigListEntry(_("Scan QAM256"), self.nimConfig.cable.scan_mod_qam256))
					self.list.append(getConfigListEntry(_("Scan SR6900"), self.nimConfig.cable.scan_sr_6900))
					self.list.append(getConfigListEntry(_("Scan SR6875"), self.nimConfig.cable.scan_sr_6875))
					self.list.append(getConfigListEntry(_("Scan additional SR"), self.nimConfig.cable.scan_sr_ext1))
					self.list.append(getConfigListEntry(_("Scan additional SR"), self.nimConfig.cable.scan_sr_ext2))
			self.have_advanced = False
		elif self.nim.isCompatible("DVB-T"):
			self.configMode = getConfigListEntry(_("Configuration Mode"), self.nimConfig.configMode)
			self.list.append(self.configMode)
			self.hdsAdaugaFel()
			self.have_advanced = False
			if self.nimConfig.configMode.value == "enabled":
				self.list.append(getConfigListEntry(_("Terrestrial provider"), self.nimConfig.terrestrial))
				self.list.append(getConfigListEntry(_("Enable 5V for active antenna"), self.nimConfig.terrestrial_5V))
		elif self.nim.isCompatible("ATSC"):
			# ATS0312A: ATSC tuner (USB stick): enabled / nothing connected; scanning (and list in atsc.xml) is
			# done by Scan > ATSC, same in web (/scan/atsc)
			self.configMode = getConfigListEntry(_("Configuration Mode"), self.nimConfig.configMode)
			self.list.append(self.configMode)
			self.have_advanced = False
			if self.nimConfig.configMode.value == "enabled":
				self.list.append(getConfigListEntry(_("Canalele se caută din Scanare > ATSC."), ConfigNothing()))
		else:
			self.have_advanced = False
		if self.nim.isCompatible("DVB-S"):
			self.list.append(getConfigListEntry(_("Unicable: modul avansat, apoi LNB și LOF Unicable."), ConfigNothing()))
			self.list.append(getConfigListEntry(_("Pe TV: VERDE păstrează setările și reia canalul."), ConfigNothing()))
		from Components.NimManager import hdsConfigTunerPreferat
		self.list.append(getConfigListEntry(_("Tuner preferat"), hdsConfigTunerPreferat(nimmanager)))
		self["config"].list = self.list
		self["config"].l.setList(self.list)

	def newConfig(self):
		checkList = (self.configMode, self.diseqcModeEntry, self.advancedSatsEntry, \
			self.advancedLnbsEntry, self.advancedDiseqcMode, self.advancedUsalsEntry, \
			self.advancedLof, self.advancedPowerMeasurement, self.turningSpeed, \
			self.advancedType, self.advancedSCR, self.advancedManufacturer, self.advancedUnicable, self.advancedConnected, \
			self.advancedUnicableFormat, self.advancedUnicablePositions, self.advancedUnicablePin, \
			self.uncommittedDiseqcCommand, self.cableScanType, self.multiType, self.hdsFelEntry)
		if self.multiType is not None and self["config"].getCurrent() == self.multiType:
			from Components.NimManager import hdsAplicaTipTuner
			hdsAplicaTipTuner(nimmanager, self.slotid, self.nimConfig.multiType.value)
			self.nim = nimmanager.nim_slots[self.slotid]
			self.nimConfig = self.nim.config
			
		current = self["config"].getCurrent()
		if current and hasattr(current[1], "hdsNeighbor"):
			self.createSetup()
			return
		for x in checkList:
			if self["config"].getCurrent() == x:
				self.createSetup()
				break

	def run(self):
		# Save the reset even if the new position has no neighbors and the row vanished.
		if self.nim.isCompatible("DVB-S") and self.nimConfig.configMode.value == "simple":
			for port in hdsPorturiSimple(self.nimConfig.diseqcMode.value):
				getattr(self.nimConfig, "diseqcNeighbor" + port).save()
		if self.have_advanced and self.nim.config_mode == "advanced":
			# The list with every satellite replaces the rows of the screen; the others (tuner type) are saved too.
			shown = self.list
			self.fillAdvancedList()
			known = set(id(x[1]) for x in self.list)
			self.list.extend(x for x in shown if id(x[1]) not in known)
		for x in self.list:
			if x in (self.turnFastEpochBegin, self.turnFastEpochEnd):
				# workaround for storing only hour*3600+min*60 value in configfile
				# not really needed.. just for cosmetics..
				tm = localtime(x[1].value)
				dt = datetime(1970, 1, 1, tm.tm_hour, tm.tm_min)
				x[1].value = int(mktime(dt.timetuple()))
			x[1].save()
		self.hdsLocSchimbat = False
		nimmanager.sec.update()
		self.saveAll()
		# Commit before any follow-up dialogs. Cancel also calls saveAll() to reset choices.
		from Components.config import configfile
		configfile.save()
		if configfile._eroareScriere:
			from Tools import Notifications
			Notifications.AddPopupAcum(self.session, _("Unele setări nu s-au putut scrie. Verifică setările tunerului."), MessageBox.TYPE_ERROR, 10)

	def fillListWithAdvancedSatEntrys(self, Sat):
		lnbnum = int(Sat.lnb.value)
		currLnb = self.nimConfig.advanced.lnb[lnbnum]
		
		if isinstance(currLnb, ConfigNothing):
			currLnb = None

		# LNBs
		self.advancedLnbsEntry = getConfigListEntry(_("LNB"), Sat.lnb)
		self.list.append(self.advancedLnbsEntry)

		if currLnb:
			if self.nim.isFBCLink():
				from Components.NimManager import hdsPastreazaAlegerea
				hdsPastreazaAlegerea(currLnb.lof, {"unicable": _("Unicable / JESS")})
				hdsPastreazaAlegerea(currLnb.diseqcMode, {"none": _("None"), "1_0": "1.0", "1_1": "1.1"})
			self.list.append(getConfigListEntry(_("Priority"), currLnb.prio))
			self.advancedLof = getConfigListEntry(_("LOF"), currLnb.lof)
			self.list.append(self.advancedLof)
			if currLnb.lof.value == "user_defined":
				self.list.append(getConfigListEntry(_("LOF/L"), currLnb.lofl))
				self.list.append(getConfigListEntry(_("LOF/H"), currLnb.lofh))
				self.list.append(getConfigListEntry(_("Threshold"), currLnb.threshold))
#			self.list.append(getConfigListEntry(_("12V Output"), currLnb.output_12v))
			
			if currLnb.lof.value == "unicable":
				from Components.HdsUnicableConfig import unicableRows
				refresh = {"mode": "advancedUnicable", "manufacturer": "advancedManufacturer",
					"product": "advancedType", "band": "advancedSCR", "connected": "advancedConnected",
					"format": "advancedUnicableFormat", "positions": "advancedUnicablePositions",
					"pinEnabled": "advancedUnicablePin"}
				for key, text, element, readonly in unicableRows(currLnb, self.nimConfig.advanced,
						nimmanager, self.slotid):
					entry = getConfigListEntry(text, element)
					self.list.append(entry)
					if key in refresh:
						setattr(self, refresh[key], entry)

			else:	#kein Unicable
				self.list.append(getConfigListEntry(_("Voltage mode"), Sat.voltage))
				self.list.append(getConfigListEntry(_("Increased voltage"), currLnb.increased_voltage))
				self.list.append(getConfigListEntry(_("Tone mode"), Sat.tonemode))

			if lnbnum < 33 or self.nim.isFBCLink():
				self.advancedDiseqcMode = getConfigListEntry(_("DiSEqC mode"), currLnb.diseqcMode)
				self.list.append(self.advancedDiseqcMode)
			if currLnb.diseqcMode.value != "none":
				self.list.append(getConfigListEntry(_("Toneburst"), currLnb.toneburst))
				helpText = _("Input fixează polarizarea (V/H) și banda (jos/sus) în comandă.")
				if currLnb.diseqcMode.value == "1_2":
					helpText = _("Dacă alegi alt port, motorul nu primește comanda. A = AA, B = AB, C = BA, D = BB.") + " " + helpText
				self.list.append(getConfigListEntry(_("Committed DiSEqC command"), currLnb.commitedDiseqcCommand, helpText))
				self.list.append(getConfigListEntry(_("Fast DiSEqC"), currLnb.fastDiseqc))
				self.list.append(getConfigListEntry(_("Sequence repeat"), currLnb.sequenceRepeat))
				if currLnb.diseqcMode.value == "1_0":
					self.list.append(getConfigListEntry(_("Command order"), currLnb.commandOrder1_0))
				else:
					if currLnb.uncommittedDiseqcCommand.index:
						if currLnb.commandOrder.value == "ct":
							currLnb.commandOrder.value = "cut"
						elif currLnb.commandOrder.value == "tc":
							currLnb.commandOrder.value = "tcu"
					else:
						if currLnb.commandOrder.index & 1:
							currLnb.commandOrder.value = "tc"
						else:
							currLnb.commandOrder.value = "ct"
					self.list.append(getConfigListEntry(_("Command order"), currLnb.commandOrder))
					self.uncommittedDiseqcCommand = getConfigListEntry(_("Uncommitted DiSEqC command"), currLnb.uncommittedDiseqcCommand)
					self.list.append(self.uncommittedDiseqcCommand)
					self.list.append(getConfigListEntry(_("DiSEqC repeats"), currLnb.diseqcRepeats))
				if currLnb.diseqcMode.value == "1_2" and not self.nim.isFBCLink():
					self.list.append(self.hdsRandMotor())
					self.list.extend(self.hdsRanduriLoc())
					if SystemInfo["CanMeasureFrontendInputPower"]:
						self.advancedPowerMeasurement = getConfigListEntry(_("Use Power Measurement"), currLnb.powerMeasurement)
						self.list.append(self.advancedPowerMeasurement)
						if currLnb.powerMeasurement.value:
							self.list.append(getConfigListEntry(_("Power threshold in mA"), currLnb.powerThreshold))
							self.turningSpeed = getConfigListEntry(_("Rotor turning speed"), currLnb.turningSpeed)
							self.list.append(self.turningSpeed)
							if currLnb.turningSpeed.value == "fast epoch":
								self.turnFastEpochBegin = getConfigListEntry(_("Begin time"), currLnb.fastTurningBegin)
								self.turnFastEpochEnd = getConfigListEntry(_("End time"), currLnb.fastTurningEnd)
								self.list.append(self.turnFastEpochBegin)
								self.list.append(self.turnFastEpochEnd)
					else:
						if currLnb.powerMeasurement.value:
							currLnb.powerMeasurement.value = False
							currLnb.powerMeasurement.save()
					self.advancedUsalsEntry = getConfigListEntry(_("Use usals for this sat"), Sat.usals)
					self.list.append(self.advancedUsalsEntry)
					if not Sat.usals.value:
						self.list.append(getConfigListEntry(_("Stored position"), Sat.rotorposition))

	

	def fillAdvancedList(self):
		from Components.NimManager import hdsConfigTunerPreferat
		self.list = [getConfigListEntry(_("Tuner preferat"), hdsConfigTunerPreferat(nimmanager))]
		self.configMode = getConfigListEntry(_("Configuration Mode"), self.nimConfig.configMode)
		self.list.append(self.configMode)
		self.advancedSatsEntry = getConfigListEntry(_("Satellite"), self.nimConfig.advanced.sats)
		self.list.append(self.advancedSatsEntry)
		for x in list(self.nimConfig.advanced.sat.keys()):
			Sat = self.nimConfig.advanced.sat[x]
			self.fillListWithAdvancedSatEntrys(Sat)
		self["config"].list = self.list

	def hdsSalveazaLocClasic(self):
		from Components import HdsLocul as L
		d = getattr(self, "hdsLocDraft", None)
		if d is None or not d.schimbat() or not any(r[1] is d.lon for r in self.list):
			return True
		if L.locul() != d.initial:
			self.session.open(MessageBox, _("Locul antenei s-a schimbat între timp. Închide și redeschide setările tunerului."), MessageBox.TYPE_ERROR)
			return False
		lat, lon = d.valori()
		if abs(lat) > L.LAT_MAX or abs(lon) > L.LON_MAX:
			self.session.open(MessageBox, _(L.MESAJ_LIMITE), MessageBox.TYPE_ERROR)
			return False
		def scrie(lat, lon):
			ok, text = L.seteaza(lat, lon, sursa=L.SURSA_MANA, actualizeaza_sec=False)
			if not ok:
				self.session.open(MessageBox, text, MessageBox.TYPE_ERROR)
				return False
			d.initial = (lat, lon)
			d.origine = d.valori()
			self.hdsLocSchimbat = True
			return True
		# ANT0712A (request: no questions): location far from the country, with a nearby variant, no longer
		# asks; the variant saves itself only when proven (HdsLocul.locScris), and what was done is stated in a row
		lat, lon, info = L.locScris(lat, lon)
		if not scrie(lat, lon):
			return False
		if info:
			try:
				from Tools import Notifications
				Notifications.AddPopupAcum(self.session, info, MessageBox.TYPE_INFO, 15)
			except Exception as e:
				print('[Satconfig] randul locului: %s' % type(e).__name__)
		return True

	@staticmethod
	def hdsAvertizarePorturi(mod, valori):
		"""Check only active switch inputs on this tuner, including Toneburst."""
		vazute = {}
		for p in hdsPorturiSimple(mod):
			poz = valori[p]
			if str(poz) == "3601":
				continue
			if poz in vazute:
				return _("Ai ales același satelit pe porturile %s și %s. Salvezi oricum?") % (vazute[poz], p)
			vazute[poz] = p
		return ""

	def keySave(self, porturiConfirmate=None):
		from Components.NimManager import hdsFbcOcupat
		if hdsFbcOcupat():
			self.session.open(MessageBox, _('Oprește redarea și înregistrările FBC înainte de schimbarea tunerelor.'), MessageBox.TYPE_ERROR)
			return
		if getattr(nimmanager, "hdsContractTunerActiv", False):
			return
		from Components.NimManager import hdsEroareFbc
		motiv = hdsEroareFbc(nimmanager, self.slotid)
		if motiv:
			self.session.open(MessageBox, motiv, MessageBox.TYPE_ERROR)
			return
		if self.nim.isCompatible("DVB-S") and self.nimConfig.configMode.value == "advanced":
			from Components import HdsLnb
			avertismente = HdsLnb.avertismentePorturi(HdsLnb.citeste(self.slotid, nimmanager))
			if avertismente and avertismente != porturiConfirmate:
				# Recheck tuner availability and the current paths after the dialog.
				def confirma(da):
					if da:
						self.keySave(avertismente)
				self.session.openWithCallback(confirma, MessageBox,
					"\n".join(avertismente + [_("Salvezi totuși setările?")]), MessageBox.TYPE_YESNO, default=False)
				return
		cfg = self.nimConfig
		if (not porturiConfirmate and self.nim.isCompatible("DVB-S") and not self.nim.isFBCLink()
				and cfg.configMode.value == "simple"):
			mod = cfg.diseqcMode.value
			mesaj = self.hdsAvertizarePorturi(mod, {p: getattr(cfg, "diseqc" + p).value for p in hdsPorturiSimple(mod)})
			if mesaj:
				self.session.openWithCallback(lambda da: self.keySave(True) if da else None,
					MessageBox, mesaj, MessageBox.TYPE_YESNO, default=False)
				return
		if not self.hdsSalveazaLocClasic():
			return
		# HDSatelit: user saved something for the tuner, even "not configured": automatic test no longer touches it
		_tunerB("ales_acum_de_om", self.slotid)
		# HDSatelit: chosen type (DVB-C / DVB-T2) of a tuner without a mode file is written upon saving, and when it equals
		# the current default (NimManager.hdsTipSalvatDeOm); canceling writes nothing
		from Components.NimManager import hdsTipSalvatDeOm
		hdsTipSalvatDeOm(nimmanager, self.slotid)
		old_configured_sats = nimmanager.getConfiguredSats()
		preferat_salvat = config.usage.frontend_priority.saved_value
		self.run()
		try:
			from Components import HdsProbaPorturi
			HdsProbaPorturi.dupaSalvare(self.session, self.slotid)
		except Exception as e:
			print('[Satconfig] port check: %s' % type(e).__name__)
		if config.usage.frontend_priority.saved_value != preferat_salvat:
			from Components.NimManager import hdsAplicaTunerPreferat
			hdsAplicaTunerPreferat()
		new_configured_sats = nimmanager.getConfiguredSats()
		self.unconfed_sats = old_configured_sats - new_configured_sats
		self.satpos_to_remove = None
		if self.hdsCereLocul():
			# HDSatelit (assistance 289712, kegnkiwi 13.11): USALS motor saved without dish location does not rotate at all
			# (NimManager does not give satellites to the kernel); location selection opens by itself, OK = select
			from Screens.HdsLocul import deschide
			deschide(self.session, self.hdsLocDupaSalvare, mesaj=_("Motorul USALS are nevoie de locul antenei ca să "
				"știe încotro să rotească antena. Alege țara și orașul sau scrie coordonatele."))
			return
		self.deleteConfirmed((None, "no"))

	def hdsCereLocul(self):
		"""True when the saved tuner rotates the dish with USALS (by location) and the dish location is not set."""
		try:
			from Components import HdsLocul
			return not HdsLocul.stabilit() and bool(HdsLocul.cereLoc(self.slotid))
		except Exception as e:
			print("[Satconfig] locul antenei: %r" % (e,))
			return False

	def hdsLocDupaSalvare(self, schimbat):
		# chosen location has already reached the kernel (opens with actualizeaza_sec); proceed as after saving
		self.deleteConfirmed((None, "no"))

	def deleteConfirmed(self, confirmed):
		# EXIT keeps the services of the current satellite.
		if confirmed is None:
			confirmed = (None, "no")
		if confirmed[1] == "yes" or confirmed[1] == "yestoall":
			eDVBDB.getInstance().removeServices(-1, -1, -1, self.satpos_to_remove)

		if self.satpos_to_remove is not None:
			self.unconfed_sats.remove(self.satpos_to_remove)

		self.satpos_to_remove = None
		for orbpos in self.unconfed_sats:
			self.satpos_to_remove = orbpos
			if confirmed[1] == "yes" or confirmed[1] == "no":
				try:
					from Components.HdsGrade import pozitieOrbitala
					position = pozitieOrbitala(orbpos) or str(orbpos)
				except ImportError:
					position = str(nimmanager.getSatDescription(orbpos))
				question = _("Ștergi din listă canalele de la %s?") % position
				all_label = _("Yes to all")
				count = getattr(eDVBDB.getInstance(), "hdsSatelliteServiceCounts", None)
				if count:
					counts = count()
					question += "\n" + _("Canale afectate: %d") % counts.get(orbpos, 0)
					all_label = _("Da pentru toți. Canale de șters: %d") % sum(counts.get(p, 0) for p in self.unconfed_sats)
				self.session.openWithCallback(self.deleteConfirmed, ChoiceBox, question,
					[(_("No"), "no"), (_("Yes"), "yes"), (_("No to all"), "notoall"), (all_label, "yestoall")])
			if confirmed[1] == "yestoall" or confirmed[1] == "notoall":
				self.deleteConfirmed(confirmed)
			break
		else:
			self.restoreService(_("Zap back to service before tuner setup?"))

	def __init__(self, session, slotid):
		Screen.__init__(self, session)
		self.setTitle(_("Tuner configuration"))
		# HDSatelit: automatic test of tuner B (Components/HdsTunerB.py) stops before reading settings:
		# during it, B's mode is kept only in memory
		_tunerB("opreste_proba")
		self.list = [ ]
		
		ServiceStopScreen.__init__(self)
		self.stopService()
		# Resumption belongs to this screen and does not replace a choice made in the meantime.
		self.onClose.remove(self._ServiceStopScreen__onClose)
		self.hdsNav = self.session.nav
		self.hdsCanalSchimbat = False
		if hasattr(self.hdsNav, "event"):
			self.hdsNav.event.append(self.hdsUrmarireCanal)
		self.onClose.append(self.hdsReiaCanalul)

		ConfigListScreen.__init__(self, self.list)
		self["description"] = Label("")
		self.hdsDescriereActiva = True
		self["config"].onSelectionChanged.append(self.hdsDescriereRand)
		self.onChangedEntry.append(self.hdsDescriereRand)
		self.onLayoutFinish.append(self.hdsDescriereRand)
		self.onClose.append(self.hdsElibereazaDescriere)

		self["key_red"] = StaticText(_("Cancel"))
		self["key_green"] = StaticText(_("Save"))

		# HDSatelit: OkCancelActions instead of SetupActions. Subscribed to SetupActions, the map (priority
		# -2) also received left/right/digits, which it doesn't have: "unknown action SetupActions/left" in log at every
		# key; handles them ConfigListScreen (-1). Green (former "save") now comes only from ColorActions.
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "SatlistShortcutAction"],
		{
			"ok": self.keyOk,
			"cancel": self.keyCancel,
			"red": self.keyCancel,
			"green": self.keySave,
			"nothingconnected": self.nothingConnectedShortcut
		}, -2)

		self.slotid = slotid
		self.nim = nimmanager.nim_slots[slotid]
		self.nimConfig = self.nim.config
		self.hdsAntenaInitiala = []
		self.hdsInitialNeighbors = set()
		if self.nim.isCompatible("DVB-S"):
			fields = self.nimConfig.dict()
			for key in ("diseqcMode", "diseqcA", "diseqcB", "diseqcC", "diseqcD"):
				self.hdsAntenaInitiala.append((fields[key], fields[key].value))
		self.createConfigMode()
		self.createSetup()

	def hdsDescriereRand(self):
		"""Existing row description, otherwise the name and the effectively selected value."""
		if not self.hdsDescriereActiva:
			return
		rand = self["config"].getCurrent()
		text = ""
		if rand:
			if len(rand) > 2 and isinstance(rand[2], str) and rand[2]:
				text = rand[2]
			elif len(rand) > 1:
				valoare = rand[1].getText()
				text = "%s: %s" % (rand[0], valoare) if valoare else str(rand[0])
		self["description"].setText(text)

	def hdsElibereazaDescriere(self):
		self.hdsDescriereActiva = False
		for notificari in (self["config"].onSelectionChanged, self.onChangedEntry, self.onLayoutFinish):
			if self.hdsDescriereRand in notificari:
				notificari.remove(self.hdsDescriereRand)

	def keyLeft(self):
		self.hdsSchimbaRand(ConfigListScreen.keyLeft)

	def hdsSchimbaRand(self, actiune):
		"""Restore the selection if the immediate driver notifier refuses a mode."""
		if getattr(nimmanager, "hdsContractTunerActiv", False):
			return
		element = self.nimConfig.multiType if self.nim.isMultiType() else None
		if element is None:
			actiune(self)
			self.newConfig()
			return
		old = element.value if element is not None else None
		try:
			actiune(self)
			self.newConfig()
		except Exception:
			mesaj = _("Tipul tunerului nu se poate schimba acum.")
			try:
				element.value = old
				from Components.NimManager import hdsAplicaTipTuner
				hdsAplicaTipTuner(nimmanager, self.slotid, old)
			except Exception:
				mesaj = _("Tipul tunerului nu s-a putut restabili. Verifică setările tunerului.")
			try:
				self.nim = nimmanager.nim_slots[self.slotid]
				self.nimConfig = self.nim.config
				self.createSetup()
			except Exception:
				mesaj = _("Tipul tunerului nu s-a putut restabili. Verifică setările tunerului.")
			self.session.open(MessageBox, mesaj, MessageBox.TYPE_ERROR)

	def hdsUrmarireCanal(self, event):
		from enigma import iPlayableService
		if event == iPlayableService.evStart:
			self.hdsCanalSchimbat = True

	def restoreService(self, msg=None):
		self.close()

	def hdsReiaCanalul(self):
		nav = self.hdsNav
		if hasattr(nav, "event") and self.hdsUrmarireCanal in nav.event:
			nav.event.remove(self.hdsUrmarireCanal)
		ref, self.oldref = self.oldref, None
		if (ref is None or self.session.nav is not nav or self.hdsCanalSchimbat
				or nav.getCurrentlyPlayingServiceOrGroup() is not None
				or getattr(self.session, "pipshown", False)):
			return
		from Screens.Standby import inStandby
		if inStandby is not None:
			if (getattr(inStandby, "prev_running_service", None) is None
					and getattr(inStandby, "paused_service", None) is None):
				inStandby.prev_running_service = ref
		else:
			nav.playService(ref)

	def keyRight(self):
		self.hdsSchimbaRand(ConfigListScreen.keyRight)
		
	def keyCancel(self):
		if self["config"].isChanged() or any(e.value != v for e, v in getattr(self, "hdsAntenaInitiala", [])):
			self.session.openWithCallback(self.cancelConfirm, MessageBox, _("Really close without saving settings?"))
		else:
			self.hdsLocLaNucleu()
			self.restoreService(_("Zap back to service before tuner setup?"))
		
	def saveAll(self):
		if self.nim.isCompatible("DVB-S"):
			# reset connectedTo to all choices to properly store the default value
			choices = []
			nimlist = nimmanager.getNimListOfType("DVB-S", self.slotid)
			for id in nimlist:
				choices.append((str(id), nimmanager.getNimDescription(id)))
			self.nimConfig.connectedTo.setChoices(choices)
		for x in self["config"].list:
			x[1].save()
			
	def cancelConfirm(self, result):
		if not result:
			return
		if getattr(nimmanager, "hdsContractTunerActiv", False):
			return

		if self.nim.isMultiType():
			from Components.NimManager import hdsAplicaTipTuner
			element = self.nimConfig.multiType
			valoare = element.default if element.saved_value is None else element.fromstring(element.saved_value)
			try:
				hdsAplicaTipTuner(nimmanager, self.slotid, valoare)
			except Exception:
				self.session.open(MessageBox, _("Tipul tunerului nu se poate schimba acum."), MessageBox.TYPE_ERROR)
				return
			self.nim = nimmanager.nim_slots[self.slotid]
			self.nimConfig = self.nim.config
			self.createSetup()
		for x in self["config"].list:
			x[1].cancel()
		# And ports that became invisible after changing A/B/C/D back to A/B.
		for element, valoare in getattr(self, "hdsAntenaInitiala", []):
			element.value = valoare
		if self.nim.isCompatible("DVB-S") and not isinstance(
				self.nimConfig.advanced, ConfigNothing):
			from Components.NimManager import cancelUnicable
			for lnb in self.nimConfig.advanced.lnb.values():
				if not isinstance(lnb, ConfigNothing) and "satcrformat" in lnb.dict():
					cancelUnicable(lnb)
		# we need to call saveAll to reset the connectedTo choices
		self.saveAll()
		self.hdsLocLaNucleu()
		self.restoreService(_("Zap back to service before tuner setup?"))
		
	def nothingConnectedShortcut(self):
		if type(self["config"].getCurrent()[1]) is ConfigSatlist:
			self["config"].getCurrent()[1].setValue("3601")
			self["config"].invalidateCurrent()
			self.newConfig()
			
def _tunerB(functie, *argumente):
	"""Components/HdsTunerB.py: an error there does not stop the tuner screen."""
	try:
		from Components import HdsTunerB
		return getattr(HdsTunerB, functie)(*argumente)
	except Exception as e:
		print("[Satconfig] tunerul B, %s: %r" % (functie, e))
	return None

def literaTunerLegat(nimConfig):
	"""HDSatelit: letter of the tuner to which this tuner is linked (equal / loopthrough / satposdepends), for any number
	of tuners, like OE-Alliance (NIM.getSlotID: chr(ord("A") + slot)). Previously, the fixed list ["A", "B", "C", "D"]
	crashed with IndexError on a link to E, F, G, H (Vu+ Ultimo 4K with FBC, marci70, 14.11.2026). An old or empty value
	(tuner no longer exists) gives "?", not a list stop."""
	try:
		n = int(nimConfig.connectedTo.value)
	except Exception:
		return "?"
	if 0 <= n < nimmanager.getSlotCount():
		try:
			return nimmanager.getNim(n).getSlotID()
		except Exception:
			pass
	return "?"


def textNim(x):
	"""HDSatelit: text of a tuner row in tuner selection (link type, satellites), taken from
	NimSelection.updateList unchanged, so the test web page DiSEqC shows the same rows as the TV."""
	nimConfig = nimmanager.getNimConfig(x.slot)
	text = nimConfig.configMode.value
	if x.isCompatible("DVB-S"):
		if nimConfig.configMode.value in ("loopthrough", "equal", "satposdepends"):
			text = { "loopthrough": _("loopthrough to"),
					 "equal": _("equal to"),
					 "satposdepends": _("second cable of motorized LNB") } [nimConfig.configMode.value]
			text += " " + _("Tuner") + " " + literaTunerLegat(nimConfig)
		elif nimConfig.configMode.value == "nothing":
			text = _("not configured")
		elif nimConfig.configMode.value == "simple":
			if nimConfig.diseqcMode.value in ("single", "toneburst_a_b", "diseqc_a_b", "diseqc_a_b_c_d"):
				text = {"single": _("Single"), "toneburst_a_b": _("Toneburst A/B"), "diseqc_a_b": _("DiSEqC A/B"), "diseqc_a_b_c_d": _("DiSEqC A/B/C/D")}[nimConfig.diseqcMode.value] + "\n"
				text += _("Sats") + ": " 
				satnames = []
				from Components.NimManager import hdsPortPositions
				for port in hdsPorturiSimple(nimConfig.diseqcMode.value):
					positions = hdsPortPositions(getattr(nimConfig, "diseqc" + port))
					if positions[0] != 3601:
						satnames.append(" + ".join(nimmanager.getSatName(p) for p in positions))
				if len(satnames) <= 2:
					text += ", ".join(satnames)
				elif len(satnames) > 2:
					# we need a newline here, since multi content lists don't support automtic line wrapping
					text += ", ".join(satnames[:2]) + ",\n"
					text += "         " + ", ".join(satnames[2:])
			elif nimConfig.diseqcMode.value == "positioner":
				text = _("Positioner") + ": "
				if nimConfig.positionerMode.value == "usals":
					text += _("USALS")
				elif nimConfig.positionerMode.value == "manual":
					text += _("manual")
			else:	
				text = _("simple")
		elif nimConfig.configMode.value == "advanced":
			text = _("advanced")
	elif x.isCompatible("DVB-T") or x.isCompatible("DVB-C") or x.isCompatible("ATSC"):
		if nimConfig.configMode.value == "nothing":
			text = _("nothing connected")
		elif nimConfig.configMode.value == "enabled":
			text = _("enabled")
			# combined tuner: what is linked to it
			fel = getattr(nimConfig, "hds_fel", None)
			if isinstance(fel, ConfigSelection):
				text += ", " + fel.getText()
	if x.isMultiType():
		text = _("Switchable tuner types:") + " (" + ', '.join(list(x.getMultiTypeList().values())) + ")" + "\n" + text
	if not x.isSupported():
		text = _("tuner is not supported")
					
	return text


class NimSelection(Screen):
	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Tuner configuration"))
		
		self.list = [None] * nimmanager.getSlotCount()
		self["nimlist"] = List(self.list)
		self.updateList()
		if self.__class__ is NimSelection:
			# tuner B row changes by itself when its test finishes
			_tunerB("asculta", self.updateList)
			self.onClose.append(lambda: _tunerB("nu_mai_asculta", self.updateList))
		
		self.setResultClass()

		self["key_red"] = StaticText(_("Închide"))
		self["key_green"] = StaticText(_("Selectează"))

		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"],
		{
			"ok": self.okbuttonClick,
			"cancel": self.close,
			"red": self.close,
			"green": self.okbuttonClick,
		}, -2)
		
	def setResultClass(self):
		self.resultclass = NimSetup

	def okbuttonClick(self):
		nim = self["nimlist"].getCurrent()
		if nim and nim[0] == "hds_tuner_aspect":
			from Screens.Setup import Setup
			self.session.openWithCallback(self.updateList, Setup, "hds_tuner_aspect")
			return
		if nim and nim[0] == "hds_tuner_b":
			# tuner B automatic test row: test again or configure it manually
			_tunerB("ok_din_ecran", self.session, self.updateList)
			return
		if nim and nim[0] == "hds_tuner_rezerva":
			# last row: network backup tuner (Components/HdsTunerRezerva.py), screen from setup.xml
			from Screens.Setup import Setup
			self.session.openWithCallback(self.updateList, Setup, "hds_tuner_rezerva")
			return
		nim = nim and nim[3]
		if nim is not None and not nim.empty and nim.isSupported():
			self.session.openWithCallback(self.updateList, self.resultclass, nim.slot)
			
	def showNim(self, nim):
		return True

	def updateList(self):
		self.list = [ ]
		for x in nimmanager.nim_slots:
			slotid = x.slot
			if self.showNim(x):
				text = textNim(x)
				self.list.append((slotid, x.friendly_full_description, text, x))
				# HDSatelit: under tuner B, automatic test status (Components/HdsTunerB.py), when the user didn't choose it
				b = _tunerB("stare") if self.__class__ is NimSelection else None
				if b and b["slot"] == slotid:
					self.list.append(("hds_tuner_b", _("Pornire automată"), b["text"], None))
		# HDSatelit 0.7.7: last row, network backup tuner (Off or chosen receiver); OK opens selection
		if self.__class__ is NimSelection:
			try:
				from Components import HdsTunerRezerva
				self.list.append(("hds_tuner_rezerva", _("Tuner de rezervă din rețea"), HdsTunerRezerva.stareScurta(), None))
			except Exception as e:
				print("[Satconfig] tunerul de rezerva: %s" % e)
		if self.__class__ is NimSelection:
			from Components import HdsTunerAspect
			help_text = (_("Yes: enter antenna coordinates manually. OK: details.") if HdsTunerAspect.clasic()
				else _("No: choose the antenna location by country and town. OK: details."))
			self.list.append(("hds_tuner_aspect", _("Classic tuner setup"), help_text, None))
		# upon returning from a tuner's settings, the cursor remains on its tuner (key: slot), not on the first one
		pune_randurile(self["nimlist"], self.list, cheie=0)
