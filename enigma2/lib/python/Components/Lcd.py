# Modified by moneasoftware.com and hdsatelit.com, 2026
from .config import config, ConfigSubsection, ConfigSlider, ConfigYesNo, ConfigNothing
from enigma import eDBoxLCD
from Components.SystemInfo import SystemInfo

class LCD:
	def __init__(self):
		pass

	def setBright(self, value):
		value *= 255
		value //= 10
		if value > 255:
			value = 255
		eDBoxLCD.getInstance().setLCDBrightness(value)

	def setContrast(self, value):
		value *= 63
		value //= 20
		if value > 63:
			value = 63
		eDBoxLCD.getInstance().setLCDContrast(value)

	def setInverted(self, value):
		if value:
			value = 255
		eDBoxLCD.getInstance().setInverted(value)

	def isOled(self):
		return eDBoxLCD.getInstance().isOled()

# Dream color display (DM900/DM920) is considered OLED by the driver, but at 1/10 (25/255) the standby clock is not visible:
# there, standby brightness starts from the factory at 6/10 (TODO 23.11 16:30, 24.11 01:45). The value set by the user
# remains (a changed setting is written to settings).
STANDBY_DREAM = 6
MODELE_DREAM = ("dm900", "dm920")


def _modelDream():
	try:
		from boxbranding import getMachineBuild
		return getMachineBuild().lower() in MODELE_DREAM
	except Exception:
		return False


def leaveStandby():
	config.lcd.bright.apply()

def standbyCounterChanged(configElement):
	from Screens.Standby import inStandby
	inStandby.onClose.append(leaveStandby)
	config.lcd.standby.apply()

def InitLcd():
	detected = eDBoxLCD.getInstance().detected()
	SystemInfo["Display"] = detected
	config.lcd = ConfigSubsection();
	if detected:
		def setLCDbright(configElement):
			# Only automatic image application yields light. The
			# LCD.setBright API remains available to the plugin that uses it.
			from Components.HdsAfisajCompat import permite
			if permite("lumina"):
				ilcd.setBright(configElement.value);

		def setLCDcontrast(configElement):
			from Components.HdsAfisajCompat import permite
			if permite("lcd"):
				ilcd.setContrast(configElement.value);

		def setLCDinverted(configElement):
			from Components.HdsAfisajCompat import permite
			if permite("lcd"):
				ilcd.setInverted(configElement.value);

		standby_default = 0

		ilcd = LCD()

		if not ilcd.isOled():
			config.lcd.contrast = ConfigSlider(default=5, limits=(0, 20))
			config.lcd.contrast.addNotifier(setLCDcontrast);
		else:
			config.lcd.contrast = ConfigNothing()
			standby_default = 1
		if _modelDream():
			standby_default = STANDBY_DREAM

		config.lcd.standby = ConfigSlider(default=standby_default, limits=(0, 10))
		config.lcd.standby.addNotifier(setLCDbright);
		config.lcd.standby.apply = lambda : setLCDbright(config.lcd.standby)

		config.lcd.bright = ConfigSlider(default=5, limits=(0, 10))
		config.lcd.bright.addNotifier(setLCDbright);
		config.lcd.bright.apply = lambda : setLCDbright(config.lcd.bright)
		config.lcd.bright.callNotifiersOnSaveAndCancel = True

		config.lcd.invert = ConfigYesNo(default=False)
		config.lcd.invert.addNotifier(setLCDinverted);
	else:
		def doNothing():
			pass
		config.lcd.contrast = ConfigNothing()
		config.lcd.bright = ConfigNothing()
		config.lcd.standby = ConfigNothing()
		config.lcd.bright.apply = lambda : doNothing()
		config.lcd.standby.apply = lambda : doNothing()

	config.misc.standbyCounter.addNotifier(standbyCounterChanged, initial_call = False)

