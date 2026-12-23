# Modified by moneasoftware.com and hdsatelit.com, 2026
from .Wizard import wizardManager
from Components.config import config, ConfigBoolean, configfile
from Screens.HdsStartWizard import HdsStartWizard

config.misc.firstrun = ConfigBoolean(default = True)
# HDSatelit: config.misc.startwizard (shownimconfig, doservicescan) has been removed. It was only
# read by data/startwizard.xml, the old guide left orphaned after the switch to HdsStartWizard; that file was
# removed in the same batch, so the settings no longer had anyone to query them.
config.misc.languageselected = ConfigBoolean(default = False)

# HD Satelit first-run wizard (Screens/HdsStartWizard.py), in two pages: configuration
# (language, chosen based on the country detected at startup, and resolution), then image presentation; at the end it
# sets config.misc.firstrun=False and opens the main menu. Evaluated at startup based on the current value of firstrun.
wizardManager.registerWizard(HdsStartWizard, config.misc.firstrun, priority = 10)


