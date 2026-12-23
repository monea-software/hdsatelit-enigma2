/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsvct.h: ATSC table with channel names (Virtual Channel Table, ATSC A/65): TVCT (table_id 0xC8) and CVCT (0xC9), on PSIP
 * base PID 0x1FFB, next to MGT (0xC7). In America many transponders (cable QAM, some satellite transponders) lack DVB SDT:
 * without VCT their channels come out with name made from frequency ("3925V SID 0x01"). Only pure and std functions, without
 * enigma2 and without libdvbsi++ (which lacks VCT), so it tests itself, on PC. Used by scan.cpp.
 *
 * VCT section format: long header (8 bytes: table_id, section_length, transport_stream_id, version,
 * section_number, last_section_number), protocol_version (0), num_channels_in_section, then each channel: short_name
 * 7 x UTF-16 (14 bytes), 4 reserved bits + major 10 + minor 10 + modulation_mode 8 (4 bytes), carrier_frequency (4),
 * channel_TSID (2), program_number (2), ETM_location 2 / access_controlled 1 / hidden 1 / 2 bits (in CVCT path_select,
 * out_of_band) / hide_guide 1 / 3 reserved / service_type 6 (2 bytes), source_id (2), 6 reserved + descriptors_length 10
 * (2), descriptors; after channels 6 reserved + additional_descriptors_length 10 and descriptors; CRC32.
 * Long name: extended_channel_name_descriptor (0xA0) with a multiple_string_structure: number_strings, each string
 * with language (3 bytes) and number_segments, each segment with compression_type, mode, number_bytes and bytes. Only
 * uncompressed segments (compression_type 0) are read in Unicode modes defined from 0x00-0x33 (byte is lower part of Unicode code, mode is upper
 * part) and 0x3F (UTF-16); anything else (Huffman, SCSU, Taiwan) leaves short name.
 *
 * Waiting (scan.cpp): reading starts together with PAT. If VCT is missing when other tables and PMTs are ready,
 * RAGAZ_MS is waited from then only if a valid MGT/STT/VCT section arrived. Without ATSC proof there is no waiting at
 * all. A whole VCT received in the meantime ends waiting
 * immediately. VCT does not define a provider name: source_id identifies program source, not SDT operator.
 *
 * Written from scratch for the HD Satelit image.
 */

#ifndef __lib_dvb_hdsvct_h
#define __lib_dvb_hdsvct_h

#include <stdint.h>
#include <stddef.h>
#include <string>
#include <vector>

namespace hdsvct
{

enum
{
	PID_PSIP = 0x1FFB,
	TID_MGT = 0xC7,
	TID_TVCT = 0xC8,
	TID_CVCT = 0xC9,
	TID_STT = 0xCD,
	TAG_NUME_LUNG = 0xA0,
	RAGAZ_MS = 750,
	MAX_SECTIUNE = 4096,        /* section reader buffer; section_length has 12 bits */
	MAX_CANALE = 2048,
	MAX_NUME = 255,             /* UTF-8 bytes */
	PROGRAM_ANALOGIC = 0xFFFF
};

/* MPEG-2 CRC (polynomial 0x04C11DB7, started from 0xFFFFFFFF, without inversion): over an entire section, with its CRC at the
   tail, gives 0 */
inline uint32_t crc32Mpeg(const uint8_t *d, size_t n)
{
	uint32_t crc = 0xFFFFFFFFu;
	for (size_t i = 0; i < n; ++i)
	{
		crc ^= (uint32_t)d[i] << 24;
		for (int b = 0; b < 8; ++b)
			crc = (crc & 0x80000000u) ? (crc << 1) ^ 0x04C11DB7u : (crc << 1);
	}
	return crc;
}

/* length of a long section (header, body and CRC) when format and CRC are good, otherwise 0; max = how many bytes the
   buffer has */
inline size_t lungimeBuna(const uint8_t *d, size_t max)
{
	if (!d || max < 3)
		return 0;
	if (!(d[1] & 0x80))         /* section_syntax_indicator */
		return 0;
	size_t n = 3 + (((size_t)(d[1] & 0x0F) << 8) | d[2]);
	if (n < 12 || n > max || n > (size_t)MAX_SECTIUNE)
		return 0;
	if (crc32Mpeg(d, n) != 0)
		return 0;
	return n;
}

/* a Unicode code at the tail of UTF-8 text; control characters, single surrogates and nonsensical codes do not enter */
inline void punUtf8(std::string &s, uint32_t c)
{
	if (c < 0x20 || (c >= 0x7F && c < 0xA0) || (c >= 0xD800 && c <= 0xDFFF) || c == 0xFEFF || c == 0xFFFE ||
			c == 0xFFFF || c > 0x10FFFF)
		return;
	if (c < 0x80)
		s += (char)c;
	else if (c < 0x800)
	{
		s += (char)(0xC0 | (c >> 6));
		s += (char)(0x80 | (c & 0x3F));
	}
	else if (c < 0x10000)
	{
		s += (char)(0xE0 | (c >> 12));
		s += (char)(0x80 | ((c >> 6) & 0x3F));
		s += (char)(0x80 | (c & 0x3F));
	}
	else
	{
		s += (char)(0xF0 | (c >> 18));
		s += (char)(0x80 | ((c >> 12) & 0x3F));
		s += (char)(0x80 | ((c >> 6) & 0x3F));
		s += (char)(0x80 | (c & 0x3F));
	}
}

/* without edge spaces and at most MAX_NUME bytes, cut at character boundary */
inline std::string curata(const std::string &s)
{
	size_t a = 0, b = s.size();
	while (a < b && s[a] == ' ')
		++a;
	while (b > a && s[b - 1] == ' ')
		--b;
	std::string r = s.substr(a, b - a);
	if (r.size() > (size_t)MAX_NUME)
	{
		size_t n = MAX_NUME;
		while (n > 0 && ((unsigned char)r[n] & 0xC0) == 0x80)
			--n;
		r.resize(n);
		while (!r.empty() && r[r.size() - 1] == ' ')
			r.resize(r.size() - 1);
	}
	return r;
}

/* UTF-16 units (high byte first) at text tail; la_zero: 0x0000 ends text (short name is padded with it) */
inline void adaugaUtf16(std::string &s, const uint8_t *p, size_t unitati, bool la_zero)
{
	for (size_t i = 0; i < unitati; ++i)
	{
		uint32_t c = ((uint32_t)p[2 * i] << 8) | p[2 * i + 1];
		if (c == 0 && la_zero)
			break;
		if (c >= 0xD800 && c <= 0xDBFF && i + 1 < unitati)
		{
			uint32_t jos = ((uint32_t)p[2 * i + 2] << 8) | p[2 * i + 3];
			if (jos >= 0xDC00 && jos <= 0xDFFF)
			{
				c = 0x10000 + ((c - 0xD800) << 10) + (jos - 0xDC00);
				++i;
			}
		}
		punUtf8(s, c);
	}
}

/* short name: 7 UTF-16 units */
inline std::string numeScurt(const uint8_t *p)
{
	std::string s;
	adaugaUtf16(s, p, 7, true);
	return curata(s);
}

/* multiple_string_structure (n bytes): first string read entirely (all uncompressed segments, in a known mode) and
   not coming out empty; "" if none or if structure goes outside the n bytes */
inline std::string dinSiruri(const uint8_t *p, size_t n)
{
	if (!p || n < 1)
		return std::string();
	int siruri = p[0];
	size_t poz = 1;
	std::string primul;
	for (int i = 0; i < siruri; ++i)
	{
		if (poz + 4 > n)
			return std::string();
		int segmente = p[poz + 3];          /* after language (3 bytes) */
		poz += 4;
		std::string text;
		bool bun = true;
		for (int j = 0; j < segmente; ++j)
		{
			if (poz + 3 > n)
				return std::string();
			int compresie = p[poz], mod = p[poz + 1];
			size_t lung = p[poz + 2];
			poz += 3;
			if (poz + lung > n)
				return std::string();
			const uint8_t *o = p + poz;
			if (!lung)              /* mode and compression_type do not make sense for an empty segment */
				;
			else if (compresie != 0)
				bun = false;
			else if (mod <= 0x06 || (mod >= 0x09 && mod <= 0x0E) || mod == 0x10 ||
				(mod >= 0x20 && mod <= 0x27) || (mod >= 0x30 && mod <= 0x33))
			{
				for (size_t k = 0; k < lung; ++k)
					punUtf8(text, ((uint32_t)mod << 8) | o[k]);
			}
			else if (mod == 0x3F && !(lung & 1))
				adaugaUtf16(text, o, lung / 2, false);
			else
				bun = false;
			poz += lung;
		}
		if (bun)
		{
			text = curata(text);
			if (primul.empty() && !text.empty())
				primul = text;
		}
	}
	return poz == n ? primul : std::string();
}

/* A descriptor loop must end exactly at declared length, including those we do not interpret. */
inline bool descriptoriBuni(const uint8_t *p, size_t n)
{
	size_t poz = 0;
	while (poz < n)
	{
		if (n - poz < 2 || (size_t)p[poz + 1] > n - poz - 2)
			return false;
		poz += 2 + p[poz + 1];
	}
	return true;
}

/* long name from a channel's descriptors (extended_channel_name_descriptor), "" if not present */
inline std::string numeLung(const uint8_t *p, size_t n)
{
	size_t poz = 0;
	while (poz + 2 <= n)
	{
		int tag = p[poz];
		size_t lung = p[poz + 1];
		if (poz + 2 + lung > n)
			break;
		if (tag == TAG_NUME_LUNG)
		{
			std::string s = dinSiruri(p + poz + 2, lung);
			if (!s.empty())
				return s;
		}
		poz += 2 + lung;
	}
	return std::string();
}

struct Canal
{
	int major, minor;
	int tsid;                   /* channel_TSID: stream where channel is */
	int program;                /* program_number = service_id; 0xFFFF canal analogic, 0 neatribuit */
	int source_id;              /* source identifier for EIT/ETT, distinct from SID */
	int tip;                    /* service_type: 1 analogic, 2 televiziune, 3 radio, 4 date */
	bool ascuns;                /* hidden */
	bool in_afara_benzii;       /* CVCT out_of_band: does not belong to tuned stream */
	std::string scurt, lung;
};

struct Sectiune
{
	int tabel, tsid, versiune, numar, ultima;
	std::vector<Canal> canale;
};

/* an entire and good TVCT or CVCT section (CRC, current_next_indicator 1, protocol_version 0, all lengths in
   section); otherwise false */
inline bool citesteVct(const uint8_t *d, size_t max, Sectiune &s)
{
	size_t n = lungimeBuna(d, max);
	if (!n || (d[0] != TID_TVCT && d[0] != TID_CVCT))
		return false;
	if (!(d[5] & 0x01) || d[8] != 0 || d[6] > d[7])
		return false;
	size_t sfarsit = n - 4;     /* without CRC */
	if (sfarsit < 12)
		return false;
	s.tabel = d[0];
	s.tsid = (d[3] << 8) | d[4];
	s.versiune = (d[5] >> 1) & 0x1F;
	s.numar = d[6];
	s.ultima = d[7];
	s.canale.clear();
	int numar_canale = d[9];
	size_t poz = 10;
	for (int i = 0; i < numar_canale; ++i)
	{
		if (poz + 32 > sfarsit)
			return false;
		const uint8_t *c = d + poz;
		Canal k;
		k.scurt = numeScurt(c);
		k.major = ((c[14] & 0x0F) << 6) | (c[15] >> 2);
		k.minor = ((c[15] & 0x03) << 8) | c[16];
		k.tsid = (c[22] << 8) | c[23];
		k.program = (c[24] << 8) | c[25];
		k.source_id = (c[28] << 8) | c[29];
		k.ascuns = (c[26] & 0x10) != 0;
		k.in_afara_benzii = s.tabel == TID_CVCT && (c[26] & 0x04) != 0;
		k.tip = c[27] & 0x3F;
		size_t descriptori = ((size_t)(c[30] & 0x03) << 8) | c[31];
		poz += 32;
		if (poz + descriptori > sfarsit)
			return false;
		if (!descriptoriBuni(d + poz, descriptori))
			return false;
		k.lung = numeLung(d + poz, descriptori);
		poz += descriptori;
		s.canale.push_back(k);
	}
	if (poz + 2 > sfarsit)
		return false;
	size_t adaugati = ((size_t)(d[poz] & 0x03) << 8) | d[poz + 1];
	return poz + 2 + adaugati == sfarsit && descriptoriBuni(d + poz + 2, adaugati);
}

/* an entire and good MGT section (same checks, advertised tables and descriptors in section) */
inline bool mgtBun(const uint8_t *d, size_t max)
{
	size_t n = lungimeBuna(d, max);
	if (!n || d[0] != TID_MGT || !(d[5] & 0x01) || d[8] != 0)
		return false;
	size_t sfarsit = n - 4;
	if (sfarsit < 11)
		return false;
	int tabele = (d[9] << 8) | d[10];
	size_t poz = 11;
	for (int i = 0; i < tabele; ++i)
	{
		/* table_type 2, PID 2, version 1, number_bytes 4, table_type_descriptors_length 2 */
		if (poz + 11 > sfarsit)
			return false;
		size_t descriptori = ((size_t)(d[poz + 9] & 0x0F) << 8) | d[poz + 10];
		poz += 11 + descriptori;
		if (poz > sfarsit)
			return false;
	}
	if (poz + 2 > sfarsit)
		return false;
	size_t descriptori = ((size_t)(d[poz] & 0x0F) << 8) | d[poz + 1];
	return poz + 2 + descriptori <= sfarsit;
}

/* STT A/65: fixed header, protocol_version, system_time, GPS_UTC_offset, daylight_saving, descriptors and CRC. */
inline bool sttBun(const uint8_t *d, size_t max)
{
	size_t n = lungimeBuna(d, max);
	if (n < 20 || n > 1024 || d[0] != TID_STT || (d[1] & 0xF0) != 0xF0 ||
		d[3] || d[4] || d[5] != 0xC1 || d[6] || d[7] || d[8])
		return false;
	return descriptoriBuni(d + 16, n - 20);
}

/* name to put on channel: long one (descriptor 0xA0) if present, otherwise short one */
inline std::string numeCanal(const Canal &c)
{
	return !c.lung.empty() ? c.lung : c.scurt;
}

/* VCT wins for services only from PAT/PMT, empty SDT or generic technical labels. Good SDT name remains. */
inline bool vctCastiga(bool din_sdt, const std::string &nume_acum, int sid = -1);

/* name made by scanner from frequency for a service found only in PAT (scan.cpp: "%d%c SID 0x%02x" on satellite, with H
   or V, "%d SID 0x%02x" on cable and terrestrial) */
inline bool numeDinFrecventa(const std::string &n)
{
	size_t i = 0, cifre = 0;
	while (i < n.size() && n[i] >= '0' && n[i] <= '9')
		++i, ++cifre;
	if (!cifre)
		return false;
	if (i < n.size() && (n[i] == 'H' || n[i] == 'V'))
		++i;
	static const char sid[] = " SID 0x";
	if (n.compare(i, sizeof(sid) - 1, sid) != 0)
		return false;
	i += sizeof(sid) - 1;
	size_t hexa = 0;
	while (i < n.size() && ((n[i] >= '0' && n[i] <= '9') || (n[i] >= 'a' && n[i] <= 'f') || (n[i] >= 'A' && n[i] <= 'F')))
		++i, ++hexa;
	return hexa > 0 && i == n.size();
}

/* Technical labels, not station names. When SID is known, numeric label must represent it. "Channel
   4" and other numeric commercial names remain good names. */
inline bool numeGeneric(const std::string &nume, int sid = -1)
{
	std::string n = curata(nume);
	if (n.empty() || numeDinFrecventa(n))
		return true;
	for (size_t i = 0; i < n.size(); ++i)
		if (n[i] >= 'A' && n[i] <= 'Z')
			n[i] += 'a' - 'A';
	if (n == "unknown" || n == "unnamed" || n == "no name" || n == "(no name)")
		return true;
	static const char *prefixe[] = { "service ", "program ", "sid " };
	for (size_t p = 0; p < sizeof(prefixe) / sizeof(prefixe[0]); ++p)
	{
		std::string prefix(prefixe[p]);
		if (n.compare(0, prefix.size(), prefix) != 0)
			continue;
		size_t i = prefix.size();
		int baza = 10, valoare = 0;
		if (n.compare(i, 2, "0x") == 0)
		{
			baza = 16;
			i += 2;
		}
		size_t inceput = i;
		for (; i < n.size(); ++i)
		{
			int cifra = n[i] >= '0' && n[i] <= '9' ? n[i] - '0' :
				(n[i] >= 'a' && n[i] <= 'f' ? n[i] - 'a' + 10 : -1);
			if (cifra < 0 || cifra >= baza || valoare > 65535 / baza)
				return false;
			valoare = valoare * baza + cifra;
		}
		return i > inceput && valoare > 0 && valoare <= 65535 && (sid < 0 || valoare == sid);
	}
	return false;
}

inline bool vctCastiga(bool din_sdt, const std::string &nume_acum, int sid)
{
	return !din_sdt || numeGeneric(nume_acum, sid);
}

/* In channel list (insertInto): VCT name of a service already known replaces current name only when it is empty
   or made from frequency; a good name (for example from SDT of a previous search) remains. On a transponder
   without SDT at this search (American cable, ATSC-only transponders) list name can come only from VCT or
   frequency: there it replaces any name, so a rename made by station in VCT reaches the list. */
inline bool vctInlocuiesteInLista(const std::string &nume_lista, bool transponder_fara_sdt)
{
	return transponder_fara_sdt || numeGeneric(nume_lista);
}

/* sid service's VCT channel in this stream: program_number = sid and channel_TSID = stream's TSID (the one from VCT header or the
   one from PAT, < 0 = unknown). A channel from another stream (VCT can announce channels of other frequencies too) or an analog
   one is not taken. */
inline const Canal *canalPentru(const std::vector<Canal> &canale, int sid, int tsid_vct, int tsid_pat)
{
	if (sid <= 0 || sid >= PROGRAM_ANALOGIC)
		return 0;
	for (size_t i = 0; i < canale.size(); ++i)
	{
		const Canal &c = canale[i];
		if (c.program == sid && c.tip != 1 && !c.in_afara_benzii &&
			c.tsid == (tsid_pat >= 0 ? tsid_pat : tsid_vct))
			return &c;
	}
	return 0;
}

/* current transponder's VCT: sections arrived on PSIP PID, in order of arrival, with their time (ms from tuning) */
class Colector
{
	struct Tabel
	{
		int versiune, ultima, tsid, primite;
		std::vector<bool> are;
		std::vector<std::vector<Canal> > canale;
	};
	Tabel m_tabel[2];           /* 0 TVCT, 1 CVCT */
	bool m_armat;
	long m_armat_ms;
	int m_complet;              /* -1, or entire table (0 TVCT, 1 CVCT): first integer remains */
	std::vector<Canal> m_canale;

	static void golesteTabel(Tabel &t)
	{
		t.versiune = t.ultima = t.tsid = -1;
		t.primite = 0;
		t.are.clear();
		t.canale.clear();
	}
public:
	/* what a section did (bits): started waiting, finished VCT */
	enum { NIMIC = 0, ARMAT = 1, COMPLET = 2 };

	Colector()
	{
		goleste();
	}

	void goleste()
	{
		golesteTabel(m_tabel[0]);
		golesteTabel(m_tabel[1]);
		m_armat = false;
		m_armat_ms = -1;
		m_complet = -1;
		m_canale.clear();
	}

	/* a section from PSIP PID; only valid MGT/STT/VCT announce ATSC, not broken sections or other tables */
	int adauga(const uint8_t *d, size_t max, long acum_ms)
	{
		int r = NIMIC;
		if (m_complet >= 0 || !d)
			return r;
		Sectiune s;
		bool vct = citesteVct(d, max, s);
		if (!vct && !mgtBun(d, max) && !sttBun(d, max))
			return r;
		if (!m_armat)
		{
			m_armat = true;
			m_armat_ms = acum_ms;
			r |= ARMAT;
		}
		if (!vct)
			return r;
		int i = s.tabel == TID_CVCT ? 1 : 0;
		Tabel &t = m_tabel[i];
		if (t.versiune != s.versiune || t.ultima != s.ultima || t.tsid != s.tsid)
		{
			/* different version (or different table on same PID): collection starts from scratch */
			golesteTabel(t);
			t.versiune = s.versiune;
			t.ultima = s.ultima;
			t.tsid = s.tsid;
			t.are.assign(s.ultima + 1, false);
			t.canale.assign(s.ultima + 1, std::vector<Canal>());
		}
		if (!t.are[s.numar])
		{
			t.are[s.numar] = true;
			t.primite++;
		}
		t.canale[s.numar] = s.canale;
		if (t.primite == t.ultima + 1)
		{
			m_complet = i;
			m_canale.clear();
			for (size_t k = 0; k < t.canale.size(); ++k)
				for (size_t j = 0; j < t.canale[k].size() && m_canale.size() < (size_t)MAX_CANALE; ++j)
					m_canale.push_back(t.canale[k][j]);
			r |= COMPLET;
		}
		return r;
	}

	bool armat() const { return m_armat; }
	long armatMs() const { return m_armat_ms; }
	bool complet() const { return m_complet >= 0; }
	int tabel() const { return m_complet < 0 ? -1 : (m_complet ? TID_CVCT : TID_TVCT); }
	int tsid() const { return m_complet < 0 ? -1 : m_tabel[m_complet].tsid; }
	const std::vector<Canal> &canale() const { return m_canale; }

	/* term passed: waiting started, VCT still not whole, ragaz_ms passed since first good section */
	bool expirat(long acum_ms, long ragaz_ms) const
	{
		return m_armat && m_complet < 0 && acum_ms - m_armat_ms >= ragaz_ms;
	}
};

}

#endif
