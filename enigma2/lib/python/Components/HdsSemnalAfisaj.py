# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Instrumentele finderului, fara acces la tuner sau schimbarea canalului."""
import math
import struct
import threading


def procent(valoare):
	try:
		v = float(valoare)
		return max(0, min(100, v)) if math.isfinite(v) else 0
	except (TypeError, ValueError):
		return 0


def ton(stare):
	if stare.get("faza") not in ("prins", "acord", "motor", "fara_semnal", "pierdut", "alocare"):
		return None
	nivel = procent(stare.get("calitate_la_suta") if stare.get("blocat") else stare.get("nivel_la_suta"))
	note = (262, 294, 330, 392, 440, 523, 587, 659, 784, 880, 1047, 1175, 1319, 1568)
	return note[min(len(note) - 1, int(nivel * (len(note) - 1) / 100))], max(0.12, 1.4 - nivel * 0.012)


def pcm(frecventa, rata=22050):
	n = int(rata * 0.08)
	return b"".join(struct.pack("<h", int(2800 * min(1, i / 80.0, (n - i) / 80.0) *
		(2 / math.pi * math.asin(math.sin(2 * math.pi * frecventa * i / rata))))) for i in range(n))


def deseneaza(c, stare, latime, inaltime, ac=False, led=False):
	c.clear()
	c.fill(0, 0, latime, inaltime, 0xff000000)
	if not ac and not led:
		c.flush()
		return
	q = procent(stare.get("calitate_la_suta"))
	s = procent(stare.get("nivel_la_suta"))
	if ac:
		cx, cy, raza = latime / 2, inaltime * 0.68, min(latime * 0.4, inaltime * 0.58)
		c.drawArc(cx, cy, raza, 5, 180, 180, 0x667088)
		for i in range(11):
			a = math.pi + math.pi * i / 10
			c.drawLine(cx + (raza - 12) * math.cos(a), cy + (raza - 12) * math.sin(a),
				cx + raza * math.cos(a), cy + raza * math.sin(a), 2, 0xA0B0C0)
		a = math.pi + math.pi * q / 100
		c.drawLine(cx, cy, cx + (raza - 18) * math.cos(a), cy + (raza - 18) * math.sin(a), 5, 0x5DDE96)
		c.fillCircle(cx, cy, 8, 0xF0F0FF)
	if led:
		for rand, nivel in enumerate((s, q)):
			for i in range(20):
				culoare = (0x5DDE96 if i < 14 else 0xEEC209 if i < 18 else 0xFF6B5E) if i < int(nivel / 5) else 0x263048
				c.fill(int(i * latime / 20), int(inaltime * 0.8 + rand * inaltime * 0.1),
					max(1, int(latime / 20) - 4), max(2, int(inaltime * 0.06)), culoare)
	c.flush()


class Bip:
	"""Un singur fir audio ALSA, oprit la iesire; nu atinge navigarea Enigma2."""
	def __init__(self, dispozitiv="default"):
		self.dispozitiv = dispozitiv
		self.parametri = None
		self.eroare = ""
		self._stop = threading.Event()
		self._fir = None

	def actualizeaza(self, stare, pornit):
		self.parametri = ton(stare) if pornit else None
		if self.parametri is None:
			self._stop.set()
			self.eroare = ""
			return
		if self.parametri and self._fir is None and not self.eroare:
			self._stop = threading.Event()
			self._fir = threading.Thread(target=self._ruleaza, daemon=True)
			self._fir.start()

	def opreste(self):
		self.parametri = None
		self._stop.set()

	def _ruleaza(self):
		import ctypes as C
		handle = C.c_void_p()
		alsa = None
		try:
			alsa = C.CDLL("libasound.so.2")
			alsa.snd_pcm_open.argtypes = [C.POINTER(C.c_void_p), C.c_char_p, C.c_int, C.c_int]
			alsa.snd_pcm_set_params.argtypes = [C.c_void_p, C.c_int, C.c_int, C.c_uint, C.c_uint, C.c_int, C.c_uint]
			alsa.snd_pcm_writei.argtypes = [C.c_void_p, C.c_void_p, C.c_ulong]
			alsa.snd_pcm_writei.restype = C.c_long
			alsa.snd_pcm_close.argtypes = [C.c_void_p]
			alsa.snd_pcm_prepare.argtypes = [C.c_void_p]
			if alsa.snd_pcm_open(C.byref(handle), self.dispozitiv.encode("ascii"), 0, 1) < 0:
				raise RuntimeError("audio output unavailable")
			if alsa.snd_pcm_set_params(handle, 2, 3, 1, 22050, 1, 100000) < 0:
				raise RuntimeError("PCM output unavailable")
			while not self._stop.is_set():
				param = self.parametri
				if param is None:
					self._stop.wait(0.1)
					continue
				date = pcm(param[0])
				buffer = C.create_string_buffer(date)
				poz, incercari = 0, 0
				while poz < len(date) // 2 and incercari < 30 and not self._stop.is_set() and self.parametri:
					n = alsa.snd_pcm_writei(handle, C.byref(buffer, poz * 2), len(date) // 2 - poz)
					if n > 0:
						poz += n
					else:
						if n != -11:
							alsa.snd_pcm_prepare(handle)
						incercari += 1
						self._stop.wait(0.01)
				if incercari >= 30:
					raise RuntimeError("PCM output not responding")
				self._stop.wait(param[1])
		except Exception as eroare:
			self.eroare = str(eroare)
			print("[HdsSemnalAfisaj] sound: %s" % self.eroare)
		finally:
			if alsa is not None and handle.value:
				alsa.snd_pcm_close(handle)
			self._fir = None
