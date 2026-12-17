# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Compatibilitate HTTP pentru extensii, cu finalizare unica inclusiv la anulare."""
from collections import namedtuple
from io import BytesIO
import os
from types import SimpleNamespace
from urllib.parse import urlunparse

from twisted.internet import defer, protocol
from twisted.python.failure import Failure
from twisted.web import client, error
from twisted.web.http_headers import Headers
from twisted.web.iweb import IPolicyForHTTPS

_Adresa = namedtuple("AdresaPlugin", "scheme host port path")


class _Corp(protocol.Protocol):
	def __init__(self, raspuns):
		self.cod, self.mesaj = raspuns.code, raspuns.phrase
		self.bucati = []
		self.incheiat = False
		self.rezultat = defer.Deferred(self._anuleaza)

	def _anuleaza(self, rezultat):
		# Transportul poate chema connectionLost chiar din abortConnection.
		self.incheiat = True
		self.bucati.clear()
		opreste = getattr(self.transport, 'abortConnection', None)
		if opreste is not None:
			opreste()

	def dataReceived(self, date):
		if not self.incheiat and not self.rezultat.called:
			self.bucati.append(date)

	def connectionLost(self, motiv):
		if self.incheiat or self.rezultat.called:
			return
		self.incheiat = True
		corp = b''.join(self.bucati)
		self.bucati.clear()
		if motiv.check(client.ResponseDone):
			self.rezultat.callback(corp)
		elif motiv.check(client.PotentialDataLoss):
			self.rezultat.errback(client.PartialDownloadError(self.cod, self.mesaj, corp))
		else:
			self.rezultat.errback(motiv)


def _citesteCorp(raspuns):
	"""Contractul readBody: octeti, erori de transport si anulare care inchide conexiunea."""
	corp = _Corp(raspuns)
	raspuns.deliverBody(corp)
	return corp.rezultat


def _octeti(valoare):
	return valoare.encode("utf-8") if isinstance(valoare, str) else valoare


def _parse(url, defaultPort=None):
	# URI ramane parserul Twisted; forma veche pastreaza si fragmentul in cale.
	uri = client.URI.fromBytes(_octeti(url), defaultPort)
	if uri.netloc.count(b":") > 1:
		raise ValueError("Adresa veche nu accepta mai multe separatoare de port")
	gazda = uri.netloc.partition(b":")[0]
	port = uri.port
	if defaultPort is None and uri.scheme == b"wss":
		# URI modern stie si wss; contractul vechi avea 443 numai pentru https.
		try:
			port = int(uri.netloc.partition(b":")[2])
		except ValueError:
			port = 80
	parti = (uri.path, uri.params, uri.query, uri.fragment)
	cale = urlunparse(("", "") + tuple(p.decode("latin-1") for p in parti)).encode("latin-1") or b"/"
	if isinstance(url, str):
		return _Adresa(uri.scheme.decode("utf-8"), gazda.decode("utf-8"), port,
			cale.decode("utf-8"))
	return _Adresa(uri.scheme, gazda, port, cale)


class _Scriere(protocol.Protocol):
	MAX_TAMPON = 1024 * 1024

	def __init__(self, fisier):
		self.tinta = fisier
		self.fisier = None
		self.oprit = False
		self.ocupat = False
		self.inchis = False
		self.coada = []
		self.octeti = 0
		self.sfarsit = None
		self.eroare = None
		self.deferred = defer.Deferred(self._opreste)

	def _opreste(self, rezultat):
		self.oprit = True
		self.coada = []
		self.octeti = 0
		if self.transport is not None:
			self.transport.abortConnection()
		self._continua()

	def dataReceived(self, date):
		if not self.deferred.called and not self.oprit and self.sfarsit is None:
			if self.octeti + len(date) > self.MAX_TAMPON:
				self.eroare = Failure(BufferError('download buffer limit exceeded'))
				self._opreste(self.deferred)
				return
			self.coada.append(date)
			self.octeti += len(date)
			self._continua()

	def connectionLost(self, motiv):
		if self.deferred.called or self.oprit:
			return
		self.sfarsit = motiv
		self._continua()

	def _continua(self):
		if self.ocupat or self.inchis:
			return
		final = self.oprit or self.sfarsit is not None
		if not self.coada and not final:
			if self.transport is not None:
				self.transport.resumeProducing()
			return
		date, self.coada = self.coada, []
		self.octeti = 0
		self.ocupat = True
		if self.transport is not None:
			self.transport.pauseProducing()
		from twisted.internet import reactor
		def lucru():
			eroare = None
			try:
				if self.fisier is None:
					if not isinstance(self.tinta, (str, bytes, os.PathLike)):
						self.fisier = self.tinta
					elif not self.oprit:
						self.fisier = open(self.tinta, 'wb')
				if not self.oprit:
					for bucata in date:
						self.fisier.write(bucata)
				if final and self.fisier is not None:
					self.fisier.close()
			except Exception:
				eroare = Failure()
				try:
					if self.fisier is not None:
						self.fisier.close()
				except Exception:
					pass
			reactor.callFromThread(self._dupaScriere, final, eroare)
		try:
			reactor.callInThread(lucru)
		except Exception:
			self.ocupat = False
			self.inchis = True
			self.oprit = True
			if self.transport is not None:
				self.transport.abortConnection()
			if not self.deferred.called:
				self.deferred.errback()

	def _dupaScriere(self, final, eroare):
		self.ocupat = False
		if eroare is not None:
			self.eroare = eroare
			self.oprit = True
			self.coada = []
			if self.transport is not None:
				self.transport.abortConnection()
		if final or eroare is not None:
			self.inchis = True
			if self.deferred.called:
				return
			if self.eroare is not None:
				self.deferred.errback(self.eroare)
			elif self.sfarsit is not None and self.sfarsit.check(client.ResponseDone, client.PotentialDataLoss):
				self.deferred.callback(None)
			else:
				self.deferred.errback(self.sfarsit)
			return
		self._continua()


def _primeste(raspuns, fisier, stare=None):
	if not 200 <= raspuns.code < 300:
		def eroare(corp):
			raise error.Error(str(raspuns.code).encode("ascii"), raspuns.phrase, corp)
		return client.readBody(raspuns).addCallback(eroare)
	if fisier is None:
		return client.readBody(raspuns)
	scriere = _Scriere(fisier)
	if stare is not None:
		stare['preluat'] = True
	raspuns.deliverBody(scriere)
	return scriere.deferred


def _cerere(url, fisier=None, method=b"GET", postdata=None, headers=None,
		agent=b"HDSatelit plugin HTTP", timeout=0, cookies=None,
		followRedirect=True, redirectLimit=20, afterFoundGet=False, contextFactory=None, _stare=None):
	from twisted.internet import reactor
	try:
		antete = Headers()
		for nume, valori in (headers or {}).items():
			if not isinstance(valori, (list, tuple)):
				valori = [valori]
			antete.setRawHeaders(_octeti(nume), [_octeti(v) for v in valori])
		if not antete.hasHeader(b"User-Agent"):
			antete.setRawHeaders(b"User-Agent", [_octeti(agent)])
		if cookies and not antete.hasHeader(b"Cookie"):
			valoare = b"; ".join(_octeti(k) + b"=" + _octeti(v) for k, v in cookies.items())
			antete.setRawHeaders(b"Cookie", [valoare])
		optiuni = {}
		if contextFactory is not None:
			politica = contextFactory
			if not IPolicyForHTTPS.providedBy(politica):
				politica = SimpleNamespace(getContext=lambda host, port: contextFactory.getContext())
			optiuni["contextFactory"] = politica
		conexiune = client.Agent(reactor, **optiuni)
		if followRedirect:
			clasa = client.BrowserLikeRedirectAgent if afterFoundGet else client.RedirectAgent
			conexiune = clasa(conexiune, redirectLimit=redirectLimit)
		corp = client.FileBodyProducer(BytesIO(_octeti(postdata))) if postdata is not None else None
		rezultat = conexiune.request(_octeti(method), _octeti(url), antete, corp)
		rezultat.addCallback(_primeste, fisier, _stare)
		if timeout:
			def expirat(valoare, durata):
				return Failure(defer.TimeoutError("Descarcarea a depasit %s secunde" % durata))
			rezultat.addTimeout(timeout, reactor, onTimeoutCancel=expirat)
		return rezultat
	except Exception:
		return defer.fail()


def getPage(url, *args, contextFactory=None, **kwargs):
	return _cerere(url, None, *args, contextFactory=contextFactory, **kwargs)


def downloadPage(url, file, method=b"GET", postdata=None, headers=None,
		agent=b"HDSatelit plugin HTTP", supportPartial=0, timeout=0, cookies=None,
		followRedirect=True, redirectLimit=20, afterFoundGet=False, contextFactory=None):
	if supportPartial:
		return defer.fail(NotImplementedError("Reluarea partiala nu este disponibila"))
	stare = {}
	rezultat = _cerere(url, file, method=method, postdata=postdata, headers=headers,
		agent=agent, timeout=timeout, cookies=cookies, followRedirect=followRedirect,
		redirectLimit=redirectLimit, afterFoundGet=afterFoundGet, contextFactory=contextFactory, _stare=stare)
	if hasattr(file, "close"):
		def inchide(motiv):
			if stare.get('preluat'):
				return motiv
			from twisted.internet.threads import deferToThread
			def lucru():
				try:
					file.close()
				except Exception:
					pass
			return deferToThread(lucru).addBoth(lambda _: motiv)
		rezultat.addErrback(inchide)
	return rezultat


def completeaza():
	"""Nume disparute, descarcare fara disc pe UI si corp HTTP anulabil; Agent si URI raman intacte."""
	puse = []
	if getattr(getattr(client, 'readBody', None), '__module__', None) == 'twisted.web.client':
		client.readBody = _citesteCorp
		puse.append('readBody.anulare')
	for nume in ("_parse", "getPage", "downloadPage"):
		if not hasattr(client, nume):
			functie = globals()[nume]
			if nume != "_parse":
				functie._textOcteti = True
			setattr(client, nume, functie)
			puse.append(nume)
	vechi = getattr(client, 'downloadPage', None)
	if getattr(vechi, '__module__', None) == 'twisted.web.client':
		# API-ul vechi scria fiecare bucata direct din pagePart, pe UI.
		# Optiunile speciale si reluarea partiala raman la implementarea lor.
		def descarca(url, file, *args, **kwargs):
			acceptate = {'method', 'postdata', 'headers', 'agent', 'supportPartial', 'timeout', 'cookies',
				'followRedirect', 'redirectLimit', 'afterFoundGet', 'contextFactory'}
			if args or kwargs.get('supportPartial') or set(kwargs) - acceptate:
				return vechi(url, file, *args, **kwargs)
			return downloadPage(url, file, **kwargs)
		descarca._textOcteti = True
		client.downloadPage = descarca
		puse.append('downloadPage.fundal')
	return puse
