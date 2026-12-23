# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Native DVB stream protocol, including the effectively chosen audio PID."""
from Components.Converter.Converter import Converter
from Components.Element import cached


class Streaming2(Converter):
	@cached
	def getText(self):
		serviciu = getattr(self.source, "service", None)
		if serviciu is None:
			return "-NO SERVICE\n"
		try:
			flux = serviciu.stream()
			date = flux.getStreamingData() if flux is not None else None
		except (AttributeError, RuntimeError):
			date = None
		if not isinstance(date, dict):
			try:
				eroare = int(serviciu.getError() or 0)
			except (AttributeError, ValueError, TypeError, RuntimeError):
				eroare = 0
			return "-SERVICE ERROR:%d\n" % eroare if eroare else "=NO STREAM\n"
		try:
			demux = int(date["demux"])
		except (KeyError, ValueError, TypeError):
			return "=NO STREAM\n"
		if not 0 <= demux <= 255:
			return "=NO STREAM\n"
		randuri, audio = [], set()
		for rand in (date.get("pids") or [])[:1024]:
			try:
				pid, fel = int(rand[0]), str(rand[1])
			except (IndexError, TypeError, ValueError):
				continue
			if not 0 <= pid <= 0x1fff or not fel or any(c in fel for c in ",:\r\n"):
				continue
			randuri.append("%x:%s" % (pid, fel))
			if fel == "audio":
				audio.add(pid)
		if not randuri:
			return "=NO STREAM\n"
		ales = date.get("default_audio_pid")
		if ales is None:
			try:
				piste = serviciu.audioTracks()
				index = int(piste.getCurrentTrack())
				if 0 <= index < int(piste.getNumberOfTracks()):
					ales = piste.getTrackInfo(index).getPID()
			except (AttributeError, RuntimeError, ValueError, TypeError):
				pass
		try:
			ales = int(ales)
			if ales in audio:
				randuri.append("%x:default_audio_pid" % ales)
		except (ValueError, TypeError):
			pass
		return "+%d:%s\n" % (demux, ",".join(randuri))

	text = property(getText)
