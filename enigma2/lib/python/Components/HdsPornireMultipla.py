# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPornireMultipla.py: Porneste alte imagini (Meniu > Standby si repornire), fara ecran. Il folosesc ecranul de pe
# receptor (Screens/HdsPornireMultipla.py) si pagina web /power (HdsWebControl/alimentare_web.py, cardul flash),
# deci amandoua arata aceleasi imagini si scriu la fel.
# Kexec deja instalat se citeste din STARTUP si initramfs, iar schema GPT din
# numele reale boot/kernelN/rootfsN. Nu exista o lista inchisa de modele.
# Schema chkroot (MLB0912A, 09.12.2026: Amiko Viper 4K V20/V30/V40, Protek 4K X2 si celelalte Dinobot u57/u571,
# Dreambox DM820/DM900/DM920, ET11000): partitia de pornire others/startup sau mmcblk0boot1, nucleul comun, locul de acum
# din /proc/self/mountinfo (vezi „chkroot” mai jos). Inventarul schemelor pe modele: lucru-sesiune/paralel-1111b/
# runda-0013/MLB0912A/INVENTAR.md (hdsatelit-unelte).
# Alegerea foloseste acelasi ecran, aceeasi scriere si repornirea obisnuita.
#
# Octagon SF8008, SF8008 MINI si primul Amiko Viper 4K (V10, masina viper4k, aceeasi placa) au in memorie patru
# locuri de imagini: nucleul in linuxkernel1-4 (mmcblk0p12-p15) si sistemul in subdosarul linuxrootfs1-4 al partitiei
# userdata (mmcblk0p16); V10 si Uclan Ustym 4K PRO (bootargs.bin, emmc_partitions.xml si incarcatorul identice cu
# cele SF8008) folosesc aceeasi impartire a memoriei; GigaBlue UHD TRIO 4K la fel (aceeasi blkdevparts in bootargs.bin,
# acelasi emmc_partitions.xml si boot.img, dar alt fastboot.bin: nemasurat pe un aparat). Incarcatorul
# citeste la pornire fisierul STARTUP de pe partitia bootoptions (FAT, mmcblk0p3, montata la /boot), langa care stau
# STARTUP_1..4 (locurile din memorie), STARTUP_5..6 (stickul) si STARTUP_RECOVERY, puse de producator. Alegerea unei
# imagini = STARTUP_N copiat octet cu octet peste STARTUP, apoi repornirea; nimic altceva nu se scrie (bootargs si
# p1-p11 raman neatinse).
#
# SIGURANTA (e pornirea receptorului):
# - se scrie numai un loc cu forma stiuta, cu nucleu valid (antet uImage cu CRC bun, cat incape in partitie) si sistem cu
#   sbin/init; altfel locul se arata cu motivul sau nu se arata deloc (locurile goale);
# - in memorie: tinta emmcflash0.linuxkernelK, root si kernel sunt /dev/mmcblk0pN,
#   rootsubdir=linuxrootfsK. Partitiile vin din numele din blkdevparts,
#   cu aceeasi tabela ca in linia de comanda de acum;
# - pe card sau stick, forma stiuta: boot usb0.sdaK 'root=/dev/sdaM [rootfstype=ext4] kernel=/dev/sdaK rootwait ...', fara
#   rootsubdir, acelasi blkdevparts. Linux nu deosebeste aici cardul de stick (amandoua sunt /dev/sd*), deci textele spun
#   "card sau stick". Numele sda e scris in STARTUP_N, iar la pornire discurile isi pot schimba numele. Cu un singur disc
#   sd*, chiar sda, alegerea copiaza STARTUP_N ca pana acum. Cu mai multe discuri (MBT0412A, 04.12.2026: Hizqeel forum
#   683, airforce, AS162, AS364: „cannot be selected: multiple drives connected”, imaginile de pe card nu se mai puteau
#   porni din lista noastra, desi celelalte imagini le pornesc) locul se alege si el: cand nucleul locului rezolva
#   root=UUID= (initramfs-ul NewMB OE-Alliance, dovedit cu nucleuCuUuid, sau nucleul pornit acum cu /dev/.newMB-uuid) si
#   UUID-ul partitiei e unic, STARTUP primeste aceeasi linie cu root=UUID=<uuid> in loc de root=/dev/sdXN (_radacinaStabila,
#   _cuRadacina), deci radacina nu mai depinde de ordinea discurilor; altfel copia exacta, ca la celelalte imagini, iar
#   intrebarea de dinainte spune ce face omul daca nu porneste (AVERTISMENT_DISCURI). PARTUUID= nu se scrie: /init-ul
#   NewMB nu il stie si ar porni locul 1 din memorie. Nucleul (usb0.sdaK) il citeste tot incarcatorul, dupa numele lui;
#   cu mai multe discuri asta ramane nemasurat pe un receptor;
# - cu nucleu intern, sistemul poate sta pe o partitie USB ext4, in linuxrootfsN;
#   tinta si kernel trebuie sa numeasca aceeasi partitie interna;
# - root=UUID se rezolva fara cache si trebuie sa fie unic. Suportul UUID se dovedeste prin nucleul locului, nu printr-un
#   fisier din imaginea aleasa: e nucleul pornit acum (cu root=UUID sau /dev/.newMB-uuid), sau nucleul din partitia
#   locului contine initramfs-ul care pune /dev/.newMB-uuid (nucleuCuUuid; sloturile de pe disc ale altor imagini folosesc
#   nucleul comun din linuxkernel1, deci imaginea pornita din alt slot din memorie nu-l ruleaza);
# - alta forma se arata cu motivul, nu se alege;
# - partitiile cardului sau ale stickului se citesc de unde le-a montat deja sistemul; altfel se monteaza numai pentru
#   citit (ro,noload: fara reluarea jurnalului ext4) si se demonteaza imediat. Nu se scrie nimic pe ele;
# - STARTUP vechi ramane in STARTUP.hds-inainte; scrierea: STARTUP.hds-nou, fsync, rename (os.replace) peste STARTUP, sync, apoi
#   citit inapoi si comparat; la o nepotrivire se pune la loc cel vechi;
# - directorul scris este partitia de pornire dovedita in /proc/mounts sau
#   radacina flash expusa de kexec, cu initramfs si sabloane de pornire existente.
#
# Vu+ 4K cu kexec (pus de alta imagine; initramfs-ul STARTUP.cpio.gz din radacina flash):
# - in orice loc pornit, si de pe USB, initramfs-ul pune radacina flash intreaga la /boot (bind sau move), cu STARTUP,
#   STARTUP_N, STARTUP_RECOVERY si STARTUP.cpio.gz; /proc/cmdline incepe cu kexec=1, are kernel= si rootsubdir= din
#   STARTUP, iar root= e dispozitivul gasit (un root=UUID=... din STARTUP apare aici ca /dev/sdXN);
# - locurile din memorie: kernel=/linuxrootfsN/zImage root=/dev/mmcblk0pX rootsubdir=linuxrootfsN; Recovery (locul 0
#   in lista): kernel=/zImage ... rootsubdir=linuxrootfs0; locurile de pe USB sau HDD, N de la 4:
#   kernel=<model>/linuxrootfsN/zImage root=UUID=<uuid> rootsubdir=<model>/linuxrootfsN [rootwait=40], cu kernel=
#   socotit de la radacina partitiei din root=;
# - UUID=/PARTUUID= le cauta initramfs-ul cu blkid, deci un asemenea loc se alege si cu mai multe discuri puse; un
#   nucleu sau un disc negasit la pornire il duce inapoi in Recovery, nu il lasa fara imagine.
# Locul pornit se recunoaste dupa partitie (UUID-ul rezolvat), subdosar si nucleu, nu dupa textul din root=.
#
# Qviart DUAL 4K UHD (masina dagsmv200, MACHINEBUILD=dual OEM=dags in linia de comanda; 0.7.5): alta schema, NUMAI aici.
# - Incarcatorul porneste locul scris in PRIMUL OCTET al partitiei „flag” (mmcblk0p22 in blkdevparts): 0 = Android
#   (nucleul in partitia boot), 1-4 = Linux. bootargs.bin al producatorului are pentru fiecare loc K comanda lui
#   (bootcmd_enigmaK: nucleul din linuxkernelK, p26-p29) si linia de comanda (bootargs_enigmaK: root=rootfs (p30),
#   rootsubdir=linuxrootfsK). Imaginea OE-Alliance pentru acest model citeste locul de acum din acest octet si il scrie
#   la alegere (Tools/MultiBoot.py: DUAL_BOOT_FILE = /dev/block/by-name/flag, pack("B", loc)).
# - Lista se face din blkdevparts (nu din fisierele STARTUP): locurile 1-4 cu nucleu valid si sistem cu sbin/init in
#   rootfs/linuxrootfsK (aceeasi verificare ca la SF8008), plus Android (locul 0) cand partitia boot are un nucleu uImage
#   valid. Locul de acum se ia din linia de comanda (rootsubdir si kernel), ca la celelalte modele.
# - Alegerea scrie UN SINGUR OCTET (0-4) la inceputul partitiei flag, si nimic altceva: fara STARTUP, fara alte partitii.
#   Inainte: dispozitivul e chiar partitia flag din blkdevparts (si /dev/block/by-name/flag, daca exista, duce la ea),
#   e un dispozitiv bloc de 1 MiB in /proc/partitions; deschis fara O_CREAT si fara O_TRUNC; dupa: fsync, citit inapoi
#   si comparat; la o nepotrivire se pune la loc octetul vechi. „Nu” la intrebarea de repornire pune la loc octetul vechi.
#
# AX HD51 / Mut@nt HD51 si inruditele cu partitia boot FAT (0.7.5, darog69, asistenta 801539): GPT fara blkdevparts,
# p1 boot, p2 linuxkernel + p3 linuxrootfs = locul 1 (rootsubdir=linuxrootfs1), p4-p6 linuxkernel2-4 + p8 userdata =
# locurile 2-4 (rootsubdir=linuxrootfsK). Fisierele puse de clasa hdemmc OE-Alliance: STARTUP_LINUX_<loc>_BOXMODE_<mod>
# (mod 1 si 12 = doua impartiri ale memoriei video); imagini mai vechi pun STARTUP_<loc>. Ca in Tools/MultiBoot.py
# OE-Alliance: locul = parts[1], modul = parts[3] din rsplit("_", 3); alegerea copiaza fisierul locului peste STARTUP.
# Din fiecare loc se arata un singur fisier: cel cu modul din linia de comanda de acum (boxmode=N), altfel STARTUP_<loc>;
# un loc care are numai fisierul celuilalt mod nu se arata (alegerea lui ar schimba pe ascuns impartirea memoriei).
#
# Maxytec / Novaler Multibox 4K, SE si PRO (masinile multibox, multiboxse, multiboxpro; NOV0212A, 02.12.2026, MAHDI-DZ,
# asistenta 034682: „Repornește în altă imagine” arata 0 locuri): partitia bootoptions (FAT, montata la /boot) are de la
# producator STARTUP_LINUX_1..8, STARTUP_ANDROID*, STARTUP_RECOVERY, STARTUP_ONCE si bootmenu.conf, iar fiecare
# STARTUP_LINUX_<loc> are DOUA randuri: „bootcmd=setenv bootargs $(bootargs) $(bootargs_common); mmc read 0 0x1000000
# <sector> <numar>; bootm 0x1000000; run bootcmd_fallback” si „bootargs=root=/dev/mmcblk0p23 rootsubdir=linuxrootfs<loc>
# rootfstype=ext4 kernel=/dev/mmcblk0p19..22” (locurile 1-4 in userdata; 5 in e2tv, cu nucleul din linuxkernel1; 6-8 pe un
# disc USB, root=UUID=... rootwait, tot cu nucleul din linuxkernel1). blkdevparts nu e in fisier (il da bootargs-ul
# producatorului) si se ia din linia de comanda de acum. Forma se recunoaste dupa continut (citesteStartup), nu dupa
# model: locul e bun numai daca sectorul din „mmc read” e chiar inceputul partitiei din kernel= (linuxkernelK in
# blkdevparts) si numarul de sectoare incape in ea (verificaFastboot / _nucleuFastboot). Alegerea copiaza fisierul locului
# peste STARTUP, ca la celelalte scheme bootoptions. Recuperarea foloseste STARTUP_ONCE al producatorului;
# Android ramane o alegere persistenta din STARTUP_ANDROID, numai cand partitia boot are antetul Android.
#
# Citirea listei poate monta multe partitii, deci ecranul si pagina web o fac pe un fir separat. Alegerea verifica din nou
# numai locul ales (locuri(numai=...)), deci ramane scurta pe firul enigma2.
#
# Fisierul nu importa nimic din enigma2 la incarcare: probele de pe PC dau `radacina` (un receptor fals) si
# `monteaza` (montarea partitiilor).

import os
import json
import base64
import hashlib
import threading
import re
import stat
import struct
import subprocess
import zlib
import threading

_kexec_actualizare_lock = threading.Lock()

FISIER_STARTUP = "STARTUP"
RECOVERY = "STARTUP_RECOVERY"
O_DATA = "STARTUP_ONCE"
# Incarcatorul producatorului (BLD5, forum 948 #3651): pe receptoarele cu partitia bootoptions (Octagon SF8008, Amiko
# Viper 4K V10, Uclan Ustym 4K PRO si celelalte HiSilicon cu aceeasi forma) producatorul pune STARTUP_RECOVERY cu exact
# acest text (citit in rapoartele SF8008 si Ustym 4K PRO din 18.11.2026); cu el pornit, receptorul intra in meniul
# incarcatorului (USB Multiboot Image Upgrade). Drumul folosit si de managerii de pornire OE-Alliance pe aceste modele:
# STARTUP_RECOVERY copiat octet cu octet in STARTUP_ONCE (o singura pornire), STARTUP ramane neatins, deci pornirea
# urmatoare revine in imaginea de acum. Nu se scrie nimic altceva (bootargs, loader si celelalte partitii raman neatinse).
LOC_INCARCATOR = "incarcator"
FORMA_INCARCATOR = re.compile(br"^boot to recovery menu\r?\n?$")
FORMA_RECOVERY_FASTBOOT = re.compile(
	br"bootcmd=(?:setenv vfd_msg rcvy; *)?(?:setenv notee y; *)?"
	br"setenv bootargs \$\(bootargs_common\); *mmc read 0 (0x[0-9a-fA-F]+) (0x[0-9a-fA-F]+) "
	br"(0x[0-9a-fA-F]+); *bootm (0x[0-9a-fA-F]+)\r?\n?")
FORMA_ANDROID_FASTBOOT = re.compile(
	r"(?:setenv vfd_msg andr; *)?setenv bootargs \$\(bootargs\) \$\(bootargs_common\); *"
	r"run bootcmd_android; *run bootcmd_fallback")
LOC_RECOVERY = "0"
COPIE = "STARTUP.hds-inainte"
NOU = "STARTUP.hds-nou"
ABSENT = b"HDS-FARA-STARTUP\n"
MAXIM_STARTUP = 4096
UIMAGE_MAGIC = 0x27051956
TINTA_EMMC = re.compile(r"^boot emmcflash0\.linuxkernel([1-9])$")
# GigaBlue UHD Quad 4K Pro: opt locuri, tinta cu „:” (boot.bin al producatorului); AX HD51: locul 1 fara cifra
# (emmcflash0.linuxkernel, nucleul in linuxkernel, sistemul in linuxrootfs/linuxrootfs1)
TINTA_GPT_SUBDOSAR = re.compile(r"emmcflash0\.linuxkernel([1-9][0-9]?)?:?")
# STARTUP_<loc> si STARTUP_LINUX_<loc>_BOXMODE_<mod> (clasa hdemmc OE-Alliance, AX HD51)
NUME_STARTUP = re.compile(r"^STARTUP_([0-9]+)$", re.I)
NUME_STARTUP_MOD = re.compile(r"^STARTUP_LINUX_([0-9]+)_BOXMODE_([0-9]+)$", re.I)
# Maxytec / Novaler Multibox (vezi antetul): STARTUP_LINUX_<loc> fara mod, cu forma fastboot a producatorului
NUME_STARTUP_LINUX = re.compile(r"^STARTUP_LINUX_([0-9]+)$", re.I)
FORMA_FASTBOOT = re.compile(r"bootcmd=([ -~]*)\r?\nbootargs=([ -~]*)\r?\n?")
MMC_CITIRE = re.compile(r"\bmmc read 0 0x([0-9a-fA-F]{1,8}) 0x([0-9a-fA-F]{1,8}) 0x([0-9a-fA-F]{1,8}) *;")
TINTA_FASTBOOT = "fastboot"
RADACINA_MINIMA = 64 * 1024 * 1024   # o partitie de sistem mai mica nu poate tine o imagine
MOD_CMDLINE = re.compile(r"\bboxmode=([0-9]{1,3})\b")
TINTA_DISC = re.compile(r"^usb0\.sda([1-9][0-9]*)$")
PARTITIE_SDA = re.compile(r"^/dev/sda[1-9][0-9]*$")
PARTITIE_SCOASA = re.compile(r"^/dev/((?:sd[a-z]+|mmcblk[0-9]+p)[1-9][0-9]*)$")
UUID_DISC = re.compile(r"^UUID=([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})$")
# PARTUUID: GPT (ca un UUID) sau MBR (semnatura discului si numarul partitiei).
PARTUUID_DISC = re.compile(r"^PARTUUID=([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}|[0-9a-fA-F]{8}-[0-9a-fA-F]{2})$")
SUBDOSAR_DISC = re.compile(r"^linuxrootfs[1-9][0-9]*$")
# Kexec: si <model>/linuxrootfsN (locurile de pe USB sau HDD facute de alte imagini), un singur nivel, fara ..
SUBDOSAR_KEXEC = re.compile(r"^(?:[A-Za-z0-9_-]+/)?linuxrootfs[1-9][0-9]*$")
LINIE = re.compile(r"^boot (\S+) '([ -&(-~]*)'\n?$")
OPTIUNI_CITIRE = "ro,noload"
# Qviart DUAL 4K (schema „flag”, mai sus)
FLAG_PARTITIE = "flag"
FLAG_LEGATURA = "dev/block/by-name/flag"
FLAG_MARIME = 1024 * 1024
FLAG_LOCURI = (1, 2, 3, 4)
LOC_ANDROID = 0
ANDROID = "Android"
_flagVechi = []   # [(dispozitivul, octetul de dinainte)]: ultima alegere, pentru inapoi()


def _blocuri():
	"""Tools.BlockDevices (0.8.0, MNT1: caile din sysfs si pe nucleele vechi), si cand fisierul ruleaza singur (python3
	<fisier>.py) sau e incarcat fara pachetul Tools: fisierul din Tools de langa"""
	import sys
	m = sys.modules.get("hds_block_devices")
	if m is not None:
		return m
	try:
		from Tools import BlockDevices as m
		if hasattr(m, "sysBlockPath"):
			return m
	except ImportError:
		pass
	import importlib.util
	baza = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Tools", "BlockDevices")
	spec = importlib.util.spec_from_file_location("hds_block_devices", baza + (".py" if os.path.exists(baza + ".py") else ".pyc"))
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	sys.modules["hds_block_devices"] = m
	return m


def N_(text):
	"""Marcaj pentru xgettext (--keyword=N_): textul se traduce la folosire."""
	return text


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


TITLU = N_("Repornește în altă imagine")
NOTA = N_("Alegi imaginea și apeși OK: receptorul repornește în ea. Lista arată imaginile instalate în memoria "
	"receptorului.")
CAUT = N_("Caut imaginile instalate...")
RAND = N_("Locul %(loc)s: %(imagine)s")
RAND_ACUM = N_("Locul %(loc)s: %(imagine)s, pornită acum")
RAND_STRICAT = N_("Locul %(loc)s: %(imagine)s, nu poate porni")
RAND_STICK = N_("Pe card sau stick: %(imagine)s, pornită acum")
RAND_DISC = N_("Locul %(loc)s, pe card sau stick: %(imagine)s")
RAND_DISC_ACUM = N_("Locul %(loc)s, pe card sau stick: %(imagine)s, pornită acum")
RAND_DISC_STRICAT = N_("Locul %(loc)s, pe card sau stick: %(imagine)s, nu poate porni")
RAND_DISC_REFUZ = N_("Locul %(loc)s, pe card sau stick: %(imagine)s, nu se alege: %(motiv)s")
MOTIV_DISCURI = N_("mai multe discuri puse")
MOTIV_FORMA = N_("formă necunoscută")
MOTIV_PARTITIE = N_("partiția nu este prezentă sau UUID-ul nu este unic")
MOTIV_CITIRE = N_("nu pot citi partiția imaginii")
MOTIV_UUID = N_("suportul UUID al nucleului ales nu este dovedit")
# Locurile de pe un disc care nu e pus deloc (AS561, 06.12.2026, asistentele 460259 si 936993, Novaler Multibox 4K, DZ:
# "arata 7 locuri, sterge-le pe cele goale"; STARTUP_LINUX_6..12 cu root=UUID al unui disc USB scos). Din fabrica raman
# aratate, cu motivul (purtarea de pana acum: omul afla ca trebuie pus discul); cu setarea pornita (GALBEN in ecran,
# comutatorul din pagina web /power) nu mai apar, nici in web. Un UUID gasit pe doua discuri sau o partitie de alta
# forma raman aratate cu motivul.
BUTON_ASCUNDE_FARA_DISC = N_("Ascunde locurile fără disc")
BUTON_ARATA_FARA_DISC = N_("Arată locurile fără disc")
NOTA_DISC = N_("Alegi imaginea și apeși OK: receptorul repornește în ea. Lista arată imaginile din memoria receptorului "
	"și de pe card sau stick.")
NOTA_DISCURI = N_("Sunt mai multe discuri puse în receptor, iar la pornire numele lor se pot încurca. Scoate discurile de "
	"care nu ai nevoie: lista se actualizează singură.")
PE_STICK = N_("Imaginea de acum rulează de pe card sau stick, dar nu îi găsesc locul printre cele de pornire.")
NICIUNA = N_("Nu am găsit alte imagini instalate, nici în memorie, nici pe card sau stick.")
NOTA_O_DATA = N_("Altă imagine a cerut ca următoarea pornire să fie o singură dată în imaginea ei. Imaginea aleasă aici "
	"pornește la repornirea de după aceea.")
# Vu+ 4K cu kexec: pornirea a cazut pe alt loc decat cel din STARTUP (pornireCazuta, mai jos)
NOTA_CAZUT_DISC = N_("La ultima pornire, discul imaginii alese (locul %(loc)s) nu a fost găsit la timp, așa că receptorul a "
	"pornit imaginea din locul %(acum)s.")
NOTA_CAZUT_DOSAR = N_("La ultima pornire, dosarul imaginii alese (locul %(loc)s) lipsea, așa că receptorul a pornit imaginea "
	"din locul %(acum)s.")
NOTA_CAZUT_ALEGE = N_("O poți alege din nou din listă.")
NOTA_CAZUT_RECOVERY_USB = N_("La ultima pornire, un disc USB avea fișierul STARTUP_RECOVERY, deci receptorul a trecut pe "
	"locul %(acum)s. Scoate fișierul sau discul, apoi alege din nou imaginea.")
INTREBARE = N_("Receptorul repornește în imaginea %s. Continui?")
# MBT0412A: un loc de pe card sau stick ales cu mai multe discuri puse (randul are "discuri"); se pune dupa INTREBARE, pe
# receptor si in web
AVERTISMENT_DISCURI = N_("Dacă nu pornește, scoate celelalte discuri și repornește receptorul.")
BUTON = N_("Pornește")
DEJA = N_("Aceasta e imaginea pornită acum.")
PASTREAZA = N_("Keep this image selected")
PASTRATA = N_("This image remains selected. No restart is needed.")
REFUZ = N_("Imaginea din locul %s nu poate porni (lipsește nucleul sau sistemul), deci nu o aleg.")
REFUZ_DISCURI = N_("Sunt mai multe discuri puse în receptor, iar la pornire numele lor se pot încurca și receptorul n-ar "
	"mai porni. Scoate discurile de care nu ai nevoie, apoi alege din nou.")
REFUZ_FORMA = N_("Locul %s are o formă de pornire pe care nu o cunosc, deci nu îl aleg.")
REFUZ_MOTIV = N_("Locul %(loc)s nu se alege: %(motiv)s.")
NEGASIT = N_("Locul ales nu mai e în listă. Deschide din nou lista.")
EROARE = N_("Nu am putut scrie alegerea, deci receptorul rămâne în imaginea de acum.")
FARA_NUME = N_("Imagine fără nume")
RAND_INCARCATOR = N_("Pornește în încărcător")
INTREBARE_INCARCATOR = N_("Receptorul repornește o singură dată în încărcătorul producătorului (meniul în care se pun "
	"imagini de pe stick). Pornirea următoare revine singură în imaginea de acum. Continui?")
GATA_INCARCATOR = N_("Receptorul repornește în încărcător. Pornirea următoare revine în imaginea de acum.")
FARA_INCARCATOR = N_("Încărcătorul nu se poate porni de aici pe acest receptor.")
# MLB0912A, chkroot (Dinobot, Dreambox DM9x0, ET11000): imaginea de acum sta la radacina partitiei sistemelor, nu intr-un loc
RAND_RADACINA = N_("În memorie, fără loc: %(imagine)s, pornită acum")
RAND_REFUZ = N_("Locul %(loc)s: %(imagine)s, nu se alege: %(motiv)s")
MOTIV_RADACINA = N_("o imagine stă la rădăcina partiției și pornește mereu prima")
MOTIV_FARA_LOC1 = N_("partiția nu are locul 1, iar pornirea ar muta toate imaginile în el")
NOTA_RADACINA = N_("Imaginea pornită acum stă la rădăcina memoriei, nu într-un loc, iar receptorul o pornește mereu pe ea, "
	"oricare loc ai alege.")


def _log(text):
	print("[HdsPornireMultipla] %s" % text)


def _cale(radacina, rel):
	return os.path.join(radacina or "/", rel.lstrip("/"))


def _citeste(cale, maxim=65536):
	try:
		with open(cale, "rb") as f:
			return f.read(maxim)
	except (IOError, OSError):
		return None


def _text(cale, maxim=65536):
	d = _citeste(cale, maxim)
	return d.decode("utf-8", "replace") if d is not None else ""


# ------------------------------------------------------------------ linia de comanda si partitiile

def parametri(text):
	"""cheie=valoare din linia de comanda (prima aparitie castiga)."""
	p = {}
	for cuv in (text or "").split():
		k, semn, v = cuv.partition("=")
		if semn and k not in p:
			p[k] = v
	return p


def _mmcIntern(dispozitiv, radacina=None):
	return _blocuri().isInternalMmcPartition(dispozitiv, radacina)


def partitii(blkdevparts):
	"""blkdevparts=mmcblk0:1M(boot),...,-(userdata) -> ("mmcblk0", [(nume, marime_octeti sau None)])."""
	disc, semn, lista = (blkdevparts or "").partition(":")
	if not semn:
		return None, []
	rez = []
	for bucata in lista.split(","):
		m = re.match(r"^(-|\d+)([KMG]?)\(([A-Za-z0-9_]+)\)$", bucata.strip())
		if not m:
			return None, []
		if m.group(1) == "-":
			marime = None
		else:
			marime = int(m.group(1)) * {"": 1, "K": 1024, "M": 1024 * 1024, "G": 1024 * 1024 * 1024}[m.group(2)]
		rez.append((m.group(3), marime))
	return disc, rez


def dispozitivPartitie(blkdevparts, nume):
	"""(/dev/mmcblk0pN, marime) pentru partitia cu numele `nume`; (None, None) cand lipseste."""
	disc, lista = partitii(blkdevparts)
	for i, (n, marime) in enumerate(lista):
		if n == nume:
			return "/dev/%sp%d" % (disc, i + 1), marime
	return None, None


def linieComanda(radacina=None):
	return _text(_cale(radacina, "proc/cmdline"), 16384).strip()


def _stareGtMedia(radacina=None, numai=None):
	identitate = _text(_cale(radacina, "etc/hdsatelit-model"), 16384)
	if not re.search(r"(?m)^machinebuild=['\"]?(?:gtcombo|gtxcombo)['\"]?\s*$", identitate):
		return None
	from Components.HdsGtMediaBoot import stare
	return stare(radacina, numai) or {"locuri": [], "pe_stick": False, "eroare": False, "gtmedia": True}


def disponibil(radacina=None):
	"""Capacitatea receptorului: bootoptions sau pornire kexec deja instalata.
	Nu instaleaza si nu initializeaza pornirea multipla."""
	if _dreamBoot(radacina):
		return True
	gtmedia = _stareGtMedia(radacina)
	if gtmedia is not None:
		return bool(gtmedia["locuri"])
	if _baPrezent(radacina):
		return True
	if _dual(radacina):
		return True
	dev, _m = dispozitivPartitie(parametri(linieComanda(radacina)).get("blkdevparts", ""), "bootoptions")
	if dev or _dosarKexec(radacina) or os.path.exists(_cale(radacina, "dev/block/by-name/bootoptions")):
		return True
	# MLB0912A: chkroot (Dinobot u57/u571, Dreambox DM820/DM900/DM920, ET11000): partitia de pornire nemontata; lista o
	# monteaza numai pentru citit cand se deschide
	if chkrootBoot(radacina):
		return True
	boot = dosarBoot(radacina)
	if boot and any(_verificaNativ(citesteStartup(date), {}, radacina) for _n, _fisier, date in startupuri(boot, radacina)):
		return True
	# GigaBlue UHD Quad 4K Pro (0.7.5): partitia boot (FAT, STARTUP_1..8 ale producatorului) poate sta
	# nemontata; cu locurile numite in GPT (linuxkernel1 si userdata; la AX HD51 linuxkernel si linuxrootfs) lista o
	# monteaza la cerere (_deschideBoot)
	return bool(not boot and _gptSubdosare(radacina))


# ------------------------------------------------------------------ fisierele STARTUP

def citesteStartup(date):
	"""Octetii unui STARTUP_N -> {"tinta", "argumente", "p"} sau None cand nu are forma `boot TINTA '...'`."""
	if date is None or len(date) > MAXIM_STARTUP:
		return None
	try:
		text = date.decode("ascii")
	except UnicodeDecodeError:
		return None
	# Some bootloaders store the boot command inside a literal setenv assignment.
	outer = re.fullmatch(r'setenv STARTUP "(boot [^"\r\n]+)"\n?', text)
	if outer:
		text = outer.group(1)
	m = LINIE.match(text)
	mmc = None
	if m:
		tinta, argumente = m.group(1), m.group(2)
	elif re.fullmatch(r"[A-Za-z0-9_./:=,+ -]+\n?", text):
		# Incarcatorul kexec citeste direct parametrii din STARTUP.
		tinta, argumente = "", text.strip()
	else:
		# Maxytec / Novaler Multibox: „bootcmd=...” si „bootargs=...” (antetul); tinta e numai un semn (nu e a altei scheme)
		f = FORMA_FASTBOOT.fullmatch(text)
		if not f:
			return None
		citiri = MMC_CITIRE.findall(f.group(1))
		if len(citiri) == 1:
			mmc = tuple(int(x, 16) for x in citiri[0])
		tinta, argumente = TINTA_FASTBOOT, f.group(2).strip()
	chei = [c.split("=", 1)[0] for c in argumente.split() if "=" in c]
	sensibile = ("root", "kernel", "rootsubdir", "rootfstype", "blkdevparts",
		"userdataroot", "userdatasubdir", "initrd")
	repetate = any(chei.count(k) > 1 for k in sensibile)
	st = {"tinta": tinta, "argumente": argumente,
		"p": parametri(argumente), "repetate": repetate}
	if tinta == TINTA_FASTBOOT:
		st["forma"] = "fastboot"
		st["mmc"] = mmc      # (adresa, sectorul, numarul de sectoare) din singurul „mmc read”, sau None
	return st


def _subKexec(sub):
	"""linuxrootfs0 inseamna radacina flash insasi (Recovery)."""
	return "" if sub in ("", "linuxrootfs0") else sub


def _parametriKexec(st, radacina=None):
	"""Forma instalata de kexec, cu nucleul pastrat in dosarul imaginii -> (partitia din root=, subdosarul); None altfel.
	kernel= poate fi scris cu sau fara / la inceput; calea lui fata de radacina partitiei: _nucleuRelativ."""
	if not st or st["tinta"] or st.get("repetate"):
		return None
	p = st["p"]
	sub = _subKexec(p.get("rootsubdir", ""))
	nucleu = p.get("kernel", "")
	if not sub:
		if nucleu != "/zImage":
			return None
	elif not SUBDOSAR_KEXEC.fullmatch(sub) or nucleu.lstrip("/") != sub + "/zImage":
		return None
	if p.get("rootfstype", "ext4") != "ext4" or p.get("initrd", "/STARTUP.cpio.gz").lstrip("/") != "STARTUP.cpio.gz":
		return None
	ref = p.get("root", "")
	dev = ref if _mmcIntern(ref, radacina) else _radacinaDisc(ref, radacina)
	if not dev:
		return None
	return dev, sub


def _nucleuRelativ(st):
	"""kernel= din sablon, socotit de la radacina partitiei din root= (asa il citeste initramfs-ul)."""
	return st["p"].get("kernel", "").lstrip("/")


def _aceeasiPartitie(a, b, radacina=None):
	"""Doua referinte root= (/dev/..., UUID=..., PARTUUID=...) numesc aceeasi partitie."""
	if not a or not b:
		return False
	if a == b:
		return True
	da = a if _mmcIntern(a, radacina) else _radacinaDisc(a, radacina)
	db = b if _mmcIntern(b, radacina) else _radacinaDisc(b, radacina)
	return bool(da) and da == db


def _acumKexec(st, cmd, radacina=None):
	"""Sablonul descrie pornirea de acum: aceeasi partitie (initramfs-ul pune in linia de comanda dispozitivul gasit, nu
	UUID-ul scris in STARTUP), acelasi subdosar si, cand linia de comanda il are, acelasi nucleu."""
	p = st["p"]
	if _subKexec(p.get("rootsubdir", "")) != _subKexec(cmd.get("rootsubdir", "")):
		return False
	# Unele initramfs nu pastreaza kernel= in linia de comanda expusa imaginii.
	if cmd.get("kernel") and p.get("kernel", "").lstrip("/") != cmd["kernel"].lstrip("/"):
		return False
	return _aceeasiPartitie(p.get("root", ""), cmd.get("root", ""), radacina)


def _sabloane(dosar):
	"""STARTUP_<cifre>, apoi Recovery ca locul 0 (numai cand nu exista un STARTUP_0 adevarat): [(loc, fisier, octeti)]."""
	rez = startupuri(dosar)
	if not any(n == LOC_RECOVERY for n, _f, _d in rez):
		date = _citeste(os.path.join(dosar, RECOVERY), MAXIM_STARTUP + 1)
		if date is not None:
			rez.insert(0, (LOC_RECOVERY, RECOVERY, date))
	return rez


def _dosarKexec(radacina=None):
	"""Radacina flash expusa de incarcator la /boot, nu dosarul unui slot. Trebuie sa aiba initramfs-ul kexec si cel
	putin un sablon kexec bun. Dovada ca e chiar radacina pornirii de acum: kexec=1 in linia de comanda (initramfs-ul
	o rescrie mereu asa si pune mereu radacina flash la /boot), sau un sablon care descrie pornirea de acum, sau pornirea
	direct din flash."""
	cmd = parametri(linieComanda(radacina))
	sub_curent = bool(_subKexec(cmd.get("rootsubdir", "")))
	for rand in _text(_cale(radacina, "proc/mounts")).splitlines():
		c = rand.split()
		if (len(c) < 4 or c[1] not in ("/boot", "/") or c[2] != "ext4" or "rw" not in c[3].split(",") or
			not _mmcIntern(c[0], radacina)):
			continue
		if c[1] == "/" and sub_curent:
			continue
		dosar = _cale(radacina, c[1])
		initrd = os.path.join(dosar, "STARTUP.cpio.gz")
		if os.path.islink(initrd) or _citeste(initrd, 2) != b"\x1f\x8b":
			continue
		for _n, _fisier, date in _sabloane(dosar):
			st = citesteStartup(date)
			if _parametriKexec(st, radacina) and (_acumKexec(st, cmd, radacina) or
				(cmd.get("kexec") == "1" and c[1] == "/boot") or
				(not sub_curent and cmd.get("root") == c[0] and radacinaValida(_cale(radacina, "/")))):
				return dosar
	return None


def _nucleuKexec(cale, marime_partitie=None):
	"""Antet ARM zImage si lungimea declarata, fara a executa nucleul."""
	if os.path.islink(cale) or (marime_partitie is None and not os.path.isfile(cale)):
		return False
	antet = _citeste(cale, 48)
	if not antet or len(antet) < 48:
		return False
	magie, inceput, sfarsit = struct.unpack("<III", antet[36:48])
	marime = os.path.getsize(cale) if marime_partitie is None else marime_partitie
	return magie == 0x016f2818 and 0 < sfarsit - inceput <= marime


def verificaEmmc(st, cmd):
	"""Locul K din memorie, cu forma stiuta si aceleasi partitii ca acum -> (K, dispozitivul nucleului, marimea lui,
	dispozitivul radacinii, subdosarul); None altfel."""
	if not st or st.get("repetate"):
		return None
	m = TINTA_EMMC.match("boot " + st["tinta"])
	if not m:
		return None
	k = m.group(1)
	p = st["p"]
	blk = p.get("blkdevparts", "")
	if not blk or blk != cmd.get("blkdevparts"):
		return None
	nucleu, marime = dispozitivPartitie(blk, "linuxkernel" + k)
	rad, _m = dispozitivPartitie(blk, "userdata")
	if not nucleu or not rad or p.get("kernel") != nucleu or p.get("root") != rad:
		return None
	if p.get("rootsubdir") != "linuxrootfs" + k or p.get("rootfstype", "ext4") != "ext4":
		return None
	return k, nucleu, marime, rad, p["rootsubdir"]


def _partitieDupaDispozitiv(blkdevparts, dispozitiv):
	"""(nume, inceputul in octeti, marimea in octeti sau None) pentru /dev/<disc>pN din blkdevparts; None cand nu e acolo."""
	disc, lista = partitii(blkdevparts)
	m = re.fullmatch(r"/dev/%sp([1-9][0-9]*)" % re.escape(disc or "-"), dispozitiv or "")
	if not m or int(m.group(1)) > len(lista):
		return None
	inceput = 0
	for nume, marime in lista[:int(m.group(1)) - 1]:
		if marime is None:
			return None
		inceput += marime
	nume, marime = lista[int(m.group(1)) - 1]
	return nume, inceput, marime


def _nucleuFastboot(st, cmd):
	"""Forma Maxytec / Novaler (antetul): partitia din kernel= e linuxkernelK in blkdevparts-ul de acum, iar singurul
	„mmc read” din bootcmd citeste chiar de la inceputul ei cel mult cat are -> (dispozitivul, marimea, K); None altfel."""
	if not st or st.get("forma") != "fastboot" or st.get("repetate") or not st.get("mmc"):
		return None
	info = _partitieDupaDispozitiv(cmd.get("blkdevparts", ""), st["p"].get("kernel", ""))
	if not info or not re.fullmatch(r"linuxkernel[1-9]", info[0]) or info[2] is None:
		return None
	_adresa, sector, numar = st["mmc"]
	if sector * 512 != info[1] or numar <= 0 or numar * 512 > info[2]:
		return None
	# marimea data nucleului: cat citeste incarcatorul (numar de sectoare), nu toata partitia
	return st["p"]["kernel"], min(numar * 512, info[2]), info[0][len("linuxkernel"):]


def verificaFastboot(st, cmd, radacina=None):
	"""Locul Maxytec / Novaler cu sistemul in memorie: nucleul dupa _nucleuFastboot, root= o partitie interna din
	blkdevparts (nu un nucleu, nu una mai mica decat RADACINA_MINIMA: userdata la locurile 1-4, e2tv la 5), rootsubdir
	linuxrootfsN, ext4 -> (K, dispozitivul nucleului, marimea lui, dispozitivul radacinii, subdosarul); None altfel. Locurile
	cu root= pe disc (UUID) le face verificaDisc."""
	nucleu = _nucleuFastboot(st, cmd)
	if not nucleu:
		return None
	p = st["p"]
	if p.get("rootfstype", "ext4") != "ext4" or not SUBDOSAR_DISC.fullmatch(p.get("rootsubdir", "")):
		return None
	rad = p.get("root", "")
	info = _partitieDupaDispozitiv(cmd.get("blkdevparts", ""), rad)
	if not info or info[0].startswith("linuxkernel") or (info[2] is not None and info[2] < RADACINA_MINIMA):
		return None
	return nucleu[2], nucleu[0], nucleu[1], rad, p["rootsubdir"]


def _radacinaDisc(referinta, radacina=None):
	"""Partitia externa numita direct sau printr-un UUID sau PARTUUID unic, fara cache. Numele sdX de acum nu conteaza:
	UUID-ul si PARTUUID-ul raman aceleasi oricum s-ar numi discul la pornire."""
	if PARTITIE_SCOASA.fullmatch(referinta) and not _mmcIntern(referinta, radacina):
		return referinta
	m = UUID_DISC.fullmatch(referinta)
	cheie, fals = "UUID", "dev/uuid/"
	if not m:
		m = PARTUUID_DISC.fullmatch(referinta)
		cheie, fals = "PARTUUID", "dev/partuuid/"
	if not m:
		return ""
	valoare = m.group(1).lower()
	if radacina:
		# Receptorul fals nu ruleaza unelte pe discurile calculatorului.
		_de, part = discuriScoase(radacina)
		gasite = ["/dev/" + n for n in part
			if _text(_cale(radacina, fals + n)).strip().lower() == valoare]
	else:
		# Toate dispozitivele din /proc/partitions afara de vederile brute ale NAND-ului (romblock*, mtdblock*), ca
		# unicitatea sa se judece intre aceleasi dispozitive ca pana acum: blkid fara dispozitive citeste si capatul
		# romblock9 (ZGEMMA H8), unde driverul da I/O error la fiecare cautare.
		toate = _dispozitiveFaraNand()
		if not toate:
			return ""
		try:
			date = subprocess.check_output(["blkid", "-c", "/dev/null",
				"-t", cheie + "=" + valoare, "-o", "device"] + toate,
				stderr=subprocess.DEVNULL, timeout=5)
			gasite = date.decode("ascii").split()
		except (OSError, ValueError, subprocess.SubprocessError):
			return ""
	return gasite[0] if len(gasite) == 1 and PARTITIE_SCOASA.fullmatch(gasite[0]) and not _mmcIntern(gasite[0], radacina) else ""


def _dispozitiveFaraNand():
	"""/dev/<nume> pentru tot ce e in /proc/partitions, fara romblock* si mtdblock* (blkid le-ar citi capatul)."""
	rez = []
	for rand in _text("/proc/partitions").splitlines():
		c = rand.split()
		if len(c) == 4 and c[2].isdigit() and not re.match(r"^(?:romblock|mtdblock)[0-9]+$", c[3]):
			rez.append("/dev/" + c[3])
	return rez


def _uuidDovedit(st, cmd, radacina):
	"""Capacitatea apartine nucleului locului. Dovezile: (1) e chiar nucleul pornit acum, iar acum radacina e UUID= sau
	initramfs-ul lui a pus /dev/.newMB-uuid; (2) nucleul din partitia locului contine el insusi initramfs-ul care pune
	/dev/.newMB-uuid (nucleuCuUuid). A doua e pentru locurile de pe disc ale altor imagini, care folosesc toate nucleul
	comun din linuxkernel1, cand imaginea de acum ruleaza cu alt nucleu (Wlad, Amiko Viper 4K V10, asistenta 366732,
	13.11.2026: din slotul 3 toate cele 14 imagini de pe disc erau refuzate, desi pornesc). PARTUUID nu e dovedit pentru
	initramfs-ul locurilor din bootoptions (el cauta numai UUID-ul), deci un asemenea loc se arata, dar nu se alege."""
	p = st["p"]
	if PARTUUID_DISC.fullmatch(p.get("root", "")):
		return False
	if not UUID_DISC.fullmatch(p.get("root", "")):
		return True
	if p.get("kernel") == cmd.get("kernel") and (
		bool(UUID_DISC.fullmatch(cmd.get("root", ""))) or
		os.path.exists(_cale(radacina, "dev/.newMB-uuid"))):
		return True
	nucleu = p.get("kernel", "")
	# MBT0412A: si nucleul de pe card sau stick al formei usb0.sdaK (kernel= e chiar partitia din tinta)
	if not PARTITIE_NUCLEU.fullmatch(nucleu) and not (nucleu and nucleu == _nucleuTinta(st)):
		return False
	return nucleuCuUuid(_cale(radacina, nucleu), _marimePartitie(nucleu, radacina))


def _uuidUnic(dev, radacina=None):
	"""UUID-ul sistemului de fisiere de pe partitia externa `dev` (litere mici), numai cand nicio alta partitie nu il are
	(partitiile clonate au acelasi UUID, iar /init-ul NewMB refuza atunci pornirea); "" altfel. Numai citire (blkid)."""
	if not PARTITIE_SCOASA.fullmatch(dev or ""):
		return ""
	if radacina:
		uuid = _text(_cale(radacina, "dev/uuid/" + dev[5:])).strip().lower()
	else:
		try:
			uuid = subprocess.check_output(["blkid", "-c", "/dev/null", "-s", "UUID", "-o", "value", dev],
				stderr=subprocess.DEVNULL, timeout=5).decode("ascii").strip().lower()
		except (OSError, ValueError, subprocess.SubprocessError):
			return ""
	if not UUID_DISC.fullmatch("UUID=" + uuid):
		return ""
	return uuid if _radacinaDisc("UUID=" + uuid, radacina) == dev else ""


def _radacinaStabila(cmd, nucleu, marime, dev, radacina=None):
	"""MBT0412A: "UUID=<uuid>" pentru un loc scris cu numele sdXN (sau mmcblkNpM), cand se dovedeste ca nucleul locului il
	gaseste dupa UUID oricum s-ar numi discurile la pornire: UUID-ul partitiei e unic (_uuidUnic), iar nucleul e cel pornit
	acum cu radacina UUID= sau cu /dev/.newMB-uuid, ori contine el insusi initramfs-ul NewMB (nucleuCuUuid). "" altfel:
	atunci alegerea copiaza STARTUP_N exact, ca celelalte imagini."""
	uuid = _uuidUnic(dev, radacina)
	if not uuid or not nucleu:
		# in jurnal: de ce alegerea a copiat STARTUP_N cu numele discului (blkid fara raspuns, UUID clonat sau lipsa)
		_log("mai multe discuri, %s: fara UUID unic, deci copia exacta a locului" % dev)
		return ""
	acum = nucleu == cmd.get("kernel") and (bool(UUID_DISC.fullmatch(cmd.get("root", ""))) or
		os.path.exists(_cale(radacina, "dev/.newMB-uuid")))
	if not acum and not nucleuCuUuid(_cale(radacina, nucleu), marime):
		_log("mai multe discuri, %s: nucleul %s nu dovedeste root=UUID=, deci copia exacta a locului" % (dev, nucleu))
		return ""
	return "UUID=" + uuid


# root= ca parametru intreg: la inceput, dupa spatiu, dupa ghilimeaua formei `boot TINTA '...'` sau dupa „bootargs=”
# (Maxytec / Novaler); nu prinde userdataroot=
_ROOT_IN_STARTUP = re.compile(r"(?<![^ '=])root=([^ '\r\n]+)")


def _cuRadacina(date, ref):
	"""Octetii STARTUP_N cu root= schimbat in `ref`, restul octet cu octet la fel; None cand root= nu apare exact o data sau
	cand fisierul nou nu se citeste ca acelasi loc (aceeasi tinta, aceiasi parametri afara de root=)."""
	try:
		text = date.decode("ascii")
	except (AttributeError, UnicodeDecodeError):
		return None
	gasite = list(_ROOT_IN_STARTUP.finditer(text))
	if len(gasite) != 1:
		return None
	m = gasite[0]
	nou = (text[:m.start(1)] + ref + text[m.end(1):]).encode("ascii")
	vechi, st = citesteStartup(date), citesteStartup(nou)
	if not vechi or not st or vechi.get("repetate") or st.get("repetate") or st["tinta"] != vechi["tinta"]:
		return None
	if st["p"].get("root") != ref:
		return None
	fara = lambda p: dict((k, v) for k, v in p.items() if k != "root")
	if fara(st["p"]) != fara(vechi["p"]):
		return None
	return nou


def verificaDisc(st, cmd, radacina=None, cuUuid=True):
	"""Nucleu USB separat sau nucleu intern cu sistem USB in linuxrootfsN.
	Intoarce (nucleu, radacina); fara rootwait sau cu alte partitii, None. `cuUuid=False`: numai forma, fara dovada
	suportului UUID (ca un loc gol cu forma stiuta sa nu se arate, oricare ar fi nucleul pornit acum)."""
	if not st or st.get("repetate"):
		return None
	p = st["p"]
	if st.get("forma") == "fastboot":
		# Maxytec / Novaler: nucleul intern (linuxkernelK, _nucleuFastboot) si sistemul pe disc in linuxrootfsN
		if p.get("rootfstype", "ext4") != "ext4" or "rootwait" not in st["argumente"].split():
			return None
		nucleu = _nucleuFastboot(st, cmd)
		rad = _radacinaDisc(p.get("root", ""), radacina)
		if not nucleu or not rad or not SUBDOSAR_DISC.fullmatch(p.get("rootsubdir", "")):
			return None
		return (nucleu[0], rad) if not cuUuid or _uuidDovedit(st, cmd, radacina) else None
	blk = p.get("blkdevparts", "")
	if not blk or blk != cmd.get("blkdevparts"):
		return None
	if p.get("rootfstype", "ext4") != "ext4" or "rootwait" not in st["argumente"].split():
		return None
	emmc = TINTA_EMMC.fullmatch("boot " + st["tinta"])
	if emmc:
		nucleu, _m = dispozitivPartitie(blk, "linuxkernel" + emmc.group(1))
		rad = _radacinaDisc(p.get("root", ""), radacina)
		if (not nucleu or not nucleu.startswith("/dev/mmcblk0p") or
			p.get("kernel") != nucleu or not rad):
			return None
		if not SUBDOSAR_DISC.fullmatch(p.get("rootsubdir", "")):
			return None
		if p.get("userdataroot", p["root"]) != p["root"]:
			return None
		return (nucleu, rad) if not cuUuid or _uuidDovedit(st, cmd, radacina) else None
	m = TINTA_DISC.match(st["tinta"])
	if not m:
		return None
	nucleu = "/dev/sda" + m.group(1)
	rad = p.get("root", "")
	# MBT0412A: si root=UUID= (scris de alta imagine, ori de noi la o alegere cu mai multe discuri): partitia gasita dupa
	# UUID (unic), cu nucleul locului dovedit (_uuidDovedit; AS437 a vazut ca forma accepta pana acum numai /dev/sdaM)
	cu_uuid = bool(UUID_DISC.fullmatch(rad))
	if cu_uuid:
		rad = _radacinaDisc(rad, radacina)
	if p.get("kernel") != nucleu or not rad or (not cu_uuid and not PARTITIE_SDA.match(rad)) or rad == nucleu:
		return None
	if "rootsubdir" in p:
		return None
	date = p.get("userdataroot")
	if date is not None and not PARTITIE_SDA.match(date) and not UUID_DISC.fullmatch(date):
		return None
	if cu_uuid and cuUuid and not _uuidDovedit(st, cmd, radacina):
		return None
	return nucleu, rad


def discuriScoase(radacina=None):
	"""Din /proc/partitions, care arata numai discurile cu suport: ([discurile sd*], {partitie: marime in octeti}). Intra si
	partitiile mmcblkNpM ale cardurilor vazute ca mmc (N >= 1), pentru locurile cu alta forma."""
	discuri, partitii_ = [], {}
	for rand in _text(_cale(radacina, "proc/partitions")).splitlines():
		c = rand.split()
		if len(c) != 4 or not c[2].isdigit():
			continue
		if re.match(r"^sd[a-z]+$", c[3]):
			discuri.append(c[3])
		elif PARTITIE_SCOASA.match("/dev/" + c[3]) and not _mmcIntern("/dev/" + c[3], radacina):
			partitii_[c[3]] = int(c[2]) * 1024
	return sorted(discuri), partitii_


def semnDiscuri(radacina=None):
	"""Ce discuri sunt puse acum: lista se reface cand se schimba."""
	return tuple(discuriScoase(radacina)[0])


def nucleuValid(cale, marime_partitie):
	"""Antetul uImage al nucleului: magia, CRC-ul antetului, marimea care incape in partitie."""
	antet = _citeste(cale, 64)
	if not antet or len(antet) < 64:
		return False
	magie, hcrc, _t, marime = struct.unpack(">IIII", antet[:16])
	if magie != UIMAGE_MAGIC or marime <= 0:
		return False
	if zlib.crc32(antet[:4] + b"\0\0\0\0" + antet[8:]) & 0xffffffff != hcrc:
		return False
	return marime_partitie is None or marime + 64 <= marime_partitie


# Dovada suportului UUID in nucleul unui loc (nu in cel pornit acum). Initramfs-ul de pornire multipla din OE-Alliance
# (/init: resolve_root_device pentru root=UUID=, apoi mark_new_multiboot cu `touch /dev/.newMB-uuid`) sta in nucleu:
# uImage -> zImage -> Image comprimat gzip -> in Image arhiva cpio newc (comprimata gzip sau nu). Masurat pe kernel.bin
# Amiko Viper 4K al nostru (0.7.3): Image 14,6 MB, initramfs gzip de 3,6 MB cu 596 de fisiere. Acelasi semn il crede
# deja codul pentru nucleul pornit acum, iar managerul altei imagini scrie sloturile UUID numai dupa el. Semnul se cauta
# NUMAI in fisierul init al unei arhive cpio, fluxurile trebuie sa fie intregi (gzip cu CRC bun), iar orice eroare
# inseamna „nedovedit”. Alt fel de comprimare (xz, lzo, lz4) ramane nedovedit: locul se arata, dar nu se alege.
PARTITIE_NUCLEU = re.compile(r"^/dev/mmcblk0p[1-9][0-9]*$")
SEMN_UUID = b"/dev/.newMB-uuid"
NUCLEU_MAXIM = 32 * 1024 * 1024
DECOMPRIMAT_MAXIM = 64 * 1024 * 1024
INCERCARI_GZIP = 64
INCERCARI_CPIO = 256
INTRARI_CPIO = 100000
_nucleeUuid = {}   # (cale, hcrc, dcrc, marime) -> True/False; alegerea reverifica fara sa mai decomprime


def _gzipuri(buf, maxim=DECOMPRIMAT_MAXIM, incercari=INCERCARI_GZIP):
	"""Fluxurile gzip intregi din `buf` (fiecare cel mult `maxim` octeti decomprimat), in ordine. Un inceput fals sau un
	flux taiat (fara sfarsit sau cu CRC gresit) se sare."""
	vedere = memoryview(buf)
	i, n = 0, 0
	while n < incercari:
		i = buf.find(b"\x1f\x8b\x08", i)
		if i < 0:
			return
		n += 1
		d = zlib.decompressobj(16 + zlib.MAX_WBITS)
		try:
			iesire = d.decompress(vedere[i:], maxim)
		except zlib.error:
			iesire = None
		if iesire is not None and d.eof:
			yield iesire
			i = len(buf) - len(d.unused_data)
		else:
			i += 3


def _initCuSemn(buf):
	"""Exista in `buf` o arhiva cpio newc al carei fisier init (obisnuit) contine SEMN_UUID?"""
	i, n = 0, 0
	while n < INCERCARI_CPIO:
		i = buf.find(b"070701", i)
		if i < 0:
			return False
		n += 1
		j = i
		for _k in range(INTRARI_CPIO):
			antet = buf[j:j + 110]
			if len(antet) < 110 or antet[:6] != b"070701" or not re.fullmatch(rb"[0-9A-Fa-f]{104}", antet[6:]):
				break
			mod, marime, nume_lung = int(antet[14:22], 16), int(antet[54:62], 16), int(antet[94:102], 16)
			if nume_lung < 1 or j + 110 + nume_lung > len(buf):
				break
			nume = buf[j + 110:j + 110 + nume_lung - 1]
			inceput = (j + 110 + nume_lung + 3) & ~3
			if inceput + marime > len(buf):
				break
			if nume == b"TRAILER!!!":
				break
			if nume.lstrip(b"./") == b"init" and mod & 0o170000 == 0o100000 and SEMN_UUID in buf[inceput:inceput + marime]:
				return True
			j = (inceput + marime + 3) & ~3
		i += 6
	return False


def _initramfsCuSemn(continut):
	"""Continutul unui uImage (fara antet): Image necomprimat, zImage cu Image gzip, initramfs gzip sau necomprimat."""
	if _initCuSemn(continut):
		return True
	for imagine in _gzipuri(continut):
		if _initCuSemn(imagine):
			return True
		for arhiva in _gzipuri(imagine):
			if _initCuSemn(arhiva):
				return True
	return False


def nucleuCuUuid(cale, marime_partitie):
	"""Nucleul uImage din `cale` (antet si CRC-ul datelor bune, cat incape in partitie) are initramfs-ul de pornire
	multipla care rezolva root=UUID= si pune /dev/.newMB-uuid. Rezultatul se tine minte dupa antet (CRC-urile si
	marimea), deci a doua intrebare (alegerea, pe firul enigma2) citeste numai cei 64 de octeti ai antetului."""
	if not marime_partitie or not nucleuValid(cale, marime_partitie):
		return False
	antet = _citeste(cale, 64)
	_magie, hcrc, _t, marime, _inc, _intr, dcrc = struct.unpack(">7I", antet[:28])
	if marime > NUCLEU_MAXIM:
		return False
	cheie = (cale, hcrc, dcrc, marime)
	if cheie in _nucleeUuid:
		return _nucleeUuid[cheie]
	date = _citeste(cale, 64 + marime)
	if not date or len(date) != 64 + marime:
		return False
	rez = False
	continut = date[64:]   # o singura copie (7-8 MB pe receptor)
	del date
	if zlib.crc32(continut) & 0xffffffff == dcrc:
		try:
			rez = _initramfsCuSemn(continut)
		except (MemoryError, ValueError, zlib.error) as e:
			_log("nucleul %s: %r" % (cale, e))
	_nucleeUuid[cheie] = rez
	_log("nucleul %s: suportul UUID %s" % (cale, "dovedit (initramfs cu /dev/.newMB-uuid)" if rez else "nedovedit"))
	return rez


def radacinaValida(dosar):
	return os.path.lexists(os.path.join(dosar, "sbin", "init"))


def _cheiValori(text):
	d = {}
	for rand in text.splitlines():
		k, semn, v = rand.partition("=")
		if semn and k.strip() not in d:
			d[k.strip()] = v.strip()
	return d


def _versiuneOpkg(dosar, versiune_imagine=""):
	# Status-ul arata pachetele instalate; fisierele control pot fi ramase vechi.
	text = _text(os.path.join(dosar, "var", "lib", "opkg", "status"), 8 * 1024 * 1024)
	pachete = {}
	for strofa in re.split(r"\r?\n\s*\r?\n", text):
		campuri = {}
		for rand in strofa.splitlines():
			k, semn, v = rand.partition(":")
			if semn and not rand.startswith((" ", "\t")):
				campuri[k.lower()] = v.strip()
		nume = campuri.get("package", "")
		stare = campuri.get("status", "").split()
		if nume not in ("enigma2-hdsatelit", "enigma2") or "installed" not in stare:
			continue
		v = campuri.get("version", "").split(":")[-1]
		m = re.fullmatch(r"([0-9]{1,3}(?:\.[0-9]{1,3}){2,3})(?:[+-].*)?", v)
		if m:
			pachete[nume] = m.group(1)
	# Pachetul generic poate avea versiunea interfetei, diferita de a imaginii.
	return pachete.get("enigma2-hdsatelit") or versiune_imagine or pachete.get("enigma2", "")


def numeImagine(dosar):
	"""Numele si versiunea imaginii dintr-o radacina (etc/image-version, etc/issue): "HD Satelit 0.6.18"."""
	iv = _cheiValori(_text(os.path.join(dosar, "etc", "image-version")))
	info = _cheiValori(_text(os.path.join(dosar, "usr", "lib", "enigma.info")))
	info.update(_cheiValori(_text(os.path.join(dosar, "usr", "lib", "enigma.conf"))))
	info = {k: v.strip("\"'") for k, v in info.items()}
	nume = (info.get("displaydistro") or info.get("distro") or
		iv.get("imagename") or iv.get("distro") or iv.get("creator") or "")
	versiune = info.get("imgversion") or iv.get("imageversion", "")
	if info.get("imgrevision"):
		versiune = "%s.%s" % (versiune, info["imgrevision"])
	if "".join(nume.lower().split()) == "hdsatelit":
		try:
			from Components.HdsJurnalVersiuni import versiune_din_build
		except ImportError:
			from HdsJurnalVersiuni import versiune_din_build
		# Pachetele si image-version se schimba la actualizare; metadatele bazei nu.
		versiune_fisier = versiune_din_build(iv.get("version", ""))
		for cheie in ("imageversion", "version"):
			v = iv.get(cheie, "")
			if not versiune_fisier and re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", v):
				versiune_fisier = v
		nume = "HD Satelit"
		versiune = _versiuneOpkg(dosar, versiune_fisier) or _cheiValori(
			_text(os.path.join(dosar, "etc", "hdsatelit-model"))).get("version", "") or versiune
	if not versiune and re.match(r"^\d+(\.\d+)+$", iv.get("version", "")):
		versiune = iv["version"]
	if not nume:
		rand = _text(os.path.join(dosar, "etc", "issue"), 4096).strip().splitlines()
		nume = re.sub(r"\\[a-zA-Z]|%[a-z]", "", rand[0] if rand else "").strip()
	nume = re.sub(r"[^\w .,:()+-]", "", nume, flags=re.UNICODE).strip()[:40]
	if versiune and versiune not in nume:
		nume = "%s %s" % (nume, versiune[:20])
	return nume.strip() or _(FARA_NUME)


def _partitieNume(nume, radacina=None, cuBlkid=True):
	"""Partitia interna cu numele GPT cerut. Un nume repetat nu se foloseste. `cuBlkid=False`: numai sysfs (PARTNAME),
	fara blkid (capacitatea de la pornirea interfetei, pe firul principal)."""
	gasite = []
	# 0.8.0 (MNT1): si pe sysfs-ul vechi, fara /sys/class/block (partitiile sub disc in /sys/block)
	B = _blocuri()
	dosar, vechi = _cale(radacina, "sys/class/block"), _cale(radacina, "sys/block")
	try:
		partitii_ = B.sysBlockNames(None, None, dosar, vechi)
	except OSError:
		partitii_ = []
	emmc = sorted(part for part in partitii_ if _mmcIntern("/dev/" + part, radacina))
	for part in emmc:
		if _cheiValori(_text(B.sysBlockPath(part, None, dosar, vechi) + "/uevent")).get("PARTNAME") == nume:
			gasite.append("/dev/" + part)
	# Numai partitiile eMMC, date explicit: blkid fara dispozitive citeste si capatul romblock9 pe NAND (ZGEMMA H8:
	# 3 randuri I/O error si ~0,5 s pe firul principal la fiecare cautare, 4 cautari la pornirea interfetei).
	if not gasite and not radacina and emmc and cuBlkid:
		try:
			date = subprocess.check_output(["blkid", "-c", "/dev/null", "-t",
				"PARTLABEL=" + nume, "-o", "device"] + ["/dev/" + p for p in emmc],
				stderr=subprocess.DEVNULL, timeout=5)
			gasite = [dev for dev in date.decode("ascii").split()
				if _mmcIntern(dev, radacina)]
		except (OSError, ValueError, subprocess.SubprocessError):
			pass
	return gasite[0] if len(gasite) == 1 else ""


def _dispozitivBoot(radacina=None):
	dev, _m = dispozitivPartitie(parametri(linieComanda(radacina)).get("blkdevparts", ""), "bootoptions")
	if dev:
		return dev
	if os.path.exists(_cale(radacina, "dev/block/by-name/bootoptions")):
		return "/dev/block/by-name/bootoptions"
	# MLB0912A: chkroot (others / mmcblk0boot1) inaintea numelui GPT „boot”: pe Dinobot „boot” e incarcatorul (1 MiB, nu FAT)
	chk = chkrootBoot(radacina)
	if chk:
		return chk
	return _partitieNume("boot", radacina)


def _marimePartitie(dispozitiv, radacina=None):
	"""Marimea in octeti a partitiei /dev/<nume> din /proc/partitions, sau None."""
	for rand in _text(_cale(radacina, "proc/partitions")).splitlines():
		c = rand.split()
		if len(c) == 4 and c[3] == dispozitiv[5:] and c[2].isdigit():
			return int(c[2]) * 1024
	return None


def _gptSubdosare(radacina=None):
	"""Schema GigaBlue UHD Quad 4K Pro: fara blkdevparts in linia de comanda, cu partitiile GPT boot, linuxkernel1 si
	userdata (nucleele in linuxkernelK, sistemele in userdata/linuxrootfsK). AX HD51: locul 1 in linuxkernel si
	linuxrootfs (fara cifra), locurile 2-4 in linuxkernel2-4 si userdata."""
	if parametri(linieComanda(radacina)).get("blkdevparts"):
		return False
	primul = _partitieNume("linuxkernel1", radacina) or (
		_partitieNume("linuxkernel", radacina) and _partitieNume("linuxrootfs", radacina))
	separate = _partitieNume("kernel1", radacina) and _partitieNume("rootfs1", radacina)
	return bool(_partitieNume("boot", radacina) and ((primul and _partitieNume("userdata", radacina)) or separate))


def verificaGptSubdosar(st, cmd, radacina=None):
	"""Locul K al schemei GigaBlue UHD Quad 4K Pro (boot.bin din initrd_gbquad4kpro_20260508r0 al producatorului, si
	linia de comanda a unui Quad 4K Pro real): `boot emmcflash0.linuxkernelK: 'root=/dev/mmcblk0p13
	rootsubdir=linuxrootfsK kernel=/dev/mmcblk0p<K+3> rootwait rw ...'`, cu „:” dupa tinta si fara blkdevparts. Nucleul
	si radacina se verifica dupa numele GPT (linuxkernelK, userdata), nu dupa numere. -> (K, nucleu, marime, radacina,
	subdosar) sau None.
	AX HD51 (clasa hdemmc OE-Alliance): locul 1 e `boot emmcflash0.linuxkernel 'root=/dev/mmcblk0p3
	rootsubdir=linuxrootfs1 kernel=/dev/mmcblk0p2 ...'`, deci tinta fara cifra = locul 1, cu nucleul in partitia GPT
	linuxkernel si sistemul in partitia GPT linuxrootfs (nu in userdata)."""
	if not st or st.get("repetate"):
		return None
	p = st["p"]
	if p.get("blkdevparts") or cmd.get("blkdevparts"):
		return None
	m = TINTA_GPT_SUBDOSAR.fullmatch(st["tinta"])
	if not m or p.get("rootfstype", "ext4") != "ext4":
		return None
	k = m.group(1) or "1"
	if p.get("rootsubdir") != "linuxrootfs" + k:
		return None
	if m.group(1):
		nucleu, rad = _partitieNume("linuxkernel" + k, radacina), _partitieNume("userdata", radacina)
	else:
		nucleu, rad = _partitieNume("linuxkernel", radacina), _partitieNume("linuxrootfs", radacina)
	if not nucleu or not rad or p.get("kernel") != nucleu or p.get("root") != rad:
		return None
	marime = _marimePartitie(nucleu, radacina)
	return (k, nucleu, marime, rad, p["rootsubdir"]) if marime else None


def locGptPornit(cmdline, radacina=None):
	"""Read-only confirmation of the running subdirectory slot against unique GPT partition names."""
	campuri = [v.split("=", 1) for v in (cmdline or "").split() if "=" in v]
	if any(sum(k == c for k, _v in campuri) > 1 for c in ("root", "kernel", "rootsubdir", "rootfstype", "kexec")):
		return None
	p = dict(campuri)
	if p.get("kexec") == "1" or p.get("blkdevparts"):
		return None
	m = re.fullmatch(r"linuxrootfs([1-8])", p.get("rootsubdir", ""))
	if not m:
		return None
	k = m.group(1)
	for tinta in (["emmcflash0.linuxkernel" + k + ":", "emmcflash0.linuxkernel"] if k == "1" else
			["emmcflash0.linuxkernel" + k + ":"]):
		loc = verificaGptSubdosar({"tinta": tinta, "p": p}, p, radacina or "/")
		if loc:
			return loc
	return None


# ------------------------------------------------------------------ chkroot (MLB0912A, 09.12.2026)
# Amiko Viper 4K V20/V30/V40, Protek 4K X2 si celelalte placi Dinobot u57/u571 (AS819, asistenta 590023: pe V40 meniul
# lipsea), Dreambox DM820/DM900/DM920 si Galaxy Innovations ET11000. Schema OE-Alliance „chkrootmb”: incarcatorul
# producatorului porneste MEREU acelasi nucleu (Dinobot: partitia „kernel”, p9), iar initramfs-ul din nucleu
# (initramfs-chkroot / chkroot-multiboot) alege sistemul:
# - partitia de pornire e vfat: pe Dinobot partitia numita „others” (sau „startup”) in blkdevparts / GPT, cu eticheta
#   CHKROOT (pe V40 p11, 166 MB; pe V20 fara memorie ramasa ea poate lipsi de tot, deci se cere in /proc/partitions si cu
#   sectorul de pornire FAT); „other2” si Dreambox DM820/DM7080/DM900/DM920, ET11000 (si inruditele) folosesc partitia
#   hardware mmcblk0boot1 a memoriei eMMC (initramfs-ul ii pune force_ro=0 la fiecare pornire);
# - STARTUP_N are numai parametri, fara „boot TINTA”: `kernel=/dev/mmcblk0p9 root=/dev/mmcblk0p10 rootsubdir=linuxrootfsN`
#   (asistenta 590023). initramfs-ul citeste din STARTUP numai root=, rootsubdir=, rootfstype=; kernel= nu conteaza;
# - pornirea: cu rootsubdir in STARTUP si fara dosarul linuxrootfs1, MUTA singur radacina partitiei in linuxrootfs1; cu o
#   imagine la radacina partitiei (sbin/ldconfig acolo) o porneste pe ea, oricare ar fi STARTUP; altfel porneste
#   rootsubdir daca are sbin/ldconfig, altfel primul linuxrootfs1..20 bun, si scrie in STARTUP fisierul locului pornit;
# - /proc/cmdline ramane cel al incarcatorului (root=/dev/mmcblk0p10, fara rootsubdir): locul de acum se vede NUMAI din
#   /proc/self/mountinfo, campul „root” al montarii lui / (/linuxrootfsN), cum il pune initramfs-ul cu mount --bind.
# Alegerea: STARTUP_N copiat octet cu octet peste STARTUP, ca la celelalte scheme; nimic altceva. Un loc bun = dosarul
# lui are etc, sbin/ldconfig (ce cauta initramfs-ul) si sbin/init. Cu imaginea de acum la radacina partitiei si cu
# linuxrootfs1 deja acolo, initramfs-ul ar porni-o tot pe ea: celelalte locuri se arata cu motivul, fara alegere.
CHKROOT_NUME = ("others", "startup")
CHKROOT_BOOT1 = "/dev/mmcblk0boot1"
CHKROOT_BOOT1_RO = "sys/block/mmcblk0boot1/force_ro"
# masinile la care initramfs-ul OE-A cauta STARTUP pe mmcblk0boot1 (selectorul OE-A: modelul dm820|dm7080|dm900|dm920,
# boxtype beyonwizu4|et11000|sf4008); numele noastre de masina in /etc/hdsatelit-model
CHKROOT_BOOT1_MASINI = ("dm820", "dm7080", "dm900", "dm920", "et1x000", "et11000", "beyonwizu4", "sf4008")
CHKROOT_SUBDOSAR = re.compile(r"^linuxrootfs([1-9][0-9]?)$")
CHKROOT_VALID = ("sbin/ldconfig", "sbin/init")
FEL_CHKROOT = "chkroot"
SECTOR_FAT = 512


def _inPartitii(dispozitiv, radacina=None):
	"""Dispozitivul /dev/<nume> apare in /proc/partitions (nu doar numit in blkdevparts)."""
	nume = (dispozitiv or "")[5:]
	return bool(nume) and any(len(c) == 4 and c[3] == nume and c[2].isdigit()
		for c in (rand.split() for rand in _text(_cale(radacina, "proc/partitions")).splitlines()))


def _sectorFat(cale):
	"""Primul sector e al unui sistem de fisiere FAT (semnatura 55 AA si FAT12/16/32 in antet). Numai citire, 512 octeti."""
	d = _citeste(cale, SECTOR_FAT)
	if not d or len(d) < SECTOR_FAT or d[510:512] != b"\x55\xaa":
		return False
	return d[54:59] in (b"FAT12", b"FAT16", b"FAT  ") or d[82:87] == b"FAT32"


def _masiniReceptor(radacina=None):
	"""Numele receptorului: machine= si machinebuild= din /etc/hdsatelit-model, /proc/stb/info/model si boxtype."""
	reguli = _cheiValori(_text(_cale(radacina, "etc/hdsatelit-model")))
	nume = {reguli.get("machine", ""), reguli.get("machinebuild", "")}
	for rel in ("proc/stb/info/model", "proc/stb/info/boxtype"):
		nume.update(_text(_cale(radacina, rel), 256).split())
	return set(n.strip().lower() for n in nume if n.strip())


def chkrootBoot(radacina=None):
	"""Dispozitivul partitiei de pornire chkroot (vezi mai sus) sau "": others/startup (blkdevparts sau PARTNAME din sysfs),
	other2 sau masinile cu mmcblk0boot1. Numai /proc, sysfs si primul sector: nimic montat, fara blkid (ruleaza si la
	pornirea interfetei). Niciodata cand pornirea e kexec."""
	cmd = parametri(linieComanda(radacina))
	if cmd.get("kexec") == "1":
		return ""
	for nume in CHKROOT_NUME:
		dev, _m = dispozitivPartitie(cmd.get("blkdevparts", ""), nume)
		dev = dev or _partitieNume(nume, radacina, cuBlkid=False)
		if dev and _inPartitii(dev, radacina) and _sectorFat(_cale(radacina, dev)):
			return dev
	boot1 = bool(_partitieNume("other2", radacina, cuBlkid=False)) or bool(_masiniReceptor(radacina) & set(CHKROOT_BOOT1_MASINI))
	if boot1 and _inPartitii(CHKROOT_BOOT1, radacina) and _sectorFat(_cale(radacina, CHKROOT_BOOT1)):
		return CHKROOT_BOOT1
	return ""


def _radacinaChkroot(ref, radacina=None):
	"""Partitia din root= a unui STARTUP_N chkroot: interna (mmcblk0pN din /proc/partitions, cel putin RADACINA_MINIMA, nu
	partitia de pornire) sau de pe disc NUMAI cu UUID= (unic, fara cache): initramfs-ul sare mutarea in linuxrootfs1 numai
	la UUID=, iar PARTUUID= nu-l stie mount-ul lui; "" altfel."""
	if _mmcIntern(ref, radacina):
		marime = _marimePartitie(ref, radacina)
		if not marime or marime < RADACINA_MINIMA or ref == chkrootBoot(radacina):
			return ""
		return ref
	return _radacinaDisc(ref, radacina) if UUID_DISC.fullmatch(ref or "") else ""


def verificaChkroot(st, cmd, radacina=None):
	"""Locul K al schemei chkroot -> (K, nucleul, None, radacina, linuxrootfsK); None altfel. Numai pe un receptor cu
	partitia de pornire chkroot (chkrootBoot), numai forma cu parametri goi (fara „boot TINTA”, fara bootcmd), root=
	partitia sistemelor, rootsubdir=linuxrootfsK, ext4. kernel= (pe care initramfs-ul nu il foloseste) poate lipsi; cand
	e, trebuie sa fie o partitie interna (nu calea unui zImage, ca la kexec). Nucleul e cel comun, pornit acum, deci nu
	se verifica antetul lui."""
	if not st or st.get("repetate") or st["tinta"] or st.get("forma"):
		return None
	p = st["p"]
	m = CHKROOT_SUBDOSAR.fullmatch(p.get("rootsubdir", ""))
	if not m or p.get("rootfstype", "ext4") != "ext4" or "initrd" in p:
		return None
	nucleu = p.get("kernel", "")
	if nucleu and not (PARTITIE_NUCLEU.fullmatch(nucleu) and _mmcIntern(nucleu, radacina)):
		return None
	if not chkrootBoot(radacina):
		return None
	rad = _radacinaChkroot(p.get("root", ""), radacina)
	if not rad or rad == nucleu:
		return None
	if not nucleu:
		nucleu, _m = dispozitivPartitie(cmd.get("blkdevparts", ""), "kernel")
		nucleu = nucleu or ""
	return m.group(1), nucleu, None, rad, p["rootsubdir"]


def montareRadacina(radacina=None):
	"""(dispozitivul, campul root) al montarii lui / din /proc/self/mountinfo: ("/dev/mmcblk0p10", "/linuxrootfs1") cand
	initramfs-ul chkroot a pornit un loc, ("/dev/mmcblk0p10", "/") cand imaginea sta la radacina partitiei; ("", "")
	cand nu se poate citi. Dupa switch_root mountinfo incepe cu radacina initiala („rootfs”, sub cea reala): se ia ULTIMA
	montare pe /, fara rootfs (recenzia MLB0912A; asa arata mountinfo pe ZGEMMA H8, tot cu initramfs)."""
	gasit = ("", "")
	for rand in _text(_cale(radacina, "proc/self/mountinfo")).splitlines():
		parti = rand.split(" - ", 1)
		if len(parti) != 2:
			continue
		a, b = parti[0].split(), parti[1].split()
		if len(a) >= 5 and len(b) >= 2 and a[4] == "/" and b[0] != "rootfs":
			gasit = (b[1], a[3].replace("\\040", " "))
	return gasit


def _verificaNativ(st, cmd, radacina=None):
	"""Schema bootoptions existenta, kernelN/rootfsN numite in GPT, linuxkernelK cu userdata/linuxrootfsK numite in
	GPT (GigaBlue UHD Quad 4K Pro) sau chkroot (MLB0912A, mai sus)."""
	emmc = verificaEmmc(st, cmd)
	if emmc:
		return emmc
	chk = verificaChkroot(st, cmd, radacina)
	if chk:
		return chk
	gpt = verificaGptSubdosar(st, cmd, radacina)
	if gpt:
		return gpt
	fastboot = verificaFastboot(st, cmd, radacina)
	if fastboot:
		return fastboot
	if not st or st.get("repetate") or st["p"].get("rootsubdir"):
		return None
	m = re.fullmatch(r"emmcflash0\.kernel([1-9][0-9]*):?", st["tinta"])
	if not m or st["p"].get("rootfstype", "ext4") != "ext4":
		return None
	n = m.group(1)
	nucleu, rad = _partitieNume("kernel" + n, radacina), _partitieNume("rootfs" + n, radacina)
	if not nucleu or not rad or st["p"].get("root") != rad or st["p"].get("kernel", nucleu) != nucleu:
		return None
	marime = _marimePartitie(nucleu, radacina)
	return (n, nucleu, marime, rad, "") if marime else None


def dosarBoot(radacina=None):
	"""Punctul de montare al partitiei bootoptions din /proc/mounts (vfat, rw), cu radacina; None cand nu e montata."""
	dream = _dreamBoot(radacina)
	if dream:
		return dream
	dev = _dispozitivBoot(radacina)
	if not dev:
		return None
	tinta = os.path.realpath(_cale(radacina, dev))
	for rand in _text(_cale(radacina, "proc/mounts")).splitlines():
		c = rand.split()
		if len(c) < 4 or c[2] != "vfat" or "rw" not in c[3].split(","):
			continue
		if c[0] == dev or os.path.realpath(_cale(radacina, c[0])) == tinta:
			return _cale(radacina, c[1])
	return None


def _monteazaReal(dispozitiv, fel, optiuni=None):
	"""Montare intr-un dosar din /tmp -> (dosar, demonteaza) sau (None, None). Fara optiuni, montarea simpla (o a doua
	montare a lui p16 cu -o ro da EBUSY pe nucleul 4.4, cand p16 e deja montat)."""
	import tempfile
	d = tempfile.mkdtemp(prefix="hds-pornire-", dir="/tmp")
	cerere = ["mount", "-t", fel] + (["-o", optiuni] if optiuni else []) + [dispozitiv, d]
	try:
		cod = subprocess.call(cerere, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
	except OSError:
		cod = -1
	if cod != 0:
		os.rmdir(d)
		return None, None

	def demonteaza():
		subprocess.call(["umount", d], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
		try:
			os.rmdir(d)
		except OSError:
			pass
	return d, demonteaza


def _boot1Scriere(radacina=None):
	"""mmcblk0boot1 (chkroot pe Dreambox DM9x0, ET11000): force_ro trebuie sa fie 0 ca partitia sa se poata scrie. Il pune
	initramfs-ul la fiecare pornire; daca a ramas 1, il punem si noi la 0, cum face schema. True cand se poate scrie."""
	cale = _cale(radacina, CHKROOT_BOOT1_RO)
	if _text(cale, 16).strip() == "0":
		return True
	try:
		with open(cale, "w") as f:
			f.write("0\n")
	except (IOError, OSError) as e:
		_log("mmcblk0boot1 force_ro: %r" % (e,))
		return False
	return _text(cale, 16).strip() == "0"


def _deschideBoot(radacina, monteaza, numaiCitire=False):
	"""(dosarul bootoptions, demonteaza sau None); (None, None) cand nu se poate dovedi. `numaiCitire`: lista; partitia
	chkroot (nemontata de sistem) se monteaza atunci ro, ca citirea listei sa nu scrie nimic pe ea (vfat montat rw isi
	marcheaza sectorul de pornire)."""
	d = dosarBoot(radacina) or _dosarKexec(radacina)
	if d:
		return d, None
	chk = chkrootBoot(radacina)
	if chk:
		if chk == CHKROOT_BOOT1 and not numaiCitire and not _boot1Scriere(radacina):
			return None, None
		if radacina and monteaza is None:
			return None, None
		dispozitiv = _cale(radacina, chk) if radacina else chk
		return (monteaza or _monteazaReal)(dispozitiv, "vfat", "ro" if numaiCitire else None)
	if radacina:
		return None, None
	dev = _dispozitivBoot()
	if not dev:
		return None, None
	return (monteaza or _monteazaReal)(dev, "vfat")


def modPornire(radacina=None):
	"""Modul memoriei din linia de comanda de acum (hd51_4.boxmode=N pe AX HD51) sau "" cand nu e."""
	m = MOD_CMDLINE.search(linieComanda(radacina))
	return str(int(m.group(1))) if m else ""


def startupuri(dosar, radacina=None):
	"""[(N, numele fisierului, octetii)], un fisier pentru fiecare loc N, in ordinea numerelor: STARTUP_<N> sau
	STARTUP_LINUX_<N>_BOXMODE_<mod> (AX HD51). Cu fisiere pe moduri: cel cu modul din linia de comanda de acum
	(fara boxmode in linia de comanda: modul 1, cel din fabrica); altfel STARTUP_<N>; un loc numai cu alt mod nu intra.
	STARTUP_LINUX_<N> fara mod (Maxytec / Novaler Multibox, vezi antetul) numai pentru un loc fara cele doua de mai sus.
	STARTUP_RECOVERY, STARTUP_ONCE, STARTUP_ANDROID si numele cu DISABLE nu sunt locuri."""
	try:
		nume = os.listdir(dosar)
	except OSError:
		return []
	mod = None
	simple, pe_mod, linux, cu_mod = {}, {}, {}, set()
	for n in nume:
		if "DISABLE" in n.upper():
			continue
		m = NUME_STARTUP.match(n)
		if m:
			simple.setdefault(str(int(m.group(1))), n)
			continue
		m = NUME_STARTUP_MOD.match(n)
		if m:
			cu_mod.add(str(int(m.group(1))))
			if mod is None:
				mod = modPornire(radacina) or "1"
			if str(int(m.group(2))) == mod:
				pe_mod.setdefault(str(int(m.group(1))), n)
			continue
		m = NUME_STARTUP_LINUX.match(n)
		if m:
			linux.setdefault(str(int(m.group(1))), n)
	# un loc cu fisiere pe moduri (AX HD51) nu ia STARTUP_LINUX_<N> fara mod: locul numai cu alt mod ramane ascuns
	for loc in cu_mod:
		linux.pop(loc, None)
	rez = []
	for loc in set(simple) | set(pe_mod) | set(linux):
		n = pe_mod.get(loc) or simple.get(loc) or linux[loc]
		date = _citeste(os.path.join(dosar, n), MAXIM_STARTUP + 1)
		if date is not None:
			rez.append((loc, n, date))
	rez.sort(key=lambda x: int(x[0]))
	return rez


# ------------------------------------------------------------------ locul pornit acum, fata de STARTUP_N
# Unealta altei imagini poate lasa in STARTUP o pereche amestecata: nucleul unui loc si sistemul altuia (Octagon SF8008 cu
# 11 locuri pe stick, rapoartele pornirii 761249 si 486541: tinta usb0.sda3 si kernel=/dev/sda3 ale lui STARTUP_6 cu
# root=/dev/sda10 al lui STARTUP_9; alege() de aici copiaza STARTUP_N octet cu octet). Cand nucleul celuilalt loc poate
# porni imaginea noastra, scrierea imaginii in locul de acum ar pune nucleul nostru peste nucleul celuilalt loc.
# startupuriCitite citeste NUMAI fisierele STARTUP_N, din partitia de pornire montata (ro sau rw) sau montata acum numai
# pentru citit (ro) si demontata imediat; nu scrie nimic si nu cheama locuri() (aceea monteaza partitiile locurilor si scrie
# jurnalul listei). locPornit spune, numai din date, din ce loc sunt nucleul si sistemul de acum.

def _dosarBootMontat(radacina=None):
	"""Punctul de montare al partitiei de pornire (vfat), montata rw sau ro; None cand nu e montata."""
	dream = _dreamBoot(radacina)
	if dream:
		return dream
	dev = _dispozitivBoot(radacina)
	if not dev:
		return None
	tinta = os.path.realpath(_cale(radacina, dev))
	for rand in _text(_cale(radacina, "proc/mounts")).splitlines():
		c = rand.split()
		if len(c) < 3 or c[2] != "vfat":
			continue
		if c[0] == dev or os.path.realpath(_cale(radacina, c[0])) == tinta:
			return _cale(radacina, c[1].replace("\\040", " "))
	return None


def startupuriCitite(radacina=None, monteaza=None):
	"""[(N, numele fisierului, octetii)] STARTUP_N de pe partitia de pornire (startupuri), NUMAI citite; None cand partitia
	nu se poate citi. Nemontata: montata cu ro (`monteaza(dispozitiv, "vfat", "ro")`) si demontata imediat."""
	boot, demonteaza = _dosarBootMontat(radacina), None
	if not boot:
		if radacina:
			return None
		dev = _dispozitivBoot()
		if not dev:
			return None
		boot, demonteaza = (monteaza or _monteazaReal)(dev, "vfat", "ro")
		if not boot:
			return None
	try:
		try:
			os.listdir(boot)
		except OSError:
			return None
		return startupuri(boot, radacina)
	finally:
		if demonteaza:
			demonteaza()


def _nucleuTinta(st):
	"""Partitia din care incarcatorul ia nucleul unui loc de pe stick (tinta usb0.sdaK -> /dev/sdaK); "" la alte tinte."""
	m = TINTA_DISC.match(st["tinta"])
	return "/dev/sda" + m.group(1) if m else ""


def locPornit(cmd, fisiere, radacina=None):
	"""Din ce loc sunt nucleul si sistemul pornite acum. `cmd`: parametrii liniei de comanda (parametri()), `fisiere`:
	startupuriCitite(). -> {"nucleu": [N, ...] locurile care folosesc partitia din kernel= (prin tinta usb0.sdaK sau prin
	kernel=), "sistem": [N, ...] locurile cu acelasi root= si rootsubdir=, "loc": locul pornit sau "" (toate locurile care
	pomenesc nucleul sau sistemul de acum au chiar perechea de acum, fara alta tinta), "amestec": True cand nucleul e al
	unui singur loc, sistemul al altui singur loc, "fara_forma": [N, ...] cele sarite}. Sfarsitul de rand Windows si spatiile de
	la coada nu conteaza aici (se cauta numai nucleul si sistemul); STARTUP_N cu chei repetate sau fara forma `boot TINTA '...'` se sar si se
	numesc in fara_forma."""
	nucleu_acum, rad_acum, sub_acum = cmd.get("kernel", ""), cmd.get("root", ""), cmd.get("rootsubdir", "")
	nucleu, sistem, perechi, fara_forma = [], [], [], []
	for n, _nume, date in fisiere or ():
		st = citesteStartup((date or b"").replace(b"\r", b"").rstrip() + b"\n")
		if not st or st.get("repetate"):
			fara_forma.append(n)
			continue
		p, incarcat = st["p"], _nucleuTinta(st)
		are_nucleu = bool(nucleu_acum) and nucleu_acum in (p.get("kernel"), incarcat)
		# MBT0412A: pornit cu root=UUID= (alegerea cu mai multe discuri) dintr-un STARTUP_N scris cu numele discului:
		# aceeasi partitie (blkid, numai citire), nu acelasi text
		radacina_loc = p.get("root", "")
		acelasi = radacina_loc == rad_acum or (bool(radacina_loc) and
			bool(re.match(r"^(?:PART)?UUID=", rad_acum) or re.match(r"^(?:PART)?UUID=", radacina_loc)) and
			_aceeasiPartitie(radacina_loc, rad_acum, radacina))
		are_sistem = bool(rad_acum) and acelasi and p.get("rootsubdir", "") == sub_acum
		if are_nucleu:
			nucleu.append(n)
		if are_sistem:
			sistem.append(n)
		if are_nucleu and are_sistem and p.get("kernel") == nucleu_acum and incarcat in ("", nucleu_acum):
			perechi.append(n)
	bun = bool(perechi) and set(nucleu) == set(perechi) and set(sistem) == set(perechi)
	return {"nucleu": nucleu, "sistem": sistem, "loc": perechi[0] if bun else "",
		"amestec": not bun and len(nucleu) == 1 and len(sistem) == 1 and nucleu != sistem, "fara_forma": fara_forma}


# ------------------------------------------------------------------ lista locurilor

def _montateInfo(text, radacina, sub):
	"""{dispozitiv: dosarul} din /proc/self/mountinfo: numai montarile care arata toata partitia (campul root e "/").
	0.7.7 (UPD, Wlad, forum 948 #2639, Viper 4K V10): din 0.7.5 /media/hdd, /media/usb.. sunt montari bind (c03fa5342,
	Harddisk.bindName), nu legaturi. Pornit dintr-un loc de pe disc (root=UUID, rootsubdir=linuxrootfsN), discul imaginii
	pornite e montat numai ca / (subdosarul locului), iar /media/hdd devine un bind al lui /: in /proc/mounts apare tot ca
	/dev/sdc1, dar arata numai linuxrootfsN. Luat drept partitia intreaga, toate locurile de pe disc erau socotite goale
	si ascunse ("Multiboot nu mai vede stickul"). Un asemenea bind se sare, iar partitia se monteaza ca pana in 0.7.4."""
	rez = {}
	for rand in text.splitlines():
		parti = rand.split(" - ", 1)
		if len(parti) != 2:
			continue
		a, b = parti[0].split(), parti[1].split()
		if len(a) < 5 or len(b) < 2 or b[0] != "ext4":
			continue
		punct = a[4].replace("\\040", " ")
		if a[3] != "/" or (punct == "/" and sub):
			continue
		if b[1] not in rez:
			rez[b[1]] = _cale(radacina, punct)
	return rez


def _montate(radacina):
	"""{dispozitiv: dosarul} din /proc/self/mountinfo (numai montarile partitiei intregi, _montateInfo) sau, fara el, din
	/proc/mounts, cu radacina."""
	rez = {}
	sub = parametri(linieComanda(radacina)).get("rootsubdir", "") not in ("", "linuxrootfs0")
	info = _text(_cale(radacina, "proc/self/mountinfo"))
	if info.strip():
		return _montateInfo(info, radacina, sub)
	for rand in _text(_cale(radacina, "proc/mounts")).splitlines():
		c = rand.split()
		if len(c) < 4 or c[2] != "ext4" or (c[1] == "/" and sub):
			continue
		if c[0] not in rez:
			rez[c[0]] = _cale(radacina, c[1].replace("\\040", " "))
	return rez


def _dispozitiveMontate(radacina):
	"""Toate dispozitivele din /proc/mounts, si cel al radacinii / cand ea e numai un subdosar al partitiei."""
	return set(rand.split()[0] for rand in _text(_cale(radacina, "proc/mounts")).splitlines() if rand.split())


def _deschideDisc(dispozitiv, montate, radacina, monteaza, oriunde=()):
	"""Dosarul unei partitii de pe card sau stick: de unde a montat-o sistemul sau montata acum numai pentru citit ->
	(dosar, demonteaza sau None); (None, None) cand nu se poate monta. O partitie deja montata altundeva (de exemplu
	radacina / a imaginii pornite de pe USB, care e doar subdosarul ei) se monteaza simplu, fara optiuni: o a doua
	montare ro a unei partitii montate rw da EBUSY pe nucleele 4.x."""
	if dispozitiv in montate:
		return montate[dispozitiv], None
	optiuni = None if dispozitiv in oriunde else OPTIUNI_CITIRE
	return (monteaza or _monteazaReal)(_cale(radacina, dispozitiv) if radacina else dispozitiv, "ext4", optiuni)


def _rand(n, nume_fisier, date, imagine, acum=False, alegere=False, strica=False, motiv=""):
	return {"loc": n, "fel": "stick", "imagine": imagine, "acum": acum, "alegere": alegere, "strica": strica, "motiv": motiv,
		"fisier": nume_fisier, "date": date}


def sablonFabrica(n):
	"""(tinta, radacina) din sablonul fabricii pentru locul de pe card sau stick `n`, sau None. Fabrica pune pe receptor
	STARTUP_5 si mai departe cu cate doua partitii pe loc, nucleul si radacina: 5 -> sda1/sda2, 6 -> sda3/sda4,
	7 -> sda5/sda6 ... 24 -> sda39/sda40 (AS388, ustym4kpro 0.8.0: sabloanele 7-24 din 05.11.2025 aratau ca imagini fara
	nume pe un card cu o singura partitie NTFS). Un loc cu partitiile lui prezente se citeste ca orice alt loc."""
	try:
		k = int(n)
	except (TypeError, ValueError):
		return None
	if not 5 <= k <= 99:
		return None
	return ("usb0.sda%d" % (2 * k - 9), "/dev/sda%d" % (2 * k - 8))


def setareAscundeFaraDisc():
	"""Setarea "Ascunde locurile fara disc" (config.misc.hds_pornire_ascunde_fara_disc, Nu din fabrica)."""
	from Components.config import config, ConfigYesNo
	if not hasattr(config.misc, "hds_pornire_ascunde_fara_disc"):
		config.misc.hds_pornire_ascunde_fara_disc = ConfigYesNo(default=False)
	return config.misc.hds_pornire_ascunde_fara_disc


def ascundeFaraDisc():
	"""Setarea de mai sus; False cand configul enigma2 lipseste (probele de pe PC, uneltele din linia de comanda)."""
	try:
		return bool(setareAscundeFaraDisc().value)
	except Exception:
		return False


def schimbaAscundeFaraDisc(valoare):
	"""Pune setarea (ecranul cu GALBEN, pagina web /power) si o salveaza in settings. -> valoarea noua."""
	s = setareAscundeFaraDisc()
	s.value = bool(valoare)
	s.save()
	from Components.config import configfile
	configfile.save()
	print("[HdsPornireMultipla] ascunde locurile fara disc: %s" % s.value)
	return s.value


def _discLipsa(ref, partitii_, radacina=None):
	"""Discul locului nu e pus deloc: partitia /dev/sdXN (sau a cardului) numita direct lipseste din /proc/partitions, sau
	niciun dispozitiv nu are UUID-ul / PARTUUID-ul din root=. Doua discuri cu acelasi UUID sau o citire cazuta: False."""
	if PARTITIE_SCOASA.fullmatch(ref or ""):
		return ref[5:] not in partitii_
	m = UUID_DISC.fullmatch(ref or "")
	cheie, fals = "UUID", "dev/uuid/"
	if not m:
		m = PARTUUID_DISC.fullmatch(ref or "")
		cheie, fals = "PARTUUID", "dev/partuuid/"
	if not m:
		return False
	valoare = m.group(1).lower()
	if radacina:
		_de, part = discuriScoase(radacina)
		return not any(_text(_cale(radacina, fals + x)).strip().lower() == valoare for x in part)
	toate = _dispozitiveFaraNand()
	if not toate:
		return True
	try:
		iesire = subprocess.run(["blkid", "-c", "/dev/null", "-t", cheie + "=" + valoare, "-o", "device"] + toate,
			stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5)
	except (OSError, ValueError, subprocess.SubprocessError):
		return False
	# blkid: 0 = gasit, 2 = niciun dispozitiv cu eticheta ceruta; altceva (o eroare) lasa locul aratat
	return iesire.returncode == 2 and not iesire.stdout.strip()


def _locDisc(n, nume_fisier, date, st, cmd, discuri, partitii_, montate, radacina, monteaza, oriunde=None, ascunse=None):
	"""Randul unui loc care nu e din memorie (card, stick sau o forma necunoscuta); None cand locul e gol sau discul lui nu
	e pus (STARTUP_5 si STARTUP_6 ale fabricii stau pe orice receptor, si fara disc). `ascunse`: {loc: de ce nu apare},
	pentru jurnalul listei (_jurnalLista)."""
	if ascunse is None:
		ascunse = {}
	p = st["p"] if st else {}
	ref = p.get("root", "")
	dev = _radacinaDisc(ref, radacina)
	curent = cmd.get("root", "")
	aceeasi = bool(ref) and (ref == curent or bool(dev) and dev == _radacinaDisc(curent, radacina))
	if (st and not st.get("repetate") and aceeasi and
		p.get("kernel") == cmd.get("kernel") and
		p.get("rootsubdir") == cmd.get("rootsubdir")):
		return _rand(n, nume_fisier, date, numeImagine(_cale(radacina, "/")), acum=True)
	# Numai sabloanele goale ale fabricii pot lipsi fara explicatie (SDV0312A: si 7..24, nu numai 5 si 6).
	sablon = sablonFabrica(n)
	fabrica = (st and sablon == (st["tinta"], ref) and "rootsubdir" not in p and
		bool(verificaDisc(st, cmd, radacina)))
	if not dev or dev[5:] not in partitii_:
		if fabrica:
			ascunse[n] = {"de_ce": "sablonul fabricii, fara disc", "partitia": dev or ref}
			return None
		if ascundeFaraDisc() and _discLipsa(ref, partitii_, radacina):
			ascunse[n] = {"de_ce": "discul locului nu e pus (setarea Ascunde locurile fara disc)", "partitia": dev or ref}
			return None
		return _rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_PARTITIE)
	sub = p.get("rootsubdir", "")
	if sub and not SUBDOSAR_DISC.fullmatch(sub):
		return _rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_FORMA)
	if oriunde is None:
		oriunde = _dispozitiveMontate(radacina)
	dosar, demonteaza = _deschideDisc(dev, montate, radacina, monteaza, oriunde)
	if not dosar:
		return _rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_CITIRE)
	try:
		sistem = os.path.join(dosar, sub) if sub else dosar
		# Subdosarul nu trebuie sa iasa din partitia montata printr-o legatura.
		baza, real = os.path.realpath(dosar), os.path.realpath(sistem)
		if real != baza and not real.startswith(baza + os.sep):
			return _rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_FORMA)
		# Intai numai forma: un loc gol cu forma stiuta nu se arata, chiar daca suportul UUID al nucleului lui nu e inca
		# dovedit (din slotul 3 al lui Wlad, locurile goale 19..28 apareau ca „Imagine fara nume”).
		forma = verificaDisc(st, cmd, radacina, cuUuid=False)
		if forma and forma[1] != dev:
			return _rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_PARTITIE)
		if not os.path.isdir(os.path.join(sistem, "etc")):
			if forma:
				try:
					are = any(x.startswith("linuxrootfs") for x in os.listdir(dosar))
				except OSError:
					are = False
				ascunse[n] = {"de_ce": "gol: fara etc", "partitia": dev, "dosar": dosar, "sistem": sistem,
					"montata": dev in montate, "are_linuxrootfs": are}
				return None
			return _rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_FORMA)
		imagine = numeImagine(sistem)
		if forma and not _uuidDovedit(st, cmd, radacina):
			forma = None
		if not forma:
			motiv = MOTIV_UUID if st and not _uuidDovedit(st, cmd, radacina) else MOTIV_FORMA
			return _rand(n, nume_fisier, date, imagine, motiv=motiv)
		nucleu, _rad = forma
		marime = partitii_.get(nucleu[5:])
		if nucleu.startswith("/dev/mmcblk0p") and st.get("forma") == "fastboot":
			marime = (_nucleuFastboot(st, cmd) or (nucleu, None, ""))[1]
		elif nucleu.startswith("/dev/mmcblk0p"):
			_m, marime = dispozitivPartitie(p["blkdevparts"], st["tinta"].split(".")[1])
		bun = radacinaValida(sistem) and nucleuValid(_cale(radacina, nucleu), marime)
		if not nucleu.startswith("/dev/mmcblk0p") and nucleu[5:] not in partitii_:
			bun = False
		# UUID nu depinde de ordinea discurilor. Numele sd* da, ca la forma veche.
		unul = bool(UUID_DISC.fullmatch(ref)) or discuri == ["sda"] and dev.startswith("/dev/sda")
		# MBT0412A: cu mai multe discuri (sau cu un singur disc care nu e sda) locul scris cu nume se alege si el, ca la
		# celelalte imagini; alege() scrie root=UUID= cand nucleul locului il stie (_radacinaStabila), altfel copia exacta,
		# iar intrebarea primeste AVERTISMENT_DISCURI. Numai nucleul si marimea lui raman in rand, pentru alege().
		rand = _rand(n, nume_fisier, date, imagine, alegere=bool(bun), strica=not bun)
		rand["radacina"] = dev
		if bun and not unul:
			rand["discuri"] = True
			rand["nucleu"], rand["marime_nucleu"] = nucleu, marime
		return rand
	finally:
		if demonteaza:
			demonteaza()


def _inPartitie(baza, cale):
	"""`cale` ramane in partitia montata la `baza` si dupa legaturi (fara .. si fara legaturi spre afara)."""
	baza, real = os.path.realpath(baza), os.path.realpath(cale)
	return real == baza or real.startswith(baza.rstrip(os.sep) + os.sep)


def _locKexec(n, fisier, date, cmd, montate, radacina, monteaza, oriunde=None):
	"""Randul unui loc kexec: din memorie, Recovery (locul 0, radacina flash) sau de pe USB/HDD (<model>/linuxrootfsN)."""
	st = citesteStartup(date)
	pereche = _parametriKexec(st, radacina)
	if not pereche:
		return None
	dev, sub = pereche
	if not any(len(c) == 4 and c[3] == dev[5:]
		for c in (rand.split() for rand in _text(_cale(radacina, "proc/partitions")).splitlines())):
		return None
	if oriunde is None:
		oriunde = _dispozitiveMontate(radacina)
	dosar, demonteaza = _deschideDisc(dev, montate, radacina, monteaza, oriunde)
	if not dosar:
		return _rand(n, fisier, date, _(FARA_NUME), motiv=MOTIV_CITIRE)
	try:
		sistem = os.path.join(dosar, sub) if sub else dosar
		nucleu = os.path.join(dosar, _nucleuRelativ(st))
		# Un dosar de imagine sau un nucleu nu pot iesi din partitia citita printr-o legatura.
		if (os.path.islink(sistem) or not _inPartitie(dosar, sistem) or not _inPartitie(dosar, nucleu) or
			not os.path.isdir(os.path.join(sistem, "etc"))):
			return None
		acum = _acumKexec(st, cmd, radacina)
		bun = radacinaValida(sistem) and _nucleuKexec(nucleu)
		extern = not _mmcIntern(dev, radacina)
		# UUID= si PARTUUID= le cauta initramfs-ul kexec cu blkid, in ambele etape: ordinea discurilor nu conteaza. Un
		# nume /dev/sdXN scris direct depinde de ea: cu un singur disc, chiar sda, copia exacta; cu mai multe (MBT0412A)
		# locul se alege si el, iar alege() scrie root=UUID=<uuid> cand UUID-ul partitiei e unic, altfel copia exacta, cu
		# AVERTISMENT_DISCURI in intrebare.
		stabil = bool(UUID_DISC.fullmatch(st["p"]["root"]) or PARTUUID_DISC.fullmatch(st["p"]["root"]))
		sigur = not extern or stabil or (dev.startswith("/dev/sda") and semnDiscuri(radacina) == ("sda",))
		return {"loc": n, "fel": "kexec", "imagine": numeImagine(sistem), "acum": acum,
			"alegere": bool(bun and not acum), "strica": not bun,
			"motiv": "", "extern": extern, "discuri": bool(bun and not sigur),
			"fisier": fisier, "date": date, "radacina": dev}
	finally:
		if demonteaza:
			demonteaza()


# ------------------------------------------------------------------ pornirea kexec cazuta pe alt loc (Vu+ 4K)
# Initramfs-ul kexec (init-kexec.sh si init-kexec-startup.sh din kexec-multiboot, OE-Alliance) porneste locul din STARTUP
# (o singura data STARTUP_ONCE, pe care il sterge). Cand nu gaseste la timp discul locului (rootwait= din STARTUP; fara el
# 10 x 200 ms in initramfs-urile fara meniul de pornire care asteapta discul) sau dosarul lui, porneste radacina flash
# (rootsubdir=linuxrootfs0, Recovery) si pune in linia de comanda error=::scan_device_fails si/sau :subdir_missing, iar
# STARTUP ramane pe locul ales: omul ajunge in alta imagine fara sa stie de ce. Aici se citesc NUMAI linia de comanda,
# STARTUP si randurile utile din kexec-multiboot.log (initramfs-ul il scrie la fiecare pornire in radacina flash, adica in
# /boot); nimic nu se scrie pe partitia de pornire. Lista si pagina web spun ce s-a intamplat, jurnalul listei pastreaza
# dovezile pentru raport. Fara error= nu se presupune nimic.
# Incarcatoarele mai vechi (fara meniul de pornire) cauta la fiecare pornire, pe sda, sda1 ... sdd1, un fisier
# STARTUP_RECOVERY si, daca il gasesc, copiaza STARTUP_RECOVERY din flash peste STARTUP: un stick de salvare uitat in
# receptor il trimite in Recovery la fiecare pornire. Se vede numai in jurnal (copying STARTUP_RECOVERY into STARTUP).
# Etapa 1 goleste jurnalul la fiecare pornire; din grija se citeste totusi numai coada lui si numai pornirea de acum
# (de la ultimul rand al etapei 1 venit dupa randuri ale etapei 2).
JURNAL_KEXEC = "kexec-multiboot.log"
ERORI_KEXEC = ("scan_device_fails", "subdir_missing")
RAND_JURNAL_KEXEC = re.compile(r"loading STARTUP|not found|fallback|booting kernel|bootmenu exit code|is not present|"
	r"STARTUP_RECOVERY found|copying STARTUP_RECOVERY", re.I)
RECOVERY_DE_PE_USB = "copying startup_recovery into startup"
UUID_IN_TEXT = re.compile(r"((?:PART)?UUID=)[\"']?[0-9A-Za-z-]+")
MAXIM_RANDURI_KEXEC = 12
MAXIM_JURNAL_KEXEC = 65536


def _coadaJurnalKexec(cale):
	"""Randurile pornirii de acum din kexec-multiboot.log (ultimii MAXIM_JURNAL_KEXEC octeti), numai citite."""
	try:
		with open(cale, "rb") as f:
			f.seek(0, os.SEEK_END)
			marime = f.tell()
			f.seek(max(0, marime - MAXIM_JURNAL_KEXEC))
			text = f.read(MAXIM_JURNAL_KEXEC).decode("utf-8", "replace")
	except (IOError, OSError):
		return []
	randuri, etapa2 = [], False
	for rand in text.splitlines():
		if "1ST STAGE" in rand and etapa2:
			randuri, etapa2 = [], False
		etapa2 = etapa2 or "2ND STAGE" in rand
		randuri.append(rand)
	return randuri


def _locAles(date, fisiere):
	"""Locul descris de STARTUP: STARTUP_N cu aceiasi octeti, apoi cu aceleasi root=, subdosar si nucleu, apoi numarul din
	rootsubdir=...linuxrootfsN; "" cand nu se stie."""
	if not date:
		return ""
	for n, _f, d in fisiere:
		if d == date:
			return str(n)
	st = citesteStartup(date)
	# MBT0412A: alegerea cu mai multe discuri scrie STARTUP_N cu root=UUID= in loc de numele discului
	radacina_scrisa = (st or {}).get("p", {}).get("root", "")
	if UUID_DISC.fullmatch(radacina_scrisa):
		for n, _f, d in fisiere:
			if _cuRadacina(d, radacina_scrisa) == date:
				return str(n)
	if not st or st["tinta"] or st.get("repetate"):
		return ""
	p = st["p"]
	cheie = (p.get("root", ""), _subKexec(p.get("rootsubdir", "")), p.get("kernel", "").lstrip("/"))
	for n, _f, d in fisiere:
		s = citesteStartup(d)
		if s and not s.get("repetate") and (s["p"].get("root", ""), _subKexec(s["p"].get("rootsubdir", "")),
			s["p"].get("kernel", "").lstrip("/")) == cheie:
			return str(n)
	m = re.search(r"linuxrootfs([0-9]{1,3})$", p.get("rootsubdir", ""))
	return str(int(m.group(1))) if m else ""


def _pornireKexec(boot, fisiere, cmd):
	"""Ce spune pornirea de acum la kexec, numai citit: {"eroare": error= din linia de comanda, "ales": locul din STARTUP,
	"o_data": initramfs-ul a pornit din STARTUP_ONCE, "recovery_usb": STARTUP_RECOVERY copiat peste STARTUP pentru ca un
	disc USB avea fisierul STARTUP_RECOVERY, "jurnal": randurile utile din kexec-multiboot.log, cu UUID ascuns}."""
	jurnal, o_data, recovery_usb = [], False, False
	for rand in _coadaJurnalKexec(os.path.join(boot, JURNAL_KEXEC)):
		if RAND_JURNAL_KEXEC.search(rand):
			mic = rand.lower()
			o_data = o_data or "loading startup_once" in mic
			recovery_usb = recovery_usb or RECOVERY_DE_PE_USB in mic
			jurnal.append(UUID_IN_TEXT.sub(r"\1<ascuns>", rand.strip())[:200])
	return {"eroare": cmd.get("error", ""), "ales": _locAles(_citeste(os.path.join(boot, FISIER_STARTUP),
		MAXIM_STARTUP + 1), fisiere), "o_data": o_data, "recovery_usb": recovery_usb,
		"jurnal": jurnal[-MAXIM_RANDURI_KEXEC:]}


def pornireCazuta(rez, pornire):
	"""{"loc", "acum", "fel" (disc, dosar sau recovery_usb), "alege"} cand initramfs-ul kexec a pornit alt loc decat cel
	ales si a spus de ce: error= in linia de comanda (disc, dosar) sau STARTUP_RECOVERY copiat peste STARTUP din cauza unui
	disc USB cu fisierul STARTUP_RECOVERY (recovery_usb, locul ales de dinainte nu se mai stie); None altfel: fara dovada,
	cu STARTUP_ONCE folosit la pornire, cu locul din STARTUP necunoscut sau cu locul pornit negasit in lista."""
	if not pornire or pornire.get("o_data"):
		return None
	lista = rez.get("locuri", [])
	acum = [l["loc"] for l in lista if l.get("acum")]
	if len(acum) != 1:
		return None
	if pornire.get("recovery_usb"):
		return {"loc": "", "acum": acum[0], "fel": "recovery_usb", "alege": False}
	erori = pornire.get("eroare", "").split(":")
	if not any(e in erori for e in ERORI_KEXEC):
		return None
	loc = pornire.get("ales", "")
	if not loc or acum[0] == loc:
		return None
	ales = [l for l in lista if l["loc"] == loc]
	return {"loc": loc, "acum": acum[0], "fel": "disc" if "scan_device_fails" in erori else "dosar",
		"alege": bool(ales and ales[0].get("alegere"))}


FEL_BA = "barryallen"
BA_BUTON = N_("Pregătește alegerea")
BA_NOTA = N_("Barry Allen: cererea pregătită este separată de imaginea pornită. Alegerea automată la expirarea timpului nu este confirmată. Receptorul nu repornește.")
BA_INTREBARE = N_("Pregătești cererea Barry Allen pentru %s? Alegerea automată la expirarea timpului nu este confirmată. Receptorul nu repornește.")
BA_GATA = N_("Cererea Barry Allen a fost salvată și recitită. Alegerea automată la expirarea timpului rămâne neconfirmată. Receptorul nu repornește.")
BA_EROARE = N_("Nu am putut confirma salvarea cererii Barry Allen. Recitește lista înainte de altă alegere.")
BA_INDISPONIBIL = N_("Gazda sau mediul Barry Allen nu este disponibil în forma verificată.")
BA_FORMA = N_("Această formă Barry Allen nu are un contract de alegere verificat.")
BA_FISIER = N_("Fișierul cererii Barry Allen lipsește sau are un format nevalid.")
BA_LINK = N_("Imaginea este o legătură sau nu are un sistem validat.")
BA_SPATII = N_("Numele cu spații sau caractere speciale nu are un format de pornire verificat.")
BA_OCUPAT = N_("O cerere Barry Allen se salvează deja. Așteaptă terminarea.")
BA_SCHIMBAT = N_("Lista sau cererea Barry Allen s-a schimbat. Recitește lista.")
BA_RAND = N_("Barry Allen: %s")
BA_PORNITA = N_("pornită acum")
BA_CERUTA = N_("cerere pregătită")
_baLock = threading.Lock()
_baFundal = threading.Lock()


def _baPrezent(radacina=None):
	# Semne proprii instalarii existente. Nu cautam dispozitive si nu montam gazda.
	return (os.path.lexists(_cale(radacina, "media/ba/ba.sh")) or
		(os.path.lexists(_cale(radacina, ".bainfo")) and
		parametri(linieComanda(radacina)).get("root") == "/dev/mmcblk0p2"))


def _baFisier(cale, maxim=1024):
	"""Numai fisier obisnuit, fara legaturi; fara a bloca pe FIFO/dispozitive."""
	try:
		s = os.lstat(cale)
		if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or s.st_size > maxim:
			return None
		fd = os.open(cale, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
		with os.fdopen(fd, "rb") as f:
			if (os.fstat(f.fileno()).st_ino, os.fstat(f.fileno()).st_dev) != (s.st_ino, s.st_dev):
				return None
			date = f.read(maxim + 1)
			return date if len(date) <= maxim else None
	except OSError:
		return None


def _baNume(date):
	if not isinstance(date, bytes) or len(date) > 201 or not re.fullmatch(rb"[^\x00-\x1f\x7f/\\]+\n", date):
		return None
	try:
		nume = date[:-1].decode("ascii")
	except UnicodeError:
		return None
	return nume if nume not in (".", "..") and nume == nume.strip() else None


def _baMontari(radacina):
	rez = []
	for rand in _text(_cale(radacina, "proc/self/mountinfo")).splitlines():
		parti = rand.split(" - ", 1)
		if len(parti) != 2:
			continue
		a, b = parti[0].split(), parti[1].split()
		if len(a) < 6 or len(b) < 3 or b[0] != "ext4":
			continue
		rez.append((a[3].replace("\\040", " "), a[4].replace("\\040", " "), b[1], a[5], b[2]))
	return rez


def _baStare(radacina=None, numai=None):
	rez = {"schema": FEL_BA, "locuri": [], "pe_stick": True, "eroare": False,
		"cerere": None, "implicit": None, "contract_urmatoare": False, "motiv_ba": ""}
	baza = _cale(radacina, "media/ba")
	lista = os.path.join(baza, "ba")
	try:
		montari = _baMontari(radacina)
		medii = [m for m in montari if m[1] == "/media/ba"]
		if (not medii or len({m[:3] for m in medii}) != 1 or medii[-1][0] != "/" or
			not re.fullmatch(r"/dev/sd[a-z][1-9][0-9]*", medii[-1][2]) or
			os.path.islink(_cale(radacina, "media")) or
			os.path.islink(baza) or os.path.islink(lista) or not os.path.isdir(lista) or
			_text(_cale(radacina, "proc/stb/info/model"), 64).strip() not in ("dm900", "dm920") or
			not re.search(r"(?m)\bmmcblk0p2\s*$", _text(_cale(radacina, "proc/partitions"))) or
			parametri(linieComanda(radacina)).get("root") != "/dev/mmcblk0p2"):
			raise ValueError(BA_INDISPONIBIL)
		mediu = medii[-1]
		radacini = [m for m in montari if m[1] == "/"]
		if radacini:
			rad = radacini[-1]
		else:
			# Dupa schimbarea radacinii, mountinfo poate omite chiar montarea /.
			# Cerem atunci dispozitivul curent din mounts si numele din .bainfo.
			curente = [r.split() for r in _text(_cale(radacina, "proc/mounts")).splitlines()
				if len(r.split()) >= 4 and r.split()[1:3] == ["/", "ext4"]]
			if not curente:
				raise ValueError(BA_INDISPONIBIL)
			curenta = curente[-1]
			if curenta[0] == mediu[2]:
				n = _baNume(_baFisier(_cale(radacina, ".bainfo"), 201))
				if not n or n == "Flash":
					raise ValueError(BA_FORMA)
				rad = ("/ba/" + n, "/", curenta[0], curenta[3], curenta[3])
			else:
				rad = ("/", "/", curenta[0], curenta[3], curenta[3])
		if rad[2] == mediu[2] and rad[0].startswith("/ba/"):
			pornita = rad[0][4:]
			if (_baNume((pornita + "\n").encode("ascii")) != pornita or
				_baNume(_baFisier(_cale(radacina, ".bainfo"), 201)) != pornita):
				raise ValueError(BA_FORMA)
			rez["gazda"] = False
		elif rad[0] == "/" and rad[2] in ("/dev/mmcblk0p2", "/dev/root"):
			pornita = "Flash"
			rez["gazda"] = True
		else:
			raise ValueError(BA_INDISPONIBIL)
		versiune = _baFisier(os.path.join(baza, "ba.sh"), 131072)
		if not versiune or not re.search(rb"(?m)^BAVERSION=12\.91\r?$", versiune):
			rez["motiv_ba"] = BA_FORMA
		# Nu citim PIN-ul si nu interpretam formatul necunoscut .baboot.
		if any(os.path.lexists(os.path.join(baza, n)) for n in (".balocked", ".wwbootmanager", "boot")):
			rez["motiv_ba"] = BA_FORMA
		if "rw" not in mediu[3].split(",") or "rw" not in mediu[4].split(","):
			rez["motiv_ba"] = BA_INDISPONIBIL
		cerere = _baFisier(os.path.join(baza, "baboot.ini"), 201)
		nume = _baNume(cerere)
		rez["cerere"] = nume
		numeImagini = sorted(n for n in os.listdir(lista) if not n.startswith(".") and n != "Flash")
		if nume not in ["Flash"] + numeImagini:
			rez["motiv_ba"] = BA_FISIER
		for n in ["Flash"] + numeImagini:
			loc = "ba:" + n
			if numai is not None and loc != str(numai):
				continue
			dosar = os.path.join(lista, n)
			motiv = rez["motiv_ba"]
			if n != "Flash":
				if (os.path.islink(dosar) or not os.path.isdir(dosar) or
					_baNume(_baFisier(os.path.join(dosar, ".bainfo"), 201)) != n or
					os.path.islink(os.path.join(dosar, "boot")) or not os.path.isdir(os.path.join(dosar, "boot"))):
					motiv = BA_LINK
			if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}", n):
				motiv = BA_SPATII
			# Snapshotul include cererea veche, montarea si identitatea directorului ales.
			s = os.lstat(baza if n == "Flash" else dosar)
			snapshot = repr((montari, rad, n, s.st_dev, s.st_ino, cerere, versiune, motiv)).encode("utf-8")
			rez["locuri"].append({"loc": loc, "imagine": n, "fel": FEL_BA, "acum": n == pornita,
				"alegere": False, "pregatire": not bool(motiv), "ceruta": n == nume,
				"implicit": None, "motiv": motiv, "date": hashlib.sha256(snapshot).digest()})
	except (OSError, ValueError, UnicodeError) as exc:
		rez["eroare"] = True
		rez["motiv_ba"] = str(exc) if str(exc) in (BA_FORMA, BA_INDISPONIBIL) else BA_INDISPONIBIL
	return rez


def semnLista(radacina=None):
	"""Invalidarea listei TV/web include cererea si instalarea BA, nu doar discurile sd*."""
	semn = semnDiscuri(radacina)
	if not _baPrezent(radacina):
		return semn
	st = _baStare(radacina)
	return semn, st.get("motiv_ba"), tuple((l["loc"], l["date"]) for l in st["locuri"])


def baPregateste(loc, radacina=None, asteptat=None):
	"""Doar cererea demonstrata nume+LF; nu alegerea implicita si nici repornirea."""
	if not _baLock.acquire(False):
		return False, _(BA_OCUPAT)
	temp = None
	try:
		st = _baStare(radacina, numai=loc)
		l = next((l for l in st["locuri"] if l["loc"] == str(loc)), None)
		if st["eroare"] or not l or not l["pregatire"]:
			return False, _((l.get("motiv") if l else "") or st.get("motiv_ba") or BA_INDISPONIBIL)
		if asteptat is None or (l["date"], l["imagine"]) != asteptat:
			return False, _(BA_SCHIMBAT)
		baza = _cale(radacina, "media/ba")
		tinta = os.path.join(baza, "baboot.ini")
		import tempfile
		fd, temp = tempfile.mkstemp(prefix=".hds-ba-", dir=baza)
		date = (l["imagine"] + "\n").encode("ascii")
		with os.fdopen(fd, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		# Recitire inainte de rename: schimbarea listei sau o alta cerere invalideaza confirmarea.
		nou = _baStare(radacina, numai=loc)
		if nou != st:
			return False, _(BA_SCHIMBAT)
		os.replace(temp, tinta)
		temp = None
		if os.name != "nt":
			fd = os.open(baza, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
			try:
				os.fsync(fd)
			finally:
				os.close(fd)
		if _baFisier(tinta, 201) != date:
			return False, _(BA_EROARE)
		return True, _(BA_GATA)
	except (OSError, ValueError, UnicodeError):
		return False, _(BA_EROARE)
	finally:
		if temp:
			try:
				os.unlink(temp)
			except OSError:
				pass
		_baLock.release()


def baPregatesteFundal(loc, asteptat=None, rezultat=None, radacina=None, fir=None, interfata=None):
	if not _baFundal.acquire(False):
		return False, _(BA_OCUPAT)
	fir, interfata = fir or _pePeFir, interfata or _peInterfata
	eliberat = [False]
	def elibereaza():
		if not eliberat[0]:
			eliberat[0] = True
			_baFundal.release()
	def gata(ok, text):
		elibereaza()
		if rezultat is not None:
			rezultat(ok, text)
	def lucru():
		try:
			ok, text = baPregateste(loc, radacina, asteptat)
		except Exception:
			ok, text = False, _(BA_EROARE)
		try:
			interfata(gata, ok, text)
		except Exception:
			elibereaza()
	try:
		fir(lucru)
	except Exception:
		elibereaza()
		return False, _(BA_EROARE)
	return True, ""


def locuri(radacina=None, monteaza=None, numai=None):
	"""{"locuri": [...], "pe_stick": bool, "eroare": bool}. Fiecare loc: loc, imagine, acum, alegere (se poate scrie),
	fel (emmc / stick, adica orice nu e din memorie), strica, motiv (de ce nu se alege). Locurile goale (fara radacina) nu
	apar. `numai`: numai locul acela (alegerea il verifica din nou)."""
	if _dreamBoot(radacina):
		return _dreamLocuri(radacina, monteaza, numai)
	gtmedia = _stareGtMedia(radacina, numai)
	if gtmedia is not None:
		return gtmedia
	if _baPrezent(radacina):
		return _baStare(radacina, numai)
	dual = _dual(radacina)
	if dual:
		return _locuriFlag(dual, radacina, monteaza, numai)
	cmd = parametri(linieComanda(radacina))
	rez = {"locuri": [], "pe_stick": False, "eroare": False}
	pe_stick = bool(_radacinaDisc(cmd.get("root", ""), radacina))
	boot, demonteazaBoot = _deschideBoot(radacina, monteaza, numaiCitire=True)
	if not boot:
		rez["eroare"] = True
		return rez
	kexec = boot == _dosarKexec(radacina)
	chk = "" if kexec else chkrootBoot(radacina)
	try:
		# Recovery (locul 0) numai la kexec: acolo e o imagine in radacina flash; la bootoptions e meniul fabricii.
		fisiere = _sabloane(boot) if kexec else startupuri(boot, radacina)
		o_data = kexec and os.path.lexists(os.path.join(boot, O_DATA))
		incarcator = None if kexec or numai is not None else _incarcatorDin(boot, radacina)
		android = None if kexec or numai not in (None, "0", 0) else _androidFastboot(boot, cmd, radacina)
		pornire = _pornireKexec(boot, fisiere, cmd) if kexec and numai is None else None
		# MBT0412A: STARTUP de acum, numai pentru jurnalul listei (AS437: „its boot slot cannot be found” nu se putea
		# lamuri fara el)
		activ = None if kexec or numai is not None else _citeste(os.path.join(boot, FISIER_STARTUP), MAXIM_STARTUP + 1)
	finally:
		if demonteazaBoot:
			demonteazaBoot()
	if numai is not None:
		fisiere = [x for x in fisiere if x[0] == str(numai)]
	ascunse = {}
	if kexec:
		montate = _montate(radacina)
		oriunde = _dispozitiveMontate(radacina)
		for n, fisier, date in fisiere:
			try:
				loc = _locKexec(n, fisier, date, cmd, montate, radacina, monteaza, oriunde)
			except (IOError, OSError) as e:
				_log("locul %s: %r" % (n, e))
				rez["eroare"] = True
				continue
			if loc:
				rez["locuri"].append(loc)
			else:
				ascunse[n] = {"de_ce": "kexec: forma, partitia sau dosarul imaginii"}
		rez["pe_stick"] = any(l.get("extern") and l["acum"] for l in rez["locuri"])
		# STARTUP_ONCE (pus de alta imagine) are intaietate la pornirea urmatoare; nu e al nostru, deci il spunem doar.
		rez["o_data"] = o_data
		if numai is None:
			rez["pornire"] = pornire
			rez["cazut"] = pornireCazuta(rez, pornire)
			if rez['cazut']:
				for l in rez['locuri']:
					l['pastreaza'] = bool(l.get('acum') and not l.get('strica') and not l.get('motiv'))
			_jurnalLista(rez, cmd, montate, ascunse, [n for n, _f, _d in fisiere], radacina)
		return rez
	emmc, altele, chkroot = [], [], []
	for n, nume_fisier, date in fisiere:
		st = citesteStartup(date)
		c = verificaChkroot(st, cmd, radacina) if chk else None
		# initramfs-ul copiaza dupa pornire STARTUP_K (K din linuxrootfsK) peste STARTUP: numai STARTUP_K e locul K
		if c and c[0] == str(n):
			chkroot.append((n, nume_fisier, date, c))
			continue
		e = _verificaNativ(st, cmd, radacina)
		if e:
			emmc.append((n, nume_fisier, date, e))
		elif date.strip() and (not date.startswith(b"boot emmcflash0.") or
			re.search(rb"\broot=(?:/dev/(?:sd|mmcblk[1-9])|UUID=|PARTUUID=)", date)):
			altele.append((n, nume_fisier, date, st))
	rez["pe_stick"] = pe_stick
	montate = _montate(radacina)
	if altele:
		discuri, partitii_ = discuriScoase(radacina)
		oriunde = _dispozitiveMontate(radacina)
		for n, nume_fisier, date, st in altele:
			try:
				l = _locDisc(n, nume_fisier, date, st, cmd, discuri, partitii_, montate, radacina, monteaza, oriunde, ascunse)
			except (IOError, OSError) as e:
				_log("locul %s: %r" % (n, e))
				l = _rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_CITIRE)
			if l:
				rez["locuri"].append(l)
	_locuriEmmc(rez, emmc, cmd, montate, radacina, monteaza)
	if chkroot:
		_locuriChkroot(rez, chkroot, montate, radacina, monteaza, ascunse, numai)
	rez["locuri"].sort(key=lambda l: int(l["loc"] or 0))
	if android:
		rez["locuri"].append(android)
	if pe_stick and numai is None and not any(l["acum"] for l in rez["locuri"]):
		rez["locuri"].insert(0, {"loc": "", "fel": "stick", "imagine": numeImagine(_cale(radacina, "/")),
			"acum": True, "alegere": False, "fara_loc": True})
	if numai is None:
		_jurnalLista(rez, cmd, montate, ascunse, [n for n, _f, _d in fisiere], radacina, activ=_startupActiv(activ, fisiere))
		if incarcator:
			# randul de la coada listei; nu e un loc (nu intra in "locuri", deci nici in alegerea locurilor)
			rez["incarcator"] = incarcator
	return rez


def _placaFastboot(cmd, radacina=None):
	"""Schema interna a producatorului, nu un fisier STARTUP de pe un disc oarecare."""
	disc, lista = partitii(cmd.get("blkdevparts", ""))
	if disc != "mmcblk0" or len(lista) != 23 or not _mmcIntern("/dev/mmcblk0p4", radacina):
		return False
	if len({nume for nume, _marime in lista}) != len(lista):
		return False
	return all(lista[n - 1][0] == nume for n, nume in ((3, "recovery"), (4, "bootoptions"),
		(10, "boot"), (13, "system"), (19, "linuxkernel1"), (20, "linuxkernel2"),
		(21, "linuxkernel3"), (22, "linuxkernel4"), (23, "userdata")))


def _recuperareFastboot(date, cmd, radacina=None):
	if not date or not _placaFastboot(cmd, radacina):
		return False
	m = FORMA_RECOVERY_FASTBOOT.fullmatch(date)
	if not m:
		return False
	adresa, sector, numar, pornire = (int(x, 16) for x in m.groups())
	info = _partitieDupaDispozitiv(cmd.get("blkdevparts", ""), "/dev/mmcblk0p3")
	return bool(info and info[2] and adresa == pornire == 0x1000000 and sector * 512 == info[1]
		and numar * 512 == info[2])


def _androidFastboot(boot, cmd, radacina=None):
	if not _placaFastboot(cmd, radacina):
		return None
	date = _citeste(os.path.join(boot, "STARTUP_ANDROID"), MAXIM_STARTUP + 1)
	st = citesteStartup(date)
	if not st or st.get("forma") != "fastboot" or st.get("repetate"):
		return None
	text = date.decode("ascii")
	m = FORMA_FASTBOOT.fullmatch(text)
	if not m or not FORMA_ANDROID_FASTBOOT.fullmatch(m.group(1)):
		return None
	p = st["p"]
	chei = [b.split("=", 1)[0] for b in st["argumente"].split()]
	permise = {"androidboot.hardware", "androidboot.serialno", "androidboot.selinux", "hbcomp", "androidboot.dtbo_idx"}
	if len(chei) != len(set(chei)) or set(chei) - permise or any("=" not in b for b in st["argumente"].split()):
		return None
	if p.get("androidboot.selinux") != "disabled" or p.get("androidboot.hardware", "bigfish") != "bigfish":
		return None
	if p.get("hbcomp", "/dev/block/mmcblk0p13") != "/dev/block/mmcblk0p13":
		return None
	if not re.fullmatch(r"[A-Za-z0-9]{1,64}", p.get("androidboot.serialno", "0")) or not re.fullmatch(
		r"[0-9]{1,3}", p.get("androidboot.dtbo_idx", "0")):
		return None
	if _citeste(_cale(radacina, "dev/mmcblk0p10"), 8) != b"ANDROID!":
		return None
	return _rand("0", "STARTUP_ANDROID", date, ANDROID, alegere=True) | {"fel": "android-fastboot"}


def _incarcatorDin(boot, radacina=None):
	"""Randul "Porneste in incarcator" din partitia bootoptions deschisa, sau None cand STARTUP_RECOVERY lipseste sau nu
	are forma producatorului."""
	date = _citeste(os.path.join(boot, RECOVERY), MAXIM_STARTUP + 1)
	if date is None or not (FORMA_INCARCATOR.match(date) or
		_recuperareFastboot(date, parametri(linieComanda(radacina)), radacina)):
		return None
	return {"loc": LOC_INCARCATOR, "fel": "incarcator", "imagine": _(RAND_INCARCATOR), "acum": False, "alegere": True,
		"fisier": RECOVERY, "date": date}


# ------------------------------------------------------------------ jurnalul listei (USI, 16.11.2026)
# Wlad (forum 948 #2869, Viper 4K V10, 0.7.6): „MultiBoot vede stickul, dar nu imaginile de pe el”; din cod si surse nu se
# vede de ce (STADIU-USI, partea 5). Fiecare citire intreaga a listei (ecranul si /power, pe firul lor) scrie o data,
# in RAM, ce a hotarat pentru fiecare STARTUP_N si de ce, cu partitiile citite si discul pornirii; raportul receptorului
# (tools/hds-raport.sh) il adauga, deci orice raport il are. Cand toate locurile unei partitii montate sunt ascunse ca goale
# si in dosarul citit nu e niciun linuxrootfs* (s-a citit alt dosar decat partitia), receptorul trimite singur, o data pe
# pornire, un raport (ca Components/HdsProcesorRaport.py: motiv=pornire-multipla, declansare=automata; serverul il primeste
# fara schimbare). Omul nu face nimic.
FISIER_LISTA = "var/run/hds-pornire-multipla.txt"
SEMN_RAPORT = "var/run/hds-pornire-multipla.raportat"
PROGRAM_RAPORT = "/usr/bin/hds-raport.sh"
MAXIM_JURNAL = 8192


def _radacinaExterna():
	"""Discul pornirii dupa Components/HdsStocare.discRadacina (citit o data, din /sys), ca text."""
	try:
		from Components.HdsStocare import discRadacina
		r = discRadacina()
	except Exception as e:
		return "necitit (%s)" % e.__class__.__name__
	if not r:
		return "nu (memoria interna, toata partitia, disc sub 16 GB sau alta forma)"
	return "partitia %s, discul %s, dosarul %s" % (r.get("partitie"), r.get("disc"), r.get("subdosar"))


def _trimiteRaport():
	"""Raportul automat, detasat (nu tine lista): acelasi canal ca raportul de procesor."""
	if not os.path.isfile(PROGRAM_RAPORT):
		return False
	env = dict(os.environ, HDS_RAPORT_MOTIV="pornire-multipla", HDS_RAPORT_DECLANSARE="automata")
	subprocess.Popen(["/bin/sh", PROGRAM_RAPORT, "raport", "manual"], env=env, stdin=subprocess.DEVNULL,
		stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True)
	return True


# probele de pe PC dau functiile lor
radacinaExterna = _radacinaExterna
trimiteRaport = _trimiteRaport


def partitiiCuToateAscunse(rez, ascunse):
	"""Partitiile montate ale caror locuri sunt toate ascunse ca goale, cu niciun linuxrootfs* in dosarul citit; un loc
	aratat de pe partitie (ales sau cu motiv) inseamna ca dosarul a fost cel bun."""
	pe_partitie = {}
	for a in ascunse.values():
		if a.get("de_ce", "").startswith("gol") and a.get("montata"):
			p = pe_partitie.setdefault(a["partitia"], {"are": False})
			p["are"] = p["are"] or bool(a.get("are_linuxrootfs"))
	return sorted(dev for dev, p in pe_partitie.items() if not p["are"])


def _startupActiv(activ, fisiere):
	"""Randul de jurnal pentru STARTUP de acum (bootoptions): parametrii de pornire si locul cu aceiasi octeti (sau acelasi
	loc cu root=UUID=, scris de alegerea cu mai multe discuri); None fara fisier."""
	if not activ:
		return None
	st = citesteStartup(activ.replace(b"\r", b"").rstrip() + b"\n")
	if not st:
		return "STARTUP de acum: forma necunoscuta (%d octeti)" % len(activ)
	ales = ""
	for n, _f, d in fisiere:
		if d == activ or (UUID_DISC.fullmatch(st["p"].get("root", "")) and _cuRadacina(d, st["p"]["root"]) == activ):
			ales = str(n)
			break
	p = st["p"]
	return "STARTUP de acum: tinta=%s root=%s kernel=%s rootsubdir=%s, %s" % (st["tinta"] or "-",
		p.get("root", ""), p.get("kernel", ""),
		p.get("rootsubdir", ""), ("la fel ca STARTUP_%s" % ales) if ales else "niciun STARTUP_N la fel")


def _jurnalLista(rez, cmd, montate, ascunse, numere, radacina=None, activ=None):
	"""O data pe citirea intreaga a listei: hotararile in RAM (FISIER_LISTA) si, la nevoie, raportul automat (o data pe
	pornire, SEMN_RAPORT in RAM). Orice eroare ramane aici: lista nu se opreste din cauza jurnalului."""
	rele = []
	try:
		randuri = ["lista pornirii multiple, uptime %s" % (_text(_cale(radacina, "proc/uptime"), 64).split(" ")[0] or "?"),
			"linia de comanda: " + " ".join("%s=%s" % (k, cmd[k]) for k in ("root", "rootsubdir", "kernel", "kexec", "error")
				if k in cmd),
			"discul pornirii (HdsStocare.discRadacina): %s" % radacinaExterna(),
			"/dev/.newMB-uuid: %s" % ("da" if os.path.exists(_cale(radacina, "dev/.newMB-uuid")) else "nu")]
		if activ:
			randuri.append(activ)
		randuri += ["montata: %s -> %s" % (d, m) for d, m in sorted(montate.items())]
		dupa_loc = dict((str(l.get("loc")), l) for l in rez.get("locuri", []))
		for n in numere:
			l = dupa_loc.get(str(n))
			if l:
				parti = ["loc %s: aratat" % n, l.get("fel", ""), "imagine=%s" % l.get("imagine", "")]
				parti += [cuvant for cheie, cuvant in (("acum", "acum"), ("alegere", "se alege"), ("strica", "stricat")) if l.get(cheie)]
				if l.get("motiv"):
					parti.append("motiv=%s" % l["motiv"])
				if l.get("radacina"):
					parti.append("partitia=%s" % l["radacina"])
				if l.get("discuri"):
					parti.append("mai multe discuri: la alegere root=UUID= daca nucleul il stie, altfel copia exacta")
			else:
				a = ascunse.get(n) or {"de_ce": "gol in memorie sau alta forma"}
				parti = ["loc %s: ascuns" % n, a["de_ce"]] + ["%s=%s" % (k, a[k]) for k in
					("partitia", "dosar", "sistem", "montata", "are_linuxrootfs") if k in a]
			randuri.append(", ".join(str(p) for p in parti if p != ""))
		pornire = rez.get("pornire")
		if pornire:
			# kexec: locul din STARTUP, pornirea cazuta pe alt loc si ce a scris initramfs-ul (pornireCazuta)
			randuri.append("STARTUP: locul %s%s" % (pornire.get("ales") or "necunoscut",
				", pornit din STARTUP_ONCE" if pornire.get("o_data") else ""))
			cazut = rez.get("cazut")
			if cazut and cazut["fel"] == "recovery_usb":
				randuri.append("PORNIRE CAZUTA: STARTUP_RECOVERY copiat peste STARTUP (fisierul STARTUP_RECOVERY pe un disc USB), "
					"pornit locul %(acum)s" % cazut)
			elif cazut:
				randuri.append("PORNIRE CAZUTA: ales locul %(loc)s, pornit locul %(acum)s (%(fel)s)" % cazut)
			randuri += ["kexec-multiboot.log: %s" % r for r in pornire.get("jurnal", [])]
		rele = partitiiCuToateAscunse(rez, ascunse)
		if rele:
			randuri.append("ANORMAL: toate locurile ascunse, fara linuxrootfs in dosarul citit: %s" % " ".join(rele))
		cale = _cale(radacina, FISIER_LISTA)
		with open(cale + ".nou", "w", encoding="utf-8") as f:
			f.write(("\n".join(randuri) + "\n")[:MAXIM_JURNAL])
		os.replace(cale + ".nou", cale)
	except Exception as e:
		_log("jurnalul listei: %r" % (e,))
	if not rele:
		return
	semn = _cale(radacina, SEMN_RAPORT)
	if os.path.exists(semn):
		return
	try:
		with open(semn, "w") as f:
			f.write(" ".join(rele) + "\n")
		trimis = trimiteRaport()
		_log("toate locurile de pe %s ascunse; raportul automat: %s" % (" ".join(rele), "pornit" if trimis else "fara program"))
	except Exception as e:
		_log("raportul automat al listei: %r" % (e,))


def _locuriEmmc(rez, emmc, cmd, montate, radacina, monteaza):
	"""Locurile din memorie. Cu imaginea de acum pe card sau stick, partitia userdata nu e montata de sistem: se monteaza
	numai pentru citit. Cu imaginea de acum in memorie, montarea simpla dintotdeauna (a doua montare a aceleiasi partitii)."""
	if not emmc:
		return
	montari = {}
	try:
		for n, nume_fisier, date, (k, nucleu, marime, rad, sub) in emmc:
			if rad not in montari:
				dispozitiv = _cale(radacina, rad) if radacina else rad
				if rad in montate or rad == cmd.get("root"):
					montari[rad] = (monteaza or _monteazaReal)(dispozitiv, "ext4")
				else:
					montari[rad] = (monteaza or _monteazaReal)(dispozitiv, "ext4", OPTIUNI_CITIRE)
			dosar_rad = montari[rad][0]
			if not dosar_rad:
				# Maxytec: alta partitie decat userdata (e2tv a locului 5), care nu se monteaza = loc gol, nu eroare;
				# userdata care nu se monteaza ramane eroare (si cand pornirea de acum e din locul 5 sau de pe disc)
				info = _partitieDupaDispozitiv(cmd.get("blkdevparts", ""), rad)
				if (info and info[0] != "userdata" and rad != cmd.get("root") and
						(citesteStartup(date) or {}).get("forma") == "fastboot"):
					continue
				rez["eroare"] = True
				continue
			sistem = os.path.join(dosar_rad, sub)
			if not os.path.isdir(os.path.join(sistem, "etc")):
				continue  # loc gol
			acum = (cmd.get("root") == rad and cmd.get("rootsubdir", "") == sub and
				(cmd.get("kernel") == nucleu or not sub and not cmd.get("kernel")))
			# zImage: kernelN/rootfsN fara subdosar si schema GPT fara blkdevparts (Quad 4K Pro, linuxrootfsK); cu
			# blkdevparts (SF8008 si inruditele) numai uImage, ca pana acum
			bun = radacinaValida(sistem) and (nucleuValid(_cale(radacina, nucleu), marime) or (
				(not sub or not cmd.get("blkdevparts")) and _nucleuKexec(_cale(radacina, nucleu), marime)))
			rez["locuri"].append({"loc": n, "fel": "emmc", "imagine": numeImagine(sistem), "acum": acum,
				"alegere": bool(bun and not acum), "strica": not bun, "fisier": nume_fisier, "date": date})
	finally:
		for d, demonteaza in montari.values():
			if demonteaza:
				demonteaza()


def _locuriChkroot(rez, lista, montate, radacina, monteaza, ascunse=None, numai=None):
	"""Locurile chkroot (MLB0912A, vezi verificaChkroot): dosarul linuxrootfsK al partitiei din root=; gol (fara etc) = nu
	apare; bun = etc, sbin/ldconfig si sbin/init. Locul de acum = montarea lui / cu campul root /linuxrootfsK pe aceeasi
	partitie (montareRadacina). Imaginea de acum la radacina partitiei: fara linuxrootfs1, initramfs-ul o muta la pornirea
	urmatoare in locul 1, deci randul locului 1 e ea; cu linuxrootfs1 deja acolo, initramfs-ul ar porni-o tot pe ea, deci
	ea apare fara loc, iar celelalte locuri au motivul si nu se aleg. Partitiile se citesc de unde le-a montat sistemul;
	altfel montate (radacina pornita = montarea simpla, alta = numai citire) si demontate imediat."""
	if ascunse is None:
		ascunse = {}
	dev_acum, sub_acum = montareRadacina(radacina)
	oriunde = _dispozitiveMontate(radacina)
	montari = {}
	try:
		for n, nume_fisier, date, (k, _nucleu, _marime, rad, sub) in lista:
			if rad not in montari:
				if rad in montate:
					montari[rad] = (montate[rad], None)
				else:
					dispozitiv = _cale(radacina, rad) if radacina else rad
					optiuni = None if rad in oriunde or rad == dev_acum else OPTIUNI_CITIRE
					montari[rad] = (monteaza or _monteazaReal)(dispozitiv, "ext4", optiuni)
			dosar = montari[rad][0]
			if not dosar:
				rez["locuri"].append(_rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_CITIRE) | {"fel": FEL_CHKROOT})
				continue
			sistem = os.path.join(dosar, sub)
			if os.path.islink(sistem) or not _inPartitie(dosar, sistem) or not os.path.isdir(os.path.join(sistem, "etc")):
				ascunse[n] = {"de_ce": "chkroot: gol (fara etc)", "partitia": rad, "dosar": dosar, "sistem": sistem}
				continue
			acum = _aceeasiPartitie(dev_acum, rad, radacina) and sub_acum.strip("/") == sub
			bun = all(os.path.lexists(os.path.join(sistem, x)) for x in CHKROOT_VALID)
			# regulile initramfs-ului pe partitia locului: o imagine la radacina ei (sbin/ldconfig) porneste mereu prima; fara
			# linuxrootfs1 si fara UUID= in root=, pornirea muta TOT (si celelalte locuri) in linuxrootfs1, deci locul ales
			# n-ar mai exista (recenzia MLB0912A)
			motiv = ""
			if os.path.lexists(os.path.join(dosar, "sbin", "ldconfig")):
				motiv = MOTIV_RADACINA
			elif not os.path.isdir(os.path.join(dosar, "linuxrootfs1")) and not UUID_DISC.fullmatch(
					citesteStartup(date)["p"].get("root", "")):
				motiv = MOTIV_FARA_LOC1
			rez["locuri"].append({"loc": n, "fel": FEL_CHKROOT, "imagine": numeImagine(sistem), "acum": acum,
				"alegere": bool(bun and not acum and not motiv), "strica": not bun, "motiv": "" if acum else motiv,
				"fisier": nume_fisier, "date": date, "radacina": rad, "extern": not _mmcIntern(rad, radacina)})
		# imaginea de acum la radacina partitiei (campul root „/”, fara subdosar)
		la_radacina = sub_acum == "/" and any(_aceeasiPartitie(dev_acum, rad, radacina) for rad in montari)
		if la_radacina:
			dosar = next((montari[r][0] for r in montari if _aceeasiPartitie(dev_acum, r, radacina)), None)
			are_1 = bool(dosar) and os.path.isdir(os.path.join(dosar, "linuxrootfs1"))
			nume = numeImagine(_cale(radacina, "/"))
			unu = [l for l in rez["locuri"] if l["loc"] == "1"]
			fisier_1 = [x for x in lista if x[0] == "1"]
			if not are_1 and not unu and fisier_1 and (numai is None or str(numai) == "1"):
				# initramfs-ul o muta in linuxrootfs1 la pornirea urmatoare: e locul 1
				n, nume_fisier, date, c = fisier_1[0]
				rez["locuri"].append({"loc": "1", "fel": FEL_CHKROOT, "imagine": nume, "acum": True, "alegere": False,
					"strica": False, "motiv": "", "fisier": nume_fisier, "date": date, "radacina": c[3], "extern": False,
					"blocheaza": True})
			elif numai is None:
				rez["locuri"].append({"loc": "", "fel": FEL_CHKROOT, "imagine": nume, "acum": True, "alegere": False,
					"fara_loc": True, "radacina_chkroot": True, "blocheaza": True})
			# celelalte locuri ale acestei partitii au deja motivul (MOTIV_RADACINA, regulile de mai sus)
	finally:
		for _d, demonteaza in montari.values():
			if demonteaza:
				demonteaza()


def randuri(stare):
	"""Textele randurilor, in ordinea locurilor."""
	rez = []
	for l in stare.get("locuri", []):
		d = {"loc": l["loc"], "imagine": l["imagine"]}
		if l.get("fel") == FEL_BA:
			text = _(BA_RAND) % l["imagine"]
			semne = ([(BA_PORNITA)] if l["acum"] else []) + ([BA_CERUTA] if l.get("ceruta") else [])
			if l.get("motiv"):
				semne.append(l["motiv"])
			rez.append(text + (" (" + "; ".join(_(s) for s in semne) + ")" if semne else ""))
		elif l.get("radacina_chkroot"):
			rez.append(_(RAND_RADACINA) % d)
		elif l.get("fara_loc"):
			rez.append(_(RAND_STICK) % d)
		elif l["fel"] == "stick" or l.get("extern"):
			# Locurile kexec de pe USB sau HDD au aceleasi texte (deja traduse) ca locurile de pe card sau stick.
			if l["acum"]:
				rez.append(_(RAND_DISC_ACUM) % d)
			elif l.get("strica"):
				rez.append(_(RAND_DISC_STRICAT) % d)
			elif l.get("motiv"):
				d["motiv"] = _(l["motiv"])
				rez.append(_(RAND_DISC_REFUZ) % d)
			else:
				rez.append(_(RAND_DISC) % d)
		elif l["acum"]:
			rez.append(_(RAND_ACUM) % d)
		elif l.get("strica"):
			rez.append(_(RAND_STRICAT) % d)
		elif l.get("motiv") and l.get("fel") == FEL_CHKROOT:
			# MLB0912A: in memorie, cu motivul (imaginea de acum la radacina, partitia necitita)
			d["motiv"] = _(l["motiv"])
			rez.append(_(RAND_REFUZ) % d)
		else:
			rez.append(_(RAND) % d)
	return rez


def maiMulteDiscuri(stare):
	"""Un loc nu se alege pentru ca sunt mai multe discuri puse: lista merita refacuta cand se schimba discurile."""
	return any(l.get("motiv") == MOTIV_DISCURI for l in stare.get("locuri", []))


def nota(stare):
	"""Textul de sub lista."""
	if stare.get("limita_usb_gt"):
		return _("Meniul de pornire GT Media acceptă cel mult %d imagini pe stick. Alege imaginea din acel meniu.") % stare["limita_usb_gt"]
	if stare.get("schema") == FEL_BA:
		return (_(stare["motiv_ba"]) + " " if stare.get("motiv_ba") else "") + _(BA_NOTA)
	lista = stare.get("locuri", [])
	if any(l["alegere"] for l in lista):
		text = [_(NOTA_DISC if any((l["fel"] == "stick" or l.get("extern")) and
			not l.get("fara_loc") for l in lista) else NOTA)]
	elif any(l.get("motiv") for l in lista):
		text = []
	else:
		text = [_(NICIUNA)]
	if maiMulteDiscuri(stare):
		text.append(_(NOTA_DISCURI))
	if any(l.get("blocheaza") for l in lista):
		text.append(_(NOTA_RADACINA))
	elif any(l.get("fara_loc") for l in lista):
		text.append(_(PE_STICK))
	if stare.get("o_data"):
		text.append(_(NOTA_O_DATA))
	cazut = stare.get("cazut")
	if cazut:
		# intai: e motivul pentru care omul e in alta imagine decat cea aleasa. Cand nota spune deja ce are de facut
		# (O poti alege din nou, alege din nou imaginea), ea tine locul indemnului obisnuit (NOTA / NOTA_DISC), ca sa
		# incapa in caseta ecranului.
		sablon = {"disc": NOTA_CAZUT_DISC, "recovery_usb": NOTA_CAZUT_RECOVERY_USB}.get(cazut["fel"], NOTA_CAZUT_DOSAR)
		try:
			primul = [_(sablon) % cazut]
		except (KeyError, ValueError, TypeError):
			# o traducere cu alte chei nu opreste lista: textul romanesc
			primul = [sablon % cazut]
		if cazut.get("alege"):
			primul.append(_(NOTA_CAZUT_ALEGE))
		if (cazut.get("alege") or cazut["fel"] == "recovery_usb") and text and text[0] in (_(NOTA), _(NOTA_DISC)):
			text = text[1:]
		text = primul + text
	return " ".join(text)


def intrebare(l, tradu=None):
	"""Intrebarea de dinainte de repornirea in locul `l` (rand din locuri() sau din publice()): INTREBARE, plus
	AVERTISMENT_DISCURI cand locul e ales cu mai multe discuri puse (MBT0412A). `tradu`: traducerea paginii web."""
	t = tradu or _
	text = t(INTREBARE) % l["imagine"]
	if l.get("discuri"):
		text += " " + t(AVERTISMENT_DISCURI)
	return text


def textRefuz(l):
	"""De ce nu se alege locul `l`: textul de pe ecran, la OK, si din web."""
	if l.get("motiv") == MOTIV_DISCURI:
		return _(REFUZ_DISCURI)
	if l.get("motiv") == MOTIV_FORMA:
		return _(REFUZ_FORMA) % l["loc"]
	if l.get("motiv"):
		return _(REFUZ_MOTIV) % {"loc": l["loc"], "motiv": _(l["motiv"])}
	return _(REFUZ) % l["loc"]


def publice(stare):
	"""Starea fara octetii fisierelor, pentru web."""
	return {"pe_stick": stare.get("pe_stick", False), "eroare": stare.get("eroare", False),
		"schema": stare.get("schema"), "cerere": stare.get("cerere"), "implicit": stare.get("implicit"),
		"titlu": _(BA_BUTON) if stare.get("schema") == FEL_BA else "",
		"contract_urmatoare": stare.get("contract_urmatoare"),
		"mai_multe_discuri": maiMulteDiscuri(stare),
		"locuri": [{"loc": l["loc"], "imagine": l["imagine"], "acum": l["acum"], "alegere": l["alegere"],
			"pastreaza": bool(l.get('pastreaza')), "pregatire": bool(l.get("pregatire")),
			"ceruta": bool(l.get("ceruta")), "implicit": l.get("implicit"), "buton": _(BA_BUTON) if l.get("pregatire") else "",
			"fel": l["fel"], "strica": bool(l.get("strica")), "discuri": bool(l.get("discuri")),
			"refuz": "" if l["acum"] or l["alegere"] or not (l.get("strica") or l.get("motiv")) else textRefuz(l)}
			for l in stare.get("locuri", [])],
		"randuri": randuri(stare), "nota": nota(stare),
		"incarcator": {"loc": LOC_INCARCATOR, "rand": _(RAND_INCARCATOR)} if stare.get("incarcator") else None}


# ------------------------------------------------------------------ scrierea

def _scrieAtomic(dosar, nume, date):
	"""nume.hds-nou (sau NOU pentru STARTUP), fsync, rename peste `nume`, sync; apoi citit inapoi. True daca e la fel."""
	temp = os.path.join(dosar, NOU if nume == FISIER_STARTUP else nume + ".nou")
	tinta = os.path.join(dosar, nume)
	with open(temp, "wb") as f:
		f.write(date)
		f.flush()
		os.fsync(f.fileno())
	os.replace(temp, tinta)   # rename(2) pe receptor; pe vfat intrarea STARTUP ramane aceeasi
	try:
		fd = os.open(dosar, os.O_RDONLY)
		try:
			os.fsync(fd)
		finally:
			os.close(fd)
	except OSError:
		pass
	if hasattr(os, "sync"):
		os.sync()
	try:
		fd = os.open(tinta, os.O_RDONLY)
		try:
			os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
		finally:
			os.close(fd)
	except (AttributeError, OSError):
		pass
	return _citeste(tinta, MAXIM_STARTUP + 1) == date


def _restaureazaStartup(boot, vechi):
	if vechi != ABSENT:
		return _scrieAtomic(boot, FISIER_STARTUP, vechi)
	try:
		os.unlink(os.path.join(boot, FISIER_STARTUP))
	except FileNotFoundError:
		pass
	if hasattr(os, "sync"):
		os.sync()
	return not os.path.exists(os.path.join(boot, FISIER_STARTUP))


# ------------------------------------------------------------------ Qviart DUAL 4K: partitia flag


SEMN_ALEGERE = "var/run/hds-startup-in-asteptare.json"


def _semnAlegere(vechi, nou, radacina=None):
	"""Jurnal in RAM, inainte de scriere: revenim numai daca interfata reporneste in aceeasi pornire Linux."""
	boot_id = _text(_cale(radacina, "proc/sys/kernel/random/boot_id"), 80).strip()
	if not re.fullmatch(r"[0-9a-fA-F-]{36}", boot_id):
		_log("revenire STARTUP: boot_id indisponibil")
		return True
	cale = _cale(radacina, SEMN_ALEGERE)
	date = {"boot_id": boot_id, "cmdline": linieComanda(radacina),
		"vechi": base64.b64encode(vechi).decode("ascii"), "nou": base64.b64encode(nou).decode("ascii")}
	try:
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		with open(cale + ".nou", "w") as f:
			json.dump(date, f)
			f.flush()
			os.fsync(f.fileno())
		os.replace(cale + ".nou", cale)
		return True
	except (OSError, ValueError) as e:
		_log("revenire STARTUP: %r" % e)
		return False


def reiaPornireIntrerupta(radacina=None, monteaza=None):
	"""Restabileste alegerea dinaintea unei iesiri cazute. Nu atinge o alegere scrisa intre timp de alt program."""
	if os.path.exists(_cale(radacina, DREAM_JURNAL)):
		return _dreamInapoi(radacina)
	cale = _cale(radacina, SEMN_ALEGERE)
	if not os.path.exists(cale):
		return False
	boot, demonteaza = None, None
	try:
		date = json.loads(_text(cale, 20000))
		if not isinstance(date, dict):
			raise ValueError("invalid STARTUP journal")
		if (date.get("boot_id") != _text(_cale(radacina, "proc/sys/kernel/random/boot_id"), 80).strip() or
			date.get("cmdline") != linieComanda(radacina)):
			os.unlink(cale)
			return False
		vechi = base64.b64decode(date["vechi"], validate=True)
		nou = base64.b64decode(date["nou"], validate=True)
		if not nou or len(nou) > MAXIM_STARTUP or len(vechi) > MAXIM_STARTUP:
			raise ValueError("invalid STARTUP journal")
		boot, demonteaza = _deschideBoot(radacina, monteaza)
		if not boot:
			return False
		if _citeste(os.path.join(boot, FISIER_STARTUP), MAXIM_STARTUP + 1) != nou:
			os.unlink(cale)
			return False
		if not _restaureazaStartup(boot, vechi):
			return False
		os.unlink(cale)
		_log("STARTUP pus inapoi dupa iesirea intrerupta in aceeasi pornire")
		return True
	except (OSError, ValueError, KeyError, TypeError) as e:
		_log("reluarea pornirii: %r" % e)
		return False
	finally:
		if demonteaza:
			demonteaza()


# Dream GPT: /data contine STARTUP_N si configuratia meniului incarcatorului.
# Alegerea apartine backendului comun ecranului si paginii /power.
DREAM_CONFIG = "bootconfig.txt"
DREAM_JURNAL = "var/run/hds-dreamboot-in-asteptare.json"


def _dreamBoot(radacina=None):
	if not (_masiniReceptor(radacina) & {"dreamone", "dreamtwo"}):
		return None
	d = _cale(radacina, "data")
	return d if os.path.isfile(os.path.join(d, DREAM_CONFIG)) else None


def _dreamSectiune(config, startup):
	"""Indexul sectiunii care porneste partitia STARTUP, independent de ordinea locurilor."""
	if not startup or startup.get("repetate"):
		return None
	p = startup["p"]
	m = re.fullmatch(r"/dev/mmcblk([01])p([1-9][0-9]*)", p.get("root", ""))
	if not m:
		return None
	sectiuni = re.split(br"(?m)^\[[^\r\n]+\]\r?$", config)[1:]
	potrivite = []
	for i, sectiune in enumerate(sectiuni):
		comenzi = re.findall(br"(?m)^cmd=([^\r\n]+)", sectiune)
		if len(comenzi) != 1:
			continue
		cmd = comenzi[0].decode("ascii", "replace")
		if p.get("rootsubdir"):
			bun = ("root=" + p["root"] in cmd.split() and
				"rootsubdir=" + p["rootsubdir"] in cmd.split())
		elif m[1] == "0":
			bun = bool(re.search(r"\bmmc\s+1:" + m[2] + r"\b", cmd))
		else:
			bun = bool(re.search(r"\bmmc\s+0:1\b", cmd) and re.search(r"/kernel" + m[2] + r"\.img\b", cmd))
		if bun:
			potrivite.append(i)
	return potrivite[0] if len(potrivite) == 1 else None


def _dreamLocuri(radacina=None, monteaza=None, numai=None):
	boot = _dreamBoot(radacina)
	rez = {"locuri": [], "pe_stick": False, "eroare": False, "schema": "dream-gpt"}
	config = _citeste(os.path.join(boot, DREAM_CONFIG), MAXIM_STARTUP + 1) if boot else None
	if not config or len(config) > MAXIM_STARTUP:
		rez["eroare"] = True
		return rez
	cmd = parametri(linieComanda(radacina))
	for n, fisier, date in startupuri(boot, radacina):
		if numai is not None and str(numai) != n:
			continue
		st = citesteStartup(date)
		idx = _dreamSectiune(config, st)
		if idx is None:
			continue
		p = st["p"]
		d, demonteaza = None, None
		try:
			d, demonteaza = (monteaza or _monteazaReal)(
				_cale(radacina, p["root"]) if radacina else p["root"], "ext4", OPTIUNI_CITIRE)
			if not d:
				rez["eroare"] = True
				continue
			sub = p.get("rootsubdir", "")
			if sub and not re.fullmatch(r"linuxrootfs[1-9][0-9]*", sub):
				continue
			sistem = os.path.join(d, sub)
			if not os.path.isdir(os.path.join(sistem, "etc")):
				continue
			acum = cmd.get("root") == p["root"] and cmd.get("rootsubdir", "") == sub
			bun = radacinaValida(sistem)
			rez["locuri"].append({"loc": n, "fel": "dream-gpt", "imagine": numeImagine(sistem),
				"acum": acum, "alegere": bool(bun and not acum), "strica": not bun,
				"fisier": fisier, "date": date, "sectiune": idx, "config": config})
			if acum and p["root"].startswith("/dev/mmcblk1"):
				rez["pe_stick"] = True
		except (IOError, OSError) as e:
			_log("Dream GPT: %r" % (e,))
			rez["eroare"] = True
		finally:
			if demonteaza:
				demonteaza()
	return rez


def _dreamAlege(loc, radacina, monteaza, asteptat):
	lista = _dreamLocuri(radacina, monteaza, numai=loc)["locuri"]
	if not lista:
		return False, _(NEGASIT)
	l = lista[0]
	if asteptat is not None and (l["date"], l["imagine"]) != asteptat:
		return False, _(NEGASIT)
	if l["acum"]:
		return False, _(DEJA)
	if not l["alegere"]:
		return False, textRefuz(l)
	boot = _dreamBoot(radacina)
	config = l["config"]
	if len(re.findall(br"(?m)^default=[0-9]+\r?$", config)) != 1:
		return False, _(EROARE)
	nou_config = re.sub(br"(?m)^(default=)[0-9]+(?=\r?$)", lambda m: m[1] + str(l["sectiune"]).encode(), config)
	vechi = _citeste(os.path.join(boot, FISIER_STARTUP), MAXIM_STARTUP + 1)
	vechi = ABSENT if vechi is None else vechi
	# Recitire dupa montarea locului: nu suprascriem o generatie schimbata intre timp.
	if (_citeste(os.path.join(boot, l["fisier"]), MAXIM_STARTUP + 1) != l["date"] or
		_citeste(os.path.join(boot, DREAM_CONFIG), MAXIM_STARTUP + 1) != config):
		return False, _(NEGASIT)
	jurnal = {"boot_id": _text(_cale(radacina, "proc/sys/kernel/random/boot_id"), 80).strip(),
		"cmdline": linieComanda(radacina), "vechi": [base64.b64encode(x).decode("ascii") for x in (vechi, config)],
		"nou": [base64.b64encode(x).decode("ascii") for x in (l["date"], nou_config)]}
	cale = _cale(radacina, DREAM_JURNAL)
	try:
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		with open(cale + ".nou", "w") as f:
			json.dump(jurnal, f)
			f.flush()
			os.fsync(f.fileno())
		os.replace(cale + ".nou", cale)
		if not _scrieAtomic(boot, FISIER_STARTUP, l["date"]):
			raise OSError("STARTUP")
		if not _scrieAtomic(boot, DREAM_CONFIG, nou_config):
			raise OSError("bootconfig")
		return True, l["imagine"]
	except (IOError, OSError) as e:
		_log("Dream GPT alegere: %r" % (e,))
		try:
			if not _restaureazaStartup(boot, vechi) or not _scrieAtomic(boot, DREAM_CONFIG, config):
				raise OSError("restaurare incompleta")
			if os.path.exists(cale):
				os.unlink(cale)
		except (IOError, OSError) as e:
			_log("Dream GPT revenire: %r" % (e,))
		return False, _(EROARE)


def _dreamInapoi(radacina=None):
	cale = _cale(radacina, DREAM_JURNAL)
	boot = _dreamBoot(radacina)
	try:
		j = json.loads(_text(cale, 30000))
		if (j["boot_id"] != _text(_cale(radacina, "proc/sys/kernel/random/boot_id"), 80).strip() or
			j["cmdline"] != linieComanda(radacina)):
			os.unlink(cale)
			return False
		if not boot:
			return False
		vechi = [base64.b64decode(x, validate=True) for x in j["vechi"]]
		nou = [base64.b64decode(x, validate=True) for x in j["nou"]]
		if len(vechi) != 2 or len(nou) != 2:
			return False
		curent = [_citeste(os.path.join(boot, n), MAXIM_STARTUP + 1) for n in (FISIER_STARTUP, DREAM_CONFIG)]
		# Si o tranzactie intrerupta intre cele doua scrieri poate fi refacuta.
		if any(c not in (v, n, None if v == ABSENT else v) for c, v, n in zip(curent, vechi, nou)):
			return False
		if not _restaureazaStartup(boot, vechi[0]) or not _scrieAtomic(boot, DREAM_CONFIG, vechi[1]):
			return False
		os.unlink(cale)
		return True
	except (IOError, OSError, ValueError, KeyError, TypeError) as e:
		_log("Dream GPT inapoi: %r" % (e,))
		return False


def _dual(radacina=None):
	"""(linia de comanda, dispozitivul partitiei flag) pe Qviart DUAL 4K: MACHINEBUILD=dual si OEM=dags in linia de
	comanda, iar in blkdevparts flag (1 MiB), linuxkernel1-4 si rootfs. None pe orice alt receptor."""
	cmd = parametri(linieComanda(radacina))
	if cmd.get("MACHINEBUILD") != "dual" or cmd.get("OEM") != "dags":
		return None
	blk = cmd.get("blkdevparts", "")
	dev, marime = dispozitivPartitie(blk, FLAG_PARTITIE)
	if not dev or marime != FLAG_MARIME or not dispozitivPartitie(blk, "rootfs")[0]:
		return None
	if not all(dispozitivPartitie(blk, "linuxkernel%d" % k)[0] for k in FLAG_LOCURI):
		return None
	return cmd, dev


def _flagSigur(dev, radacina=None):
	"""Calea de scris a partitiei flag, numai daca e chiar ea: /dev/mmcblk0pN, in /proc/partitions cu 1 MiB,
	/dev/block/by-name/flag (cand exista) duce la ea si e un dispozitiv bloc (pe receptorul fals al probelor: un fisier
	obisnuit). None altfel."""
	if not re.fullmatch(r"/dev/mmcblk0p[1-9][0-9]*", dev or ""):
		return None
	if not any(len(c) == 4 and c[3] == dev[5:] and c[2] == str(FLAG_MARIME // 1024)
		for c in (rand.split() for rand in _text(_cale(radacina, "proc/partitions")).splitlines())):
		return None
	cale = _cale(radacina, dev)
	legatura = _cale(radacina, FLAG_LEGATURA)
	if os.path.lexists(legatura) and os.path.realpath(legatura) != os.path.realpath(cale):
		return None
	try:
		mod = os.stat(cale).st_mode
	except OSError:
		return None
	bun = stat.S_ISREG(mod) if radacina else stat.S_ISBLK(mod)
	return cale if bun else None


def _citesteFlag(cale):
	"""Primul octet al partitiei flag (0-255) sau None."""
	d = _citeste(cale, 1)
	return d[0] if d and len(d) == 1 else None


def _scrieFlag(cale, valoare):
	"""Un singur octet la inceputul partitiei: fara O_CREAT (o cale gresita nu devine fisier nou) si fara O_TRUNC; fsync,
	apoi citit inapoi. True daca e la fel."""
	if isinstance(valoare, bool) or not isinstance(valoare, int) or not 0 <= valoare <= 255:
		return False
	fd = os.open(cale, os.O_WRONLY | getattr(os, "O_BINARY", 0))
	try:
		if os.lseek(fd, 0, os.SEEK_SET) != 0 or os.write(fd, bytes((valoare,))) != 1:
			return False
		os.fsync(fd)
	finally:
		os.close(fd)
	try:
		fd = os.open(cale, os.O_RDONLY)
		try:
			os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
		finally:
			os.close(fd)
	except (AttributeError, OSError):
		pass
	return _citesteFlag(cale) == valoare


def _locuriFlag(dual, radacina=None, monteaza=None, numai=None):
	"""Locurile DUAL 4K din blkdevparts: 1-4 in rootfs/linuxrootfsK (ca locurile SF8008), apoi Android (locul 0) cand
	partitia boot are un nucleu uImage valid. Fara fisierele STARTUP."""
	cmd = dual[0]
	blk = cmd["blkdevparts"]
	rad, _m = dispozitivPartitie(blk, "rootfs")
	rez = {"locuri": [], "pe_stick": False, "eroare": False}
	emmc = []
	for k in FLAG_LOCURI:
		if numai is not None and str(numai) != str(k):
			continue
		nucleu, marime = dispozitivPartitie(blk, "linuxkernel%d" % k)
		emmc.append((str(k), FLAG_PARTITIE, b"flag=%d\n" % k, (str(k), nucleu, marime, rad, "linuxrootfs%d" % k)))
	_locuriEmmc(rez, emmc, cmd, _montate(radacina), radacina, monteaza)
	for l in rez["locuri"]:
		l["fel"] = "flag"
	if numai is None or str(numai) == str(LOC_ANDROID):
		nucleu, marime = dispozitivPartitie(blk, "boot")
		if nucleu and dispozitivPartitie(blk, "system")[0] and nucleuValid(_cale(radacina, nucleu), marime):
			rez["locuri"].append({"loc": str(LOC_ANDROID), "fel": "flag", "imagine": ANDROID, "acum": False,
				"alegere": True, "strica": False, "fisier": FLAG_PARTITIE, "date": b"flag=0\n"})
	rez["locuri"].sort(key=lambda l: int(l["loc"]))
	return rez


def _alegeFlag(l, radacina=None):
	"""Scrie numarul locului (0-4) in primul octet al partitiei flag. (True, imaginea) sau (False, motivul)."""
	dual = _dual(radacina)
	loc = str(l.get("loc", ""))
	valoare = int(loc) if loc.isdigit() and len(loc) == 1 else -1
	if not dual or not (valoare == LOC_ANDROID or valoare in FLAG_LOCURI):
		return False, _(EROARE)
	cale = _flagSigur(dual[1], radacina)
	if not cale:
		return False, _(EROARE)
	vechi = None
	try:
		vechi = _citesteFlag(cale)
		if vechi is None:
			return False, _(EROARE)
		if not _scrieFlag(cale, valoare):
			_scrieFlag(cale, vechi)
			return False, _(EROARE)
	except (IOError, OSError) as e:
		_log("flag: %r" % e)
		if vechi is not None:
			try:
				_scrieFlag(cale, vechi)
			except (IOError, OSError):
				pass
		return False, _(EROARE)
	del _flagVechi[:]
	_flagVechi.append((dual[1], vechi))
	_log("flag = %d (%s), inainte %d" % (valoare, l["imagine"], vechi))
	return True, l["imagine"]


def _inapoiFlag(radacina=None):
	"""Octetul flag de dinainte de ultima alegere, pus la loc. True daca s-a pus."""
	dual = _dual(radacina)
	if not dual or not _flagVechi or _flagVechi[0][0] != dual[1]:
		return False
	cale = _flagSigur(dual[1], radacina)
	if not cale:
		return False
	try:
		ok = _scrieFlag(cale, _flagVechi[0][1])
	except (IOError, OSError) as e:
		_log("flag inapoi: %r" % e)
		return False
	if ok:
		del _flagVechi[:]
	_log("flag pus inapoi: %s" % ok)
	return ok


def alege(loc, radacina=None, monteaza=None, asteptat=None, revenire=False):
	"""Scrie STARTUP din STARTUP_<loc> dupa o verificare din nou a locului. (True, imaginea) sau (False, motivul)."""
	if _dreamBoot(radacina):
		return _dreamAlege(loc, radacina, monteaza, asteptat)
	if _stareGtMedia(radacina) is not None:
		from Components.HdsGtMediaBoot import MOTIV_MENIU
		return False, _(MOTIV_MENIU)
	stare = locuri(radacina, monteaza, numai=loc)
	gasit = [l for l in stare["locuri"] if l["loc"] == str(loc)]
	if not gasit:
		return False, _(NEGASIT)
	l = gasit[0]
	if asteptat is not None and (l.get("date"), l["imagine"]) != asteptat:
		return False, _(NEGASIT)
	if l["acum"]:
		stare = locuri(radacina, monteaza)
		curente = [x for x in stare['locuri'] if x['loc'] == str(loc) and x.get('pastreaza')]
		if not curente or curente[0].get('date') != l.get('date'):
			return False, _(DEJA)
		l = curente[0]
	if not l["alegere"] and not l.get('pastreaza'):
		return False, textRefuz(l)
	if l["fel"] == "flag":
		return _alegeFlag(l, radacina)
	boot, demonteaza = _deschideBoot(radacina, monteaza)
	if not boot:
		return False, _(EROARE)
	try:
		date = _citeste(os.path.join(boot, l["fisier"]), MAXIM_STARTUP + 1)
		st, cmd = citesteStartup(date), parametri(linieComanda(radacina))
		if date != l["date"]:
			return False, _(EROARE)
		scris = date   # MBT0412A: STARTUP_N exact, sau cu root=UUID= (_radacinaStabila) cand sunt mai multe discuri
		if l["fel"] == "android-fastboot":
			if not _androidFastboot(boot, cmd, radacina):
				return False, _(EROARE)
		elif l["fel"] == "emmc":
			if not _verificaNativ(st, cmd, radacina):
				return False, _(EROARE)
		elif l["fel"] == FEL_CHKROOT:
			# MLB0912A: acelasi fisier, aceeasi forma; locul a fost verificat din nou de locuri(numai=loc) mai sus
			c = verificaChkroot(st, cmd, radacina)
			if not c or c[3] != l.get("radacina") or c[0] != str(loc):
				return False, _(EROARE)
		elif l["fel"] == "kexec":
			nou = _locKexec(str(loc), l["fisier"], date, cmd,
				_montate(radacina), radacina, monteaza)
			valida_acum = bool(nou and l.get('pastreaza') and nou.get('acum') and not nou.get('strica') and not nou.get('motiv'))
			if (not nou or not (nou["alegere"] or valida_acum) or nou.get("radacina") != l.get("radacina") or
				nou["imagine"] != l["imagine"]):
				return False, textRefuz(nou) if nou else _(NEGASIT)
			if nou.get("discuri"):
				# initramfs-ul kexec cauta UUID= cu blkid; kernel= e socotit de la radacina partitiei, deci ramane bun
				uuid = _uuidUnic(nou["radacina"], radacina)
				scris = (_cuRadacina(date, "UUID=" + uuid) if uuid else None) or date
				if scris == date:
					_log("mai multe discuri, %s: fara UUID unic, deci copia exacta a locului" % nou["radacina"])
		elif not verificaDisc(st, cmd, radacina):
			return False, _(EROARE)
		if l["fel"] == "stick":
			# Discul poate fi scos sau UUID-ul poate indica alt suport intre citire
			# si alegere. Recitim si sistemul, nu doar forma STARTUP.
			discuri, part = discuriScoase(radacina)
			nou = _locDisc(str(loc), l["fisier"], date, st, cmd, discuri, part,
				_montate(radacina), radacina, monteaza)
			if not nou or not nou["alegere"]:
				return False, textRefuz(nou) if nou else _(NEGASIT)
			if nou.get("radacina") != l.get("radacina") or nou["imagine"] != l["imagine"]:
				return False, _(EROARE)
			if nou.get("discuri"):
				ref = _radacinaStabila(cmd, nou.get("nucleu", ""), nou.get("marime_nucleu"), nou["radacina"], radacina)
				scris = (_cuRadacina(date, ref) if ref else None) or date
		vechi = _citeste(os.path.join(boot, FISIER_STARTUP), MAXIM_STARTUP + 1)
		vechi = ABSENT if vechi is None else vechi
		if not _scrieAtomic(boot, COPIE, vechi):
			return False, _(EROARE)
		if revenire and not _semnAlegere(vechi, scris, radacina):
			return False, _(EROARE)
		if not _scrieAtomic(boot, FISIER_STARTUP, scris):
			_restaureazaStartup(boot, vechi)
			return False, _(EROARE)
		_log("STARTUP = %s (%s)%s" % (l["fisier"], l["imagine"], "" if scris == date else
			", cu root=UUID= in loc de numele discului (mai multe discuri)"))
		return True, l["imagine"]
	except (IOError, OSError) as e:
		_log("scrierea: %r" % e)
		return False, _(EROARE)
	finally:
		if demonteaza:
			demonteaza()


def inapoi(radacina=None, monteaza=None):
	"""STARTUP inapoi din STARTUP.hds-inainte (repornirea a fost oprita pe ecran). True daca s-a pus la loc.
	Pe DUAL 4K: octetul flag de dinainte de alegere."""
	if os.path.exists(_cale(radacina, DREAM_JURNAL)):
		return _dreamInapoi(radacina)
	if _dual(radacina):
		return _inapoiFlag(radacina)
	boot, demonteaza = _deschideBoot(radacina, monteaza)
	if not boot:
		return False
	try:
		vechi = _citeste(os.path.join(boot, COPIE), MAXIM_STARTUP + 1)
		if vechi is None or vechi != ABSENT and not citesteStartup(vechi):
			return False
		ok = _restaureazaStartup(boot, vechi)
		_log("STARTUP pus inapoi: %s" % ok)
		return ok
	except (IOError, OSError) as e:
		_log("inapoi: %r" % e)
		return False
	finally:
		if demonteaza:
			demonteaza()


def reporneste(sesiune, loc, dupa_ms=0, fabrica_ceas=None, radacina=None, monteaza=None, Standby=None, asteptat=None):
	"""Scrie alegerea, apoi TryQuitMainloop(2) pe receptor (dupa `dupa_ms`). Daca omul spune Nu la intrebarea de pe
	ecran (o inregistrare, o lucrare), fereastra se inchide cu apel inapoi si STARTUP se pune la loc; la Da enigma2 iese
	si apelul nu mai vine. (True, imaginea) sau (False, motivul)."""
	if sesiune is None or _alegereFundal:
		return False, _(EROARE)
	stare = locuri(radacina, monteaza, numai=loc)
	curenta = any(l['loc'] == str(loc) and l.get('acum') for l in stare.get('locuri', ()))
	ok, text = alege(loc, radacina, monteaza, asteptat=asteptat, revenire=not curenta)
	if not ok:
		return ok, text
	if curenta:
		return True, _(PASTRATA)
	return _repornesteAles(sesiune, text, dupa_ms, fabrica_ceas, Standby,
		lambda *_a: inapoi(radacina, monteaza))


def _repornesteAles(sesiune, text, dupa_ms, fabrica_ceas, Standby, renuntat):

	def acum():
		try:
			S = Standby
			if S is None:
				from Screens import Standby as S
			sesiune.openWithCallback(renuntat, S.TryQuitMainloop, 2)
		except Exception as e:
			_log("repornirea: %r" % e)
			renuntat()

	if dupa_ms <= 0:
		acum()
	else:
		from Components import HdsAlimentare
		HdsAlimentare.programeaza(acum, dupa_ms, fabrica_ceas, nume="pornire-multipla")
	return True, text


_alegereFundal = {}


def repornesteFundal(sesiune, loc, dupa_ms=0, fabrica_ceas=None, radacina=None, monteaza=None,
		Standby=None, asteptat=None, rezultat=None, fir=None, interfata=None):
	"""Aceeasi alegere si repornire; scrierea si anularea pe lucrator, rezultatul pe interfata."""
	if sesiune is None or _alegereFundal or _OPERATIE.get("lucreaza"):
		return False, _(EROARE)
	fir, interfata = fir or _pePeFir, interfata or _peInterfata
	_alegereFundal["ocupat"] = True

	def anunta(ok, text):
		if rezultat is not None:
			rezultat(ok, text)

	def pusLaLoc(ok):
		_alegereFundal.clear()
		if not ok:
			anunta(False, _(EROARE))

	def renuntat(*_a):
		def pune():
			try:
				ok = inapoi(radacina, monteaza)
			except Exception as exc:
				_log("alegerea inapoi: %r" % exc)
				ok = False
			interfata(pusLaLoc, ok)
		try:
			fir(pune)
		except Exception:
			pusLaLoc(False)

	def gata(ok, text, curenta):
		if not ok:
			_alegereFundal.clear()
			anunta(False, text)
			return
		if curenta:
			_alegereFundal.clear()
			anunta(True, _(PASTRATA))
			return
		try:
			_repornesteAles(sesiune, text, dupa_ms, fabrica_ceas, Standby, renuntat)
		except Exception:
			renuntat()
			anunta(False, _(EROARE))
			return
		anunta(True, text)

	def lucreaza():
		curenta = False
		try:
			stare = locuri(radacina, monteaza, numai=loc)
			curenta = any(l['loc'] == str(loc) and l.get('acum') for l in stare.get('locuri', ()))
			ok, text = alege(loc, radacina, monteaza, asteptat=asteptat, revenire=not curenta)
		except Exception as exc:
			_log("alegerea: %r" % exc)
			ok, text = False, _(EROARE)
		interfata(gata, ok, text, curenta)

	try:
		fir(lucreaza)
	except Exception:
		_alegereFundal.clear()
		return False, _(EROARE)
	return True, ""

# ------------------------------------------------------------------ pornirea in incarcator (BLD5)
# Runda 2: scrierea si punerea la loc ruleaza pe un fir (montare, fsync, sync nu tin interfata), rezultatul vine inapoi
# pe firul interfetei; STARTUP_ONCE de dinainte se pastreaza intreg (pana la MAXIM_O_DATA) si o singura data pe toata
# operatia: o a doua cerere inainte de repornire nu ia drept "vechi" comanda scrisa de prima.
MAXIM_O_DATA = 1024 * 1024
GATA_DEJA_INCARCATOR = N_("Pornirea în încărcător se pregătește deja.")
NEREPUS_INCARCATOR = N_("Nu am putut anula pornirea în încărcător: la pornirea următoare receptorul poate intra în "
	"încărcător. Încearcă din nou, din Repornește în altă imagine.")
_OPERATIE = {}   # "lucreaza": un fir scrie acum; "vechi", "scris": starea de dinainte si ce am pus, pana la repornire sau Nu


def _stergeTemp(boot):
	try:
		os.unlink(os.path.join(boot, O_DATA + ".nou"))
	except OSError:
		pass


def _citesteOData(boot):
	"""(True, octetii lui STARTUP_ONCE sau ABSENT) sau (False, None) cand fisierul exista, dar nu se poate citi intreg."""
	cale = os.path.join(boot, O_DATA)
	if not os.path.lexists(cale):
		return True, ABSENT
	try:
		with open(cale, "rb") as f:
			date = f.read(MAXIM_O_DATA + 1)
	except (IOError, OSError) as e:
		_log("incarcator: STARTUP_ONCE necitit: %r" % e)
		return False, None
	if len(date) > MAXIM_O_DATA:
		return False, None
	return True, date


def _scrieOData(boot, date):
	"""STARTUP_ONCE.nou, fsync, rename peste STARTUP_ONCE, sync, citit inapoi intreg. True daca e la fel."""
	temp = os.path.join(boot, O_DATA + ".nou")
	tinta = os.path.join(boot, O_DATA)
	try:
		with open(temp, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.replace(temp, tinta)
		if hasattr(os, "sync"):
			os.sync()
	except (IOError, OSError) as e:
		_log("incarcator: %r" % e)
		_stergeTemp(boot)
		return False
	ok, citit = _citesteOData(boot)
	return ok and citit == date


def _puneOData(boot, vechi):
	"""STARTUP_ONCE ca inainte: octetii vechi sau lipsa lui. True daca e cum era."""
	if vechi == ABSENT:
		try:
			os.unlink(os.path.join(boot, O_DATA))
		except FileNotFoundError:
			pass
		except OSError as e:
			_log("incarcator inapoi: %r" % e)
			return False
		if hasattr(os, "sync"):
			os.sync()
		return not os.path.lexists(os.path.join(boot, O_DATA))
	return _scrieOData(boot, vechi)


def _alegeIncarcator(radacina, monteaza, asteptat):
	if _dual(radacina):
		return False, _(FARA_INCARCATOR), None
	boot, demonteaza = _deschideBoot(radacina, monteaza)
	if not boot:
		return False, _(EROARE), None
	try:
		if boot == _dosarKexec(radacina):
			return False, _(FARA_INCARCATOR), None
		l = _incarcatorDin(boot, radacina)
		if not l:
			return False, _(FARA_INCARCATOR), None
		if asteptat is not None and l["date"] != asteptat:
			return False, _(NEGASIT), None
		ok, acum = _citesteOData(boot)
		if not ok:
			return False, _(EROARE), None
		if _OPERATIE.get("scris") is not None and acum == _OPERATIE["scris"]:
			vechi = _OPERATIE["vechi"]   # o cerere de dinainte a pus-o deja: starea de la inceput ramane
		else:
			vechi = acum
		if acum != l["date"] and not _scrieOData(boot, l["date"]):
			_puneOData(boot, acum)
			return False, _(EROARE), None
		_log("STARTUP_ONCE = %s (incarcatorul, o singura pornire)" % RECOVERY)
		return True, _(GATA_INCARCATOR), (vechi, l["date"])
	finally:
		if demonteaza:
			demonteaza()


def alegeIncarcator(radacina=None, monteaza=None, asteptat=None):
	"""STARTUP_ONCE = STARTUP_RECOVERY (octet cu octet), dupa o citire din nou. (True, text, (vechi, scris)) sau (False,
	motivul, None); `vechi` = STARTUP_ONCE de la inceputul operatiei (ABSENT cand nu era), `scris` = octetii pusi, pentru
	inapoiIncarcator. STARTUP nu se atinge. Nu ridica exceptii (montarea, /tmp plin, citirea: motivul EROARE)."""
	try:
		return _alegeIncarcator(radacina, monteaza, asteptat)
	except Exception as e:
		_log("incarcator: %r" % e)
		return False, _(EROARE), None


def inapoiIncarcator(vechi, scris, radacina=None, monteaza=None):
	"""Repornirea a fost oprita pe ecran: STARTUP_ONCE inapoi cum era, numai daca e tot cel scris de noi. STARTUP si
	STARTUP.hds-inainte nu se ating. True daca s-a pus la loc. Nu ridica exceptii."""
	try:
		boot, demonteaza = _deschideBoot(radacina, monteaza)
		if not boot:
			return False
		try:
			ok, acum = _citesteOData(boot)
			if not ok:
				return False
			if acum != scris:
				# altcineva a scris intre timp STARTUP_ONCE: nu-l atingem, iar starea noastra nu mai conteaza
				_OPERATIE.pop("vechi", None)
				_OPERATIE.pop("scris", None)
				return False
			ok = _puneOData(boot, vechi)
			_log("STARTUP_ONCE pus inapoi: %s" % ok)
			if ok:
				_OPERATIE.pop("vechi", None)
				_OPERATIE.pop("scris", None)
			return ok
		finally:
			if demonteaza:
				demonteaza()
	except Exception as e:
		_log("incarcator inapoi: %r" % e)
		return False


def _pePeFir(lucru):
	import _thread
	_thread.start_new_thread(lucru, ())


def _peInterfata(functie, *argumente):
	from twisted.internet import reactor
	reactor.callFromThread(functie, *argumente)


def pornesteIncarcator(sesiune, dupa_ms=0, fabrica_ceas=None, radacina=None, monteaza=None, Standby=None, asteptat=None,
		rezultat=None, fir=None, interfata=None):
	"""Ca reporneste(), pentru incarcator. Scrierea (alegeIncarcator) ruleaza pe un fir; pe firul interfetei urmeaza
	TryQuitMainloop(2) dupa `dupa_ms` si rezultat(ok, text). La Nu pe ecran se pune la loc numai STARTUP_ONCE, tot pe un
	fir. Intoarce imediat (True, text) cand a pornit lucrul, (False, motivul) altfel. `fir` si `interfata`: pentru probe."""
	if sesiune is None:
		return False, _(EROARE)
	if _OPERATIE.get("lucreaza") or _alegereFundal:
		return False, _(GATA_DEJA_INCARCATOR)
	fir = fir or _pePeFir
	interfata = interfata or _peInterfata
	_OPERATIE["lucreaza"] = True

	def gata(ok, text, inainte):
		_OPERATIE.pop("lucreaza", None)
		if not ok:
			if rezultat:
				rezultat(False, text)
			return
		vechi, scris = inainte
		_OPERATIE["vechi"], _OPERATIE["scris"] = vechi, scris

		def pusLaLoc(ok):
			_OPERATIE.pop("lucreaza", None)
			if not ok and rezultat:
				rezultat(False, _(NEREPUS_INCARCATOR))

		def renuntat(*_a):
			_OPERATIE["lucreaza"] = True   # o alegere noua asteapta sfarsitul punerii la loc

			def pune():
				interfata(pusLaLoc, inapoiIncarcator(vechi, scris, radacina, monteaza))
			try:
				fir(pune)
			except Exception as e:
				_log("incarcator inapoi: %r" % e)
				pusLaLoc(False)

		def acum():
			try:
				S = Standby
				if S is None:
					from Screens import Standby as S
				sesiune.openWithCallback(renuntat, S.TryQuitMainloop, 2)
			except Exception as e:
				_log("repornirea: %r" % e)
				renuntat()

		if dupa_ms <= 0:
			acum()
		else:
			from Components import HdsAlimentare
			HdsAlimentare.programeaza(acum, dupa_ms, fabrica_ceas, nume="pornire-incarcator")
		if rezultat:
			rezultat(True, text)

	def lucreaza():
		ok, text, inainte = alegeIncarcator(radacina, monteaza, asteptat)
		interfata(gata, ok, text, inainte)

	try:
		fir(lucreaza)
	except Exception as e:
		_OPERATIE.pop("lucreaza", None)
		_log("incarcator: %r" % e)
		return False, _(EROARE)
	return True, _(GATA_INCARCATOR)

# ------------------------------------------------------------------ instalarea pornirii multiple kexec pe Vu+ 4K
# (KXC, 15.11.2026; forum 1269 si doi testeri Vu+ 4K). Fisierele vin din pachetul kexec-multiboot-<masina> al feedului
# extern (reteta oe-build/meta-pluginuri-externe/recipes-kernel/kexec-multiboot, din github.com/oe-alliance/
# kexec-multiboot, GPL-2.0 si MIT): /usr/bin/kernel_auto.bin
# (nucleul placii cu initramfs-ul de prima etapa si meniul de pornire), /usr/bin/STARTUP.cpio.gz (a doua etapa) si
# /usr/share/kexec-multiboot/model (masina pentru care sunt).
# Forma: ca managerul OE-Alliance (KexecInit). Imaginea de acum ramane in radacina flash ca Recovery (locul 0,
# rootsubdir=linuxrootfs0, nucleul ei copiat in /zImage); locurile 1-3 (linuxrootfsN in radacina flash) raman goale pentru
# imagini noi (Imagini online le scrie acolo), iar locurile de pe USB sau HDD le pun alte imagini. Nimic nu se copiaza.
# Pasii, fiecare verificat inainte de urmatorul; scrierea partitiei nucleului e ULTIMA:
#  1. placa din /proc/device-tree/bolt/board e un Vu+ 4K cunoscut (partitiile din tabelul de mai jos, aceleasi ca in
#     scriptul kexec-multiboot-recovery al autorilor), iar fisierul model al pachetului spune aceeasi masina;
#  2. receptorul porneste direct din flash (root= din linia de comanda e partitia radacinii placii si / e montat ext4 rw
#     din ea), fara kexec=1 si fara rootsubdir, fara STARTUP* in / si in /boot: o pornire multipla pusa deja nu se atinge;
#  3. kernel_auto.bin e un zImage ARM care incape in partitia nucleului, STARTUP.cpio.gz e gzip, iar in partitia nucleului
#     e acum un zImage ARM (dovada ca e chiar partitia nucleului); destul loc in / pentru copie;
#  4. /zImage = partitia nucleului de acum, citita inapoi si comparata; /STARTUP.cpio.gz copiat si comparat;
#  5. STARTUP_RECOVERY, STARTUP_1..3 si STARTUP scrise atomic (_scrieAtomic);
#  6. kernel_auto.bin scris in partitia nucleului, fsync, citit inapoi si comparat; la o nepotrivire se scrie la loc
#     nucleul vechi si se sterg fisierele puse de noi (receptorul ramane cum era).
# Dupa repornire, Reporneste in alta imagine arata Recovery (imaginea de acum); locurile goale nu apar.
KEXEC_PLACI = {   # placa BOLT -> (masina, partitia nucleului, partitia radacinii)
	"solo4k": ("vusolo4k", "mmcblk0p1", "mmcblk0p4"),
	"uno4k": ("vuuno4k", "mmcblk0p1", "mmcblk0p4"),
	"uno4kse": ("vuuno4kse", "mmcblk0p1", "mmcblk0p4"),
	"ultimo4k": ("vuultimo4k", "mmcblk0p1", "mmcblk0p4"),
	"zero4k": ("vuzero4k", "mmcblk0p4", "mmcblk0p7"),
	"duo4k": ("vuduo4k", "mmcblk0p6", "mmcblk0p9"),
	"duo4kse": ("vuduo4kse", "mmcblk0p6", "mmcblk0p9"),
}
KEXEC_NUCLEU = "usr/bin/kernel_auto.bin"
KEXEC_INITRD = "usr/bin/STARTUP.cpio.gz"
KEXEC_MODEL = "usr/share/kexec-multiboot/model"
KEXEC_MANIFEST = 'usr/share/kexec-multiboot/payload.json'
KEXEC_FARA_MANIFEST = N_('Pachetul încărcătorului nu are manifestul verificat pentru acest model. Actualizează pachetul modelului.')
KEXEC_ACTUALIZARE = N_('Actualizează încărcătorul Kexec')
KEXEC_ACT_DESPRE = N_('Se actualizează doar încărcătorul din partiția nucleului. Se păstrează o copie verificată a încărcătorului vechi. Recovery, șabloanele STARTUP și imaginile se păstrează.')
KEXEC_ACT_INTREBARE = N_('Actualizez încărcătorul Kexec din partiția nucleului? Nu opri receptorul în timpul scrierii. Continui?')
KEXEC_PACHET = "kexec-multiboot-%s"
KEXEC_COPIE = "zImage"
KEXEC_GAZDA_MANIFEST = "STARTUP.hds-kexec-gazda.json"
_kexecLucrare = _kexec_actualizare_lock
# Fisierul-semn pus de tester: pana la prima proba pe un Vu+ 4K adevarat intrarea (meniul Putere, cardul din
# /power) apare numai cu el sau cu pachetul masinii instalat deja (KXH 15.11.2026).
KEXEC_SEMN_PROBA = "etc/enigma2/hds-kexec-proba"
KEXEC_MARGINE = 4 * 1024 * 1024        # loc ramas liber in / dupa copii
KEXEC_NUCLEU_MAXIM = 64 * 1024 * 1024  # nicio partitie de nucleu Vu+ 4K nu e mai mare
KEXEC_SABLOANE = (
	(RECOVERY, "kernel=/zImage root=/dev/%(rad)s rootsubdir=linuxrootfs0"),
	("STARTUP_1", "kernel=/linuxrootfs1/zImage root=/dev/%(rad)s rootsubdir=linuxrootfs1"),
	("STARTUP_2", "kernel=/linuxrootfs2/zImage root=/dev/%(rad)s rootsubdir=linuxrootfs2"),
	("STARTUP_3", "kernel=/linuxrootfs3/zImage root=/dev/%(rad)s rootsubdir=linuxrootfs3"),
	(FISIER_STARTUP, "kernel=/zImage root=/dev/%(rad)s rootsubdir=linuxrootfs0"),
)
KEXEC_TITLU = N_("Pornire multiplă Vu+ (Kexec)")
KEXEC_DESPRE = N_("Pornirea multiplă Kexec ține mai multe imagini pe receptor. Imaginea de acum rămâne în memorie ca "
	"Recovery, iar în locurile 1, 2 și 3 (și pe stick sau HDD) poți pune alte imagini. Alegi imaginea din Repornește în "
	"altă imagine sau din meniul de la pornire (tasta MENU). Instalarea descarcă fișierele, scrie încărcătorul Kexec în "
	"partiția nucleului (nucleul de acum rămâne păstrat pentru Recovery) și repornește receptorul.")
KEXEC_BUTON = N_("Instalează")
KEXEC_INTREBARE = N_("Instalez pornirea multiplă Kexec? Receptorul scrie încărcătorul Kexec în partiția nucleului și "
	"repornește. Nu-l opri în timpul instalării. Continui?")
KEXEC_DESCARC = N_("Descarc fișierele pornirii multiple...")
KEXEC_SCRIU = N_("Instalez pornirea multiplă. Nu opri receptorul...")
KEXEC_GATA = N_("Pornirea multiplă Kexec e instalată. Receptorul repornește.")
KEXEC_DEJA = N_("Pornirea multiplă Kexec e deja instalată pe acest receptor.")
KEXEC_RAMAS = N_("Kexec startup files are present, but this boot is not using Kexec. Restart into Kexec or restore the loader before installing again. The installation is stopped to protect the existing images.")
KEXEC_NU_FLASH = N_("Receptorul nu pornește acum direct din memoria lui, deci nu instalez pornirea multiplă.")
KEXEC_NU_VU = N_("Pornirea multiplă Kexec se instalează numai pe receptoarele Vu+ 4K.")
KEXEC_FARA_PACHET = N_("Nu am putut descărca fișierele pornirii multiple. Verifică internetul și încearcă din nou.")
KEXEC_ALT_MODEL = N_("Fișierele pornirii multiple sunt pentru alt receptor, deci nu le scriu.")
KEXEC_FISIERE_RELE = N_("Fișierele pornirii multiple nu sunt bune, deci nu le scriu.")
KEXEC_NUCLEU_NECUNOSCUT = N_("Nu recunosc nucleul din partiția receptorului, deci nu scriu nimic.")
KEXEC_LOC = N_("Nu e destul loc liber în memoria receptorului pentru copia nucleului.")
KEXEC_EROARE = N_("Instalarea nu a reușit. Receptorul rămâne cum era.")
KEXEC_NEREPUS = N_("Scrierea nucleului a eșuat și nucleul vechi nu s-a putut pune la loc. Nu reporni receptorul: pune "
	"imaginea Vu+ pe un stick USB și pornește receptorul de pe el.")

KEXEC_SCOATE = N_("Dezinstalează Kexec")
KEXEC_SCOATE_INTREBARE = N_("Dezinstalez Kexec și refac pornirea directă în imaginea Recovery? Celelalte imagini rămân pe disc, dar intrările lor de pornire sunt scoase. Nu opri receptorul. Continui?")
KEXEC_SCOATE_GATA = N_("Kexec este dezinstalat. Nucleul Recovery este verificat în partiție. Poți reporni receptorul.")
KEXEC_SCOATE_REFUZ = N_("Nu am o copie verificată a nucleului acestui receptor. Nu dezinstalez Kexec. Pornește imaginea Recovery sau cere asistență.")
KEXEC_SCOATE_EROARE = N_("Nu am terminat dezinstalarea. Copia nucleului și intrările de pornire sunt păstrate. Nu reporni receptorul; cere asistență.")


def _kexecDateGazda(radacina=None):
    placa = kexecPlaca(radacina)
    if placa is None:
        return None
    masina, nucleu, rad = placa
    cmd = parametri(linieComanda(radacina))
    recovery = (cmd.get("kexec") == "1" and cmd.get("root") == "/dev/" + rad and
        cmd.get("rootsubdir") == "linuxrootfs0" and cmd.get("kernel") == "/zImage")
    if not recovery and not _kexecDinFlash(rad, radacina):
        return None
    # Recovery este radacina flash insasi; nu scriem din linuxrootfs1..N sau USB.
    mounts = [c.split() for c in _text(_cale(radacina,"proc/mounts")).splitlines()]
    if not any(len(c)>=4 and c[1]=="/" and c[0] in ("/dev/"+rad,"/dev/root") and
            c[2]=="ext4" and "rw" in c[3].split(",") for c in mounts):
        return None
    dosar = _cale(radacina,"/")
    meta = os.path.join(dosar,KEXEC_GAZDA_MANIFEST)
    copie = os.path.join(dosar,KEXEC_COPIE)
    if os.path.islink(meta) or os.path.islink(copie):
        return None
    try:
        m=json.loads(_citeste(meta,4097).decode("utf-8"))
        size=_marimePartitie("/dev/"+nucleu,radacina)
        if (m.get("v")!=1 or m.get("masina")!=masina or m.get("nucleu")!=nucleu or m.get("rad")!=rad or
            not size or size > KEXEC_NUCLEU_MAXIM or m.get("marime")!=size or os.path.getsize(copie)!=size or
            not re.match(r"^[0-9a-f]{64}$",m.get("sha256","")) or
            not re.match(r"^[0-9a-f]{64}$",m.get("incarcator_sha256",""))):
            return None
        return dosar,m
    except (ValueError,TypeError,AttributeError,OSError):
        return None


def kexecDezinstalabil(radacina=None):
    return _kexecDateGazda(radacina) is not None


def kexecDezinstaleaza(radacina=None):
    """Restaurare cu readback inainte de scoaterea STARTUP. Repetabila dupa o oprire intre cei doi pasi."""
    if not _kexecLucrare.acquire(False):
        return False,_(KEXEC_SCOATE_EROARE)
    try:
        gazda = _kexecDateGazda(radacina)
        if gazda is None:
            _log("kexec dezinstalare refuz: gazda sau manifest neconfirmat; placa=%r cmd=%r" % (kexecPlaca(radacina), {k:v for k,v in parametri(linieComanda(radacina)).items() if k in ("root","rootsubdir","kernel","kexec")}))
            return False,_(KEXEC_SCOATE_REFUZ)
        dosar,m=gazda
        dispozitiv=_cale(radacina,"dev/"+m["nucleu"])
        copie=os.path.join(dosar,KEXEC_COPIE)
        if os.path.islink(dispozitiv) or not _kexecDispozitiv(dispozitiv,radacina) or not _nucleuKexec(copie):
            _log("kexec dezinstalare refuz: dispozitiv sau antet zImage nevalid")
            return False,_(KEXEC_SCOATE_REFUZ)
        vechi=_citeste(copie,m["marime"]+1)
        acum=_citeste(dispozitiv,m["marime"])
        if not vechi or len(vechi)!=m["marime"] or hashlib.sha256(vechi).hexdigest()!=m["sha256"]:
            _log("kexec dezinstalare refuz: copia gazdei este taiata sau sha256 difera de instalare")
            return False,_(KEXEC_SCOATE_REFUZ)
        if not acum or len(acum)!=m["marime"] or hashlib.sha256(acum).hexdigest() not in (m["sha256"],m["incarcator_sha256"]):
            _log("kexec dezinstalare refuz: partitia nucleului difera de incarcatorul instalat si de gazda")
            return False,_(KEXEC_SCOATE_REFUZ)
        # Fotografia fisierelor permite refacerea intrarilor daca o stergere esueaza. Nu atingem imaginile.
        fisiere={}
        for name in os.listdir(dosar):
            if not name.startswith("STARTUP") or name==KEXEC_GAZDA_MANIFEST:
                continue
            f=os.path.join(dosar,name)
            if os.path.islink(f) or not os.path.isfile(f) or os.path.getsize(f)>KEXEC_NUCLEU_MAXIM:
                return False,_(KEXEC_SCOATE_REFUZ)
            fisiere[name]=_citeste(f,KEXEC_NUCLEU_MAXIM+1)
            if fisiere[name] is None:
                return False,_(KEXEC_SCOATE_REFUZ)
        try:
            # Fsync + citire completa. Daca esueaza, incarcatorul se pune inapoi, iar STARTUP ramane.
            if not _kexecScriePartitie(dispozitiv,vechi):
                raise OSError("kernel readback")
        except OSError as eroare:
            _log("kexec dezinstalare: restaurare nucleu esuata "+type(eroare).__name__)
            try:
                if not _kexecScriePartitie(dispozitiv,acum):
                    _log("kexec dezinstalare: revenirea incarcatorului nu este confirmata")
            except OSError:
                _log("kexec dezinstalare: revenirea incarcatorului a esuat")
            return False,_(KEXEC_SCOATE_EROARE)
        try:
            for name in fisiere:
                os.unlink(os.path.join(dosar,name))
            if hasattr(os,"sync"): os.sync()
            os.unlink(os.path.join(dosar,KEXEC_GAZDA_MANIFEST))
            if hasattr(os,"sync"): os.sync()
        except OSError as eroare:
            _log("kexec dezinstalare: scoatere STARTUP esuata "+type(eroare).__name__)
            # Nucleul original este deja verificat. Pastram manifestul pentru reluare; refacem intrarile sterse.
            for name,data in fisiere.items():
                try: _kexecScrieFisier(os.path.join(dosar,name),data)
                except OSError: _log("kexec dezinstalare: intrare nerestaurata "+name)
            return False,_(KEXEC_SCOATE_EROARE)
        _log("kexec dezinstalat: masina=%s nucleu=%s sha256=%s" % (m["masina"],m["nucleu"],m["sha256"]))
        return True,_(KEXEC_SCOATE_GATA)
    finally:
        _kexecLucrare.release()


def kexecPlaca(radacina=None):
	"""(masina, partitia nucleului, partitia radacinii) pentru un Vu+ 4K cunoscut, altfel None."""
	placa = _text(_cale(radacina, "proc/device-tree/bolt/board"), 64).replace("\0", "").strip().lower()
	return KEXEC_PLACI.get(placa)


def _kexecDinFlash(rad, radacina=None):
	"""Pornit direct din partitia radacinii placii: root= din linia de comanda si / montat ext4 rw din ea (sau /dev/root)."""
	cmd = parametri(linieComanda(radacina))
	if cmd.get("root") != "/dev/" + rad or cmd.get("rootsubdir") or cmd.get("kexec"):
		return False
	for rand in _text(_cale(radacina, "proc/mounts")).splitlines():
		c = rand.split()
		if len(c) >= 4 and c[1] == "/" and c[0] in ("/dev/" + rad, "/dev/root") and c[2] == "ext4" and \
			"rw" in c[3].split(","):
			return True
	return False


def _kexecPusDeja(radacina=None):
	if parametri(linieComanda(radacina)).get("kexec") == "1" or _dosarKexec(radacina):
		return True
	nume = (FISIER_STARTUP, RECOVERY, O_DATA, "STARTUP_1", "STARTUP.cpio.gz")
	return any(os.path.lexists(_cale(radacina, os.path.join(d, n))) for d in ("", "boot") for n in nume)


def kexecStare(radacina=None):
	"""{"vu4k", "instalabil", "masina", "pachet", "fisiere", "aratat", "motiv"}. instalabil: Vu+ 4K cunoscut, pornit
	direct din flash, fara pornire multipla. fisiere: pachetul e instalat si e pentru aceasta masina. aratat: instalabil si
	(fisiere sau semnul testerului KEXEC_SEMN_PROBA): intrarea din meniu si cardul din web. motiv: de ce nu se instaleaza."""
	p = kexecPlaca(radacina)
	if not p:
		return {"vu4k": False, "instalabil": False, "masina": "", "pachet": "", "fisiere": False, "aratat": False,
			"motiv": KEXEC_NU_VU}
	masina, _nucleu, rad = p
	rez = {"vu4k": True, "instalabil": False, "masina": masina, "pachet": KEXEC_PACHET % masina, "fisiere": False,
		"motiv": ""}
	if _kexecPusDeja(radacina):
		activ = parametri(linieComanda(radacina)).get("kexec") == "1" or _dosarKexec(radacina)
		rez["motiv"] = KEXEC_DEJA if activ else KEXEC_RAMAS
	elif not _kexecDinFlash(rad, radacina):
		rez["motiv"] = KEXEC_NU_FLASH
	else:
		rez["instalabil"] = True
	rez["fisiere"] = (_text(_cale(radacina, KEXEC_MODEL), 64).strip() == masina and
		os.path.isfile(_cale(radacina, KEXEC_NUCLEU)) and os.path.isfile(_cale(radacina, KEXEC_INITRD)))
	rez["dezinstalabil"] = kexecDezinstalabil(radacina)
	rez["aratat"] = rez["instalabil"] and (rez["fisiere"] or os.path.isfile(_cale(radacina, KEXEC_SEMN_PROBA)))
	rez['actualizare'] = bool(parametri(linieComanda(radacina)).get('kexec') == '1' and _dosarKexec(radacina))
	if rez['actualizare']:
		rez['aratat'] = bool(rez['fisiere'] or os.path.isfile(_cale(radacina, KEXEC_SEMN_PROBA)))
		rez['fisiere'] = rez['fisiere'] and _kexecManifest(radacina, masina) is not None
	rez["aratat"] = bool(rez["aratat"] or rez["dezinstalabil"])
	return rez


def kexecInstalabil(radacina=None):
	"""Pentru SystemInfo["HdsKexecInstalabil"] (intrarea din meniul Putere si cardul din web): numai cu pachetul
	instalat sau cu semnul testerului (kexecStare, aratat)."""
	try:
		return kexecStare(radacina)["aratat"]
	except Exception as e:
		_log("kexec: %r" % (e,))
		return False


def kexecComandaPachet(masina):
	"""Comanda care aduce pachetul masinii din feedul extern (rulata de ecran sau de web, nu aici)."""
	if masina not in [v[0] for v in KEXEC_PLACI.values()]:
		raise ValueError(masina)
	# RPA0612A: un /etc/opkg/*.conf cu CRLF ar ascunde sursele de opkg; se curata inainte (HdsSurseOpkg.CAPETE_SH)
	try:
		from Components.HdsSurseOpkg import CAPETE_SH
	except ImportError:  # probe pe PC: modulul incarcat din dosarul Components
		from HdsSurseOpkg import CAPETE_SH
	return "%s; opkg update; opkg install %s" % (CAPETE_SH, KEXEC_PACHET % masina)


def _kexecDispozitiv(cale, radacina):
	"""Partitia nucleului e un dispozitiv bloc (pe PC, in probe, un fisier obisnuit sub `radacina`)."""
	try:
		m = os.lstat(cale).st_mode
	except OSError:
		return False
	return stat.S_ISBLK(m) or (radacina is not None and stat.S_ISREG(m))


def _kexecScrieFisier(cale, date):
	with open(cale + ".nou", "wb") as f:
		f.write(date)
		f.flush()
		os.fsync(f.fileno())
	os.replace(cale + ".nou", cale)
	return _citeste(cale, len(date) + 1) == date


def _kexecScriePartitie(cale, date):
	"""Fara O_CREAT si fara O_TRUNC; fsync, apoi citit inapoi si comparat."""
	fd = os.open(cale, os.O_RDWR)
	try:
		os.lseek(fd, 0, os.SEEK_SET)
		scris = 0
		while scris < len(date):
			n = os.write(fd, date[scris:])
			if n <= 0:
				raise IOError('kernel write made no progress')
			scris += n
		os.fsync(fd)
	finally:
		os.close(fd)
	if hasattr(os, "sync"):
		os.sync()
	return _citeste(cale, len(date)) == date


def _kexecManifest(radacina, masina):
	try:
		p = _cale(radacina, KEXEC_MANIFEST)
		if os.path.islink(p): return None
		d = json.loads(_text(p, 2048))
		if d.get('v') != 1 or d.get('model') != masina or not re.fullmatch('[0-9a-f]{40}', d.get('revision', '')):
			return None
		for k in ('kernel_sha256', 'initrd_sha256'):
			if not re.fullmatch('[0-9a-f]{64}', d.get(k, '')): return None
		return d
	except (OSError, ValueError, TypeError, AttributeError):
		return None


def kexecActualizeaza(radacina=None):
	if not _kexec_actualizare_lock.acquire(False):
		return False, _('Încărcătorul Kexec se actualizează deja. Așteaptă terminarea.')
	try:
		return _kexecActualizeaza(radacina)
	finally:
		_kexec_actualizare_lock.release()


def _kexecActualizeaza(radacina=None):
	"""Worker-only loader transaction. No Recovery, startup or slot writes."""
	import hashlib
	import tempfile
	try:
		st = kexecStare(radacina)
		if not st.get('actualizare') or not st['aratat']:
			return False, _('Actualizarea cere un receptor pornit cu Kexec și pachetul modelului său.')
		masina, kernel, _root = kexecPlaca(radacina)
		manifest = _kexecManifest(radacina, masina)
		if manifest is None:
			return False, _(KEXEC_FARA_MANIFEST)
		dosar = _dosarKexec(radacina)
		nou = _citeste(_cale(radacina, KEXEC_NUCLEU), KEXEC_NUCLEU_MAXIM + 1)
		initrd = _citeste(os.path.join(dosar, 'STARTUP.cpio.gz'), KEXEC_NUCLEU_MAXIM + 1)
		if (not nou or hashlib.sha256(nou).hexdigest() != manifest['kernel_sha256']
			or not initrd or hashlib.sha256(initrd).hexdigest() != manifest['initrd_sha256']
			or not _nucleuKexec(_cale(radacina, KEXEC_NUCLEU))):
			return False, _('Fișierele încărcătorului nu corespund manifestului sau etapei de pornire instalate. Nu s-a scris nimic.')
		tinta = _cale(radacina, 'dev/' + kernel)
		marime = _marimePartitie('/dev/' + kernel, radacina)
		if (not marime or marime > KEXEC_NUCLEU_MAXIM or len(nou) > marime or
			not _kexecDispozitiv(tinta, radacina) or not _nucleuKexec(tinta, marime)):
			return False, _(KEXEC_NUCLEU_NECUNOSCUT)
		vechi = _citeste(tinta, marime)
		if len(vechi) != marime: return False, _(KEXEC_NUCLEU_NECUNOSCUT)
		if vechi[:len(nou)] == nou:
			return True, _('Încărcătorul Kexec corespunde deja pachetului verificat.')
		copii = os.path.join(dosar, 'hds-kexec-copii')
		if os.path.islink(copii): raise IOError('backup directory is a link')
		os.makedirs(copii, mode=0o700, exist_ok=True)
		nume = hashlib.sha256(vechi).hexdigest() + '.bin'
		backup = os.path.join(copii, nume)
		fd, temporar = tempfile.mkstemp(prefix='.loader-', dir=copii)
		try:
			with os.fdopen(fd, 'wb') as f:
				f.write(vechi); f.flush(); os.fsync(f.fileno())
			os.replace(temporar, backup)
			if os.name != 'nt':
				dirfd = os.open(copii, os.O_RDONLY | os.O_DIRECTORY)
				try: os.fsync(dirfd)
				finally: os.close(dirfd)
		finally:
			if os.path.exists(temporar): os.unlink(temporar)
		if _citeste(backup, marime + 1) != vechi: raise IOError('backup verification failed')

		gazda = _kexecDateGazda(radacina)
		meta = os.path.join(gazda[0], KEXEC_GAZDA_MANIFEST) if gazda else None
		meta_vechi = _citeste(meta, 4097) if meta else None
		if meta:
			meta_nu = dict(gazda[1])
			meta_nu['incarcator_sha256'] = hashlib.sha256(nou + vechi[len(nou):]).hexdigest()
		try:
			if not _kexecScriePartitie(tinta, nou): raise IOError('loader verification failed')
			if meta and not _kexecScrieFisier(meta, json.dumps(meta_nu, sort_keys=True).encode('ascii')):
				raise IOError('host manifest verification failed')
		except Exception as e:
			_log('kexec upgrade write failed: %s' % type(e).__name__)
			try:
				if not _kexecScriePartitie(tinta, vechi): raise IOError('rollback verification failed')
				if meta and not _kexecScrieFisier(meta, meta_vechi): raise IOError('host manifest rollback failed')
			except Exception:
				return False, _('Încărcătorul nu s-a putut restabili. Nu reporni receptorul. Copia verificată este în %s.') % backup
			return False, _('Actualizarea a eșuat. Încărcătorul anterior a fost restabilit și verificat.')
		return True, _('Încărcătorul Kexec a fost actualizat și verificat. Se va folosi la următoarea repornire.')
	except Exception as e:
		_log('kexec upgrade preflight failed: %s' % type(e).__name__)
		return False, _('Actualizarea încărcătorului nu s-a putut pregăti. Nu s-a scris partiția nucleului.')


def kexecInstaleaza(radacina=None):
	"""Pasii din antetul sectiunii. (True, text) sau (False, motivul); la False receptorul ramane cum era."""
	st = kexecStare(radacina)
	if not st["instalabil"]:
		return False, _(st["motiv"] or KEXEC_EROARE)
	masina, nucleu, rad = kexecPlaca(radacina)
	if _text(_cale(radacina, KEXEC_MODEL), 64).strip() != masina:
		return False, _(KEXEC_ALT_MODEL if os.path.isfile(_cale(radacina, KEXEC_MODEL)) else KEXEC_FARA_PACHET)
	nou = _citeste(_cale(radacina, KEXEC_NUCLEU), KEXEC_NUCLEU_MAXIM + 1)
	initrd = _citeste(_cale(radacina, KEXEC_INITRD), KEXEC_NUCLEU_MAXIM + 1)
	dispozitiv = _cale(radacina, "dev/" + nucleu)
	marime = _marimePartitie("/dev/" + nucleu, radacina)
	if not nou or not initrd or initrd[:2] != b"\x1f\x8b" or not _nucleuKexec(_cale(radacina, KEXEC_NUCLEU)) or \
		not marime or len(nou) > marime:
		return False, _(KEXEC_FISIERE_RELE)
	if marime > KEXEC_NUCLEU_MAXIM or not _kexecDispozitiv(dispozitiv, radacina) or \
		not _nucleuKexec(dispozitiv, marime):
		return False, _(KEXEC_NUCLEU_NECUNOSCUT)
	vechi = _citeste(dispozitiv, marime)
	if not vechi or len(vechi) != marime:
		return False, _(KEXEC_NUCLEU_NECUNOSCUT)
	dosar = _cale(radacina, "/")
	try:
		sv = os.statvfs(dosar)
		if sv.f_bavail * sv.f_frsize < marime + len(initrd) + KEXEC_MARGINE:
			return False, _(KEXEC_LOC)
	except (AttributeError, OSError):
		pass
	puse = []
	try:
		for nume, date in ((KEXEC_COPIE, vechi), ("STARTUP.cpio.gz", initrd)):
			puse.append(nume)
			if not _kexecScrieFisier(os.path.join(dosar, nume), date):
				raise IOError("%s nu se citeste inapoi la fel" % nume)
		manifest = {"v":1,"masina":masina,"nucleu":nucleu,"rad":rad,"marime":marime,
			"sha256":hashlib.sha256(vechi).hexdigest(),
			"incarcator_sha256":hashlib.sha256(nou+vechi[len(nou):]).hexdigest()}
		puse.append(KEXEC_GAZDA_MANIFEST)
		if not _kexecScrieFisier(os.path.join(dosar,KEXEC_GAZDA_MANIFEST),json.dumps(manifest,sort_keys=True).encode("ascii")):
			raise OSError("manifest readback")
		for nume, sablon in KEXEC_SABLOANE:
			puse.append(nume)
			if not _scrieAtomic(dosar, nume, (sablon % {"rad": rad} + "\n").encode("ascii")):
				raise IOError("%s nu se citeste inapoi la fel" % nume)
		try:
			bun = _kexecScriePartitie(dispozitiv, nou)
		except (IOError, OSError) as e:
			_log("kexec: scrierea partitiei nucleului: %r" % (e,))
			bun = False
		if not bun:
			_log("kexec: partitia nucleului nu se citeste inapoi la fel; pun la loc nucleul vechi")
			try:
				restaurat = _kexecScriePartitie(dispozitiv, vechi)
			except (IOError, OSError):
				restaurat = False
			if not restaurat:
				# /zImage si STARTUP* raman: cu ele receptorul se poate repara de pe stick
				_log("kexec: NUCLEUL VECHI NU S-A PUTUT PUNE LA LOC; raman /%s si STARTUP*" % KEXEC_COPIE)
				return False, _(KEXEC_NEREPUS)
			raise IOError("partitia nucleului")
	except (IOError, OSError) as e:
		_log("kexec: %r" % (e,))
		for nume in puse:
			for n in (nume, nume + ".nou", NOU if nume == FISIER_STARTUP else None):
				if n:
					try:
						os.remove(os.path.join(dosar, n))
					except OSError:
						pass
		return False, _(KEXEC_EROARE)
	_log("kexec instalat pe %s: %s in %s (%d o), nucleul vechi in /%s" % (masina, KEXEC_NUCLEU, nucleu, len(nou), KEXEC_COPIE))
	return True, _(KEXEC_GATA)


_RECUPERARE_PORNITA = False


def tintaDupaRecovery(stare):
	"""Numai un loc recunoscut si disponibil dupa o cadere kexec dovedita, niciodata STARTUP_ONCE."""
	cazut = stare.get("cazut") or {}
	if not cazut.get("alege") or stare.get("o_data") or cazut.get("acum") != "0":
		return None
	for loc in stare.get("locuri", ()):
		if loc.get("loc") == cazut.get("loc") and loc.get("alegere") and not loc.get("acum"):
			return loc
	return None


def pornesteRecuperare(sesiune, activ=None, radacina=None, monteaza=None, fir=None, interfata=None, notifica=None):
	"""Intrebare optionala, o singura data pe pornire Linux. Lista se citeste pe fir, fara a opri interfata."""
	global _RECUPERARE_PORNITA
	if activ is None:
		from Components.HdsStandbyTv import initConfig
		initConfig()
		from Components.config import config
		activ = config.hds_standby.intreaba_dupa_recovery.value
	if not activ or sesiune is None or _RECUPERARE_PORNITA:
		return False
	_RECUPERARE_PORNITA = True
	fir, interfata = fir or _pePeFir, interfata or _peInterfata

	def arata(loc):
		from Screens.MessageBox import MessageBox
		def gata(ok, text):
			if not ok:
				sesiune.open(MessageBox, text, type=MessageBox.TYPE_ERROR)
		def raspuns(da):
			if da:
				ok, text = repornesteFundal(sesiune, loc["loc"], radacina=radacina, monteaza=monteaza,
					asteptat=(loc.get("date"), loc["imagine"]), rezultat=gata, fir=fir, interfata=interfata)
				if not ok:
					gata(False, text)
		f = notifica
		if f is None:
			from Tools.Notifications import AddNotificationWithCallback
			f = AddNotificationWithCallback
		f(raspuns, MessageBox, _("The last start fell back to Recovery. Restart in the selected image (slot %s)?") %
			loc["loc"], type=MessageBox.TYPE_YESNO, default=False)

	def citeste():
		try:
			loc = tintaDupaRecovery(locuri(radacina, monteaza))
			if loc is None:
				return
			boot_id = _text(_cale(radacina, "proc/sys/kernel/random/boot_id"), 80).strip()
			if not re.fullmatch(r"[0-9a-fA-F-]{36}", boot_id):
				return
			cale = _cale(radacina, "var/run/hds-recovery-intrebat")
			if _text(cale, 80).strip() == boot_id:
				return
			os.makedirs(os.path.dirname(cale), exist_ok=True)
			with open(cale, "w") as f:
				f.write(boot_id)
			interfata(arata, loc)
		except Exception as e:
			_log("intrebarea Recovery: %r" % e)

	fir(citeste)
	return True
