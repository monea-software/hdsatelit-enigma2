# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Optional TMDS bandwidth guard. Only applied output fields can trigger it."""
import re


def N_(text):
	return text


KEY = "hdmi_bandwidth"
ATTR = "hds_hdmi_bandwidth"
LABEL = N_("Protect HDR colour depth on HDMI")
_control = None
_state = {"status": "unknown", "reason": "no applied HDMI output data"}


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def field(text, name):
	match = re.search(r"(?:^|[|\n]| {2,})[^\S\n]*" + re.escape(name) + r"\s*:[^\S\n]*([^|\n]*?)(?=\s+[A-Za-z][A-Za-z0-9_()\[\]]+\s*:|[|\n]|$)", text or "", re.M)
	return match[1].strip() if match else ""


def applied(app, video):
	link = field(app, "TMDSMode").upper()
	clock, bits = field(video, "PixelClk"), field(video, "OutBitDepth")
	color = field(video, "OutColorSpace").lower()
	try:
		clock = int(clock)
		bits = int(re.fullmatch(r"0?(8|10|12|16)\s+Bit", bits)[1])
	except (ValueError, TypeError):
		return dict(status="unknown", reason="missing applied pixel clock or output depth")
	if not 10000 <= clock <= 2400000 or color not in ("rgb", "ycbcr444", "ycbcr422", "ycbcr420"):
		return dict(status="unknown", reason="unrecognized applied output")
	result = dict(clock_khz=clock, bits=bits, color=color, link=link)
	if link not in ("HDMI1.4", "HDMI2.0"):
		return dict(result, status="unknown", reason="TMDS not confirmed; FRL uses different limits")
	# 4:2:2 is packed at a fixed TMDS character rate up to 12 bits.
	rate = clock if color == "ycbcr422" else clock * bits / 8.0 / (2 if color == "ycbcr420" else 1)
	hdr = field(video, "HdrEotfType").upper()
	timing = field(video, "VideoTiming").lower()
	target = bool(re.search(r"2160p(?:50|59|60)\b", timing))
	result.update(tmds_khz=rate, hdr=hdr, status="ok", reason="within TMDS limit")
	if target and hdr in ("SMPTE_ST_2084", "SMPTE_ST2084", "HDR10", "HLG", "ARIB_STD_B67") and bits >= 10 and rate > 600000:
		result.update(status="over", reason="HDR output exceeds 600 MHz TMDS")
	return result


def initConfig():
	from Components.config import config, ConfigYesNo
	if ATTR not in config.av.dict():
		element = ConfigYesNo(default=False)
		setattr(config.av, ATTR, element)
		element.addNotifier(changed, initial_call=False)


def changed(*args):
	if _control and _control.timer:
		_control.timer.start(50, True)


def elements():
	from Components.config import config
	return [(KEY, LABEL, getattr(config.av, ATTR))] if hasattr(config.av, ATTR) else []


def state():
	return dict(_state)


def sinkAllows(sink, video, target):
	if field(sink, "CapIsValid") != "YES" or target.lower() not in field(sink, "ColorSpace").lower():
		return False
	if target == "ycbcr420":
		vic = re.search(r"VIC\s*=\s*(\d+)", field(video, "CurrentFormat"))
		return bool(vic and vic[1] in (field(sink, "YCbCr420[Also]") + " " + field(sink, "YCbCr420[Olny]")).split())
	return True


class Controller:
	def __init__(self, output, enabled, read, notify):
		self.output, self.enabled, self.read, self.notify = output, enabled, read, notify
		self.pending, self.changed, self.attempted = None, None, set()
		self.timer = None

	def step(self):
		global _state
		from Components.HdsVideoContinut import Controller as ContentController
		try:
			if not self.enabled() and not self.pending and not self.changed:
				return
			# The explicit 4K transport option owns new colour requests while enabled.
			from Components import HdsHdmi4kStabil
			if not self.pending and HdsHdmi4kStabil.ownsTransport():
				return
			if self.changed and not self.enabled():
				old, written = self.changed
				if self.read(self.output.root + "hdmi_colorspace") == written:
					if not self.output.write("hdmi_colorspace", old):
						self.notify(_t("The driver refused the previous HDMI colour setting. Restore the confirmed video mode from Video settings. :)"))
				self.changed = None
				self.pending = None
				return
			if ContentController.busy(self) and not self.pending:
				return
			video = self.read("/proc/msp/hdmi0_vo")
			_state = applied(self.read("/proc/msp/hdmi0"), video)
			if self.pending:
				old, target, tries = self.pending
				current = self.read(self.output.root + "hdmi_colorspace")
				if self.changed and current in self.output.choices.get("colorspace", ()) and current not in (old, self.changed[1]):
					self.pending = None
					self.changed = None
					return
				if _state.get("color") == target and _state["status"] == "ok" and _state.get("bits", 0) >= self.initialBits and _state.get("hdr") == self.initialHdr:
					self.pending = None
					self.notify(_t("HDMI now uses %s to keep HDR colour depth within the link bandwidth.") % target)
				elif tries >= 3 or not self.enabled():
					restored = self.output.write("hdmi_colorspace", old)
					self.changed = None
					self.pending = None
					self.notify(_t("The HDMI colour change was not confirmed. The previous setting was requested again. You can try 2160p30 in Video settings. :)") if restored else _t("The driver refused the previous HDMI colour setting. Restore the confirmed video mode from Video settings. :)"))
				else:
					self.pending = (old, target, tries + 1)
				return
			if not self.enabled() or _state["status"] != "over":
				return
			fingerprint = tuple(sorted(_state.items()))
			if fingerprint in self.attempted:
				return
			if len(self.attempted) >= 64:
				self.attempted.clear()
			self.attempted.add(fingerprint)
			choices = self.output.choices.get("colorspace", ())
			old = self.read(self.output.root + "hdmi_colorspace")
			# Do not infer a writable control from a read-only MSP report.
			aliases = (("ycbcr420", ("420", "yuv420", "ycbcr420")), ("ycbcr422", ("422", "yuv422", "ycbcr422")))
			sink = self.read("/proc/msp/hdmi0_sink")
			for target, names in aliases:
				choice = next((name for name in choices if name.lower() in names), None)
				if choice and old in choices and sinkAllows(sink, video, target):
					if self.output.write("hdmi_colorspace", choice):
						self.pending = (old, target, 0)
						self.initialHdr = _state["hdr"]
						self.initialBits = _state["bits"]
						self.changed = (old, choice)
						self.notify(_t("2160p HDR exceeds the HDMI TMDS bandwidth at this colour depth. Trying %s; the previous setting returns if the driver does not confirm it.") % target)
						return
			self.notify(_t("2160p HDR exceeds the HDMI TMDS bandwidth at this colour depth. This driver has no confirmed 4:2:0 or 4:2:2 control. Select 2160p30 in Video settings to keep HDR colour depth. :)"))
			print("[HdsHdmiBanda] %s" % _state)
		except Exception as error:
			print("[HdsHdmiBanda] %s" % type(error).__name__)
		finally:
			if self.timer and (self.enabled() or self.pending or self.changed):
				self.timer.start(2000, True)


def start(session, output):
	global _control
	if _control is not None:
		return
	from Components.config import config
	from Components import VideoOutput
	from enigma import eTimer
	from Tools import Notifications
	from Screens.MessageBox import MessageBox
	def notify(text):
		Notifications.AddNotification(MessageBox, text, type=MessageBox.TYPE_INFO, timeout=15)
	_control = Controller(output, lambda: getattr(config.av, ATTR).value, VideoOutput.readText, notify)
	_control.session = session
	_control.timer = eTimer()
	_control.timer.callback.append(_control.step)
	if _control.enabled():
		_control.timer.start(4000, True)
