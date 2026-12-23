# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSemnatura.py: signature of package updates. The receiver installs only what is
# signed with an HD Satelit key from here, even if the feed server (stb.hdsatelit.com) were compromised: the private key does
# not reside on the server, but on the PC that publishes (in a private folder).
#
# What is verified (Components/HdsActualizari.py): feed's stare.json, byte by byte, with stare.json.sig next to it.
# stare.json has sha256 for each <arch>/Packages ("indexes") and for each .ipk ("packages"), so a single signature
# covers lists and packages. Format (written by oe-build/semnare_feed.py):
#     hdsatelit-signature 1 stare.json
#     ed25519 <key id: first 16 hex signs from sha256(public key)> <signature of 64 bytes, base64> one row
# per key (at a rotation it signs two). It signs PREFIX + scope + 0 + file bytes, so a signature made for another
# file does not pass as this one. Ed25519 comes from python3-cryptography (in image, with python3-pyopenssl)
# or, where it is missing (SH4), from libcrypto via ctypes (_incarcaLibcrypto, with autotest); without
# both, verification fails (nothing is installed), it is never skipped.
#
# Keys (KEYS) come in the enigma2-hdsatelit package, so they change via update, signed with a key the
# receiver already has. Rotation:
#   - primary signs every publication; backup stays only in the encrypted copy, for when the primary is lost or
#     stolen;
#   - new key: first enters here (in an update signed with the current key), publications are then signed with
#     both, only at the end with the new one; the old one leaves here at the earliest after the version with the new
#     key is on all channels;
#   - stolen key: its ID enters REVOCATE, in an update signed with the backup;
#   - all keys lost: new image from stick (with new keys) brings the receiver back; it does not remain blocked.
# The module imports nothing from enigma (PC tests: teste/test_semnare_actualizari.py).

import base64
import binascii
import hashlib
import re

ANTET = 'hdsatelit-semnatura 1'
PREFIX = b'HDSATELIT-SEMNATURA-1\x00'
ALGORITM = 'ed25519'
MARIME_MAX = 8 * 1024
SEMNATURI_MAX = 8

# HD Satelit public keys (Ed25519) trusted by the receiver: (id, public key in hex, role); a line whose
# ID is not actually the key's is set aside
CHEI = (
	('5b37a168db304d40', 'fc8a0063059ac962293f24e9df0eec6b9631bde629d8d95f137b6f30f12d6f51', 'principala'),  # 13.10.2026
	('ab509255ca887bca', '417c5679b51965e3d72c126ecd49cb94f1ee81aaa618305bc6093142b28311cb', 'rezerva'),  # 13.10.2026
)
# IDs of keys removed from trust (lost or stolen): never pass again, even if they were in CHEI
REVOCATE = ()

# why a signature does not pass
LIPSA, FORMA, NECUNOSCUTA, REVOCATA, GRESITA, FARA_VERIFICARE = (
	'lipsa', 'forma', 'necunoscuta', 'revocata', 'gresita', 'fara-verificare')
TEXTE_MOTIV = {
	LIPSA: 'lipseste semnatura',
	FORMA: 'semnatura nu se poate citi',
	NECUNOSCUTA: 'semnata cu o cheie necunoscuta',
	REVOCATA: 'semnata cu o cheie scoasa din incredere',
	GRESITA: 'semnatura nu se potriveste cu fisierul',
	FARA_VERIFICARE: 'semnatura nu se poate verifica pe receptor (python3-cryptography)',
}

_ID = re.compile(r'^[0-9a-f]{16}\Z')
_PUBLICA = re.compile(r'^[0-9a-f]{64}\Z')
_SCOP = re.compile(r'^[A-Za-z0-9._\-]{1,64}\Z')


def id_cheie(publica):
	"""first 16 hex chars of sha256(32-byte public key)"""
	return hashlib.sha256(publica).hexdigest()[:16]


def inel(chei=None, revocate=None):
	"""{id: public key (32 bytes)}: keys from CHEI whose ID is their own, excluding revoked ones"""
	chei = CHEI if chei is None else chei
	scoase = set(REVOCATE if revocate is None else revocate)
	rez = {}
	for intrare in chei:
		try:
			ident, hexa = intrare[0], intrare[1]
		except (TypeError, IndexError, KeyError):
			continue
		if not isinstance(ident, str) or not isinstance(hexa, str) or not _ID.match(ident) or not _PUBLICA.match(hexa):
			continue
		publica = binascii.unhexlify(hexa)
		if id_cheie(publica) != ident or ident in scoase:
			continue
		rez[ident] = publica
	return rez


def mesaj(scop, date):
	"""what is signed for the `scope` file (e.g., stare.json) with `date` bytes"""
	return PREFIX + scop.encode('ascii') + b'\x00' + date


def citeste(text):
	"""(scope, [(id, 64-byte signature)]) from the text of a .sig file; ValueError when it doesn't have the format"""
	if isinstance(text, bytes):
		if len(text) > MARIME_MAX:
			raise ValueError('semnatura prea mare')
		text = text.decode('ascii')
	if len(text) > MARIME_MAX:
		raise ValueError('semnatura prea mare')
	randuri = [r.strip() for r in text.split('\n')]
	randuri = [r for r in randuri if r and not r.startswith('#')]
	if not randuri:
		raise ValueError('fisier gol')
	parti = randuri[0].split(' ')
	if len(parti) != 3 or ' '.join(parti[:2]) != ANTET or not _SCOP.match(parti[2]):
		raise ValueError('antet')
	semnaturi = []
	for r in randuri[1:]:
		p = r.split(' ')
		if len(p) != 3 or p[0] != ALGORITM or not _ID.match(p[1]):
			raise ValueError('rand')
		try:
			s = base64.b64decode(p[2].encode('ascii'), validate=True)
		except (binascii.Error, ValueError):
			raise ValueError('base64')
		if len(s) != 64:
			raise ValueError('lungime')
		semnaturi.append((p[1], s))
	if not semnaturi or len(semnaturi) > SEMNATURI_MAX:
		raise ValueError('numarul semnaturilor')
	return parti[2], semnaturi


# Reserve without python3-cryptography (SPK0512C, 05.12.2026): on receivers where cryptography cannot be built (GI S8120, SH4:
# Rust has no SuperH target) Ed25519 is verified via libcrypto (OpenSSL, the same library that ssl from Python also loads),
# with ctypes. The library is used only after the autotest on the RFC 8032 vector (7.1, TEST 1, empty message): good
# signature passes, same with one bit changed does not. Only EVP_DigestVerify == 1 means good signature (0, -1, -2 do not).
# Any failure on load or autotest = ImportError, so FARA_VERIFICARE, as without cryptography: nothing is skipped.
# Name: without ldconfig on receiver, so the soname directly (OpenSSL 4.x in 6.0 tree: libcrypto.so.4).
NUME_LIBCRYPTO = ('libcrypto.so.4', 'libcrypto.so.3', 'libcrypto.so', 'libcrypto-4-x64.dll', 'libcrypto-3-x64.dll')  # WIN1112D: Windows (MSYS2 has libcrypto-4-x64.dll, not python3-cryptography)
EVP_PKEY_ED25519 = 1087  # NID_ED25519 (obj_mac.h), same in OpenSSL 1.1.1, 3.x and 4.x
_RFC8032_PUBLICA = binascii.unhexlify('d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a')
_RFC8032_SEMNATURA = binascii.unhexlify(
	'e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b')
_libcrypto = None  # None = untried; False = cannot be used; otherwise library loaded and tested


def _verificaLibcrypto(lc, publica, semnatura, date):
	"""True only when libcrypto says the Ed25519 signature matches (EVP_DigestVerify == 1)"""
	try:
		# ctypes.c_char_p receives only bytes (not bytearray or memoryview); any other type = signature that does not
		# pass (memoryview, not bytes(x): bytes(32) would make 32 zeros from a number)
		publica, semnatura, date = (memoryview(x).tobytes() for x in (publica, semnatura, date))
	except (TypeError, ValueError):
		return False
	if len(publica) != 32 or len(semnatura) != 64:
		return False
	cheie = lc.EVP_PKEY_new_raw_public_key(EVP_PKEY_ED25519, None, publica, 32)
	if not cheie:
		lc.ERR_clear_error()
		return False
	ctx = lc.EVP_MD_CTX_new()
	try:
		if not ctx or lc.EVP_DigestVerifyInit(ctx, None, None, None, cheie) != 1:
			return False
		return lc.EVP_DigestVerify(ctx, semnatura, 64, date, len(date)) == 1
	finally:
		if ctx:
			lc.EVP_MD_CTX_free(ctx)
		lc.EVP_PKEY_free(cheie)
		lc.ERR_clear_error()


def _incarcaLibcrypto(nume=None):
	"""libcrypto loaded with ctypes and passed through autotest, or None"""
	global _libcrypto
	if _libcrypto is not None:
		return _libcrypto or None
	nume = NUME_LIBCRYPTO if nume is None else nume
	try:
		import ctypes
	except Exception:
		_libcrypto = False
		return None
	p, n = ctypes.c_void_p, ctypes.c_size_t
	semnaturi = (
		('EVP_PKEY_new_raw_public_key', p, [ctypes.c_int, p, ctypes.c_char_p, n]),
		('EVP_MD_CTX_new', p, []),
		('EVP_DigestVerifyInit', ctypes.c_int, [p, p, p, p, p]),
		('EVP_DigestVerify', ctypes.c_int, [p, ctypes.c_char_p, n, ctypes.c_char_p, n]),
		('EVP_MD_CTX_free', None, [p]),
		('EVP_PKEY_free', None, [p]),
		('ERR_clear_error', None, []),
	)
	stricata = bytes(bytearray(_RFC8032_SEMNATURA[:63]) + bytearray([_RFC8032_SEMNATURA[63] ^ 1]))
	for fisier in nume:
		try:
			lc = ctypes.CDLL(fisier)
			for functie, rez, argumente in semnaturi:
				f = getattr(lc, functie)
				f.restype = rez
				f.argtypes = argumente
			if _verificaLibcrypto(lc, _RFC8032_PUBLICA, _RFC8032_SEMNATURA, b'') is True \
					and _verificaLibcrypto(lc, _RFC8032_PUBLICA, stricata, b'') is False:
				_libcrypto = lc
				return lc
			print('[HdsSemnatura] %s: autotestul Ed25519 nu trece' % fisier)
		except (OSError, AttributeError):
			continue
	_libcrypto = False
	return None


def _ed25519(publica, semnatura, date):
	"""True when Ed25519 signature matches; ImportError when verification cannot be done on the receiver"""
	try:
		from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
		from cryptography.exceptions import InvalidSignature
	except Exception as e:
		lc = _incarcaLibcrypto()
		if lc is None:
			raise ImportError('python3-cryptography: %s; libcrypto: nu se poate folosi' % e)
		return _verificaLibcrypto(lc, publica, semnatura, date)
	try:
		Ed25519PublicKey.from_public_bytes(publica).verify(semnatura, date)
	except (InvalidSignature, ValueError, TypeError):
		return False
	return True


def poateVerifica():
	"""True when Ed25519 signatures can be verified on the receiver (via python3-cryptography or libcrypto),
	with RFC 8032 vector as test; used by support (HdsAsistenta.disponibil)"""
	try:
		return _ed25519(_RFC8032_PUBLICA, _RFC8032_SEMNATURA, b'') is True
	except Exception:  # ImportError and any other (e.g., cryptography without Ed25519)
		return False


def verifica(date, text, scop, chei=None, revocate=None):
	"""(good, reason, id): good when at least one signature from `text` (.sig file content) is of a trusted
	key and matches the `date` bytes of the `scop` file. reason: '' when good, otherwise MISSING, FORMAT,
	UNKNOWN, REVOKED, WRONG or FARA_VERIFICARE; id: the key in question ('' when not a specific one)."""
	if not text:
		return False, LIPSA, ''
	if not isinstance(date, bytes):
		return False, FORMA, ''
	try:
		scop_fisier, semnaturi = citeste(text)
	except (ValueError, UnicodeError):
		return False, FORMA, ''
	if scop_fisier != scop:
		return False, FORMA, ''
	scoase = set(REVOCATE if revocate is None else revocate)
	de_incredere = inel(chei, scoase)
	motiv, ident_motiv = NECUNOSCUTA, semnaturi[0][0]
	m = mesaj(scop, date)
	for ident, s in semnaturi:
		if ident in scoase:
			if motiv == NECUNOSCUTA:
				motiv, ident_motiv = REVOCATA, ident
			continue
		publica = de_incredere.get(ident)
		if publica is None:
			continue
		try:
			if _ed25519(publica, s, m):
				return True, '', ident
		except ImportError as e:
			print('[HdsSemnatura] %s' % e)
			return False, FARA_VERIFICARE, ident
		motiv, ident_motiv = GRESITA, ident
	return False, motiv, ident_motiv


def text_motiv(motiv, ident=''):
	"""reason for a signature that does not pass, for log and the line below the message"""
	t = TEXTE_MOTIV.get(motiv, motiv)
	return '%s (cheia %s)' % (t, ident) if ident and motiv in (NECUNOSCUTA, REVOCATA, GRESITA) else t
