# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Client Microsoft pentru pagini de subtitrare, fara server intermediar.

Jetonul de sesiune ramane numai in memorie. Un singur lucrator il pregateste
si il innoieste; randurile aceleiasi pagini sunt cerute in paralel, in ordine.
"""
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from http.cookies import SimpleCookie
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PAGINA = 'https://www.bing.com/translator'
TRADUCERE = 'https://www.bing.com/ttranslatev3'
AGENT = 'Mozilla/5.0'
LIMBI = {'auto': 'auto-detect', 'zh': 'zh-Hans', 'no': 'nb', 'sr': 'sr-Latn'}

class Eroare(Exception):
	def __init__(self, fel, cod=None, prima=False):
		self.fel, self.cod, self.prima = fel, cod, prima
		super().__init__(fel)

def _http(adresa, corp, antete, termen):
	try:
		with urlopen(Request(adresa, data=corp, headers=antete), timeout=termen) as r:
			cookie = SimpleCookie()
			for h in r.headers.get_all('Set-Cookie', []):
				cookie.load(h)
			return r.status, r.read(), '; '.join('%s=%s' % (k,v.value) for k,v in cookie.items())
	except HTTPError as e:
		cod = e.code
		e.close()
		raise Eroare('http', cod) from None
	except (OSError, URLError) as e:
		raise Eroare('termen' if isinstance(e, TimeoutError) or isinstance(getattr(e, 'reason', None), TimeoutError)
			else 'retea') from None

class Client:
	def __init__(self, http=None, ceas=None):
		self.http, self.ceas = http or _http, ceas or time.monotonic
		self.lacat = threading.Lock()
		self.gata, self.trezire, self.stop = threading.Event(), threading.Event(), threading.Event()
		self.jeton, self.fir, self.prima = None, None, True
		self.locuri = threading.BoundedSemaphore(5)
		self.pool = ThreadPoolExecutor(max_workers=5, thread_name_prefix='HdsMicrosoftRand')

	def pregateste(self):
		with self.lacat:
			if self.stop.is_set() or self.fir is not None:
				return
			self.fir = threading.Thread(target=self._fundal, name='HdsMicrosoftJeton', daemon=True)
			self.fir.start()

	def _fundal(self):
		while not self.stop.is_set():
			try:
				cod, date, cookie = self.http(PAGINA, None, {'User-Agent': AGENT}, 10)
				h = date.decode('utf-8', 'replace')
				ig = re.search(r'IG\s*:\s*"([A-Za-z0-9]+)"', h)
				pair = re.search(r'params_AbusePreventionHelper\s*=\s*\[\s*(\d+)\s*,\s*"([^"]+)"', h)
				iid = re.search(r'data-iid="([^"]+)"', h)
				if cod != 200 or not ig or not pair:
					raise Eroare('raspuns')
				with self.lacat:
					if self.stop.is_set():
						return
					self.jeton = (ig.group(1), pair.group(1), pair.group(2),
						iid.group(1) if iid else 'translator.5023', cookie)
					self.gata.set()
				durata = 1200
			except Exception:
				# Nici continutul paginii, nici jetonul/cookie nu ajung in jurnal.
				durata = 10
			self.trezire.wait(durata)
			self.trezire.clear()

	def _rand(self, text, sursa, tinta, jeton, sfarsit):
		ig, key, token, iid, cookie = jeton
		url = TRADUCERE + '?' + urlencode({'isVertical': 1, 'IG': ig, 'IID': iid})
		corp = urlencode({'fromLang': LIMBI.get(sursa, sursa) or 'auto-detect',
			'to': LIMBI.get(tinta, tinta), 'text': text, 'token': token, 'key': key}).encode('utf-8')
		cod, date, _ = self.http(url, corp, {'User-Agent': AGENT, 'Cookie': cookie,
			'Referer': PAGINA, 'Content-Type': 'application/x-www-form-urlencoded'}, max(0.001, sfarsit - self.ceas()))
		if cod != 200:
			raise Eroare('http', cod)
		try:
			out = json.loads(date)[0]['translations'][0]['text']
			if not isinstance(out, str) or (text and not out):
				raise ValueError()
			return out
		except (ValueError, TypeError, KeyError, IndexError):
			raise Eroare('raspuns') from None

	def traduce(self, texte, sursa, tinta, termen=8):
		self.pregateste()
		with self.lacat:
			prima, self.prima = self.prima, False
		sfarsit = self.ceas()+termen
		futures=[]
		try:
			if self.stop.is_set() or not self.gata.wait(max(0,sfarsit-self.ceas())):
				raise Eroare('termen')
			with self.lacat:
				jeton=self.jeton
			for text in texte:
				if not self.locuri.acquire(timeout=max(0,sfarsit-self.ceas())):
					raise Eroare('termen')
				try:
					future = self.pool.submit(self._rand, text, sursa, tinta, jeton, sfarsit)
					future.add_done_callback(lambda f: self.locuri.release())
					futures.append(future)
				except Exception:
					self.locuri.release()
					raise
			_, pending = wait(futures,timeout=max(0,sfarsit-self.ceas())) if futures else (set(),set())
			if pending:
				raise Eroare('termen')
			return [f.result() for f in futures]
		except Eroare as e:
			e.prima = prima
			if e.cod in (401,403):
				with self.lacat:
					if self.jeton is jeton:
						self.gata.clear(); self.trezire.set()
			raise
		finally:
			for f in futures:
				f.cancel()

	def inchide(self):
		self.stop.set(); self.trezire.set()
		self.pool.shutdown(wait=False, cancel_futures=True)

_client = None
_lacat = threading.Lock()
def instanta():
	global _client
	with _lacat:
		if _client is None:
			_client=Client()
		return _client

def pregateste():
	instanta().pregateste()

def traduce(texte, sursa, tinta, termen=8):
	return instanta().traduce(texte,sursa,tinta,termen)
