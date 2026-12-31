# HD Satelit (BRZ2012A, 20.12.2026): hd51.conf pulls enigma2-plugin-systemplugins-vfdcontrol on MACHINEBUILD bre2ze4k
# (WWIO BRE2ZE 4K front VFD: clock and channel number); on machine hd51 this recipe (F3LEDControl) provides it.
# The OE-Alliance recipe uses AUTOREV; pinned to the main branch head of 12.09.2026 so the build does not depend on
# the remote at parse time (same reason as the libnss-llmnr pin, FIN1412A).
SRCREV = "4c8836f7ed1fbb953f342038f11cb770c6a8b37c"
