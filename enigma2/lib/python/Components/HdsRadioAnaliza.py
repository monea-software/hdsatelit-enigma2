# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsRadioAnaliza.py: sound levels of a radio station, from its stream, on any sound format.
#
# The station's audio stream is read in parallel with the decoder, from the demultiplexer, with the same kind of filter as
# the kernel's RDS reader (eDVBPESReader from lib/dvb/demux.cpp): /dev/dvb/adapterA/demuxD open O_RDWR,
# DMX_SET_BUFFER_SIZE 64 KB, DMX_SET_PES_FILTER with DMX_IN_FRONTEND, DMX_OUT_TAP, DMX_PES_OTHER and
# DMX_IMMEDIATE_START, DMX_STOP and close on stop. Reading is in a separate thread (poll with 0,5 s, os.read), so
# the enigma2 thread never waits for the demultiplexer. The heard sound is not touched, and the stream is the same
# even when the output sends unchanged AC-3 / DTS to the soundbar, so bars work then too.
#
# From PES the elementary stream is extracted (stream id 0xC0-0xDF and 0xBD). The sound type is found from it (three consecutive
# frames of the same type), and bars are made from each format's data, without sound decoding:
# - MPEG-1/2 Layer II and Layer I (here, in Python): scale factors of the 32 subbands, i.e., signal peak in
#   the band, in 2 dB steps (approx 250 bit fields per frame). At 48 kHz a subband is 750 Hz;
# - AAC (ADTS, LATM/LOAS; LC and HE-AAC core), AC-3, E-AC-3, DTS and PCM SMPTE 302M: in kernel, eHdsSpectru
#   (lib/dvb/hdsspectru.cpp): AAC spectral lines, AC-3 / E-AC-3 exponents, DTS scale factors, PCM samples, added on the
#   same 32 bands and brought to the same scale as at MP2. Here the type is found, frames are cut and the kernel is
#   given one frame, at most 32 per second (for AAC every second, for AC-3 every one, for DTS every third); the
#   kernel works without GIL. For screen
# and web the result is the same on any format: (subbands, f0, f1), so the drawing does not know about the format.
#
# The state is honest: no data in 3 seconds or filter refused -> "no-data", with the reason in words, a single
# line in the log, without loop retries. A known format without kernel (old image) or with frames the kernel
# cannot read -> "no-bars"; an unknown format -> "unknown". The thread never throws: any error stops it
# with the "no-data" state.
#
# The file imports nothing from enigma2 on load (eHdsSpectru is searched for at the first frame that requests it); it can be tested
# on PC (tests provide a fake os and fcntl and can provide the kernel via FABRICA_SPECTRU) and from file (SursaFisier), without
# a demuxer.

import math
import os
import platform
import re
import struct
import threading
import time
from collections import deque

# ---------------------------------------------------------------- API-ul Linux DVB (linux/dvb/dmx.h)

def _abi_ioctl():
	"""Process family, not kernel (a 32-bit process can run on a 64-bit one)."""
	try:
		with open("/proc/self/exe", "rb") as f:
			h = f.read(20)
		if len(h) == 20 and h[:4] == b"\x7fELF" and h[4] in (1, 2) and h[5] in (1, 2):
			masina = struct.unpack(("<" if h[5] == 1 else ">") + "H", h[18:20])[0]
			# e_machine from linux/elf-em.h: SPARC, MIPS, SPARC32PLUS, PPC, PPC64, SPARCV9, Alpha.
			return masina in (2, 8, 18, 20, 21, 43, 0x9026)
	except (IOError, OSError):
		pass
	return platform.machine().lower().startswith(("mips", "ppc", "powerpc", "sparc", "alpha"))


# Linux UAPI asm-generic/ioctl.h and exceptions for the above families. SPARC overlaps
# the NONE bit with the 14th size bit; constructor does not truncate the size field.
_IOC_SIZEBITS, _IOC_DIRBITS, _IOC_NONE, _IOC_READ, _IOC_WRITE = (
	(13, 3, 1, 2, 4) if _abi_ioctl() else (14, 2, 0, 2, 1))


def _IOC(directie, tip, nr, marime):
	return (directie << (16 + _IOC_SIZEBITS)) | (marime << 16) | (ord(tip) << 8) | nr


# struct dmx_pes_filter_params { __u16 pid; enum input; enum output; enum pes_type; __u32 flags; }: 20 bytes,
# with two alignment bytes after pid; byte order is machine-native.
PES_FILTRU = struct.Struct("=H2xIIII")
DMX_START = _IOC(_IOC_NONE, "o", 41, 0)
DMX_STOP = _IOC(_IOC_NONE, "o", 42, 0)
DMX_SET_PES_FILTER = _IOC(_IOC_WRITE, "o", 44, PES_FILTRU.size)
DMX_SET_BUFFER_SIZE = _IOC(_IOC_NONE, "o", 45, 0)
DMX_IN_FRONTEND = 0
DMX_OUT_TAP = 1
DMX_OUT_TSDEMUX_TAP = 3     # TS packets of the PID (subtitles from speech, when PES filter is silent)
DMX_PES_OTHER = 20
DMX_IMMEDIATE_START = 4
MARIME_TAMPON = 64 * 1024

DEMUX = "/dev/dvb/adapter%d/demux%d"

# ---------------------------------------------------------------- times and limits

FARA_DATE_S = 3.0          # no bytes for this long: "no-data" status
POLL_MS = 500
CITIRE_MAX = 16384
ES_MAX = 65536             # unsynchronized elementary stream does not grow beyond this
PES_MAX = 262144
CADRE_TINUTE = 16          # last MP2 frames (approx 0.4 s at 48 kHz), for windows requested by screen and web
DEBIT_FEREASTRA_S = 2.0
FACTOR_GOL = 63            # scale factor index for "nothing in band" station
# top band: highest subband with data in the last BANDA_FEREASTRA_S seconds (encoder cuts high frequencies
# based on bitrate: at 128-256 kbit/s around 15-17 kHz), counted only if it has data in at least
# BANDA_PRAG of frames (a rarely hit subband would leave a bar almost always empty). Rises in at most one second,
# falls only after the full window, so bars don't jump on every quiet passage. Measured on MP2 music at
# 256 kbit/s: highest subband with data is 19-23 out of 27 (23 in 3% of frames, 22 in 42%).
BANDA_FEREASTRA_S = 10
BANDA_PRAG = 0.1
BANDA_MINIMA = 4

# ---------------------------------------------------------------- MPEG audio Layer II

DEBITE_MPEG1_L2 = (0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384)
DEBITE_LSF_L2 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
FRECVENTE = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000)}
MODURI = ("stereo", "joint_stereo", "dual", "mono")


def _biti_alocare(tabel):
	"""Allocation field bits per subband, for tables B.2a-d from ISO 11172-3 and B.1 from 13818-3."""
	if tabel in (0, 1):
		return (4,) * 11 + (3,) * 12 + (2,) * ((27 if tabel == 0 else 30) - 23)
	if tabel == 2:
		return (4,) * 2 + (3,) * 6
	if tabel == 3:
		return (4,) * 2 + (3,) * 10
	return (4,) * 4 + (3,) * 7 + (2,) * 19


BITI_ALOCARE = tuple(_biti_alocare(t) for t in range(5))


def tabel_alocare(kbps, canale, frecventa, lsf):
	"""Allocation table based on channel bitrate and sampling (as in ISO 11172-3, annex B)."""
	if lsf:
		return 4
	pe_canal = kbps // canale
	if (frecventa == 48000 and pe_canal >= 56) or (56 <= pe_canal <= 80):
		return 0
	if frecventa != 48000 and pe_canal >= 96:
		return 1
	if frecventa != 32000 and pe_canal <= 48:
		return 2
	return 3


def antet_mp2(b, i):
	"""MPEG-1/2 Layer II frame header at position i: (length, kbps, frequency, mode, extensie_mod, crc, lsf)
	or None."""
	if i + 4 > len(b) or b[i] != 0xFF or (b[i + 1] & 0xE0) != 0xE0:
		return None
	v = (b[i + 1] >> 3) & 3
	strat = (b[i + 1] >> 1) & 3
	if strat != 2 or v not in (2, 3):
		return None
	crc = not (b[i + 1] & 1)
	idx_debit = b[i + 2] >> 4
	idx_frecv = (b[i + 2] >> 2) & 3
	if idx_debit in (0, 15) or idx_frecv == 3:
		return None
	umplere = (b[i + 2] >> 1) & 1
	mod = b[i + 3] >> 6
	ext = (b[i + 3] >> 4) & 3
	lsf = v == 2
	kbps = (DEBITE_LSF_L2 if lsf else DEBITE_MPEG1_L2)[idx_debit]
	frecv = FRECVENTE[v][idx_frecv]
	lungime = 144000 * kbps // frecv + umplere
	if lungime < 8:
		return None
	return (lungime, kbps, frecv, mod, ext, crc, lsf)


_ZERO = bytes(200)


def factori_mp2(b, i, antet):
	"""Frame scale factors: (subbands, [channel 0 indices], [channel 1 or None]); for each subband
	the lowest index in the frame (peak), FACTOR_GOL where band has nothing. None if frame cannot be
	read to the end (corrupt input)."""
	lungime, kbps, frecv, mod, ext, crc, lsf = antet
	canale = 1 if mod == 3 else 2
	tabel = tabel_alocare(kbps, canale, frecv, lsf)
	biti = BITI_ALOCARE[tabel]
	subbenzi = len(biti)
	limita = (4 + ext * 4) if mod == 1 else subbenzi
	if limita > subbenzi:
		limita = subbenzi
	start = i + 4 + (2 if crc else 0)
	sfarsit = i + lungime
	bucata = bytes(b[start:min(sfarsit, start + 200)])
	L_real = len(bucata) * 8
	if len(bucata) < 200:
		bucata = bucata + _ZERO[:200 - len(bucata)]
	L = 1600
	n = int.from_bytes(bucata, "big")
	poz = 0
	aloc0 = [0] * subbenzi
	aloc1 = [0] * subbenzi
	for sb in range(subbenzi):
		w = biti[sb]
		masca = (1 << w) - 1
		if sb < limita:
			poz += w
			aloc0[sb] = (n >> (L - poz)) & masca
			if canale == 2:
				poz += w
				aloc1[sb] = (n >> (L - poz)) & masca
		else:
			poz += w
			v = (n >> (L - poz)) & masca
			aloc0[sb] = v
			aloc1[sb] = v
	if poz > L_real:
		return None
	scf0 = [0] * subbenzi
	scf1 = [0] * subbenzi
	for sb in range(subbenzi):
		if aloc0[sb]:
			poz += 2
			scf0[sb] = (n >> (L - poz)) & 3
		if canale == 2 and aloc1[sb]:
			poz += 2
			scf1[sb] = (n >> (L - poz)) & 3
	if poz > L_real:
		return None
	f0 = [FACTOR_GOL] * 32
	f1 = [FACTOR_GOL] * 32 if canale == 2 else None
	for sb in range(subbenzi):
		for ch in range(canale):
			if ch == 0:
				if not aloc0[sb]:
					continue
				s = scf0[sb]
			else:
				if not aloc1[sb]:
					continue
				s = scf1[sb]
			cate = 3 if s == 0 else (1 if s == 2 else 2)
			minim = 63
			for _k in range(cate):
				poz += 6
				if poz > L:
					return None
				val = (n >> (L - poz)) & 63
				if val < minim:
					minim = val
			if ch == 0:
				f0[sb] = minim
			else:
				f1[sb] = minim
	if poz > L_real:
		return None
	return (subbenzi, f0, f1)


def _banda_sus(factori):
	"""Highest subband with data in a frame (subbands, f0, f1), or -1 when frame is empty (silence)."""
	subbenzi, f0, f1 = factori
	for sb in range(min(subbenzi, 32) - 1, -1, -1):
		if f0[sb] < FACTOR_GOL or (f1 is not None and f1[sb] < FACTOR_GOL):
			return sb
	return -1


def db_din_factor(indice):
	"""Level in dB (0 dB = full) of a scale factor index: 2 * 2^(-i/3), so 2.0 dB per step."""
	if indice >= FACTOR_GOL:
		return -120.0
	return 6.02 - 2.0069 * indice


# ---------------------------------------------------------------- MPEG audio Layer I

DEBITE_MPEG1_L1 = (0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448)
DEBITE_LSF_L1 = (0, 32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256)


def antet_mp1(b, i):
	"""MPEG-1/2 Layer I frame header: (length, kbps, frequency, mode, extensie_mod, crc, lsf) or None."""
	if i + 4 > len(b) or b[i] != 0xFF or (b[i + 1] & 0xE0) != 0xE0:
		return None
	v = (b[i + 1] >> 3) & 3
	if (b[i + 1] >> 1) & 3 != 3 or v not in (2, 3):
		return None
	idx_debit = b[i + 2] >> 4
	idx_frecv = (b[i + 2] >> 2) & 3
	if idx_debit in (0, 15) or idx_frecv == 3:
		return None
	lsf = v == 2
	kbps = (DEBITE_LSF_L1 if lsf else DEBITE_MPEG1_L1)[idx_debit]
	frecv = FRECVENTE[v][idx_frecv]
	lungime = (12000 * kbps // frecv + ((b[i + 2] >> 1) & 1)) * 4
	return (lungime, kbps, frecv, b[i + 3] >> 6, (b[i + 3] >> 4) & 3, not (b[i + 1] & 1), lsf)


def factori_mp1(b, i, antet):
	"""Layer I frame scale factors (one per subband and channel): (32, f0, f1) as factori_mp2, or None."""
	lungime, kbps, frecv, mod, ext, crc, lsf = antet
	canale = 1 if mod == 3 else 2
	limita = (4 + ext * 4) if mod == 1 else 32
	start = i + 4 + (2 if crc else 0)
	bucata = bytes(b[start:min(i + lungime, start + 80)])
	L_real = len(bucata) * 8
	n = int.from_bytes(bucata + bytes(80 - len(bucata)), "big")
	L = 640
	poz = 0
	aloc = [[0] * 32, [0] * 32]
	for sb in range(32):
		for ch in range(canale if sb < limita else 1):
			poz += 4
			v = (n >> (L - poz)) & 15
			if v == 15:
				return None
			aloc[ch][sb] = v
		if sb >= limita and canale == 2:
			aloc[1][sb] = aloc[0][sb]
	f = [[FACTOR_GOL] * 32, [FACTOR_GOL] * 32]
	for sb in range(32):
		for ch in range(canale):
			if aloc[ch][sb]:
				poz += 6
				f[ch][sb] = (n >> (L - poz)) & 63
	if poz > L_real:
		return None
	return (32, f[0], f[1] if canale == 2 else None)


# ---------------------------------------------------------------- AC-3, E-AC-3, DTS, PCM 302M: headers

# AC-3 frame size in 16-bit words, per frmsizecod // 2 and frequency (48; 44.1; 32 kHz) (A/52, table 5.18)
_AC3_CUVINTE = ((64, 69, 96), (80, 87, 120), (96, 104, 144), (112, 121, 168), (128, 139, 192), (160, 174, 240),
	(192, 208, 288), (224, 243, 336), (256, 278, 384), (320, 348, 480), (384, 417, 576), (448, 487, 672),
	(512, 557, 768), (640, 696, 960), (768, 835, 1152), (896, 975, 1344), (1024, 1114, 1536), (1152, 1253, 1728),
	(1280, 1393, 1920))
_AC3_DEBITE = (32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384, 448, 512, 576, 640)
_AC3_FRECVENTE = (48000, 44100, 32000)
_AC3_CANALE = (2, 1, 2, 3, 3, 4, 4, 5)


def antet_ac3(b, i):
	"""(length, kbps, frequency, channels, lfe, bsid, acmod) for an AC-3 frame (bsid <= 10), or None. acmod 0 = two
	independent channels (1+1), not stereo."""
	if i + 8 > len(b) or b[i] != 0x0B or b[i + 1] != 0x77:
		return None
	fscod = b[i + 4] >> 6
	cod = b[i + 4] & 0x3F
	bsid = b[i + 5] >> 3
	if fscod == 3 or cod >= 38 or bsid > 10:
		return None
	lungime = _AC3_CUVINTE[cod >> 1][fscod] * 2
	if fscod == 1:
		lungime += 2 * (cod & 1)
	acmod = b[i + 6] >> 5
	# lfeon comes after mixing fields, whose presence depends on acmod
	poz = 3 + (2 if (acmod & 1) and acmod != 1 else 0) + (2 if acmod & 4 else 0) + (2 if acmod == 2 else 0)
	lfe = (b[i + 6] >> (7 - poz)) & 1 if poz < 8 else (b[i + 7] >> (15 - poz)) & 1
	frecv = _AC3_FRECVENTE[fscod] >> (bsid - 8 if bsid > 8 else 0)
	return (lungime, _AC3_DEBITE[cod >> 1] >> (bsid - 8 if bsid > 8 else 0), frecv, _AC3_CANALE[acmod], lfe, bsid,
		acmod)


_EAC3_BLOCURI = (1, 2, 3, 6)


def antet_eac3(b, i):
	"""(length, kbps, frequency, channels, lfe, bsid, independent, blocks, acmod) for an E-AC-3 frame (bsid 11-16), or
	None. independent: program 0 (whose audio provides the bars); dependent frames and other programs are skipped."""
	if i + 6 > len(b) or b[i] != 0x0B or b[i + 1] != 0x77:
		return None
	bsid = b[i + 5] >> 3
	if not 10 < bsid <= 16:
		return None
	strmtyp = b[i + 2] >> 6
	if strmtyp == 3:
		return None
	lungime = ((((b[i + 2] & 7) << 8) | b[i + 3]) + 1) * 2
	fscod = b[i + 4] >> 6
	if fscod == 3:
		fs2 = (b[i + 4] >> 4) & 3
		if fs2 == 3:
			return None
		frecv = (24000, 22050, 16000)[fs2]
		blocuri = 6
	else:
		frecv = _AC3_FRECVENTE[fscod]
		blocuri = _EAC3_BLOCURI[(b[i + 4] >> 4) & 3]
	acmod = (b[i + 4] >> 1) & 7
	lfe = b[i + 4] & 1
	kbps = int(lungime * 8 * frecv / (256.0 * blocuri) / 1000 + 0.5)
	independent = strmtyp != 1 and ((b[i + 2] >> 3) & 7) == 0
	return (lungime, kbps, frecv, _AC3_CANALE[acmod], lfe, bsid, independent, blocuri, acmod)


_DTS_FRECVENTE = (0, 8000, 16000, 32000, 0, 0, 11025, 22050, 44100, 0, 0, 12000, 24000, 48000, 0, 0)
_DTS_CANALE = (1, 2, 2, 2, 2, 3, 3, 4, 4, 5)
_DTS_DEBITE = (32, 56, 64, 96, 112, 128, 192, 224, 256, 320, 384, 448, 512, 576, 640, 768, 960, 1024, 1152, 1280,
	1344, 1408, 1411, 1472, 1536)


def antet_dts(b, i):
	"""(length, kbps, frequency, channels, lfe, samples) for a DTS core frame (big-endian, 16-bit), with
	DTS-HD extension included in length when present, or None."""
	if i + 12 > len(b) or b[i:i + 4] != b"\x7f\xfe\x80\x01":
		return None
	if ((b[i + 4] >> 2) & 0x1F) != 31:          # samples at the end: always 32
		return None
	npcm = (((b[i + 4] & 1) << 6) | (b[i + 5] >> 2)) + 1
	lungime = (((b[i + 5] & 3) << 12) | (b[i + 6] << 4) | (b[i + 7] >> 4)) + 1
	amode = ((b[i + 7] & 0x0F) << 2) | (b[i + 8] >> 6)
	sr = (b[i + 8] >> 2) & 0x0F
	rate = ((b[i + 8] & 3) << 3) | (b[i + 9] >> 5)
	lfe = (b[i + 10] >> 1) & 3
	if lungime < 96 or npcm & 7 or amode > 9 or not _DTS_FRECVENTE[sr] or lfe == 3:
		return None
	j = i + lungime
	if j + 10 <= len(b) and b[j:j + 4] == b"\x64\x58\x20\x25":
		# DTS-HD: extension substream (sync 0x64582025) sits after core; skipped over
		mare = (b[j + 5] >> 5) & 1
		if mare:
			ext = ((((b[j + 6] & 0x01) << 19) | (b[j + 7] << 11) | (b[j + 8] << 3) | (b[j + 9] >> 5)) & 0xFFFFF) + 1
		else:
			ext = (((b[j + 6] & 0x1F) << 11) | (b[j + 7] << 3) | (b[j + 8] >> 5)) + 1
		lungime += ext
	kbps = _DTS_DEBITE[rate] if rate < len(_DTS_DEBITE) else 0
	return (lungime, kbps, _DTS_FRECVENTE[sr], _DTS_CANALE[amode], 1 if lfe else 0, npcm * 32)


def antet_s302m(b, i):
	"""(length, kbps, 48000, channels, bits) for a PCM SMPTE 302M packet (4-byte AES3 header), or None."""
	if i + 4 > len(b):
		return None
	marime = (b[i] << 8) | b[i + 1]
	canale = ((b[i + 2] >> 6) & 3) * 2 + 2
	biti = ((b[i + 3] >> 4) & 3) * 4 + 16
	if biti > 24 or b[i + 3] & 0x0F or marime < 20:
		return None
	pereche = {16: 5, 20: 6, 24: 7}[biti] * (canale // 2)
	if marime % pereche:
		return None
	return (marime + 4, 48000 * canale * biti // 1000, 48000, canale, biti)


# ---------------------------------------------------------------- AAC: ADTS and LATM/LOAS headers

FRECVENTE_AAC = (96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000, 7350)


def antet_adts(b, i):
	"""(length, frequency, channels, profile) or None."""
	if i + 7 > len(b) or b[i] != 0xFF or (b[i + 1] & 0xF6) != 0xF0:
		return None
	profil = (b[i + 2] >> 6) + 1          # audio object type: 1 main, 2 LC, 3 SSR
	idx = (b[i + 2] >> 2) & 15
	if idx >= len(FRECVENTE_AAC):
		return None
	canale = ((b[i + 2] & 1) << 2) | (b[i + 3] >> 6)
	lungime = ((b[i + 3] & 3) << 11) | (b[i + 4] << 3) | (b[i + 5] >> 5)
	if lungime < 7:
		return None
	return (lungime, FRECVENTE_AAC[idx], canale, profil)


class _Biti(object):
	"""Bit reading for LATM (rare path; doesn't need to be fast)."""

	def __init__(self, b, i, sfarsit):
		self.b = b
		self.poz = i * 8
		self.sfarsit = sfarsit * 8

	def ia(self, n):
		if self.poz + n > self.sfarsit:
			raise ValueError("LATM taiat")
		v = 0
		for _k in range(n):
			octet = self.b[self.poz >> 3]
			v = (v << 1) | ((octet >> (7 - (self.poz & 7))) & 1)
			self.poz += 1
		return v


def _asc(r):
	"""AudioSpecificConfig: (object type, frequency, channels)."""
	tip = r.ia(5)
	if tip == 31:
		tip = 32 + r.ia(6)
	idx = r.ia(4)
	frecv = r.ia(24) if idx == 15 else (FRECVENTE_AAC[idx] if idx < len(FRECVENTE_AAC) else 0)
	canale = r.ia(4)
	if tip in (5, 29):
		idx2 = r.ia(4)
		frecv = r.ia(24) if idx2 == 15 else (FRECVENTE_AAC[idx2] if idx2 < len(FRECVENTE_AAC) else frecv)
	return (tip, frecv, canale)


def _latm_valoare(r):
	cati = r.ia(2)
	v = 0
	for _k in range(cati + 1):
		v = (v << 8) | r.ia(8)
	return v


def antet_loas(b, i):
	"""(length, config) for a LOAS frame (sync 0x2B7); config = (object type, frequency, channels) when frame
	carries StreamMuxConfig, else None. None if not a LOAS frame."""
	if i + 3 > len(b) or b[i] != 0x56 or (b[i + 1] & 0xE0) != 0xE0:
		return None
	lungime = 3 + (((b[i + 1] & 0x1F) << 8) | b[i + 2])
	if lungime < 4:
		return None
	config = None
	if i + lungime <= len(b):
		config = config_loas(b, i, lungime)[0]
	return (lungime, config)


def config_loas(b, i, lungime):
	"""(config, bits): AAC configuration from the LOAS frame's StreamMuxConfig at i and how many bits from the
	payload start it covers; (None, 0) without configuration in frame or when unreadable."""
	try:
		r = _Biti(b, i + 3, i + lungime)
		if r.ia(1):                             # useSameStreamMux = 1: no StreamMuxConfig
			return (None, 0)
		versiune = r.ia(1)
		if versiune:
			if r.ia(1):                         # audioMuxVersionA: not used in DVB
				return (None, 0)
			_latm_valoare(r)                    # taraBufferFullness
		r.ia(1)                                 # allStreamsSameTimeFraming
		r.ia(6)                                 # numSubFrames
		r.ia(4)                                 # numProgram
		r.ia(3)                                 # numLayer
		if versiune:
			_latm_valoare(r)                    # lungimea ASC
		config = _asc(r)
		return (config, r.poz - (i + 3) * 8)
	except (ValueError, IndexError):
		return (None, 0)


PROFILURI_AAC = {1: "AAC Main", 2: "AAC", 3: "AAC SSR", 4: "AAC LTP", 5: "HE-AAC", 29: "HE-AAC v2"}

# ---------------------------------------------------------------- from PES to elementary stream


class Pes(object):
	"""Reconstructs PES packets from chunks read from demuxer and passes on the audio part (elementary
	stream)."""

	def __init__(self):
		self.tampon = bytearray()
		# private audio packets (0xBD) in a row whose start is a PCM 302M header with packet size
		self.s302m = 0

	def _nota_302m(self, sid, pachet, inceput):
		rest = len(pachet) - inceput
		if sid == 0xBD and rest >= 24:
			marime = (pachet[inceput] << 8) | pachet[inceput + 1]
			if marime + 4 == rest and not pachet[inceput + 3] & 0x0F:
				self.s302m += 1
				return
		self.s302m = 0

	def adauga(self, date):
		"""-> elementary stream (bytes) extracted from complete PES packets so far."""
		t = self.tampon
		t += date
		iesire = bytearray()
		while True:
			i = t.find(b"\x00\x00\x01")
			if i < 0:
				if len(t) > 2:
					del t[:len(t) - 2]
				break
			if i:
				del t[:i]
			if len(t) < 9:
				break
			sid = t[3]
			lung = (t[4] << 8) | t[5]
			audio = 0xC0 <= sid <= 0xDF or sid == 0xBD
			if lung == 0:
				# PES without length (video only): until the next start
				j = t.find(b"\x00\x00\x01", 6)
				if j < 0:
					if len(t) > PES_MAX:
						del t[:]
					break
				pachet = bytes(t[:j])
				del t[:j]
			else:
				if len(t) < 6 + lung:
					break
				pachet = bytes(t[:6 + lung])
				del t[:6 + lung]
			if not audio or len(pachet) < 9 or (pachet[6] & 0xC0) != 0x80:
				continue
			inceput = 9 + pachet[8]
			if inceput < len(pachet):
				self._nota_302m(sid, pachet, inceput)
				iesire += pachet[inceput:]
		return bytes(iesire)


# ---------------------------------------------------------------- core for formats without scale factors

# type -> its number in eHdsSpectru.frame (lib/dvb/hdsspectru.h)
FEL_NUCLEU = {"adts": 1, "loas": 2, "ac3": 3, "eac3": 4, "dts": 5, "s302m": 6}
CADRE_PE_SECUNDA_MAX = 32.0      # maximum frames per second received by the kernel (the screen draws 20 per second)
INFO_NUCLEU_LA = 50              # after this many frames given to the kernel, its sampling and channels are read again
RELE_PANA_LA_FARA_BARE = 24      # frames rejected by the kernel in a row, with none good: "no-bars"

# For testing: a function that returns an object with frame(type, bytes) and info(), like eHdsSpectru. None: eHdsSpectru
# is searched in enigma, only once.
FABRICA_SPECTRU = None
_spectru_cautat = [False, None]


def fabrica_spectru():
	"""The kernel constructor (eHdsSpectru), or None when the image does not have it (old enigma2, PC)."""
	if FABRICA_SPECTRU is not None:
		return FABRICA_SPECTRU
	if not _spectru_cautat[0]:
		_spectru_cautat[0] = True
		try:
			from enigma import eHdsSpectru
			_spectru_cautat[1] = eHdsSpectru
		except Exception:
			_spectru_cautat[1] = None
	return _spectru_cautat[1]


def lungime_loas(b, i):
	"""The length of a LOAS frame (3-byte header only), or 0."""
	if i + 3 > len(b) or b[i] != 0x56 or (b[i + 1] & 0xE0) != 0xE0:
		return 0
	lungime = 3 + (((b[i + 1] & 0x1F) << 8) | b[i + 2])
	return lungime if lungime >= 4 else 0


CODEC_TEXT = {"ac3": "AC-3", "eac3": "E-AC-3", "dts": "DTS", "s302m": "PCM"}

# ---------------------------------------------------------------- type recognition and frame reading


class Flux(object):
	"""Elementary stream: finds the type, reads frames, and keeps what it finds. No threads; fed by Analyzer."""

	def __init__(self, ceas=time.time):
		self.ceas = ceas
		self.es = bytearray()
		self.fel = None              # "mp2", "mp1", "adts", "loas", "ac3", "eac3", "dts", "s302m" when certain
		self.info = {}
		self.cadre = deque(maxlen=CADRE_TINUTE)   # (time, subbands, f0, f1), from any format
		self.octeti = deque()        # (time, bytes) for measured bitrate
		self.numar_cadre = 0
		self.cadre_rele = 0
		self.octeti_primiti = 0
		# [second, [how many frames had subband k as the highest with data, for k = 0..31]]
		self.benzi_sus = deque(maxlen=BANDA_FEREASTRA_S + 2)
		self._banda_gata = (None, -1)                          # (second, top band) calculated last
		self.lacat = threading.Lock()
		# kernel (formats without scale factors)
		self.nucleu = None
		self._nucleu_cautat = False
		self._pas = 1                # every `_pas`-th frame is given to the core
		self._pana_la_nucleu = 0
		self._date_nucleului = 0
		self.nucleu_bune = 0
		self.nucleu_rele_la_rand = 0
		self._info_la = 0
		self._config_loas = None     # (LOAS config bits, last byte mask, config read from them) recognition:
		# previous positions were checked in the previous chunk and do not start any frame, so the search
		# continues from here (on unknown audio the cost remains on new bytes, not the whole buffer); starts cut
		# off by the end of data are retried when their bytes arrive
		self._reluare = 0
		self._taiate = []
		# audio duration from read frames (for the nominal bitrate of a test file)
		self.durata_cadre = 0.0
		self.octeti_cadre = 0
		# PES packets in a row that look like PCM 302M (Pes.s302m); 302M has no sync, so it is only attempted
		# then
		self.pachete_302m = 0

	# ---- recognition

	def _lungime(self, fel, b, i):
		if fel == "mp2":
			a = antet_mp2(b, i)
		elif fel == "mp1":
			a = antet_mp1(b, i)
		elif fel == "adts":
			a = antet_adts(b, i)
		elif fel == "loas":
			return lungime_loas(b, i)
		elif fel == "ac3":
			a = antet_ac3(b, i)
		elif fel == "eac3":
			a = antet_eac3(b, i)
		elif fel == "dts":
			a = antet_dts(b, i)
		else:
			a = antet_s302m(b, i)
		return a[0] if a else 0

	_FELURI = {0xFF: ("mp2", "mp1", "adts"), 0x56: ("loas",), 0x0B: ("ac3", "eac3"), 0x7F: ("dts",)}
	# how many bytes the header of each type requires (header_*): with fewer, the frame is not corrupted, but cut off by the end of data
	_ANTET_MIN = {"mp2": 4, "mp1": 4, "adts": 7, "loas": 3, "ac3": 8, "eac3": 6, "dts": 12, "s302m": 4}
	# first two bytes of a possible frame: 0xFF / 0x56 with 111xxxxx after them, 0x0B 0x77, 0x7F 0xFE (searched in C, not
	# byte by byte in Python)
	_SINCRONIZARE = re.compile(b"[\xff\x56][\xe0-\xff]|\x0b\x77|\x7f\xfe")

	def _recunoaste(self):
		"""Search for three frames in a row of the same type; -> True if the type is certain (and the stream starts
		with a frame). PCM 302M has no sync: it is only attempted at the start of a packet (start of the gathered
		stream). A start that looks good but is cut off by the end of data does not stop the search: if there are three
		full frames further on, they win; otherwise, the rest is awaited from the first cut start. Nothing is checked
		twice: the search continues from where it left off in the previous chunk (self._resume), and starts cut off
		from then (self._cut) are retried with new bytes; what is before them and the resume point is left. On unknown
		audio, the cost per chunk remains on its bytes."""
		b = self.es
		n = len(b)
		taiate = []
		if self.pachete_302m:
			r = self._incearca("s302m", b, 0, n)
			if r:
				return True
			if r is False:
				taiate.append(0)
		for i in self._taiate:
			if taiate and i <= taiate[-1]:
				continue
			if i + 4 > n:
				taiate.append(i)
				continue
			taiat = False
			for fel in self._FELURI.get(b[i], ()):
				r = self._incearca(fel, b, i, n)
				if r:
					return True
				if r is False:
					taiat = True
			if taiat:
				taiate.append(i)
		i = min(self._reluare, n)
		cauta = self._SINCRONIZARE.search
		while i + 4 <= n:
			m = cauta(b, i)
			if m is None:
				i = max(i, n - 1)       # the last byte may start a frame with incoming bytes
				break
			i = m.start()
			if i + 4 > n:
				break
			taiat = False
			for fel in self._FELURI.get(b[i], ()):
				r = self._incearca(fel, b, i, n)
				if r:
					return True
				if r is False:
					taiat = True
			if taiat:
				taiate.append(i)
			i += 1
		# kept only from the first cut start (or from the resume point)
		k = min(taiate[0] if taiate else i, i, n)
		if k:
			del b[:k]
		self._taiate = [t - k for t in taiate]
		self._reluare = i - k
		return False

	def _incearca(self, fel, b, i, n):
		"""Three frames of type `fel` from i: type is remembered, stream starts from i and -> True; good frames
		until end of data (maybe, with remainder): False; otherwise None. A header missing bytes at the end of
		data is "cut" (False), not corrupted: retry with incoming bytes."""
		h = self._ANTET_MIN.get(fel, 4)
		if i + h > n:
			return False
		l1 = self._lungime(fel, b, i)
		if not l1:
			return None
		if i + l1 + h > n:
			return False
		l2 = self._lungime(fel, b, i + l1)
		if not l2:
			return None
		if i + l1 + l2 + h > n:
			return False
		l3 = self._lungime(fel, b, i + l1 + l2)
		if not l3:
			return None
		del b[:i]
		self.fel = fel
		self._pas = 1
		self._pana_la_nucleu = 0
		self._reluare = 0
		self._taiate = []
		return True

	# ---- frames

	def adauga(self, es):
		acum = self.ceas()
		if es:
			self.octeti_primiti += len(es)
			self.es += es
		# after a sync loss, it searches again in what remains (at most a few times per chunk)
		for _incercare in range(8):
			if self.fel is None and not self._recunoaste():
				return
			if not self._cadrele(acum):
				return

	def _cadrele(self, acum):
		"""Reads full frames from the start of the stream. -> True if sync was lost along the way."""
		b = self.es
		i = 0
		n = len(b)
		fel = self.fel
		while i + 4 <= n:
			if fel == "mp2" or fel == "mp1":
				a = antet_mp2(b, i) if fel == "mp2" else antet_mp1(b, i)
				if a is None:
					self._pierdut(i)
					return True
				if i + a[0] > n:
					break
				f = factori_mp2(b, i, a) if fel == "mp2" else factori_mp1(b, i, a)
				if f is None:
					self.cadre_rele += 1
				else:
					self._nota_nivele(acum, f)
				self._nota_mpeg(a, acum, fel)
				i += a[0]
			else:
				# full header before reading: a few missing bytes at the end of the chunk are not a sync
				# loss (AC-3 requires 8, DTS 12)
				if i + self._ANTET_MIN.get(fel, 4) > n:
					break
				lung = self._lungime(fel, b, i)
				if not lung:
					self._pierdut(i)
					return True
				if i + lung > n:
					break
				# DTS: the DTS-HD extension after the kernel enters the length only when its header is in the buffer
				if fel == "dts" and i + lung + 10 > n:
					break
				self._cadru_nucleu(fel, b, i, lung, acum)
				i += lung
			self.numar_cadre += 1
		if i:
			del b[:i]
		if len(b) > ES_MAX:
			del b[:]
		return False

	def _pierdut(self, i):
		"""Sync lost (missing or corrupted bytes): the type is searched again from position i. For PCM
		302M (no sync), it waits for the next packet start."""
		if self.fel == "s302m":
			del self.es[:]
		else:
			del self.es[:i + 1]
		self.fel = None
		self._reluare = 0
		self._taiate = []
		self.cadre_rele += 1

	def _nota_nivele(self, acum, f):
		"""Levels of a frame (subbands, f0, f1), from any format."""
		with self.lacat:
			self.cadre.append((acum, f[0], f[1], f[2]))
		self.nota_banda(_banda_sus(f), acum)

	def _nota_debit(self, octeti, acum):
		self.octeti.append((acum, octeti))
		while self.octeti and acum - self.octeti[0][0] > DEBIT_FEREASTRA_S:
			self.octeti.popleft()

	def debit_masurat(self):
		"""kbit/s from the bytes of frames in the last 2 seconds, or 0."""
		copie = list(self.octeti)     # the analyzer thread changes it; list() copies it from a chunk
		if len(copie) < 2:
			return 0
		t0 = copie[0][0]
		t1 = copie[-1][0]
		if t1 - t0 < 0.25:
			return 0
		total = sum(o for _t, o in copie[1:])
		return int(round(total * 8 / (t1 - t0) / 1000.0))

	def _nota_durata(self, octeti, esantioane, frecv):
		if frecv:
			self.durata_cadre += float(esantioane) / frecv
			self.octeti_cadre += octeti

	def _nota_mpeg(self, a, acum, fel):
		lungime, kbps, frecv, mod, ext, crc, lsf = a
		strat = "Layer II" if fel == "mp2" else "Layer I"
		self.info = {
			"format": fel, "codec": ("MPEG-2 " if lsf else "MPEG-1 ") + strat, "debit": kbps,
			"esantionare": frecv, "mod": MODURI[mod], "canale": 1 if mod == 3 else 2, "crc": crc, "bare": True,
		}
		self._nota_debit(lungime, acum)
		self._nota_durata(lungime, (1152 if not lsf else 576) if fel == "mp2" else 384, frecv)

	def _nota_aac(self, lungime, config, acum):
		info = dict(self.info) if self.info.get("format") == "aac" else {"format": "aac", "codec": "AAC", "bare": False}
		if config:
			tip, frecv, canale = config
			if not info.get("sbr"):
				info["codec"] = PROFILURI_AAC.get(tip, "AAC")
			if frecv and not info.get("din_nucleu"):
				info["esantionare"] = frecv
			if tip == 29:
				info["canale"] = 2              # parametric stereo: one channel in the stream, two at the output
			elif canale and not info.get("din_nucleu"):
				info["canale"] = canale
		self._nota_debit(lungime, acum)
		info["debit"] = self.debit_masurat()
		info["debit_masurat"] = True
		self.info = info
		frecv = info.get("esantionare") or 48000
		self._nota_durata(lungime, 1024, frecv / 2 if self._he_aac() else frecv)

	def _he_aac(self):
		return bool(self.info.get("sbr")) or str(self.info.get("codec", "")).startswith("HE-AAC")

	# ---- formats given to the core

	def _config_aac(self, fel, b, i, lung):
		"""AAC configuration (type, frequency, channels) from the frame header: ADTS directly; LOAS only when the frame
		carries StreamMuxConfig. Encoders repeat it in every frame: it is read bit by bit once, then recognized by the
		same bits at the start of the frame (without reading them)."""
		if fel == "adts":
			a = antet_adts(b, i)
			return (a[3], a[1], a[2]) if a else None
		if i + 4 > len(b) or b[i + 3] & 0x80:           # useSameStreamMux: nothing new in the frame
			return None
		tinut = self._config_loas
		if tinut:
			octeti, masca, config = tinut
			k = len(octeti)
			bucata = bytearray(b[i + 3:i + 3 + k])
			if len(bucata) == k:
				bucata[-1] &= masca
				if bytes(bucata) == octeti:
					return config
		config, biti = config_loas(b, i, lung)
		if config and biti:
			k = (biti + 7) // 8
			masca = (0xFF << (k * 8 - biti)) & 0xFF
			bucata = bytearray(b[i + 3:i + 3 + k])
			bucata[-1] &= masca
			self._config_loas = (bytes(bucata), masca, config)
		return config

	def _cadru_nucleu(self, fel, b, i, lung, acum):
		"""An AAC / AC-3 / E-AC-3 / DTS / PCM frame: header information and, every `_pas`-th, core
		levels."""
		sare = False
		if fel in ("adts", "loas"):
			config = self._config_aac(fel, b, i, lung)
			self._nota_aac(lung, config, acum)
			# AAC frames have 1024 kernel samples; with SBR, the heard sampling is double that
			cps = (self.info.get("esantionare") or 48000) / 1024.0
			if self._he_aac():
				cps /= 2.0
		else:
			if fel == "ac3":
				a = antet_ac3(b, i)
				lungime, kbps, frecv, canale, lfe = a[:5]
				esantioane = 1536
			elif fel == "eac3":
				a = antet_eac3(b, i)
				lungime, kbps, frecv, canale, lfe = a[:5]
				esantioane = 256 * a[7]
				sare = not a[6]
			elif fel == "dts":
				a = antet_dts(b, i)
				lungime, kbps, frecv, canale, lfe = a[:5]
				esantioane = a[5]
			else:
				a = antet_s302m(b, i)
				lungime, kbps, frecv, canale = a[:4]
				lfe = 0
				esantioane = (a[0] - 4) // ({16: 5, 20: 6, 24: 7}[a[4]] * (canale // 2))
			cps = float(frecv) / esantioane
			if not sare:
				info = dict(self.info) if self.info.get("format") == fel else {"format": fel, "bare": False}
				info.update({"codec": CODEC_TEXT[fel], "esantionare": frecv, "canale": canale, "lfe": bool(lfe)})
				# AC-3 / E-AC-3 with acmod 0: two independent mono channels (1+1), written as "two channels", like MP2 dual
				if fel in ("ac3", "eac3") and a[-1] == 0:
					info["mod"] = "dual"
				else:
					info.pop("mod", None)
				if fel == "s302m":
					info["biti"] = a[4]
				if kbps:
					info["debit"] = kbps
				self.info = info
			self._nota_debit(lungime, acum)
			if not sare:
				self._nota_durata(lungime, esantioane, frecv)
		if sare:
			return
		# the ceiling is true (rounding up): AAC 47 -> every second, AC-3 31 -> every, DTS 94 -> third
		self._pas = max(1, int(math.ceil(cps / CADRE_PE_SECUNDA_MAX - 1e-9)))
		self._pana_la_nucleu -= 1
		if self._pana_la_nucleu > 0:
			return
		self._pana_la_nucleu = self._pas
		nucleu = self._nucleu()
		if nucleu is None:
			return
		try:
			rez = nucleu.cadru(FEL_NUCLEU[fel], bytes(b[i:i + lung]))
		except Exception:
			rez = None
		self._date_nucleului += 1
		if rez:
			f0, f1 = rez
			self.nucleu_bune += 1
			self.nucleu_rele_la_rand = 0
			self._nota_nivele(acum, (32, list(f0), list(f1) if f1 is not None else None))
			self.info["bare"] = True
		else:
			self.nucleu_rele_la_rand += 1
			self.cadre_rele += 1
			if self.nucleu_rele_la_rand >= RELE_PANA_LA_FARA_BARE:
				self.info["bare"] = False
		if self._date_nucleului >= self._info_la:
			self._info_la = self._date_nucleului + INFO_NUCLEU_LA
			self._info_din_nucleu(fel, nucleu)

	def _nucleu(self):
		if not self._nucleu_cautat:
			self._nucleu_cautat = True
			fabrica = fabrica_spectru()
			try:
				self.nucleu = fabrica() if fabrica is not None else None
			except Exception:
				self.nucleu = None
		return self.nucleu

	def _info_din_nucleu(self, fel, nucleu):
		"""For AAC, the kernel knows what is not visible in the header: SBR (HE-AAC), parametric stereo, heard sampling."""
		try:
			d = nucleu.info()
		except Exception:
			return
		if not d or fel not in ("adts", "loas") or not d.get("bune"):
			return
		info = dict(self.info)
		info["din_nucleu"] = True
		if d.get("esantionare"):
			info["esantionare"] = d["esantionare"]
		if d.get("ps"):
			info["codec"] = "HE-AAC v2"
			info["sbr"] = True
			info["canale"] = 2
		elif d.get("sbr"):
			info["codec"] = "HE-AAC"
			info["sbr"] = True
		if d.get("canale") and not d.get("ps"):
			info["canale"] = d["canale"]
		if d.get("lfe"):
			info["lfe"] = True
		self.info = info

	def are_nucleu(self):
		"""False when a format requiring the kernel does not have it (old image); True otherwise."""
		if self.fel not in FEL_NUCLEU:
			return True
		return self._nucleu() is not None

	def debit_nominal(self):
		"""Bytes per second from the length and duration of read frames (for test files), or 0."""
		if self.durata_cadre <= 0:
			return 0
		return int(self.octeti_cadre / self.durata_cadre)

	# ---- what the screen and web read

	def nota_banda(self, sus, acum):
		"""Highest subband with data of a frame (-1: empty frame), counted per second."""
		if sus < 0:
			return
		secunda = int(acum)
		with self.lacat:
			if not self.benzi_sus or self.benzi_sus[-1][0] != secunda:
				self.benzi_sus.append([secunda, [0] * 32])
			self.benzi_sus[-1][1][min(sus, 31)] += 1

	def banda_sus(self, acum=None):
		"""Highest subband with data in at least BANDA_PRAG of the frames from the last BANDA_FEREASTRA_S seconds,
		or -1 if unknown. Calculated at most once per second (the screen requests it every frame)."""
		if acum is None:
			acum = self.ceas()
		secunda = int(acum)
		if self._banda_gata[0] == secunda:
			return self._banda_gata[1]
		total = [0] * 32
		with self.lacat:
			for s, numere in self.benzi_sus:
				if acum - s <= BANDA_FEREASTRA_S:
					for k in range(32):
						total[k] += numere[k]
		n = sum(total)
		sus = -1
		if n:
			prag = BANDA_PRAG * n
			strans = 0
			for k in range(31, -1, -1):
				strans += total[k]
				if strans >= prag:
					sus = k
					break
		self._banda_gata = (secunda, sus)
		return sus

	def nivele(self, fereastra, acum=None):
		"""(subbands, f0, f1) with the lowest index (peak) from frames in the last `fereastra` seconds; if
		no frame arrived in the window, the newest frame. None without frames. `subbenzi` stops at the
		station's top band (banda_sus), so bars stretch only on frequencies the station transmits."""
		if acum is None:
			acum = self.ceas()
		with self.lacat:
			cadre = list(self.cadre)
		if not cadre:
			return None
		alese = [c for c in cadre if acum - c[0] <= fereastra] or cadre[-1:]
		subbenzi = alese[-1][1]
		sus = self.banda_sus(acum)
		if sus >= 0:
			subbenzi = min(subbenzi, max(BANDA_MINIMA, sus + 1))
		f0 = list(alese[0][2])
		f1 = list(alese[0][3]) if alese[0][3] is not None else None
		for c in alese[1:]:
			for sb in range(32):
				if c[2][sb] < f0[sb]:
					f0[sb] = c[2][sb]
				if f1 is not None and c[3] is not None and c[3][sb] < f1[sb]:
					f1[sb] = c[3][sb]
		return (subbenzi, f0, f1)

	def varsta_ultimului_cadru(self, acum=None):
		if acum is None:
			acum = self.ceas()
		with self.lacat:
			if not self.cadre:
				return None
			return acum - self.cadre[-1][0]


# ---------------------------------------------------------------- data sources


class AnalizorOnline(object):
	"""Same contract as Analyzer, over the passive copy of the GStreamer service already playing. Does
	not open another connection, demuxer, or decoder and does not wait for a thread. The kernel expires the
	spectrum when no more samples arrive; stopping cannot leave the old station's bars on the new one."""

	def __init__(self, service, citeste=None, ceas=time.monotonic):
		if citeste is None:
			from Components.HdsRadioDate import date_online
			citeste = date_online
		self.service = service
		self.citeste = citeste
		self.ceas = ceas
		self.flux = self
		self.info = {}
		self._stare = STARE_ASTEAPTA
		self._nivele = None
		self._oprit = False
		self._fir = None  # DVB analyzer succession contract; online does not create a Python thread
		self._ultima = None

	def porneste(self, inainte=None):
		self._actualizeaza()

	def opreste(self):
		self._oprit = True
		self.service = None
		self._nivele = None
		self.info = {}
		self._stare = STARE_OPRIT

	def oprit(self):
		return self._oprit

	def viu(self):
		return not self._oprit

	def _actualizeaza(self):
		acum = self.ceas()
		if self._oprit or self._ultima is not None and 0 <= acum - self._ultima < 0.03:
			return
		self._ultima = acum
		try:
			d = self.citeste(self.service) or {}
		except Exception:
			d = {}
		self.info = {k: d[k] for k in ("codec", "debit", "debit_aprox", "esantionare", "canale") if k in d}
		if not self.info.get("esantionare"):
			self.info.pop("esantionare", None)
		self.info["format"] = "online"
		self._nivele = None
		try:
			f0, f1 = d.get("spectru") or (None, None)
			def canal(f):
				if f is None or len(f) != 32:
					return None
				return [max(0, min(63, int(round(x)))) for x in f if math.isfinite(x)]
			f0, f1 = canal(f0), canal(f1)
			if f0 is not None and len(f0) == 32 and (f1 is None or len(f1) == 32):
				self._nivele = (32, f0, f1)
		except (TypeError, ValueError, OverflowError):
			pass
		self._stare = STARE_BARE if self._nivele is not None else STARE_ASTEAPTA

	@property
	def stare(self):
		self._actualizeaza()
		return self._stare

	def nivele(self, fereastra=0.06):
		self._actualizeaza()
		return self._nivele

	def descriere(self):
		self._actualizeaza()
		return dict(self.info, stare=self._stare, motiv="")


class SursaDemux(object):
	"""PES filter on the audio PID, on one of the given demuxers (in order)."""

	def __init__(self, pid, cai, os_mod=os, fcntl_mod=None, select_mod=None, iesire=DMX_OUT_TAP):
		self.pid = pid
		self.cai = list(cai)
		self.iesire = iesire
		self.os = os_mod
		self.fcntl = fcntl_mod
		self.select = select_mod
		self.fd = -1
		self.cale = None
		self.poll = None

	def _module(self):
		if self.fcntl is None:
			import fcntl
			self.fcntl = fcntl
		if self.select is None:
			import select
			self.select = select

	def deschide(self, cale):
		"""-> None if the filter is running, otherwise the reason (short technical text, for log)."""
		self._module()
		self.inchide()
		try:
			fd = self.os.open(cale, self.os.O_RDWR | getattr(self.os, "O_NONBLOCK", 0))
		except OSError as e:
			return "%s: %s" % (cale, e.strerror or e)
		try:
			try:
				self.fcntl.ioctl(fd, DMX_SET_BUFFER_SIZE, MARIME_TAMPON)
			except (OSError, IOError):
				pass            # like in the kernel: the default buffer remains, the filter works anyway
			self.fcntl.ioctl(fd, DMX_SET_PES_FILTER,
				PES_FILTRU.pack(self.pid, DMX_IN_FRONTEND, self.iesire, DMX_PES_OTHER, DMX_IMMEDIATE_START))
		except (OSError, IOError) as e:
			try:
				self.os.close(fd)
			except OSError:
				pass
			return "%s: filtrul refuzat (%s)" % (cale, getattr(e, "strerror", None) or e)
		self.fd = fd
		self.cale = cale
		self.poll = self.select.poll()
		self.poll.register(fd, self.select.POLLIN | getattr(self.select, "POLLPRI", 0))
		return None

	def citeste(self, ms):
		"""-> bytes arrived (possibly b"") in at most `ms` milliseconds."""
		if self.fd < 0:
			return b""
		gata = self.poll.poll(ms)
		if not gata:
			return b""
		try:
			return self.os.read(self.fd, CITIRE_MAX)
		except (OSError, IOError) as e:
			if getattr(e, "errno", None) in (11, 4, 75):   # EAGAIN, EINTR, EOVERFLOW (buffer overflow: continuing)
				return b""
			raise

	def inchide(self):
		if self.fd >= 0:
			try:
				self.fcntl.ioctl(self.fd, DMX_STOP)
			except (OSError, IOError):
				pass
			try:
				self.os.close(self.fd)
			except OSError:
				pass
		self.fd = -1
		self.poll = None


# ---------------------------------------------------------------- local relay stream (DAB+ / DVB-T2 from satellite)

CONECTARE_S = 2.0          # connecting to the local relay
ANTET_S = 8.0              # relay response: it waits up to 6 s for the station to appear in the ensemble
ANTET_MAX = 4096
CITIRE_HTTP = 65536        # a DVB-T2 program comes in the entire TS of the PLP (tens of Mbit/s): large chunks
RECONECTARI_MAX = 5        # the relay closes the connection while the station is running (restarted, slow client): new requests, at most
RECONECTARE_PAUZA_S = 2.0  # ... that many, at that time from each other
RECONECTARI_UITATE_S = 30.0  # the stream runs that long after a new request: the count starts over (long listens)
TS_PACHET = 188
_SINCRON = b"\x47"


def adresa_releu(cale):
	"""Path of a reference (field 11, with %3a) -> (host, port, path) if it is a local DAB+ / DVB-T2 relay stream
	(http://127.0.0.1:<port>/dab/... or /t2/...) or DAB+ radio via USB (/dab-rtl/..., second connection to the same session, without opening the stick
	again), otherwise None. Local addresses only: bars do not request anything from the network."""
	try:
		text = cale.decode("utf-8", "replace") if isinstance(cale, bytes) else ("%s" % cale)
	except Exception:
		return None
	text = text.replace("%3a", ":").replace("%3A", ":")
	if not text.lower().startswith("http://"):
		return None
	rest = text[7:]
	gazda_port, _, drum = rest.partition("/")
	gazda, _, port = gazda_port.rpartition(":")
	if not gazda:
		gazda, port = gazda_port, "80"
	if gazda not in ("127.0.0.1", "localhost") or not port.isdigit() or not 0 < int(port) < 65536:
		return None
	bucati = [b for b in drum.split("/") if b]
	if not bucati or bucati[0].lower() not in ("dab", "t2", "t2mi", "dab-rtl"):
		return None
	return gazda, int(port), "/" + "/".join(bucati)


class FiltruTs(object):
	"""TS packets of a PID (or of the first PID with audio, when pid is None), from arbitrary stream chunks (no
	packet boundaries), pasted as from DMX_OUT_TAP: payload of each packet, from the first PES.

	The search is in C, not packet by packet in Python: bytes 1 and 2 of all aligned packets are taken by slicing
	with step 188, and in byte 2 only places with the low byte of the PID are searched (bytes.find). Only
	found packets enter Python (audio track: a few hundred per second), and at DVB-T2, where the PLP TS has tens
	of Mbit/s. Sync (0x47 every 188 bytes) is verified at every chunk, also by slicing; if lost, it searches
	again."""

	def __init__(self, pid=None, de_la_pes=False):
		self.pid = pid if pid is not None and 0 <= pid < 0x1FFF else None
		self.precedent = None
		self.salt = False
		self._rest = b""
		# SUB1812B: with de_la_pes the payload is passed only from a packet that starts a PES (payload_unit_start), and again
		# from the next such packet after a continuity counter jump. A stream joined in the middle of a PES (the image's
		# 8001 stream, AC-3 on 1:0:19:2775:409) otherwise gives the PES splitter a false 00 00 01 with a huge length.
		self.de_la_pes = de_la_pes
		self._in_pes = False
		self._cc = None
		self.salturi = 0           # continuity counter jumps seen (de_la_pes)
		self.pachete = 0           # PID packets passed on
		self.codate = 0            # SUB1812B: PID packets still scrambled (transport_scrambling_control set), not passed on
		self.resincronizari = 0
		self.octeti = 0

	def _sincron(self, date, inceput):
		"""First location >= start where 0x47 repeats every 188 bytes three times (or until the end), or -1."""
		i = date.find(_SINCRON, inceput)
		while i >= 0:
			bun = True
			for k in (1, 2):
				j = i + k * TS_PACHET
				if j < len(date) and date[j:j + 1] != _SINCRON:
					bun = False
					break
			if bun and i + TS_PACHET <= len(date):
				return i
			if bun:
				return -1          # too little data after it: the next chunk is awaited
			i = date.find(_SINCRON, i + 1)
		return -1

	def _aliniate(self, date):
		"""-> (start of the first aligned packet, number of full packets), with sync verified."""
		i = 0
		while True:
			if date[i:i + 1] != _SINCRON:
				i = self._sincron(date, i)
				if i < 0:
					return -1, 0
				self.resincronizari += 1
			n = (len(date) - i) // TS_PACHET
			if n <= 0:
				return i, 0
			sinc = date[i:i + n * TS_PACHET:TS_PACHET]
			if sinc == _SINCRON * n:
				return i, n
			# first packet without 0x47: everything before it is good, from there it searches again
			rau = next(k for k in range(n) if sinc[k:k + 1] != _SINCRON)
			if rau:
				return i, rau
			i = self._sincron(date, i + 1)
			if i < 0:
				return -1, 0
			self.resincronizari += 1

	def _alege_pid(self, date, i, n):
		"""No PID given: first packet with audio PES start (MPEG 0xC0-0xDF or private with audio)."""
		for k in range(n):
			p = date[i + k * TS_PACHET:i + (k + 1) * TS_PACHET]
			if not p[1] & 0x40:
				continue
			o = 4
			afc = (p[3] >> 4) & 3
			if afc & 2:
				o += 1 + p[4]
			if not afc & 1 or o + 4 > TS_PACHET or p[o:o + 3] != b"\x00\x00\x01":
				continue
			if 0xC0 <= p[o + 3] <= 0xDF or _sunet_privat(p, o):
				return ((p[1] & 0x1F) << 8) | p[2]
		return None

	def adauga(self, bucata, continuitate=False):
		"""Extract one PID, optionally reporting speech discontinuities per read."""
		self.salt = False
		if not bucata:
			return b""
		self.octeti += len(bucata)
		date = self._rest + bucata if self._rest else bytes(bucata)
		self._rest = b""
		iesire = bytearray()
		i = 0
		while i < len(date):
			i, n = self._aliniate_de_la(date, i)
			if i < 0:
				self._rest = date[-(2 * TS_PACHET):] if len(date) > 2 * TS_PACHET else date
				break
			if n == 0:
				self._rest = date[i:]
				break
			if self.pid is None:
				self.pid = self._alege_pid(date, i, n)
			if self.pid is not None:
				self._scoate(date, i, n, iesire, continuitate)
			i += n * TS_PACHET
		return bytes(iesire)

	def _aliniate_de_la(self, date, i):
		if i == 0:
			return self._aliniate(date)
		j, n = self._aliniate(date[i:])
		return (j + i if j >= 0 else -1), n

	def _audio_continuu(self, p, iesire):
		# Speech needs a fresh PES boundary after loss. Drop even the prefix
		# of this read: the caller will invalidate its partial audio window.
		afc = (p[3] >> 4) & 3
		invalid = (p[1] & 0x80 or p[3] & 0xc0 or not afc or
			(afc == 2 and p[4] != 183) or (afc == 3 and p[4] > 182))
		if not invalid and p == self.precedent:
			return False
		if (invalid or (afc & 2 and p[4] and p[5] & 0x80) or
			(afc & 1 and self.precedent is not None and (p[3] - self.precedent[3]) % 16 != 1)):
			self.precedent = None
			self.salt = True
			iesire.clear()
		if invalid or not afc & 1 or (self.precedent is None and not p[1] & 0x40):
			return False
		self.precedent = p
		return True

	def _scoate(self, date, i, n, iesire, continuitate):
		sus, jos = self.pid >> 8, self.pid & 0xFF
		sfarsit = i + n * TS_PACHET
		octet1 = date[i + 1:sfarsit:TS_PACHET]
		octet2 = date[i + 2:sfarsit:TS_PACHET]
		cauta = bytes(bytearray([jos]))
		k = octet2.find(cauta)
		while k >= 0:
			b1 = octet1[k]
			# A transport error on the selected PID also breaks speech continuity.
			if b1 & 0x1F == sus and (continuitate or not b1 & 0x80):
				p = date[i + k * TS_PACHET:i + (k + 1) * TS_PACHET]
				if p[3] & 0xC0:
					# a scrambled payload is no PES: counted (the speech reader tells a missing key), never passed on
					self.codate += 1
					if continuitate:
						self._audio_continuu(p, iesire)     # the break is reported to the speech reader
					k = octet2.find(cauta, k + 1)
					continue
				if continuitate and not self._audio_continuu(p, iesire):
					k = octet2.find(cauta, k + 1)
					continue
				afc = (p[3] >> 4) & 3
				if self.de_la_pes and afc & 1:
					cc = p[3] & 0x0F
					if self._cc is not None and cc != (self._cc + 1) & 0x0F and cc != self._cc:
						self._in_pes = False
						self.salturi += 1
					self._cc = cc
					if p[1] & 0x40:
						self._in_pes = True
					if not self._in_pes:
						k = octet2.find(cauta, k + 1)
						continue
				o = 4
				if afc & 2:
					o += 1 + p[4]
				if afc & 1 and o < TS_PACHET:
					iesire += p[o:]
					self.pachete += 1
			k = octet2.find(cauta, k + 1)


class _AsteptareSelect(object):
	"""poll(ms) on a single socket with select.select, where the select module has no poll."""

	def __init__(self, select_mod, sock):
		self.select = select_mod
		self.sock = sock

	def poll(self, ms):
		r, _w, _x = self.select.select([self.sock], [], [], max(0, ms) / 1000.0)
		return r


class SursaHttp(object):
	"""Stream of the station requested a second time from the local DAB+ / DVB-T2 relay (same path as player), for
	bars of a station not coming from the tuner demuxer: at type 1 with http source (eHdsFluxHttp) the audio passes
	through the playback demuxer, where a DMX_IN_FRONTEND filter receives nothing.

	The relay gives each client the same chunks (a single DAB+ decoder / a single TS per station, fixed queue per client, the one
	that doesn't read enough is disconnected itself), so the second client does not touch playback and tunes nothing: the tuner
	is held by the controller (EDI) or the relay's 8001 session. The connection closes when the analyzer stops (at most
	POLL_MS); without clients, the relay stops its source itself, and upon leaving the station, the controller stops it anyway.

	Response: TS (video/MP2T or byte 0x47) -> audio PID packets (FiltruTs); sound without TS (LOAS / MP2 on
	4097, audio/aac or audio/mpeg) -> packed in PES as from demuxer (pes_din_es)."""

	def __init__(self, cale_ref, pid=None, socket_mod=None, select_mod=None, ceas=time.time):
		self.adresa = adresa_releu(cale_ref)
		self.pid = pid if pid is not None and pid > 0 else None
		self.cai = [cale_ref]
		self.socket = socket_mod
		self.select = select_mod
		self.ceas = ceas
		self.sock = None
		self.poll = None
		self.fd = -1
		self.fel = None             # "ts" or "es"
		self.filtru = None
		self.de_la_pes = False      # SUB1812B: FiltruTs(de_la_pes) for a stream joined in the middle (the 8001 stream)
		self._prima = b""
		self._oprire = None
		self.inchis_de_releu = False
		self._inchis_la = 0.0
		self._reconectat_la = 0.0
		self.reconectari = 0

	def leaga_oprirea(self, eveniment):
		"""Analyzer stop event: waiting for the response is interrupted by it."""
		self._oprire = eveniment

	def _module(self):
		if self.socket is None:
			import socket
			self.socket = socket
		if self.select is None:
			import select
			self.select = select

	def _oprit(self):
		return self._oprire is not None and self._oprire.is_set()

	def deschide(self, cale=None):
		"""-> None if the relay sends the stream, otherwise the reason (short technical text, for log)."""
		self._module()
		self.inchide()
		if self.adresa is None:
			return "%s: nu e o adresa a releului local" % (cale or "?")
		gazda, port, drum = self.adresa
		try:
			s = self.socket.create_connection((gazda, port), CONECTARE_S)
		except (OSError, IOError) as e:
			return "%s:%d%s: %s" % (gazda, port, drum, getattr(e, "strerror", None) or e)
		try:
			s.sendall(("GET %s HTTP/1.0\r\nHost: %s:%d\r\nUser-Agent: hdsatelit-bare\r\n\r\n" % (drum, gazda, port))
				.encode("ascii"))
			s.setblocking(False)
		except (OSError, IOError) as e:
			s.close()
			return "%s%s: %s" % (gazda, drum, getattr(e, "strerror", None) or e)
		self.sock = s
		self.fd = s.fileno()
		if hasattr(self.select, "poll"):
			self.poll = self.select.poll()
			self.poll.register(self.fd, self.select.POLLIN | getattr(self.select, "POLLPRI", 0))
		else:
			self.poll = _AsteptareSelect(self.select, s)     # PC without poll (tests on Windows)
		motiv = self._antet(drum)
		if motiv:
			self.inchide()
		return motiv

	def _antet(self, drum):
		"""Read response header (at most ANTET_S, interrupted by stop). -> None or reason."""
		primit = b""
		termen = self.ceas() + ANTET_S
		while b"\r\n\r\n" not in primit:
			if self._oprit():
				return "oprit"
			if self.ceas() > termen:
				return "%s: releul nu a raspuns in %d s" % (drum, ANTET_S)
			if not self.poll.poll(200):
				continue
			try:
				b = self.sock.recv(ANTET_MAX)
			except (OSError, IOError) as e:
				if getattr(e, "errno", None) in (11, 4):
					continue
				return "%s: %s" % (drum, getattr(e, "strerror", None) or e)
			if not b:
				return "%s: releul a inchis fara raspuns" % drum
			primit += b
			if len(primit) > ANTET_MAX and b"\r\n\r\n" not in primit:
				return "%s: antet prea lung" % drum
		antet, _, corp = primit.partition(b"\r\n\r\n")
		randuri = antet.decode("latin-1", "replace").split("\r\n")
		parti = randuri[0].split(" ", 2)
		if len(parti) < 2 or not parti[0].startswith("HTTP/") or parti[1] != "200":
			return "%s: %s" % (drum, randuri[0][:80])
		tip = ""
		for r in randuri[1:]:
			nume, _, valoare = r.partition(":")
			if nume.strip().lower() == "content-type":
				tip = valoare.strip().lower()
		if "mp2t" in tip:
			self.fel = "ts"
		elif tip.startswith("audio/"):
			self.fel = "es"
		else:
			self.fel = None          # found from the first bytes
		self._prima = corp
		return None

	def _fel_din_date(self, date):
		if self.fel is None and len(date) >= 2 * TS_PACHET + 1:
			self.fel = "ts" if date[:1] == _SINCRON and date[TS_PACHET:TS_PACHET + 1] == _SINCRON else "es"
		return self.fel

	def _reconecteaza(self):
		"""Relay closed connection while station is still running (relay restarted by controller, slow client dropped): at
		most RECONECTARI_MAX new requests, RECONECTARE_PAUZA_S apart. A relay turned off completely (leaving station) refuses
		connection on the spot, and the analyzer stops anyway with the station. -> True if stream comes again."""
		acum = self.ceas()
		if (not self.inchis_de_releu or self.reconectari >= RECONECTARI_MAX or self._oprit()
				or acum - self._inchis_la < RECONECTARE_PAUZA_S):
			return False
		self.reconectari += 1
		if self.filtru is not None and self.filtru.pid is not None:
			self.pid = self.filtru.pid           # The PID found in the stream remains
		self.filtru = None
		if self.deschide() is None:
			self.inchis_de_releu = False
			self._reconectat_la = self.ceas()
			return True
		self._inchis_la = self.ceas()
		return False

	def citeste(self, ms):
		"""-> audio PES packets arrived (possibly b"") in at most `ms` milliseconds."""
		if self.sock is None and not self._reconecteaza():
			return b""
		date, self._prima = self._prima, b""
		if (not date or self.fel is None) and self.poll.poll(0 if date else ms):
			try:
				b = self.sock.recv(CITIRE_HTTP)
			except (OSError, IOError) as e:
				if getattr(e, "errno", None) not in (11, 4):
					raise
				b = None
			if b == b"":
				# relay closed (restarted, slow client thrown, station stopped): the analyzer says "data stopped", and
				# subsequent reads request the stream again (_reconnect)
				self.inchis_de_releu = True
				self._inchis_la = self.ceas()
				self.inchide()
			elif b:
				date += b
				if self.reconectari and self.ceas() - self._reconectat_la >= RECONECTARI_UITATE_S:
					self.reconectari = 0         # the stream has been running for a long time after the last new request: other stops are allowed again
		if not date:
			return b""
		fel = self._fel_din_date(date)
		if fel is None:
			self._prima = date        # too little to know the type: kept for the next read
			return b""
		if fel == "es":
			return pes_din_es(date)
		if self.filtru is None:
			self.filtru = FiltruTs(self.pid, de_la_pes=self.de_la_pes)
		return self.filtru.adauga(date)

	def inchide(self):
		if self.sock is not None:
			try:
				self.sock.close()
			except (OSError, IOError):
				pass
		self.sock = None
		self.poll = None
		self.fd = -1


def _sunet_privat(p, o):
	"""A private PES (0xBD) that starts with audio: AC-3 / E-AC-3, DTS or a PCM 302M header whose size is
	exactly the packet size (teletext and subtitles do not pass any test)."""
	if len(p) < o + 13 or p[o + 3] != 0xBD:
		return False
	inceput = o + 9 + p[o + 8]
	date = p[inceput:inceput + 4]
	if len(date) < 4:
		return False
	if date[:2] == b"\x0b\x77" or date == b"\x7f\xfe\x80\x01":
		return True
	lung = (p[o + 4] << 8) | p[o + 5]
	return bool(lung) and ((date[0] << 8) | date[1]) + 4 == lung - 3 - p[o + 8] and not date[3] & 0x0F


def pes_din_ts(date, pid=None):
	"""PES packets of a PID from a transport stream (188 bytes per packet), pasted, as from DMX_OUT_TAP. Without
	pid: first PID carrying MPEG audio PES (stream id 0xC0-0xDF), otherwise first with private audio (0xBD:
	AC-3, E-AC-3, DTS, PCM 302M). -> (pid, bytes)."""
	bucati = {}
	candidati = []               # (pid, e MPEG) in order of appearance
	for i in range(0, len(date) - 187, 188):
		p = date[i:i + 188]
		if p[0] != 0x47:
			continue
		pp = ((p[1] & 0x1F) << 8) | p[2]
		afc = (p[3] >> 4) & 3
		o = 4
		if afc & 2:
			o += 1 + p[4]
		if not afc & 1 or o >= 188:
			continue
		if pid is None and p[1] & 0x40 and p[o:o + 3] == b"\x00\x00\x01" and pp not in bucati:
			mpeg = 0xC0 <= p[o + 3] <= 0xDF
			if mpeg or _sunet_privat(p, o):
				candidati.append((pp, mpeg))
				bucati[pp] = bytearray()
		if pp == pid or (pid is None and pp in bucati):
			bucati.setdefault(pp, bytearray()).extend(p[o:])
	if pid is None and candidati:
		pid = ([c for c, mpeg in candidati if mpeg] or [candidati[0][0]])[0]
	return pid, bytes(bucati.get(pid, b""))


def pes_din_es(es, marime=2024):
	"""An elementary stream (MP2, ADTS) packed in audio PES packets (stream id 0xC0), as from demuxer."""
	iesire = bytearray()
	for i in range(0, len(es), marime):
		bucata = es[i:i + marime]
		iesire += b"\x00\x00\x01\xc0" + struct.pack(">H", len(bucata) + 3) + b"\x80\x00\x00" + bucata
	return bytes(iesire)


class SursaFisier(object):
	"""Stream of a station from a file (TS or PES), given in chunks at audio speed, in a loop. For tests from
	the emulator and on PC, where no demuxer exists."""

	def __init__(self, cale, pid=None, octeti_pe_secunda=None, bucla=True, ceas=time.time, dormi=time.sleep):
		self.cale = cale
		self.pid = pid
		self.bucla = bucla
		self.ceas = ceas
		self.dormi = dormi
		self.date = b""
		self.poz = 0
		self.ops = octeti_pe_secunda
		self.fd = -1
		self.t_ultim = None

	def deschide(self, cale=None):
		try:
			with open(self.cale, "rb") as f:
				brut = f.read()
		except (OSError, IOError) as e:
			return "%s: %s" % (self.cale, e)
		if brut[:1] == b"\x47" and len(brut) >= 376 and brut[188:189] == b"\x47":
			self.pid, self.date = pes_din_ts(brut, self.pid)
		elif brut[:3] == b"\x00\x00\x01":
			self.date = brut
		else:
			self.date = pes_din_es(brut)      # .mp2 / .aac file: elementary stream, without PES
		if not self.date:
			return "%s: nu are sunet" % self.cale
		if not self.ops:
			self.ops = self._debit_estimat()
		self.fd = 0
		self.poz = 0
		self.t_ultim = self.ceas()
		return None

	def _debit_estimat(self):
		"""Bytes per second of the file, from the length and duration of the first frames (any format), plus PES headers."""
		pes = Pes()
		es = pes.adauga(self.date[:400000])
		fl = Flux(ceas=lambda: 0.0)
		fl.pachete_302m = pes.s302m
		fl._nucleu_cautat = True        # lengths only; the kernel is not needed here
		fl.adauga(es)
		ops = fl.debit_nominal()
		if ops:
			return int(ops * 1.03)
		return 24000

	def citeste(self, ms):
		if self.fd < 0:
			return b""
		self.dormi(ms / 1000.0 / 5)
		acum = self.ceas()
		cati = int((acum - self.t_ultim) * self.ops)
		if cati <= 0:
			return b""
		self.t_ultim = acum
		cati = min(cati, CITIRE_MAX)
		bucata = self.date[self.poz:self.poz + cati]
		self.poz += len(bucata)
		if self.poz >= len(self.date):
			if self.bucla:
				self.poz = 0
			else:
				self.fd = -1
		return bucata

	def inchide(self):
		self.fd = -1


# ---------------------------------------------------------------- analyzer (thread)

STARE_OPRIT = "oprit"
STARE_ASTEAPTA = "asteapta"
STARE_BARE = "bare"                 # bars are running (any format)
STARE_FARA_BARE = "fara-bare"       # known format, but without levels (image without kernel, rejected frames)
STARE_ALTUL = "necunoscut"
STARE_FARA_DATE = "fara-date"
# the old name (screen, web, and previous tests)
STARE_MP2 = STARE_BARE
STARE_AAC = STARE_FARA_BARE


def _jurnal(text):
	print("[HdsRadio] %s" % text)


class Analizor(object):
	"""A thread that reads the source and feeds Flux. start() and stop() are called from the enigma2 thread and do not wait."""

	def __init__(self, sursa, ceas=time.time, jurnal=_jurnal, fir=True):
		self.sursa = sursa
		self.ceas = ceas
		self.jurnal = jurnal
		self.flux = Flux(ceas)
		self.pes = Pes()
		self.stare = STARE_OPRIT
		self.motiv = ""
		self._opreste = threading.Event()
		self._fir = None
		self._cu_fir = fir
		self._inainte = None
		self.pornit_la = None
		leaga = getattr(sursa, "leaga_oprirea", None)
		if leaga is not None:
			leaga(self._opreste)     # source waiting for a response (relay) stops with the analyzer

	def porneste(self, inainte=None):
		"""Start thread. `inainte`: previous analyzer (new thread waits for it to close, so there aren't two of
		our filters on the audio PID at once)."""
		self.stare = STARE_ASTEAPTA
		self.pornit_la = self.ceas()
		self._inainte = inainte
		if not self._cu_fir:
			return
		self._fir = threading.Thread(target=self._ruleaza, name="HdsRadioAnaliza")
		self._fir.daemon = True
		self._fir.start()

	def opreste(self):
		self._opreste.set()

	def oprit(self):
		return self._opreste.is_set()

	def viu(self):
		return self._fir is not None and self._fir.is_alive()

	def _ruleaza(self):
		try:
			if self._inainte is not None and self._inainte._fir is not None:
				self._inainte._fir.join(2.0)
			self._inainte = None
			if self._opreste.is_set():
				return
			self.bucla()
		except Exception as e:
			self._stare(STARE_FARA_DATE, "eroare: %s" % e)
		finally:
			try:
				self.sursa.inchide()
			except Exception:
				pass
			if self.stare in (STARE_ASTEAPTA,):
				self.stare = STARE_OPRIT

	def _stare(self, stare, motiv="", nota=""):
		"""`nota` (sound type) enters only the log; `motiv` also reaches description()."""
		if stare != self.stare or motiv != self.motiv:
			self.stare = stare
			self.motiv = motiv
			text = motiv or nota
			self.jurnal("analizor: %s%s" % (stare, (" (%s)" % text) if text else ""))

	def bucla(self):
		"""Open source paths one by one; without data in FARA_DATE_S on all: "no-data" state, no retries."""
		cai = getattr(self.sursa, "cai", None) or [None]
		motive = []
		for cale in cai:
			if self._opreste.is_set():
				return
			if self.stare == STARE_FARA_DATE:
				self._stare(STARE_ASTEAPTA)     # the previous path gave no audio; the next one is attempted
			motiv = self.sursa.deschide(cale) if cale is not None else self.sursa.deschide()
			if motiv:
				motive.append(motiv)
				continue
			if self._citeste_pana_la_oprire():
				return
			if self.motiv and self.stare == STARE_FARA_DATE:
				motive.append("%s: %s" % (cale or "sursa", self.motiv))
			else:
				motive.append("%s: nicio dată în %d s" % (cale or "sursa", FARA_DATE_S))
			self.sursa.inchide()
		if not self._opreste.is_set():
			self._stare(STARE_FARA_DATE, "; ".join(motive))

	def _citeste_pana_la_oprire(self):
		"""-> True if sound arrived (and read until stop), False if no sound byte arrived in FARA_DATE_S. Non-sound
		bytes (video PES, other service with same PID) do not keep the thread waiting: after FARA_DATE_S without
		sound the state is "no-data" and the path is dropped. When poll() responds without data (POLLERR, EAGAIN), a
		short pause keeps the thread away from the processor."""
		inceput = self.ceas()
		primit = False               # audio bytes arrived (elementary stream)
		bruti = False                # bytes arrived on filter
		ultim = inceput
		pauza = POLL_MS / 5000.0
		while not self._opreste.is_set():
			t0 = time.time()
			date = self.sursa.citeste(POLL_MS)
			acum = self.ceas()
			if date:
				bruti = True
				inainte = self.flux.octeti_primiti
				self.hraneste(date)
				if self.flux.octeti_primiti > inainte:
					primit = True
					ultim = acum
			elif time.time() - t0 < pauza:
				self._opreste.wait(pauza)
			if not primit and acum - inceput >= FARA_DATE_S:
				if bruti:
					self._stare(STARE_FARA_DATE, "vin date pe PID, dar nu sunet")
				return False
			if primit and acum - ultim >= FARA_DATE_S:
				self._stare(STARE_FARA_DATE, "datele s-au oprit")
				ultim = acum
		return True

	def hraneste(self, date):
		"""Read chunks -> PES -> elementary stream -> frames; state after it was found."""
		es = self.pes.adauga(date)
		fl = self.flux
		fl.pachete_302m = self.pes.s302m
		if es:
			fl.adauga(es)
		fel = fl.fel
		if fel and fl.numar_cadre:
			info = fl.info
			if info.get("bare") and fl.cadre:
				self._stare(STARE_BARE, nota=info.get("codec", fel))
			elif fel in FEL_NUCLEU and (not fl.are_nucleu() or info.get("bare") is False and fl.nucleu_rele_la_rand
					>= RELE_PANA_LA_FARA_BARE):
				self._stare(STARE_FARA_BARE, nota=info.get("codec", fel))
		elif fel is None and not fl.numar_cadre and fl.octeti_primiti > (262144 if fl.pachete_302m else 32768):
			# PCM 302M packets have up to ~20 KB, and recognition requires three
			self._stare(STARE_ALTUL)

	# ---- for screen and web (from enigma2 thread)

	def nivele(self, fereastra=0.06):
		if self.stare != STARE_BARE:
			return None
		return self.flux.nivele(fereastra)

	def descriere(self):
		"""Audio state and data, as a simple dictionary (for screen and web)."""
		d = dict(self.flux.info)
		d["stare"] = self.stare
		d["motiv"] = self.motiv
		if self.stare == STARE_BARE and d.get("format") in ("mp2", "mp1"):
			d["debit_masurat"] = self.flux.debit_masurat()
		d.pop("din_nucleu", None)
		return d
