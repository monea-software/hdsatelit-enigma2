# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Date Windows native, fara administrator, comune ecranelor TV si web."""
import ctypes as C
from ctypes import wintypes as W
import json
import os
import sys
import time


def metadata():
	try:
		with open('/usr/share/hdsatelit/windows-build.json', encoding='utf-8') as f:
			return json.load(f)
	except (OSError, ValueError):
		return {}


def sistem():
	major, minor, build = sys.getwindowsversion().platform_version
	return 'Windows %s (%s)' % ('11' if build >= 22000 else str(major), build)


def proces(pid):
	"""Identitate stabila (PID, creation FILETIME), cale si inceput; fara argumente."""
	k = C.WinDLL('kernel32', use_last_error=True)
	k.OpenProcess.restype = W.HANDLE
	k.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
	k.CloseHandle.argtypes = [W.HANDLE]
	k.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD)]
	k.GetProcessTimes.argtypes = [W.HANDLE] + [C.POINTER(W.FILETIME)] * 4
	h = k.OpenProcess(0x1000, False, pid)
	if not h:
		raise ProcessLookupError(pid)
	try:
		buf, n = C.create_unicode_buffer(32768), W.DWORD(32768)
		if not k.QueryFullProcessImageNameW(h, 0, buf, C.byref(n)):
			raise ProcessLookupError(pid)
		create, end, kernel, user = (W.FILETIME() for _ in range(4))
		if not k.GetProcessTimes(h, C.byref(create), C.byref(end), C.byref(kernel), C.byref(user)):
			raise ProcessLookupError(pid)
		t = (create.dwHighDateTime << 32) | create.dwLowDateTime
		if end.dwHighDateTime or end.dwLowDateTime:
			raise ProcessLookupError(pid)
		return {'pid': pid, 'exe': buf.value, 'identitate': (pid, t),
			'pornit': t / 10000000 - 11644473600}
	finally:
		k.CloseHandle(h)


def procese():
	"""Toolhelp snapshot, nume si PID. Nu citeste configurarile sau argumentele."""
	class Entry(C.Structure):
		_fields_ = [('size', W.DWORD), ('usage', W.DWORD), ('pid', W.DWORD),
			('heap', C.c_size_t), ('module', W.DWORD), ('threads', W.DWORD),
			('ppid', W.DWORD), ('priority', W.LONG), ('flags', W.DWORD), ('exe', W.WCHAR * 260)]
	k = C.WinDLL('kernel32', use_last_error=True)
	k.CreateToolhelp32Snapshot.restype = W.HANDLE
	k.CloseHandle.argtypes = [W.HANDLE]
	k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [W.HANDLE, C.POINTER(Entry)]
	h = k.CreateToolhelp32Snapshot(2, 0)
	if h == C.c_void_p(-1).value:
		raise OSError('Toolhelp')
	rez = []
	try:
		e = Entry(); e.size = C.sizeof(e)
		ok = k.Process32FirstW(h, C.byref(e))
		while ok:
			rez.append({'pid': e.pid, 'ppid': e.ppid, 'nume': e.exe})
			ok = k.Process32NextW(h, C.byref(e))
	finally:
		k.CloseHandle(h)
	return rez


_UPTIME_BASE = None


def uptime():
	# Ceasul de sistem nu modifica durata procesului dupa o ajustare de ora.
	global _UPTIME_BASE
	if _UPTIME_BASE is None:
		_UPTIME_BASE = time.monotonic() - max(0, time.time() - proces(os.getpid())['pornit'])
	return max(0, time.monotonic() - _UPTIME_BASE)


def procesor():
	import winreg
	with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as k:
		return winreg.QueryValueEx(k, 'ProcessorNameString')[0].strip(), os.cpu_count() or 1


def discuri():
	import shutil
	k = C.WinDLL('kernel32')
	rez = []
	mask = k.GetLogicalDrives()
	for i in range(26):
		if not mask & (1 << i):
			continue
		p = chr(65 + i) + ':\\'
		target = C.create_unicode_buffer(32768)
		if k.QueryDosDeviceW(W.LPCWSTR(p[:2]), target, len(target)) and target.value.startswith('\\??\\'):
			continue  # DOS aliases include the launcher's virtual root, not another disk.
		if k.GetDriveTypeW(W.LPCWSTR(p)) not in (2, 3):
			continue
		try:
			u = shutil.disk_usage(p)
			fs, label = C.create_unicode_buffer(256), C.create_unicode_buffer(256)
			k.GetVolumeInformationW(W.LPCWSTR(p), label, 256, None, None, None, fs, 256)
			rez.append((p, fs.value, u.total, u.free))
		except OSError:
			pass
	return rez


def _peUsb(litera):
	"""True for a disk connected on USB or a memory card (its bus, asked from Windows; no administrator rights): Windows calls an external disk "fixed", as the one inside."""
	k = C.WinDLL('kernel32', use_last_error=True)
	k.CreateFileW.restype = W.HANDLE
	k.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, W.HANDLE]
	k.DeviceIoControl.argtypes = [W.HANDLE, W.DWORD, C.c_void_p, W.DWORD, C.c_void_p, W.DWORD, C.POINTER(W.DWORD), C.c_void_p]
	k.CloseHandle.argtypes = [W.HANDLE]
	h = k.CreateFileW('\\\\.\\' + litera, 0, 3, None, 3, 0, None)
	if h == C.c_void_p(-1).value:
		return False
	try:
		cerere, raspuns, n = (C.c_uint32 * 3)(0, 0, 0), C.create_string_buffer(1024), W.DWORD()
		# IOCTL_STORAGE_QUERY_PROPERTY, StorageDeviceProperty: the bus stands at offset 28 of the answer (7 USB, 12 SD, 13 MMC)
		if not k.DeviceIoControl(h, 0x2D1400, cerere, 12, raspuns, 1024, C.byref(n), None) or n.value < 32:
			return False
		return int.from_bytes(raspuns.raw[28:32], 'little') in (7, 12, 13)
	finally:
		k.CloseHandle(h)


def _dosareleOmului():
	"""Desktop, Downloads and Documents of the person, wherever Windows keeps them (also on another disk or in OneDrive)."""
	import uuid
	sh, ole = C.WinDLL('shell32'), C.WinDLL('ole32')
	sh.SHGetKnownFolderPath.argtypes = [C.c_void_p, W.DWORD, W.HANDLE, C.POINTER(C.c_void_p)]
	ole.CoTaskMemFree.argtypes = [C.c_void_p]
	rez = []
	for g in ('374DE290-123F-4565-9164-39C4925E467B', 'B4BFCC3A-DB2C-424C-B029-7FE99A87C641', 'FDD39AD0-238F-46AF-ADB4-6C85480369C7'):
		p = C.c_void_p()
		try:
			if sh.SHGetKnownFolderPath(uuid.UUID(g).bytes_le, 0, None, C.byref(p)) == 0 and p.value:
				rez.append(C.wstring_at(p.value))
		except OSError:
			pass
		finally:
			if p.value:
				ole.CoTaskMemFree(p)
	return rez


def medii():
	"""Where a person puts a backup of the channels, for Components/HdsImportSurse.medii: [(path with /, kind, label)], kind stick (sticks, cards), disc (external disks) or
	dosar (Downloads, Desktop, Documents). The disks inside the computer are not searched as a whole: hundreds of thousands of folders which have nothing to do with it."""
	k = C.WinDLL('kernel32', use_last_error=True)
	k.GetDriveTypeW.argtypes = [W.LPCWSTR]
	rez, mask = [], k.GetLogicalDrives()
	for i in range(26):
		litera = chr(65 + i) + ':'
		if not mask & (1 << i):
			continue
		tinta = C.create_unicode_buffer(32768)
		if k.QueryDosDeviceW(W.LPCWSTR(litera), tinta, len(tinta)) and tinta.value.startswith('\\??\\'):
			continue  # the launcher's own drive, or another alias of a folder
		fel = k.GetDriveTypeW(litera + '\\')
		if fel not in (2, 3) or (fel == 3 and not _peUsb(litera)):
			continue
		eticheta, fs = C.create_unicode_buffer(256), C.create_unicode_buffer(256)
		if not k.GetVolumeInformationW(W.LPCWSTR(litera + '\\'), eticheta, 256, None, None, None, fs, 256):
			continue  # a card reader without a card, a locked disk
		rez.append((litera + '/', 'stick' if fel == 2 else 'disc', ('%s (%s)' % (eticheta.value, litera)) if eticheta.value else litera))
	for cale in _dosareleOmului():
		cale = cale.replace('\\', '/').rstrip('/')
		if os.path.isdir(cale):
			rez.append((cale, 'dosar', cale.rsplit('/', 1)[-1]))
	return rez


def retea():
	class IP(C.Structure):
		pass
	IP._fields_ = [('next', C.POINTER(IP)), ('ip', C.c_char * 16),
		('mask', C.c_char * 16), ('context', W.DWORD)]
	class Adapter(C.Structure):
		pass
	Adapter._fields_ = [('next', C.POINTER(Adapter)), ('combo', W.DWORD), ('name', C.c_char * 260),
		('description', C.c_char * 132), ('len', W.UINT), ('address', C.c_ubyte * 8),
		('index', W.DWORD), ('type', W.UINT), ('dhcp', W.UINT), ('current', C.POINTER(IP)),
		('ips', IP), ('gateway', IP), ('server', IP), ('wins', W.BOOL), ('primary', IP),
		('secondary', IP), ('lease', C.c_int64), ('expires', C.c_int64)]
	size = W.ULONG()
	f = C.WinDLL('iphlpapi').GetAdaptersInfo
	f(None, C.byref(size))
	if not size.value:
		return []
	buf = C.create_string_buffer(size.value)
	if f(buf, C.byref(size)):
		return []
	p, rez = C.cast(buf, C.POINTER(Adapter)), []
	while p:
		a = p.contents
		ips, item = [], C.pointer(a.ips)
		while item:
			x = item.contents
			if x.ip and x.ip != b'0.0.0.0':
				ips.append((x.ip.decode(), x.mask.decode()))
			item = x.next
		rez.append({'nume': a.description.decode('mbcs', 'replace'), 'ip': ips,
			'gateway': a.gateway.ip.decode(), 'dhcp': bool(a.dhcp)})
		p = a.next
	return rez


def afisaj():
	u = C.WinDLL('user32')
	# Dimensiunea desktopului curent, nu o presupusa iesire HDMI a receptorului.
	return u.GetSystemMetrics(0), u.GetSystemMetrics(1)


def textPagina(pagina, traduce=lambda s: s):
	_ = traduce
	from Components.About import about
	from Components.HdsResursePC import memorieKb
	rez = []
	def rand(k, v):
		rez.append(' • %s%s' % ((k + ':').ljust(max(28, len(k) + 3)), v))
	def gb(n):
		return '%.1f GB' % (n / 1024 ** 3)
	if pagina == 'receptor':
		rand(_('Dispozitiv'), about.getReceiverName())
		cpu, n = procesor()
		rand(_('Procesor'), cpu)
		rand(_('Nuclee'), str(n))
		rand(_('Arhitectură'), 'x64')
		rand(_('Sistem de operare'), sistem())
		rand(_('Timp funcționare'), about.getUptimeString())
	elif pagina == 'memorie':
		m = memorieKb()
		rand(_('Memorie RAM'), gb(m['MemTotal'] * 1024))
		rand(_('Folosită'), gb((m['MemTotal'] - m['MemAvailable']) * 1024))
		rand(_('Disponibilă'), gb(m['MemAvailable'] * 1024))
		rand(_('Memorie virtuală'), gb((m['MemTotal'] + m['SwapTotal']) * 1024))
	elif pagina == 'stocare':
		for p, fs, total, free in discuri():
			rand(p + ' ' + fs, '%s, %s %s' % (gb(total), gb(free), _('liber')))
	elif pagina == 'retea':
		import socket
		rand(_('Nume de gazdă'), socket.gethostname())
		for a in retea():
			rez.append('\n' + a['nume'] + ':')
			for ip, mask in a['ip']:
				rand(_('Adresă IP'), ip)
				rand(_('Mască de rețea'), mask)
			if a['gateway'] and a['gateway'] != '0.0.0.0':
				rand(_('Gateway'), a['gateway'])
		rand(_('Interfața web'), 'http://127.0.0.1/')
	elif pagina == 'hdmi':
		w, h = afisaj()
		rand(_('Afișaj Windows'), '%d × %d' % (w, h))
		try:
			from enigma import getDesktop
			s = getDesktop(0).size()
			rand(_('Interfața programului'), '%d × %d' % (s.width(), s.height()))
		except ImportError:
			pass
	return '\n'.join(rez)
