# -*- coding: utf-8 -*-
"""E2A2412A: which modules, among those Enigma2 really has loaded, a television does not need, by what they are for, with the size of their code.
  py -3.12 -I ce_nu_trebuie.py MODULES.txt sistem.tar
MODULES.txt: the names of sys.modules, one a line (module.tsv of sitecustomize.py, or R/MEM1712A/modules.txt from a receiver). The size is that of the .pyc
file; in memory the code takes about as much, plus what it builds when it runs."""
import collections
import re
import sys
import tarfile

FELURI = [
	("the board: other images in slots, writing an image, the updates of the receiver", r"HdsPornireMultipla|HdsImagineOnline|HdsActualiz|HdsPazaModel|HdsPornireStick|HdsPornirePC|HdsFlash|MultiBoot|HdsSlot|HdsRepornire|HdsBootlogo|HdsProcesor|HdsVentilator|HdsAlimentare|HdsStandbyTv|HdsAfisaj|HdsLcd|Lcd|FrontpanelLed|HdsCec|HdmiCec|HdsHdmi"),
	("satellite: motor, search of the signal, scan, DiSEqC, DAB on T2", r"HdsMotor|HdsGasireSemnal|ScanerSatelit|Satconfig|ScanSetup|DiseqcTester|Satfinder|HdsAntena|Hds\.DabT2|HdsPozitie|NimManager|HdsTunerB|HdsLimiteTuner|HdsRuteVechi|HdsMis|HdsT2|TuneTest|HdsSatelit"),
	("access modules, CI, their diagnosis", r"HdsModuleAcces|HdsDiagnosticAcces|HdsEcm|HdsCititor|Ci\b|HdsStreamRelay|HdsModule\b|HdsAdaptorModule|HdsCorelare"),
	("remote help, reports, beta testers", r"HdsAsistenta|HdsBetaTester|HdsRapoarte|HdsQrRapoarte|HdsJurnaleTrimise"),
	("the web interface and its server", r"HdsWebControl|^twisted|^zope|^OpenSSL|service_identity|^incremental|^constantly|^automat|^hyperlink|^attr|^cryptography|^asyncio|HdsServerWeb|WebServer"),
	("the receiver as a server for others: tuner, streams, network disks, VPN", r"HdsTunerRetea|HdsTransmisie|HdsStocareRetea|HdsVpn|HdsWireguard|HdsDvbI|HdsServereMedia|HdsDlna|HdsSamba|HdsMontareDiscuri|Harddisk|HdsSwap|HdsNumeLocal|HdsPazaWifi|HdsRetea|Network"),
	("copies of the settings, import from other images, old Python plugins", r"HdsCopieSetari|HdsImportS|HdsImportSetari|HdsPython2|HdsPycCompat|HdsPluginExtern|HdsTemaExterna|HdsEnigmaCompat|HdsConvertoareStraine|HdsEditorCanale"),
	("HbbTV, browser, subtitles by OCR, translation", r"HbbTV|Hbbtv|HdsNavigator|HdsOcr|HdsTraducere|HdsVorbire|HdsDublaj"),
]
nume = [l.split()[0] for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
pyc = {}
with tarfile.open(sys.argv[2]) as t:
	for m in t:
		x = re.match(r"usr/lib/(?:enigma2/python|python3\.\d+(?:/site-packages)?)/(.+)\.pyc$", m.name)
		if x and m.isfile():
			k = re.sub(r"(\.cpython-\d+|\.opt-\d)+$", "", x.group(1).replace("__pycache__/", "")).replace("/", ".")
			pyc.setdefault(re.sub(r"\.__init__$", "", k), m.size)
rand, ale = collections.OrderedDict((f, []) for f, _ in FELURI), []
for m in dict.fromkeys(nume):
	if m in pyc:
		f = next((f for f, r in FELURI if re.search(r, m)), None)
		(rand[f] if f else ale).append((pyc[m], m))
tot = sum(s for v in rand.values() for s, _ in v) + sum(s for s, _ in ale)
print("loaded: %d modules with code, %.1f MB" % (sum(map(len, rand.values())) + len(ale), tot / 2**20))
for f, v in rand.items():
	print("%5.1f MB %4d  %s\n               %s" % (sum(s for s, _ in v) / 2**20, len(v), f, ", ".join("%s %d" % (m.split(".")[-1] if "." in m else m, s >> 10) for s, m in sorted(v, reverse=True)[:9])))
print("%5.1f MB %4d  what remains\n               %s" % (sum(s for s, _ in ale) / 2**20, len(ale), ", ".join("%s %d" % (m.split(".")[-1], s >> 10) for s, m in sorted(ale, reverse=True)[:24])))
