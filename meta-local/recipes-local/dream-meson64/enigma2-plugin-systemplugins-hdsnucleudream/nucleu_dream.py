# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# nucleu_dream.py: nucleul imaginii pe Dreambox Two si One (DRK0812A, 08.12.2026).
#
# Driverele tunerului de pe Dreambox Two/One (modulele Dream din /lib/modules/4.9/extra, cu modversions) se incarca numai pe
# nucleul cu care a fost construita imaginea (/boot/Image.gz-4.9). Pe alt nucleu 4.9 cad cu „disagrees about version of
# symbol”: fara /dev/dvb, fara tuner, fara canale. Rescue Mode scrie singur nucleul din /boot cand se instaleaza
# rootfs-<placa>.tar.bz2 (flash-tarball ruleaza kernel-image.postinst, care cheama flash-kernel); alte cai nu il scriu.
# Aici, la fiecare pornire, se compara nucleul care ruleaza cu cel din /boot si se hotaraste:
#   potrivit          nimic;
#   oaspete           imaginea ruleaza dintr-un multiboot (de pe HDD, stick, alta partitie sau un subdosar), cu nucleul imaginii
#                     din memoria interna: NU se scrie niciun nucleu (partitia nucleului e a imaginii principale; scrisa, imaginea
#                     principala ar ramane fara drivere). Daca gazda e montata pe /oldroot si are modulele nucleului care
#                     ruleaza (/oldroot/lib/modules/<versiune>/modules.dep; nucleul din /oldroot/boot, daca exista, = cel care
#                     ruleaza), ele se leaga cu mount --bind, apoi remount numai citire, peste /lib/modules/<versiune> (nimic scris pe disc, nici in gazda): la pornire
#                     de scriptul S02zz-hds-module-gazda, inainte de S03dvb-modules-early si S06modutils.sh; daca n-a apucat,
#                     pluginul le leaga, le incarca dupa /etc/modules-load.d si reporneste interfata o data. Asa a mers manual
#                     in asistenta 214354 (AS698, 08.12: 2 tunere Si2166D, lock bun). Fara modulele gazdei: numai mesaj.
#                     Limita (AS701, 08.12): nucleul gazdei n-are de obicei /dev/dvb/adapter0/dreamaudio0, deci dreamaudiod
#                     cade si sunetul la filmele din fisiere/internet nu merge; canalele merg. Pluginul o spune o data pentru
#                     fiecare nucleu al gazdei; totul merge numai cu nucleul imaginii (instalarea din Rescue Mode);
#   scris_asteapta    partitia nucleului are deja nucleul din /boot (de pilda dupa o actualizare a nucleului urmata numai de
#                     repornirea interfetei): nimic, repornirea receptorului il porneste;
#   gpt / fara_antet  tabela GPT (acolo p6 e un loc de sistem), partitia nucleului nu incepe cu ANDROID! sau nucleul din ea nu e
#                     chiar cel care ruleaza (deci nu e partitia de pe care a pornit): numai mesaj;
#   incercat          s-a mai incercat o data scrierea acestui nucleu si tot nu ruleaza: numai mesaj (fara bucla);
#   de_scris          imaginea ruleaza chiar din memoria interna (radacina = partitia rootfs_part din reguli, inode 2, fara
#                     /oldroot si fara moh_image= in /proc/cmdline), tabela veche (p1 diferit de 114688 blocuri, ca is_gpt din
#                     librecovery), ANDROID! pe partitia nucleului, nicio incercare pentru acest nucleu: se scrie pe partitia
#                     nucleului imaginea Android facuta din /boot (aceeasi ca kernel.bin din arhiva _mmc.zip, verificata octet
#                     cu octet pe PC), se citeste inapoi si se reporneste o data;
#   intern_strain     (DRF1412A, 14.12) imaginea ruleaza chiar din memoria interna, pe nucleul Dream real (partitiile in sysfs
#                     dupa eticheta), dar nucleul care ruleaza nu e cel din /boot: de pilda o instalare in memoria interna care
#                     a scris numai radacina si a lasat nucleul imaginii de dinainte. Atunci modulele tunerului nu se incarca
#                     (disagrees about version), lipseste dreamaudio0 (dreamaudiod cade, sunetul se opreste) si interfata cade
#                     (ca la oaspetele cu modulele amestecate, AS857/AS1102). NU se scrie nimic: numai mesajul ecran_nepotrivit
#                     (instalarea din Rescue Mode scrie si nucleul). Daca partitia nucleului are deja nucleul din /boot:
#                     scris_asteapta, ca mai sus;
#   nu_se_aplica / necunoscut   alt receptor, fara reguli, fara partitia rootfs_part in /sys (PC, QEMU, poarta smoke) sau ceva
#                     necitit: nimic (numai in jurnal).
# Nucleul se compara dupa constructor si data („(HDSatelit@hdsatelit.com) (gcc ...) #1 SMP PREEMPT <data>”), nu dupa versiune:
# /proc/version spune „4.9”, iar bannerul din Image.gz „4.9.269” pentru acelasi nucleu.
# Radacina adevarata se afla din dispozitivul si inode-ul lui „/” (os.stat), nu din /proc/cmdline sau /etc/fstab: un multiboot
# le acopera cu fisiere false (in capturile asistentei 458993, 08.12: / pe /dev/sdb1, memoria interna pe /oldroot, cmdline-ul fals
# cu root=/dev/mmcblk0p7 si moh_image=).
#
# Fisierul nu importa nimic din enigma2; toate citirile primesc `radacina`, ca probele de pe PC (proba_nucleu_dream.py) sa dea un
# receptor fals.

import hashlib
import os
import re
import struct
import zlib

REGULI = 'etc/hdsatelit-model'
NUCLEE = ('boot/Image.gz-4.9', 'boot/Image.gz')
SEMN_INCERCARE = 'var/lib/hdsatelit/nucleu-dream-incercat'
FISIER_STARE = '/tmp/hds-nucleu-dream.stare'
PLACI = {'dreamtwo': 'two', 'dreamone': 'one'}
# argumentele lui mkbootimg din meta-dream (dreamtwo.conf / dreamone.conf, IMAGE_CMD:tar:prepend), cu care e facut kernel.bin
BAZA = 0
DEPLASARE_NUCLEU = 0x1080000
DEPLASARE_RAMDISK = 0x01000000
DEPLASARE_SECOND = 0x1000000
DEPLASARE_TAGS = 0x100
PAGINA = 2048
CMDLINE = ('logo=osd0,loaded,0x7f800000 vout=1080p60hz,enable hdmimode=1080p60hz fb_width=1280 fb_height=720  '
	'console=ttyS0,1000000 root=/dev/%s rootwait rootfstype=ext4 no_console_suspend')
MAGIC = b'ANDROID!'
BLOCURI_P1_GPT = 114688      # librecovery is_gpt: p1 de 114688 blocuri de 1 KiB = tabela GPT (Dreambox One/Two)
INODE_RADACINA_EXT4 = 2      # EXT4_ROOT_INO: radacina unui sistem de fisiere ext4; un chroot intr-un subdosar are alt inode
_PARTITIE = re.compile(r'^mmcblk\d+p\d+$')
_BANNER = re.compile(rb'Linux version (\S+) (\(\S+@\S+\) \(.*?\) #\d+[^\n\x00]*)')
_PROC_VERSION = re.compile(r'^Linux version (\S+) (.*)$')


def _cale(radacina, relativ):
	return os.path.join(radacina, relativ.lstrip('/'))


def _citeste(cale, limita=65536):
	try:
		with open(cale, 'rb') as f:
			return f.read(limita)
	except (IOError, OSError):
		return None


def _text(cale, limita=65536):
	b = _citeste(cale, limita)
	return None if b is None else b.decode('utf-8', 'replace')


def _normal(text):
	return ' '.join(text.split())


def reguli(radacina='/'):
	"""cheile din /etc/hdsatelit-model (cheie=valoare), {} fara fisier"""
	t = _text(_cale(radacina, REGULI))
	r = {}
	if not t:
		return r
	for rand in t.splitlines():
		rand = rand.strip()
		if rand and not rand.startswith('#') and '=' in rand:
			k, v = rand.split('=', 1)
			r[k.strip()] = v.strip()
	return r


def identitateRuleaza(radacina='/'):
	"""partea de dupa versiune din /proc/version (constructorul, compilatorul, #N, data), '' daca nu se citeste"""
	t = _text(_cale(radacina, 'proc/version'), 4096)
	if not t:
		return ''
	m = _PROC_VERSION.match(t.strip())
	return _normal(m.group(2)) if m else ''


def caleNucleu(radacina='/'):
	for n in NUCLEE:
		c = _cale(radacina, n)
		if os.path.isfile(c):
			return c
	return ''


def _identitateGzip(citeste):
	"""bannerul „Linux version” dintr-un nucleu gzip dat pe bucati de citeste(n) (se opreste la banner)"""
	try:
		d = zlib.decompressobj(16 + zlib.MAX_WBITS)
		coada = b''
		while True:
			bucata = citeste(1 << 20)
			if not bucata:
				return ''
			iesire = coada + d.decompress(bucata)
			m = _BANNER.search(iesire)
			if m:
				return _normal(m.group(2).decode('ascii', 'replace'))
			coada = iesire[-1024:]
			if d.eof:
				return ''
	except (IOError, OSError, zlib.error):
		return ''


def identitateImagine(cale):
	"""aceeasi parte din bannerul „Linux version” al nucleului gzip din /boot, citit pe bucati (se opreste la banner)"""
	try:
		with open(cale, 'rb') as f:
			return _identitateGzip(f.read)
	except (IOError, OSError):
		return ''


def identitateDinOcteti(b):
	import io
	return _identitateGzip(io.BytesIO(b).read)


def releaseRuleaza(radacina='/'):
	"""uname -r al nucleului care ruleaza (/proc/sys/kernel/osrelease), '' daca nu se citeste"""
	r = (_text(_cale(radacina, 'proc/sys/kernel/osrelease'), 256) or '').strip()
	return r if re.match(r'^[0-9][A-Za-z0-9._+-]*$', r) else ''


def moduleGazda(radacina, ruleaza):
	"""(cale, nota): modulele gazdei pentru nucleul care ruleaza, cand imaginea e oaspete: /oldroot/lib/modules/<versiune> cu
	modules.dep; daca gazda are nucleul in /oldroot/boot, el trebuie sa fie chiar cel care ruleaza. ('', motiv) altfel."""
	rel = releaseRuleaza(radacina)
	if not rel:
		return '', 'versiunea nucleului nu se citeste'
	gazda = _cale(radacina, 'oldroot/lib/modules/%s' % rel)
	if not os.path.isfile(os.path.join(gazda, 'modules.dep')):
		return '', 'fara /oldroot/lib/modules/%s/modules.dep' % rel
	for n in NUCLEE:
		c = _cale(radacina, 'oldroot/' + n)
		if os.path.isfile(c):
			ident = identitateImagine(c)
			if ident and ident != ruleaza:
				return '', 'nucleul din /oldroot/%s nu e cel care ruleaza' % n
			break
	return gazda, ''


def tintaModule(radacina='/'):
	rel = releaseRuleaza(radacina)
	return _cale(radacina, 'lib/modules/%s' % rel) if rel else ''


def suntLegate(gazda, tinta):
	"""dupa mount --bind, cele doua dosare sunt acelasi (acelasi dispozitiv si inode)"""
	try:
		return os.path.samefile(gazda, tinta)
	except (IOError, OSError):
		return False


def _executa(comanda):
	import subprocess
	try:
		return subprocess.call(comanda)
	except (IOError, OSError):
		return 127


def legaModuleGazda(s, executa=_executa, verifica=suntLegate):
	"""mount --bind <gazda> /lib/modules/<versiune>, apoi remount,bind,ro (un depmod sau un modul instalat in oaspete nu ajunge
	in gazda; daca remontarea cade, legarea se scoate), pentru verdictul oaspete cu modulele gazdei gasite.
	-> (bun, nota)"""
	gazda, tinta = s.get('module_gazda', ''), s.get('module_tinta', '')
	if s.get('verdict') != 'oaspete' or not gazda or not tinta:
		return False, 'nimic de legat'
	if verifica(gazda, tinta):
		return True, 'modulele gazdei erau deja legate'
	if not os.path.isdir(tinta):
		return False, 'lipseste %s' % tinta
	cod = executa(['mount', '--bind', gazda, tinta])
	if cod != 0 or not verifica(gazda, tinta):
		return False, 'mount --bind %s %s: cod %s' % (gazda, tinta, cod)
	# numai citire: altfel un depmod sau un pachet cu modul de nucleu din oaspete ar scrie in memoria interna a gazdei
	cod = executa(['mount', '-o', 'remount,bind,ro', tinta])
	if cod != 0:
		executa(['umount', tinta])
		return False, 'remount,bind,ro %s: cod %s; legarea scoasa (gazda ramane neatinsa)' % (tinta, cod)
	return True, 'legat numai citire %s peste %s' % (gazda, tinta)


def moduleDeIncarcat(radacina='/'):
	"""numele din /etc/modules-load.d/*.conf, in ordinea fisierelor (ca modutils.sh), fara dubluri"""
	d = _cale(radacina, 'etc/modules-load.d')
	nume = []
	try:
		fisiere = sorted(f for f in os.listdir(d) if f.endswith('.conf'))
	except (IOError, OSError):
		return nume
	for f in fisiere:
		for rand in (_text(os.path.join(d, f)) or '').splitlines():
			rand = rand.split('#', 1)[0].strip()
			if rand and re.match(r'^[A-Za-z0-9_-]+$', rand) and rand not in nume:
				nume.append(rand)
	return nume


def incarcaModule(radacina='/', executa=_executa):
	"""modprobe pentru fiecare modul din modules-load.d -> (incarcate, cazute)"""
	bune, rele = 0, []
	for n in moduleDeIncarcat(radacina):
		if executa(['modprobe', '-q', n]) == 0:
			bune += 1
		else:
			rele.append(n)
	return bune, rele


def devRadacina():
	"""(„major:minor”, inode) ale lui „/” pe receptorul adevarat"""
	s = os.stat('/')
	return '%d:%d' % (os.major(s.st_dev), os.minor(s.st_dev)), s.st_ino


def _majorMinorProc(radacina, nume):
	"""„major:minor” al partitiei `nume` din /proc/partitions ('' daca nu e acolo); nucleul Dreambox o numeste aici
	mmcblk0pN chiar cand in /sys/class/block are numele etichetei (dreambox-rootfs)"""
	for rand in (_text(_cale(radacina, 'proc/partitions')) or '').splitlines():
		c = rand.split()
		if len(c) == 4 and c[3] == nume and c[0].isdigit() and c[1].isdigit():
			return '%s:%s' % (c[0], c[1])
	return ''


def _majorMinorDev(cale):
	"""„major:minor” al dispozitivului bloc de la `cale` ('' daca nu e un dispozitiv bloc)"""
	import stat as _st
	try:
		s = os.stat(cale)
	except (IOError, OSError):
		return ''
	if not _st.S_ISBLK(s.st_mode):
		return ''
	return '%d:%d' % (os.major(s.st_rdev), os.minor(s.st_rdev))


def partitie(radacina, nume):
	"""(dosarul din /sys/class/block, „major:minor”) al partitiei `nume` (mmcblk0pN); ('', '') daca nu exista;
	('', „major:minor”) cand partitia exista, dar intrarea ei din sysfs nu s-a gasit.
	Nucleul Dreambox One/Two (AS1102, 14.12) numeste partitiile eMMC in sysfs dupa eticheta (boot, dreambox-rootfs, ...),
	nu mmcblk0pN; atunci intrarea se cauta dupa major:minor (din /proc/partitions sau din /dev/<nume>), nu dupa nume."""
	baza = _cale(radacina, 'sys/class/block')
	d = os.path.join(baza, nume)
	if os.path.isdir(d):
		return d, (_text(os.path.join(d, 'dev'), 64) or '').strip()
	mm = _majorMinorProc(radacina, nume) or _majorMinorDev(_cale(radacina, 'dev/%s' % nume))
	if not mm:
		return '', ''
	try:
		intrari = sorted(os.listdir(baza))
	except (IOError, OSError):
		intrari = []
	for n in intrari:
		d = os.path.join(baza, n)
		if (_text(os.path.join(d, 'dev'), 64) or '').strip() == mm:
			return d, mm
	# partitia exista (nucleul o arata in /proc/partitions sau e nod in /dev), dar nu i-am gasit intrarea in sysfs
	return '', mm


def esteGpt(radacina='/'):
	"""ca is_gpt din librecovery: mmcblk0p1 de 114688 blocuri; None cand /proc/partitions nu se citeste"""
	t = _text(_cale(radacina, 'proc/partitions'))
	if t is None:
		return None
	for rand in t.splitlines():
		c = rand.split()
		if len(c) == 4 and c[3] == 'mmcblk0p1':
			return c[2] == str(BLOCURI_P1_GPT)
	return False


def semneMultiboot(radacina='/'):
	"""semnele unui multiboot care nu depind de dispozitive: /oldroot montat sau moh_image= in /proc/cmdline"""
	semne = []
	if os.path.ismount(_cale(radacina, 'oldroot')):
		semne.append('/oldroot montat')
	cmd = _text(_cale(radacina, 'proc/cmdline'), 4096) or ''
	if 'moh_image=' in cmd:
		semne.append('moh_image= in cmdline')
	return semne


def antetBoot(date):
	"""(marime_nucleu, pagina) din antetul unei imagini Android v0, None daca nu e ANDROID!"""
	if len(date) < 48 or date[:8] != MAGIC:
		return None
	c = struct.unpack('<10I', date[8:48])
	return c[0], c[7]


def nucleulDinPartitie(cale_dispozitiv):
	"""nucleul (octetii lui) din imaginea Android de pe partitie, b'' daca nu se citeste"""
	try:
		with open(cale_dispozitiv, 'rb') as f:
			antet = f.read(PAGINA)
			a = antetBoot(antet)
			if not a or a[1] < 2048 or a[0] <= 0 or a[0] > (64 << 20):
				return b''
			f.seek(a[1])
			return f.read(a[0])
	except (IOError, OSError):
		return b''


def caleNucleuPartitie(radacina, p_nucleu):
	"""nodul din /dev al partitiei nucleului: /dev/mmcblk0pN sau, pe nucleul Dream, /dev/<eticheta> (numele intrarii din
	/sys/class/block gasite dupa major:minor); '' daca niciunul nu exista. Numai pentru citire."""
	disp = _cale(radacina, 'dev/%s' % p_nucleu)
	if os.path.exists(disp):
		return disp
	d = partitie(radacina, p_nucleu)[0]
	if d:
		disp = _cale(radacina, 'dev/%s' % os.path.basename(d))
		if os.path.exists(disp):
			return disp
	return ''


def _sha(b):
	return hashlib.sha256(b).hexdigest()


def faImagineBoot(nucleu, dtb, placa, cmdline):
	"""imaginea Android v0 ca mkbootimg (meta-oe-alliance) cu --base 0 --kernel_offset 0x1080000 --second_offset 0x1000000:
	antet, nucleul si dtb-ul pe pagini de 2048 de octeti; fara ramdisk"""
	if len(placa) > 16 or len(cmdline) > 1536:
		raise ValueError('placa sau cmdline prea lungi')
	sha = hashlib.sha1()
	sha.update(nucleu)
	sha.update(struct.pack('I', len(nucleu)))
	sha.update(struct.pack('I', 0))
	sha.update(dtb)
	sha.update(struct.pack('I', len(dtb)))
	antet = MAGIC + struct.pack('<10I', len(nucleu), BAZA + DEPLASARE_NUCLEU, 0, BAZA + DEPLASARE_RAMDISK, len(dtb),
		BAZA + DEPLASARE_SECOND, BAZA + DEPLASARE_TAGS, PAGINA, 0, 0)
	antet += struct.pack('16s', placa.encode())
	antet += struct.pack('512s', cmdline[:512].encode())
	antet += struct.pack('32s', sha.digest())
	antet += struct.pack('1024s', cmdline[512:].encode())

	def pe_pagini(b):
		return b + b'\0' * ((PAGINA - len(b) % PAGINA) % PAGINA)
	return pe_pagini(antet) + pe_pagini(nucleu) + pe_pagini(dtb)


def stare(radacina='/', dev=None):
	"""-> dict cu „verdict” (vezi capul fisierului) si valorile citite. `dev` = („major:minor”, inode) ale lui „/”
	(probele il dau; pe receptor se citeste cu os.stat)."""
	s = {'verdict': 'nu_se_aplica'}
	r = reguli(radacina)
	masina = r.get('machinebuild') or r.get('machine') or ''
	if r.get('distro') != 'hdsatelit' or masina not in PLACI:
		return s
	placa = PLACI[masina]
	s.update(masina=masina, placa=placa)
	model = (_text(_cale(radacina, 'proc/stb/info/model'), 64) or '').strip()
	if model and model != placa:
		s['nota'] = 'proc/stb/info/model=%s' % model
		return s
	p_nucleu = r.get('kernel_part', '')
	p_radacina = r.get('rootfs_part', '')
	if not _PARTITIE.match(p_nucleu) or not _PARTITIE.match(p_radacina):
		s['verdict'] = 'necunoscut'
		s['nota'] = 'kernel_part/rootfs_part lipsa in reguli'
		return s
	s.update(kernel_part=p_nucleu, rootfs_part=p_radacina)
	sys_radacina, dev_p = partitie(radacina, p_radacina)
	if not sys_radacina and not dev_p:
		s['nota'] = 'fara /sys/class/block/%s: nu e un Dreambox cu eMMC (PC, QEMU)' % p_radacina
		return s
	# DRK1412A: pe nucleul Dream partitia nu are numele mmcblk0pN in sysfs; atunci se repara numai verdictul oaspete (MOH Boot,
	# modulele gazdei). Pornit din memoria interna ramane nu_se_aplica, ca in 0.8.0: scrierea nucleului (de_scris) nu s-a
	# facut niciodata pe un receptor adevarat si nu se deschide fara o proba pe aparat.
	dupa_nume = bool(sys_radacina) and os.path.basename(sys_radacina) == p_radacina
	cale = caleNucleu(radacina)
	ruleaza = identitateRuleaza(radacina)
	imagine = identitateImagine(cale) if cale else ''
	s.update(ruleaza=ruleaza, imagine=imagine, nucleu=cale)
	if not ruleaza or not imagine:
		s['verdict'] = 'necunoscut'
		s['nota'] = 'nucleul care ruleaza sau cel din /boot nu se citeste'
		return s
	if ruleaza == imagine:
		s['verdict'] = 'potrivit'
		return s
	# de aici nucleul nu e al imaginii: intai locul din care ruleaza imaginea
	try:
		dev_rad, inode = dev if dev is not None else devRadacina()
	except (OSError, ValueError, TypeError):
		dev_rad, inode = '', 0
	semne = semneMultiboot(radacina)
	s.update(dev_radacina=dev_rad, inode_radacina=inode, dev_rootfs_part=dev_p, semne_multiboot=semne)
	if not dev_p or dev_rad != dev_p or inode != INODE_RADACINA_EXT4 or semne:
		s['verdict'] = 'oaspete'
		gazda, nota = moduleGazda(radacina, ruleaza)
		tinta = tintaModule(radacina)
		s.update(module_gazda=gazda, module_tinta=tinta, module_nota=nota,
			module_legate=bool(gazda and tinta and suntLegate(gazda, tinta)))
		return s
	if not dupa_nume:
		# DRF1412A: pornit din memoria interna pe nucleul Dream (sysfs dupa eticheta), cu alt nucleu decat cel din /boot. Nu se
		# scrie nimic (ca in 277d27b38e); daca partitia nucleului are deja nucleul din /boot, asteapta repornirea, altfel mesaj.
		s['verdict'] = 'intern_strain'
		s['nota'] = '%s (%s) pornit din memoria interna cu alt nucleu decat /boot; nucleul nu se scrie' % (p_radacina, dev_p)
		nucleu_boot = _citeste(cale, 64 << 20) or b''
		if nucleu_boot and nucleu_boot == nucleulDinPartitie(caleNucleuPartitie(radacina, p_nucleu)):
			s['verdict'] = 'scris_asteapta'
		return s
	gpt = esteGpt(radacina)
	if gpt is None or gpt:
		s['verdict'] = 'gpt'
		return s
	disp = _cale(radacina, 'dev/%s' % p_nucleu)
	if antetBoot(_citeste(disp, 64) or b'') is None:
		s['verdict'] = 'fara_antet'
		return s
	nucleu_boot = _citeste(cale, 64 << 20) or b''
	din_p = nucleulDinPartitie(disp)
	if nucleu_boot and din_p == nucleu_boot:
		s['verdict'] = 'scris_asteapta'
		return s
	# partitia nucleului trebuie sa fie chiar cea de pe care a pornit nucleul care ruleaza; altfel nu e dovedit ce scriem
	ident_p = identitateDinOcteti(din_p) if din_p else ''
	s['nucleu_partitie'] = ident_p
	if ident_p != ruleaza:
		s['verdict'] = 'fara_antet'
		s['nota'] = 'nucleul din %s nu e cel care ruleaza' % p_nucleu
		return s
	incercat = (_text(_cale(radacina, SEMN_INCERCARE), 4096) or '').strip()
	if incercat == imagine:
		s['verdict'] = 'incercat'
		return s
	s['verdict'] = 'de_scris'
	return s


def scrieNucleu(radacina='/', s=None):
	"""Scrie nucleul din /boot pe partitia nucleului, numai pentru verdictul de_scris (stare() se reface aici, ca nimic sa nu se
	fi schimbat intre timp). -> (bun, nota). Semnul incercarii se scrie INAINTE de scriere: o singura incercare pentru nucleu."""
	s = stare(radacina) if s is None else s
	if s.get('verdict') != 'de_scris':
		return False, 'verdict %s: nu scriu' % s.get('verdict')
	nucleu = _citeste(s['nucleu'], 64 << 20) or b''
	dtb = _citeste(_cale(radacina, 'boot/dream%s.dtb' % s['placa']), 1 << 20) or b''
	if not nucleu or not dtb:
		return False, 'nucleul sau dtb-ul din /boot nu se citesc'
	img = faImagineBoot(nucleu, dtb, s['placa'], CMDLINE % s['rootfs_part'])
	sys_nucleu = partitie(radacina, s['kernel_part'])[0]
	blocuri = (_text(os.path.join(sys_nucleu, 'size'), 64) or '').strip() if sys_nucleu else ''
	if not blocuri.isdigit() or int(blocuri) * 512 < len(img):
		return False, 'partitia %s e mai mica decat nucleul (%s blocuri, %d octeti)' % (s['kernel_part'], blocuri, len(img))
	semn = _cale(radacina, SEMN_INCERCARE)
	os.makedirs(os.path.dirname(semn), exist_ok=True)
	with open(semn, 'w') as f:
		f.write(s['imagine'] + '\n')
		f.flush()
		os.fsync(f.fileno())
	disp = _cale(radacina, 'dev/%s' % s['kernel_part'])
	with open(disp, 'r+b') as f:
		f.seek(0)
		f.write(img)
		f.flush()
		os.fsync(f.fileno())
	with open(disp, 'rb') as f:
		# citirea inapoi de pe disc, nu din memoria tampon a nucleului
		if hasattr(os, 'posix_fadvise'):
			try:
				os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
			except OSError:
				pass
		inapoi = f.read(len(img))
	if _sha(inapoi) != _sha(img):
		return False, 'citirea inapoi difera de ce s-a scris pe %s' % s['kernel_part']
	return True, 'scris %d octeti pe %s (sha256 %s)' % (len(img), s['kernel_part'], _sha(img)[:16])


def scrieStare(s, cale=FISIER_STARE):
	"""starea in RAM, pentru asistenta si jurnale (cheie=valoare)"""
	try:
		with open(cale, 'w') as f:
			for k in sorted(s):
				v = s[k]
				if isinstance(v, (list, tuple)):
					v = '; '.join(v)
				f.write('%s=%s\n' % (k, v))
	except (IOError, OSError):
		pass


def pornire(radacina='/', executa=_executa, verifica=suntLegate, dev=None):
	"""Scriptul S02zz-hds-module-gazda: inainte de incarcarea modulelor, ca oaspete, leaga modulele gazdei. Nimic altceva
	(fara mesaje, fara nucleu). -> (bun, nota)"""
	s = stare(radacina, dev=dev)
	if s.get('verdict') != 'oaspete':
		return True, 'verdict %s: nimic de legat' % s.get('verdict')
	if not s.get('module_gazda'):
		return False, 'oaspete fara modulele gazdei: %s' % s.get('module_nota', '')
	return legaModuleGazda(s, executa=executa, verifica=verifica)


if __name__ == '__main__':
	import sys
	if sys.argv[1:2] == ['pornire']:
		bun, nota = pornire()
		print('[HdsNucleuDream] %s' % nota)
		sys.exit(0)
	for k, v in sorted(stare().items()):
		print('%s=%s' % (k, v))
