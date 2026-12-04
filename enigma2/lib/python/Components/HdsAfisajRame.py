# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Transport propriu pentru rame in modul monitor. Fara scrieri de firmware."""
import io
import os
import struct
import time


SAMSUNG = {0x2034: (800, 480), 0x2036: (1024, 600)}
SAMSUNG_MEMORIE = {0x2033: 0x2034, 0x2035: 0x2036}


def memorieOcupata(dev):
	"""Nu scoatem din modul disc o rama montata sau cu o partitie deschisa."""
	radacina = "/sys/bus/usb/devices"
	try:
		with open("/proc/self/mountinfo") as f:
			montate = {linie.split()[2] for linie in f if len(linie.split()) > 2}
		for n in os.listdir(radacina):
			d = os.path.join(radacina, n)
			try:
				with open(os.path.join(d, "busnum")) as f:bus = int(f.read())
				with open(os.path.join(d, "devnum")) as f:adresa = int(f.read())
			except (OSError, ValueError):
				continue
			if (bus, adresa) != (dev.bus, dev.address):
				continue
			real = os.path.realpath(d)
			for dosar, copii, fisiere in os.walk(real):
				if dosar[len(real):].count(os.sep) > 10:
					copii[:] = [];continue
				if "dev" in fisiere and "/block/" in dosar:
					with open(os.path.join(dosar, "dev")) as f:
						if f.read().strip() in montate:
							return True
			return False
	except (OSError, AttributeError):
		pass
	return True


def pachetSamsung(imagine):
	b = io.BytesIO()
	imagine.convert("RGB").save(b, format="JPEG", quality=85, progressive=False)
	jpeg = b.getvalue()
	# Protocolul monitorului: semnatura, lungimea totala, tip imagine, JPEG.
	return b"\xa5\x5a\x09\x04" + struct.pack("<II", len(jpeg) + 12, 0x17) + jpeg


def rgbRama(imagine):
	date = imagine.convert("RGB").tobytes()
	rez = bytearray(len(date) * 2 // 3)
	for i in range(0, len(date), 3):
		v = ((date[i] >> 3) << 11) | ((date[i + 1] >> 2) << 5) | (date[i + 2] >> 3)
		struct.pack_into(">H", rez, i * 2 // 3, v)
	return bytes(rez)


class Rama:
	def __init__(self, dev, fel, util):
		self.dev, self.fel, self.util = dev, fel, util
		self.tag = 0
		self.marime = None
		self.interfata, self.iesire, self.intrare = 0, 2 if fel == "samsung" else 1, 0x81
		self.detatas = False
		config = getattr(dev, "get_active_configuration", None)
		if config is not None:
			try:
				cfg = config()
			except Exception:
				dev.set_configuration();cfg = config()
			for interfata in cfg:
				bulk = [e for e in interfata if e.bmAttributes & 3 == 2]
				iesiri = [e.bEndpointAddress for e in bulk if not e.bEndpointAddress & 0x80]
				intrari = [e.bEndpointAddress for e in bulk if e.bEndpointAddress & 0x80]
				if iesiri and (intrari or fel == "samsung"):
					self.interfata = interfata.bInterfaceNumber
					self.iesire = self.iesire if self.iesire in iesiri else iesiri[0]
					self.intrare = self.intrare if self.intrare in intrari else intrari[0] if intrari else 0x81
					break
			else:
				raise ValueError("Interfata USB fara transport bulk")
			try:
				if dev.is_kernel_driver_active(self.interfata):
					dev.detach_kernel_driver(self.interfata);self.detatas = True
			except NotImplementedError:
				pass
		try:
			util.claim_interface(dev, self.interfata)
		except Exception:
			if self.detatas:
				dev.attach_kernel_driver(self.interfata)
			raise
		try:
			if fel == "samsung":
				self.marime = SAMSUNG[dev.idProduct]
			else:
				# Comanda firmware-ului DPF pentru geometrie; nu este o comanda de disc.
				r = self.transfer(2, 0, citeste=5)
				w, h = struct.unpack_from("<HH", r)
				if not 32 <= w <= 1024 or not 32 <= h <= 1024 or r[4] != 2:
					raise ValueError("Geometrie DPF")
				self.marime = w, h
		except Exception:
			self.inchide()
			raise

	def scrie(self, ep, date):
		poz = 0
		while poz < len(date):
			b = date[poz:poz + 16384]
			n = self.dev.write(ep, b, timeout=1000)
			if not isinstance(n, int) or not 0 < n <= len(b):
				raise OSError("Transfer USB incomplet")
			poz += n

	def transfer(self, grupa, comanda, date=b"", citeste=0, dreptunghi=None):
		self.tag = (self.tag + 1) & 0xffffffff
		cdb = bytearray(16)
		cdb[0], cdb[5], cdb[6] = 0xcd, grupa, comanda
		if dreptunghi:
			struct.pack_into("<HHHH", cdb, 7, *dreptunghi)
		antet = struct.pack("<4sIIBBB", b"USBC", self.tag, citeste or len(date), 0x80 if citeste else 0, 0, 16)
		self.scrie(self.iesire, antet + cdb)
		if citeste:
			rez = bytes(self.dev.read(self.intrare, citeste, timeout=1000))
			if len(rez) != citeste:
				raise OSError("Raspuns USB incomplet")
		else:
			rez = b""
			if date:
				self.scrie(self.iesire, date)
		stare = bytes(self.dev.read(self.intrare, 13, timeout=1000))
		if len(stare) != 13:
			raise OSError("Stare USB incompleta")
		semn, tag, ramas, cod = struct.unpack("<4sIIB", stare)
		if semn != b"USBS" or tag != self.tag or ramas or cod:
			raise OSError("Stare USB nevalida")
		return rez

	def arata(self, imagine):
		if imagine.size != self.marime:
			raise ValueError("Marime rama")
		if self.fel == "samsung":
			# Cererea de control mentine modul monitor pe firmware-urile SPF-H.
			self.dev.ctrl_transfer(0x80, 0x06, 0xfe, 0xfe, 254, timeout=1000)
			pachet = pachetSamsung(imagine)
			self.scrie(self.iesire, pachet + b"\x00" * (-len(pachet) % 131072))
		else:
			w, h = self.marime
			self.transfer(6, 0x12, rgbRama(imagine), dreptunghi=(0, 0, w - 1, h - 1))

	def inchide(self):
		try:
			self.util.release_interface(self.dev, self.interfata)
		finally:
			try:
				self.util.dispose_resources(self.dev)
			finally:
				if self.detatas:
					self.detatas = False
					self.dev.attach_kernel_driver(self.interfata)


class Rame:
	"""Detasarea si lipsa ramei sunt reluate rar; nicio operatie in interfata."""
	def __init__(self):
		self.active, self.urmator, self.stare = {}, {}, {}

	def aplica(self, scena, optiuni):
		from Components.HdsAfisajStapan import accesImagine
		with accesImagine() as permis:
			if not permis:
				for fel in ("samsung", "pearl"):
					self.inchide(fel)
					self.stare[fel] = "cedata" if optiuni.get("panou_rama_" + fel) == "da" else "oprita"
				return
			self._aplica(scena, optiuni)

	def _aplica(self, scena, optiuni):
		from Components import HdsAfisajRandare as R
		from Components.HdsAfisajCompat import permite
		acum = time.monotonic()
		for fel in ("samsung", "pearl"):
			pornit = optiuni.get("panou_rama_" + fel) == "da" and permite("lcd", color=True)
			if not pornit:
				self.inchide(fel)
				self.stare[fel] = "oprita" if optiuni.get("panou_rama_" + fel) != "da" else "cedata"
				continue
			if acum < self.urmator.get(fel, 0):
				continue
			try:
				if fel not in self.active:
					import usb.core
					import usb.util
					if fel == "samsung":
						dispozitive = list(usb.core.find(find_all=True, idVendor=0x04e8))
						dev = next((d for d in dispozitive if d.idProduct in SAMSUNG), None)
						if dev is None:
							memorie = next((d for d in dispozitive if d.idProduct in SAMSUNG_MEMORIE), None)
							if memorie is not None:
								if memorieOcupata(memorie):
									self.stare[fel] = "memorie_ocupata";self.urmator[fel] = acum + 30
									continue
								try:
									memorie.ctrl_transfer(0x80, 0x06, 0xfe, 0xfe, 254, timeout=1000)
								except usb.core.USBError as e:
									if getattr(e, "errno", None) != 19:
										raise
								finally:
									usb.util.dispose_resources(memorie)
								self.stare[fel] = "pregatire";self.urmator[fel] = acum + 2
								continue
					else:
						dev = usb.core.find(idVendor=0x1908, idProduct=0x0102)
					if dev is None:
						self.stare[fel] = "absenta"
						self.urmator[fel] = acum + 30
						continue
					self.active[fel] = Rama(dev, fel, usb.util)
				rama = self.active[fel]
				rama.arata(R.randeaza(scena, rama.marime))
				self.stare[fel] = "pregatita"
			except Exception as e:
				self.stare[fel] = "eroare:" + type(e).__name__
				self.inchide(fel)
				self.urmator[fel] = acum + 30

	def inchide(self, fel):
		rama = self.active.pop(fel, None)
		if self.stare.get(fel) == "pregatita":
			self.stare[fel] = "oprita"
		if rama is not None:
			try:
				rama.inchide()
			except Exception:
				pass
