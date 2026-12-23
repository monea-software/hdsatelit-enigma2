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
COMMAND_CONTACT = 20.0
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
		self.pending_seq = self.pending_since = None
		self.operation = ""
		self.command_contact = self.last_poll
		self.command_http = None
		self.reported = False
		self.count = 0
		self.thread = self.worker = self.writer = None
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
			# GET can stay healthy while every request waits for the same reply.
			pending = getattr(self.session, "raspuns_netrimis", None)
			seq = pending.get("seq") if isinstance(pending, dict) else None
			if seq is None or seq != self.pending_seq:
				self.pending_seq = seq
				self.pending_since = self.last_poll if seq is not None else None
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
		try:
			return self.report()
		finally:
			self.replace()
			# Keep the server informed without blocking result delivery or polling a second request.
			# A status GET is not progress on the command. Keep the 120 s stack capture independent.
			if self.operation == "comanda" and self.clock() - max(self.last_poll, self.command_contact) >= COMMAND_CONTACT:
				worker = getattr(self.session, "_firCerere", None)
				if worker is not None and worker.is_alive():
					self.command_contact = self.clock()
					self.session._contactInAsteptare(comanda=worker)

	def report(self):
		age = self.clock() - (self.last_poll if self.pending_since is None else self.pending_since)
		if age < LIMIT or self.reported or self.count >= 3:
			return False
		if self.writer is not None and self.writer.is_alive():
			return False
		self.reported = True
		self.count += 1
		# Never wait for the filesystem on the monitor thread. A synchronous
		# caller without a running monitor still gets the report on return.
		def save():
			try:
				self.write(age)
				self.send()
			except Exception as error:
				print("[HdsAsistenta] diagnostic: %s" % type(error).__name__)
		if self.thread is None:
			save()
		else:
			self.writer = threading.Thread(target=save, name="HdsAsistentaLog", daemon=True)
			self.writer.start()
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

	def timeline(self):
		# Read the published heartbeat only. Never start, refresh or lock the GUI watchdog.
		watchdog = getattr(sys.modules.get("Components.HdsPaznic"), "_unic", None)
		last = getattr(watchdog[0], "ultimaBataie", None) if watchdog else None
		return "pid=%d mono=%.3f watchdog=%s" % (os.getpid(), self.clock(),
			"%.3f" % last if isinstance(last, (int, float)) else "unknown")

	def write(self, age):
		from Components.HdsAsistentaBroker import mascheaza
		ui = self.clock() - self.last_ui
		cause = "interface" if ui >= LIMIT else ("operation" if self.operation else "poll/network")
		if self.pending_since is not None:
			cause = "pending reply"
		lines = ["Assistance stalled: %.0f s, UI %.0f s, HTTP %d, cause %s, operation %s, seq %d, %s" %
			(age, ui, self.http, cause, self.operation, self.session.ultim_seq, self.timeline())]
		if self.operation == "comanda" and self.command_http is not None:
			lines.append("Command status HTTP %d" % self.command_http)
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
				lines.append("  %s:%d %s" % (os.path.basename(frame.f_code.co_filename), frame.f_lineno or 0, frame.f_code.co_name))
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
