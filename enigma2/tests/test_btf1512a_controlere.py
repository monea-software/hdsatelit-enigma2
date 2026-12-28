# -*- coding: utf-8 -*-
# BTF1512A (15.12.2026): probele de PC ale controlerelor de jocuri (Components/HdsControlere.py), cu evenimente simulate
# in forma pe care o dau driverele nucleului: hid-sony 4.4 (ca pe Viper .122), hid-generic (PS5 pe nucleele 3.x/4.x),
# hid-playstation (nucleele >= 5.12), xpad (Xbox pe cablu), Xbox pe Bluetooth prin hid-generic, un joystick generic.
# Rulare: python3 tests/test_btf1512a_controlere.py (din radacina depozitului imaginii)
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib", "python"))
from Components import HdsControlere as H  # noqa: E402

KEY = {"ok": 352, "iesire": 174, "meniu": 139, "info": 358, "epg": 365, "sus": 103, "jos": 108, "stanga": 105,
	"dreapta": 106, "canal_plus": 402, "canal_minus": 403, "volum_plus": 115, "volum_minus": 114, "rosu": 398,
	"verde": 399, "galben": 400, "albastru": 401, "text": 388, "tv": 377, "mut": 113, "audio": 392,
	"redare_pauza": 164, "stop": 128, "acasa": 172, "subtitrari": 370}

# capabilitatile, ca le da nucleul
DS4_HIDSONY44 = (set(range(0x130, 0x13e)), {0: (0, 255), 1: (0, 255), 2: (0, 255), 3: (0, 255), 4: (0, 255), 5: (0, 255),
	0x10: (-1, 1), 0x11: (-1, 1)})
PS5_GENERIC = (set(range(0x130, 0x13f)), DS4_HIDSONY44[1])
PS5_PLAYSTATION = ({0x130, 0x131, 0x133, 0x134, 0x136, 0x137, 0x138, 0x139, 0x13a, 0x13b, 0x13c, 0x13d, 0x13e},
	{0: (0, 255), 1: (0, 255), 2: (0, 255), 3: (0, 255), 4: (0, 255), 5: (0, 255), 0x10: (-1, 1), 0x11: (-1, 1)})
XPAD = ({0x130, 0x131, 0x133, 0x134, 0x136, 0x137, 0x13a, 0x13b, 0x13c, 0x13d, 0x13e},
	{0: (-32768, 32767), 1: (-32768, 32767), 3: (-32768, 32767), 4: (-32768, 32767), 2: (0, 1023), 5: (0, 1023),
	0x10: (-1, 1), 0x11: (-1, 1)})
XBOX_BT = (set(range(0x130, 0x13f)), {0: (0, 65535), 1: (0, 65535), 2: (0, 65535), 5: (0, 65535), 9: (0, 1023), 10: (0, 1023),
	0x10: (-1, 1), 0x11: (-1, 1)})
JOYSTICK = (set(range(0x120, 0x12c)), {0: (0, 255), 1: (0, 255)})


class Ceas(object):
	def __init__(self):
		self.t = 100.0

	def __call__(self):
		return self.t


def apasa(cod):
	return [(1, cod, 1), (0, 0, 0)]


def elibereaza(cod):
	return [(1, cod, 0), (0, 0, 0)]


def ax(cod, v):
	return [(3, cod, v), (0, 0, 0)]


class Probe(unittest.TestCase):
	def setUp(self):
		self.dosar = tempfile.mkdtemp()
		self.cale = os.path.join(self.dosar, "hds-controlere.json")
		self.trimise = []
		self.ceas = Ceas()
		self.m = H.Manager(lambda cod, fel: self.trimise.append((cod, fel)), H.Profiluri(self.cale), ceas=self.ceas)

	def adauga(self, cheie, nume, vendor, product, bus, caps, driver=""):
		c = H.Controler(nume, vendor, product, bus, caps[0], caps[1], driver)
		self.m.adauga(cheie, c)
		return c

	def tasta(self, cheie, evenimente):
		self.trimise = []
		self.m.evenimente(cheie, evenimente)
		return list(self.trimise)

	def test_ds4_pe_hid_sony_44_cablu(self):
		c = self.adauga("ds4", "Sony Computer Entertainment Wireless Controller", 0x054c, 0x05c4, H.BUS_USB, DS4_HIDSONY44)
		self.assertEqual((c.familie, c.asezare), ("playstation", "sony_vechi"))
		self.assertEqual(self.tasta("ds4", apasa(0x131)), [(KEY["ok"], 0)])          # Cruce = OK
		self.assertEqual(self.tasta("ds4", elibereaza(0x131)), [(KEY["ok"], 1)])
		self.assertEqual(self.tasta("ds4", apasa(0x130)), [(KEY["info"], 0)])        # Patrat = Info
		self.assertEqual(self.tasta("ds4", apasa(0x132)), [(KEY["iesire"], 0)])      # Cerc = Iesire
		self.assertEqual(self.tasta("ds4", apasa(0x133)), [(KEY["epg"], 0)])         # Triunghi = EPG
		self.assertEqual(self.tasta("ds4", apasa(0x134)), [(KEY["canal_minus"], 0)]) # L1
		self.assertEqual(self.tasta("ds4", apasa(0x137)), [(KEY["volum_plus"], 0)])  # R2
		self.assertEqual(self.tasta("ds4", apasa(0x138)), [(KEY["audio"], 0)])       # Share = sunet si subtitrare (RBX2212A)
		self.assertEqual(self.tasta("ds4", apasa(0x13c)), [(KEY["acasa"], 0)])       # PS = meniul principal

	def test_start_scurt_si_tinut(self):
		"""RBX2212A (Eduard 23.12.2026): scurt = Redare / Pauza, la ridicarea degetului; tinut = Stop, o singura data"""
		self.adauga("x", "Microsoft X-Box 360 pad", 0x045e, 0x028e, H.BUS_USB, XPAD, driver="xpad")
		self.assertEqual(self.tasta("x", apasa(0x13b)), [])
		self.ceas.t += 0.2
		self.assertEqual(self.tasta("x", elibereaza(0x13b)), [(KEY["redare_pauza"], 0), (KEY["redare_pauza"], 1)])
		self.assertEqual(self.tasta("x", apasa(0x13b)), [])
		self.ceas.t += 0.7
		self.assertTrue(self.m.repeta())
		self.assertEqual(self.trimise, [(KEY["stop"], 0), (KEY["stop"], 1)])
		self.ceas.t += 1
		self.m.repeta()
		self.assertEqual(len(self.trimise), 2)
		self.assertEqual(self.tasta("x", elibereaza(0x13b)), [])
		self.assertFalse(self.m.repeta())

	def test_butoanele_de_android(self):
		"""RBX2212A: KEY_BACK si KEY_MENU, date de peticul xpad numai la controlerele care le au"""
		c = self.adauga("a", "Microsoft X-Box 360 pad", 0x045e, 0x028e, H.BUS_USB, (XPAD[0] | {0x9e, 0x8b}, XPAD[1]), driver="xpad")
		self.assertEqual(self.tasta("a", apasa(0x9e)), [(KEY["iesire"], 0)])
		self.assertEqual(self.tasta("a", apasa(0x8b)), [(KEY["meniu"], 0)])
		self.assertTrue(c.areButon("meniu") and c.areButon("inapoi") and c.areButon("dpad_sus"))
		x = self.adauga("x", "Microsoft X-Box 360 pad", 0x045e, 0x028e, H.BUS_USB, XPAD, driver="xpad")
		self.assertFalse(x.areButon("meniu"))
		self.assertEqual(self.tasta("x", apasa(0x8b)), [(KEY["meniu"], 0)])           # a venit totusi: il are
		self.assertTrue(x.areButon("meniu"))
		self.assertEqual(H.eticheta_buton("xbox", "meniu"), "\u039e")

	def test_stickul_apasat_nu_da_si_sageata(self):
		self.adauga("x", "Microsoft X-Box 360 pad", 0x045e, 0x028e, H.BUS_USB, XPAD, driver="xpad")
		self.tasta("x", apasa(0x13d))
		self.assertEqual(self.tasta("x", ax(1, 32000)), [])
		self.assertEqual(self.tasta("x", ax(1, 0)), [])
		self.tasta("x", elibereaza(0x13d))
		self.assertEqual(self.tasta("x", ax(1, 32000)), [(KEY["jos"], 0)])
		self.assertEqual(self.tasta("x", ax(1, 0)), [(KEY["jos"], 1)])
		self.assertEqual(self.tasta("x", apasa(0x13e)), [(KEY["subtitrari"], 0)])
		self.assertEqual(self.tasta("x", ax(3, 32000)), [])

	def test_crucea_si_stickurile(self):
		self.adauga("ds4", "Wireless Controller", 0x054c, 0x09cc, H.BUS_BLUETOOTH, DS4_HIDSONY44)
		self.assertEqual(self.tasta("ds4", ax(0x11, -1)), [(KEY["sus"], 0)])
		self.assertEqual(self.tasta("ds4", ax(0x11, 0)), [(KEY["sus"], 1)])
		self.assertEqual(self.tasta("ds4", ax(0x10, 1)), [(KEY["dreapta"], 0)])
		self.assertEqual(self.tasta("ds4", ax(0x10, 0)), [(KEY["dreapta"], 1)])
		# stickul stang: sub prag nimic, peste prag o sageata, cu histerezis
		self.assertEqual(self.tasta("ds4", ax(1, 100)), [])
		self.assertEqual(self.tasta("ds4", ax(1, 20)), [(KEY["sus"], 0)])
		self.assertEqual(self.tasta("ds4", ax(1, 70)), [])                          # intre praguri: tinut
		self.assertEqual(self.tasta("ds4", ax(1, 128)), [(KEY["sus"], 1)])
		# diagonala: axa mai mare castiga
		self.assertEqual(self.tasta("ds4", [(3, 0, 250), (3, 1, 60), (0, 0, 0)]), [(KEY["dreapta"], 0)])
		self.assertEqual(self.tasta("ds4", [(3, 0, 128), (3, 1, 128), (0, 0, 0)]), [(KEY["dreapta"], 1)])
		# stickul drept (Z/RZ pe hid-generic si hid-sony vechi) = tastele colorate
		self.assertEqual(self.tasta("ds4", ax(2, 0)), [(KEY["rosu"], 0)])
		self.assertEqual(self.tasta("ds4", ax(2, 128)), [(KEY["rosu"], 1)])
		self.assertEqual(self.tasta("ds4", ax(5, 255)), [(KEY["albastru"], 0)])
		# tragacii analogici (RX/RY) nu dau taste a doua oara: L2/R2 sunt butoane
		self.assertEqual(self.tasta("ds4", ax(3, 255)), [])

	def test_ps5_generic_si_playstation(self):
		c = self.adauga("g", "Sony Interactive Entertainment DualSense Wireless Controller", 0x054c, 0x0ce6, H.BUS_USB, PS5_GENERIC)
		self.assertEqual(c.asezare, "sony_vechi")
		self.assertEqual(self.tasta("g", apasa(0x13e)), [(KEY["mut"], 0)])           # Mute
		p = self.adauga("p", "DualSense Wireless Controller", 0x054c, 0x0ce6, H.BUS_BLUETOOTH, PS5_PLAYSTATION)
		self.assertEqual(p.asezare, "sony_nou")
		self.assertEqual(self.tasta("p", apasa(0x130)), [(KEY["ok"], 0)])            # BTN_SOUTH = Cruce
		self.assertEqual(self.tasta("p", apasa(0x134)), [(KEY["info"], 0)])          # BTN_WEST = Patrat
		self.assertEqual(self.tasta("p", apasa(0x133)), [(KEY["epg"], 0)])           # BTN_NORTH = Triunghi
		self.assertEqual(self.tasta("p", apasa(0x13a)), [(KEY["audio"], 0)])         # Create
		self.assertEqual(self.tasta("p", ax(3, 0)), [(KEY["rosu"], 0)])              # stickul drept RX

	def test_xbox_cablu_xpad(self):
		c = self.adauga("x", "Microsoft X-Box One S pad", 0x045e, 0x02ea, H.BUS_USB, XPAD, driver="xpad")
		self.assertEqual((c.familie, c.asezare), ("xbox", "xbox_usb"))
		self.assertEqual(self.tasta("x", apasa(0x130)), [(KEY["ok"], 0)])            # A
		self.assertEqual(self.tasta("x", apasa(0x131)), [(KEY["iesire"], 0)])        # B
		self.assertEqual(self.tasta("x", apasa(0x133)), [(KEY["info"], 0)])          # X (stanga)
		self.assertEqual(self.tasta("x", apasa(0x134)), [(KEY["epg"], 0)])           # Y (sus)
		self.assertEqual(self.tasta("x", ax(5, 900)), [(KEY["volum_plus"], 0)])      # RT analogic
		self.assertEqual(self.tasta("x", ax(5, 400)), [])                            # histerezis
		self.assertEqual(self.tasta("x", ax(5, 100)), [(KEY["volum_plus"], 1)])
		self.assertEqual(self.tasta("x", ax(1, -32768)), [(KEY["sus"], 0)])
		# un pad compatibil Xbox de alta firma, prins tot de xpad
		c = self.adauga("pdp", "Generic X-Box pad", 0x0e6f, 0x02a1, H.BUS_USB, XPAD, driver="xpad")
		self.assertEqual(c.familie, "xbox")

	def test_xbox_bluetooth_generic(self):
		c = self.adauga("xb", "Xbox Wireless Controller", 0x045e, 0x0b13, H.BUS_BLUETOOTH, XBOX_BT)
		self.assertEqual(c.asezare, "xbox_bt")
		self.assertEqual(self.tasta("xb", apasa(0x133)), [(KEY["info"], 0)])
		self.assertEqual(self.tasta("xb", ax(9, 1000)), [(KEY["volum_plus"], 0)])     # GAS = RT
		self.assertEqual(self.tasta("xb", ax(2, 65535)), [(KEY["galben"], 0)])        # stickul drept Z

	def test_joystick_generic(self):
		c = self.adauga("j", "DragonRise Inc. Generic USB Joystick", 0x0079, 0x0011, H.BUS_USB, JOYSTICK)
		self.assertEqual((c.familie, c.asezare), ("generic", "generic"))
		self.assertEqual(self.tasta("j", apasa(0x120)), [(KEY["ok"], 0)])
		self.assertEqual(self.tasta("j", apasa(0x121)), [(KEY["iesire"], 0)])
		self.assertEqual(self.tasta("j", ax(0, 0)), [(KEY["stanga"], 0)])

	def test_repetarea(self):
		self.adauga("ds4", "Wireless Controller", 0x054c, 0x09cc, H.BUS_BLUETOOTH, DS4_HIDSONY44)
		self.tasta("ds4", ax(0x11, 1))
		self.trimise = []
		self.ceas.t += 0.39
		self.m.repeta()
		self.assertEqual(self.trimise, [])
		self.ceas.t += 0.02
		self.m.repeta()
		self.assertEqual(self.trimise, [(KEY["jos"], 2)])
		for _i in range(4):
			self.ceas.t += 0.111
			self.m.repeta()
		self.assertEqual(self.trimise, [(KEY["jos"], 2)] * 5)
		self.assertEqual(self.tasta("ds4", ax(0x11, 0)), [(KEY["jos"], 1)])
		self.assertFalse(self.m.repeta())

	def test_invatarea_si_fabrica(self):
		self.adauga("ds4", "Wireless Controller", 0x054c, 0x09cc, H.BUS_BLUETOOTH, DS4_HIDSONY44)
		self.assertTrue(self.m.invata("playstation", "ok"))
		self.assertTrue(self.m.stare_invatare()["invata"])
		self.assertEqual(self.tasta("ds4", apasa(0x133)), [])                       # Triunghi, prins, nu trimis
		self.assertEqual(self.tasta("ds4", elibereaza(0x133)), [])
		s = self.m.stare_invatare()
		self.assertEqual((s["invata"], s["rezultat"]["buton"]), (False, "nord"))
		self.assertEqual(self.tasta("ds4", apasa(0x133)), [(KEY["ok"], 0)])
		# pastrat in fisier, citit din nou
		self.assertEqual(H.Profiluri(self.cale).harta("playstation")["nord"], "ok")
		self.assertTrue(self.m.profiluri.fabrica("playstation"))
		self.assertEqual(H.Profiluri(self.cale).harta("playstation")["nord"], "epg")
		# termenul trece fara buton: nimic schimbat
		# invatarea elibereaza tastele tinute (Triunghi era tinut, OK pleaca eliberat)
		self.trimise = []
		self.m.invata("playstation", "meniu", termen=1)
		self.assertEqual(self.trimise, [(KEY["ok"], 1)])
		self.ceas.t += 2
		self.assertEqual(self.tasta("ds4", elibereaza(0x133)), [])
		self.assertEqual(self.tasta("ds4", apasa(0x131)), [(KEY["ok"], 0)])
		self.assertFalse(self.m.stare_invatare()["invata"])

	def test_fisier_stricat_si_nimic(self):
		with open(self.cale, "w") as f:
			f.write("{stricat")
		p = H.Profiluri(self.cale)
		self.assertEqual(p.harta("xbox")["sud"], "ok")
		self.assertTrue(p.seteaza("xbox", "sud", ""))
		self.assertEqual(H.Profiluri(self.cale).harta("xbox")["sud"], "")
		self.assertFalse(p.seteaza("xbox", "sud", "rm -rf"))

	def test_cine_e_controler(self):
		tastatura = set(range(1, 120))
		self.assertFalse(H.e_controler(tastatura, set()))
		self.assertFalse(H.e_controler({0x110, 0x111, 0x14a}, {0, 1, 0x2f, 0x35, 0x36}))   # touchpad
		self.assertFalse(H.e_controler(set(), {0, 1, 2}))                                  # senzorii de miscare
		self.assertTrue(H.e_controler(XPAD[0], set(XPAD[1])))
		self.assertTrue(H.e_controler(JOYSTICK[0], set(JOYSTICK[1])))

	def test_scos_elibereaza(self):
		self.adauga("ds4", "Wireless Controller", 0x054c, 0x09cc, H.BUS_BLUETOOTH, DS4_HIDSONY44)
		self.tasta("ds4", apasa(0x131))
		self.trimise = []
		self.m.scoate("ds4")
		self.assertEqual(self.trimise, [(KEY["ok"], 1)])

	def test_tabel_si_ioctl(self):
		randuri = self.m.tabel("playstation")
		self.assertEqual(randuri[0][:3], ("sud", "X (Cruce)", "ok"))
		self.assertIn(("dr_stanga", "Stick dreapta stânga", "rosu", "Roșu"), randuri)
		self.assertEqual(len(self.m.tabel("generic")), len(H.butoane_familie("generic")))
		actiuni = dict((a, b) for a, _e, b in self.m.tabel_actiuni("xbox"))
		self.assertEqual(actiuni["ok"], ["A"])
		self.assertEqual(actiuni["sus"], ["Crucea sus", "Stick stânga sus"])
		self.assertEqual(actiuni["radio"], [])
		if os.uname().machine in ("x86_64", "armv7l", "aarch64"):
			self.assertEqual(H.EVIOCGRAB, 0x40044590)
			self.assertEqual(H.EVIOCGID, 0x80084502)
			self.assertEqual(H.EVIOCGABS(0x10), 0x80184550)


	def ir(self, cheie):
		c = H.ControlerIr("Media Center Ed. eHome Infrared Remote Transceiver (0471:0815)", 0x0471, 0x0815, H.BUS_USB,
			ceas=self.ceas)
		self.m.adauga(cheie, c)
		return c

	def test_ir_telecomanda_viper(self):
		self.ir("ir")
		scan = lambda cod: [(4, 4, cod), (0, 0, 0)]
		self.assertEqual(self.tasta("ir", scan(0x02cd1a)), [(KEY["ok"], 0)])          # OK Viper (NEC 0x02 0xCD, 0x1A)
		self.ceas.t += 0.108
		self.assertEqual(self.tasta("ir", scan(0x02cd1a)), [])                      # repetarea NEC: tot tinut
		self.ceas.t += 0.108
		self.m.repeta()
		self.ceas.t += 0.25
		self.trimise = []
		self.m.repeta()
		self.assertIn((KEY["ok"], 1), self.trimise)                                 # fara cod 0,2 s: eliberat
		self.assertEqual(self.tasta("ir", scan(0x02cd0c)), [(116, 0)])               # POWER
		self.ceas.t += 0.3
		self.assertEqual(self.tasta("ir", scan(0x02cd42)), [(116, 1), (KEY["iesire"], 0)])

	def test_ir_bucla_ocupata(self):
		# repetarile NEC raman in coada cat se deschide un meniu: cu ora din nucleu nu par o apasare noua
		self.ir("ir")
		self.assertEqual(self.tasta("ir", [(4, 4, 0x02cd46, 100.0), (0, 0, 0, 100.0)]), [(KEY["meniu"], 0)])
		self.ceas.t = 100.6
		coada = []
		for i in range(1, 6):
			coada += [(4, 4, 0x02cd46, 100.0 + 0.108 * i), (0, 0, 0, 100.0 + 0.108 * i)]
		self.assertEqual(self.tasta("ir", coada), [])

	def test_ir_mce_din_nucleu_si_invatare(self):
		self.ir("ir")
		# MCE: nucleul da si tasta (harta rc-rc6-mce); codul nu e in profil, deci tasta trece mai departe
		self.assertEqual(self.tasta("ir", [(4, 4, 0x800f041e), (1, 103, 1), (0, 0, 0)]), [(103, 0)])
		self.assertEqual(self.tasta("ir", [(1, 103, 0), (0, 0, 0)]), [(103, 1)])
		# invatarea: codul IR necunoscut al altei telecomenzi devine OK; tasta din nucleu din acelasi pachet nu pleaca
		self.ceas.t += 1
		self.m.invata("ir_usb", "ok")
		self.assertEqual(self.tasta("ir", [(4, 4, 0x00ff02), (1, 30, 1), (0, 0, 0)]), [])
		self.assertEqual(self.m.stare_invatare()["rezultat"]["buton"], "ir_00ff02")
		self.assertEqual(self.tasta("ir", [(1, 30, 0), (0, 0, 0)]), [])
		self.ceas.t += 1
		self.assertEqual(self.tasta("ir", [(4, 4, 0x00ff02), (1, 30, 1), (0, 0, 0)]), [(KEY["ok"], 0)])
		self.assertEqual(self.tasta("ir", [(1, 30, 0), (0, 0, 0)]), [])          # tasta ascunsa nu se elibereaza
		self.assertIn("cod:373", dict((a, b) for a, _e, b in self.m.tabel_actiuni("ir_usb")))

	def test_detectie_ir(self):
		self.assertTrue(H.e_receptor_ir({4}, "0471:0815", False))
		self.assertTrue(H.e_receptor_ir({4}, "1234:5678", True))
		self.assertFalse(H.e_receptor_ir({4}, "1234:5678", False))                 # tastatura cu MSC_SCAN
		self.assertFalse(H.e_receptor_ir(set(), "0471:0815", True))
		self.assertFalse(H.e_receptor_ir({4}, "0000:0000", True, bus=0x19))         # senzorul IR al receptorului (rc-core)

	def test_date_comune(self):
		cale = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "hds-intrari-profiluri.json")
		import json
		with open(cale, encoding="utf-8") as f:
			fisier = json.load(f)
		self.assertEqual(fisier, json.loads(json.dumps(H.date_comune(), ensure_ascii=False)))
		self.assertTrue(H.incarca_date(cale))
		self.assertEqual(H.FABRICA["playstation"]["sud"], "ok")
		self.assertEqual(H.ASEZARI["sony_vechi"][0x131], "sud")
		self.assertEqual(H.eticheta_buton("playstation", "dpad_sus"), "Crucea sus")


if __name__ == "__main__":
	unittest.main(verbosity=1)
