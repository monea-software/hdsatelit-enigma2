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
	"""PCM first, then a native clear copy, then a service-reserved clear demux.

	Service methods are called by feed() on the main loop, never by this thread.
	"""
	def __init__(self, lucrator, demux_factory=None, pcm=True):
		self.lucrator, self.demux_factory, self.pcm = lucrator, demux_factory, pcm
		self.intrare = queue.Queue(2)
		self.fir = threading.Thread(target=self._lucru, name="HdsVorbireCopie", daemon=True)
		self.motiv = self.detaliu = self.filtru = ""
		self.octeti = 0
		self.ultim_cadru = 0
		self.alt = False
		self.stage = "pcm"
		self.delegate = None

	def feed(self, info, pes_permis=True):
		from enigma import iServiceInformation
		from Components.HdsCopieSunet import citeste
		if self.stage == "demux" and self.delegate is not None:
			for name in ("motiv", "detaliu", "filtru", "octeti", "ultim_cadru", "alt"):
				setattr(self, name, getattr(self.delegate, name, getattr(self, name)))
		if self.stage in ("rezerva", "pes-nativ"):
			code = getattr(iServiceInformation, "sHdsSpeechCapture",
				getattr(iServiceInformation, "sHdsSpeechDvb", None))
			clear = getattr(iServiceInformation, "sIsCrypted", None)
			d = citeste(info, code, self) if pes_permis and code is not None and clear is not None and info.getInfo(clear) == 0 else None
			if isinstance(d, dict) and d.get("cedat"):
				self.lucrator.goleste()
				self.stage, self.motiv, self.detaliu = "cedat", "sunet", "audio resource handed to playback or recording"
				return
			if not demux_rezervat(d, self.lucrator):
				self.stage = "demux"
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
				d["versiune"] = self.lucrator.versiune
				if self.intrare.full():
					while True:
						try:
							self.intrare.get_nowait()
						except queue.Empty:
							break
					d["salt"] = True
				V.puneUltima(self.intrare, d)

	def _pes(self):
		from Components import HdsVorbire as V, HdsRadioAnaliza as A
		pes, cadre = A.Pes(), V.Cadre(getattr(self.lucrator, "pas_audio", V.BUCATA_S))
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
				pes, cadre = A.Pes(), V.Cadre(getattr(self.lucrator, "pas_audio", V.BUCATA_S))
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
			if time.monotonic() - last_audio > 10:
				self.motiv, self.detaliu = "format", "native clear audio: no complete frames for 10 s"
				return

	def _pcm(self):
		from Components import HdsVorbire as V
		import select
		p = subprocess.Popen([PYTHON, os.path.abspath(__file__), "--captura"],
			stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, close_fds=True,
			env=capture_environment())
		buffer, pcm, fmt = bytearray(), bytearray(), None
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
						fmt = new
						version = new[2]
					pcm.extend(data)
					size = int(getattr(self.lucrator, "pas_audio", V.BUCATA_S) * rate) * channels * 2
					if len(pcm) >= size:
						V.puneUltima(self.lucrator.intrare, (last, V.wavPcm(bytes(pcm[:size]), rate, channels), "wav", version))
						del pcm[:size]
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

	def _lucru(self):
		global _sdk_refuzat
		from Components import HdsVorbire as V
		try:
			if self.pcm and not _sdk_refuzat:
				try:
					self._pcm()
					return
				except (OSError, ValueError, RuntimeError) as e:
					self.detaliu = str(e)
					if isinstance(e, SdkRefuzat):
						_sdk_refuzat = True
			elif self.pcm:
				self.detaliu = "PCM SDK refused capture until interface restart"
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
			if self.demux_factory is None:
				self.stage = "rezerva"
				end = time.monotonic() + 1
				while self.stage == "rezerva" and not self.lucrator.stop.is_set() and time.monotonic() < end:
					self.lucrator.stop.wait(0.05)
			if self.lucrator.stop.is_set():
				return
			if self.stage == "pes-nativ":
				self._pes()
				return
			self.stage = "demux"
			if self.demux_factory is not None:
				c = self.delegate = self.demux_factory()
				c._lucru()
				self.motiv, self.detaliu = c.motiv, c.detaliu
			else:
				self.motiv = "sunet"
				self.detaliu += "; no clear audio copy or reserved tuner demux"
		except Exception as e:
			self.motiv, self.detaliu = "sunet", "audio copy: %s" % e.__class__.__name__
		finally:
			self.stage, self.filtru = "oprit", ""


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
