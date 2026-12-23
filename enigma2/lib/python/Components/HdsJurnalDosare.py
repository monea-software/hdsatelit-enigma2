# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Record Python requests and actual directory changes separately in the extension log."""
import os
import struct
import sys
import time

_monitor = None
_CATEGORIES = ('Extensions', 'SystemPlugins')
_EVENT = struct.Struct('iIII')
_FAN_EVENT = struct.Struct('=IBBHQii')
_DELETE, _MOVED_FROM, _ISDIR = 0x200, 0x40, 0x40000000


def _write(line):
	from Components import HdsPachete as P
	P.scrie_jurnal_fundal(P.DOSAR_JURNALE + '/hds-extensii.log', line + '\n', sincron=True)


def _caller():
	frame = sys._getframe(2)
	while frame:
		code = frame.f_code
		name = os.path.basename(code.co_filename)
		if name not in ('shutil.py', 'os.py', '<frozen os>', 'HdsRepornireCeruta.py', 'HdsJurnalDosare.py'):
			return '%s:%s:%d' % (frame.f_globals.get('__name__') if name == 'plugin.py' else name,
				code.co_name, frame.f_lineno)
		frame = frame.f_back
	return 'python'


class Monitor:
	def __init__(self, directory, write=_write):
		self.root = os.path.abspath(directory)
		self.write = write

	def log(self, text):
		self.write('%s [plugin-dir] %s' % (time.strftime('%Y-%m-%d %H:%M:%S'), ' '.join(text.split())[:400]))

	def audit(self, event, args):
		# Runs before the syscall. Never mistake a request for a successful removal.
		if event not in ('os.rmdir', 'os.rename'):
			return
		try:
			path = os.fsdecode(args[0])
			fd = args[1] if event == 'os.rmdir' else args[2]
			if not os.path.isabs(path) and fd not in (-1, None):
				path = os.path.join(os.readlink('/proc/self/fd/%d' % fd), path)
			path = os.path.abspath(path)
			parent, name = os.path.split(path)
			base, category = os.path.split(parent)
			if base == self.root and category in _CATEGORIES and name != '__pycache__':
				if event == 'os.rename' and not os.path.isdir(path):
					return
				self.log('request %s %s/%s pid=%d caller=%s' % (event, category, name, os.getpid(), _caller()))
		except Exception:
			# Diagnostics must not change the result of the operation.
			pass

	def events(self, data, watches):
		offset = 0
		while offset + _EVENT.size <= len(data):
			wd, mask, _, size = _EVENT.unpack_from(data, offset)
			offset += _EVENT.size
			name = os.fsdecode(data[offset:offset + size].split(b'\0', 1)[0])
			offset += size
			if mask & 0x4000:
				self.log('inotify overflow')
			if not (mask & _ISDIR and mask & (_DELETE | _MOVED_FROM)) or wd not in watches or name == '__pycache__':
				continue
			# inotify does not report a PID. Include concurrent opkg work as context only.
			module = sys.modules.get('Components.HdsExtensiiLucru')
			job = getattr(module, 'STARE', {}).get('lucrare')
			plan = getattr(job, 'plan', {}) if getattr(job, 'faza', 'gata') != 'gata' else {}
			context = ' opkg=%s' % plan['fel'] if plan.get('fel') else ''
			self.log('%s %s/%s actor=unknown%s' % ('delete' if mask & _DELETE else 'move', watches[wd], name, context))

	def fanEvents(self, data, category):
		offset = 0
		while offset + _FAN_EVENT.size <= len(data):
			length, version, _, header, mask, _, pid = _FAN_EVENT.unpack_from(data, offset)
			if version != 3 or length < _FAN_EVENT.size or offset + length > len(data):
				break
			record = data[offset + header:offset + length]
			offset += length
			if mask & 0x4000:
				self.log('fanotify overflow')
			if not (mask & _ISDIR and mask & (_DELETE | _MOVED_FROM)):
				continue
			# FAN_REPORT_DFID_NAME: info header, fsid, variable file_handle, NUL-terminated name.
			if len(record) < 21 or record[0] != 2:
				continue
			size = struct.unpack_from('=I', record, 12)[0]
			name = os.fsdecode(record[20 + size:].split(b'\0', 1)[0])
			if not name or name == '__pycache__':
				continue
			actor = 'unknown'
			if pid > 0:
				actor = 'process pid=%d' % pid
				try:
					with open('/proc/%d/comm' % pid, 'rb') as f:
						actor += ' comm=' + os.fsdecode(f.read(64)).strip()
				except OSError:
					pass
			self.log('%s %s/%s actor=%s' % ('delete' if mask & _DELETE else 'move', category, name, actor))

	def watch(self):
		import ctypes
		import threading
		lib = ctypes.CDLL(None, use_errno=True)
		sources = {}
		try:
			# Separate groups identify each parent without resolving file handles by inode.
			# Older receiver kernels and some filesystems only support inotify.
			for category in _CATEGORIES:
				fd = lib.fanotify_init(0xc01, 0)  # FAN_REPORT_DFID_NAME | FAN_CLOEXEC
				if fd < 0:
					raise OSError(ctypes.get_errno(), 'fanotify_init')
				sources[fd] = category
				mask = ctypes.c_uint64(_DELETE | _MOVED_FROM | _ISDIR | 0x08000000)
				path = os.fsencode(os.path.join(self.root, category))
				if lib.fanotify_mark(fd, 1, mask, -100, path) < 0:
					raise OSError(ctypes.get_errno(), 'fanotify_mark')
		except (AttributeError, OSError):
			for fd in sources:
				os.close(fd)
			sources = self._inotify(lib)
		try:
			thread = threading.Thread(target=self._read, args=(sources,), daemon=True, name='HdsPluginDirs')
			thread.start()
		except Exception:
			for fd in sources:
				os.close(fd)
			raise

	def _inotify(self, lib):
		import ctypes
		fd = lib.inotify_init1(os.O_CLOEXEC)
		if fd < 0:
			raise OSError(ctypes.get_errno(), 'inotify_init1')
		try:
			watches = {}
			for category in _CATEGORIES:
				path = os.fsencode(os.path.join(self.root, category))
				wd = lib.inotify_add_watch(fd, path, _DELETE | _MOVED_FROM)
				if wd >= 0:
					watches[wd] = category
			if not watches:
				raise OSError(ctypes.get_errno(), 'inotify_add_watch')
			return {fd: watches}
		except Exception:
			os.close(fd)
			raise

	def _read(self, sources):
		import select
		try:
			poller = select.poll()
			for fd in sources:
				poller.register(fd, select.POLLIN)
			while True:
				for fd, flags in poller.poll():
					if not flags & select.POLLIN:
						return
					data = os.read(fd, 8192)
					if not data:
						return
					if isinstance(sources[fd], dict):
						self.events(data, sources[fd])
					else:
						self.fanEvents(data, sources[fd])
		except Exception as exc:
			print('[HdsJurnalDosare]', exc)
		finally:
			for fd in sources:
				os.close(fd)


def start(directory):
	global _monitor
	if _monitor is None and sys.platform == 'linux':
		_monitor = Monitor(directory)
		# VIT2212A: only these calls, not sys.addaudithook, which made every id() of the interface pass through Python
		try:
			from Components.HdsRepornireCeruta import inainteDe
		except ImportError:
			from HdsRepornireCeruta import inainteDe
		inainteDe('rmdir', _monitor.audit)
		inainteDe('rename', _monitor.audit)
		inainteDe('replace', _monitor.audit, 'os.rename')
		_monitor.watch()
