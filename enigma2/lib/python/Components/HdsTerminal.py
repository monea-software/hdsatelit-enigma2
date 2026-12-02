# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Short lived interactive shells. All process and terminal IO runs outside the UI thread."""
import codecs
import errno
import os
import secrets
import select
import shutil
import signal
import subprocess
import threading
import time

MAX_OUTPUT = 128 * 1024
MAX_INPUT = 8192
IDLE_SECONDS = 60
MAX_SESSIONS = 2


def _signalSession(leader, sig):
	# An interactive shell can give a foreground command its own process group.
	for entry in os.scandir("/proc"):
		if not entry.name.isdigit():
			continue
		try:
			with open(entry.path + "/stat", encoding="ascii") as stream:
				fields = stream.read(4096).rsplit(")", 1)[1].split()
			if int(fields[3]) == leader:
				os.kill(int(entry.name), sig)
		except (OSError, ValueError, IndexError):
			pass


class Session:
	def __init__(self, shell="/bin/sh", clock=time.monotonic):
		self.clock = clock
		self.touched = clock()
		self.shell = shell
		self.lock = threading.Lock()
		self.stop = threading.Event()
		self.pending = bytearray()
		self.output = ""
		self.finished = False
		self.code = None
		self.worker = threading.Thread(target=self._run, name="HdsTerminal", daemon=True)
		self.worker.start()

	def read(self):
		with self.lock:
			self.touched = self.clock()
			return {"text": self.output, "finished": self.finished, "code": self.code}

	def write(self, text):
		data = text.encode("utf-8")
		with self.lock:
			if self.finished or self.stop.is_set() or len(data) + len(self.pending) > MAX_INPUT:
				return False
			self.pending.extend(data)
			self.touched = self.clock()
		return True

	def close(self):
		self.stop.set()

	def _append(self, text):
		with self.lock:
			self.output = (self.output + text)[-MAX_OUTPUT:]

	def _run(self):
		master = slave = None
		process = None
		decoder = codecs.getincrementaldecoder("utf-8")("replace")
		try:
			import fcntl
			import struct
			import termios
			master, slave = os.openpty()
			fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 100, 0, 0))
			os.set_blocking(master, False)
			env = dict(os.environ, TERM="dumb", HISTFILE="/dev/null", PS1="$ ", ENV="/dev/null")
			# TIOCSCTTY and session setup happen in a fresh interpreter, never in a fork hook of the UI process.
			bootstrap = "import fcntl,os,termios; fcntl.ioctl(0,termios.TIOCSCTTY,0); os.execl(%r,%r,'-i')" % (self.shell, self.shell)
			process = subprocess.Popen([shutil.which("python3") or "/usr/bin/python3", "-c", bootstrap], stdin=slave, stdout=slave, stderr=slave,
				start_new_session=True, close_fds=True, env=env)
			os.close(slave)
			slave = None
			while not self.stop.is_set():
				with self.lock:
					idle = self.clock() - self.touched > IDLE_SECONDS
					data = bytes(self.pending)
				if idle:
					break
				readable, writable, _ = select.select([master], [master] if data else [], [], 0.1)
				if writable:
					try:
						n = os.write(master, data)
						with self.lock:
							del self.pending[:n]
					except BlockingIOError:
						pass
				if readable:
					try:
						chunk = os.read(master, 4096)
					except OSError as error:
						if error.errno == errno.EIO:
							break
						raise
					if not chunk:
						break
					self._append(decoder.decode(chunk))
				elif process.poll() is not None:
					break
		except Exception as error:
			self._append("\n%s\n" % error.__class__.__name__)
		finally:
			if process is not None:
				# The process group also owns the foreground command started by the shell.
				for sig in (signal.SIGTERM, signal.SIGKILL):
					_signalSession(process.pid, sig)
					try:
						os.killpg(process.pid, sig)
					except ProcessLookupError:
						pass
					if sig == signal.SIGTERM:
						try:
							process.wait(timeout=0.5)
						except subprocess.TimeoutExpired:
							pass
				process.wait()
			for fd in (master, slave):
				if fd is not None:
					os.close(fd)
			with self.lock:
				self.output = (self.output + decoder.decode(b"", final=True))[-MAX_OUTPUT:]
				self.finished = True
				self.code = process.returncode if process is not None else -1
				self.pending.clear()


class Manager:
	def __init__(self):
		self.sessions = {}

	def open(self):
		for key, session in list(self.sessions.items()):
			if session.finished:
				del self.sessions[key]
		if len(self.sessions) >= MAX_SESSIONS:
			return None
		key = secrets.token_hex(24)
		self.sessions[key] = Session()
		return key

	def get(self, key):
		return self.sessions.get(key) if isinstance(key, str) and len(key) == 48 else None

	def close(self, key):
		session = self.sessions.pop(key, None)
		if session is not None:
			session.close()

	def closeAll(self):
		for key in list(self.sessions):
			self.close(key)


manager = Manager()
