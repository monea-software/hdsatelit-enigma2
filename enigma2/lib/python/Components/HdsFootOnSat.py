# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""AIO missing-feed fallback. Run as a separate program only after exit 4."""
import hashlib
import http.client
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from HdsCopieSetari import _adauga_date, _adauga_dosar, _membru_ar

PACKAGE = "enigma2-plugin-extensions-footonsat"
REPO = "fairbird/FootOnsat"
REV = "646bd3ce50d4dcc26d11f89da5e7cc4c4262a998"
# Sorted (path, byte count, Git blob ID) for the recipe's 2479 files and LICENSE.
DIGEST = "a3ed2ef61e75fceb5167d2251531d1825af7c4321c69322f5509a795c0e1fd71"
LICENSE_DIR = "usr/share/licenses/" + PACKAGE + "/"
WORKERS = 6
_local = threading.local()

# Sort below the official 11.6 feed build so opkg can upgrade this package.
CONTROL = """Package: %s
Version: 11.6~raw646bd3c
Architecture: all
Maintainer: fairbird <https://github.com/fairbird/FootOnsat>
Description: FootOnSat
License: GPL-3.0-or-later
Depends: python3-core, python3-sqlite3, python3-six, python3-beautifulsoup4, python3-difflib, python3-threading, python3-pillow, python3-requests, python3-json, python3-ujson, python3-io, python3-email, python3-datetime, python3-html, python3-twisted-web, ca-certificates, curl, curl-impersonate
Recommends: ffmpeg, gstreamer1.0-plugins-bad-mpegtsmux, alsa-utils-aplay, exteplayer3
""" % PACKAGE


def manifest(tree):
	if tree["sha"] != REV or tree["truncated"]:
		raise ValueError("FootOnSat: Git tree")
	entries = sorted((f["path"], f["size"], f["sha"]) for f in tree["tree"]
		if f["type"] == "blob" and (f["path"] == "LICENSE" or f["path"].startswith("usr/")))
	if hashlib.sha256(json.dumps(entries).encode()).hexdigest() != DIGEST:
		raise ValueError("FootOnSat: SHA-256")
	return entries


def inventory():
	url = "https://api.github.com/repos/%s/git/trees/%s?recursive=1" % (REPO, REV)
	with urllib.request.urlopen(urllib.request.Request(url), timeout=30) as response:
		return manifest(json.load(response))


def raw(path, size):
	# Reuse one TLS connection per worker across thousands of small assets.
	conn = getattr(_local, "connection", None)
	if conn is None:
		conn = _local.connection = http.client.HTTPSConnection("raw.githubusercontent.com", timeout=30)
	try:
		conn.request("GET", path)
		with conn.getresponse() as response:
			if response.status != 200:
				raise OSError("HTTP %d: %s" % (response.status, path))
			return response.read(size + 1)
	except (OSError, http.client.HTTPException):
		conn.close()
		raise


def download(entry):
	path, size, oid = entry
	url = "/%s/%s/%s" % (REPO, REV, urllib.parse.quote(path))
	for attempt in range(4):
		try:
			data = raw(url, size)
			if len(data) != size or hashlib.sha1(b"blob %d\0" % size + data).hexdigest() != oid:
				raise OSError("FootOnSat: " + path)
			return data
		except (OSError, http.client.HTTPException):
			if attempt == 3:
				raise
			time.sleep(attempt + 1)


def payload(archive, entries):
	source = "https://github.com/%s\nrevision %s\n" % (REPO, REV)
	dirs = set()
	for path, _, _ in entries:
		folder = os.path.dirname(path if path != "LICENSE" else LICENSE_DIR + path)
		while folder and folder not in dirs:
			dirs.add(folder)
			folder = os.path.dirname(folder)
	for folder in sorted(dirs):
		_adauga_dosar(archive, "./" + folder)
	_adauga_date(archive, "./" + LICENSE_DIR + "SOURCE", source.encode())
	with ThreadPoolExecutor(max_workers=WORKERS) as pool:
		# Bound outstanding data even on Python versions without map(buffersize).
		for i in range(0, len(entries), WORKERS * 2):
			batch = entries[i:i + WORKERS * 2]
			for (path, _, _), data in zip(batch, pool.map(download, batch)):
				_adauga_date(archive, "./" + (LICENSE_DIR if path == "LICENSE" else "") + path, data)


def package(file, entries):
	control = io.BytesIO()
	with tarfile.open(fileobj=control, mode="w:gz", format=tarfile.GNU_FORMAT) as archive:
		_adauga_date(archive, "./control", CONTROL.encode())
	data = control.getvalue()
	file.write(b"!<arch>\n" + _membru_ar("debian-binary", 4) + b"2.0\n")
	file.write(_membru_ar("control.tar.gz", len(data)) + data)
	if len(data) % 2:
		file.write(b"\n")
	# Write directly into the IPK, then fill in the compressed member size.
	header = file.tell()
	file.write(_membru_ar("data.tar.gz", 0))
	start = file.tell()
	with tarfile.open(fileobj=file, mode="w:gz", format=tarfile.GNU_FORMAT, compresslevel=1) as archive:
		payload(archive, entries)
	size = file.tell() - start
	if size % 2:
		file.write(b"\n")
	file.seek(header)
	file.write(_membru_ar("data.tar.gz", size))


def workspace():
	"""Keep one compressed package, using external storage when tmpfs is small."""
	if shutil.disk_usage(tempfile.gettempdir()).free < 64 << 20:
		from HdsImportSurse import medii
		for medium in medii():
			if medium["fel"] in ("stick", "disc"):
				try:
					path = medium["punct"]
					if shutil.disk_usage(path).free >= 64 << 20:
						return tempfile.TemporaryDirectory(prefix=".hds-fos-", dir=path)
				except OSError:
					continue
	return tempfile.TemporaryDirectory(prefix="hds-fos-")


def install():
	entries = inventory()
	with workspace() as folder:
		path = os.path.join(folder, PACKAGE + ".ipk")
		with open(path, "wb") as file:
			package(file, entries)
		try:
			sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # Tools, for HdsPachete
			from HdsPachete import cu_lista
		except Exception:            # the package goes in as until now, opkg writes its list in place
			def cu_lista(comanda, ruleaza):
				return ruleaza(comanda)
		result = cu_lista(["opkg", "install", path], subprocess.run)         # COR2412A
		if result.returncode:
			return result.returncode
		status = subprocess.run(["opkg", "status", PACKAGE], stdout=subprocess.PIPE, text=True)
		return status.returncode or int(not any(line.startswith("Status: ") and line.endswith(" ok installed")
			for line in status.stdout.splitlines()))


if __name__ == "__main__":
	try:
		sys.exit(install())
	except (OSError, http.client.HTTPException, ValueError, KeyError) as exc:
		print("[HdsFootOnSat]", exc, file=sys.stderr)
		sys.exit(1)
