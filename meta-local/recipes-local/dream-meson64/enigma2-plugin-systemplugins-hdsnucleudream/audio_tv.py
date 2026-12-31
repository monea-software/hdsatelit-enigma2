# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Live TV audio for a Dream guest whose host driver lacks dreamaudio0."""
import os
import re
import subprocess
import sys
import time

from enigma import eTimer
from Screens import Standby


def live_track(nav):
	"""Return a pathless DVB reference and the selected audio PID after lock."""
	ref = nav.getCurrentlyPlayingServiceReference()
	if ref is None:
		return None
	# toString contains ten fields, a path and an optional display name.
	fields = ref.toString().split(':', 11)
	if len(fields) < 11 or fields[10] or fields[:2] != ['1', '0']:
		return None
	if not all(re.fullmatch('[0-9a-fA-F]+', field) for field in fields[2:10]):
		return None
	if int(fields[2], 16) in (2, 10):  # radio
		return None
	service = nav.getCurrentService()
	if service is None:
		return None
	shift = service.timeshift()
	if shift is not None and shift.isTimeshiftActive():
		return None
	frontend = service.frontendInfo()
	status = frontend.getFrontendStatus() if frontend is not None else None
	if not status or not (status.get('tuner_locked') or status.get('tuner_state') == 'LOCKED'):
		return None
	tracks = service.audioTracks()
	if tracks is None:
		return None
	index = tracks.getCurrentTrack()
	if not 0 <= index < tracks.getNumberOfTracks():
		return None
	pid = tracks.getTrackInfo(index).getPID()
	if 0 < pid < 8191:
		return ':'.join(fields[:10]) + ':', pid


def play(ref, pid):
	# Native playback retries a pending Master level only after AUDIO_PLAY.
	# This path has no hardware decoder. setVolume preserves the mute flag.
	try:
		from enigma import eDVBVolumecontrol
		mixer = eDVBVolumecontrol.getInstance()
		level = mixer.getVolume()
		mixer.setVolume(level, level)
	except (ImportError, AttributeError, RuntimeError):
		pass
	# The local streaming server owns the input connection. Losing the
	# interface also closes the stream. ALSA default uses the Master mixer.
	args = ['/usr/bin/ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
		'-rw_timeout', '5000000', '-probesize', '262144', '-analyzeduration', '1000000',
		'-user_agent', 'HdsNucleuDream', '-i', 'http://127.0.0.1:8001/' + ref,
		'-map', '0:i:0x%x' % pid, '-vn', '-sn', '-dn',
		'-ac', '2', '-ar', '48000', '-f', 'alsa', 'default']
	return subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
		stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True)


class LiveAudio:
	def __init__(self, session, device):
		self.nav = session.nav
		self.device = device
		self.process = self.playing = self.candidate = None
		self.deadline = None
		self.retry = 0
		self.timer = eTimer()
		self.timer.callback.append(self.tick)
		self.events = getattr(self.nav, 'event', None)
		self.idle = False
		if isinstance(self.events, list):
			self.events.append(self.event)
			self.idle = self.nav.getCurrentlyPlayingServiceReference() is None
		if not self.idle:
			self.timer.start(1000, False)

	def event(self, event):
		from enigma import iPlayableService
		if event not in (iPlayableService.evStart, iPlayableService.evEnd, iPlayableService.evStopped):
			return
		# A listener earlier in the chain can already have started another service.
		generation = getattr(self.nav, 'hdsGeneratieEveniment', lambda: None)()
		if generation is not None and generation != getattr(self.nav, 'hdsGeneratieZap', generation):
			return
		if event == iPlayableService.evStart:
			self.idle = False
			self.retry = 0
			self.candidate = None
			self.timer.start(1000, False)
		elif not self.idle:
			# Never wait for FFmpeg on the navigation callback. Keep its
			# handle until poll reaps it, even across a fast service change.
			self.idle = True
			self.candidate = None
			if self.process is not None and self.process.poll() is None:
				self.process.kill()
				self.deadline = float('inf')
			else:
				self.process = self.playing = self.deadline = None
				self.timer.stop()

	def desired(self):
		if Standby.inStandby is not None or os.path.exists(self.device):
			return None
		# An earlier standalone trial may still own the audio output.
		trial = sys.modules.get('Plugins.SystemPlugins.HdsOaspeteAudioAS857.plugin')
		if getattr(trial, '_instance', None) is not None:
			return None
		return live_track(self.nav)

	def tick(self):
		if self.idle:
			if self.process is None or self.process.poll() is not None:
				self.process = self.playing = self.deadline = None
				self.timer.stop()
			return
		now = time.monotonic()
		try:
			track = self.desired()
		except Exception as exc:
			# Service objects can disappear during a zap. Drop the old audio.
			track = None
			if now >= self.retry:
				print('[HdsNucleuDream] TV audio: %s' % type(exc).__name__)
				self.retry = now + 5
		stable = track == self.candidate
		self.candidate = track
		if self.process is not None:
			code = self.process.poll()
			if code is None:
				if self.deadline is None and track != self.playing:
					self.process.terminate()
					self.deadline = now + 2
				elif self.deadline is not None and now >= self.deadline:
					self.process.kill()
					self.deadline = float('inf')
				return
			if self.deadline is None and track == self.playing:
				print('[HdsNucleuDream] TV audio: ffmpeg exit %s' % code)
				self.retry = now + 5
			self.process = self.playing = self.deadline = None
		if track is None or not stable or now < self.retry:
			return
		try:
			self.process = play(*track)
			self.playing = track
		except OSError as exc:
			print('[HdsNucleuDream] TV audio: ffmpeg errno %s' % exc.errno)
			self.retry = now + 5

	def close(self):
		if isinstance(self.events, list) and self.event in self.events:
			self.events.remove(self.event)
		self.timer.stop()
		self.timer.callback.remove(self.tick)
		if self.process is not None and self.process.poll() is None:
			self.process.kill()
			try:
				self.process.wait(timeout=0.25)
			except subprocess.TimeoutExpired:
				pass
		self.process = None
