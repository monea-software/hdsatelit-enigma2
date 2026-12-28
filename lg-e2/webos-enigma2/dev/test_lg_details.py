# SPDX-License-Identifier: GPL-2.0-only
"""Run on the PC with the path to receptor/skin/src/tests. No TV access."""
from pathlib import Path
import builtins
import sys
import types
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lgtuner as tv
sys.path.insert(0, sys.argv.pop(1))
builtins._ = lambda msg: msg  # gettext is supplied by Enigma2 on the TV
from pregatire import C, HdsInfo, HdsSignal, Sursa, leaga, pune_limba, scenarii, text, zap

# Broadcast fields reported by the 55UR78003LK. LG's number is independent of the service ID.
ARTE = dict(channelId="7_114_41_0_1019_10302_1", channelName="arte HD", channelMode="Satellite",
            satelliteName="ASTRA 19.2E", channelNumber="41", Frequency=11494, TSID=1019, ONID=1, SVCID=10302)
CAB = dict(channelId="cab", channelName="Cable", channelMode="Cable", channelNumber="2", Frequency=306000,
           TSID=7, ONID=8, SVCID=9)
REF = types.SimpleNamespace(getPath=lambda: Nav.path)
Nav = types.SimpleNamespace(path="", getCurrentlyPlayingServiceReference=lambda: REF)
tv.start.tuner = types.SimpleNamespace(details={})
tv.said(types.SimpleNamespace(nav=Nav))
tv.tr = lambda k: tv.TEXTS[k]["ro"]


class Fields(unittest.TestCase):
    def setUp(self):
        pune_limba("ro")
        tv.start.tuner.details = tv.channel_details([ARTE, CAB])
        self.source = Sursa()
        self.slots = {}
        self.tune(ARTE)
        C.page_start(C.Reader(self.source, None))
        C.page_set(1, [1, 3, 6])

    def tearDown(self):
        for conv, renderer in self.slots.values():
            renderer.disconnectAll()
        C.page_stop()

    def tune(self, channel, audio=None):
        Nav.path = "tv://" + channel["channelId"]
        zap(self.source, scenarii.Scenariu("LG", ref=tv.reference(channel)[0], audio=audio))

    def value(self, spec):
        if spec not in self.slots:
            self.slots[spec] = leaga(HdsSignal if spec.startswith('Quality,') else HdsInfo, spec, self.source)
        return text(self.slots[spec][0]).replace("\u200e", "").replace("\u202a", "").replace("\u202c", "")

    def test_satellite(self):
        self.assertIn("ASTRA 19.2E", self.value("Satellite,P1"))
        self.assertIn("11494 MHz", self.value("TechLeft,Short,Retea,Fit=HdsCond:24:568"))
        self.assertEqual(self.value("Frequency,P1"), "11494 MHz")
        self.assertIn("FRECV", self.value("Label,frequency,Upper,P1,OnS,OnC,OnT"))
        self.assertEqual(self.value("Network,P1"), "10302 / 1019 / 1")
        self.assertEqual(self.value("Label,network,Upper,P1,IfValue=Network"), "SID / TSID / ONID")
        self.assertEqual(self.value("Bitrate,P1,OnIp"), "41")
        self.assertIn("CANAL", self.value("Label,bitrate,Upper,P1,OnIp"))
        self.assertFalse(self.value("Quality,P1,OnDvb"))
        self.assertFalse(self.value("SrFec,P1,OnS"))

    def test_compact_and_pro(self):
        for spec in ["TechLeft,Short,Fit=HdsCond:24:440", "TechLeft,Short,Retea,Fit=HdsCond:24:568"]:
            self.assertIn("11494 MHz", self.value(spec))
        self.assertIn("ASTRA", self.value("Satellite,Fit=HdsBold:28:440"))
        self.assertEqual(self.value("Label,network,Upper,P6"), "")
        C.page_set(3)
        self.assertEqual(self.value("SelAudio,1,6,P3"), tv.tr("tv_tracks"))
        self.assertNotEqual(self.value("Bitrate,P3"), "41")

    def test_packaged_bar(self):
        from Components.Converter.HdsInfo import TYPES
        if "BarLeft" not in TYPES:
            self.skipTest("skin uses TechLeft only")
        spec = "BarLeft,Short,Retea,Fit=HdsCond:24:568"
        self.assertIn("ASTRA 19.2E", self.value(spec))
        self.assertIn("11494 MHz", self.value(spec))
        self.tune(CAB)
        self.assertIn("306 MHz", self.value(spec))
        self.assertNotIn("ASTRA", self.value(spec))
        Nav.path = "https://example.invalid/"
        zap(self.source, scenarii.toate()["iptv"])
        self.assertNotIn("306 MHz", self.value(spec))
        self.tune(ARTE)
        self.assertIn("11494 MHz", self.value(spec))

    def test_partial_and_refresh(self):
        details = tv.channel_details([dict(ARTE, ONID=None, TSID=0, Frequency=0, channelNumber="")])
        tv.start.tuner.details = details
        self.tune(ARTE)
        self.assertEqual(self.value("Label,network,Upper,P1,IfValue=Network"), "SID")
        self.assertEqual(self.value("Network,P1"), "10302")
        self.assertFalse(self.value("Frequency,P1"))
        tv.start.tuner.details = tv.channel_details([ARTE])
        self.source.ev("evUpdatedInfo")
        self.assertEqual(self.value("Frequency,P1"), "11494 MHz")
        self.assertEqual(self.value("Network,P1"), "10302 / 1019 / 1")
        self.assertFalse(tv.channel_details([dict(ARTE, skipped=True)]))

    def test_change_and_hidden_pages(self):
        self.assertEqual(self.value("Frequency,P1"), "11494 MHz")
        self.tune(CAB)
        self.assertEqual(self.value("Frequency,P1"), "306 MHz")
        self.assertNotIn("ASTRA", self.value("Satellite,P1"))
        self.assertEqual(self.value("Network,P1"), "9 / 7 / 8")
        C.page_set(3)
        self.assertEqual(self.value("Frequency,P1"), "")
        self.assertEqual(self.value("Label,network,Upper,P1,IfValue=Network"), "")

    def test_audio(self):
        self.assertEqual(self.value("Audio,P1"), tv.tr("tv_audio"))
        C.page_set(3)
        self.assertEqual(self.value("SelAudio,1,11,P3"), tv.tr("tv_tracks"))
        self.assertFalse(self.value("SelAudio,2,11,P3"))
        self.tune(ARTE, audio=[("AAC", "deu")])
        self.assertIn("AAC", self.value("SelAudio,1,11,P3"))

    def test_unknown_channel_and_missing_data(self):
        self.tune(dict(ARTE, channelId="unknown"))
        self.assertEqual(self.value("Satellite,P1"), tv.tr("name"))
        self.assertFalse(self.value("Label,frequency,Upper,P1,OnS,OnC,OnT"))
        self.assertFalse(self.value("Frequency,P1"))
        self.assertFalse(self.value("Network,P1"))
        self.assertFalse(self.value("Label,bitrate,Upper,P1,OnIp"))

    def test_network_stream_is_unaffected(self):
        self.assertEqual(self.value("Frequency,P1"), "11494 MHz")
        Nav.path = "https://example.invalid/"
        zap(self.source, scenarii.toate()["iptv"])
        self.assertFalse(self.value("Frequency,P1"))
        self.assertNotIn("ASTRA", self.value("Satellite,P1"))
        self.assertTrue(self.value("Satellite,P1"))
        self.assertIn("AAC", self.value("Audio,P1"))
        self.assertTrue(self.value("Label,bitrate,Upper,P1,OnIp"))
        self.assertNotEqual(self.value("Bitrate,P1,OnIp"), "41")

    def test_units(self):
        for sample in [11494, 11494000, 11494000000]:
            self.assertEqual(tv.frequency(dict(ARTE, Frequency=sample)), "11494 MHz")
        for sample in [0, -1, None, "11494?", True, 1744]:
            self.assertEqual(tv.frequency(dict(ARTE, Frequency=sample)), "")
        self.assertEqual(tv.frequency(dict(CAB, Frequency=306250)), "306.25 MHz")
        self.assertEqual(tv.frequency(dict(CAB, channelMode="Terrestrial", Frequency=474000000)), "474 MHz")


if __name__ == "__main__":
    unittest.main()
