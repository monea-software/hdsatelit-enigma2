# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Route plain subtitle OCR on MIPS to the resident glyph cache, scoped to the requesting extension."""

import hashlib
import io
import os
import socket
import subprocess
import sys
import threading
import time

if __package__:
	from Components import HdsOcrSubtitrari as ocr
else:
	# The standalone client has no Enigma2 runtime and must not initialize Components.
	import HdsOcrSubtitrari as ocr

BINAR = ocr.BINAR
DOSAR = "/tmp"
PYTHON = "/usr/bin/python3"
_MAX = 2 * 1024 * 1024
_PALETA = (0,) + tuple(0xff000000 + i * 65793 for i in range(1, 256))
_servicii = {}
_lacat = threading.Lock()


def _cerere(args, kw):
	"""Only the CLI's plain UTF-8 output. Keep other readers, configs and formats untouched."""
	if not isinstance(args, (tuple, list)) or len(args) < 3 or not all(isinstance(a, str) for a in args):
		return
	if args[0] not in ("tesseract", "/usr/bin/tesseract") or args[2] not in ("stdout", "-"):
		return
	if (kw.get("shell") or kw.get("executable") or kw.get("cwd") or kw.get("preexec_fn")
			or kw.get("user") is not None or kw.get("group") is not None):
		return
	options = {}
	for i in range(3, len(args), 2):
		if i + 1 == len(args) or args[i] in options or args[i] not in ("-l", "--psm", "--oem", "--tessdata-dir", "--dpi"):
			return
		options[args[i]] = args[i + 1]
	if (options.get("--psm", "6") not in ("6", "7") or options.get("--oem", "1") not in ("1", "3")
			or not options.get("--dpi", "300").isdecimal()):
		return
	model = options.get("-l", "eng")
	code = ocr.codProtocol(model)
	if ocr.LIMBA_MODEL.get(code) != model or len(model) > 8 or model in ("osd", "equ"):
		return
	env = kw.get("env") if kw.get("env") is not None else os.environ
	path = options.get("--tessdata-dir") or env.get("TESSDATA_PREFIX")
	if path and not isinstance(path, str):
		return
	return args[1], model, path


def _model(model, path):
	for folder in ([path] if path else [ocr.TESSDATA, "/tmp/hds-ocr-modele", "/usr/share/hds-ocr/descarcate",
			"/usr/share/tessdata", "/usr/share/tesseract-ocr/5/tessdata"]):
		if os.path.isfile(os.path.join(folder, model + ".traineddata")):
			return os.path.abspath(folder)


def _culege(path, service):
	service.proces.wait()
	with _lacat:
		if _servicii.get(path) is service:
			del _servicii[path]


def _conecteaza(folder, deadline):
	# A plugin may ship its own language data. Do not mix it with the TV's models or supersede its pages.
	key = hashlib.sha256(os.fsencode(folder)).hexdigest()[:16]
	path = os.path.join(DOSAR, "hds-ocr-ext-" + key + ".sock")
	started = False
	until = min(deadline, time.monotonic() + .35)
	while True:
		conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
		try:
			conn.settimeout(max(.001, until - time.monotonic()))
			conn.connect(path)
			return conn
		except OSError as exc:
			conn.close()
			if not isinstance(exc, (FileNotFoundError, ConnectionRefusedError)) or time.monotonic() >= until:
				raise
			if not started:
				with _lacat:
					if path not in _servicii:
						if _servicii:
							# A different data directory is still in use. Do not start a second engine on MIPS.
							raise
						service = ocr.Serviciu(BINAR, path, folder, idle_exit_s=60, extra=["--max-models", "1"])
						if not service.porneste():
							raise
						_servicii[path] = service
						threading.Thread(target=_culege, args=(path, service), daemon=True).start()
				started = True
			time.sleep(.01)


def _citeste(request, data, timeout):
	from PIL import Image
	source, model, path = request
	deadline = time.monotonic() + timeout
	folder = _model(model, path)
	if not folder:
		return
	if source in ("stdin", "-"):
		if not isinstance(data, bytes) or len(data) > _MAX:
			return
		source = io.BytesIO(data)
	elif not os.path.isfile(source) or os.path.getsize(source) > _MAX:
		return
	with Image.open(source, formats=("PNG", "PPM", "BMP", "JPEG", "TIFF")) as im:
		if im.width > 2048 or im.height > 320 or getattr(im, "n_frames", 1) != 1:
			return
		if "A" in im.getbands() or "transparency" in im.info:
			im = im.convert("RGBA")
			bg = Image.new("L", im.size, 0)
			bg.paste(im.convert("L"), mask=im.getchannel("A"))
			im = bg
		gray = im.convert("L")
		if sum(gray.histogram()[128:]) > gray.width * gray.height // 2:
			gray = gray.point(list(range(255, -1, -1)))
		pixels = gray.tobytes()
	reader = ocr.Cititor()
	with _conecteaza(folder, deadline) as conn:
		left = deadline - time.monotonic()
		if left < .01:
			return
		conn.settimeout(left)
		conn.sendall(ocr.codeazaCerere(1, 1, gray.width, gray.height, _PALETA, pixels,
			ocr.codProtocol(model), timeout_ms=int(left * 1000)))
		while time.monotonic() < deadline:
			conn.settimeout(max(.001, deadline - time.monotonic()))
			buf = conn.recv(65536)
			if not buf:
				return
			for kind, body in reader.adauga(buf):
				if kind != ocr.MSG_RESULT:
					return
				result = ocr.decodeazaRezultat(body)
				if result["request_id"] != 1 or result["generatie"] != 1 or not ocr.decizie([result], model)[0]:
					return
				return "\n".join(line["text"] for line in ocr.randuriPagina([result]))


def _rapid(cmd, kw):
	req = _cerere(cmd, kw)
	if not req or threading.current_thread() is threading.main_thread():
		return
	if kw.get("text") or kw.get("encoding") or kw.get("universal_newlines") or kw.get("errors"):
		return
	if kw.get("capture_output") and (kw.get("stdout") is not None or kw.get("stderr") is not None):
		return
	if req[0] not in ("stdin", "-") and kw.get("input") is not None:
		return
	if kw.get("stdin") is not None or any(k not in ("stdout", "stderr", "input", "env", "timeout",
			"check", "capture_output", "close_fds", "shell", "stdin", "text") for k in kw):
		return
	try:
		start = time.monotonic()
		timeout = kw.get("timeout")
		if timeout is not None and timeout <= 0:
			return
		text = _citeste(req, kw.get("input"), min(4., timeout) if timeout is not None else 4.)
		if text:
			return (text + "\n").encode("utf-8")
	except Exception:
		# Missing optional decoder, invalid image or an unavailable service: use the original invocation.
		pass
	if isinstance(kw.get("timeout"), (int, float)):
		kw["timeout"] = max(0, kw["timeout"] - (time.monotonic() - start))


def _cli():
	"""Popen callers need real file descriptors, signals and a real exit status."""
	cmd = sys.argv[1:]
	data = None
	try:
		request = _cerere(cmd, {})
		if request[0] in ("stdin", "-"):
			data = sys.stdin.buffer.read(_MAX + 1)
		import contextlib
		with open(os.devnull, "w") as log, contextlib.redirect_stdout(log):
			out = _citeste(request, data, 4.)
	except Exception:
		out = None
	if out:
		sys.stdout.buffer.write((out + "\n").encode())
		return
	if data is not None:
		# Restore stdin before exec so a failed decode never consumes the original reader's input.
		import tempfile
		with tempfile.TemporaryFile() as f:
			f.write(data)
			if len(data) > _MAX:
				import shutil
				shutil.copyfileobj(sys.stdin.buffer, f)
			f.seek(0)
			os.dup2(f.fileno(), 0)
	os.execvp(cmd[0], cmd)


_CLIENT = """import os, sys
sys.path.append(sys.argv.pop(1))
try:
    import HdsOcrExtensii as client
except Exception:
    os.execvp(sys.argv[2], sys.argv[2:])
sys.path.pop()
client.DOSAR = sys.argv.pop(1)
client._cli()
"""


class _Procese:
	"""Leave the shared subprocess module and all unrelated commands alone."""

	def __getattr__(self, name):
		return getattr(subprocess, name)

	def Popen(self, args, *rest, **kw):
		if (not rest and kw.get("stdout") == subprocess.PIPE and _cerere(args, kw)
				and os.access(BINAR, os.X_OK) and os.access(PYTHON, os.X_OK)):
			args = [PYTHON, "-I", "-c", _CLIENT, os.path.dirname(__file__), DOSAR] + list(args)
		return subprocess.Popen(args, *rest, **kw)

	def check_output(self, args, *rest, **kw):
		if not rest and "stdout" not in kw and "check" not in kw:
			out = _rapid(args, kw)
			if out:
				return out
		return subprocess.check_output(args, *rest, **kw)

	def run(self, args=None, *rest, **kw):
		if args is None:
			return subprocess.run(*rest, **kw)
		if not rest and (kw.get("stdout") == subprocess.PIPE or kw.get("capture_output")):
			out = _rapid(args, kw)
			if out:
				err = b"" if kw.get("capture_output") or kw.get("stderr") == subprocess.PIPE else None
				return subprocess.CompletedProcess(args, 0, out, err)
		return subprocess.run(args, *rest, **kw)


def _leaga(plugin):
	proxy = _Procese()
	changed = False
	for name, obj in list(vars(plugin).items()):
		if obj is subprocess:
			setattr(plugin, name, proxy)
		elif obj is subprocess.check_output or obj is subprocess.run or obj is subprocess.Popen:
			setattr(plugin, name, getattr(proxy, obj.__name__))
		else:
			continue
		changed = True
	return changed


def adapteaza(plugin):
	if not os.uname().machine.startswith("mips"):
		return
	changed = _leaga(plugin)
	package = getattr(plugin, "__package__", "")
	if package and package.startswith("Plugins.Extensions.") and package.count(".") == 2:
		# A reader may live in a sibling module already loaded by plugin.py.
		for name, module in list(sys.modules.items()):
			if name.startswith(package + ".") and module is not plugin and module is not None:
				changed |= _leaga(module)
	if changed and not os.access(BINAR, os.X_OK):
		from Components.HdsLimbaRestaurare import cereOcr
		cereOcr()
