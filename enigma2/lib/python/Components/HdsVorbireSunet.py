# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Passive audio copies for speech. SDK calls run outside the interface process.

No audio-output open/close, decoder commands, or guessed demux routing here.
The service owns any fallback demux reservation and its tuner source.
"""
import os
import queue
import struct
import subprocess
import sys
import threading
import time

HEADER = struct.Struct("<4sIII")
MAX_FRAME = 65536
FIRST_AUDIO_S = 3.0
# SUB1812A: on a clear channel the native PES copy is tried before the decoded copy (that one exists only with a software
# decoder). Right after a zap the PMT or a free demux may come a moment later, so the reservation is asked for this long
# (before: one empty answer ended it and the channel got "no sound" with the PES path never tried).
PES_START_S = 3.0
CRYPT_WAIT_S = 0.5	# the main loop tells within one step (100 ms) whether the channel is scrambled
# SUB1812B: a scrambled channel where the SDK gives no PCM (ZGEMMA H8.2H Plus) and no software decoder gives a decoded copy:
# the sound is taken from the image's local stream (Hds/DabT2/server8001.py, 127.0.0.1:8001/<reference>). That stream is
# an enigma2 recording of the service on the decoder's demux, registered with the access module like any recording, so
# the keys of the channel apply to it (measured on the Plus 18.12: the decoder's sound keeps going while it records); the
# reader keeps only the audio PID (HdsRadioAnaliza.FiltruTs, scrambled packets counted, not passed on).
FLUX_PORT = 8001
PYTHON = "/usr/bin/python3"  # enigma2 embeds Python; sys.executable need not be an interpreter
LIBRARIES = ("/usr/lib/hisilicon/libhi_msp.so", "/usr/lib/libhi_msp.so", "libhi_msp.so")
_sdk_refuzat = False  # a permanent SDK refusal is tried once per interface, not at every zap


class SdkRefuzat(RuntimeError):
	pass


def refuzPermanent(error):
	return (isinstance(error, AttributeError) or str(error) in ("unsupported SDK ABI", "sound SDK unavailable",
		"GetDefaultCastAttr: 0x80130002", "GetDefaultCastAttr: 0x80130006"))


def capture_environment():
	# Old SDK objects request an executable stack. Loading them at process startup is compatible
	# with the new dynamic loader; the interface process keeps its own loader and stack settings.
	env = dict(os.environ)
	for msp in LIBRARIES:
		if not msp.startswith("/") or not os.path.isfile(msp):
			continue
		common = os.path.join(os.path.dirname(msp), "libhi_common.so")
		preload = [common, msp] if os.path.isfile(common) else [msp]
		if env.get("LD_PRELOAD"):
			preload.append(env["LD_PRELOAD"])
		env["LD_PRELOAD"] = ":".join(preload)
		break
	return env


def sdk_capture(output, seconds=None):
	"""Known 32-bit UNF ABI. Only a capture channel on the existing output is owned."""
	import ctypes as C
	if C.sizeof(C.c_void_p) != 4 or sys.byteorder != "little":
		raise RuntimeError("unsupported SDK ABI")

	class Attr(C.Structure):
		_fields_ = [("frames", C.c_uint32), ("samples", C.c_uint32), ("mute", C.c_int32),
			("reserved", C.c_uint32 * 13)]

	class Frame(C.Structure):
		_fields_ = [("bits", C.c_int32), ("interleaved", C.c_int32), ("rate", C.c_uint32),
			("channels", C.c_uint32), ("pts", C.c_uint32), ("pcm", C.c_void_p), ("raw", C.c_void_p),
			("samples", C.c_uint32), ("raw_bytes", C.c_uint32), ("index", C.c_uint32),
			("iec", C.c_uint32), ("reserved", C.c_uint32 * 21)]

	msp = None
	for path in LIBRARIES:
		try:
			msp = C.CDLL(path)
			break
		except OSError:
			pass
	if msp is None:
		raise RuntimeError("sound SDK unavailable")
	functions = {"Init": [], "DeInit": [], "GetDefaultCastAttr": [C.c_int, C.POINTER(Attr)],
		"CreateCast": [C.c_int, C.POINTER(Attr), C.POINTER(C.c_uint32)],
		"SetCastEnable": [C.c_uint32, C.c_int], "DestroyCast": [C.c_uint32],
		"AcquireCastFrame": [C.c_uint32, C.POINTER(Frame), C.c_uint32],
		"ReleaseCastFrame": [C.c_uint32, C.POINTER(Frame)]}
	for name, args in functions.items():
		f = getattr(msp, "HI_UNF_SND_" + name)
		f.argtypes, f.restype = args, C.c_int32

	def call(name, *args):
		code = getattr(msp, "HI_UNF_SND_" + name)(*args)
		if code:
			raise RuntimeError("%s: 0x%08x" % (name, code & 0xffffffff))

	initialized = created = enabled = False
	handle, attr, frame = C.c_uint32(), Attr(), Frame()
	try:
		call("Init")
		initialized = True
		call("GetDefaultCastAttr", 0, C.byref(attr))
		attr.mute = 0
		call("CreateCast", 0, C.byref(attr), C.byref(handle))
		created = True
		call("SetCastEnable", handle, 1)
		enabled = True
		end = time.monotonic() + seconds if seconds else float("inf")
		while time.monotonic() < end:
			code = msp.HI_UNF_SND_AcquireCastFrame(handle, C.byref(frame), 0)
			if code:
				time.sleep(min(0.04, attr.samples / 96000.0))
				continue
			try:
				size = frame.samples * frame.channels * 2
				if (frame.bits != 16 or frame.interleaved != 1 or not 8000 <= frame.rate <= 96000 or
						not 1 <= frame.channels <= 8 or not 0 < size <= MAX_FRAME or not frame.pcm):
					raise RuntimeError("unsupported PCM frame")
				data = C.string_at(frame.pcm, size)
				output.write(HEADER.pack(b"HPCM", frame.rate, frame.channels, size) + data)
				output.flush()
			finally:
				call("ReleaseCastFrame", handle, C.byref(frame))
	finally:
		if enabled:
			msp.HI_UNF_SND_SetCastEnable(handle, 0)
		if created:
			msp.HI_UNF_SND_DestroyCast(handle)
		if initialized:
			msp.HI_UNF_SND_DeInit()


def unpack_frames(buffer):
	"""Incremental framed PCM, bounded before copying or allocating a payload."""
	while len(buffer) >= HEADER.size:
		magic, rate, channels, size = HEADER.unpack_from(buffer)
		if (magic != b"HPCM" or not 8000 <= rate <= 96000 or not 1 <= channels <= 8 or
				not 0 < size <= MAX_FRAME or size % (channels * 2)):
			raise ValueError("invalid PCM capture frame")
		if len(buffer) < HEADER.size + size:
			return
		data = bytes(buffer[HEADER.size:HEADER.size + size])
		del buffer[:HEADER.size + size]
		yield rate, channels, data


class Cititor(object):
	"""PCM first; then, on a clear channel, the service-reserved native PES copy (SUB1812A); then the decoded copy of a
	software decoder; a scrambled channel without PCM has no clear copy (cauza "criptat").

	Service methods are called by feed() on the main loop, never by this thread.
	"""
	def __init__(self, lucrator, demux_factory=None, pcm=True, flux_factory=None, dublaj=False):
		self.lucrator, self.demux_factory, self.pcm = lucrator, demux_factory, pcm
		# PRP2112A (Viper .129, 21.12 08:16-08:19Z: "This is Bloomberg. I had it" over and over, language ro): the PCM
		# copy of the driver is the mix that goes to the TV, the dubbing voice included, so the recogniser heard our own
		# voice and it was translated and read again. With the dubbing on the channel's own stream comes first (PES copy,
		# then the local stream); PCM only when neither works, and silent while the voice is heard.
		self.dublaj = dublaj
		self.flux_factory = flux_factory	# SUB1812B: reader of the local stream, for a scrambled channel (see FLUX_PORT)
		self.intrare = queue.Queue(2)
		self.fir = threading.Thread(target=self._lucru, name="HdsVorbireCopie", daemon=True)
		self.motiv = self.detaliu = self.filtru = ""
		self.octeti = 0
		self.ultim_cadru = 0
		self.alt = False
		self.stage = "pcm"
		self.delegate = None
		# SUB1812A: why there is no sound, for the person ("criptat", "copie_criptata", "paza", "receptor", "format",
		# "ocupat"; "" = unknown)
		self.cauza = ""
		self.criptat = None	# None until the main loop has read sIsCrypted
		self.pes_oprit = False	# the sound guard turned the PES filter on another demux off for this interface
		self._stage_lock = threading.Lock()

	def feed(self, info, pes_permis=True):
		from enigma import iServiceInformation
		from Components.HdsCopieSunet import citeste
		if self.stage == "flux" and self.delegate is not None:
			# the reason is set by _flux at the end, with the cause (the main loop acts on motiv)
			for name in ("filtru", "octeti", "ultim_cadru"):
				setattr(self, name, getattr(self.delegate, name, getattr(self, name)))
		if self.stage == "demux" and self.delegate is not None:
			for name in ("motiv", "detaliu", "filtru", "octeti", "ultim_cadru", "alt", "cauza"):
				setattr(self, name, getattr(self.delegate, name, getattr(self, name)))
		clear = getattr(iServiceInformation, "sIsCrypted", None)
		if clear is not None:
			try:
				self.criptat = info.getInfo(clear) != 0
			except (AttributeError, TypeError, RuntimeError):
				pass
		self.pes_oprit = not pes_permis
		if self.stage in ("rezerva", "pes-nativ"):
			code = getattr(iServiceInformation, "sHdsSpeechCapture",
				getattr(iServiceInformation, "sHdsSpeechDvb", None))
			d = citeste(info, code, self) if pes_permis and code is not None and self.criptat is False else None
			if isinstance(d, dict) and d.get("cedat"):
				self.lucrator.goleste()
				self.stage, self.motiv, self.detaliu = "cedat", "sunet", "audio resource handed to playback or recording"
				self.cauza = "ocupat"
				return
			with self._stage_lock:
				if not demux_rezervat(d, self.lucrator):
					if self.stage == "pes-nativ":
						self.stage = "demux"
					# "rezerva": asked again at the next step until _lucru ends the wait (PES_START_S)
					return
				self.stage, self.filtru, self.alt = "pes-nativ", "PES", True
		elif self.stage == "decriptat":
			code = getattr(iServiceInformation, "sHdsSpeechAudio", None)
			d = citeste(info, code, self) if code is not None else None
		else:
			return
		if isinstance(d, dict):
			if isinstance(d, dict) and (d.get("date") or d.get("salt")):
				from Components import HdsVorbire as V
				if d.get("salt") or self.intrare.full():
					# Invalidate pending recognition before the UI can consume
					# the previous result, even if the audio thread is busy.
					if hasattr(self.lucrator, "goleste"):
						self.lucrator.goleste()
					self.pts_pes, self.pts_pes_la = None, 0.0
					while True:
						try:
							self.intrare.get_nowait()
						except queue.Empty:
							break
					d["salt"] = True
				d["versiune"] = self.lucrator.versiune
				V.puneUltima(self.intrare, d)

	def _pes(self):
		from Components import HdsVorbire as V, HdsRadioAnaliza as A
		pes, cadre = A.Pes(), V.cadreNoi(self.lucrator)
		pachete, reper = V.PacheteAudio(), V.RepereAudio()
		last = time.monotonic()
		last_audio = last
		version = self.lucrator.versiune
		while not self.lucrator.stop.is_set() and not self.motiv:
			try:
				d = self.intrare.get(timeout=0.1)
			except queue.Empty:
				if time.monotonic() - last > 5:
					self.motiv, self.detaliu = "sunet", "native clear audio silent for 5 s"
					return
				continue
			if d.get("versiune", version) != self.lucrator.versiune:
				continue
			if d.get("salt_coada"):
				self.lucrator.goleste()
			if d.get("salt") or version != self.lucrator.versiune:
				pes, cadre = A.Pes(), V.cadreNoi(self.lucrator)
				pachete, reper = V.PacheteAudio(), V.RepereAudio()
				version = self.lucrator.versiune
			data = d.get("date", b"")[:MAX_FRAME]
			if data:
				last = time.monotonic()
				self.octeti += len(data)
				pts = V.ptsDinPes(data)
				if pts is not None:
					self.pts_pes, self.pts_pes_la = pts, last
				for pachet in pachete.adauga(data):
					bucati = cadre.adauga(pes.adauga(pachet), V.ptsAudio(pachet))
					if cadre.salt:
						self.lucrator.goleste()
						version = self.lucrator.versiune
						cadre.salt = False
					for bucata in bucati:
						self.ultim_cadru = last
						last_audio = last
						V.puneUltima(self.lucrator.intrare, reper.bucata(bucata, cadre.total, last, version))
			if time.monotonic() - last_audio > V.faraCadre(self.lucrator):
				self.motiv, self.detaliu, self.cauza = "format", "native clear audio: no complete frames for %d s" % V.faraCadre(
					self.lucrator), "format"
				return

	def _pcm(self):
		from Components import HdsVorbire as V
		import select
		p = subprocess.Popen([PYTHON, os.path.abspath(__file__), "--captura"],
			stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, close_fds=True,
			env=capture_environment())
		buffer, pcm, fmt = bytearray(), bytearray(), None
		pozitie = 0.0
		last = time.monotonic()
		version = self.lucrator.versiune
		try:
			while not self.lucrator.stop.is_set():
				if time.monotonic() - last > FIRST_AUDIO_S:
					raise RuntimeError("PCM capture silent")
				if not select.select([p.stdout], [], [], 0.1)[0]:
					continue
				data = os.read(p.stdout.fileno(), MAX_FRAME)
				if not data:
					code = p.poll()
					if code is None:
						try:
							code = p.wait(timeout=0.2)
						except subprocess.TimeoutExpired:
							pass
					if code == 78:
						raise SdkRefuzat("PCM SDK refused capture until interface restart")
					raise RuntimeError("PCM capture ended (%s)" % code)
				buffer.extend(data)
				for rate, channels, data in unpack_frames(buffer):
					last = time.monotonic()
					self.octeti += len(data)
					self.ultim_cadru = last
					self.filtru = "PCM"
					new = (rate, channels, self.lucrator.versiune)
					if fmt != new:
						pcm.clear()
						pozitie = 0.0
						fmt = new
						version = new[2]
						step = getattr(self.lucrator, "pas_audio", V.BUCATA_S)
						fraze = getattr(self.lucrator, "fraze", False)
						size = int((step if fraze else getattr(self.lucrator, "prima_audio", step)) * rate) * channels * 2
						supra = int(self.lucrator.suprapunere_audio * rate) * channels * 2 if fraze else 0
					if self.dublaj and voceaSeAude():
						data = bytes(len(data))
					pcm.extend(data)
					octeti_s = float(rate * channels * 2)
					while len(pcm) >= size + supra:
						end = last - (len(pcm) - size - supra) / octeti_s
						wav = V.wavPcm(bytes(pcm[:size + supra]), rate, channels)
						if fraze:
							V.puneUltima(self.lucrator.intrare, V.BucataAudio(end, wav, "wav", version, (size + supra) / octeti_s,
								None, "pes", pozitie))
							pozitie += size / octeti_s
						else:
							V.puneUltima(self.lucrator.intrare, (end, wav, "wav", version))
						del pcm[:size]
						size = int(step * rate) * channels * 2
		finally:
			if p.poll() is None:
				p.terminate()
				try:
					p.wait(timeout=1)
				except subprocess.TimeoutExpired:
					p.kill()
					p.wait(timeout=1)
			p.stdout.close()
			self.filtru = ""

	def _flux(self, ultima=True):
		"""SUB1812B: the sound of a scrambled channel from the local stream (FLUX_PORT), in this thread."""
		inainte = self.detaliu
		c = self.delegate = self.flux_factory()
		self.stage, self.alt = "flux", False
		try:
			c._lucru()
		finally:
			self.octeti, self.ultim_cadru = getattr(c, "octeti", self.octeti), getattr(c, "ultim_cadru", self.ultim_cadru)
		if getattr(c, "motiv", ""):
			filtru = getattr(getattr(c, "sursa", None), "filtru", None)
			self.cauza = cauzaFlux(c)
			# one log line per channel and reason (HdsVorbireTV.jurnalSunet): a kind, not the counts of each try
			fel = ("audio still scrambled" if getattr(filtru, "codate", 0) and not getattr(filtru, "pachete", 0) else
				"audio clear" if getattr(filtru, "pachete", 0) else "no audio packets")
			self.detaliu = "%s; local stream %d: %s (%s)" % (inainte or "no PCM", FLUX_PORT, getattr(c, "detaliu", "") or
				c.motiv, fel)
			if not ultima:
				return True		# another source is still tried: the main loop must not close this reader
			self.motiv = "format" if self.cauza == "format" else "sunet"		# last: the main loop acts on it

	def _rezerva(self, seconds):
		"""Wait for the main loop to get a reserved native PES copy (feed). True once it is there."""
		with self._stage_lock:
			self.stage = "rezerva"
		end = time.monotonic() + seconds
		while self.stage == "rezerva" and not self.lucrator.stop.is_set() and time.monotonic() < end:
			self.lucrator.stop.wait(0.05)
		with self._stage_lock:
			if self.stage == "pes-nativ":
				return True
			if self.stage == "rezerva":
				self.stage = "demux"
		return False

	def _lucru(self):
		global _sdk_refuzat
		from Components import HdsVorbire as V
		try:
			if self.pcm and not _sdk_refuzat and not self.dublaj:
				try:
					self._pcm()
					return
				except (OSError, ValueError, RuntimeError) as e:
					self.detaliu = str(e)
					if isinstance(e, SdkRefuzat):
						_sdk_refuzat = True
			elif self.pcm and _sdk_refuzat:
				self.detaliu = "PCM SDK refused capture until interface restart"
			if self.lucrator.stop.is_set():
				return
			end = time.monotonic() + (CRYPT_WAIT_S if self.demux_factory is None else 0)
			while self.criptat is None and not self.lucrator.stop.is_set() and time.monotonic() < end:
				self.lucrator.stop.wait(0.02)
			if self.demux_factory is None and self.criptat is False and not self.pes_oprit:
				# SUB1812A: a clear channel, PES first (ZGEMMA H8.2H Plus: no PCM cast in the driver, see refuzPermanent)
				if self._rezerva(PES_START_S):
					self._pes()
					return
				if self.lucrator.stop.is_set():
					return
			self.stage = "decriptat"
			end = time.monotonic() + FIRST_AUDIO_S
			while not self.lucrator.stop.is_set() and time.monotonic() < end:
				if not self.intrare.empty():
					self.filtru = "decriptat"
					with self.intrare.mutex:
						kind = self.intrare.queue[0].get("fel") if self.intrare.queue else None
					if kind == "pes":
						self._pes()
						return
					c = self.delegate = V.CititorPlayer(self.lucrator)
					c.intrare = self.intrare
					c._lucru()
					self.motiv, self.detaliu = c.motiv, c.detaliu
					return
				self.lucrator.stop.wait(0.05)
			if self.lucrator.stop.is_set():
				return
			if self.demux_factory is None and self.criptat is None and not self.pes_oprit:
				# the scrambling flag never came: the reservation is still asked for, briefly (as before SUB1812A)
				if self._rezerva(1.0):
					self._pes()
					return
			if self.lucrator.stop.is_set():
				return
			if (self.criptat or self.dublaj) and self.flux_factory is not None:
				if not self._flux(not (self.dublaj and self.pcm and not _sdk_refuzat)) or self.lucrator.stop.is_set():
					return
			if self.dublaj and self.pcm and not _sdk_refuzat:
				self.motiv = self.cauza = ""
				self.delegate = None
				self.stage = "pcm"
				try:
					self._pcm()
					return
				except (OSError, ValueError, RuntimeError) as e:
					self.detaliu = str(e)
					if isinstance(e, SdkRefuzat):
						_sdk_refuzat = True
				if self.lucrator.stop.is_set():
					return
			self.stage = "demux"
			if self.demux_factory is not None:
				c = self.delegate = self.demux_factory()
				c._lucru()
				self.motiv, self.detaliu = c.motiv, c.detaliu
				self.cauza = getattr(c, "cauza", "") or self.cauza
			else:
				self.motiv = "sunet"
				if self.criptat:
					self.cauza, why = "criptat", "scrambled channel"
				elif self.pes_oprit:
					self.cauza, why = "paza", "PES filter on another demux off for this interface (it took the decoder sound)"
				else:
					self.cauza, why = "receptor", "no reserved tuner demux"
				self.detaliu += "; no clear audio copy: %s" % why
		except Exception as e:
			self.motiv, self.detaliu = "sunet", "audio copy: %s" % e.__class__.__name__
		finally:
			self.stage, self.filtru = "oprit", ""


def voceaSeAude():
	"""the dubbing voice is heard now (or was a moment ago): it is in the PCM mix"""
	dub = sys.modules.get("Components.HdsDublaj")
	return bool(dub is not None and hasattr(dub, "seAude") and dub.seAude())


def cauzaFlux(c):
	"""SUB1812B: the reason the local stream gave no sound: still scrambled (the stream demux got no key), the format, or no
	copy at all (stream refused or silent)"""
	filtru = getattr(getattr(c, "sursa", None), "filtru", None)
	if filtru is not None and getattr(filtru, "codate", 0) and not getattr(filtru, "pachete", 0):
		return "copie_criptata"
	if getattr(c, "motiv", "") == "format":
		return "format"
	return "criptat"


def demux_rezervat(d, worker):
	"""Only a native PES reader, synchronously preemptible by the resource manager."""
	if (not isinstance(d, dict) or d.get("native_pes") is not True or d.get("reserved") is not True or
			d.get("source_bound") is not True):
		return False
	try:
		adapter, demux, decoder, source, pid = (int(d[k]) for k in ("adapter", "demux", "decoder", "source", "pid"))
	except (KeyError, TypeError, ValueError):
		return False
	if not (0 <= adapter <= 31 and 0 <= demux <= 31 and demux != decoder and source >= 0 and 0 < pid < 8191):
		return False
	return True


if __name__ == "__main__" and sys.argv[1:] == ["--captura"]:
	# SDK diagnostics must never enter the binary stream. The helper owns no playback resources.
	output = os.fdopen(os.dup(1), "wb", buffering=0)
	os.dup2(2, 1)
	try:
		import signal
		def stopped(signum, frame):
			raise SystemExit(0)
		signal.signal(signal.SIGTERM, stopped)
		os.nice(10)
		sdk_capture(output)
	except Exception as e:
		print("capture: %s" % e, file=sys.stderr)
		sys.exit(78 if refuzPermanent(e) else 1)
