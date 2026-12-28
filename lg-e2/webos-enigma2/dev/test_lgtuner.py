# SPDX-License-Identifier: GPL-2.0-only
"""test_lgtuner.py WORK [ANSWER.json]: the lists made from the channels of the television's own tuner, and the reason said when a receiver of the house has no free tuner. On the PC,
without a television. The cable fields are those of a real answer (55UR78003LK, 28.12.2026); that television had no satellite channel, so the satellite ones here are SUPPOSED from the
same fields (channelMode, satelliteName). WORK holds retea.py; ANSWER.json: a real answer of ssap://tv/getChannelList."""
import importlib.util
import json
import os
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
bad = 0


def check(what, is_, wanted):
	global bad
	bad += is_ != wanted
	print("ok    " if is_ == wanted else "NOT OK", what, "" if is_ == wanted else "\n   is     %r\n   wanted %r" % (is_, wanted))


def module(name, **more):
	m = sys.modules[name] = types.ModuleType(name)
	m.__dict__.update(more)
	return m


def load(name, path, package=""):
	spec = importlib.util.spec_from_file_location((package + "." if package else "") + name, path)
	m = importlib.util.module_from_spec(spec)
	sys.modules[spec.name] = m
	spec.loader.exec_module(m)
	return m


T = load("lgtuner", HERE / "lgtuner.py")


def channel(n, name, mode="Cable", sat=" ", **more):
	c = {"channelId": "id%d" % n, "channelName": name, "channelMode": mode, "satelliteName": sat, "ONID": 1, "TSID": 0x400 + n, "SVCID": 0x2800 + n, "Radio": False, "HDTV": False}
	c.update(more)
	return c


for name, place in (("ASTRA 19.2E", 192), ("Astra 1 (19.2\u00b0E)", 192), ("HOTBIRD 13E", 130), ("Hot Bird", 130), ("THOR 0.8W", 3592), ("HISPASAT 30W", 3300), ("ASTRA 28.2 E", 282),
		("My dish", None), (" ", None), ("TURKSAT 42.0E", 420)):
	check("the place of %r" % name, T.satellite({"satelliteName": name})[0], place)
check("reference of a satellite channel", T.reference(channel(1, "ZDF HD", "Satellite", "ASTRA 19.2E"))[0], "4097:0:19:2801:401:1:C00000:0:0:0:tv%3a//id1:ZDF HD")
check("reference of a cable channel", T.reference(channel(1, "TVR 1"))[0], "4097:0:1:2801:401:1:FFFF0000:0:0:0:tv%3a//id1:TVR 1")

cable = [channel(1, "TVR 1"), channel(2, "Radio 1", Radio=True)]
sky = [channel(3, "ZDF HD", "Satellite", "ASTRA 19.2E"), channel(4, "RAI 1", "Satellite", "HOTBIRD 13E"), channel(5, "KiKA", "Satellite", "ASTRA 19.2E"), channel(6, "WELT", "Satellite", "My dish"),
	channel(7, "Off", "Satellite", "ASTRA 19.2E", skipped=True)]
check("the lists", [(f, t.split("\n")[0], t.count("#SERVICE")) for f, t in T.lists(cable + sky)], [("userbouquet.hds_lg_tuner_cable.tv", "#NAME TV tuner: cable", 1),
	("userbouquet.hds_lg_tuner_cable.radio", "#NAME TV tuner: cable", 1), ("userbouquet.hds_lg_tuner_satellite_192.tv", "#NAME TV tuner: ASTRA 19.2E", 2),
	("userbouquet.hds_lg_tuner_satellite_130.tv", "#NAME TV tuner: HOTBIRD 13E", 1), ("userbouquet.hds_lg_tuner_satellite_mydish.tv", "#NAME TV tuner: My dish", 1)])

with tempfile.TemporaryDirectory() as d:
	for ext in ("tv", "radio"):
		Path(d, "bouquets." + ext).write_text('#NAME x\n#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.favourites.%s" ORDER BY bouquet\n' % ext, encoding="utf-8")

	def names(ext="tv"):
		return [x.split('"')[1].split(".")[1].replace("hds_lg_tuner_", "") for x in Path(d, "bouquets." + ext).read_text().splitlines() if '"' in x]
	both = {"Cable": 2, "Satellite": 4, "Terrestrial": 0}
	check("first time", (T.store(cable + sky, d, both), names(), names("radio")), (True, ["favourites", "cable", "satellite_192", "satellite_130", "satellite_mydish"], ["favourites", "cable"]))
	check("nothing new", T.store(cable + sky, d, both), False)
	check("the television is on satellite: cable stays", (T.store(sky, d, both), names()), (False, ["favourites", "cable", "satellite_192", "satellite_130", "satellite_mydish"]))
	check("on cable: the satellites stay", (T.store(cable, d, both), names()), (False, ["favourites", "cable", "satellite_192", "satellite_130", "satellite_mydish"]))
	check("a satellite taken out", (T.store(cable + sky[1:2], d, both), names()), (True, ["favourites", "cable", "satellite_130"]))
	check("no satellite channel any more", (T.store(cable, d, {"Cable": 2, "Satellite": 0, "Terrestrial": 0}), names()), (True, ["favourites", "cable"]))

if len(sys.argv) > 2:
	a = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
	found = T.lists(a["channelList"])
	print("      the real answer: counted", T.counted(a), "lists", [(f.split("tuner_")[1], t.count("#SERVICE")) for f, t in found])
	check("the real answer", sum(t.count("#SERVICE") for _f, t in found), sum(T.counted(a).values()))
lang = ["en"]
module("Components")
module("Components.Language", language=types.SimpleNamespace(getLanguage=lambda: lang[0]))
t = T.Tuner.__new__(T.Tuner)
t.busy, t.last = False, ""
for state, row in (({}, "Press OK to bring its channels here"), ({"channels": 232}, "232 channels"), ({"channels": 232, "counts": {"Cable": 232, "Satellite": 0, "Terrestrial": 0}},
		"cable 232; satellite: search it first in the settings of the TV"), ({"channels": 9, "counts": {"Cable": 2, "Satellite": 7}}, "cable 2, satellite 7")):
	t.state = state
	check("its row %s" % state, t.row()[2], row)

# a receiver of the house without a free tuner
REFUSED = "refused"
E = module("Components.HdsEcranNegru", FARA_SEMNAL="none", F_TUNER="tuner")
module("Components.HdsTunerRezerva", textDiagnostic=lambda code: REFUSED if code in (400, 503) else "other")
sys.modules["Components"].HdsEcranNegru, sys.modules["Components"].HdsTunerRezerva = E, sys.modules["Components.HdsTunerRezerva"]
module("hds")
sys.modules["hds"].__path__ = []
import builtins  # noqa: E402
builtins._ = lambda s: s
W = load("webos", HERE / "webos.py", "hds")
R = load("retea", os.path.join(sys.argv[1], "retea.py"), "hds")
sys.modules["hds"].retea = R
R._ = W.words
GENERAL = "Receptorul nu trimite canalul. Verifică pe receptor dacă se vede canalul."
state = {"inStandby": "false", "isRecording": "false", "currservice_serviceref": "1:0:19:2889:40F:1:C00000:0:0:0:", "currservice_station": "ARD alpha HD"}
box = {"tuners": [{"name": "Tuner A", "type": "DVB-T2"}, {"name": "Tuner B", "type": "DVB-S2X"}]}
DISNEY, SAME = "1:0:1:701:5:85:C00000:0:0:0:", "1:0:19:2890:40F:1:C00000:0:0:0:"
keys, moved, timers = [], [], []


class Timer(object):
	def __init__(self):
		self.callback = []

	def start(self, ms, once):
		timers.append(self.callback[0])


module("enigma", eActionMap=types.SimpleNamespace(getInstance=lambda: types.SimpleNamespace(bindAction=lambda context, priority, f: keys.append(f))), eTimer=Timer)
again = []
bar = types.SimpleNamespace(hdsEcranNegru=types.SimpleNamespace(vizibil=True, faFapta=again.append))
module("Screens")
module("Screens.InfoBar", InfoBar=types.SimpleNamespace(instance=bar))
real_cauza = R.cauza
R.leaga.retea = types.SimpleNamespace(ales={"ip": "10.0.0.2"}, fir=lambda work, done: done(work()))
R.cere = lambda web, path: moved.append((web, path))
for language, wanted in (("en", "The tuner of the receiver is busy with ARD alpha HD, on another frequency. GREEN moves"), ("ro", "Tunerul receptorului e ocupat cu ARD alpha HD, de pe altă frecvență. VERDE mută")):
	lang[0], motive, R.cauza = language, [""], real_cauza
	E._verdict = lambda code, d, *a, **k: {"text": (W.words(GENERAL) if not motive[0] else "the reason of retea.py") + "\nmore", "fapta": {"id": "retea_reia"}}
	session = types.SimpleNamespace(current_dialog=bar)
	W.busy(session)
	green, d = keys[-1], {"rezerva": REFUSED, "ref": DISNEY}

	def said(d=d):
		return E._verdict("none", d)["text"].split("\n")[0]
	check(language + ": at first, before the receiver answered", (said(), green(399, 0)), (W.words("Receptorul nu are acum niciun tuner liber pentru canalul acesta. Alege alt receptor sau încearcă mai târziu."), 0))
	check(language + ": what retea.py finds", R.cauza(state, {}, box, DISNEY), "")
	check(language + ": the reason and the choice", said().startswith(wanted), True)
	check(language + ": another key, and the key going up", (green(400, 0), green(399, 1), moved), (0, 0, []))
	check(language + ": GREEN moves the receiver, once", (green(399, 0), green(399, 0), moved), (1, 0, [("10.0.0.2", "/web/zap?sRef=1%3A0%3A1%3A701%3A5%3A85%3AC00000%3A0%3A0%3A0%3A")]))
	timers.pop()()
	check(language + ": then the channel is tried again", again.pop(), "retea_reia")
	moved.clear()
	said()
	session.current_dialog = object()
	check(language + ": another window is open: the key is not ours", green(399, 0), 0)
	session.current_dialog = bar
	R.cauza(dict(state, isRecording="true"), {}, box, DISNEY)
	check(language + ": it records: said, not offered", (("records" in said() or "înregistrează" in said()), green(399, 0), moved), (True, 0, []))
	R.cauza(state, {}, box, SAME)
	check(language + ": the same frequency is another matter", ("ARD" in said(), green(399, 0)), (False, 0))
	check(language + ": the stream broke, not refused", said({"rezerva": "other", "ref": DISNEY}), W.words(GENERAL))
	motive[0] = "standby"
	check(language + ": a reason that was found stays", (said(), green(399, 0)), ("the reason of retea.py", 0))
print("not ok:", bad)
sys.exit(bool(bad))
