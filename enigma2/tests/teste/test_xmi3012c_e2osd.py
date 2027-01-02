# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""XMI3012C: the Amlogic boxes on the mainline kernel (X96 mini). Run: python -m unittest tests/teste/test_xmi3012c_e2osd.py
(HDS_PY = another lib/python folder, for the counter-proof on the version before the repair).

The driver (e2osd of meson-drm) is played here as its source says: videomode_50hz/60hz/24hz are only kept, HDMI changes at a
write of videomode, and videomode reads back the mode on HDMI."""
import importlib.util
import os
import shutil
import sys
import tempfile
import types
import unittest

PY = os.environ.get("HDS_PY") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "lib", "python")
MODES = "480i 576i 480p 576p 720p50 720p 1080i50 1080i 1080p24 1080p25 1080p30 1080p50 1080p 2160p24 2160p25 2160p30 2160p50 2160p"


def load(name):
	"""a module of lib/python/Components alone, with the little of the interface it asks for at import"""
	for full in ("Components", "Components.config", "Components.SystemInfo"):
		if full not in sys.modules:
			sys.modules[full] = types.ModuleType(full)
	sys.modules["Components"].__path__ = [os.path.join(PY, "Components")]
	conf = sys.modules["Components.config"]
	if not hasattr(conf, "config"):
		conf.config = types.SimpleNamespace(av=types.SimpleNamespace(content=types.SimpleNamespace(items={})))
		conf.ConfigSelection = conf.ConfigYesNo = type("ConfigSelection", (), {})
		sys.modules["Components.SystemInfo"].SystemInfo = {}
	import builtins
	if not hasattr(builtins, "_"):
		builtins._ = lambda text: text
	spec = importlib.util.spec_from_file_location("Components." + name, os.path.join(PY, "Components", name + ".py"))
	module = importlib.util.module_from_spec(spec)
	sys.modules["Components." + name] = module
	spec.loader.exec_module(module)
	return module


class Box:
	"""/proc/stb of a receiver in a folder"""

	def __init__(self, chipset, model):
		self.root = tempfile.mkdtemp()
		self.video = os.path.join(self.root, "proc/stb/video/")
		os.makedirs(self.video)
		os.makedirs(os.path.join(self.root, "proc/stb/info"))
		for name, text in (("info/chipset", chipset), ("info/model", model), ("info/boxtype", model), ("video/videomode", "720p"),
				("video/videomode_choices", MODES), ("video/videomode_edid", MODES), ("video/videomode_preferred", "1080p50"),
				("video/videomode_50hz", "720p"), ("video/videomode_60hz", "720p"), ("video/videomode_24hz", "720p")):
			if text is not None:
				with open(os.path.join(self.root, "proc/stb", name), "w") as f:
					f.write(text + "\n")
		self.order = []

	def read(self, name):
		with open(self.video + name) as f:
			return f.read().strip()

	def close(self):
		shutil.rmtree(self.root)


class E2osd(unittest.TestCase):
	def output(self, chipset="S905X", model="amlgxlsd"):
		box = Box(chipset, model)
		self.addCleanup(box.close)
		V = load("VideoOutput")
		out = V.VideoOutput(box.video)
		direct = out.write

		def write(name, value):
			box.order.append(name)
			return direct(name, value)
		out.write = write
		return V, out, box

	def test_the_chosen_mode_reaches_hdmi(self):
		for chipset in ("S905X", "S905", "S905W", "S912"):
			V, out, box = self.output(chipset)
			self.assertTrue(out.apply({"videomode": "1080p50", "rate_by_channel": False}))
			self.assertEqual(box.read("videomode"), "1080p50")
			# the driver takes the rate files into account only when they come before videomode
			self.assertEqual(box.order, ["videomode_50hz", "videomode_60hz", "videomode_24hz", "videomode"])

	def test_rate_by_channel_starts_at_50_hz(self):
		V, out, box = self.output()
		self.assertTrue(out.apply({"videomode": "1080p50", "rate_by_channel": True}))
		self.assertEqual([box.read("videomode" + x) for x in ("", "_50hz", "_60hz", "_24hz")], ["1080p50", "1080p50", "1080p", "1080p24"])

	def test_a_mode_the_driver_refuses_is_said(self):
		V, out, box = self.output()
		direct = out.write
		out.write = lambda name, value: False if name == "videomode" else direct(name, value)
		self.assertFalse(out.apply({"videomode": "2160p50", "rate_by_channel": False}))
		self.assertFalse(out.lastModeReached)

	def test_other_receivers_as_before(self):
		for chipset, model in (("3798mv200", "sf8008"), ("S905X3", "gtcombo"), ("S905X4", "gtx"), (None, "dreamone"), ("s922x", "dreamtwo")):
			V, out, box = self.output(chipset, model)
			out.apply({"videomode": "1080p50", "rate_by_channel": False})
			self.assertNotIn("videomode", box.order, model)

	def test_the_real_mode_is_shown(self):
		box = Box("S905X", "amlgxlsd")
		self.addCleanup(box.close)
		load("HdsHdmiDate")
		O = load("HdsStareOsd")
		for name in ("videomode_50hz", "videomode_60hz", "videomode_24hz"):
			with open(box.video + name, "w") as f:
				f.write("1080p50\n")
		self.assertEqual(O.modRaportat(O.citeste(box.root)), "720p")       # on HDMI; 1080p50 is only asked for
		other = Box("bcm7251s", "hd51")
		self.addCleanup(other.close)
		for name in ("videomode_50hz", "videomode_60hz", "videomode_24hz"):
			with open(other.video + name, "w") as f:
				f.write("1080p50\n")
		self.assertEqual(O.modRaportat(O.citeste(other.root)), "1080p50")  # as before


class Chip(unittest.TestCase):
	def about(self, files):
		module = load("About")
		a = module.About()
		a._readFile = lambda path: files.get(path, "")
		return a

	def test_one_name_at_every_start(self):
		tree = {"/proc/device-tree/compatible": "amlogic,p281\0amlogic,s905w\0amlogic,meson-gxl\0", "/sys/devices/soc0/soc_id": "GXL (S905W)",
			"/proc/cpuinfo": "processor\t: 0\nprocessor\t: 1\n"}
		first = self.about(tree)                                             # the start without /proc/stb
		second = self.about(dict(tree, **{"/proc/stb/info/chipset": "S905X"}))
		self.assertEqual(first.getChipset(), "Amlogic S905W (GXL)")
		self.assertEqual(second.getChipset(), "Amlogic S905W (GXL)")
		self.assertEqual(second.getCPUInfo(), ("Amlogic S905W (GXL)", 2))

	def test_the_family(self):
		for soc, name in (("GXL (S905X)", "Amlogic S905X (GXL)"), ("GXM (S912)", "Amlogic S912 (GXM)"), ("GXBB (S905)", "Amlogic S905 (GXBB)"),
				("GXL (S905M2)", "Amlogic S905M2 (GXL)")):
			self.assertEqual(self.about({"/proc/device-tree/compatible": "x\0amlogic,meson-gxl\0", "/sys/devices/soc0/soc_id": soc}).getChipset(), name)

	def test_other_receivers_as_before(self):
		self.assertEqual(self.about({"/proc/stb/info/chipset": "3798mv200"}).getChipset(), "HiSilicon Hi3798MV200 (15000 DMIPS)")
		self.assertEqual(self.about({"/proc/device-tree/compatible": "hk1,hk1box\0", "/sys/devices/soc0/soc_id": "SM1 (S905X3)"}).getChipset(),
			"Amlogic S905X3 (SM1)")


if __name__ == "__main__":
	unittest.main()
