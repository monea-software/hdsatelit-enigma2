# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Disk reader independent of ABI/FUSE. Source opens exclusively O_RDONLY.

Signatures are hints; only verified geometry and chains allow export. Original
state and names are kept exclusively on the destination media.
"""
import errno
import hashlib
import json
import os
import shutil
import stat
import struct
import zlib

LOT = 1024 * 1024
PARTE = 256 * LOT


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, NameError):
		return text


def u16(b, p):
	return struct.unpack_from("<H", b, p)[0]


def u32(b, p):
	return struct.unpack_from("<I", b, p)[0]


def u64(b, p):
	return struct.unpack_from("<Q", b, p)[0]


class _SpatiuInsuficient(OSError):
	"""Only the capacity estimate may defer a file, never an actual write error."""


def _prioritar(cale):
	ext = os.path.splitext(cale[-1])[1].lower()
	return ext in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".heic", ".pdf", ".doc",
		".docx", ".xls", ".xlsx", ".csv", ".txt", ".odt", ".ods") or any(
		n.lower() in ("call", "samsung") for n in cale[:-1])


class Sursa:
	def __init__(self, cale):
		self.cale = os.path.realpath(cale)
		self.fd = os.open(self.cale, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
		try:
			self.info = os.fstat(self.fd)
			self.bloc = stat.S_ISBLK(self.info.st_mode)
			self.sector = 512
			if self.bloc:
				import fcntl
				# BLKGETSIZE64 encodes userspace size_t, even with time64, but returns u64.
				# MIPS also has different _IOC_READ and _IOC_NONE direction bits.
				mips = os.uname().machine.startswith("mips")
				size_request = (0x40001272 if mips else 0x80001272) | (struct.calcsize("P") << 16)
				sector_request = 0x20001268 if mips else 0x1268
				self.marime = struct.unpack("=Q", fcntl.ioctl(self.fd, size_request, bytes(8)))[0]
				self.sector = struct.unpack("=I", fcntl.ioctl(self.fd, sector_request, bytes(4)))[0]
			elif stat.S_ISREG(self.info.st_mode):
				self.marime = self.info.st_size
			else:
				raise ValueError(_("Sursa nu este un disc sau o imagine de disc."))
			self.amprenta = self.identitate()
		except Exception:
			self.close()
			raise

	def __enter__(self):
		return self

	def __exit__(self, *args):
		self.close()

	def close(self):
		if self.fd is not None:
			os.close(self.fd)
			self.fd = None

	def citeste(self, poz, n):
		if poz < 0 or n < 0 or poz + n > self.marime:
			raise OSError(errno.EIO, _("Citirea depășește sursa."))
		# A single reader per object; seek/read works on Windows PC too.
		os.lseek(self.fd, poz, os.SEEK_SET)
		b = os.read(self.fd, n)
		if len(b) != n:
			raise OSError(errno.EIO, _("Discul a fost deconectat sau citirea este incompletă."))
		return b

	def identitate(self):
		actual = os.stat(self.cale)
		cheie = (actual.st_dev, actual.st_ino, getattr(actual, "st_rdev", 0))
		if cheie != (self.info.st_dev, self.info.st_ino, getattr(self.info, "st_rdev", 0)):
			raise ValueError(_("Sursa s-a schimbat. Reluarea a fost refuzată."))
		h = hashlib.sha256()
		h.update(str((self.marime, self.sector)).encode("ascii"))
		if self.bloc:
			# /dev inode and major/minor can change on reconnection; the serial does not.
			device = os.path.basename(self.cale)
			for name in ("device/serial", "device/wwid", "wwid"):
				try:
					with open("/sys/class/block/%s/%s" % (device, name), "rb") as f:
						h.update(f.read(4096).strip())
				except OSError:
					pass
		else:
			h.update(str(cheie).encode("ascii"))
		# Distributed sample, plus mtime for images; does not claim full hash.
		if not self.bloc:
			h.update(str((actual.st_size, actual.st_mtime_ns)).encode("ascii"))
		for p in sorted({min(max(0, self.marime - 4096), self.marime * i // 16) for i in range(17)}):
			h.update(self.citeste(p, min(4096, self.marime - p)))
		return h.hexdigest()

	def verifica(self):
		if self.identitate() != self.amprenta:
			raise ValueError(_("Sursa s-a schimbat. Reluarea a fost refuzată."))


def _gpt(s, lba):
	b = s.citeste(lba * s.sector, s.sector)
	if b[:8] != b"EFI PART":
		return None
	n, crc = u32(b, 12), u32(b, 16)
	if not 92 <= n <= s.sector or u32(b, 8) != 0x10000 or u64(b, 24) != lba:
		raise ValueError("GPT_HEADER")
	copy = bytearray(b[:n]); copy[16:20] = bytes(4)
	if zlib.crc32(copy) & 0xffffffff != crc:
		raise ValueError("GPT_CRC")
	first, last, tab, count, size = u64(b, 40), u64(b, 48), u64(b, 72), u32(b, 80), u32(b, 84)
	if first > last or last >= s.marime // s.sector or size < 128 or size % 128 or count * size > 16 * LOT:
		raise ValueError("GPT_GEOMETRY")
	data = s.citeste(tab * s.sector, count * size)
	if zlib.crc32(data) & 0xffffffff != u32(b, 88):
		raise ValueError("GPT_TABLE_CRC")
	parts = []
	for i in range(count):
		x = data[i * size:(i + 1) * size]
		if x[:16] == bytes(16):
			continue
		a, z = u64(x, 32), u64(x, 40)
		if not first <= a <= z <= last:
			raise ValueError("GPT_PARTITION")
		parts.append([a * s.sector, (z + 1) * s.sector])
	return {"partitii": parts, "rezerva": u64(b, 32)}


def _checksumNume(short):
	checksum = 0
	for char in short[:11]:
		checksum = (((checksum & 1) << 7) + (checksum >> 1) + char) & 255
	return checksum


def _urmaDirector(b, pos, end, maximum):
	"""Read consecutive LFN slots as evidence only, even after a directory end marker."""
	first = b[pos]
	deleted = first == 0xe5
	if not deleted and not 0x41 <= first <= 0x54:
		return None
	pieces = []
	for i in range(21):
		p = pos + 32 * i
		if p + 32 > end:
			return None
		x = b[p:p + 32]
		if x[11] != 15:
			break
		if x[12] or u16(x, 26) or x[13] != b[pos + 13]:
			return None
		if x[0] != (first if deleted or not i else first - 64 - i):
			return None
		pieces.append(x[1:11] + x[14:26] + x[28:32])
	else:
		return None
	if not pieces or x[11] & 0xd8 != 16 or u32(x, 28) or not x[0] or (x[0] == 0xe5) != deleted:
		return None
	if not deleted and (len(pieces) != first - 64 or _checksumNume(x) != b[pos + 13]):
		return None
	cluster = (u16(x, 20) << 16 | u16(x, 26)) & 0x0fffffff
	if not 2 <= cluster <= maximum:
		return None
	try:
		name = b"".join(reversed(pieces)).decode("utf-16le")
	except UnicodeError:
		return None
	name, _, padding = name.partition("\0")
	if padding.strip("\uffff") or not name or name in (".", "..") or len(name.encode("utf-16le")) > 510:
		return None
	if any(ord(ch) < 32 or ch in '/\\:*?"<>|\uffff' for ch in name):
		return None
	return {"nume": name, "cluster": cluster, "sters": deleted, "recuperat": False}


class Fat:
	def __init__(self, s, baza=0, limita=None):
		self.s, self.baza = s, baza
		b = s.citeste(baza, 512)
		self.bps, self.spc, self.res, self.nf = u16(b, 11), b[13], u16(b, 14), b[16]
		self.sectoare, self.fatsz, self.root = u32(b, 32), u32(b, 36), u32(b, 44)
		self.flags = u16(b, 40)
		if b[510:512] != b"\x55\xaa" or b[0] not in (0xeb, 0xe9) or self.bps not in (512, 1024, 2048, 4096):
			raise ValueError("BPB")
		if not self.spc or self.spc & (self.spc - 1) or self.spc > 128 or self.nf not in (1, 2) or not self.res or not self.fatsz:
			raise ValueError("BPB_GEOMETRY")
		if u16(b, 17) or u16(b, 22) or u16(b, 42):
			raise ValueError("BPB_FAT32")
		self.cb = self.bps * self.spc
		self.fatbytes = self.fatsz * self.bps
		self.data = (self.res + self.nf * self.fatsz) * self.bps
		self.clusters = (self.sectoare * self.bps - self.data) // self.cb
		if self.clusters < 65525 or self.clusters > 0x0fffffee or self.data >= self.sectoare * self.bps:
			raise ValueError("BPB_GEOMETRY")
		if self.sectoare * self.bps > min(limita or s.marime - baza, s.marime - baza):
			raise ValueError("BPB_SIZE")
		self.maxcluster = min(self.clusters + 1, self.fatbytes // 4 - 1)
		if not 2 <= self.root <= self.maxcluster:
			raise ValueError("FAT_ROOT")
		self.probleme = []
		if self.clusters + 2 > self.fatbytes // 4:
			self.probleme.append("BPB_FAT_INCOMPATIBLE")
		if self.flags & 0x80 and self.flags & 15 >= self.nf:
			raise ValueError("FAT_ACTIVE")
		self.active = (self.flags & 15) if self.flags & 0x80 else 0
		if self.entry(self.root) == 0:
			self.probleme.append("FAT_ROOT_ZERO")

	def entry(self, c, copie=None):
		if not 0 <= c <= self.maxcluster:
			raise ValueError("FAT_CLUSTER")
		copy = self.active if copie is None else copie
		return u32(self.s.citeste(self.baza + self.res * self.bps + copy * self.fatbytes + c * 4, 4), 0) & 0x0fffffff

	def controleaza(self, oprire=None):
		if self.nf == 2 and not self.flags & 0x80:
			for p in range(0, self.fatbytes, LOT):
				if oprire is not None and oprire.is_set():
					raise InterruptedError(_("Recuperarea a fost oprită. Poți relua pe același suport."))
				n = min(LOT, self.fatbytes - p)
				a = self.baza + self.res * self.bps + p
				if self.s.citeste(a, n) != self.s.citeste(a + self.fatbytes, n):
					self.probleme.append("FAT_DIVERGENT")
					break
		try:
			for c in self.lant(self.root):
				if oprire is not None and oprire.is_set():
					raise InterruptedError(_("Recuperarea a fost oprită. Poți relua pe același suport."))
		except ValueError:
			if "FAT_ROOT_ZERO" not in self.probleme:
				self.probleme.append("FAT_ROOT_CHAIN")
		return self.probleme

	def lant(self, start, size=None):
		if size == 0:
			return
		c = start
		tortoise, power, distance, count = start, 1, 0, 0
		while True:
			if not 2 <= c <= self.maxcluster:
				raise ValueError("FAT_CHAIN")
			count += 1
			# Every consulted entry must agree; never pick a convenient FAT copy.
			n = self.entry(c)
			if self.nf == 2 and not self.flags & 0x80 and self.entry(c, 1) != n:
				raise ValueError("FAT_DIVERGENT_CHAIN")
			yield c
			if n >= 0x0ffffff8:
				if size is not None and count * self.cb < size:
					raise ValueError("FAT_SHORT_CHAIN")
				return
			# Brent: cycle detection with constant memory and one FAT read/step.
			if n == tortoise:
				raise ValueError("FAT_CHAIN")
			distance += 1
			if distance == power:
				tortoise, power, distance = n, power * 2, 0
			c = n

	def cluster(self, c):
		if not 2 <= c <= self.maxcluster:
			raise ValueError("FAT_CLUSTER")
		return self.s.citeste(self.baza + self.data + (c - 2) * self.cb, self.cb)

	def director(self, start, root_brut=False, pozitii=False):
		lfn, check, expected = [], None, 0
		clusters = (start,) if root_brut else self.lant(start)
		for c in clusters:
			b = self.cluster(c)
			for p in range(0, len(b), 32):
				x = b[p:p + 32]
				if x[0] == 0:
					return
				if x[0] == 0xe5:
					lfn, expected = [], 0
					continue
				if x[11] == 15:
					seq = x[0] & 31
					if x[0] & 64:
						lfn, check, expected = [], x[13], seq
					if not 1 <= seq <= 20 or seq != expected or x[13] != check or x[12] or u16(x, 26):
						lfn, expected = [], 0
						continue
					lfn.insert(0, x[1:11] + x[14:26] + x[28:32]); expected -= 1
					continue
				checksum = _checksumNume(x)
				short = x[:8].decode("cp437").rstrip() + (("." + x[8:11].decode("cp437").rstrip()) if x[8:11].strip() else "")
				name = short
				if lfn and expected == 0 and checksum == check:
					try:
						name = b"".join(lfn).decode("utf-16le").split("\0")[0].rstrip("\uffff")
					except UnicodeError:
						pass
				lfn, expected = [], 0
				if name in (".", "..") or x[11] & 0xc8 or not name:
					continue
				if any(ch in name for ch in ("/", "\\", "\0")) or any(ord(ch) < 32 for ch in name):
					continue
				entry = {"nume": name, "cluster": (u16(x, 20) << 16 | u16(x, 26)) & 0x0fffffff,
					"marime": u32(x, 28), "director": bool(x[11] & 16)}
				if pozitii:
					entry["pozitie"] = self.baza + self.data + (c - 2) * self.cb + p
				yield entry


def _problemeExt(rez):
	if any(not e["root_valid"] for e in rez["ext"]):
		rez["probleme"].append("EXT_ROOT_INVALID")
	# A stale backup alone is not a reason to block a working volume.
	if any(not e["root_valid"] and e.get("index_jurnal_valid") is False for e in rez["ext"]):
		rez["probleme"].append("EXT_JOURNAL_INDEX_INVALID")
	rez["probleme"] = sorted(set(rez["probleme"]))
	rez["suspect"] = bool(rez["probleme"])


def diagnostic(s, oprire=None):
	b = s.citeste(0, min(512, s.marime))
	rez = {"probleme": [], "mbr": [], "gpt": [], "fat": [], "ext": [], "suspect": False,
		"octeti": s.marime, "amprenta": s.amprenta, "scanat": 0}
	if len(b) < 512:
		rez["probleme"].append("SOURCE_SHORT")
	else:
		bpb = b[0] in (0xeb, 0xe9) and u16(b, 11) in (512, 1024, 2048, 4096) and b[16] in (1, 2) and u16(b, 14) and u32(b, 36)
		if b[510:512] == b"\x55\xaa" and not bpb:
			for i in range(4):
				x = b[446 + i * 16:462 + i * 16]
				start, count = u32(x, 8), u32(x, 12)
				if x[4] and count:
					if start == 0 or (start + count) * s.sector > s.marime:
						rez["probleme"].append("MBR_GEOMETRY")
					else:
						rez["mbr"].append({"tip": x[4], "baza": start * s.sector, "sfarsit": (start + count) * s.sector})
		for lba in (1, s.marime // s.sector - 1):
			if lba < 1:
				continue
			try:
				g = _gpt(s, lba)
				if g:
					rez["gpt"].extend(g["partitii"])
					if g["rezerva"] >= s.marime // s.sector or s.citeste(g["rezerva"] * s.sector, 8) != b"EFI PART":
						rez["probleme"].append("GPT_BACKUP_MISSING")
			except (ValueError, OSError):
				rez["probleme"].append("GPT_INVALID")
		for m in rez["mbr"]:
			if m["tip"] != 0xee and any(max(m["baza"], a) < min(m["sfarsit"], z) for a, z in rez["gpt"]):
				rez["probleme"].append("MBR_GPT_OVERLAP")
		candidates = {0: s.marime}
		candidates.update({p["baza"]: p["sfarsit"] - p["baza"] for p in rez["mbr"] if p["tip"] != 0xee})
		candidates.update({a: z - a for a, z in rez["gpt"]})
		for base, limit in sorted(candidates.items()):
			if base + 2048 <= s.marime:
				e = _ext(s, base + 1024)
				if e:
					rez["ext"].append(e)
			boot = s.citeste(base, min(512, s.marime - base))
			if len(boot) == 512 and (boot[82:90] == b"FAT32   " or boot[0] in (0xeb, 0xe9) and u16(boot, 22) == 0 and u32(boot, 36)):
				try:
					f = Fat(s, base, limit)
					rez["fat"].append({"baza": base, "limita": limit, "probleme": f.controleaza(oprire)})
					rez["probleme"].extend(f.probleme)
				except ValueError as e:
					rez["probleme"].append(str(e))
		# Common backups, including grup343; recognition requires geometry
		# and coherent descriptors. Full scan remains in Recovery.pas.
		for base in candidates:
			for bs in (1024, 2048, 4096):
				for group in (1, 3, 5, 7, 9, 25, 27, 49, 81, 125, 243, 343):
					pos = base + (group * bs * 8 + (1 if bs == 1024 else 0)) * bs
					if pos + 1024 > s.marime:
						continue
					e = _ext(s, pos)
					if e and e["baza"] == base and e not in rez["ext"]:
						rez["ext"].append(e)
	_problemeExt(rez)
	return rez


def textDiagnostic(d):
	if d is None:
		return ""
	parts = []
	if "MBR_GPT_OVERLAP" in d["probleme"]:
		parts.append(_("Tabelele MBR și GPT se suprapun."))
	if any(p.startswith("BPB") for p in d["probleme"]):
		parts.append(_("Geometria FAT32 este incompatibilă cu discul sau cu tabela FAT."))
	if "FAT_ROOT_ZERO" in d["probleme"]:
		parts.append(_("Lanțul rădăcinii FAT32 începe cu un cluster liber (0)."))
	if "FAT_DIVERGENT" in d["probleme"]:
		parts.append(_("Copiile FAT sunt diferite."))
	if "GPT_INVALID" in d["probleme"]:
		parts.append(_("Tabela GPT este incompletă sau nu trece verificarea CRC."))
	if "GPT_BACKUP_MISSING" in d["probleme"]:
		parts.append(_("Copia de rezervă GPT lipsește."))
	if "EXT_JOURNAL_INDEX_INVALID" in d["probleme"]:
		parts.append(_("Rădăcina și indexul jurnalului ext sunt invalide."))
	if "MBR_GEOMETRY" in d["probleme"]:
		parts.append(_("Tabela MBR indică partiții în afara discului."))
	if any(p in d["probleme"] for p in ("FAT_ROOT", "FAT_ROOT_CHAIN")):
		parts.append(_("Rădăcina FAT32 are un lanț invalid."))
	if "SOURCE_UNREADABLE" in d["probleme"]:
		parts.append(_("Discul nu poate fi citit; montarea cu scriere a fost refuzată."))
	if d["suspect"]:
		parts.append(_("Păstrează originalul numai pentru citire. Exportul fișierelor nu este o copie integrală. Pentru toate sectoarele, alege „Copiază tot discul”."))
	else:
		parts.append(_("Structurile verificate nu arată incompatibilități. Integritatea tuturor fișierelor nu este dovedită."))
	for ext in d.get("ext", []):
		if not ext["root_valid"] and ext.get("index_jurnal_valid") is False:
			continue
		msg = (_("Superbloc ext de rezervă: rădăcină goală sau invalidă; sistemul nu este recuperat.") if not ext["root_valid"] else
			_("Superbloc ext coerent; existența fișierelor și recuperarea lor nu sunt dovedite."))
		if msg not in parts:
			parts.append(msg)
	return " ".join(parts)


def verificaScriere(cale, oprire=None):
	with Sursa(cale) as s:
		return diagnostic(s, oprire)


def _discFizic(dev):
	p = os.path.realpath("/sys/dev/block/%d:%d" % (os.major(dev), os.minor(dev)))
	return os.path.dirname(p) if os.path.exists(os.path.join(p, "partition")) else p


def altaDestinatie(s, destinatie):
	d = os.path.realpath(destinatie)
	st = os.stat(d)
	if not stat.S_ISDIR(st.st_mode):
		raise ValueError(_("Alege un dosar de pe alt suport montat."))
	dev = s.info.st_rdev if s.bloc else s.info.st_dev
	if dev == st.st_dev or s.bloc and _discFizic(dev) == _discFizic(st.st_dev):
		raise ValueError(_("Destinația este pe discul sursă. Alege alt suport."))
	return d


def _salveaza(cale, data):
	# The checkpoint belongs exclusively to the new recovery directory.
	import tempfile
	fd, tmp = tempfile.mkstemp(prefix=".stare-", dir=os.path.dirname(cale))
	with os.fdopen(fd, "w", encoding="utf-8") as f:
		json.dump(data, f, ensure_ascii=False); f.flush(); os.fsync(f.fileno())
	os.replace(tmp, cale)
	if os.name != "nt":
		fd = os.open(os.path.dirname(cale), os.O_RDONLY | os.O_DIRECTORY)
		try:
			os.fsync(fd)
		finally:
			os.close(fd)


def _sincronizeazaDosar(cale):
	if os.name != "nt":
		fd = os.open(cale, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0))
		try:
			os.fsync(fd)
		finally:
			os.close(fd)


def _indexJurnal(s, b, base, bs, blocks):
	# Only inspect the first level of a backed-up internal journal extent tree.
	# A plausible child header says nothing about the actual journal contents.
	if not (u32(b, 92) & 4 and u32(b, 224) and b[253] == 1 and u16(b, 268) == 0xf30a):
		return None
	count, capacity, depth = struct.unpack_from("<HHH", b, 270)
	if not depth or not 1 <= count <= capacity <= 4 or depth > 5:
		return None
	for i in range(count):
		p = 280 + i * 12
		child = u32(b, p + 4) | u16(b, p + 8) << 32
		if not 0 < child < blocks:
			return False
		header = s.citeste(base + child * bs, 12)
		magic, used, limit, level = struct.unpack_from("<HHHH", header)
		if magic != 0xf30a or level != depth - 1 or not 1 <= used <= limit <= (bs - 12) // 12:
			return False
	return True


def _ext(s, pos):
	if pos < 0 or pos + 1024 > s.marime:
		return None
	b = s.citeste(pos, 1024)
	if u16(b, 56) != 0xef53 or u32(b, 24) > 6 or u32(b, 76) > 1:
		return None
	if u32(b, 100) & 0x400:
		crc = 0xffffffff
		for char in b[:1020]:
			crc ^= char
			for _bit in range(8):
				crc = (crc >> 1) ^ (0x82f63b78 if crc & 1 else 0)
		if b[373] != 1 or crc != u32(b, 1020):
			return None
	bs, bpg, ipg, group = 1024 << u32(b, 24), u32(b, 32), u32(b, 40), u16(b, 90)
	blocks, inodes, isz = u32(b, 4), u32(b, 0), u16(b, 88) or 128
	if u32(b, 96) & 0x80:
		blocks |= u32(b, 336) << 32
	if not bpg or bpg > bs * 8 or not 1 <= ipg <= bs * 8 or not 128 <= isz <= bs or isz & (isz - 1) or not inodes or not blocks:
		return None
	base = pos - (group * bpg + u32(b, 20)) * bs if group else pos - 1024
	if base < 0 or base % 512 or base + blocks * bs > s.marime or group >= (blocks + bpg - 1) // bpg:
		return None
	desc = s.citeste(pos + bs if group or bs == 1024 else base + bs, 64)
	tab = u32(desc, 8)
	if u32(b, 96) & 0x80:
		tab |= u32(desc, 40) << 32
	if not 0 < tab < blocks or tab * bs + ipg * isz > blocks * bs:
		return None
	root = s.citeste(base + tab * bs + isz, isz)
	return {"pozitie": pos, "baza": base, "grupa": group, "bloc": bs, "root_valid": bool(u16(root, 0) & 0xf000 == 0x4000 and u32(root, 4)),
		"index_jurnal_valid": _indexJurnal(s, b, base, bs, blocks) if group else None,
		"uuid": b[104:120].hex(), "recuperat": False}


class _Imagine:
	"""Random access to ordered parts, including short parts saved on stop."""
	def __init__(self, s, dosar, stare, oprire=None):
		self.marime, self.sector, self.amprenta = s.marime, s.sector, s.amprenta
		self.dosar = dosar
		self.oprire = oprire
		self.verified = {}
		self.parts = stare["parti"]
		self.parti = []
		self.start = []
		self.fisier = self.index = None
		pos = 0
		for i, part in enumerate(self.parts):
			name, size = part["fisier"], part["octeti"]
			path = os.path.join(dosar, name)
			if (not name.startswith("disc-%08d-" % i) or os.path.basename(name) != name or
				not 0 < size <= PARTE or not stat.S_ISREG(os.lstat(path).st_mode) or os.stat(path).st_size != size):
				raise ValueError(_("Copia existentă s-a schimbat. Nu este suprascrisă."))
			self.start.append(pos)
			self.parti.append(path)
			pos += size
		self.total = pos
		if pos > self.marime or oprire is not None and (pos != self.marime or not stare.get("gata") or
			stare.get("amprenta") != s.amprenta or stare.get("sector") != self.sector or stare.get("octeti") != pos):
			raise ValueError(_("Copia nu a trecut verificarea SHA256."))

	def _identitate(self):
		st = os.fstat(self.fisier.fileno())
		return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns

	def verifica(self):
		if self.index is not None and self.verified.get(self.index) != self._identitate():
			raise OSError(errno.EIO, _("Copia nu a trecut verificarea SHA256."))

	def _verificaParte(self, i):
		# A resumed recovery can seek anywhere. Verify each part before its first
		# use, then check its identity on reopen instead of rehashing on each seek.
		if i not in self.verified:
			identity = self._identitate()
			h = hashlib.sha256()
			while True:
				if self.oprire.is_set():
					raise InterruptedError(_("Recuperarea a fost oprită. Poți relua pe același suport."))
				chunk = self.fisier.read(LOT)
				if not chunk:
					break
				h.update(chunk)
			if h.hexdigest() != self.parts[i]["sha256"]:
				raise OSError(errno.EIO, _("Copia nu a trecut verificarea SHA256."))
			self.verified[i] = identity
		self.verifica()

	def citeste(self, pos, n):
		from bisect import bisect_right
		if pos < 0 or n < 0 or pos + n > self.total:
			raise OSError(errno.EIO, _("Citirea depășește sursa."))
		data = b""
		while n:
			i = bisect_right(self.start, pos) - 1
			if self.index != i:
				self.close()
				self.fisier = open(self.parti[i], "rb")
				self.index = i
				if self.oprire is not None:
					try:
						self._verificaParte(i)
					except Exception:
						self.close()
						raise
			self.fisier.seek(pos - self.start[i])
			size = min(n, (self.start[i + 1] if i + 1 < len(self.start) else self.total) - pos)
			b = self.fisier.read(size)
			if len(b) != size:
				raise OSError(errno.EIO, _("Copia nu a trecut verificarea SHA256."))
			data += b
			pos += size
			n -= size
		return data

	def close(self):
		if self.fisier is not None:
			self.fisier.close()
			self.fisier = self.index = None


class Recuperare:
	"""A single thread owns the object. pas() has limited batches and durable state.

	The sampled fingerprint is not a full verification of a real medium.
	For images, inode/mtime also detects changes outside the sample.
	"""
	def __init__(self, s, destinatie, reluare=None, integrala=False, copie=None):
		self.destinatie = altaDestinatie(s, destinatie)
		# The original identifies the medium. All recovery reads use the copy
		# when the destination already contains a complete, matching image.
		self.s = s = copie or s
		dst = os.stat(self.destinatie)
		self.dest_id = (dst.st_dev, dst.st_ino)
		if reluare:
			self.dosar = os.path.realpath(reluare)
			if os.path.dirname(self.dosar) != self.destinatie or os.path.islink(reluare):
				raise ValueError(_("Dosarul de reluare nu aparține destinației."))
			with open(os.path.join(self.dosar, "stare.json"), encoding="utf8") as f:
				self.stare = json.load(f)
			if self.stare.get("amprenta") != s.amprenta or self.stare.get("versiune") != 1 or ("parti" in self.stare) != integrala:
				raise ValueError(_("Sursa s-a schimbat. Reluarea a fost refuzată."))
			if self.stare.get("copie_integrala") and copie is None:
				raise ValueError(_("Copia existentă s-a schimbat. Nu este suprascrisă."))
			if copie is not None and "urme_lfn" not in self.stare:
				# Older checkpoints never examined long slots. Replay from the
				# copy only, preserving exported files and their checksums.
				self.stare.update(pozitie=0, urme=[], urme_lfn=[], indicii_dcim=[], ext=[],
					directoare=[], scanare_incheiata=False, gata=False, diagnostic=diagnostic(s, copie.oprire))
		else:
			import tempfile
			self.dosar = tempfile.mkdtemp(prefix="HDS-recuperare-", dir=self.destinatie)
			self.stare = {"versiune": 1, "amprenta": s.amprenta, "pozitie": 0, "ext": [], "exportate": {}, "directoare": [], "urme": [],
				"octeti_exportati": 0, "erori": [], "gata": False, "scanare_incheiata": False, "export_incheiat": False,
				"diagnostic": {"fat": []} if integrala else diagnostic(s, copie.oprire if copie else None)}
			if integrala:
				self.stare.update(parti=[], octeti=s.marime, sector=s.sector, sursa=s.cale)
		if copie is not None:
			self.stare["copie_integrala"] = copie.dosar
		if not reluare:
			self.retine()
		self.fats = [] if integrala else [Fat(s, f["baza"], f["limita"]) for f in self.stare["diagnostic"]["fat"]]
		self.lock = os.open(os.path.join(self.dosar, ".activ"), os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
		try:
			if os.name == "nt":
				import msvcrt
				msvcrt.locking(self.lock, msvcrt.LK_NBLCK, 1)
			else:
				import fcntl
				fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
		except Exception:
			os.close(self.lock)
			raise

	def close(self):
		if self.lock is not None:
			os.close(self.lock)
			self.lock = None

	def retine(self):
		self.s.verifica()
		self.verificaDestinatie()
		_salveaza(os.path.join(self.dosar, "stare.json"), self.stare)

	def verificaDestinatie(self):
		dst = os.stat(self.destinatie)
		if (dst.st_dev, dst.st_ino) != self.dest_id or os.stat(self.dosar).st_dev != dst.st_dev or os.path.commonpath((os.path.realpath(self.dosar), self.destinatie)) != self.destinatie:
			raise ValueError(_("Destinația s-a schimbat. Exportul a fost oprit."))
		# We do not follow links inserted into the recovery's own tree.
		if os.path.islink(self.dosar) or os.path.islink(os.path.join(self.dosar, "stare.json")):
			raise ValueError(_("Destinația s-a schimbat. Exportul a fost oprit."))

	def _urme(self, b, pos, n):
		# Raw byte hits are not directory entries. Keep the legacy search separate.
		raw = self.stare["urme"]
		if len(raw) < 10000:
			lower = b.lower()
			for pattern, kind in ((b"samsung m30", "ascii"), ("samsung m30".encode("utf-16le"), "utf16")):
				hit = lower.find(pattern)
				while 0 <= hit < n and len(raw) < 10000:
					raw.append({"pozitie": pos + hit, "fel": kind, "recuperat": False})
					hit = lower.find(pattern, hit + 1)
			if len(raw) >= 10000:
				self.stare["urme_limitate"] = True
		hits = self.stare.setdefault("urme_lfn", [])
		for f in self.fats:
			if len(hits) >= 10000:
				return
			start = f.baza + f.data
			end = start + f.clusters * f.cb - pos
			left, right = max(0, start - pos), min(n, end)
			if left >= right:
				continue
			# Locate the attribute and type before decoding any 32-byte slot.
			i = b.find(b"\x0f\x00", left + 11, right)
			while i >= 0:
				off = i - 11
				if (pos + off - start) % 32 == 0:
					hit = _urmaDirector(b, off, min(end, len(b)), f.clusters + 1)
					if hit:
						# Deleted continuation slots lost their ordinal, so only
						# accept the first slot in a contiguous deleted run.
						if hit["sters"] and pos + off > start:
							prev = b[off - 32:off] if off >= 32 else f.s.citeste(pos + off - 32, 32)
							if prev[0] == 229 and prev[11:14] == b[off + 11:off + 14]:
								i = b.find(b"\x0f\x00", i + 1, right)
								continue
						hit.update(pozitie=pos + off, baza=f.baza)
						hits.append(hit)
						if len(hits) >= 10000:
							self.stare["urme_lfn_limitate"] = True
							return
				i = b.find(b"\x0f\x00", i + 1, right)

	def _indicii(self, b, pos, n=None):
		self._urme(b, pos, n or len(b))
		# A deleted short name has lost its first byte. Never infer recovery
		# from a name alone, including records in unallocated clusters.
		for f in self.fats:
			start = f.baza + f.data
			end = start + f.clusters * f.cb
			left, right = max(0, start - pos), min(n or len(b), end - pos)
			if left >= right:
				continue
			hits = self.stare.setdefault("indicii_dcim", [])
			i = b.find(b"CIM       ", left, right)
			while i >= 0:
				offset = i - 1
				x = b[offset:offset + 32]
				if (offset >= left and (pos + offset - start) % 32 == 0 and len(x) == 32 and
					x[0] in (68, 229) and x[11] & 0xd8 == 16 and not u32(x, 28)):
					c = (u16(x, 20) << 16 | u16(x, 26)) & 0x0fffffff
					if 2 <= c <= f.clusters + 1:
						if len(hits) >= 10000:
							self.stare["indicii_limitate"] = True
							return
						hits.append({"pozitie": pos + offset, "baza": f.baza, "cluster": c,
							"sters": x[0] == 229, "recuperat": False})
				i = b.find(b"CIM       ", i + 1, right)

	def _cai(self, oprire):
		# Match the exact directory slot. A reused cluster is not a path.
		for f in self.fats:
			hits = {x["pozitie"]: x for x in self.stare.get("indicii_dcim", []) if x["baza"] == f.baza and not x["sters"]}
			queue, seen = [(f.root, "")], set()
			while hits and queue:
				c, prefix = queue.pop()
				if oprire is not None and oprire.is_set():
					return
				if c in seen:
					continue
				seen.add(c)
				try:
					for e in f.director(c, c == f.root and f.entry(c) == 0, pozitii=True):
						if oprire is not None and oprire.is_set():
							return
						if not e["director"]:
							continue
						path = prefix + e["nume"]
						hit = hits.pop(e["pozitie"], None)
						if hit and e["nume"].casefold() == "dcim":
							hit["cale"] = path
						if len(path) < 4096 and len(queue) + len(seen) < 100000:
							queue.append((e["cluster"], path + "/"))
				except ValueError:
					continue

	def _verificaParti(self, image, oprire, progres, compara=0, scanare=False):
		try:
			for i, part in enumerate(self.stare["parti"]):
				self.verificaDestinatie()
				h = hashlib.sha256()
				for n in range(0, part["octeti"], LOT):
					if oprire.is_set():
						return
					p = image.start[i] + n
					b = image.citeste(p, min(LOT, part["octeti"] - n))
					if i < compara and b != self.s.citeste(p, len(b)):
						raise ValueError(_("Copia existentă s-a schimbat. Nu este suprascrisă."))
					h.update(b)
					if scanare:
						# A maximum of 20 long slots followed by one short slot.
						tail = image.citeste(p + len(b), min(672, image.total - p - len(b)))
						self._indicii(b + tail, p, len(b))
					progres(p + len(b), True)
				if h.hexdigest() != part["sha256"]:
					raise OSError(errno.EIO, _("Copia nu a trecut verificarea SHA256."))
		finally:
			image.close()

	def copiaza(self, oprire, progres):
		"""Commit only durable parts. Verify the entire image before reporting success."""
		import tempfile
		self.stare.update(gata=False, scanare_incheiata=False, indicii_dcim=[], indicii_limitate=False)
		self.stare.update(urme=[], urme_lfn=[], urme_limitate=False, urme_lfn_limitate=False)
		self.retine()
		parts = self.stare["parti"]
		previous = len(parts)
		image = _Imagine(self.s, self.dosar, self.stare)
		pos = image.total
		if pos != self.stare["pozitie"]:
			raise ValueError(_("Copia existentă s-a schimbat. Nu este suprascrisă."))
		if not oprire.is_set() and pos < self.s.marime and shutil.disk_usage(self.dosar).free < self.s.marime - pos + LOT:
			raise OSError(errno.ENOSPC, _("Spațiu insuficient pe destinație. Poți relua pe același suport după eliberarea spațiului."))
		if 0 < pos < self.s.marime:
			# Check the prefix before consuming more space on a resumed copy.
			self._verificaParti(image, oprire, progres, previous)
			previous = 0
		while pos < self.s.marime and not oprire.is_set():
			self.verificaDestinatie()
			fd, path = tempfile.mkstemp(prefix="disc-%08d-" % len(parts), suffix=".img", dir=self.dosar)
			h = hashlib.sha256()
			start = pos
			try:
				with os.fdopen(fd, "wb") as out:
					while pos < min(start + PARTE, self.s.marime):
						b = self.s.citeste(pos, min(LOT, self.s.marime - pos))
						out.write(b)
						h.update(b)
						pos += len(b)
						progres(pos, False)
						if oprire.is_set():
							break
					out.flush()
					os.fsync(out.fileno())
				_sincronizeazaDosar(self.dosar)
			except Exception:
				# Only remove this attempt's uncommitted file on the same device.
				self.verificaDestinatie()
				os.unlink(path)
				raise
			parts.append({"fisier": os.path.basename(path), "sha256": h.hexdigest(), "octeti": pos - start})
			self.stare["pozitie"] = pos
			self.retine()
		if oprire.is_set():
			return
		image = _Imagine(self.s, self.dosar, self.stare)
		try:
			self.stare["diagnostic"] = diagnostic(image, oprire)
			self.fats = [Fat(image, f["baza"], f["limita"]) for f in self.stare["diagnostic"]["fat"]]
			self._verificaParti(image, oprire, progres, previous, scanare=True)
			self._cai(oprire)
		finally:
			image.close()
		if not oprire.is_set() and image.total == self.s.marime:
			self.stare.update(gata=True, scanare_incheiata=True)
			self.retine()

	def pas(self, oprire=None):
		if oprire is not None and oprire.is_set():
			self.retine()
			return False
		self.s.verifica()
		p = self.stare["pozitie"]
		if p < self.s.marime:
			n = min(LOT, self.s.marime - p)
			b = self.s.citeste(p, min(n + 1024, self.s.marime - p))
			self._indicii(b, p, n)
			# The alignment of an ext structure is 512; a simple signature is not enough.
			hit = b.find(b"\x53\xef")
			while hit >= 0:
				off = hit - 56
				if 0 <= off < n and off % 512 == 0:
					e = _ext(self.s, p + off)
					if e and e not in self.stare["ext"]:
						self.stare["ext"].append(e)
				hit = b.find(b"\x53\xef", hit + 1)
			# Orphan directories only with coherent . and .. entries and own cluster.
			for f in self.fats:
				data = f.baza + f.data
				first = max(2, 2 + (p - data + f.cb - 1) // f.cb)
				last = min(f.maxcluster + 1, 2 + (p + n - data + f.cb - 1) // f.cb)
				for c in range(first, last):
					off = data + (c - 2) * f.cb - p
					x = b[off:off + 64]
					if x[:11] == b".          " and x[11] == 16 and x[32:43] == b"..         " and x[43] == 16 and (u16(x, 20) << 16 | u16(x, 26)) == c:
						candidate = [f.baza, c]
						if candidate not in self.stare["directoare"] and len(self.stare["directoare"]) < 100000:
							self.stare["directoare"].append(candidate)
			self.stare["pozitie"] += n
			# Batch of citire1MiB, checkpoint16MiB; saved immediately on stop.
			# After a crash, at most the last checkpoint batch is re-read.
			if self.stare["pozitie"] % (16 * LOT) == 0 or self.stare["pozitie"] == self.s.marime:
				self.retine()
			return True
		self._cai(oprire)
		if oprire is not None and oprire.is_set():
			self.retine()
			return False
		self.stare["diagnostic"]["ext"] = self.stare["ext"]
		_problemeExt(self.stare["diagnostic"])
		self.stare["diagnostic"]["scanat"] = p
		self.stare["scanare_incheiata"] = True
		self.retine()
		return False

	def exporta(self, f, entry, cale, oprire=None):
		self.verificaDestinatie()
		key = "%d:%d:%s" % (f.baza, entry["cluster"], "/".join(cale))
		if key in self.stare["exportate"]:
			record = self.stare["exportate"][key]
			path = os.path.join(self.dosar, record["salvat"])
			if os.path.commonpath((os.path.realpath(path), self.dosar)) != self.dosar or os.path.islink(path):
				raise ValueError(_("Destinația s-a schimbat. Exportul a fost oprit."))
			with open(path, "rb") as src:
				h = hashlib.file_digest(src, "sha256").hexdigest()
			if h != record["sha256"]:
				raise ValueError(_("Copia existentă s-a schimbat. Nu este suprascrisă."))
			return
		parts = []
		for index, name in enumerate(cale):
			invalid = name in ("", ".", "..") or any(c in name for c in '/\\\0<>:"|?*') or name.endswith((".", " "))
			if invalid or len(name.encode("utf8")) > 180:
				ext = os.path.splitext(name)[1]
				if index != len(cale) - 1 or len(ext) > 16 or not ext.isascii() or not ext[1:].isalnum():
					ext = ""
				name = "nume-" + hashlib.sha256(name.encode("utf8")).hexdigest()[:20] + ext
			parts.append(name)
		folder = os.path.join(self.dosar, "fisiere", "fat-%d" % f.baza, *parts[:-1])
		if os.path.commonpath((os.path.realpath(folder), self.dosar)) != self.dosar:
			raise ValueError(_("Destinația s-a schimbat. Exportul a fost oprit."))
		parent = folder
		while parent != self.dosar:
			if os.path.islink(parent):
				raise ValueError(_("Destinația s-a schimbat. Exportul a fost oprit."))
			parent = os.path.dirname(parent)
		os.makedirs(folder, exist_ok=True)
		path = os.path.join(folder, parts[-1])
		stem, ext = os.path.splitext(parts[-1])
		suffix = 0
		while os.path.lexists(path):
			# Duplicates/case aliases and incomplete old attempts remain untouched.
			suffix += 1
			path = os.path.join(folder, stem + "-copie-%d" % suffix + ext)
		if shutil.disk_usage(folder).free < entry["marime"] * 2 + LOT:
			raise _SpatiuInsuficient(errno.ENOSPC, _("Spațiu insuficient pe destinație. Poți relua pe același suport după eliberarea spațiului."))
		# Validate the complete chain before exporting even its first bytes.
		for c in f.lant(entry["cluster"], entry["marime"]):
			if oprire is not None and oprire.is_set():
				raise InterruptedError()
		h, remain = hashlib.sha256(), entry["marime"]
		# Each attempt has a fresh exclusive path. Interrupted files remain explicitly partial.
		import tempfile
		fd, tmp = tempfile.mkstemp(prefix=".partial-", dir=folder)
		with os.fdopen(fd, "wb") as out:
			for c in f.lant(entry["cluster"], entry["marime"]):
				if oprire is not None and oprire.is_set():
					raise InterruptedError()
				b = f.cluster(c)[:remain]
				out.write(b); h.update(b); remain -= len(b)
			out.flush(); os.fsync(out.fileno())
		self.s.verifica()
		with open(tmp, "rb") as src:
			check = hashlib.file_digest(src, "sha256").hexdigest()
		if remain or check != h.hexdigest():
			raise OSError(errno.EIO, _("Copia nu a trecut verificarea SHA256."))
		# Exclusive create + stream avoids rename replacing an existing file on POSIX.
		with open(path, "xb") as out, open(tmp, "rb") as src:
			shutil.copyfileobj(src, out, LOT); out.flush(); os.fsync(out.fileno())
		with open(path, "rb") as src:
			if hashlib.file_digest(src, "sha256").hexdigest() != check:
				raise OSError(errno.EIO, _("Copia nu a trecut verificarea SHA256."))
		os.unlink(tmp)
		# The copy name must be durable before the checkpoint that cited it.
		parent = folder
		while True:
			_sincronizeazaDosar(parent)
			if parent == self.dosar:
				break
			parent = os.path.dirname(parent)
		self.stare["exportate"][key] = {"original": cale, "salvat": os.path.relpath(path, self.dosar), "sha256": check, "octeti": entry["marime"]}
		self.stare["octeti_exportati"] += entry["marime"]
		self.retine()

	def _intrari(self, oprire, prioritate):
		for f in self.fats:
			if not f.probleme and not prioritate:
				continue
			queue = [(c, ["director-orfan-%d" % c], False) for base, c in self.stare["directoare"] if base == f.baza]
			raw_root = f.entry(f.root) == 0 and (f.nf == 1 or f.flags & 0x80 or f.entry(f.root, 1) == 0)
			queue.append((f.root, [], raw_root))
			seen = set()
			while queue:
				if oprire is not None and oprire.is_set():
					return
				cluster, path, brut = queue.pop()
				if cluster in seen:
					continue
				seen.add(cluster)
				try:
					# END inside a directory can hide a free or broken FAT link.
					# Only the known root is readable without a chain.
					if not brut:
						for _cluster in f.lant(cluster):
							if oprire is not None and oprire.is_set():
								return
					for e in f.director(cluster, brut):
						if oprire is not None and oprire.is_set():
							return
						cale = path + [e["nume"]]
						if e["director"]:
							queue.append((e["cluster"], cale, False))
						elif not f.probleme or _prioritar(cale) == prioritate:
							yield f, e, cale
				except ValueError as exc:
					if prioritate:
						self.stare["erori"].append({"cluster": cluster, "motiv": str(exc)})

	def fisiere(self, oprire=None):
		self.stare["export_incheiat"] = self.stare["gata"] = False
		spatiu = None
		# Revisit damaged directory trees instead of keeping a full inventory in RAM.
		for prioritate in (True, False):
			for f, e, cale in self._intrari(oprire, prioritate):
				try:
					self.exporta(f, e, cale, oprire)
				except _SpatiuInsuficient as exc:
					spatiu = exc.strerror
				except InterruptedError:
					self.retine()
					return
				except ValueError as exc:
					self.stare["erori"].append({"cale": cale, "motiv": str(exc)})
			if oprire is not None and oprire.is_set():
				self.retine()
				return
		if spatiu is not None:
			self.retine()
			raise OSError(errno.ENOSPC, spatiu)
		self.stare["export_incheiat"] = True
		self.stare["gata"] = bool(self.stare["scanare_incheiata"])
		self.retine()
