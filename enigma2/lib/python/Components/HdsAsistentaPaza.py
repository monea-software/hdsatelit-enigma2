# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""A bounded diagnostic when assistance stops polling, independent of its request thread."""
import os
import sys
import threading
import time

LOG = "/home/root/logs/hds-blocaj-asistenta.txt"
LIMIT = 120.0
# ASF0612A (AS536, 06.12.2026): the diagnostic alone left the request thread stuck for 30 minutes. The session thread now
# beats (bataie) at every loop turn, after every poll and after every operation; when it has not beaten for
# THREAD_LIMIT seconds outside an operation and outside a bounded HTTP call, the session starts a replacement thread on
# the same session (same id, secret, last seq, state file). At most REPLACE_MAX replacements per session.
THREAD_LIMIT = 150.0
REPLACE_MAX = 5


class Paza(object):
	def __init__(self, session, clock=None):
		self.session = session
		self.clock = clock or time.monotonic
		self.last_poll = self.last_ui = self.beat = self.clock()
		self.replaced = 0
		self.http = 0
		self.operation = ""
		self.reported = False
		self.count = 0
		self.thread = self.worker = None
		self.beta = sys.modules.get("Components.HdsBetaTester")
		self.snapshot = None
		# Construction is on the interface thread. The monitor never reads ConfigElements.
		try:
			B = self.beta
			if B is not None:
				b = B.initConfig()
				if B.inscris(b) and B.bife(b).get("jurnale"):
					model = B._starea.get("model") or ("", {})
					self.snapshot = B.instantaneu(b, B.contor(), model[0], model[1], "", session.limba)
					self.generation, self.revision = B._GENERATIE, B._REVIZIE_ACORD
		except Exception:
			self.snapshot = None

	def ui(self):
		self.last_ui = self.clock()

	def bataie(self):
		self.beat = self.clock()

	def poll(self, code):
		self.http = code
		self.beat = self.clock()
		if 200 <= code < 300:
			self.last_poll = self.clock()
			self.reported = False

	def start(self):
		if self.thread is not None:
			return
		self.last_poll = self.beat = self.clock()
		def run():
			while not self.session._stop.wait(10):
				try:
					self.step()
				except Exception as error:
					print("[HdsAsistenta] diagnostic: %s" % type(error).__name__)
		self.thread = threading.Thread(target=run, name="HdsAsistentaDiagnostic", daemon=True)
		self.thread.start()

	def step(self):
		if self.session._stop.is_set() or self.session.stare != "conectat" or self.operation == "intrebare":
			return False
		reported = self.report()
		# after the diagnostic, so its file shows where the old thread is stuck
		self.replace()
		return reported

	def report(self):
		age = self.clock() - self.last_poll
		if age < LIMIT or self.reported or self.count >= 3:
			return False
		self.reported = True
		self.count += 1
		self.write(age)
		self.send()
		return True

	def replace(self):
		"""Starts a replacement session thread when the current one has not beaten for THREAD_LIMIT seconds outside an
		operation (operations have their own deadline, Sesiune._ruleazaCuTermen) and outside an HTTP call that is still
		within its own deadline (Sesiune._ocupatRetea)."""
		if self.operation or self.replaced >= REPLACE_MAX:
			return False
		age = self.clock() - self.beat
		if age < THREAD_LIMIT:
			return False
		busy = getattr(self.session, "_ocupatRetea", None)
		swap = getattr(self.session, "_inlocuiesteFirul", None)
		if swap is None or (busy is not None and busy()):
			return False
		if not swap(age):
			return False
		self.replaced += 1
		self.beat = self.clock()
		return True

	def write(self, age):
		from Components.HdsAsistentaBroker import mascheaza
		ui = self.clock() - self.last_ui
		cause = "interface" if ui >= LIMIT else ("operation" if self.operation else "poll/network")
		lines = ["Assistance stalled: poll %.0f s, UI %.0f s, HTTP %d, cause %s, operation %s, seq %d" %
			(age, ui, self.http, cause, self.operation, self.session.ultim_seq)]
		journal = getattr(self.session, "jurnal", None)
		if journal is not None:
			# Its disk writer may own the journal lock while stalled. Copy the bounded in-memory list.
			lines += [str(line)[:300] for line in getattr(journal, "randuri", [])[-40:]]
		# File, line and function only. No source lines, local variables, session id or secret.
		frames = sys._current_frames()
		request_thread = getattr(self.session, "_fir", None)
		# the operation itself runs on its own thread (Sesiune._ruleazaCuTermen); the session thread only waits for it
		operation_thread = getattr(self.session, "_firCerere", None)
		for ident in dict.fromkeys((getattr(operation_thread, "ident", None), getattr(request_thread, "ident", None),
				threading.main_thread().ident)):
			frame = frames.get(ident)
			if frame is None:
				continue
			lines.append("Thread %s" % ident)
			for _ in range(24):
				if frame is None:
					break
				lines.append("  %s:%d %s" % (os.path.basename(frame.f_code.co_filename), frame.f_lineno, frame.f_code.co_name))
				frame = frame.f_back
		lines.append(lines[0])
		text = mascheaza("\n".join(lines))[-16384:]
		os.makedirs(os.path.dirname(LOG), exist_ok=True)
		fd = os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
		with os.fdopen(fd, "w", encoding="utf-8") as stream:
			stream.write(text + "\n")

	def send(self):
		B = self.beta
		if self.snapshot is None or B is None or (B._GENERATIE, B._REVIZIE_ACORD) != (self.generation, self.revision):
			return
		if self.worker is not None and self.worker.is_alive():
			return
		snapshot = dict(self.snapshot, versiune=B.versiuneImagine())
		self.worker = B.Lucru(snapshot, ("jurnale",), True)
		self.worker.generatie, self.worker.revizie = self.generation, self.revision
		self.worker.start()
