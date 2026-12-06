# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Validated local calibration media and 5 ms output delay adjustment."""
import os
import re
import tempfile
import threading
from Components.HdsCalibrare import N_, PATTERNS

ASSETS = "/usr/share/enigma2/hds-calibration"
PACKAGE = "hds-calibration-assets"
INSTALL_HELP = N_("Lipsesc semnale video. ALBASTRU: instalează semnalele de calibrare din feed.")

# Only the reactor owns these maps. The disk lock is acquired exclusively by workers.
_mediaState = {}
_mediaPending = {}
_mediaGeneration = 0
_mediaDisk = threading.Lock()
_installPending = None
_diskPaths = {}
_mediaValidation = (0, set())
_mediaRevision = 0


def invalidateMedia():
	global _mediaGeneration
	_mediaGeneration += 1
	_mediaState.clear()


def _memoryOnly(root):
	return root == ASSETS and threading.current_thread() is threading.main_thread()


def _stateKey(output=None):
	return outputMode(output)


def requestMedia(callback=None, key=None, output=None):
	"""Coalesce reads; deliver a frozen result on the reactor, never wait for the disk there.

	The caller receives a cancellation function. Cancellation affects this subscriber only.
	"""
	from twisted.internet.threads import deferToThread
	mode = _stateKey(output)
	epoch = _mediaGeneration
	identity = (epoch, mode, key)
	ticket = [callback]
	def cancel():ticket[0] = None
	if identity in _mediaPending:
		_mediaPending[identity].append(ticket)
		return cancel
	_mediaPending[identity] = [ticket]
	revision = [0]
	# Capture output on the UI; the worker never consults native output/configuration objects.
	class Output:
		def read(self, name):
			if not mode:return ""
			return "%dp%d" % (mode[1], mode[2])
	def read():
		global _mediaRevision
		with _mediaDisk:
			_mediaRevision += 1
			revision[0] = _mediaRevision
			if not mode:return {"available": {}, "paths": {}, "key": key, "path": None, "stamp": revision[0], "valid": set()}
			roots = assetRoots(ASSETS)
			available = {}
			for item in list(VIDEO_ALIAS) + [p[0] for p in MEDIA]:
				name = mediaName(item, Output())
				available[item] = bool(name) and any(_isFile(os.path.join(r, name)) or
					_isFile(os.path.join(r, name) + ".xz") for r in roots)
			path = mediaPath(key, Output()) if key else None
			if path and not path.startswith(CACHE + os.sep):path = _stagePlain(path)
			# Validate prior RAM copies on the worker; unpack/prune may have removed one.
			previous = _diskPaths.get((epoch, mode), {})
			paths = {k:p for k,p in previous.items() if p and _isFile(p)}
			if key:paths[key] = path
			_diskPaths[(epoch, mode)] = paths
			while len(_diskPaths) > 4:_diskPaths.pop(next(iter(_diskPaths)))
			valid = {p for values in _diskPaths.values() for p in values.values() if p and _isFile(p)}
			return {"available": available, "paths": paths, "key": key, "path": path, "stamp": revision[0], "valid": valid}
	def ready(result):
		global _mediaValidation
		listeners = _mediaPending.pop(identity, [])
		if epoch != _mediaGeneration:return
		if result["stamp"] >= _mediaValidation[0]:_mediaValidation = (result["stamp"], result.get("valid", set()))
		valid = _mediaValidation[1]
		for old in _mediaState.values():
			old["paths"] = {k:p for k,p in old.get("paths", {}).items() if p in valid}
		result["paths"] = {k:p for k,p in result.get("paths", {}).items() if p in valid}
		if result.get("path") not in valid:result["path"] = None
		if result["stamp"] >= _mediaState.get(mode, {}).get("stamp", 0):_mediaState[mode] = result
		while len(_mediaState) > 4:_mediaState.pop(next(iter(_mediaState)))
		for listener in listeners:
			if listener[0]:listener[0](result)
	def failed(error):ready({"available": {}, "paths": {}, "key": key, "path": None, "stamp": revision[0]})
	deferToThread(read).addCallbacks(ready, failed)
	return cancel


def _stagePlain(path):
	"""Serve the browser/decoder from RAM, including externally installed plain files."""
	import shutil
	info = os.stat(path)
	os.makedirs(CACHE, exist_ok=True)
	name = "%d-%d-%d-%s" % (info.st_ino, info.st_size, info.st_mtime_ns, os.path.basename(path))
	target = os.path.join(CACHE, name)
	if not _isFile(target):
		fd, temporary = tempfile.mkstemp(prefix=".copy-", dir=CACHE)
		try:
			with os.fdopen(fd, "wb") as dest, open(path, "rb") as source:shutil.copyfileobj(source, dest)
			os.replace(temporary, target)
		finally:
			if os.path.exists(temporary):os.unlink(temporary)
	os.utime(target, None)
	_prune(CACHE, target)
	return target


def _t(text):
	try:return _(text)
	except NameError:return text


def _stick():
	from Components import HdsAplicatiiStick
	return HdsAplicatiiStick


def placePlan(catalog, plan, packages):
	"""Use the application storage policy, without creating anything before confirmation."""
	S = _stick()
	rad = getattr(catalog, "radacina", None) or "/"
	need = sum(max(p.marime_instalat, p.marime * 3, 1048576) for p in packages)
	try:loc, error = installLocation(need, rad)
	except (OSError, UnicodeError, ValueError):
		return None, (_t("Nu s-a putut verifica locul pentru semnalele de calibrare. Încearcă din nou."), "rau")
	if error:return None, (error, "rau")
	plan["calibrare_loc"] = {"nevoie": need, "unde": loc["unde"], "punct": loc["punct"],
		"identitate": loc.get("identitate")}
	plan["catalog_calibrare"] = catalog
	plan["repornire"] = False
	if loc["unde"] == S.STICK:
		plan["argumente"].insert(1, "--dest=hdsstick")
		for target in plan["tinte"]:target["destinatie"] = S.DEST
		where = _t("Pe disc sau stick: %s. Păstrează-l conectat pentru calibrare.") % loc["punct"]
	else:where = _t("În memoria internă a receptorului.")
	plan["randuri"].append((_t("Locul instalării"), where))
	return plan, None


def installLocation(need, rad="/"):
	S = _stick()
	loc = S.planLoc(need, rad)
	if loc["unde"] == S.STICK:
		if not any(x["punct"] == loc["punct"] and x["liber_mib"] >= loc["trebuie_mib"] + S.REZERVA_STICK_MIB
			for x in S.locuri(rad)):
			return loc, _t("Discul sau stickul pentru calibrare nu este disponibil pentru scriere ori nu mai are loc.")
	elif loc["unde"] != S.INTERN or loc["liber_intern_mib"] < 0:
		return loc, _t("Nu este loc verificat pentru semnalele de calibrare. Eliberează memoria sau conectează un disc ori stick cu sistem de fișiere Linux și cel puțin %d MB liberi, apoi încearcă din nou.") % (loc["trebuie_mib"] + S.REZERVA_STICK_MIB)
	# Refuse malformed identifiers rather than silently selecting a different disk.
	if loc["unde"] == S.STICK:
		point = os.path.join(rad, loc["punct"].lstrip("/"))
		try:info = os.stat(point)
		except FileNotFoundError:info = None
		try:fsid = os.statvfs(point).f_fsid
		except (AttributeError, FileNotFoundError):fsid = None
		idfile = os.path.join(point, S.DOSAR_STICK, "hds", "id")
		try:
			with open(idfile, "rb") as stream:ident = stream.read(65).strip()
		except FileNotFoundError:ident = b""
		if ident and not re.fullmatch(b"[A-Za-z0-9-]{8,64}", ident):
			raise ValueError("invalid storage identifier")
		device = next((d for d, p, fs, opts in S.montari(rad) if p == loc["punct"]), "")
		loc["identitate"] = (device, (info.st_dev, info.st_ino) if info else None, fsid, ident)
	return loc, None


def prepareInstall(plan, rad="/"):
	"""Recheck space and the confirmed destination immediately before opkg."""
	try:
		wanted = plan["calibrare_loc"]
		loc, error = installLocation(wanted["nevoie"], rad)
		if error:return error
		if any(loc[k] != wanted[k] for k in ("unde", "punct")):
			return _t("Locul instalării s-a schimbat. Apasă din nou pe instalarea semnalelor de calibrare.")
		if wanted.get("identitate") != loc.get("identitate"):
			return _t("Locul instalării s-a schimbat. Apasă din nou pe instalarea semnalelor de calibrare.")
		if loc["unde"] == _stick().STICK:
			ok, point = _stick().leaga(loc["punct"], rad)
			if not ok or point != loc["punct"]:
				return _t("Discul sau stickul pentru calibrare nu este disponibil pentru scriere ori nu mai are loc.")
		return None
	except Exception:
		return _t("Nu s-a putut verifica locul pentru semnalele de calibrare. Încearcă din nou.")


def installPlan(refreshed=False):
	from Components import HdsExtensiiLucru as L
	catalog = L.incarcaCatalog()
	p = catalog.pachete.get(PACKAGE)
	if p is None and not refreshed:return None, None
	if p is None or not p.se_poate_instala:
		return None, (_t("Semnalele de calibrare nu sunt disponibile în lista feedului. Actualizează lista din Extensii și încearcă din nou."), "rau")
	return L.planInstalare(catalog, p)


def requestInstallPlan(callback, refreshed=False):
	global _installPending
	ticket = [callback]
	def cancel():ticket[0] = None
	if _installPending is not None:
		_installPending.append(ticket)
		return cancel
	_installPending = listeners = [ticket]
	def ready(result):
		global _installPending
		_installPending = None
		for listener in listeners:
			if listener[0]:
				plan, error = result
				if plan is not None:
					plan = dict(plan)
					if "calibrare_loc" in plan:plan["calibrare_loc"] = dict(plan["calibrare_loc"])
				listener[0]((plan, error))
	_requestInstallPlan(ready, refreshed, lambda:any(x[0] for x in listeners))
	return cancel


def _requestInstallPlan(callback, refreshed=False, active=lambda:True):
	"""Read package lists off the UI thread; fetch missing lists once, through the common guarded updater."""
	from Components import HdsExtensiiLucru as L
	from twisted.internet.threads import deferToThread
	motive = L.motivOcupat()
	if motive:
		callback((None, motive))
		return
	def ready(result):
		if not active():
			callback((None, None))
			return
		if result != (None, None):
			callback(result)
			return
		motive = L.motivOcupat()
		if motive:
			callback((None, motive))
			return
		from Components.Ipkg import IpkgComponent
		ipkg = IpkgComponent()
		def done(event, value):
			if event == ipkg.EVENT_DONE:
				ipkg.removeCallback(done)
				from twisted.internet import reactor
				reactor.callLater(0, _requestInstallPlan, callback, True, active)
		ipkg.addCallback(done)
		L.pornesteDescarcarea(ipkg=ipkg)
	def failed(error):
		callback((None, (_t("Nu s-a putut citi lista semnalelor de calibrare. Încearcă din nou."), "rau")))
	deferToThread(installPlan, refreshed).addCallbacks(ready, failed)


def assetsMissing():
	if _memoryOnly(ASSETS):
		available = _mediaState.get(_stateKey(), {}).get("available", {})
		return any(not available.get(key, False) for key, title, help in MEDIA)
	roots = assetRoots(ASSETS)
	for key, title, help in MEDIA:
		name = mediaName(key)
		if name and not any(_isFile(os.path.join(root, name)) or _isFile(os.path.join(root, name)+".xz") for root in roots):
			return True
	return False


def installationState():
	from Components import HdsExtensiiLucru as L
	l = L.STARE.get("lucrare")
	if l is None or PACKAGE not in l.plan.get("pachete", []):return None
	return {"busy": l.faza != "gata", "message": l.pas if l.faza != "gata" else
		(l.rezultat or {}).get("stare", ""), "title": (l.rezultat or {}).get("titlu", "")}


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
	if _memoryOnly(root):return _mediaState.get(_stateKey(output), {}).get("available", {}).get(key, False)
	name = mediaName(key, output)
	if not name:return False
	return any(_isFile(os.path.join(folder, name)) or _isFile(os.path.join(folder, name)+".xz") for folder in assetRoots(root))


def assetRoots(root):
	# A shared directory may already exist in flash: the application linker then creates individual symlinks.
	# Read the actual files in the managed destination, retaining the no-file-symlinks rule.
	roots = [root]
	if root == ASSETS:
		try:
			S = _stick()
			if S.gasesteStick() and PACKAGE in S.instalate():
				roots.append(os.path.join("/" + S.RADACINA, ASSETS.lstrip("/")))
		except (ImportError, OSError, UnicodeError, ValueError):pass
	return roots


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
	if _memoryOnly(root):
		state = _mediaState.get(_stateKey(output), {})
		return state.get("paths", {}).get(key)
	name = mediaName(key, output)
	if not name:return None
	for folder in assetRoots(root):
		path = os.path.join(folder, name)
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
