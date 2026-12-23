# Copyright (C) 2026 moneasoftware.com & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""UBI backup for Vu+ NAND: MTD read-only, working files exclusively on USB.

Current geometry must confirm the board's image profile. No VID offsets
or multiboot slots are guessed and no MTD writing program is executed.
"""
import binascii
import gzip
import os
import re
import shutil
import struct
import subprocess
import tarfile
import tempfile
import time
import zipfile
import zlib

MODELE = {'vusolose': 'solose', 'vusolo2': 'solo2', 'vuduo2': 'duo2', 'vuzero': 'zero'}
MAX_KERNEL = 64 * 1024 * 1024
REZERVA = 64 * 1024 * 1024


class NandInvalida(ValueError):
	pass


def _text(root, path):
	with open(os.path.join(root or '/', path.lstrip('/')), encoding='ascii') as f:
		return f.read(16384).strip()


def plan(reguli, radacina=None, unelte=True):
	"""A single UBIFS root of the current NAND, with geometry verified from two ABIs."""
	r = reguli or {}
	model = r.get('machinebuild', '')
	if model not in MODELE or r.get('kernel_part') != 'mtd2' or r.get('rootfs_part') != 'mtd0':
		raise NandInvalida('model sau partitii NAND necunoscute')
	cmd = _text(radacina, 'proc/cmdline').split()
	if any(c.startswith(('moh_image=', 'rootsubdir=', 'kernel=')) or c == 'kexec=1' for c in cmd):
		raise NandInvalida('pornire multipla NAND')
	if os.path.exists(os.path.join(radacina or '/', '.multinfo')):
		raise NandInvalida('radacina externa')
	root = None
	for line in _text(radacina, 'proc/mounts').splitlines():
		c = line.split()
		if len(c) >= 3 and c[1] == '/' and c[2] != 'rootfs':
			root = c[:3]
	if not root or root[2] != 'ubifs':
		raise NandInvalida('radacina nu este UBIFS')
	match = re.fullmatch(r'(?:/dev/)?ubi(\d+)(?::rootfs|_0)', root[0])
	if not match:
		raise NandInvalida('volum radacina necunoscut')
	ubi = 'ubi' + match[1]
	u = 'sys/class/ubi/' + ubi
	m = 'sys/class/mtd/mtd0/'
	if _text(radacina, m + 'type') != 'nand' or _text(radacina, u + '/mtd_num') != '0':
		raise NandInvalida('UBI nu apartine partitiei NAND')
	peb = int(_text(radacina, m + 'erasesize'))
	io = int(_text(radacina, m + 'writesize'))
	size = int(_text(radacina, m + 'size'))
	leb = int(_text(radacina, u + '/eraseblock_size'))
	count = int(_text(radacina, u + '_0/reserved_ebs'))
	if (peb, io, leb) != (131072, 2048, 126976) or size <= 0 or size % peb or not 17 <= count < size // peb:
		raise NandInvalida('geometrie NAND incompatibila')
	k = 'sys/class/mtd/mtd2/'
	if (_text(radacina, k + 'name') != 'kernel' or _text(radacina, k + 'type') != 'nand' or
			int(_text(radacina, k + 'erasesize')) != peb or not 0 < int(_text(radacina, k + 'size')) <= MAX_KERNEL):
		raise NandInvalida('partitie nucleu NAND incompatibila')
	if (int(_text(radacina, u + '/min_io_size')) != io or _text(radacina, u + '_0/name') != 'rootfs' or
			int(_text(radacina, u + '_0/usable_eb_size')) != leb or int(_text(radacina, u + '/volumes_count')) != 1):
		raise NandInvalida('volumele NAND nu corespund imaginii simple')
	tools = {n: shutil.which(n) for n in ('nanddump', 'mkfs.ubifs', 'ubinize')}
	if unelte and not all(tools.values()):
		raise NandInvalida('uneltele copiei NAND lipsesc')
	return dict(model=model, subcale='vuplus/' + MODELE[model], peb=peb, io=io, leb=leb,
		count=count, size=size, tools=tools)


def forma(reguli):
	model = (reguli or {}).get('machinebuild')
	if model not in MODELE:
		return None
	return dict(fel='vuplus-nand', subcale='vuplus/' + MODELE[model], kernel='kernel_cfe_auto.bin',
		rootfs='root_cfe_auto.bin', sufix='_usb.zip', in_plus=())


def _elf(data):
	"""MIPS ELF file limit; BSS and NAND padding do not become a kernel file."""
	if (len(data) < 52 or data[:7] != b'\x7fELF\x01\x01\x01' or struct.unpack_from('<HHI', data, 16) != (2, 8, 1)):
		raise NandInvalida('nucleu ELF MIPS necunoscut')
	ph, sh = struct.unpack_from('<II', data, 28)
	eh, phent, phnum, shent, shnum = struct.unpack_from('<HHHHH', data, 40)
	if eh != 52 or phent != 32 or not 1 <= phnum <= 128 or shnum > 65535 or (shnum and shent != 40):
		raise NandInvalida('tabele ELF invalide')
	end = max(52, ph + phent * phnum, sh + shent * shnum if shnum else 0)
	if end > min(len(data), MAX_KERNEL):
		raise NandInvalida('tabele ELF trunchiate')
	for i in range(phnum):
		o = ph + i * phent
		offset = struct.unpack_from('<I', data, o + 4)[0]
		length = struct.unpack_from('<I', data, o + 16)[0]
		end = max(end, offset + length)
	for i in range(shnum):
		o = sh + i * shent
		kind = struct.unpack_from('<I', data, o + 4)[0]
		if kind != 8:
			offset, length = struct.unpack_from('<II', data, o + 16)
			end = max(end, offset + length)
	if end > min(len(data), MAX_KERNEL):
		raise NandInvalida('nucleu ELF trunchiat')
	return data[:end]


def nucleu(data):
	"""CFE format is gzip of the ELF, as in image building, with verified CRC."""
	if data.startswith(b'\x1f\x8b'):
		dec = zlib.decompressobj(31)
		try:
			plain = dec.decompress(data, MAX_KERNEL + 1)
		except zlib.error as error:
			raise NandInvalida('CRC gzip al nucleului invalid') from error
		if not dec.eof or len(plain) > MAX_KERNEL or _elf(plain) != plain or dec.unused_data.strip(b'\x00\xff'):
			raise NandInvalida('nucleu gzip incomplet sau prea mare')
		return data[:len(data) - len(dec.unused_data)]
	plain = _elf(data)
	if data[len(plain):].strip(b'\x00\xff'):
		raise NandInvalida('date necunoscute dupa nucleu')
	return gzip.compress(plain, compresslevel=9, mtime=0)


def verificaUbi(path, p):
	"""EC/VID and CRC for each PEB, plus UBIFS superblock. Does not validate a tar as UBI."""
	peb, io, leb = p['peb'], p['io'], p['leb']
	size = os.path.getsize(path)
	if size == 0 or size % peb or size > p['size']:
		raise NandInvalida('lungime UBI invalida')
	found = False
	with open(path, 'rb') as f:
		for i in range(size // peb):
			block = f.read(peb)
			if block[:4] != b'UBI#' or block[4] != 1 or struct.unpack_from('>I', block, 60)[0] != (binascii.crc32(block[:60]) ^ 0xffffffff):
				raise NandInvalida('antet EC invalid')
			vid, start = struct.unpack_from('>II', block, 16)
			if vid != io or start != peb - leb:
				raise NandInvalida('offseturile UBI nu corespund geometriei')
			h = block[vid:vid + 64]
			if h[:4] != b'UBI!' or struct.unpack_from('>I', h, 60)[0] != (binascii.crc32(h[:60]) ^ 0xffffffff):
				raise NandInvalida('antet VID invalid')
			volume, lnum = struct.unpack_from('>II', h, 8)
			if volume not in (0, 0x7fffefff):
				raise NandInvalida('volum UBI neasteptat')
			if volume == 0 and lnum == 0:
				node = block[start:start + 4096]
				length = struct.unpack_from('<I', node, 16)[0]
				if (node[:4] != b'1\x18\x10\x06' or node[20] != 6 or not 64 <= length <= len(node) or
						struct.unpack_from('<I', node, 4)[0] != (binascii.crc32(node[8:length]) ^ 0xffffffff)):
					raise NandInvalida('superbloc UBIFS invalid')
				found = True
	if not found:
		raise NandInvalida('superbloc UBIFS absent')
	return True


def _run(args, oprit, stop):
	"""No shell, raw diagnostic or subprocess remaining after cancellation."""
	with tempfile.TemporaryFile() as err:
		proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err)
		try:
			while proc.poll() is None:
				if oprit and oprit():
					raise stop()
				time.sleep(0.1)
			if proc.returncode:
				raise NandInvalida('unealta copiei a esuat: ' + os.path.basename(args[0]))
		finally:
			if proc.poll() is None:
				proc.terminate()
				try:
					proc.wait(timeout=3)
				except subprocess.TimeoutExpired:
					proc.kill()
					proc.wait()


def _verificaStick(C, punct, radacina=None):
	"""The root is unpacked on the stick, so it must keep Unix links, permissions and nodes; FAT32, exFAT and NTFS do not (ntfs-3g
	accepts links, but not the permissions, so the copy would be a wrong system). Said before anything is read, with the file system
	found, not as a failure without a reason (LOT2212T)."""
	from Components.HdsAplicatiiStick import FS_FARA_LEGATURI, numeFs
	tip = next((m['tip'] for m in C._montariCopie(radacina) if m['punct'] == punct), '')
	if tip in FS_FARA_LEGATURI:
		_ = C._
		raise C.EroareCopie(_('Stickul de la %s este %s, dar trebuie ext4. Îl poți formata din %s (se șterge tot de pe el).') % (
			punct, numeFs(tip), ' > '.join(_(x) for x in ('Menu', 'Settings', 'Recording & Storage Setup'))))


def copie(C, punct, *, radacina=None, radacina_arhivei=None, amprenta=None, progres=None, oprit=None, acum=None):
	"""Common TV/web engine. C is HdsCopieImagine; only the verified ZIP receives the final name."""
	start = time.time()
	reguli = C.P.citesteReguli(radacina)
	p = plan(reguli, radacina)
	fel = forma(reguli)
	progress = progres if progres is not None else {}
	name = C.numeCopie(C.P.versiuneAcum(radacina) or reguli.get('version', ''), p['model'], acum)
	target = os.path.join(punct, name + fel['sufix'])
	partial = target + C.SUFIX_LUCRU
	linked = False
	_verificaStick(C, punct, radacina)
	try:
		if radacina_arhivei is None:
			radacina_arhivei = C.legaRadacina()
			linked = True
		exclus = set(os.path.join(radacina_arhivei, s.lstrip('/')) for s in C._swapuri(radacina))
		total, _intrari = C.numaraRadacina(radacina_arhivei, exclus)
		necesar, liber = total * 5 + REZERVA, C._octetiLiberi(punct)
		if liber < necesar:
			raise C.EroareCopie(C._("Pe stick nu e destul loc: copia are nevoie de cam %s, iar liberi sunt %s.") % (
				C._gb(necesar), C._gb(liber)))
		with tempfile.TemporaryDirectory(prefix='.hds-copie-nand-', dir=punct) as temp:
			os.chmod(temp, 0o700)
			# Intermediate folder must preserve Unix links, permissions, and nodes.
			link = os.path.join(temp, 'legatura-proba')
			os.symlink('tinta-proba', link)
			if not os.path.islink(link):
				raise NandInvalida('mediul USB nu pastreaza legaturi Unix')
			os.unlink(link)
			kernel_path = os.path.join(temp, 'kernel.dump')
			progress.update(pas=C.PAS_NUCLEU, total=0, gata=0, inceput=time.time())
			_run([p['tools']['nanddump'], '--bb=skipbad', '--omitoob', '--quiet', '--file=' + kernel_path,
				os.path.join(radacina or '/', 'dev/mtd2')], oprit, C.Oprita)
			with open(kernel_path, 'rb') as f:
				kernel = nucleu(f.read(MAX_KERNEL + 1))
			os.unlink(kernel_path)
			progress.update(pas=C.PAS_SISTEM, total=total, gata=0, inceput=time.time())
			archive = os.path.join(temp, 'root.tar')
			with tarfile.open(archive, 'w', format=tarfile.GNU_FORMAT) as tar:
				seen, skipped = C.scrieArhiva(tar, radacina_arhivei, progress, oprit, exclus, strict=True)
			if set(C.OBLIGATORII) - seen or skipped:
				raise NandInvalida('radacina incompleta la copiere')
			root = os.path.join(temp, 'root')
			os.mkdir(root)
			with tarfile.open(archive) as tar:
				# This is exclusively the tar made just above, not a received archive.
				for member in tar:
					if oprit and oprit():
						raise C.Oprita()
					tar.extract(member, root, filter='fully_trusted')
			os.unlink(archive)
			ubifs = os.path.join(temp, 'root.ubifs')
			ubi = os.path.join(temp, 'root.ubi')
			# zlib like the image of the site (MKFS_EXTRA): with the default lzo the copy of a full memory would not fit back in it,
			# and it takes twice as long (Solo2 root, the mips tool under qemu on the PC: 48 s and 99.9 MB, against 108 s and 110.7 MB).
			_run([p['tools']['mkfs.ubifs'], '-r', root, '-o', ubifs, '-m', str(p['io']), '-e', str(p['leb']),
				'-c', str(p['count']), '-x', 'zlib'], oprit, C.Oprita)
			config = os.path.join(temp, 'ubinize.cfg')
			with open(config, 'w', encoding='utf-8') as f:
				f.write('[rootfs]\nmode=ubi\nimage=%s\nvol_id=0\nvol_type=dynamic\nvol_name=rootfs\n'
					'vol_size=%d\nvol_flags=autoresize\n' % (ubifs, p['leb'] * p['count']))
			_run([p['tools']['ubinize'], '-o', ubi, '-m', str(p['io']), '-p', str(p['peb']), '-O', str(p['io']), config], oprit, C.Oprita)
			verificaUbi(ubi, p)
			import hashlib
			with open(ubi, 'rb') as f:
				root_hash = hashlib.file_digest(f, 'sha256').hexdigest()
			sums = dict(kernel_sha256=hashlib.sha256(kernel).hexdigest(), rootfs_sha256=root_hash)
			with zipfile.ZipFile(partial, 'w', compression=zipfile.ZIP_STORED) as z:
				sc = fel['subcale']
				z.writestr(sc + '/' + fel['kernel'], kernel)
				z.write(ubi, sc + '/' + fel['rootfs'])
				z.writestr(sc + '/' + C.NUME_VERSIUNE, name + '\n')
				z.writestr(sc + '/' + C.NUME_MARCAJ, C.marcaj(C.textReguli(radacina), name, sums))
			progress.update(pas=C.PAS_VERIFICARE, gata=0, inceput=time.time())
			C._scoateDinMemorie(partial)
			C.verifica(partial, radacina=radacina, amprenta=amprenta, progres=progress, oprit=oprit, fel=fel)
			os.replace(partial, target)
			C._fsyncDosar(punct)
		return dict(cale=target, nume=os.path.basename(target), marime=os.path.getsize(target),
			secunde=time.time() - start, sarite=skipped, fel='vuplus', kexec=False, kexec_slot=False)
	except BaseException:
		C._sterge(partial)
		raise
	finally:
		if linked:
			C.dezlegaRadacina(radacina_arhivei)
