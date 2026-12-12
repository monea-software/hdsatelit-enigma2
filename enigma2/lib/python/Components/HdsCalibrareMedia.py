# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Validated local calibration media and 5 ms output delay adjustment."""
import os
import re
import tempfile
from Components.HdsCalibrare import N_, PATTERNS

ASSETS = "/usr/share/enigma2/hds-calibration"
# The package keeps every signal xz-compressed (70 MiB of video becomes about 5 MiB in the image);
# the files being played are decompressed here and reused; only the KEEP most recently used stay in RAM
# (the receiver screen and the web page may show different tests at the same time).
CACHE = "/tmp/hds-calibration"
KEEP = 3
VIDEO_ALIAS = {key:"rgb-"+key for key, title, help in PATTERNS if key!="pixels"}
NATIVE_HELP = {
	"ramp": N_("An 8-bit RGB ramp on the video layer. Look for bands or a colour tint. Use the HDR test for PQ output."),
	"black": N_("RGB levels 0 to 32 on the video layer. Distinguish dark steps without making black grey. Use Video PLUGE to check levels below video black."),
	"white": N_("RGB levels 223 to 255 on the video layer. Keep bright steps distinct. Use Video black and white clipping to check levels above video white."),
	"resolution": N_("Alternating lines at 1, 2, 3, 4, 6 and 8 coded video pixels. The file matches the current output dimensions. Look for blurred lines, ringing and false colours."),
	"checker": N_("One coded video pixel per square, matching the current output dimensions. Disable overscan and scaling on the display to judge individual pixels."),
}
MEDIA = (
	("smpte", N_("SMPTE colour bars"), N_("Native video-plane colour bars. Adjust the display while retaining all visible patches.")),
	("pluge", N_("Video PLUGE"), N_("Video luma levels 8, 12, 16, 20 and 24. With limited-range video, 16 is black; 8 and 12 should disappear into black, while 20 and 24 remain visible.")),
	("clipping", N_("Video black and white clipping"), N_("Top: luma 227, 231, 235, 239 and 243. Bottom: 8, 12, 16, 20 and 24. Video white is 235 and black is 16; display processing can clip the outer steps.")),
	("motion", N_("Motion and judder"), N_("A bar moves at half a screen width per second. Look for uneven movement, trails and dropped frames. The file matches the current output size and refresh rate.")),
	("lipsync-pcm", N_("PCM audio/video synchronisation"), N_("The light pulse and 10 ms tone start together in the video. LEFT/RIGHT changes PCM output delay by 5 ms. Press GREEN to save the setting or YELLOW to reset the delay to zero. Positive delay makes audio later.")),
	("lipsync-bitstream", N_("Bitstream audio/video synchronisation"), N_("The light pulse and AC-3 tone start together in the video. Select bitstream in the audio output settings to test passthrough. LEFT/RIGHT changes bitstream delay by 5 ms. Press GREEN to save the setting or YELLOW to reset the delay to zero.")),
	("hdr", N_("HDR10 luminance steps"), N_("PQ grey steps: 50, 100, 200, 400, 600, 1000, 2000 and 4000 nits. Check that the display enters HDR mode. Tone mapping and peak brightness require display measurements; the browser preview is not an HDR reference.")),
)


def outputMode(output=None):
	if output is None:
		from Components import VideoOutput
		output = VideoOutput.videoOutput
	reader = getattr(output, "read", None)
	if callable(reader):
		mode = reader("videomode")
	elif output:
		from Components import VideoOutput
		mode = VideoOutput.readText(os.path.join(output.root, "videomode"))
	else:
		mode = ""
	if not mode:
		from Components import VideoOutput
		element = VideoOutput.configElement("hds_videomode")
		mode = element.value if element else ""
	if mode == "pal":return 720, 576, 50
	if mode == "ntsc":return 720, 480, 60
	match = re.fullmatch(r"(480|576|720|1080|2160)[ip](24|25|30|50|60)?", mode.strip())
	if not match:return None
	height = int(match[1]);width = {480:720,576:720,720:1280,1080:1920,2160:3840}[height]
	return width, height, int(match[2] or (50 if height==576 else 60))


def _isFile(path):
	return os.path.isfile(path) and not os.path.islink(path)


def mediaName(key, output=None):
	key = VIDEO_ALIAS.get(key, key)
	if key not in [x[0] for x in MEDIA]+list(VIDEO_ALIAS.values()):return None
	mode = outputMode(output)
	if not mode or (key=="hdr" and mode[1]<1080):return None
	extension = ".mkv" if key=="lipsync-pcm" else ".mp4"
	return "%s_%dx%d_%d%s" % ((key,)+mode+(extension,))


def mediaAvailable(key, output=None, root=ASSETS):
	"""True when the signal for the current output exists, plain or compressed, without decompressing it."""
	name = mediaName(key, output)
	if not name:return False
	path = os.path.join(root, name)
	return _isFile(path) or _isFile(path+".xz")


def _prune(folder, current, keep=KEEP):
	"""Keep current and the most recently used copies, keep in total; remove the rest."""
	copies = []
	for name in os.listdir(folder):
		path = os.path.join(folder, name)
		if path!=current and not name.startswith(".") and os.path.isfile(path) and not os.path.islink(path):
			copies.append((os.stat(path).st_mtime, path))
	for stamp, path in sorted(copies, reverse=True)[max(keep-1, 0):]:
		try:os.unlink(path)
		except OSError:pass


def unpack(packed, folder, name, keep=KEEP):
	"""Decompress packed into folder (atomic). The copy carries the inode and size of the packed file in its name
	(package files share one reproducible time, but opkg writes a new inode on every install), so a new package
	version is decompressed again; the copy's own time marks the last use. Return the copy or None."""
	try:
		info = os.stat(packed)
		if os.path.islink(folder):os.unlink(folder)
		if not os.path.isdir(folder):os.makedirs(folder, 0o755)
		target = os.path.join(folder, "%d-%d-%s" % (info.st_ino, info.st_size, name))
		if _isFile(target) and os.path.getsize(target)>0:
			os.utime(target, None)
			_prune(folder, target, keep)
			return target
		import lzma
		fd, temporary = tempfile.mkstemp(prefix=".unpack-", dir=folder)
		try:
			with os.fdopen(fd, "wb") as stream, lzma.open(packed, "rb") as source:
				while True:
					block = source.read(65536)
					if not block:break
					stream.write(block)
			os.chmod(temporary, 0o644)
			os.replace(temporary, target)
		except BaseException:
			try:os.unlink(temporary)
			except OSError:pass
			raise
		_prune(folder, target, keep)
		return target
	except Exception:
		return None


def mediaPath(key, output=None, root=ASSETS, cache=CACHE):
	name = mediaName(key, output)
	if not name:return None
	path = os.path.join(root, name)
	if _isFile(path):return path
	if _isFile(path+".xz"):return unpack(path+".xz", cache, name)
	return None


def delayState(config=None, root="/proc/stb/audio"):
	if config is None:
		from Components.config import config
	return {kind: {"available": os.path.exists(os.path.join(root, node)), "value": int(getattr(config.av, attr).value)}
		for kind, node, attr in (("pcm", "audio_delay_pcm", "generalPCMdelay"),
			("bitstream", "audio_delay_bitstream", "generalAC3delay"))}


def setDelay(session, kind, value, save=False, config=None, configfile=None, root="/proc/stb/audio", allowStopped=False):
	if kind not in ("pcm", "bitstream") or isinstance(value, bool):return False
	try:value = int(str(value))
	except (ValueError, TypeError):return False
	if not -1000 <= value <= 1000 or value%5:return False
	if config is None:
		from Components.config import config
	if not delayState(config, root)[kind]["available"]:return False
	service = session.nav.getCurrentService() if session else None
	delay = service.audioDelay() if service else None
	if delay is None and not allowStopped:return False
	attr = "generalPCMdelay" if kind=="pcm" else "generalAC3delay"
	get = (delay.getPCMDelay if kind=="pcm" else delay.getAC3Delay) if delay else lambda:0
	apply = (delay.setPCMDelay if kind=="pcm" else delay.setAC3Delay) if delay else lambda value:None
	element = getattr(config.av, attr);previous = element.value
	previousSaved = getattr(element, "saved_value", None)
	channel = get()
	if channel == -1:channel = 0
	try:
		element.value = value
		apply(channel)  # Native service adds the new global value; keep its per-channel offset.
		if save:
			element.save()
			if configfile is None:
				from Components.config import configfile
			configfile.save()
		return True
	except Exception:
		element.value = previous
		if save:element.saved_value = previousSaved
		try:apply(channel)
		except Exception:pass
		return False


def savedDelays():
	from Components.config import config
	return {kind:getattr(getattr(config.av, attr), "saved_value", None)
		for kind, attr in (("pcm", "generalPCMdelay"), ("bitstream", "generalAC3delay"))}
