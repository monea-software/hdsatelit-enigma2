/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsait.h: Application Information Table (AIT, table_id 0x74, ETSI TS 102 809 clause 5.3) parsed for HbbTV (ETSI
 * TS 102 796): applications with org id, app id, control code, name, transports (HTTP and object carousel),
 * base path, profile with version, visibility, and priority.
 *
 * Written from scratch without libdvbsi++ AIT classes (there visibility uses mask 0x02 instead of 0x03, and
 * malformed HTTP transport can cause out-of-bounds reads). Pure functions only, no enigma2 dependency: lib/dvb/pmt.cpp
 * uses them for the playing channel, and PC tests compile standalone (same rules as
 * Components/HdsAnalizaFlux.citeste_ait, which parses the same sections in Python).
 *
 * Bound checks: every length is validated against its loop boundary. A loop exceeding boundaries (common descriptors,
 * application loop, application descriptors, single descriptor) invalidates the whole section: no applications returned. An
 * invalid field within a descriptor invalidates only that descriptor (or, for names and URLs, the remainder of it).
 */

#ifndef __lib_dvb_hdsait_h
#define __lib_dvb_hdsait_h

#include <stdint.h>
#include <stddef.h>
#include <string>
#include <utility>
#include <vector>

#ifndef SWIG
namespace hdsait
{
	enum
	{
		TID = 0x74,
		TIP_HBBTV = 0x0010,
		/* application_control_code (TS 102 809, table 4; HbbTV: TS 102 796 ch. 7.2.3.1) */
		COD_AUTOSTART = 0x01,
		COD_PRESENT = 0x02,
		COD_DESTROY = 0x03,
		COD_KILL = 0x04,
		COD_DISABLED = 0x07,
		/* protocol_id from transport_protocol_descriptor (TS 102 809 Table 18) */
		PROTOCOL_CARUSEL = 0x0001,
		PROTOCOL_IP = 0x0002,
		PROTOCOL_HTTP = 0x0003,
		/* parsed section boundaries (AIT section max size is 1024 bytes) */
		MAX_SECTIUNE = 4096,
		MAX_APLICATII = 64,
		MAX_TRANSPORTURI = 8,
		MAX_ADRESE = 4,
		MAX_EXTENSII = 8,
		MAX_PROFILE = 8,
		MAX_ETICHETE = 16,
		MAX_LIMITE = 8,
		MAX_VARSTE = 8,
	};

	enum
	{
		BUN = 0,
		E_SCURTA = -1,      /* fewer than 16 bytes or header length exceeds data */
		E_ANTET = -2,       /* mismatched table_id, section_syntax_indicator missing, or current_next_indicator = 0 */
		E_CRC = -3,
		E_STRUCTURA = -4,   /* loop or descriptor exceeds boundary */
	};

	struct Profil
	{
		unsigned profil, major, minor, micro;
	};

	struct Transport
	{
		unsigned protocol;                  /* PROTOCOL_CARUSEL, PROTOCOL_HTTP, or other preserved without selector */
		unsigned eticheta;                  /* transport_protocol_label */
		int la_distanta;                    /* carousel: 1 = on another service (onid, tsid, sid below) */
		unsigned onid, tsid, sid;
		int tag;                            /* carousel: component_tag; -1 for others */
		std::vector<std::string> adrese;    /* HTTP: URL_base, in descriptor order */
		std::vector<std::string> extensii;  /* HTTP: URL_extension of the first address */
	};

	struct Aplicatie
	{
		uint32_t org;
		unsigned id;
		unsigned cod;                       /* application_control_code */
		int prioritate;                     /* from application_descriptor; -1 if missing */
		int vizibilitate;                   /* 0..3; -1 without application_descriptor */
		int legat;                          /* service_bound_flag; -1 without application_descriptor */
		std::vector<Profil> profile;
		std::vector<unsigned> etichete;     /* transport_protocol_label, in order of preference */
		std::string nume, limba;            /* first name: DVB bytes (with encoding prefix), ISO 639 language code */
		std::vector<Transport> transporturi;/* by tags; if untagged, application transports or fallback to common transports */
		std::string cale;                   /* simple_application_location_descriptor (0x15) */
		int utilizare;                      /* application_usage_descriptor (0x16); -1 if missing */
		std::vector<std::string> limite;    /* simple_application_boundary_descriptor (0x17) */
		std::vector<std::pair<std::string, unsigned> > varste;  /* parental_rating_descriptor (0x55): tara, nota */
	};

	struct Sectiune
	{
		unsigned tip;                       /* application_type */
		int test;                           /* test_application_flag */
		unsigned versiune, numar, ultima;
		std::vector<Aplicatie> aplicatii;
	};

	/* CRC-32/MPEG-2 (polynomial 0x04C11DB7, init 0xFFFFFFFF); yields 0 over full section including CRC */
	uint32_t crc32(const uint8_t *date, size_t n);
	/* 3 + section_length, or 0 when n < 3 */
	size_t lungime(const uint8_t *date, size_t n);
	/* AIT section (at least `lungime` bytes in buffer) -> VALID and s populated, or error (s empty) */
	int citeste(const uint8_t *date, size_t n, Sectiune &s);
}

/* Section for eTable (lib/dvb/esection.h): constructor receives eDVBSectionReader buffer (MAX_SECTIUNE bytes)
   and parses section immediately. */
class eHdsAitSection
{
	hdsait::Sectiune m_sectiune;
	int m_eroare;
public:
	eHdsAitSection(const uint8_t *date);
	int eroare() const { return m_eroare; }
	const hdsait::Sectiune &sectiune() const { return m_sectiune; }
};
#endif

#endif
