# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Metadate de eveniment din sursa sau din serviciile proprii ale imaginii."""
from Components.Converter.Converter import Converter
from Components.Converter.Poll import Poll
from Components.Element import cached


class E2MDBEventInfo(Poll, Converter):
	_TEXTE = dict(Title="title", Subtitle="subtitle", Overview="overview", Description="description",
		InfoLine="infoline", Status="status_text", Provider="provider", MediaType="media_type",
		Genres="genres", Runtime="runtime", Rating="rating", Year="year", Cast="cast_short", Crew="crew_short")
	_POZE = dict(Cover=("cover_path",), Backdrop=("backdrop_path",), TitleLogo=("titlelogo_path",),
		Image=("image_path",), Preview=("image_path", "backdrop_path"),
		ImageOrPicon=("image_path", "backdrop_path", "image_or_picon_path"))
	_SEMNE = dict(HasMetadata="source_key", HasCover="cover_path", HasBackdrop="backdrop_path", HasImage="image_path")
	_LUNG = frozenset(("AdvDescription", "AdvancedDescription", "ADV_DESCRIPTION"))
	_CHEI = frozenset(tuple(_TEXTE.values()) + tuple(k for keys in _POZE.values() for k in keys) +
		tuple(_SEMNE.values()) + ("e2mdb_empty", "e2mdb_clear_reason"))

	def __init__(self, arg):
		if arg not in self._TEXTE and arg not in self._POZE and arg not in self._SEMNE and arg not in self._LUNG:
			raise ValueError("E2MDBEventInfo: mod necunoscut %r" % arg)
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.fel = arg
		self._hds_media_cerut = None
		self._hds_afis_cerut = None
		self._gol = False
		self._suspendat = False
		self._imagine = (None, None)
		self.poll_interval = 3000
		self.poll_enabled = True

	@staticmethod
	def _text(value):
		if value is None:
			return ""
		if isinstance(value, (tuple, list)):
			return ", ".join(str(v) for v in value if v is not None)
		return str(value).replace("\r\n", "\n").replace("\r", "\n").replace("\0", "").strip()

	@cached
	def getMetadate(self):
		if self._gol or self._suspendat or self.source is None:
			return {}
		cititor = getattr(self.source, "getMeta", None)
		if callable(cititor):
			rez = {}
			for key in self._CHEI:
				try:
					rez[key] = cititor(key)
				except (AttributeError, TypeError, RuntimeError, KeyError):
					pass
			return {} if rez.get("e2mdb_empty") or rez.get("e2mdb_clear_reason") else rez
		from Components import HdsMediaTema as M, HdsAfiseTema as A, HdsDespreFilm as D
		nume = M.titlu(self.source)
		if not nume:
			self._hds_media_cerut = self._hds_afis_cerut = None
			return {}
		local = M.solicita(nume, self)
		if local is None:
			return {}
		info = {str(k).lower(): v for k, v in local.get("info", {}).items()}
		poze = dict(local.get("poze", {}))
		remote = {}
		if not info or not poze.get("poster"):
			remote = A.solicita(A.descriere(self.source), self) or {}
		fisa = remote.get("fisa") or {}
		for key, value in remote.get("poze", {}).items():
			poze.setdefault(key, value)
		rez = dict(title=info.get("title") or fisa.get("titlu") or nume,
			subtitle=fisa.get("descriere_scurta"), overview=info.get("plot") or fisa.get("rezumat"),
			description=info.get("plot") or fisa.get("rezumat"), year=info.get("year") or fisa.get("an"),
			genres=info.get("genre") or fisa.get("genuri"), runtime=info.get("runtime") or
				("%s min" % fisa["durata_min"] if fisa.get("durata_min") else ""),
			rating=info["imdbrating"] if info.get("imdbrating") not in (None, "", "N/A") else D.randNote(fisa),
			cast_short=info.get("actors") or fisa.get("actori"), crew_short=info.get("director") or fisa.get("regie"),
			provider=fisa.get("surse"), media_type=info.get("type"), infoline=D.randDetalii(fisa),
			source_key=nume if info or fisa else "", cover_path=poze.get("poster"), backdrop_path=poze.get("backdrop"))
		return rez

	metadate = property(getMetadate)

	@cached
	def getText(self):
		meta = self.metadate
		if self.fel in self._TEXTE:
			return self._text(meta.get(self._TEXTE[self.fel]))
		if self.fel in self._SEMNE:
			return "1" if self.boolean else ""
		if self.fel in self._LUNG:
			try:
				from builtins import _
			except ImportError:
				_ = lambda text: text
			return "\n\n".join(_(title) + "\n" + self._text(meta[key]) for title, key in
				(("Description", "description"), ("Cast", "cast_short"), ("Crew", "crew_short")) if self._text(meta.get(key)))
		return ""

	text = property(getText)

	@cached
	def getBoolean(self):
		key = self._SEMNE.get(self.fel)
		return bool(self.metadate.get(key)) if key else False

	boolean = property(getBoolean)

	@cached
	def getPixmap(self):
		meta = self.metadate
		path = next((self._text(meta.get(k)) for k in self._POZE.get(self.fel, ()) if meta.get(k)), "")
		if not path:
			self._imagine = (None, None)
			return None
		if self._imagine[0] != path or self._imagine[1] is None:
			try:
				from Tools.LoadPixmap import LoadPixmap
				pixmap = LoadPixmap(path, cached=False, autoDetect=True)
			except (OSError, ValueError, RuntimeError):
				pixmap = None
			self._imagine = (path, pixmap)
		return self._imagine[1]

	pixmap = property(getPixmap)

	def hdsMediaActualizata(self):
		if not self._gol and self.source is not None:
			self.changed((self.CHANGED_ALL,))

	def changed(self, what):
		if what[0] != self.CHANGED_POLL:
			self._gol = what[0] == self.CHANGED_CLEAR
			self._imagine = (None, None)
		if self._gol:
			self._hds_media_cerut = self._hds_afis_cerut = None
			self._imagine = (None, None)
		Converter.changed(self, what)

	def doSuspend(self, suspended):
		self._suspendat = bool(suspended)
		if suspended:
			self._hds_media_cerut = self._hds_afis_cerut = None
			self._imagine = (None, None)
		Poll.doSuspend(self, suspended)

	def destroy(self):
		self._gol = True
		self._hds_media_cerut = self._hds_afis_cerut = None
		self._imagine = (None, None)
		Poll.destroy(self)
