# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Unary Riva calls over TLS. One stream per connection, no gRPC runtime."""

import json
import os
import shutil
import socket
import ssl
import struct
import subprocess
import threading
import time

_HOST = "grpc.nvcf.nvidia.com"
_WHISPER = "b702f636-f60c-4a3d-a6f4-f3568c13bd7d"
_MAGPIE = "877104f7-e885-42b9-8de8-f6e4c6303969"
_VOICES = {"ar": "AR-XA.Sofia", "de": "DE-DE.Pascal", "en": "EN-US.Aria", "es": "ES-US.Isabela",
	"fr": "FR-FR.Louise", "hi": "HI-IN.Siwei", "it": "IT-IT.Isabela", "ja": "JA-JP.HouZhen",
	"ko": "KO-KR.Louise", "pt": "PT-BR.Diego", "vi": "VI-VN.Long", "zh": "ZH-CN.Siwei"}
_MAX = 2 ** 20


def _integer(n, bits=7):
	mask = (1 << bits) - 1
	if n < mask:
		return bytes([n])
	buf = bytearray([mask])
	n -= mask
	while n >= 128:
		buf.append(128 | (n & 127))
		n >>= 7
	buf.append(n)
	return bytes(buf)


def _literal(value):
	raw = value.encode("ascii")
	return _integer(len(raw)) + raw


def _read_number(data, pos, mask=127):
	n = data[pos] & mask
	pos += 1
	if n == mask:
		for shift in range(0, 35, 7):
			v = data[pos]
			pos += 1
			n += (v & 127) << shift
			if v < 128:
				break
		else:
			raise ValueError("HPACK integer")
	return n, pos


def _string(data, pos):
	huffman = data[pos] & 128
	size, pos = _read_number(data, pos)
	if pos + size > len(data):
		raise ValueError("HPACK string")
	return data[pos:pos + size], pos + size, huffman


def _status(data):
	# SETTINGS_HEADER_TABLE_SIZE=0: no dynamic references. Only grpc-status and
	# numeric values matter. RFC 7541 Appendix B codes for digits 0..9.
	pos = 0
	while pos < len(data):
		tag = data[pos]
		if tag & 128 or 32 <= tag < 64:
			index, pos = _read_number(data, pos, 127 if tag & 128 else 31)
			if tag & 128 and index in (12, 13, 14):
				return {12: 400, 13: 404, 14: 500}[index]
			continue
		index, pos = _read_number(data, pos, 63 if tag & 64 else 15)
		name = b""
		if not index:
			name, pos, compressed = _string(data, pos)
			if compressed and name == bytes.fromhex("9acac8b21234da8f"):
				name = b"grpc-status"
		value, pos, compressed = _string(data, pos)
		if name == b"grpc-status" or index == 8:
			if compressed:
				bits = "".join(format(x, "08b") for x in value)
				number = ""
				while len(bits) >= 5 and not all(x == "1" for x in bits):
					short = int(bits[:5], 2)
					number += str(short if short < 3 else int(bits[:6], 2) - 22)
					bits = bits[5 if short < 3 else 6:]
				value = number
			code = int(value)
			if name:
				return {0: 200, 3: 400, 4: 504, 5: 404, 7: 401, 8: 429, 14: 503, 16: 401}.get(code, 502)
			if code != 200:
				return code


def _frame(kind, flags, stream, payload=b""):
	return len(payload).to_bytes(3, "big") + struct.pack(">BBI", kind, flags, stream) + payload


def _exchange(conn, headers, body, deadline):
	# Increase both receive windows for speech. Respect the peer's stream and
	# connection credit independently when uploading audio.
	def read(size):
		buf = bytearray()
		while len(buf) < size:
			left = deadline - time.monotonic()
			if left <= 0:
				raise TimeoutError()
			conn.settimeout(left)
			chunk = conn.recv(size - len(buf))
			if not chunk:
				raise OSError("HTTP/2 EOF")
			buf.extend(chunk)
		return bytes(buf)

	conn.sendall(b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n" +
		_frame(4, 0, 0, struct.pack(">HIHI", 1, 0, 4, _MAX)) +
		_frame(8, 0, 0, struct.pack(">I", _MAX - 65535)) + _frame(1, 4, 1, headers))
	body = b"\0" + struct.pack(">I", len(body)) + body
	sent = 0
	windows = [65535, 65535]
	initial = 65535
	result, block = bytearray(), bytearray()
	status = None
	ended = False
	while True:
		while sent < len(body) and min(windows) > 0:
			n = min(16384, len(body) - sent, *windows)
			conn.sendall(_frame(0, int(sent + n == len(body)), 1, body[sent:sent + n]))
			sent += n
			windows[0] -= n
			windows[1] -= n
		head = read(9)
		size = int.from_bytes(head[:3], "big")
		kind, flags, stream = struct.unpack(">BBI", head[3:])
		if size > 16384:
			raise ValueError("frame")
		data = read(size)
		if kind == 4 and not flags & 1:
			for setting, value in struct.iter_unpack(">HI", data):
				if setting == 4:
					windows[1] += value - initial
					initial = value
			conn.sendall(_frame(4, 1, 0))
		elif kind == 8 and stream in (0, 1):
			windows[stream] += int.from_bytes(data, "big") & 0x7fffffff
		elif kind == 6 and not flags & 1:
			conn.sendall(_frame(6, 1, 0, data))
		elif kind in (7, 3):
			return 503, b""
		elif stream == 1 and kind in (0, 1, 9):
			if kind != 9:
				ended = flags & 1
				if flags & 8:
					data = data[1:len(data) - data[0]]
			if kind == 0:
				result.extend(data)
				if len(result) > _MAX:
					raise ValueError("audio size")
			else:
				block.extend(data[5:] if kind == 1 and flags & 32 else data)
				if len(block) > 65536:
					raise ValueError("headers")
				if not flags & 4:
					continue
				status = _status(block)
				block.clear()
				if status and status != 200:
					return status, b""
			if ended:
				break
	if status != 200 or len(result) < 5 or result[0] or int.from_bytes(result[1:5], "big") != len(result) - 5:
		raise ValueError("gRPC envelope")
	return 200, bytes(result[5:])


def _call(key, function, path, body, timeout):
	deadline = time.monotonic() + timeout
	# Indexed POST and https, never index credentials.
	headers = b"\x83\x87" + b"".join(b"\x10" + _literal(k) + _literal(v) for k, v in (
		(":authority", _HOST), (":path", path), ("content-type", "application/grpc"), ("te", "trailers"),
		("function-id", function), ("authorization", "Bearer " + key)))
	ctx = ssl.create_default_context()
	ctx.set_alpn_protocols(["h2"])
	with socket.create_connection((_HOST, 443), timeout=timeout) as sock:
		sock.settimeout(max(0.01, deadline - time.monotonic()))
		with ctx.wrap_socket(sock, server_hostname=_HOST) as conn:
			if conn.selected_alpn_protocol() != "h2":
				raise OSError("ALPN")
			return _exchange(conn, headers, body, deadline)


def _varint(n):
	buf = bytearray()
	while n >= 128:
		buf.append(128 | (n & 127))
		n >>= 7
	buf.append(n)
	return bytes(buf)


def _field(i, v):
	if isinstance(v, int):
		return _varint(i << 3) + _varint(v)
	if isinstance(v, str):
		v = v.encode("utf8")
	return _varint((i << 3) | 2) + _varint(len(v)) + v


def _number(data, pos):
	n = 0
	for shift in range(0, 70, 7):
		if pos >= len(data):
			break
		v = data[pos]
		pos += 1
		n |= (v & 127) << shift
		if v < 128:
			return n, pos
	raise ValueError("protobuf integer")


def _fields(data, wanted):
	pos = 0
	while pos < len(data):
		tag, pos = _number(data, pos)
		wire = tag & 7
		if wire == 0:
			_, pos = _number(data, pos)
			continue
		if wire == 2:
			size, pos = _number(data, pos)
		elif wire in (1, 5):
			size = 8 if wire == 1 else 4
		else:
			raise ValueError("protobuf wire type")
		if pos + size > len(data):
			raise ValueError("protobuf length")
		if wire == 2 and tag >> 3 == wanted:
			yield data[pos:pos + size]
		pos += size


def recunoaste(key, pcm, language, timeout):
	if not language or language in ("pista", "auto", "und"):
		language = "multi"
	cfg = _field(1, 1) + _field(2, 16000) + _field(3, language) + _field(4, 1) + _field(7, 1) + _field(11, 1)
	code, raw = _call(key, _WHISPER, "/nvidia.riva.asr.RivaSpeechRecognition/Recognize",
		_field(1, cfg) + _field(2, pcm), timeout)
	if code != 200:
		return code, b""
	parts = []
	for result in _fields(raw, 1):
		alt = next(_fields(result, 1), b"")
		parts.append(next(_fields(alt, 1), b"").decode().strip())
		language = next(_fields(alt, 4), b"").decode() or language
	return 200, json.dumps({"text": " ".join(parts), "language": language}).encode()


def sintetizeaza(key, text, lang, timeout=3):
	voice = _VOICES[lang]
	locale = voice[:2].lower() + voice[2:5]
	req = _field(1, text) + _field(2, locale) + _field(3, 1) + _field(4, 16000) + _field(5, "Magpie-Multilingual." + voice)
	code, raw = _call(key, _MAGPIE, "/nvidia.riva.tts.RivaSpeechSynthesis/Synthesize", req, timeout)
	return code, next(_fields(raw, 1), b"")


LIMBI_CITIRE = tuple(sorted(_VOICES))
_citire = {"lucreaza": False, "pana": 0.0}
_zavor = threading.Lock()


def _wav(pcm):
	return struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(pcm), b"WAVE", b"fmt ", 16, 1, 1, 16000, 32000, 2, 16,
		b"data", len(pcm)) + pcm


def _spune(text, lang):
	from Components import HdsTraducereSubtitrari as T
	keys = T.chei().citeste_toate().get("nvidia", [])
	for key in keys:
		code, pcm = sintetizeaza(key, text, lang, 4)
		if code == 200 and pcm:
			player = shutil.which("aplay")
			if not player:
				return
			path = "/tmp/hds-nvidia-citire.wav"
			with open(path, "wb") as f:
				f.write(_wav(pcm))
			try:
				subprocess.call([player, "-q", path], timeout=30)
			finally:
				try:
					os.remove(path)
				except OSError:
					pass
			return
		if code in (429, 503):
			_citire["pana"] = time.monotonic() + 60
			continue
		return


def citeste(text, lang):
	"""Read a translated subtitle aloud with NVIDIA Magpie, in the background. One reading at a time: a line that comes
	while the previous one is still being read is skipped, so the voice never falls behind the picture."""
	lang = (lang or "")[:2].lower()
	text = (text or "").strip()[:400]
	if not text or lang not in _VOICES or time.monotonic() < _citire["pana"]:
		return False
	with _zavor:
		if _citire["lucreaza"]:
			return False
		_citire["lucreaza"] = True

	def lucru():
		try:
			_spune(text, lang)
		except Exception:
			pass
		finally:
			_citire["lucreaza"] = False
	threading.Thread(target=lucru, daemon=True).start()
	return True
