#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Incarca firmware-ul Bluetooth Realtek din spatiul utilizator, pe nucleele vechi ale receptoarelor (BTF1512A).

De ce: btrtl din nucleele noastre (3.x, 4.1, 4.4, 4.10) alege fisierul numai dupa lmp_subver, deci un stick RTL8761B/BU
(TP-Link UB500, UGREEN, ASUS BT500, Edimax BT-8500: lmp 0x8761, hci_rev 0xb) e luat drept RTL8761A si primeste
rtl8761a_fw.bin, iar RTL8821C primeste rtl8821a_fw.bin; pe 3.x nu exista deloc partea Realtek. Fara firmware
stickul ramane pe codul din ROM sau nu porneste.

Ce face, la fel ca btrtl din nucleul 6.18 (drivers/bluetooth/btrtl.c), numai pentru formatul epatch v1 („Realtech”) si
pentru RTL8723A (fisier brut):
  1. ia interfata Bluetooth a stickului de la btusb (unbind), deschide stickul prin usbfs (/dev/bus/usb/BBB/DDD);
  2. Read Local Version (0x1001): fabricant 93 (Realtek) si lmp_subver din ROM; alt lmp_subver = firmware deja incarcat;
  3. citeste versiunea ROM (0xfc6d), alege bucata din fisier pentru chip_id = rom + 1, pune fw_version la capat,
     lipeste fisierul de configurare;
  4. trimite firmware-ul in bucati de 252 de octeti (0xfc20), citeste versiunea noua;
  5. da interfata inapoi lui btusb (bind). Acum btrtl vechi vede alt lmp_subver si spune „assuming no firmware upload
     needed”, iar nucleul porneste controlerul cu firmware-ul nou.
Firmware-ul sta in /lib/firmware/hds-bt/rtl_bt/, nu in /lib/firmware/rtl_bt/: btrtl vechi nu-l gaseste, deci nu mai poate
incarca fisierul „a” pe un cip „b/c”; se opreste curat, iar aici se face incarcarea buna.

Pe nucleele >= 5.8 (hdspc) nu face nimic: btrtl de acolo stie cipurile si foloseste linux-firmware.
Pornit de udev (99-hds-rtlbt-firmware.rules) cu numele interfetei (ex. 1-1:1.0) sau de mana: hds-rtlbt-firmware (toate
stickurile Realtek bagate); --forteaza ia si un stick cu ID necunoscut (verifica oricum fabricantul 93).
Jurnal: /var/log/hds-bluetooth-firmware.log (cateva randuri pe stick). Nu arunca: orice greseala da interfata inapoi lui btusb.
"""
import array
import errno
import fcntl
import glob
import os
import struct
import sys
import time

FW_DIR = "/lib/firmware/hds-bt/rtl_bt"
JURNAL = "/var/log/hds-bluetooth-firmware.log"
LACAT = "/run/hds-rtlbt-firmware.lock"
SYS_USB = "/sys/bus/usb/devices"
BTUSB = "/sys/bus/usb/drivers/btusb"

REALTEK = 93
FRAG = 252
EPATCH_V1 = b"Realtech"
EPATCH_V2 = b"RTBTCore"
EXTENSIE = b"\x51\x04\xfd\x77"

LMP_8723A, LMP_8723B, LMP_8821A, LMP_8761A, LMP_8822B, LMP_8852A, LMP_8851B, LMP_8922A, LMP_8703B = \
	0x1200, 0x8723, 0x8821, 0x8761, 0x8822, 0x8852, 0x8851, 0x8922, 0x8703
ROM_LMP = (LMP_8723A, LMP_8723B, LMP_8821A, LMP_8761A, LMP_8822B, LMP_8852A, LMP_8851B, LMP_8922A, LMP_8703B)

# (lmp_subver, hci_rev, hci_ver, nume, fisier firmware, fisier configurare, configurare obligatorie, are versiune ROM)
# Numai randurile USB din ic_id_table (btrtl.c, nucleul 6.18); fisierele fara „.bin”, ca acolo.
CIPURI = (
	(LMP_8723A, 0xb, 0x6, "RTL8723A", "rtl8723a_fw", None, False, False),
	(LMP_8723B, 0xb, 0x6, "RTL8723B", "rtl8723b_fw", "rtl8723b_config", False, True),
	(LMP_8723B, 0xd, 0x8, "RTL8723D", "rtl8723d_fw", "rtl8723d_config", True, True),
	(LMP_8821A, 0xa, 0x6, "RTL8821A", "rtl8821a_fw", "rtl8821a_config", False, True),
	(LMP_8821A, 0xc, 0x8, "RTL8821C", "rtl8821c_fw", "rtl8821c_config", False, True),
	(LMP_8761A, 0xa, 0x6, "RTL8761A", "rtl8761a_fw", "rtl8761a_config", False, True),
	(LMP_8761A, 0xb, 0xa, "RTL8761BU", "rtl8761bu_fw", "rtl8761bu_config", False, True),
	(LMP_8761A, 0xe, 0x0, "RTL8761CU", "rtl8761cu_fw", "rtl8761cu_config", False, True),
	(LMP_8822B, 0xc, 0xa, "RTL8822CU", "rtl8822cu_fw", "rtl8822cu_config", False, True),
	(LMP_8822B, 0xb, 0x7, "RTL8822B", "rtl8822b_fw", "rtl8822b_config", True, True),
	(LMP_8852A, 0xa, 0xb, "RTL8852AU", "rtl8852au_fw", "rtl8852au_config", False, True),
	(LMP_8852A, 0xb, 0xb, "RTL8852BU", "rtl8852bu_fw", "rtl8852bu_config", False, True),
	(LMP_8852A, 0xc, 0xc, "RTL8852CU", "rtl8852cu_fw", "rtl8852cu_config", False, True),
	(LMP_8851B, 0xb, 0xc, "RTL8851BU", "rtl8851bu_fw", "rtl8851bu_config", False, True),
)

# Stickurile cu cip Realtek (BTUSB_REALTEK in btusb.c al nucleului 6.18, 91 de perechi) si orice ID Realtek (0bda);
# numai pe ele se ia interfata de la btusb. Alt stick (CSR, Broadcom, Actions, Barrot) nu se atinge.
VENDOR_REALTEK = "0bda"
IDURI_REALTEK = frozenset((
	"0489:e085", "0489:e08b", "0489:e112", "0489:e122", "0489:e123", "0489:e125", "0489:e12f", "0489:e130", "04c5:161f",
	"04c5:165c", "04c5:1675", "04ca:4005", "04ca:4006", "04ca:4007", "04f2:b49f", "0930:021d", "0b05:17dc", "0b05:185c",
	"0b05:18ef", "0b05:190e", "0b05:1bef", "0b05:1d70", "0bda:2852", "0bda:385a", "0bda:4852", "0bda:4853", "0bda:8520",
	"0bda:8771", "0bda:887b", "0bda:8922", "0bda:a728", "0bda:b009", "0bda:b00c", "0bda:b850", "0bda:b85b", "0bda:c123",
	"0bda:c822", "0bda:c852", "0bda:d922", "0bda:d923", "0cb5:c547", "0cb8:c549", "0cb8:c558", "0cb8:c559", "1358:c123",
	"13d3:3394", "13d3:3410", "13d3:3414", "13d3:3416", "13d3:3458", "13d3:3459", "13d3:3461", "13d3:3462", "13d3:3494",
	"13d3:3526", "13d3:3529", "13d3:3533", "13d3:3548", "13d3:3549", "13d3:3553", "13d3:3555", "13d3:3570", "13d3:3571",
	"13d3:3572", "13d3:3586", "13d3:3587", "13d3:3591", "13d3:3592", "13d3:3600", "13d3:3601", "13d3:3612", "13d3:3616",
	"13d3:3617", "13d3:3618", "2001:332a", "2357:0604", "2357:0607", "2550:8761", "2b89:6275", "2b89:8761", "2c0a:8761",
	"2c4e:0115", "2c4e:0128", "2ff8:3051", "2ff8:b011", "3625:010b", "37ad:0600", "6655:8771", "7392:a611", "7392:c611",
	"7392:e611",
))

# project_id_to_lmp_subver din btrtl.c
PROIECTE = {0: LMP_8723A, 1: LMP_8723B, 2: LMP_8821A, 3: LMP_8761A, 7: LMP_8703B, 8: LMP_8822B, 9: LMP_8723B,
	10: LMP_8821A, 13: LMP_8822B, 14: LMP_8761A, 18: LMP_8852A, 20: LMP_8852A, 25: LMP_8852A, 36: LMP_8851B,
	44: LMP_8922A, 47: LMP_8852A, 51: LMP_8761A}


class Greseala(Exception):
	pass


def jurnal(text):
	rand = "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), text)
	print("[hds-rtlbt] " + text)
	try:
		if os.path.exists(JURNAL) and os.path.getsize(JURNAL) > 64 * 1024:
			os.replace(JURNAL, JURNAL + ".1")
		with open(JURNAL, "a", encoding="utf-8") as f:
			f.write(rand + "\n")
	except OSError:
		pass


def alege_cip(lmp_subver, hci_rev, hci_ver):
	for rand in CIPURI:
		if rand[0] == lmp_subver and rand[1] == hci_rev and rand[2] == hci_ver:
			return rand
	return None


def construieste_patch(fw, cfg, lmp_subver, rom_version):
	"""Firmware-ul de trimis (btrtl_setup_rtl8723b / rtlbt_parse_firmware, formatul v1). Arunca Greseala."""
	if len(fw) <= 8:
		raise Greseala("fisier prea mic")
	if fw[:8] == EPATCH_V2:
		raise Greseala("format v2 (RTBTCore) nesuportat pe nucleele vechi")
	if fw[:8] != EPATCH_V1:
		raise Greseala("semnatura epatch gresita")
	min_size = 14 + len(EXTENSIE) + 3
	if len(fw) < min_size:
		raise Greseala("fisier prea mic")
	if fw[-4:] != EXTENSIE:
		raise Greseala("semnatura extensiei gresita")
	poz = len(fw) - 4
	proiect = -1
	while poz >= 14 + 3:
		opcode = fw[poz - 1]
		lungime = fw[poz - 2]
		data = fw[poz - 3]
		poz -= 3
		if opcode == 0xff:
			break
		if lungime == 0:
			raise Greseala("instructiune cu lungimea 0")
		if opcode == 0 and lungime == 1:
			proiect = data
			break
		poz -= lungime
	if proiect < 0:
		raise Greseala("lipseste id-ul de proiect")
	if proiect not in PROIECTE:
		raise Greseala("proiect necunoscut %d" % proiect)
	if PROIECTE[proiect] != lmp_subver:
		raise Greseala("firmware pentru %04x, cipul e %04x" % (PROIECTE[proiect], lmp_subver))
	fw_version = fw[8:12]
	num = struct.unpack_from("<H", fw, 12)[0]
	min_size += 8 * num
	if len(fw) < min_size:
		raise Greseala("tabela de bucati iese din fisier")
	baza_id = 14
	baza_lung = baza_id + 2 * num
	baza_poz = baza_lung + 2 * num
	lungime = pozitie = 0
	for i in range(num):
		if struct.unpack_from("<H", fw, baza_id + 2 * i)[0] == rom_version + 1:
			lungime = struct.unpack_from("<H", fw, baza_lung + 2 * i)[0]
			pozitie = struct.unpack_from("<I", fw, baza_poz + 4 * i)[0]
			break
	if not pozitie:
		raise Greseala("nicio bucata pentru chip id %d" % rom_version)
	if lungime < 4 or pozitie > len(fw) or lungime > len(fw) - pozitie:
		raise Greseala("bucata iese din fisier")
	return bytes(fw[pozitie:pozitie + lungime - 4]) + bytes(fw_version) + bytes(cfg or b"")


def fragmente(date):
	"""(index, bucata) ca rtl_download_firmware: frag_num = len/252 + 1, indexul trece 0..0x7e, apoi 1..; ultima |0x80."""
	numar = len(date) // FRAG + 1
	j = 0
	for i in range(numar):
		index = j
		j += 1
		if index == 0x7f:
			j = 1
		bucata = date[i * FRAG:(i + 1) * FRAG]
		if i == numar - 1:
			index |= 0x80
			bucata = date[i * FRAG:i * FRAG + len(date) % FRAG]
		yield index, bucata


# ---- usbfs ----

def _ioc(directie, tip, nr, marime):
	if os.uname().machine.startswith("mips"):
		d = {"n": 1, "r": 2, "w": 4, "rw": 6}[directie]
		return (d << 29) | (marime << 16) | (ord(tip) << 8) | nr
	d = {"n": 0, "w": 1, "r": 2, "rw": 3}[directie]
	return (d << 30) | (marime << 16) | (ord(tip) << 8) | nr


CTRL = "@BBHHHIP"
BULK = "@IIIP"
USBDEVFS_CONTROL = _ioc("rw", "U", 0, struct.calcsize(CTRL))
USBDEVFS_BULK = _ioc("rw", "U", 2, struct.calcsize(BULK))
USBDEVFS_CLAIMINTERFACE = _ioc("r", "U", 15, 4)
USBDEVFS_RELEASEINTERFACE = _ioc("r", "U", 16, 4)


class UsbHci:
	"""Comenzi HCI prin usbfs: comanda pe endpoint 0 (cerere de clasa catre dispozitiv), evenimentele pe endpoint-ul
	de intrerupere al interfetei 0. La fel ca btusb (cmdreq_type USB_TYPE_CLASS, cmdreq 0)."""

	def __init__(self, nod, interfata, ep, maxpacket):
		self.fd = os.open(nod, os.O_RDWR)
		self.interfata = interfata
		self.ep = ep
		self.maxpacket = max(8, min(maxpacket or 16, 64))
		fcntl.ioctl(self.fd, USBDEVFS_CLAIMINTERFACE, struct.pack("I", interfata))

	def inchide(self):
		try:
			fcntl.ioctl(self.fd, USBDEVFS_RELEASEINTERFACE, struct.pack("I", self.interfata))
		except OSError:
			pass
		os.close(self.fd)

	def _control(self, date):
		buf = array.array("B", date)
		cerere = bytearray(struct.pack(CTRL, 0x20, 0, 0, 0, len(date), 2000, buf.buffer_info()[0]))
		return fcntl.ioctl(self.fd, USBDEVFS_CONTROL, cerere, True)

	def _citeste(self, termen_ms):
		buf = array.array("B", bytes(self.maxpacket))
		cerere = bytearray(struct.pack(BULK, self.ep, self.maxpacket, termen_ms, buf.buffer_info()[0]))
		n = fcntl.ioctl(self.fd, USBDEVFS_BULK, cerere, True)
		return buf.tobytes()[:n]

	def comanda(self, opcode, parametri=b"", termen=3.0):
		self._control(struct.pack("<HB", opcode, len(parametri)) + bytes(parametri))
		pana = time.monotonic() + termen
		eveniment = b""
		while time.monotonic() < pana:
			try:
				eveniment += self._citeste(500)
			except OSError as e:
				if e.errno in (errno.ETIMEDOUT, errno.EAGAIN):
					continue
				raise
			while len(eveniment) >= 2 and len(eveniment) >= 2 + eveniment[1]:
				ev, eveniment = eveniment[:2 + eveniment[1]], eveniment[2 + eveniment[1]:]
				if ev[0] == 0x0e and len(ev) >= 5 and struct.unpack_from("<H", ev, 3)[0] == opcode:
					return ev[5:]
				if ev[0] == 0x0f and len(ev) >= 6 and struct.unpack_from("<H", ev, 4)[0] == opcode and ev[2]:
					raise Greseala("comanda %04x refuzata (%02x)" % (opcode, ev[2]))
		raise Greseala("comanda %04x fara raspuns" % opcode)


def citeste_versiune(hci):
	r = hci.comanda(0x1001)
	if len(r) < 9 or r[0]:
		raise Greseala("Read Local Version")
	hci_ver, hci_rev, lmp_ver, fabricant, lmp_subver = struct.unpack_from("<BHBHH", r, 1)
	return hci_ver, hci_rev, lmp_ver, fabricant, lmp_subver


def incarca(hci, citeste_fisier=None, scrie=jurnal):
	"""Toata incarcarea pe un HCI deschis. Intoarce un text scurt (pentru jurnal); arunca Greseala."""
	citeste_fisier = citeste_fisier or _citeste_fisier
	hci_ver, hci_rev, lmp_ver, fabricant, lmp_subver = citeste_versiune(hci)
	scrie("hci_ver=%02x hci_rev=%04x lmp_ver=%02x fabricant=%d lmp_subver=%04x" % (hci_ver, hci_rev, lmp_ver, fabricant,
		lmp_subver))
	if fabricant != REALTEK:
		return "nu e Realtek"
	if lmp_subver not in ROM_LMP:
		return "firmware deja incarcat (lmp_subver %04x)" % lmp_subver
	cip = alege_cip(lmp_subver, hci_rev, hci_ver)
	if cip is None:
		return "cip Realtek necunoscut (lmp %04x, rev %04x, ver %02x)" % (lmp_subver, hci_rev, hci_ver)
	nume, fisier_fw, fisier_cfg, cfg_obligatoriu, are_rom = cip[3], cip[4], cip[5], cip[6], cip[7]
	fw = citeste_fisier(fisier_fw + ".bin")
	if fw is None:
		raise Greseala("%s: lipseste %s.bin" % (nume, fisier_fw))
	cfg = citeste_fisier(fisier_cfg + ".bin") if fisier_cfg else None
	if cfg is None and cfg_obligatoriu:
		raise Greseala("%s: lipseste %s.bin (obligatoriu)" % (nume, fisier_cfg))
	if not are_rom:
		if fw[:8] == EPATCH_V1:
			raise Greseala("%s: semnatura epatch neasteptata" % nume)
		date = fw
		rom = -1
	else:
		r = hci.comanda(0xfc6d)
		if len(r) != 2 or r[0]:
			raise Greseala("%s: versiunea ROM" % nume)
		rom = r[1]
		date = construieste_patch(fw, cfg, lmp_subver, rom)
	scrie("%s rom=%d: trimit %d octeti (%s.bin%s)" % (nume, rom, len(date), fisier_fw,
		" + %s.bin" % fisier_cfg if cfg else ""))
	for index, bucata in fragmente(date):
		r = hci.comanda(0xfc20, bytes([index]) + bucata, termen=3.0)
		if len(r) != 2 or r[0]:
			raise Greseala("%s: bucata %d refuzata" % (nume, index & 0x7f))
	hci_ver, hci_rev, lmp_ver, fabricant, lmp_subver = citeste_versiune(hci)
	return "%s: firmware incarcat, versiunea 0x%04x%04x" % (nume, hci_rev, lmp_subver)


def _citeste_fisier(nume):
	try:
		with open(os.path.join(FW_DIR, nume), "rb") as f:
			return f.read()
	except OSError:
		return None


# ---- sysfs ----

def _sys(cale, nume):
	try:
		with open(os.path.join(cale, nume), encoding="ascii") as f:
			return f.read().strip()
	except (OSError, UnicodeError):
		return ""


def nucleu_vechi(release=None):
	release = release or os.uname().release
	try:
		parti = release.split("-")[0].split(".")
		return (int(parti[0]), int(parti[1])) < (5, 8)
	except (ValueError, IndexError):
		return True


def interfete_bluetooth():
	rezultat = []
	for cale in sorted(glob.glob(SYS_USB + "/*:*")):
		if (_sys(cale, "bInterfaceClass"), _sys(cale, "bInterfaceSubClass"), _sys(cale, "bInterfaceProtocol")) == \
				("e0", "01", "01") and _sys(cale, "bInterfaceNumber") == "00":
			rezultat.append(os.path.basename(cale))
	return rezultat


def endpoint_intrerupere(cale_interfata):
	for ep in sorted(glob.glob(cale_interfata + "/ep_*")):
		if _sys(ep, "type") == "Interrupt" and _sys(ep, "direction") == "in":
			try:
				return int(_sys(ep, "bEndpointAddress"), 16), int(_sys(ep, "wMaxPacketSize"), 16)
			except ValueError:
				pass
	return None, None


def _scrie_sys(cale, text):
	with open(cale, "w") as f:
		f.write(text)


def leaga_btusb(interfata):
	if not os.path.isdir(BTUSB):
		os.system("/sbin/modprobe btusb >/dev/null 2>&1")
	cale = os.path.join(SYS_USB, interfata)
	if os.path.exists(os.path.join(cale, "driver")):
		return
	try:
		_scrie_sys(os.path.join(BTUSB, "bind"), interfata)
	except OSError:
		# fara intrare in tabela btusb (nucleu vechi, stick combinat): identificator dinamic pe clasa Bluetooth
		dispozitiv = os.path.dirname(os.path.realpath(cale))
		try:
			_scrie_sys(os.path.join(BTUSB, "new_id"), "%s %s e0" % (_sys(dispozitiv, "idVendor"), _sys(dispozitiv, "idProduct")))
		except OSError:
			pass


def proceseaza(interfata, forteaza=False):
	cale = os.path.join(SYS_USB, interfata)
	if not os.path.isdir(cale):
		return "interfata %s lipseste" % interfata
	dispozitiv = os.path.dirname(os.path.realpath(cale))
	ident = "%s:%s" % (_sys(dispozitiv, "idVendor"), _sys(dispozitiv, "idProduct"))
	if not forteaza and _sys(dispozitiv, "idVendor") != VENDOR_REALTEK and ident not in IDURI_REALTEK:
		return None
	driver = os.path.basename(os.path.realpath(os.path.join(cale, "driver"))) if os.path.exists(os.path.join(cale, "driver")) else ""
	if driver and driver != "btusb":
		return "%s %s: e la driverul %s, nu ating" % (interfata, ident, driver)
	ep, maxpacket = endpoint_intrerupere(cale)
	if ep is None:
		return "%s %s: fara endpoint de intrerupere" % (interfata, ident)
	try:
		nod = "/dev/bus/usb/%03d/%03d" % (int(_sys(dispozitiv, "busnum")), int(_sys(dispozitiv, "devnum")))
	except ValueError:
		return "%s %s: fara busnum/devnum" % (interfata, ident)
	if driver:
		try:
			_scrie_sys(os.path.join(BTUSB, "unbind"), interfata)
		except OSError as e:
			return "%s %s: unbind btusb: %s" % (interfata, ident, e)
	text = ""
	try:
		hci = UsbHci(nod, 0, ep, maxpacket)
		try:
			text = incarca(hci)
		finally:
			hci.inchide()
	except (Greseala, OSError) as e:
		text = "greseala: %s" % e
	finally:
		leaga_btusb(interfata)
	return "%s %s: %s" % (interfata, ident, text)


def main(argv):
	if not nucleu_vechi():
		return 0
	forteaza = "--forteaza" in argv
	interfete = [a for a in argv[1:] if ":" in a and "/" not in a and not a.startswith("-")]
	if not interfete:
		interfete = interfete_bluetooth()
	try:
		lacat = os.open(LACAT, os.O_CREAT | os.O_RDWR, 0o600)
		fcntl.flock(lacat, fcntl.LOCK_EX)
	except OSError:
		lacat = None
	try:
		for interfata in interfete:
			# udev a pornit deja btusb (80-drivers.rules); asteptam putin legarea, ca s-o luam inapoi curat
			for _ in range(10):
				if os.path.exists(os.path.join(SYS_USB, interfata, "driver")):
					break
				time.sleep(0.1)
			text = proceseaza(interfata, forteaza)
			if text:
				jurnal(text)
	finally:
		if lacat is not None:
			os.close(lacat)
	return 0


if __name__ == "__main__":
	try:
		sys.exit(main(sys.argv))
	except Exception as e:  # udev: niciodata o iesire urata
		jurnal("greseala neasteptata: %s" % type(e).__name__)
		sys.exit(0)
