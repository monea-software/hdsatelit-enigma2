# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Probele PC pentru nucleu_dream.py (DRK0812A, 08.12.2026). Nu intra in pachet (nu e in SRC_URI).

Receptorul fals e un dosar temporar: /proc, /sys, /dev/mmcblk0p6 (fisier obisnuit), /boot si /etc/hdsatelit-model.
Cazul AS694 e luat din capturile asistentei 458993 (08.12): nucleul gazdei (oe-user, 6 iun 2026), / pe /dev/sdb1 (8:17),
cmdline-ul fals cu moh_image=, p1 de 4096 de blocuri (tabela veche), p6 cu ANDROID!. Trebuie sa dea „oaspete” si NICIO scriere.
Proba arhivei (sarita daca lipseste zip-ul): imaginea facuta din /boot al radacinii = kernel.bin din _mmc.zip, octet cu octet.

  py -3.12 -X utf8 proba_nucleu_dream.py [-v]
  HDS_ZIP_DREAMTWO=<cale _mmc.zip>  HDS_ZIP_DREAMONE=<cale _mmc.zip>   (implicit copiile din D:/Programare/copii-receptor-161)
"""
import gzip
import hashlib
import os
import shutil
import sys
import tarfile
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nucleu_dream as N  # noqa: E402

VECHI = 'Linux version 4.9 (oe-user@oe-host) (gcc version 16.1.0 (GCC) ) #1 SMP PREEMPT Sat Jun 6 17:23:36 UTC 2026\n'
AL_NOSTRU_PROC = ('Linux version 4.9 (HDSatelit@hdsatelit.com) (gcc version 16.2.0 (GCC) ) #1 SMP PREEMPT Sun Nov 15 19:32:03 '
	'UTC 2026\n')
BANNER_NOSTRU = (b'Linux version 4.9.269 (HDSatelit@hdsatelit.com) (gcc version 16.2.0 (GCC) ) #1 SMP PREEMPT Sun Nov 15 '
	b'19:32:03 UTC 2026\n')
BANNER_VECHI = b'Linux version 4.9 (oe-user@oe-host) (gcc version 16.1.0 (GCC) ) #1 SMP PREEMPT Sat Jun 6 17:23:36 UTC 2026\n'
CMDLINE_FALS = ('logo=osd0,loaded,0x7f800000 vout=1080p50hz,enable hdmimode=1080p50hz fb_width=1280 fb_height=720 '
	'console=ttyS0,1000000 root=/dev/mmcblk0p7 rootwait rootfstype=ext4 no_console_suspend moh_image=hdsatelit-0.8.0-dreamtwo\n')
CMDLINE_BUN = CMDLINE_FALS.replace(' moh_image=hdsatelit-0.8.0-dreamtwo', '')
PARTITII = ('major minor  #blocks  name\n\n 179        0   15267840 mmcblk0\n 179        1       %d mmcblk0p1\n'
	' 179        6      32768 mmcblk0p6\n 179        7    2097152 mmcblk0p7\n')
REGULI = ('# HD Satelit\nformat=1\ndistro=hdsatelit\nversion=0.8.0\nmodel=Dreambox Two\nmachine=%s\nmachinebuild=%s\n'
	'kernel_part=mmcblk0p6\nkernel_kib=0\nrootfs_part=mmcblk0p7\nconfirmat=nu\nfamilie=meson64\n')


def nucleu_fals(banner):
	# un „nucleu” gzip cu bannerul la mijloc, ca in Image.gz (bannerul nu e la inceput)
	return gzip.compress(os.urandom(3000) + b'\0' * 200000 + banner + b'\0' * 5000, 9)


class Receptor:
	def __init__(self, masina='dreamtwo', proc_version=VECHI, cmdline=CMDLINE_FALS, p1=4096, p6_antet=True,
			banner_boot=BANNER_NOSTRU, model='two', gazda=True, banner_gazda=BANNER_VECHI, banner_p6=BANNER_VECHI):
		self.r = tempfile.mkdtemp(prefix='hds-nucleu-')
		placa = N.PLACI.get(masina, 'two')
		self.scrie('etc/hdsatelit-model', REGULI % (masina, masina))
		self.scrie('proc/version', proc_version)
		self.scrie('proc/cmdline', cmdline)
		self.scrie('proc/partitions', PARTITII % p1)
		if model:
			self.scrie('proc/stb/info/model', model + '\n')
		self.scrie('sys/class/block/mmcblk0p7/dev', '179:7\n')
		self.scrie('sys/class/block/mmcblk0p6/size', '65536\n')
		self.scrie('proc/sys/kernel/osrelease', '4.9\n')
		os.makedirs(os.path.join(self.r, 'lib/modules/4.9/extra/core'), exist_ok=True)
		self.scrie('etc/modules-load.d/00-bcmdhd.conf', 'dhd\n')
		self.scrie('etc/modules-load.d/01-dreambox-dvb-modules-stb-core.conf', 'stb-core\n')
		self.scrie('etc/modules-load.d/10-dreambox-dvb-modules.conf', 'efm-dev\nmeson64\n# comentariu\nstb-core\n')
		if gazda:
			# imaginea gazda montata de multiboot pe /oldroot, cu modulele si nucleul ei (cel care ruleaza)
			self.scrie('oldroot/lib/modules/4.9/modules.dep', 'extra/core/meson64.ko: extra/stb/stb-core.ko\n')
			if banner_gazda:
				self.scrie('oldroot/boot/Image.gz-4.9', nucleu_fals(banner_gazda))
		self.nucleu = nucleu_fals(banner_boot)
		self.dtb = b'\xd0\x0d\xfe\xed' + os.urandom(5000)
		self.scrie('boot/Image.gz-4.9', self.nucleu)
		self.scrie('boot/dream%s.dtb' % placa, self.dtb)
		vechi = nucleu_fals(banner_p6)
		p6 = N.faImagineBoot(vechi, self.dtb, placa, N.CMDLINE % 'mmcblk0p7') if p6_antet else os.urandom(4096)
		self.p6_initial = p6 + b'\xff' * (1 << 20)
		self.scrie('dev/mmcblk0p6', self.p6_initial)

	def scrie(self, rel, continut):
		c = os.path.join(self.r, rel)
		os.makedirs(os.path.dirname(c), exist_ok=True)
		with open(c, 'wb') as f:
			f.write(continut.encode() if isinstance(continut, str) else continut)

	def citeste(self, rel):
		with open(os.path.join(self.r, rel), 'rb') as f:
			return f.read()

	def gata(self):
		shutil.rmtree(self.r, ignore_errors=True)


class ProbeNucleu(unittest.TestCase):
	def setUp(self):
		self.receptoare = []

	def tearDown(self):
		for r in self.receptoare:
			r.gata()

	def rec(self, **k):
		r = Receptor(**k)
		self.receptoare.append(r)
		return r

	def test_as694_oaspete_fara_scriere(self):
		r = self.rec()
		s = N.stare(r.r, dev=('8:17', 2))
		self.assertEqual(s['verdict'], 'oaspete', s)
		self.assertIn('moh_image= in cmdline', s['semne_multiboot'])
		bun, nota = N.scrieNucleu(r.r, s)
		self.assertFalse(bun)
		self.assertEqual(r.citeste('dev/mmcblk0p6'), r.p6_initial)
		self.assertFalse(os.path.exists(os.path.join(r.r, N.SEMN_INCERCARE)))

	def test_oaspete_numai_dupa_dispozitiv(self):
		# cmdline curat (fara moh_image=), dar / pe alt disc: tot oaspete
		r = self.rec(cmdline=CMDLINE_BUN)
		self.assertEqual(N.stare(r.r, dev=('8:17', 2))['verdict'], 'oaspete')

	def test_oaspete_chroot_in_subdosar_pe_p7(self):
		# acelasi disc ca p7, dar „/” nu e radacina sistemului de fisiere (inode 2): un multiboot intr-un subdosar
		r = self.rec(cmdline=CMDLINE_BUN)
		self.assertEqual(N.stare(r.r, dev=('179:7', 1310721))['verdict'], 'oaspete')

	def test_potrivit_proc_4_9_banner_4_9_269(self):
		r = self.rec(proc_version=AL_NOSTRU_PROC, cmdline=CMDLINE_BUN)
		s = N.stare(r.r, dev=('179:7', 2))
		self.assertEqual(s['verdict'], 'potrivit', s)
		self.assertEqual(N.scrieNucleu(r.r, s)[0], False)

	def test_potrivit_si_ca_oaspete_cand_nucleul_e_al_nostru(self):
		# multiboot pe un receptor a carui imagine principala e tot HD Satelit cu acelasi nucleu: nimic de spus
		r = self.rec(proc_version=AL_NOSTRU_PROC)
		self.assertEqual(N.stare(r.r, dev=('8:17', 2))['verdict'], 'potrivit')

	def test_de_scris_apoi_scris_asteapta_apoi_incercat(self):
		r = self.rec(cmdline=CMDLINE_BUN)
		s = N.stare(r.r, dev=('179:7', 2))
		self.assertEqual(s['verdict'], 'de_scris', s)
		bun, nota = N.scrieNucleu(r.r, s)
		self.assertTrue(bun, nota)
		asteptat = N.faImagineBoot(r.nucleu, r.dtb, 'two', N.CMDLINE % 'mmcblk0p7')
		p6 = r.citeste('dev/mmcblk0p6')
		self.assertEqual(p6[:len(asteptat)], asteptat)
		self.assertEqual(p6[len(asteptat):], r.p6_initial[len(asteptat):])
		self.assertEqual(r.citeste(N.SEMN_INCERCARE).decode().strip(), s['imagine'])
		# inainte de repornire: p6 are deja nucleul din /boot
		self.assertEqual(N.stare(r.r, dev=('179:7', 2))['verdict'], 'scris_asteapta')
		# dupa repornire tot nucleul vechi (ceva l-a scris la loc): o singura incercare, apoi numai mesaj
		r.scrie('dev/mmcblk0p6', r.p6_initial)
		s2 = N.stare(r.r, dev=('179:7', 2))
		self.assertEqual(s2['verdict'], 'incercat')
		self.assertFalse(N.scrieNucleu(r.r, s2)[0])

	def test_nucleu_nou_in_boot_primeste_incercarea_lui(self):
		r = self.rec(cmdline=CMDLINE_BUN)
		r.scrie(N.SEMN_INCERCARE, '(HDSatelit@hdsatelit.com) (gcc version 16.2.0 (GCC) ) #1 SMP PREEMPT Sun Oct 1 00:00:00 UTC 2026\n')
		self.assertEqual(N.stare(r.r, dev=('179:7', 2))['verdict'], 'de_scris')

	def test_gpt_fara_scriere(self):
		r = self.rec(cmdline=CMDLINE_BUN, p1=N.BLOCURI_P1_GPT)
		s = N.stare(r.r, dev=('179:7', 2))
		self.assertEqual(s['verdict'], 'gpt')
		self.assertFalse(N.scrieNucleu(r.r, s)[0])
		self.assertEqual(r.citeste('dev/mmcblk0p6'), r.p6_initial)

	def test_fara_antet_android(self):
		r = self.rec(cmdline=CMDLINE_BUN, p6_antet=False)
		self.assertEqual(N.stare(r.r, dev=('179:7', 2))['verdict'], 'fara_antet')

	def test_partitie_prea_mica(self):
		r = self.rec(cmdline=CMDLINE_BUN)
		r.scrie('sys/class/block/mmcblk0p6/size', '2\n')
		bun, nota = N.scrieNucleu(r.r, N.stare(r.r, dev=('179:7', 2)))
		self.assertFalse(bun)
		self.assertEqual(r.citeste('dev/mmcblk0p6'), r.p6_initial)

	def test_alt_receptor_sau_alt_model(self):
		self.assertEqual(N.stare(self.rec(masina='dm900').r, dev=('179:7', 2))['verdict'], 'nu_se_aplica')
		self.assertEqual(N.stare(self.rec(model='one').r, dev=('179:7', 2))['verdict'], 'nu_se_aplica')

	def test_dreamone(self):
		r = self.rec(masina='dreamone', model='one', cmdline=CMDLINE_BUN)
		s = N.stare(r.r, dev=('179:7', 2))
		self.assertEqual(s['verdict'], 'de_scris')
		self.assertEqual(s['placa'], 'one')

	def test_nucleu_necitit(self):
		r = self.rec(cmdline=CMDLINE_BUN)
		r.scrie('boot/Image.gz-4.9', b'nu e gzip')
		self.assertEqual(N.stare(r.r, dev=('179:7', 2))['verdict'], 'necunoscut')

	def test_smoke_fara_emmc_nu_se_aplica(self):
		# PC/QEMU (poarta smoke): /proc/version al PC-ului, fara /sys/class/block/mmcblk0p7: nimic, fara mesaj
		r = self.rec(cmdline=CMDLINE_BUN, model='')
		shutil.rmtree(os.path.join(r.r, 'sys/class/block/mmcblk0p7'))
		# DRK1412A: si /proc/partitions ca in QEMU (fara mmcblk0p7); cu mmcblk0p7 acolo ar fi sysfs-ul Dream dupa eticheta
		r.scrie('proc/partitions', 'major minor  #blocks  name\n\n 254        0    1048576 vda\n')
		self.assertEqual(N.stare(r.r, dev=('0:31', 256))['verdict'], 'nu_se_aplica')

	def test_p6_cu_alt_nucleu_decat_cel_care_ruleaza(self):
		# ANDROID! pe p6, dar nucleul de acolo nu e cel care ruleaza: p6 nu e dovedit partitia de pornire, nu scriu
		r = self.rec(cmdline=CMDLINE_BUN, banner_p6=BANNER_NOSTRU.replace(b'Sun Nov 15', b'Mon Oct 12'))
		s = N.stare(r.r, dev=('179:7', 2))
		self.assertEqual(s['verdict'], 'fara_antet', s)
		self.assertFalse(N.scrieNucleu(r.r, s)[0])

	def test_as694_as698_oaspete_leaga_modulele_gazdei(self):
		r = self.rec()
		s = N.stare(r.r, dev=('8:17', 2))
		self.assertEqual(s['verdict'], 'oaspete')
		self.assertEqual(s['module_gazda'], os.path.join(r.r, 'oldroot/lib/modules/4.9'))
		self.assertFalse(s['module_legate'])
		comenzi, legat = [], []
		def executa(c):
			comenzi.append(c)
			if c[:2] == ['mount', '--bind']:
				legat.append(1)
			return 0
		verifica = lambda a, b: bool(legat)
		bun, nota = N.pornire(r.r, executa=executa, verifica=verifica, dev=('8:17', 2))
		self.assertTrue(bun, nota)
		tinta = os.path.join(r.r, 'lib/modules/4.9')
		self.assertEqual(comenzi, [['mount', '--bind', os.path.join(r.r, 'oldroot/lib/modules/4.9'), tinta],
			['mount', '-o', 'remount,bind,ro', tinta]])
		# remontarea numai citire cade: legarea se scoate, ca nimic din oaspete sa nu scrie in gazda
		comenzi.clear()
		legat.clear()
		def executa_ro_cazut(c):
			comenzi.append(c)
			if c[:2] == ['mount', '--bind']:
				legat.append(1)
			return 1 if c[:3] == ['mount', '-o', 'remount,bind,ro'] else 0
		bun2, nota2 = N.legaModuleGazda(dict(s, module_legate=False), executa=executa_ro_cazut, verifica=verifica)
		self.assertFalse(bun2, nota2)
		self.assertEqual(comenzi[-1], ['umount', tinta])
		# niciun nucleu scris, nimic schimbat pe disc
		self.assertEqual(r.citeste('dev/mmcblk0p6'), r.p6_initial)
		self.assertFalse(os.path.exists(os.path.join(r.r, N.SEMN_INCERCARE)))
		# deja legate: nicio comanda noua
		comenzi.clear()
		s2 = dict(s, module_legate=True)
		self.assertTrue(N.legaModuleGazda(s2, executa=executa, verifica=lambda a, b: True)[0])
		self.assertEqual(comenzi, [])

	def test_oaspete_gazda_cu_alt_nucleu_nu_leaga(self):
		r = self.rec(banner_gazda=BANNER_NOSTRU.replace(b'Sun Nov 15', b'Mon Oct 12'))
		s = N.stare(r.r, dev=('8:17', 2))
		self.assertEqual(s['verdict'], 'oaspete')
		self.assertEqual(s['module_gazda'], '')
		comenzi = []
		bun, nota = N.pornire(r.r, executa=lambda c: comenzi.append(c) or 0, verifica=lambda a, b: False, dev=('8:17', 2))
		self.assertFalse(bun)
		self.assertEqual(comenzi, [])

	def test_oaspete_gazda_fara_nucleu_in_boot_leaga_dupa_modules_dep(self):
		r = self.rec(banner_gazda=None)
		self.assertTrue(N.stare(r.r, dev=('8:17', 2))['module_gazda'])

	def test_oaspete_fara_oldroot(self):
		r = self.rec(gazda=False, cmdline=CMDLINE_BUN)
		s = N.stare(r.r, dev=('8:17', 2))
		self.assertEqual(s['verdict'], 'oaspete')
		self.assertEqual(s['module_gazda'], '')
		self.assertIn('modules.dep', s['module_nota'])

	def test_pornire_din_memoria_interna_nu_leaga_nimic(self):
		r = self.rec(cmdline=CMDLINE_BUN)
		comenzi = []
		bun, nota = N.pornire(r.r, executa=lambda c: comenzi.append(c) or 0, verifica=lambda a, b: False, dev=('179:7', 2))
		self.assertTrue(bun)
		self.assertEqual(comenzi, [])

	def test_incarca_module_in_ordinea_modutils(self):
		r = self.rec()
		self.assertEqual(N.moduleDeIncarcat(r.r), ['dhd', 'stb-core', 'efm-dev', 'meson64'])
		comenzi = []
		bune, rele = N.incarcaModule(r.r, executa=lambda c: comenzi.append(c) or (1 if c[-1] == 'dhd' else 0))
		self.assertEqual((bune, rele), (3, ['dhd']))
		self.assertEqual(comenzi[0], ['modprobe', '-q', 'dhd'])


class ProbePlugin(unittest.TestCase):
	"""plugin.py cu enigma2 fals (Notifications, MessageBox, config, reactor, quitMainloop) si fire rulate pe loc:
	ce mesaj iese si ce face pentru fiecare verdict."""

	def setUp(self):
		import importlib.util
		import types
		aici = os.path.dirname(os.path.abspath(__file__))
		self.mesaje, self.callbackuri, self.iesiri = [], [], []
		falsuri = {
			'Screens': types.ModuleType('Screens'), 'Screens.MessageBox': types.ModuleType('Screens.MessageBox'),
			'Tools': types.ModuleType('Tools'), 'Tools.Notifications': types.ModuleType('Tools.Notifications'),
			'Components': types.ModuleType('Components'), 'Components.config': types.ModuleType('Components.config'),
			'twisted': types.ModuleType('twisted'), 'twisted.internet': types.ModuleType('twisted.internet'),
			'enigma': types.ModuleType('enigma'),
		}
		mb = type('MessageBox', (), {'TYPE_INFO': 1})
		falsuri['Screens.MessageBox'].MessageBox = mb
		falsuri['Tools.Notifications'].AddNotification = lambda ecran, text, **k: self.mesaje.append(text)
		def cu_callback(fn, ecran, text, **k):
			self.mesaje.append(text)
			self.callbackuri.append(fn)
		falsuri['Tools.Notifications'].AddNotificationWithCallback = cu_callback
		falsuri['Tools'].Notifications = falsuri['Tools.Notifications']
		limba = types.SimpleNamespace(value='ro_RO')
		falsuri['Components.config'].config = types.SimpleNamespace(osd=types.SimpleNamespace(language=limba))
		falsuri['twisted.internet'].reactor = types.SimpleNamespace(callFromThread=lambda f, *a: f(*a))
		falsuri['enigma'].quitMainloop = lambda cod: self.iesiri.append(cod)
		self.vechi = {k: sys.modules.get(k) for k in falsuri}
		sys.modules.update(falsuri)
		spec = importlib.util.spec_from_file_location('hdsnd_proba', os.path.join(aici, '__init__.py'),
			submodule_search_locations=[aici])
		pachet = importlib.util.module_from_spec(spec)
		sys.modules['hdsnd_proba'] = pachet
		spec.loader.exec_module(pachet)
		import importlib as il
		self.P = il.import_module('hdsnd_proba.plugin')
		self.N = il.import_module('hdsnd_proba.nucleu_dream')
		self.T = il.import_module('hdsnd_proba.texte').TEXTE
		self.P.threading = types.SimpleNamespace(Thread=lambda target, name=None: types.SimpleNamespace(start=target))
		self.d = tempfile.mkdtemp(prefix='hds-plugin-')
		self.P.SEMN_SUNET = os.path.join(self.d, 'var/lib/hdsatelit/sunet')
		self.P.SEMN_REPORNIT = os.path.join(self.d, 'repornit')
		self.P.DREAMAUDIO = os.path.join(self.d, 'nu-exista-dreamaudio0')
		self.N.scrieStare = lambda s, cale=None: None
		self.tuner = [True]
		self.P._areTuner = lambda: self.tuner[0]

	def tearDown(self):
		for k, v in self.vechi.items():
			if v is None:
				sys.modules.pop(k, None)
			else:
				sys.modules[k] = v
		for k in [k for k in sys.modules if k.startswith('hdsnd_proba')]:
			sys.modules.pop(k, None)
		shutil.rmtree(self.d, ignore_errors=True)

	def text(self, cheie):
		return self.T[cheie]['ro'] % {'placa': 'two'}

	def test_potrivit_tace(self):
		self.P._dupaStare({'verdict': 'potrivit', 'placa': 'two'})
		self.assertEqual((self.mesaje, self.iesiri), ([], []))

	def test_oaspete_legat_cu_tuner_spune_o_data_de_sunet(self):
		s = {'verdict': 'oaspete', 'placa': 'two', 'module_gazda': '/oldroot/lib/modules/4.9', 'module_legate': True,
			'ruleaza': '(oe-user@oe-host) x'}
		self.P._dupaStare(s)
		self.assertEqual(self.mesaje, [self.text('ecran_oaspete_sunet')])
		self.P._dupaStare(s)
		self.assertEqual(len(self.mesaje), 1)
		self.assertEqual(self.iesiri, [])

	def test_oaspete_fara_module_gazda(self):
		self.P._dupaStare({'verdict': 'oaspete', 'placa': 'two', 'module_gazda': '', 'module_nota': 'fara'})
		self.assertEqual(self.mesaje, [self.text('ecran_oaspete')])

	def test_oaspete_nelegat_leaga_incarca_reporneste_interfata(self):
		apeluri = []
		self.N.legaModuleGazda = lambda s: (apeluri.append('lega') or True, 'legat')
		self.N.incarcaModule = lambda r: (apeluri.append('modprobe') or 5, [])
		s = {'verdict': 'oaspete', 'placa': 'two', 'module_gazda': '/oldroot/lib/modules/4.9', 'module_legate': False,
			'ruleaza': 'r'}
		self.P._dupaStare(s)
		self.assertEqual(apeluri, ['lega', 'modprobe'])
		self.assertEqual(self.mesaje, [self.text('ecran_oaspete_repornesc')])
		self.callbackuri[0](True)
		self.assertEqual(self.iesiri, [3])
		# dupa repornire: mesajul despre sunet nu se mai repeta pentru acest nucleu
		self.P._spuneSunetul(s, 'two')
		self.assertEqual(len(self.mesaje), 1)

	def test_oaspete_nelegat_fara_tuner_dupa_module(self):
		self.tuner[0] = False
		self.N.legaModuleGazda = lambda s: (True, 'legat')
		self.N.incarcaModule = lambda r: (0, ['meson64'])
		self.P._dupaStare({'verdict': 'oaspete', 'placa': 'two', 'module_gazda': 'g', 'module_legate': False})
		self.assertEqual(self.mesaje, [self.text('ecran_oaspete')])
		self.assertEqual(self.iesiri, [])

	def test_de_scris_mesaj_apoi_scrie_si_reporneste(self):
		self.N.scrieNucleu = lambda r: (True, 'scris')
		self.P._dupaStare({'verdict': 'de_scris', 'placa': 'two'})
		self.assertEqual(self.mesaje, [self.text('ecran_scriu')])
		self.assertEqual(self.iesiri, [])
		self.callbackuri[0](True)
		self.assertEqual(self.iesiri, [2])

	def test_de_scris_cazut_spune_eroarea(self):
		self.N.scrieNucleu = lambda r: (False, 'citirea inapoi difera')
		self.P._dupaStare({'verdict': 'de_scris', 'placa': 'two'})
		self.callbackuri[0](True)
		self.assertEqual(self.mesaje[-1], self.text('ecran_eroare'))
		self.assertEqual(self.iesiri, [])

	def test_gpt_incercat(self):
		self.P._dupaStare({'verdict': 'gpt', 'placa': 'one'})
		self.P._dupaStare({'verdict': 'incercat', 'placa': 'one'})
		self.assertEqual(self.mesaje, [self.T['ecran_nepotrivit']['ro'] % {'placa': 'one'},
			self.T['ecran_incercat']['ro'] % {'placa': 'one'}])

	def test_drf1412a_intern_strain_fara_tuner_spune_ecran_nepotrivit_fara_scriere(self):
		self.N.scrieNucleu = lambda *a, **k: self.fail('nu se scrie nucleul')
		self.tuner[0] = False
		self.P._dupaStare({'verdict': 'intern_strain', 'placa': 'two'})
		self.assertEqual(self.mesaje, [self.text('ecran_nepotrivit')])
		self.assertEqual((self.callbackuri, self.iesiri), ([], []))

	def test_drf1412a_intern_strain_cu_tuner_fara_dreamaudio0_spune(self):
		# DREAMAUDIO din setUp nu exista: nucleul strain fara partea de sunet
		self.P._dupaStare({'verdict': 'intern_strain', 'placa': 'two'})
		self.assertEqual(self.mesaje, [self.text('ecran_nepotrivit')])

	def test_drf1412a_intern_strain_cu_tuner_si_dreamaudio0_tace(self):
		# alt build al nucleului cu aceleasi simboluri (ca 0.8.0 fata de 0.8.1): totul merge, numai jurnal
		with open(self.P.DREAMAUDIO, 'w') as f:
			f.write('')
		self.P._dupaStare({'verdict': 'intern_strain', 'placa': 'two'})
		self.assertEqual((self.mesaje, self.callbackuri, self.iesiri), ([], [], []))


def sysfs_dupa_eticheta(r):
	# ca la Dreambox Two al lui juandon (AS1102, 14.12, asistenta 49c53895, capturile 21/22): in /sys/class/block partitiile
	# eMMC au numele etichetei (boot, dreambox-rootfs, ...), fara mmcblk0pN; /proc/partitions le spune tot mmcblk0pN
	for p in ('mmcblk0p6', 'mmcblk0p7'):
		shutil.rmtree(os.path.join(r.r, 'sys/class/block', p), ignore_errors=True)
	r.scrie('sys/class/block/mmcblk0/dev', '179:0\n')
	r.scrie('sys/class/block/bootloader/dev', '179:1\n')
	# p6 are 32768 KiB in /proc/partitions; eticheta lui nu e dovedita din capturi, „boot” e presupusa
	r.scrie('sys/class/block/boot/dev', '179:6\n')
	r.scrie('sys/class/block/boot/size', '65536\n')
	r.scrie('sys/class/block/dreambox-rootfs/dev', '179:7\n')
	r.scrie('sys/class/block/sdb1/dev', '8:17\n')


class ProbeSysfsDupaEticheta(unittest.TestCase):
	"""DRK1412A: Dreambox One/Two sub MOH Boot fara tunere, pentru ca stare() cauta /sys/class/block/mmcblk0p7"""

	def setUp(self):
		self.receptoare = []
		self.mm_dev = N._majorMinorDev

	def tearDown(self):
		N._majorMinorDev = self.mm_dev
		for r in self.receptoare:
			r.gata()

	def rec(self, **k):
		r = Receptor(**k)
		self.receptoare.append(r)
		sysfs_dupa_eticheta(r)
		return r

	def test_as1102_moh_oaspete_cu_modulele_gazdei(self):
		# captura 25: / pe 8:1, inode 793322, moh_image= in cmdline; inainte iesea nu_se_aplica si tunerele lipseau
		r = self.rec()
		s = N.stare(r.r, dev=('8:1', 793322))
		self.assertEqual(s['verdict'], 'oaspete', s)
		self.assertEqual(s['dev_rootfs_part'], '179:7')
		self.assertEqual(s['module_gazda'], os.path.join(r.r, 'oldroot/lib/modules/4.9'))
		comenzi = []
		bun, nota = N.pornire(r.r, executa=lambda c: comenzi.append(c) or 0,
			verifica=lambda g, t: any(c[:2] == ['mount', '--bind'] for c in comenzi), dev=('8:1', 793322))
		self.assertTrue(bun, nota)
		self.assertEqual(comenzi[0][:2], ['mount', '--bind'])
		self.assertEqual(r.citeste('dev/mmcblk0p6'), r.p6_initial)

	def test_partitia_gasita_dupa_major_minor(self):
		r = self.rec()
		d, mm = N.partitie(r.r, 'mmcblk0p7')
		self.assertEqual((os.path.basename(d), mm), ('dreambox-rootfs', '179:7'))
		self.assertEqual(os.path.basename(N.partitie(r.r, 'mmcblk0p6')[0]), 'boot')
		self.assertEqual(N.partitie(r.r, 'mmcblk0p9'), ('', ''))

	def test_numai_din_dev_cand_proc_partitions_lipseste(self):
		r = self.rec()
		os.remove(os.path.join(r.r, 'proc/partitions'))
		r.scrie('dev/mmcblk0p7', b'')
		N._majorMinorDev = lambda c: '179:7' if c.replace('\\', '/').endswith('dev/mmcblk0p7') else ''
		self.assertEqual(os.path.basename(N.partitie(r.r, 'mmcblk0p7')[0]), 'dreambox-rootfs')
		self.assertEqual(N.stare(r.r, dev=('8:1', 793322))['verdict'], 'oaspete')

	def test_pornit_din_memoria_interna_nu_scrie_nucleul(self):
		# din memoria interna, pe sysfs-ul dupa eticheta, cu nucleul imaginii de dinainte: numai mesaj (DRF1412A), nimic scris
		r = self.rec(cmdline=CMDLINE_BUN)
		s = N.stare(r.r, dev=('179:7', 2))
		self.assertEqual(s['verdict'], 'intern_strain', s)
		self.assertEqual(s['dev_rootfs_part'], '179:7')
		self.assertFalse(N.scrieNucleu(r.r, s)[0])
		self.assertEqual(r.citeste('dev/mmcblk0p6'), r.p6_initial)
		self.assertFalse(os.path.exists(os.path.join(r.r, N.SEMN_INCERCARE)))
		self.assertTrue(N.pornire(r.r, executa=lambda c: self.fail(c), dev=('179:7', 2))[0])

	def test_pc_fara_emmc_tot_nu_se_aplica(self):
		# PC/QEMU: nici mmcblk0p7 in /proc/partitions, nici /dev/mmcblk0p7, nici intrarea in sysfs
		r = self.rec(cmdline=CMDLINE_BUN, model='')
		r.scrie('proc/partitions', 'major minor  #blocks  name\n\n   8        0   2097152 sda\n')
		self.assertEqual(N.stare(r.r, dev=('8:0', 2))['verdict'], 'nu_se_aplica')

	def test_major_minor_fara_intrare_in_sysfs(self):
		# partitia e in /proc/partitions, dar intrarea ei din sysfs nu se gaseste: MOH tot oaspete, interna nimic
		r = self.rec()
		shutil.rmtree(os.path.join(r.r, 'sys/class/block/dreambox-rootfs'))
		self.assertEqual(N.partitie(r.r, 'mmcblk0p7'), ('', '179:7'))
		self.assertEqual(N.stare(r.r, dev=('8:1', 793322))['verdict'], 'oaspete')
		r.scrie('proc/cmdline', CMDLINE_BUN)
		self.assertEqual(N.stare(r.r, dev=('179:7', 2))['verdict'], 'intern_strain')
		self.assertEqual(r.citeste('dev/mmcblk0p6'), r.p6_initial)

	def test_drf1412a_intern_cu_nucleul_nostru_pe_p6_asteapta_repornirea(self):
		# nucleul din /boot e deja pe partitia nucleului (de pilda dupa o actualizare urmata numai de repornirea interfetei)
		r = self.rec(cmdline=CMDLINE_BUN)
		r.scrie('dev/mmcblk0p6', N.faImagineBoot(r.nucleu, r.dtb, 'two', N.CMDLINE % 'mmcblk0p7') + b'\xff' * 4096)
		self.assertEqual(N.stare(r.r, dev=('179:7', 2))['verdict'], 'scris_asteapta')

	def test_drf1412a_nodul_nucleului_dupa_eticheta(self):
		# fara /dev/mmcblk0p6, numai /dev/<eticheta> (nucleul Dream): tot se citeste; nodul lipsa -> intern_strain
		r = self.rec(cmdline=CMDLINE_BUN)
		os.remove(os.path.join(r.r, 'dev/mmcblk0p6'))
		self.assertEqual(N.caleNucleuPartitie(r.r, 'mmcblk0p6'), '')
		self.assertEqual(N.stare(r.r, dev=('179:7', 2))['verdict'], 'intern_strain')
		r.scrie('dev/boot', N.faImagineBoot(r.nucleu, r.dtb, 'two', N.CMDLINE % 'mmcblk0p7'))
		self.assertEqual(N.caleNucleuPartitie(r.r, 'mmcblk0p6'), os.path.join(r.r, 'dev/boot'))
		self.assertEqual(N.stare(r.r, dev=('179:7', 2))['verdict'], 'scris_asteapta')

	def test_drf1412a_intern_cu_nucleul_nostru_potrivit(self):
		# b4422448 (14.12): in memoria interna cu nucleul imaginii, tunere si sunet bune -> potrivit, nimic
		r = self.rec(cmdline=CMDLINE_BUN, proc_version=AL_NOSTRU_PROC)
		self.assertEqual(N.stare(r.r, dev=('179:7', 2))['verdict'], 'potrivit')

	def test_mmcblk0pN_neschimbat(self):
		r = Receptor(cmdline=CMDLINE_BUN)
		self.receptoare.append(r)
		d, mm = N.partitie(r.r, 'mmcblk0p7')
		self.assertEqual((os.path.basename(d), mm), ('mmcblk0p7', '179:7'))
		self.assertEqual(N.stare(r.r, dev=('179:7', 2))['verdict'], 'de_scris')


class ProbeTexte(unittest.TestCase):
	def test_mesajele_au_toate_limbile_si_se_formateaza(self):
		import py_compile
		import texte
		aici = os.path.dirname(os.path.abspath(__file__))
		for f in ('plugin.py', 'nucleu_dream.py', 'texte.py', '__init__.py'):
			py_compile.compile(os.path.join(aici, f), doraise=True)
		chei = ('ecran_oaspete', 'ecran_oaspete_repornesc', 'ecran_oaspete_sunet', 'ecran_nepotrivit', 'ecran_incercat',
			'ecran_scriu', 'ecran_eroare')
		self.assertEqual(sorted(texte.TEXTE), sorted(chei))
		for k in chei:
			for limba in ('ro', 'en', 'cs', 'it'):
				t = texte.TEXTE[k][limba] % {'placa': 'two'}
				self.assertNotIn('%(', t)
				self.assertNotIn('—', t)
				if k != 'ecran_scriu':
					self.assertIn('rootfs-two.tar.bz2', t, (k, limba))


ARHIVE = {
	'dreamtwo': (os.environ.get('HDS_ZIP_DREAMTWO') or
		'D:/Programare/copii-receptor-161/imagine-080-dreamtwo-0712/hdsatelit-0.8.0-dreamtwo-20261207_mmc.zip', 'two',
		'a51586e9da10ba503861246ce82ab3ccfa25789fc28b7b4d46d4eae764274494'),
	'dreamone': (os.environ.get('HDS_ZIP_DREAMONE') or
		'D:/Programare/copii-receptor-161/imagine-080-dreamone-0712/hdsatelit-0.8.0-dreamone-20261207_mmc.zip', 'one',
		'df880f753856c233a0fdf08aca985d18c75abe659b97dcb57c194150e2527663'),
}


class ProbeArhiva(unittest.TestCase):
	def verifica(self, masina):
		cale, placa, sha_kb = ARHIVE[masina]
		if not os.path.isfile(cale):
			self.skipTest('lipseste %s' % cale)
		z = zipfile.ZipFile(cale)
		kb = z.read('%s/kernel.bin' % masina)
		self.assertEqual(hashlib.sha256(kb).hexdigest(), sha_kb)
		date = {}
		with z.open('%s/rootfs-%s.tar.bz2' % (masina, placa)) as t:
			tar = tarfile.open(fileobj=t, mode='r|bz2')
			for m in tar:
				n = m.name.lstrip('./')
				if m.isfile() and n in ('boot/Image.gz-4.9', 'boot/%s.dtb' % masina):
					date[n] = tar.extractfile(m).read()
					if len(date) == 2:
						break
		nucleu, dtb = date['boot/Image.gz-4.9'], date['boot/%s.dtb' % masina]
		img = N.faImagineBoot(nucleu, dtb, placa, N.CMDLINE % 'mmcblk0p7')
		self.assertEqual(hashlib.sha256(img).hexdigest(), sha_kb, 'imaginea facuta din /boot difera de kernel.bin')
		d = tempfile.mkdtemp(prefix='hds-nucleu-arh-')
		try:
			c = os.path.join(d, 'Image.gz-4.9')
			with open(c, 'wb') as f:
				f.write(nucleu)
			ident = N.identitateImagine(c)
		finally:
			shutil.rmtree(d, ignore_errors=True)
		self.assertEqual(ident, '(HDSatelit@hdsatelit.com) (gcc version 16.2.0 (GCC) ) #1 SMP PREEMPT Sun Nov 15 19:32:03 UTC 2026')
		self.assertEqual(N._normal(N._PROC_VERSION.match(AL_NOSTRU_PROC.strip()).group(2)), ident)
		self.assertNotEqual(N._normal(N._PROC_VERSION.match(VECHI.strip()).group(2)), ident)
		a = N.antetBoot(kb)
		self.assertEqual(kb[a[1]:a[1] + a[0]], nucleu)

	def test_dreamtwo(self):
		self.verifica('dreamtwo')

	def test_dreamone(self):
		self.verifica('dreamone')


if __name__ == '__main__':
	unittest.main()
