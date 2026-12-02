# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Interfata URLopener pentru extensiile vechi, pe clientul HTTP actual al lui Python."""


class URLopener:
	version = "HDSatelit"

	def __init__(self, proxies=None, **kwargs):
		self.proxies = proxies
		self.addheaders = [("User-Agent", self.version)]
		self.tempfiles = []
		self.timeout = kwargs.pop("timeout", 30)
		self._context = kwargs.pop("context", None)
		if kwargs:
			raise TypeError("argumente URLopener necunoscute: %s" % ", ".join(kwargs))

	def addheader(self, name, value):
		self.addheaders.append((name, value))

	def open(self, fullurl, data=None):
		from urllib.error import HTTPError
		from urllib.request import Request, ProxyHandler, HTTPSHandler, build_opener
		handlers = []
		if self.proxies is not None:
			handlers.append(ProxyHandler(self.proxies))
		if self._context is not None:
			handlers.append(HTTPSHandler(context=self._context))
		if isinstance(data, str):
			data = data.encode("utf-8")
		request = Request(fullurl, data=data, headers=dict(self.addheaders))
		try:
			return build_opener(*handlers).open(request, timeout=self.timeout)
		except HTTPError as error:
			method = getattr(self, "http_error_%d" % error.code, self.http_error_default)
			try:
				return method(fullurl, error, error.code, error.reason, error.headers)
			except BaseException:
				error.close()
				raise

	def http_error_default(self, url, fp, errcode, errmsg, headers):
		from urllib.error import HTTPError
		if isinstance(fp, HTTPError):
			raise fp
		raise HTTPError(url, errcode, errmsg, headers, fp)

	def retrieve(self, url, filename=None, reporthook=None, data=None):
		import os
		import tempfile
		from urllib.error import ContentTooShortError
		with self.open(url, data) as response:
			headers = response.info()
			try:
				total = int(headers.get("Content-Length", -1))
			except (ValueError, TypeError):
				total = -1
			if filename is None:
				fd, filename = tempfile.mkstemp(prefix="hds-url-")
				os.close(fd)
				self.tempfiles.append(filename)
			filename = os.fspath(filename)
			blocksize, count, received = 8192, 0, 0
			if reporthook is not None:
				reporthook(0, blocksize, total)
			with open(filename, "wb") as output:
				while True:
					block = response.read(blocksize)
					if not block:
						break
					output.write(block)
					received += len(block)
					count += 1
					if reporthook is not None:
						reporthook(count, blocksize, total)
			if total >= 0 and received < total:
				raise ContentTooShortError("raspuns HTTP incomplet", (filename, headers))
			return filename, headers

	def cleanup(self):
		import os
		for filename in self.tempfiles[:]:
			try:
				os.unlink(filename)
			except FileNotFoundError:
				pass
			self.tempfiles.remove(filename)

	close = cleanup


class FancyURLopener(URLopener):
	def http_error_default(self, url, fp, errcode, errmsg, headers):
		return fp


def instaleaza():
	"""Numai numele eliminate din biblioteca standard; un nume existent ramane al ei."""
	import urllib.request
	for name, cls in (("URLopener", URLopener), ("FancyURLopener", FancyURLopener)):
		if not hasattr(urllib.request, name):
			setattr(urllib.request, name, cls)
