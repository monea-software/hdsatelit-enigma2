# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Identitatea codului extern deja incarcat; citeste numai metadatele fisierelor."""
import os
import sys
import weakref
from heapq import nsmallest


def _extern(categorie, nume):
	try:
		from Components.HdsPluginExtern import pluginDinCale
		return pluginDinCale("/Plugins/%s/%s/plugin.py" % (categorie, nume)) is not None
	except (ImportError, AttributeError):
		return False


def _stare(cale):
	try:
		s = os.stat(cale)
		return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns
	except OSError:
		return None


class RegistruCodPlugin:
	"""Un modul inlocuit explicit nu este confundat cu obiectul vechi din memorie."""
	def __init__(self, extern=None, module=None):
		self.extern = _extern if extern is None else extern
		self.module = sys.modules if module is None else module
		self.incarcate = {}
		self._baze = {}
		self._generatii = {}
		self._istoric = {}

	def _uita(self, cheie):
		self.incarcate.pop(cheie, None)
		self._baze.pop(cheie, None)
		self._generatii.pop(cheie, None)
		self._istoric.pop(cheie, None)

	def _captura(self, prefix, principal, modul):
		"""Fotografia obiectelor se face inaintea oricarei citiri de pe disc."""
		candidati = [(principal, modul)] + nsmallest(255,
			((n, m) for n, m in tuple(self.module.items())
			if n != principal and (n == prefix or n.startswith(prefix + "."))), key=lambda item: item[0])
		rezultat = []
		for identificator, obiect in candidati:
			try:
				referinta = weakref.ref(obiect)
			except TypeError:
				continue
			cale = getattr(obiect, "__file__", None)
			rezultat.append((identificator, referinta, cale if isinstance(cale, str) else None))
		return rezultat

	def retine(self, categorie, nume, modul, dosar):
		cheie = categorie + "/" + nume
		if not self.extern(categorie, nume):
			self._uita(cheie)
			return
		prefix = "Plugins.%s.%s" % (categorie, nume)
		principal = prefix + ".plugin"
		try:
			referinta = weakref.ref(modul)
		except TypeError:
			return
		if self.module.get(principal) is not modul:
			return
		captura = self._captura(prefix, principal, modul)
		vechi = self.incarcate.get(cheie)
		acelasi = vechi is not None and vechi[0]() is modul
		# Identitatea apartine obiectului viu, chiar daca numele lui este reutilizat.
		istoric = {ident: intrare for ident, intrare in self._istoric.get(cheie, {}).items()
			if intrare[0]() is not None}
		fisiere, noi = {}, []
		for n, ref, cale in captura:
			intrare = istoric.get(id(ref()))
			if intrare is not None and intrare[0]() is ref() and (intrare[1] is not None or intrare[3] == cale):
				fisiere[n] = intrare[:3]
			else:
				noi.append((n, ref, cale))
		if acelasi and not noi:
			self.incarcate[cheie] = referinta, fisiere, vechi[2]
			self._istoric[cheie] = istoric
			return
		if cheie not in self._generatii and len(self._generatii) >= 1024:
			self._uita(next(iter(self._generatii)))
		generatie = object()
		self._generatii[cheie] = generatie
		baza_veche = self._baze.get(cheie)
		baza = baza_veche[1] if acelasi and baza_veche is not None else None
		citite = {}
		fara_loc = False
		for identificator, ref, cale in noi:
			obiect = ref()
			if obiect is None or obiect is not self.module.get(identificator):
				continue
			if id(obiect) not in istoric and len(istoric) >= 256:
				# Nu atribuim discul de acum unui obiect a carui identitate nu mai incape.
				fara_loc = True
				continue
			if cale not in citite:
				intrare = None, None
				if cale is not None:
					if baza is None:
						baza = os.path.normcase(os.path.realpath(dosar))
					try:
						reala = os.path.normcase(os.path.realpath(cale))
						if os.path.commonpath((baza, reala)) == baza:
							# Verificarea ulterioara urmareste calea de import, inclusiv legaturile.
							originala = os.path.abspath(cale)
							intrare = originala, _stare(originala)
					except (OSError, ValueError):
						pass
				citite[cale] = intrare
			fisiere[identificator] = (ref,) + citite[cale]
			istoric[id(obiect)] = fisiere[identificator] + (cale, False)
		# O recaptura reintranta sau un import explicit nou anuleaza fotografia veche.
		if self._generatii.get(cheie) is not generatie or self.module.get(principal) is not modul:
			return
		identificatori_noi = {ident for ident, ref, cale in noi}
		fisiere = {n: intrare for n, intrare in fisiere.items()
			if n not in identificatori_noi or intrare[0]() is self.module.get(n)}
		curent = self.incarcate.get(cheie)
		identitate = istoric.get(id(modul))
		amanat = fara_loc or bool(identitate is not None and identitate[4]) or bool(
			curent is not None and curent[0]() is modul and curent[2])
		if identitate is not None:
			istoric[id(modul)] = identitate[:4] + (amanat,)
		self._baze[cheie] = referinta, baza
		self._istoric[cheie] = istoric
		self.incarcate[cheie] = referinta, fisiere, amanat

	def amana(self, categorie, nume, modul):
		cheie = categorie + "/" + nume
		vechi = self.incarcate.get(cheie)
		principal = "Plugins.%s.%s.plugin" % (categorie, nume)
		if modul is None or vechi is None or vechi[0]() is not modul or self.module.get(principal) is not modul:
			return False
		self.incarcate[cheie] = vechi[0], vechi[1], True
		istoric = self._istoric.get(cheie, {})
		identitate = istoric.get(id(modul))
		if identitate is not None and identitate[0]() is modul:
			istoric[id(modul)] = identitate[:4] + (True,)
		return True

	def schimbat(self, categorie, nume):
		vechi = self.incarcate.get(categorie + "/" + nume)
		principal = "Plugins.%s.%s.plugin" % (categorie, nume)
		if vechi is None or vechi[0]() is None or vechi[0]() is not self.module.get(principal):
			return False
		if len(vechi) > 2 and vechi[2]:
			return True
		for identificator, (referinta, cale, stare) in vechi[1].items():
			obiect = referinta()
			if cale is not None and obiect is not None and obiect is self.module.get(identificator):
				if _stare(cale) != stare:
					return True
		return False
