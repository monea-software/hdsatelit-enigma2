# Modified by moneasoftware.com and hdsatelit.com, 2026
from .config import config, ConfigSelection, ConfigSubsection, ConfigOnOff, ConfigText, ConfigYesNo
from Components.Timezones import timezones
from Components.Language import language
from Components.Keyboard import keyboard

def InitSetupDevices():
	
	def timezoneNotifier(configElement):
		timezones.activateTimezone(configElement.index)
		
	config.timezone = ConfigSubsection();
	config.timezone.val = ConfigSelection(default = timezones.getDefaultTimezone(), choices = timezones.getTimezoneList())
	config.timezone.val.addNotifier(timezoneNotifier)
	# No = time zone chosen by the user (Date and time screen or web page /clock): it no longer changes via internet.
	config.timezone.automat = ConfigYesNo(default = True)


	def keyboardNotifier(configElement):
		keyboard.activateKeyboardMap(configElement.index)

	config.keyboard = ConfigSubsection();
	config.keyboard.keymap = ConfigSelection(default = keyboard.getDefaultKeyboardMap(), choices = keyboard.getKeyboardMaplist())
	config.keyboard.keymap.addNotifier(keyboardNotifier)

	def languageNotifier(configElement):
		language.activateLanguage(configElement.value)
	
	config.osd = ConfigSubsection()
	# Before the first wizard, use English unless a language was saved already.
	config.osd.language = ConfigText(default = "en_EN");
	from Components.HdsLimbiFeed import initConfig as initLimbiFeed
	initLimbiFeed()
	language.getLanguageList()
	# assistant language at first boot after country (Components/HdsLimbaTara.py): here, when the row from settings has just
	# been read (before HdsCopieSetari.fixeaza_setari, which writes it at every boot); at the first boot without a language chosen
	# by the user, the country is searched on a thread, without delaying the boot
	try:
		from Components import HdsLimbaTara
		HdsLimbaTara.laPornire(config.osd.language)
	except Exception as e:
		print("[SetupDevices] limba dupa tara: %r" % (e,))
	config.osd.language.addNotifier(languageNotifier)

	# Time zone via internet (Components/HdsFusTara.py): only as long as the user has not chosen it; after language, so that
	# at first boot it uses the same server response; on a thread, without delaying boot.
	try:
		from Components import HdsFusTara
		HdsFusTara.laPornire()
	except Exception as e:
		print("[SetupDevices] fusul dupa internet: %r" % (e,))

	# Antenna location via internet (Components/HdsLoculInternet.py, LOC2): only as long as the user has not chosen the location themselves;
	# after time zone, to use the same server response; on a thread, the location is written on the enigma2 thread after boot.
	try:
		from Components import HdsLoculInternet
		HdsLoculInternet.laPornire()
	except Exception as e:
		print("[SetupDevices] locul dupa internet: %r" % (e,))

	# Font size (Screens/FontSetup.py, config.osd.fontscale) is set from boot, before the first screen:
	# skin.parseFont uses it for every built screen; without this call, the saved value was seen only after
	# Save in its screen. config.osd has just been remade, so the element is made here from the saved value.
	try:
		from Screens.FontSetup import aplicaScalareFonturi
		aplicaScalareFonturi()
	except Exception as e:
		print("[SetupDevices] marimea fonturilor nu s-a putut pune: %r" % (e,))

	config.parental = ConfigSubsection();
	config.parental.lock = ConfigOnOff(default = False)
	config.parental.setuplock = ConfigOnOff(default = False)

	config.expert = ConfigSubsection();
	config.expert.satpos = ConfigOnOff(default = True)
	config.expert.fastzap = ConfigOnOff(default = True)
	config.expert.skipconfirm = ConfigOnOff(default = False)
	config.expert.hideerrors = ConfigOnOff(default = False)
	config.expert.autoinfo = ConfigOnOff(default = True)
