# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Opt-in 4K50/60 transport for HiSilicon, checked against the connected sink.

Driver requests are not proof of the wire format. Two stable samples precede a
write; the applied output must confirm it. Failed requests are rolled back once
and are not retried until the mode, EDID or connection changes.
"""
import os
import re


def N_(text):
	return text


KEY = "hdmi_4k_stabil"
ATTR = "hds_hdmi_4k_stabil"
LABEL = N_("Legătură HDMI redusă la 4K 50/60 Hz")
DESCRIPTION = N_("Încearcă 4:2:0 la 8 biți numai dacă televizorul și driverul acceptă. Poate reduce finețea culorilor, inclusiv în HDR. Nu schimbă rezoluția. Cu Nu păstrezi comportamentul obișnuit.")
_control = None


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def enabled():
	from Components import VideoOutput as V
	el = V.configElement(ATTR)
	return bool(el is not None and el.value)


def offered(output):
	from Components import VideoOutput as V
	info = os.path.join(os.path.dirname(os.path.normpath(output.root)), "info")
	return not output.simulation and V.chipsetHisilicon(info) and any(
		str(value).lower() in ("420", "yuv420", "ycbcr420") for value in output.choices.get("colorspace", ()))


def initConfig():
	from Components import VideoOutput as V
	from Components.config import config, ConfigYesNo
	if V.configElement(ATTR) is None:
		el = ConfigYesNo(default=False)
		setattr(config.av, ATTR, el)
		el.addNotifier(changed, initial_call=False)


def elements(output):
	from Components import VideoOutput as V
	el = V.configElement(ATTR)
	return [(KEY, LABEL, el)] if el is not None and offered(output) else []


def changed(*args):
	if _control and _control.timer:
		_control.failed = None
		_control.sample, _control.stable = None, 0
		_control.timer.start(100, True)


def ownsTransport():
	return bool(_control and _control.active() and _control.written)


def plan(output, sink, video):
	"""Only VIC-specific 4:2:0 support is sufficient; generic YCbCr is not."""
	from Components.HdsHdmiBanda import field
	if field(sink, "CapIsValid").upper() != "YES":
		return None
	timing = field(video, "VideoTiming").lower()
	if not re.search(r"(?:3840[*x])?2160p(?:50|59|60)\b", timing):
		return None
	vic = re.search(r"VIC\s*=\s*(\d+)", field(video, "CurrentFormat"))
	# CTA UHD VICs 96/97 are 3840x2160 at 50/60 Hz, not 4096-wide modes.
	if not vic or vic[1] not in ("96", "97", "106", "107"):
		return None
	allowed = (field(sink, "YCbCr420[Also]") + " " + field(sink, "YCbCr420[Olny]") +
		" " + field(sink, "YCbCr420[Only]")).split()
	if vic[1] not in allowed or "ycbcr420" not in field(sink, "ColorSpace").lower():
		return None
	color = next((v for v in output.choices.get("colorspace", ())
		if v.lower() in ("420", "yuv420", "ycbcr420")), None)
	if not color:
		return None
	depth = next((v for v in output.choices.get("colordepth", ())
		if v.lower() in ("8", "8bit", "8bits")), None)
	# A board without a depth control is usable only when it already sends 8 bits.
	if depth is None and not re.fullmatch(r"0?8\s+Bit", field(video, "OutBitDepth")):
		return None
	return {"hdmi_colorspace": color, **({"hdmi_colordepth": depth} if depth else {})}


class Controller:
	def __init__(self, output, read, active=enabled, blocked=None, log=None):
		self.output, self.read, self.active = output, read, active
		self.blocked = blocked or (lambda: False)
		self.log = log or self.journal
		self.timer = None
		self.previous, self.written = {}, {}
		self.owner = None
		self.sample = None
		self.stable = 0
		self.pending = 0
		self.failed = None
		self.said = None
		self.connection = 0
		self.disconnected = False


	@staticmethod
	def journal(text):
		from Components import HdsJurnal
		HdsJurnal.info("hdmi", "4k-stabil", text)


	def say(self, text):
		if text != self.said:
			self.log(text)
			self.said = text


	def restore(self):
		ok = True
		# Restore only fields we still own, never overwrite a later manual change.
		for name, value in tuple(self.written.items()):
			if self.read(self.output.root + name) == value:
				if not self.output.write(name, self.previous[name]):
					ok = False
		if ok:
			self.previous, self.written, self.owner = {}, {}, None
			self.pending = 0
		return ok


	def step(self):
		from Components import VideoOutput as V
		from Components.HdsHdmiBanda import field
		from Components.HdsHdmiDate import evenimente
		try:
			if self.blocked():
				return
			if not self.active():
				if self.written:
					self.say(_t("HDMI 4K: revenire la setările de dinainte.") if self.restore() else
						_t("HDMI 4K: driverul a refuzat revenirea; o reîncerc."))
				return
			app = self.read("/proc/msp/hdmi0")
			sink = self.read("/proc/msp/hdmi0_sink")
			video = self.read("/proc/msp/hdmi0_vo")
			if field(app, "HotPlug") != "YES" or field(app, "Rsen") != "YES" or field(sink, "CapIsValid") != "YES":
				self.sample, self.stable = None, 0
				if not self.disconnected:
					self.connection += 1
				self.disconnected = True
				return
			self.disconnected = False
			# Include capabilities even when an older driver omits the raw EDID dump.
			sinkkey = (V.edidKey(sink), field(sink, "ColorSpace"), field(sink, "YCbCr420[Also]"),
				field(sink, "YCbCr420[Olny]"), field(sink, "YCbCr420[Only]"))
			counts = evenimente(app)
			key = (sinkkey, field(video, "VideoTiming"), field(video, "CurrentFormat"),
				tuple(counts.get(n) for n in ("HPD", "UnHPD", "RsenCon", "RsenDis")), self.connection)
			target = plan(self.output, sink, video)
			if self.written and (self.owner != key or not target):
				if not self.restore():
					self.say(_t("HDMI 4K: driverul a refuzat revenirea; o reîncerc."))
					return
				self.sample, self.stable = None, 0
			if not target:
				self.say(_t("HDMI 4K: nu există o combinație 4:2:0 la 8 biți confirmată de televizor și driver."))
				return
			if self.written:
				if any(self.read(self.output.root + n) != v for n, v in self.written.items()):
					# A readback mismatch can also be an ignored write. Do not retry
					# this connection indefinitely or undo a later manual choice.
					self.failed = key
					if not self.restore():
						return
					self.sample, self.stable = None, 0
					return
				elif field(video, "OutColorSpace").lower() in ("ycbcr420", "yuv420") and \
					re.fullmatch(r"0?8\s+Bit", field(video, "OutBitDepth")):
					self.pending = 0
					self.say(_t("HDMI 4K: ieșire 4:2:0 la 8 biți confirmată de driver."))
					return
				elif self.pending >= 3:
					self.failed = key
					self.say(_t("HDMI 4K: ieșirea cerută nu s-a confirmat; revin la setările de dinainte."))
					self.restore()
					return
				else:
					self.pending += 1
					return
			if self.failed == key:
				return
			from Components import HdsHdmiBanda
			if HdsHdmiBanda._control and HdsHdmiBanda._control.pending:
				return
			self.stable = self.stable + 1 if self.sample == key else 1
			self.sample = key
			if self.stable < 2:
				return
			if field(video, "OutColorSpace").lower() in ("ycbcr420", "yuv420") and \
				re.fullmatch(r"0?8\s+Bit", field(video, "OutBitDepth")):
				return
			previous = {name: self.read(self.output.root + name) for name in target}
			choices = {"hdmi_colorspace": "colorspace", "hdmi_colordepth": "colordepth"}
			if any(value not in self.output.choices.get(choices[name], ()) for name, value in previous.items()):
				return
			self.previous, self.owner = previous, key
			# Lower the transport load before requesting a different depth.
			for name, value in target.items():
				if previous[name] != value:
					if not self.output.write(name, value):
						self.failed = key
						self.restore()
						return
					self.written[name] = value
			self.pending = 1
			self.say(_t("HDMI 4K: cer 4:2:0 la 8 biți; aștept confirmarea ieșirii."))
		except Exception as error:
			print("[HdsHdmi4kStabil] %s" % type(error).__name__)
		finally:
			if self.timer and (self.active() or self.written):
				self.timer.start(2000, True)


def start(session, output):
	global _control
	if _control is not None or not offered(output):
		return
	from Components import VideoOutput as V
	from Components.HdsVideoContinut import Controller as Content
	from enigma import eTimer
	_control = Controller(output, V.readText, blocked=lambda: Content.busy(_control))
	_control.session = session
	_control.timer = eTimer()
	_control.timer.callback.append(_control.step)
	if enabled():
		_control.timer.start(4000, True)
