# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""A pretended Emby server with three short films, only the few answers that our client asks for (Components/HdsVodServere.py), to see which subtitle comes on the screen:
  py -3.12 emby-fals.py WORK/clipuri/emby [port 18096]          every request is written, so a test can see what was asked
  f101.mkv + f101.srt: English sound, the subtitle is a file on the server; f102.mkv: SubRip inside; f103.mkv: ASS inside"""
import http.server
import json
import os
import re
import sys

D, PORT = os.path.abspath(sys.argv[1]), int((sys.argv + ["", "18096"])[2] or 18096)
FEL = {"101": ("srt", True), "102": ("subrip", False), "103": ("ass", False), "201": ("subrip", False), "202": ("subrip", False), "203": ("subrip", False), "204": ("subrip", False), "205": ("subrip", False), "206": ("subrip", False), "207": ("subrip", False), "208": ("subrip", False)}
FILM = {"201": ("h264", (("ac3", "rum"), ("aac", "eng"))), "202": ("hevc", (("eac3", "eng"),)), "203": ("h264", (("dts", "eng"),)), "204": ("mpeg4", (("mp3", "eng"),)),
	"205": ("mpeg4", (("ac3", "eng"),)), "206": ("msmpeg4v3", (("mp3", "eng"),)), "207": ("wmv2", (("wmav2", "eng"),)), "208": ("mpeg4", (("mp3", "eng"),))}        # films with the time written on the picture, 180 s


def titlu(i):
	codec, afara = FEL[i]
	s = [{"Type": "Video", "Index": 0, "Codec": "h264", "Width": 1280, "Height": 720, "Profile": "High", "Level": 31, "BitDepth": 8, "RealFrameRate": 25, "AverageFrameRate": 25, "IsInterlaced": False},
		{"Type": "Audio", "Index": 1, "Codec": "aac", "Channels": 2, "Language": "eng", "IsDefault": True, "SampleRate": 48000},
		{"Type": "Subtitle", "Index": 2, "Codec": codec, "Language": "rum", "IsExternal": afara, "IsTextSubtitleStream": True, "SupportsExternalStream": True, "DisplayTitle": "Romanian"}]
	lung = 600210000
	if i in FILM:
		v, sunete = FILM[i]
		lung = 1800000000
		s = [{"Type": "Video", "Index": 0, "Codec": v, "Width": 1920, "Height": 1080, "BitDepth": 8, "RealFrameRate": 25, "AverageFrameRate": 25, "IsInterlaced": False}] + [
			{"Type": "Audio", "Index": 1 + k, "Codec": c, "Channels": 2, "Language": l, "IsDefault": not k, "SampleRate": 48000} for k, (c, l) in enumerate(sunete)] + [
			{"Type": "Subtitle", "Index": 1 + len(sunete), "Codec": "subrip", "Language": "rum", "IsExternal": False, "IsTextSubtitleStream": True, "SupportsExternalStream": True, "DisplayTitle": "Romanian"}]
	m = {"Id": i, "Name": "f" + i, "Path": "/filme/f%s.mkv" % i, "Container": "mkv", "Protocol": "File", "Type": "Default", "Size": os.path.getsize("%s/f%s.mkv" % (D, i)), "Bitrate": 2000000,
		"RunTimeTicks": lung, "SupportsDirectPlay": True, "SupportsDirectStream": True, "SupportsTranscoding": True, "MediaStreams": s, "DefaultAudioStreamIndex": 1}
	return {"Id": i, "Name": "Film " + i, "Type": "Movie", "RunTimeTicks": lung, "MediaSources": [m], "MediaStreams": s, "UserData": {}}


class R(http.server.BaseHTTPRequestHandler):
	protocol_version = "HTTP/1.1"

	def da(self, cod, b=b"", fel="application/json", **antete):
		self.send_response(cod)
		self.send_header("Content-Type", fel)
		self.send_header("Content-Length", str(antete.pop("lung", len(b))))
		for k, v in antete.items():
			self.send_header(k.replace("_", "-"), v)
		self.end_headers()
		if self.command != "HEAD":
			self.wfile.write(b)

	def json(self, d):
		self.da(200, json.dumps(d).encode("utf-8"))

	def do_POST(self):
		self.rfile.read(int(self.headers.get("Content-Length") or 0))
		c = self.path.split("?")[0]
		m = re.match(r"/Items/(\d+)/PlaybackInfo$", c)
		if c.endswith("/AuthenticateByName"):
			return self.json({"AccessToken": "proba", "User": {"Id": "1", "Name": "proba"}})
		if m and m[1] in FEL:
			return self.json({"MediaSources": titlu(m[1])["MediaSources"], "PlaySessionId": "s" + m[1]})
		self.da(204)

	def do_GET(self):
		c = self.path.split("?")[0]
		m = re.match(r"/Videos/(\d+)/(?:(\w+)/Subtitles/(\d+)/Stream\.(srt|vtt)|stream(?:\.mkv)?)$", c)
		if c == "/System/Info/Public" or c == "/System/Info":
			return self.json({"ServerName": "Emby de proba", "Version": "4.8.0.0", "Id": "proba"})
		if m and m[1] in FEL:
			return self.subtitrare(m[1]) if m[2] else self.film(m[1])
		m = re.match(r"/Users/\w+/Items/(\d+)$", c)
		if m and m[1] in FEL:
			return self.json(titlu(m[1]))
		if c.startswith("/Users/"):
			return self.json({"Items": [titlu(i) for i in FEL], "TotalRecordCount": len(FEL)})
		self.da(404)
	do_HEAD = do_GET

	def subtitrare(self, i):
		with open("%s/f%s.srt" % (D, "101" if i[0] == "1" else "200"), "rb") as f:
			self.da(200, f.read(), "application/x-subrip")

	def film(self, i):
		tot = os.path.getsize("%s/f%s.mkv" % (D, i))
		m = re.match(r"bytes=(\d+)-(\d*)$", self.headers.get("Range") or "")
		de, la = (int(m[1]), min(int(m[2] or tot - 1), tot - 1)) if m else (0, tot - 1)
		if de >= tot:
			return self.da(416, Content_Range="bytes */%d" % tot)
		with open("%s/f%s.mkv" % (D, i), "rb") as f:
			f.seek(de)
			self.da(206 if m else 200, b"", "video/x-matroska", lung=la - de + 1, Accept_Ranges="bytes", **({"Content_Range": "bytes %d-%d/%d" % (de, la, tot)} if m else {}))
			r = 0 if self.command == "HEAD" else la - de + 1
			while r > 0:
				b = f.read(min(65536, r))
				self.wfile.write(b)
				r -= len(b)

	def log_message(self, f, *a):
		print("[emby] " + f % a, flush=True)

	def handle(self):
		try:
			super().handle()
		except ConnectionError:
			pass


http.server.ThreadingHTTPServer(("0.0.0.0", PORT), R).serve_forever()
