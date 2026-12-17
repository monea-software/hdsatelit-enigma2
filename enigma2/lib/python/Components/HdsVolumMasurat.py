# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Nivel mediu masurat local; reglarea mixerului ramane pe firul interfetei."""
import io
import json
import math
import os
import queue
import struct
import threading
import time
import wave

FISIER = '/etc/enigma2/hdsatelit/nivel-canale.json'
TINTA_DB = -23.


def nivelWav(date):
	with wave.open(io.BytesIO(date), 'rb') as w:
		if w.getsampwidth() != 2 or w.getcomptype() != 'NONE' or w.getnframes() > 96000 * 6:
			raise ValueError('PCM neacceptat')
		raw = w.readframes(w.getnframes())
	if not raw or len(raw) % 2:
		return None
	putere = sum(x[0] * x[0] for x in struct.iter_unpack('<h', raw)) / (len(raw) / 2 * 32768. ** 2)
	# Tacerea nu ridica volumul; masurarea nu este un compresor al pauzelor dintre cuvinte.
	return 10 * math.log10(putere) if putere > 1e-6 else None


def volumPentru(baza, db):
	castig = max(-12., min(12., TINTA_DB - db))
	# volume.cpp: 0..100 devine 63..0 in trepte de 1 dB, nu amplitudine liniara.
	return max(0, min(100, int(round(baza + castig * 100 / 63)))) if baza else 0


class Memorie:
	def __init__(self, cale=FISIER):
		self.cale, self.date = cale, {}
		try:
			with open(cale, encoding='utf-8') as f:
				d = json.loads(f.read(1024 * 1024))
			for k, v in list(d.items())[:3000]:
				if isinstance(k, str) and len(k) <= 200 and len(v) == 2:
					p, durata = map(float, v)
					if math.isfinite(p) and 1e-6 < p <= 1 and 0 < durata <= 30:
						self.date[k] = [p, durata]
		except (OSError, ValueError, TypeError, AttributeError):
			pass

	def nivel(self, canal):
		d = self.date.get(canal)
		return 10 * math.log10(d[0]) if d else None

	def adauga(self, canal, db, durata):
		p = 10 ** (db / 10)
		ancien, sec = self.date.get(canal, [p, 0])
		sec = min(sec, max(0, 30 - durata))
		self.date[canal] = [(ancien * sec + p * durata) / (sec + durata), min(30, sec + durata)]
		if len(self.date) > 3000:
			del self.date[next(iter(self.date))]

	def scrie(self):
		if not self.cale:
			return
		os.makedirs(os.path.dirname(self.cale), exist_ok=True)
		tmp = self.cale + '.tmp'
		with open(tmp, 'w', encoding='utf-8') as f:
			json.dump(self.date, f, ensure_ascii=False, allow_nan=False)
		os.replace(tmp, self.cale)


class Controlor:
	def __init__(self, memorie, aplica):
		self.memorie, self.aplica = memorie, aplica
		self.generatie, self.canal, self.baza, self.volum, self.tinta = 0, None, 0, 0, 0

	def schimba(self, canal, baza):
		self.generatie += 1
		self.canal, self.baza, self.volum = canal, baza, baza
		db = self.memorie.nivel(canal)
		self.tinta = volumPentru(baza, db) if db is not None else baza
		return self.generatie

	def opreste(self):
		self.generatie += 1
		self.canal = None

	def manual(self, volum):
		self.baza = self.volum = max(0, min(100, volum))
		db = self.memorie.nivel(self.canal)
		self.tinta = volumPentru(self.baza, db) if db is not None else self.baza

	def rezultat(self, generatie, canal, db, durata):
		if (generatie != self.generatie or not self.canal or canal != self.canal or
				db is None or not math.isfinite(db) or not -60 < db <= 0 or not 0 < durata <= 6):
			return False
		self.memorie.adauga(canal, db, durata)
		self.tinta = volumPentru(self.baza, self.memorie.nivel(canal))
		return True

	def pas(self, mut=False):
		if mut or not self.canal or self.volum == self.tinta:
			return
		self.volum += 1 if self.tinta > self.volum else -1
		self.aplica(self.volum)


class Masurare:
	"""Cititorul nativ existent; numai conversie locala, niciun serviciu de vorbire."""
	def __init__(self, generatie, canal):
		from Components.HdsVorbireSunet import Cititor
		self.versiune = generatie
		self.canal, self.generatie = canal, generatie
		self.stop = threading.Event()
		self.intrare, self.rezultate = queue.Queue(2), queue.Queue(2)
		self.pas_audio = 3.
		self.cititor = Cititor(self, pcm=False)
		self.cititor.fir.start()
		threading.Thread(target=self._lucru, name='HdsNivelAudio', daemon=True).start()

	def goleste(self):
		self.versiune += 1

	def _lucru(self):
		from Components import HdsVorbire as V
		while not self.stop.is_set():
			try:
				la, date, fel, versiune = self.intrare.get(timeout=.1)
			except queue.Empty:
				continue
			if versiune != self.versiune:
				continue
			try:
				wav = date if fel == 'wav' else V.converteste(date, fel, self.stop)
				db = nivelWav(wav)
				if not self.stop.is_set() and versiune == self.versiune:
					V.puneUltima(self.rezultate, (self.generatie, self.canal, db, min(6., V.durataWav(wav))))
			except (ValueError, OSError, wave.Error):
				continue


class Serviciu:
	def __init__(self):
		from enigma import eTimer
		self.memorie = Memorie()
		self.controlor = Controlor(self.memorie, self._aplica)
		self.masurare, self.semn, self.info, self.salvare = None, None, None, 0
		self.ceas = eTimer()
		self.ceas.callback.append(self._bate)
		self._scriere = None
		self.eroare = ''
		self.reincearca = 0.
		self.esec_semn = None

	def _bate(self):
		try:
			self.actualizeaza()
			self.eroare = ''
		except Exception as e:
			if self.eroare != str(e):
				print('[HdsVolumMasurat] citire: %s' % e)
				self.eroare = str(e)
			self.opreste()
			self.ceas.start(1000, True)

	def _aplica(self, v):
		from Components import HdsSetariSunet as S
		vc = S._volumControl()
		if vc is not None:
			vc.setVolume(v, v)

	def opreste(self):
		self.ceas.stop()
		if self.masurare:
			self.masurare.stop.set()
			if self.info is not None:
				from Components.HdsCopieSunet import elibereaza
				from enigma import iServiceInformation
				cod = getattr(iServiceInformation, 'sHdsSpeechStop', None)
				if elibereaza(self.info, self.masurare.cititor) and cod is not None:
					self.info.getInfoObject(cod)
		self.masurare, self.semn, self.info = None, None, None
		from Components import HdsSetariSunet as S
		vc = S._volumControl()
		if self.controlor.canal and vc and vc.getVolume() == self.controlor.volum:
			self._aplica(self.controlor.baza)
		self.controlor.opreste()

	def actualizeaza(self):
		from Components import HdsSetariSunet as S, HdsSunet
		from Screens.Standby import inStandby
		from enigma import iServiceInformation
		nav, vc = S._nav(), S._volumControl()
		service = nav.getCurrentService() if nav else None
		actif = bool(S._valoare('volum_software', False)) and S._softwareDisponibil()
		trimis = False
		if service:
			fel = HdsSunet.felNormal(HdsSunet.felPistei(service))
			comutator = HdsSunet.comutatorPentru(fel)
			trimis = bool(comutator and HdsSunet.efectiv(comutator) == HdsSunet.TRECERE)
		if not actif or inStandby is not None or not service or not vc or trimis:
			self.opreste()
			if actif:
				self.ceas.start(1000, True)
			return
		canal = S.canalAcum()[0]
		tracks = service.audioTracks()
		index = tracks.getCurrentTrack() if tracks else -1
		if index is None or index < 0:
			self.opreste()
			self.ceas.start(1000, True)
			return
		code = getattr(iServiceInformation, 'sHdsSpeechEpoch', None)
		info = service.info()
		epoch = info.getInfoObject(code) if code is not None else None
		semn = (canal, index, repr(epoch))
		if not canal:
			self.opreste()
			self.ceas.start(1000, True)
			return
		if semn != self.semn:
			if semn == self.esec_semn and time.monotonic() < self.reincearca:
				self.ceas.start(1000, True)
				return
			self.opreste()
			self.semn, self.info = semn, info
			generation = self.controlor.schimba(canal, vc.getVolume())
			self.masurare = Masurare(generation, canal)
		m = self.masurare
		m.cititor.feed(self.info)
		if m.cititor.motiv:
			motiv = m.cititor.detaliu or m.cititor.motiv
			if self.eroare != motiv:
				print('[HdsVolumMasurat] sursa: %s' % motiv)
			self.eroare = motiv
			self.esec_semn = self.semn
			self.opreste()
			self.reincearca = time.monotonic() + 10
			self.ceas.start(1000, True)
			return
		while True:
			try:
				resultat = m.rezultate.get_nowait()
			except queue.Empty:
				break
			if (self.controlor.rezultat(*resultat) and time.monotonic() - self.salvare > 30
					and (self._scriere is None or not self._scriere.is_alive())):
				self.salvare = time.monotonic()
				# Copie inghetata; nicio scriere pe disc pe firul UI.
				copie = Memorie('')
				copie.cale, copie.date = self.memorie.cale, dict(self.memorie.date)
				self._scriere = threading.Thread(target=self._scrie, args=(copie,), daemon=True)
				self._scriere.start()
		if vc.getVolume() != self.controlor.volum:
			self.controlor.manual(vc.getVolume())
		self.controlor.pas(vc.isMuted())
		self.ceas.start(100, True)

	@staticmethod
	def _scrie(copie):
		try:
			copie.scrie()
		except OSError as e:
			print('[HdsVolumMasurat] memorie: %s' % e)


_SERVICIU = None


def actualizeaza():
	global _SERVICIU
	if _SERVICIU is None:
		_SERVICIU = Serviciu()
	_SERVICIU._bate()


def opreste():
	if _SERVICIU is not None:
		_SERVICIU.opreste()
