# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""SVG local -> pixmap nativ, prin API-urile publice librsvg si Cairo."""
import ctypes as C
import math
import os
import tempfile
from collections import OrderedDict

PIXELI_MAXIMI = 4 * 1024 * 1024
CACHE_PIXELI = 1024 * 1024
FISIER_MAXIM = 4 * 1024 * 1024
_biblioteci = None
_cache = OrderedDict()
_pixeli = 0
_anuntate = set()


class _Dreptunghi(C.Structure):

	_fields_ = [(n, C.c_double) for n in ("x", "y", "width", "height")]


class _Dimensiuni(C.Structure):

	_fields_ = [("width", C.c_int), ("height", C.c_int), ("em", C.c_double), ("ex", C.c_double)]


def _api():
	global _biblioteci
	if _biblioteci is not None:
		return _biblioteci
	r = C.CDLL("librsvg-2.so.2")
	c = C.CDLL("libcairo.so.2")
	g = C.CDLL("libgobject-2.0.so.0")
	l = C.CDLL("libglib-2.0.so.0")
	def leaga(lib, nume, rezultat, *argumente):
		f = getattr(lib, nume)
		f.restype, f.argtypes = rezultat, argumente
	leaga(r, "rsvg_handle_new_from_file", C.c_void_p, C.c_char_p, C.POINTER(C.c_void_p))
	leaga(r, "rsvg_handle_set_dpi", None, C.c_void_p, C.c_double)
	leaga(r, "rsvg_handle_get_dimensions", None, C.c_void_p, C.POINTER(_Dimensiuni))
	leaga(r, "rsvg_handle_render_document", C.c_int, C.c_void_p, C.c_void_p, C.POINTER(_Dreptunghi), C.POINTER(C.c_void_p))
	leaga(c, "cairo_image_surface_create", C.c_void_p, C.c_int, C.c_int, C.c_int)
	leaga(c, "cairo_surface_status", C.c_int, C.c_void_p)
	leaga(c, "cairo_create", C.c_void_p, C.c_void_p)
	leaga(c, "cairo_status", C.c_int, C.c_void_p)
	leaga(c, "cairo_surface_write_to_png", C.c_int, C.c_void_p, C.c_char_p)
	leaga(c, "cairo_destroy", None, C.c_void_p)
	leaga(c, "cairo_surface_destroy", None, C.c_void_p)
	leaga(g, "g_object_unref", None, C.c_void_p)
	leaga(l, "g_error_free", None, C.c_void_p)
	_biblioteci = r, c, g, l
	return _biblioteci


def _marime(r, obiect, width, height):
	# get_dimensions este disponibil si pe receptoarele cu librsvg anterior lui 2.52.
	d = _Dimensiuni()
	r.rsvg_handle_get_dimensions(obiect, C.byref(d))
	iw, ih = max(1, d.width), max(1, d.height)
	w, h = float(width or 0), float(height or 0)
	if not math.isfinite(w) or not math.isfinite(h) or w < 0 or h < 0:
		raise ValueError("dimensiuni SVG nevalide")
	if not w and not h:
		w, h = iw, ih
	elif not w:
		w = h * iw / ih
	elif not h:
		h = w * ih / iw
	w, h = math.ceil(w), math.ceil(h)
	if w <= 0 or h <= 0 or w > 4096 or h > 4096 or w * h > PIXELI_MAXIMI:
		raise ValueError("SVG depaseste limita de pixeli")
	return w, h


def rasterizeaza(cale, destinatie, width=0, height=0, halign="center"):
	"""Scrie PNG cu alpha; intoarce dimensiunile. Niciun widget sau cod al temei."""
	if os.stat(cale).st_size > FISIER_MAXIM:
		raise ValueError("fisier SVG prea mare")
	r, c, g, l = _api()
	obiect = suprafata = context = None
	eroare = C.c_void_p()
	try:
		obiect = r.rsvg_handle_new_from_file(os.fsencode(cale), C.byref(eroare))
		if not obiect:
			raise ValueError("document SVG nevalid")
		r.rsvg_handle_set_dpi(obiect, 96.0)
		w, h = _marime(r, obiect, width, height)
		suprafata = c.cairo_image_surface_create(0, w, h)  # ARGB32, initial transparent
		if not suprafata or c.cairo_surface_status(suprafata):
			raise ValueError("nu se poate crea suprafata SVG")
		context = c.cairo_create(suprafata)
		if not context or c.cairo_status(context):
			raise ValueError("nu se poate crea contextul SVG")
		viewport = _Dreptunghi(0, 0, w, h)
		if halign in ("left", "right"):
			dimensiuni = _Dimensiuni()
			r.rsvg_handle_get_dimensions(obiect, C.byref(dimensiuni))
			iw, ih = max(1, dimensiuni.width), max(1, dimensiuni.height)
			factor = min(w / iw, h / ih)
			vw, vh = iw * factor, ih * factor
			x = w - vw if halign == "right" else 0
			viewport = _Dreptunghi(x, (h - vh) / 2, vw, vh)
		if not r.rsvg_handle_render_document(obiect, context, C.byref(viewport), C.byref(eroare)):
			raise ValueError("randare SVG esuata")
		if c.cairo_surface_write_to_png(suprafata, os.fsencode(destinatie)):
			raise OSError("scriere PNG esuata")
		return w, h
	finally:
		if context:
			c.cairo_destroy(context)
		if suprafata:
			c.cairo_surface_destroy(suprafata)
		if obiect:
			g.g_object_unref(obiect)
		if eroare.value:
			l.g_error_free(eroare)


def loadSVG(filename, width=0, height=0, cached=True, halign="center"):
	"""Acelasi tip gPixmap ca loadPNG; cache limitat si invalidat la schimbarea SVG."""
	global _pixeli
	try:
		filename = os.fspath(filename)
		st = os.stat(filename)
		cheie = (filename, st.st_mtime_ns, st.st_size, float(width or 0), float(height or 0), halign)
		if cached and cheie in _cache:
			_cache.move_to_end(cheie)
			return _cache[cheie][0]
		from enigma import loadPNG
		with tempfile.TemporaryDirectory(prefix="hds-svg-") as dosar:
			png = os.path.join(dosar, "imagine.png")
			w, h = rasterizeaza(filename, png, width, height, halign)
			pixmap = loadPNG(png)
		if pixmap is not None and cached and w * h <= CACHE_PIXELI:
			while _cache and _pixeli + w * h > CACHE_PIXELI:
				_veche, (_p, n) = _cache.popitem(last=False)
				_pixeli -= n
			_cache[cheie] = pixmap, w * h
			_pixeli += w * h
		return pixmap
	except (OSError, ValueError, TypeError, AttributeError) as e:
		motiv = str(e)
		if motiv not in _anuntate and len(_anuntate) < 12:
			_anuntate.add(motiv)
			print("[HdsSvg] %s: %s" % (filename, motiv))
		# Coada existenta accepta numai biblioteci cunoscute din feedurile imaginii.
		if isinstance(e, OSError) and "cannot open shared object file" in motiv:
			try:
				from Components.HdsModuleLipsa import cereBiblioteca
				cereBiblioteca(motiv.split(":", 1)[0], __file__, "SVG", "incarcare imagine")
			except Exception:
				pass
		return None
