# Modified by moneasoftware.com and hdsatelit.com, 2026
from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.Sources.StaticText import StaticText
from Components.ScrollLabel import ScrollLabel
from Components.Harddisk import harddiskmanager
from Components.NimManager import nimmanager
from Components.About import about

from Tools.DreamboxHardware import getFPVersion

class About(Screen):
	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("About"))

		receiver_name = about.getReceiverName()
		image_ver = about.getImageVersionString()
		enigma_ver = about.getEnigmaVersionString()
		kernel_ver = about.getKernelVersionString()
		uptime_str = about.getUptimeString()

		cpu_model, cpu_cores = about.getCPUInfo()
		ram_total, ram_available = about.getRAMInfo()
		storage_total, storage_free, storage_used = about.getStorageInfo("/")

		# Individual sources for skin_default or classic skins
		self["EnigmaVersion"] = StaticText("Enigma: " + enigma_ver)
		self["ImageVersion"] = StaticText("HD Satelit: " + image_ver)
		self["ReceiverName"] = StaticText(_("Receiver: %s") % receiver_name)
		self["CPUInfo"] = StaticText(_("Processor: %s (%d cores)") % (cpu_model, cpu_cores))
		self["RAMInfo"] = StaticText(_("RAM: %s, available %s") % (about.formatSize(ram_total), about.formatSize(ram_available)))
		self["StorageInfo"] = StaticText(_("Storage: %s, used %s, free %s") % (about.formatSize(storage_total), about.formatSize(storage_used), about.formatSize(storage_free)))
		self["KernelVersion"] = StaticText(_("Kernel: %s") % kernel_ver)
		self["Uptime"] = StaticText(_("Uptime: %s") % uptime_str)

		self["TunerHeader"] = StaticText(_("Detected NIMs:"))

		fp_version = getFPVersion()
		if fp_version is None:
			fp_str = ""
		else:
			fp_str = _("Frontprocessor version: %d") % fp_version
		self["FPVersion"] = StaticText(fp_str)

		nims = nimmanager.nimList()
		for count in (0, 1, 2, 3):
			if count < len(nims):
				self["Tuner" + str(count)] = StaticText(nims[count])
			else:
				self["Tuner" + str(count)] = StaticText("")

		self["HDDHeader"] = StaticText(_("Detected HDD:"))
		hddlist = harddiskmanager.HDDList()
		hdd = hddlist and hddlist[0][1] or None
		if hdd is not None and hdd.model() != "":
			hdd_str = _("%s (%s, %s free)") % (hdd.model(), hdd.capacity(), about.formatSize(hdd.free()))
			self["hddA"] = StaticText(hdd_str)
		else:
			hdd_str = _("none")
			self["hddA"] = StaticText(_("none"))

		# Construction of fully structured text for AboutOE panels (HDSatelit and other images)
		lines = [
			_("HARDWARE & DISPOZITIV"),
			"  " + _("Receptor") + ": " + receiver_name,
			"  " + _("Procesor") + ": " + cpu_model + " (" + str(cpu_cores) + " " + _("nuclee") + ")",
			"  " + _("Memorie RAM") + ": " + about.formatSize(ram_total) + " (" + _("disponibil") + " " + about.formatSize(ram_available) + ")",
			"  " + _("Stocare flash") + ": " + about.formatSize(storage_total) + " (" + _("liber") + " " + about.formatSize(storage_free) + ", " + _("ocupat") + " " + about.formatSize(storage_used) + ")",
			"",
			_("SISTEM & SOFTWARE"),
			"  " + _("Distribuție") + ": " + image_ver,
		] + ["  %s: %s" % neoficiala for neoficiala in (getattr(about, "textConstructie", lambda: None)(),) if neoficiala] + [
			"  " + _("Versiune Enigma") + ": " + enigma_ver,
			"  " + _("Versiune Kernel") + ": " + kernel_ver,
			"  " + _("Timp funcționare") + ": " + uptime_str,
		]
		if fp_str:
			lines.append("  " + fp_str)
		from Components.HdsJurnalSistem import anuntSpatiuPartajat
		partajat = anuntSpatiuPartajat()
		if partajat:
			lines.append('  ' + partajat)

		lines.append("")
		lines.append(_("TUNERE DETECTATE"))
		if nims:
			for i, nim in enumerate(nims):
				if nim.strip().lower().startswith("tuner"):
					lines.append("  %s" % nim.strip())
				else:
					lines.append("  Tuner %s: %s" % (chr(ord('A') + i), nim.strip()))
		else:
			lines.append("  " + _("Niciun tuner detectat"))

		lines.append("")
		lines.append(_("DISPOZITIVE STOCARE"))
		lines.append("  HDD: " + hdd_str)

		# HDSatelit: list of satellites/cable/terrestrial (satellites.xml/cables.xml/terrestrial.xml) comes from the tuxbox-common
		# package (open source), it is not compiled by us; the source is written here visibly, with the same text as
		# in "About image" (Screens/Information.py, HdsAbout), without names of foreign communities or sites
		lines.append("")
		lines.append(_("SURSA LISTEI DE CANALE"))
		# 0.7.8: satellite list from SatBase (the image file header says so); cable and terrestrial remain from tuxbox-common
		try:
			from Components.HdsSatbaseContributii import sursa_listei, TEXT_LISTA
			lista_satbase = sursa_listei()
		except Exception:
			lista_satbase = None
		if lista_satbase:
			lines.append("  " + _(TEXT_LISTA) + ": " + lista_satbase)
			lines.append("  " + _("Listele de cablu și terestru") + ": " + _("pachetul tuxbox-common (cod deschis, date tehnice publice); licența e la Licențe"))
		else:
			lines.append("  " + _("Lista inițială de sateliți/cablu/terestru (transpondere) provine din"))
			lines.append("  " + _("pachetul tuxbox-common (cod deschis, date tehnice publice); licența e la Licențe"))

		clean_lines = []
		for line in lines:
			if isinstance(line, str):
				clean_lines.append("".join(c for c in line if (ord(c) < 0xD800 or ord(c) > 0xDFFF) and (ord(c) >= 32 or c in "\n\t")))
			else:
				clean_lines.append(str(line or ""))

		full_about_text = "\n".join(clean_lines)
		self["AboutScrollLabel"] = ScrollLabel(full_about_text)
		try:
			from Components import HdsProcesor
			self.procesorVii = HdsProcesor.InformatiiVii(self, nume_text="AboutScrollLabel", numai_temperaturi=True)
			self["AboutScrollLabel"].setText(self.procesorVii.text(clean_lines, []))
		except Exception as e:
			print("[About] temperaturile: %r" % (e,))
		self["HintText"] = StaticText(_("Folosește săgețile Sus / Jos pentru derulare. Apasă OK sau Ieșire pentru a închide."))

		self["key_red"] = StaticText(_("Închide"))
		self["key_green"] = StaticText(_("Traduceri"))

		self["actions"] = ActionMap(["SetupActions", "ColorActions", "DirectionActions"], 
			{
				"cancel": self.close,
				"ok": self.close,
				"red": self.close,
				"green": self.showTranslationInfo,
				"up": self.scrollUp,
				"down": self.scrollDown,
				"pageUp": self.scrollPageUp,
				"pageDown": self.scrollPageDown,
			}, -1)

	def scrollUp(self):
		self["AboutScrollLabel"].pageUp()

	def scrollDown(self):
		self["AboutScrollLabel"].pageDown()

	def scrollPageUp(self):
		self["AboutScrollLabel"].pageUp()

	def scrollPageDown(self):
		self["AboutScrollLabel"].pageDown()

	def showTranslationInfo(self):
		self.session.open(TranslationInfo)

def _translationName(value):
	value = value.strip()
	name = value.split("<", 1)[0].strip()
	if name.casefold() in ("", "none", "automatically generated"):
		return ""
	if name.casefold().startswith("mailto:"):
		return ""
	if "://" in name and not any(c.isspace() for c in name):
		return ""
	if "@" in name and not any(c.isspace() for c in name):
		return ""
	return value


def getTranslationInfo():
	from Components.Language import language
	romanian = language.getLanguage().replace("-", "_").split("_", 1)[0].lower() == "ro"
	# TRANSLATORS: Credits shown in the translation screen, up to six lines.
	info = _("TRANSLATOR_INFO")
	if not info.strip() or info == "TRANSLATOR_INFO":
		info = _("Localizare și optimizare pentru limba română:\nHD Satelit (https://hdsatelit.com)") if romanian else "HD Satelit"

	# The empty gettext key is the catalog header; keep it out of xgettext.
	header_key = ""
	infomap = {}
	for line in _(header_key).split("\n"):
		key, separator, value = line.partition(":")
		if separator:
			infomap[key.strip()] = value.strip()
	translator_name = (_translationName(infomap.get("Language-Team", "")) or
		_translationName(infomap.get("Last-Translator", "")))
	if not translator_name:
		translator_name = _("Echipa HD Satelit") if romanian else "HD Satelit"
	return info, translator_name


class TranslationInfo(Screen):
	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Translation"))
		info, translator_name = getTranslationInfo()
		self["TranslationInfo"] = StaticText(info)

		self["TranslatorName"] = StaticText(translator_name)
		self["key_red"] = StaticText(_("Închide"))

		self["actions"] = ActionMap(["SetupActions", "ColorActions"], 
			{
				"cancel": self.close,
				"ok": self.close,
				"red": self.close,
			})
