# -*- coding: utf-8 -*-
# Copyright (C) 2026-2027 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# The technical description of the board sent once by beta testers: what it holds, what never gets into it, its size.
import gzip
import importlib.util
import json
import os
import tempfile
import unittest

AICI = os.path.dirname(os.path.abspath(__file__))
COMP = os.path.join(AICI, "..", "..", "lib", "python", "Components")
spec = importlib.util.spec_from_file_location("profil", os.path.join(COMP, "HdsProfilTehnic.py"))
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)


class Profil(unittest.TestCase):
	def setUp(self):
		self.t = tempfile.TemporaryDirectory()
		self.r = self.t.name
		for c, v in {
			"proc/cmdline": "console=ttyAMA0 mac=00:11:22:aa:bb:cc androidboot.serialno=SECRET1 mem=1G ip=192.0.2.9",
			"proc/cpuinfo": "processor : 0\nSerial : SECRET2\nHardware : bigfish",
			"proc/iomem": "f8b00000-f8b00fff : uart",
			"proc/device-tree/compatible": "hisilicon,hi3798mv200\0",
			"proc/device-tree/serial-number": "SECRET3\0",
			"proc/device-tree/soc/ethernet/local-mac-address": "\x01\x02\x03\x04\x05\x06",
			"proc/device-tree/soc/uart/reg": "\x00\x00\x00\x10",
			"proc/stb/video/alpha": "255", "proc/stb/audio/ac3": "downmix", "proc/stb/audio/ac3_choices": "downmix passthrough",
			"proc/stb/ca/key": "SECRET4", "proc/stb/ca/key_choices": "SECRET5", "proc/stb/info/model": "viper4k", "proc/stb/info/sn": "SECRET6",
			"var/log/dmesg": "[0.1] Booting\n[2.0] usb 1-1: SerialNumber: SECRET7\n[9.0] wlan0: authenticate SECRET8\n[3.0] eth 00:11:22:33:44:55 up",
		}.items():
			p = os.path.join(self.r, c)
			os.makedirs(os.path.dirname(p), exist_ok=True)
			with open(p, "wb") as f:
				f.write(v.encode("latin-1"))
		with gzip.open(os.path.join(self.r, "proc/config.gz"), "wt") as f:
			f.write("# comment\nCONFIG_ARM=y\nCONFIG_HZ=250\n")

	def tearDown(self):
		self.t.cleanup()

	def test_ce_cuprinde(self):
		d = P.culege(self.r, cu_jurnal=True)
		self.assertEqual(d["config"], "ARM=y\nHZ=250")
		self.assertEqual(d["dt"]["/:compatible"], "hisilicon,hi3798mv200")
		self.assertEqual(d["dt"]["/soc/uart:reg"], "0x00000010")
		self.assertEqual(d["stb_valori"]["audio/ac3"], ["downmix", "downmix passthrough"])
		self.assertIn("video/alpha", d["stb"])
		self.assertNotIn("video/alpha", d["stb_valori"])
		self.assertIn("Booting", d["pornire"])
		self.assertEqual(d["lipsa"], [])

	def test_nimic_personal(self):
		t = json.dumps(P.culege(self.r, cu_jurnal=True))
		for x in ("SECRET", "00:11:22", "192.168", "010203040506"):
			self.assertNotIn(x, t)

	def test_parole_si_adrese_lungi(self):
		t = P.curata("password=TEST_SECRET wifi.psk: abcd1234 x fe80::1a2b:3c4d 2001:db8:1:2:3:4:5:6 user=ion")
		for x in ("TEST_SECRET", "abcd1234", "fe80", "2001:db8", "ion"):
			self.assertNotIn(x, t)
		for x in ("f8b00000-f8b00fff : /soc/amba/uart@0xf8b00000", "13:    12345   GIC  61 Level  uart", "[    1.23] mmc0: 8-bit", "00:12:30"):
			self.assertEqual(P.curata(x), x)

	def test_mesajele_pornirii_numai_cu_jurnale_bifate(self):
		self.assertNotIn("pornire", P.culege(self.r))

	def test_receptor_fara_nimic(self):
		with tempfile.TemporaryDirectory() as gol:
			d = P.culege(gol)
		self.assertEqual((d["dt"], d["stb"], d["lipsa"]), ({}, [], ["config"]))

	def test_limita_de_marime(self):
		d = P.incape({"lipsa": [], "config": os.urandom(200000).hex(), "stb": ["a"]}, 50000)
		self.assertEqual(d, {"lipsa": ["config"], "stb": ["a"]})

	def test_o_data_pe_model_si_versiune(self):
		semn = P.datorat({}, "viper4kv20", "0.8.3+git1")
		self.assertIsNone(P.datorat({"profil_tehnic": semn}, "viper4kv20", "0.8.3+git2"))
		self.assertTrue(P.datorat({"profil_tehnic": semn}, "viper4kv20", "0.8.4"))
		self.assertIsNone(P.datorat({}, "", "0.8.3"))

	def test_legatura_din_beta(self):
		with open(os.path.join(COMP, "HdsBetaTester.py"), encoding="utf-8") as f:
			s = f.read()
		self.assertIn('"receptor_suma", "profil_tehnic"', s)
		self.assertIn('.get("jurnale")))', s)


if __name__ == "__main__":
	unittest.main()
