/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsdrm.h (RBX2212A): the screen of a Rockchip RK3318/RK3328 box (HK1 RBOX R1): no graphics driver of a receiver maker, only the DRM/KMS
 * of the mainline kernel. Two hardware layers: the picture of the channel on the primary plane, taken by its dma-buf straight from the video
 * decoder of the chip (no copy: the processor reads that memory very slowly), and above it, on the overlay plane, the memory of /dev/fb0 seen
 * as ARGB. So everything that draws in the frame buffer (the menu, the start bar, the HbbTV browser) and everything that reads it (the
 * screenshot) stays as it is, and the menu has its own transparency. The chip scales the picture and blends the menu.
 * The menu has two more pages (memory of our own): writing a whole screen takes 15 to 40 ms, more than a picture of the TV, so written straight
 * into the memory on the screen it was seen drawn and wiped from the top down. It is written in a hidden page and shown at once, at the
 * vertical blanking; /dev/fb0 is page 0 and is the one shown when nothing moves. What a program writes in /dev/fb0 reaches the screen only
 * some 50 ms later (the kernel keeps a copy and carries it over by itself), so page 0 is written by us in its memory on the screen too.
 * Kernel interface only (its own headers), no library. On any other board deschide() returns false and nothing changes.
 */
#ifndef __lib_gdi_hdsdrm_h
#define __lib_gdi_hdsdrm_h

#include <stdint.h>
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <string>

class eHdsDrm
{
public:
	/* what one picture in the memory of the chip looks like (NV12: two planes in the same dma-buf) */
	struct Cadru
	{
		int fd;               /* dma-buf */
		uint32_t w, h;        /* stored size */
		uint32_t pas[2], loc[2];
	};
	struct Dreptunghi { int x, y, w, h; };

	/* the screen that shows /dev/fb0, of this size and stride; false, with the reason in the log = the caller keeps its other way */
	bool deschide(int w, int h, int pas);
	bool activ() const { return m_meniu != 0; }
	int latime() const { return m_w; }
	int inaltime() const { return m_h; }

	/* frame buffers made of a dma-buf: [0] whole, [1] upper field, [2] lower field (0 where it could not be made) */
	bool faCadru(const Cadru &c, bool campuri, uint32_t fb[3]);
	void stergeCadru(uint32_t fb[3]);
	/* shows a picture with the proportions lat x ina (black bars for the rest); returns after the screen has taken it (one vertical blanking) */
	bool arata(uint32_t fb, const Dreptunghi &sursa, uint64_t lat, uint64_t ina);
	void faraImagine();

	/* the small picture of the channel list, the guide...: the picture is put into this rectangle of the screen, NULL = on all of it. It changes
	   together with the menu page drawn after the request (cereri() is read when the page is taken), so the picture and its frame move at
	   once; with no page in 150 ms, together with the next picture. */
	void fereastra(const Dreptunghi *r);
	unsigned cereri();

	/* memory for pictures decoded by the processor (NV12), written by it */
	struct Tampon { uint32_t maner = 0, fb = 0, pas = 0, w = 0, h = 0; uint64_t marime = 0; uint8_t *mem = nullptr; };
	bool faTampon(Tampon &t, uint32_t w, uint32_t h, bool nv12);
	void stergeTampon(Tampon &t);

	/* the pages of the menu: 0 = the memory on the screen of /dev/fb0, 1 and 2 = our own; false = there is only /dev/fb0. arataPagina shows a
	   page and returns after the screen has taken it. While a film with 50 or 60 pictures a second runs, the page goes to the screen together
	   with a picture of it. */
	static const int PAGINI = 3;
	bool pagini(uint8_t *mem[PAGINI], int pas[PAGINI]) const;
	bool arataPagina(int nr, unsigned cereri);
	void asteaptaStingerea();     /* until the next vertical blanking */
	int panaLaStingere();         /* microseconds until a little after the next one */

	/* 25/50 pictures a second want a 50 Hz screen, 30/60 a 60 Hz one; nothing happens when the screen does not have it */
	void potriveste(int fps_n, int fps_d);
	int hz() const { return m_hz; }

	static eHdsDrm &ecran();
private:
	int m_fd = -1;
	uint32_t m_crtc = 0, m_conector = 0, m_plan_video = 0, m_plan_meniu = 0;
	int m_w = 0, m_h = 0, m_hz = 0;
	uint32_t m_meniu = 0;   /* the memory of /dev/fb0 as an ARGB (premultiplied) frame buffer */
	Tampon m_negru, m_pag[PAGINI - 1];
	uint8_t *m_mem0 = nullptr;    /* the memory on the screen of /dev/fb0 */
	int m_pas0 = 0, m_nr_crtc = 0;
	std::mutex m_lacat;
	struct Proprietati { uint32_t fb = 0, crtc = 0, sursa[4] = { 0, 0, 0, 0 }, ecran[4] = { 0, 0, 0, 0 }; };
	Proprietati m_p_video, m_p_meniu;
	bool m_atomic = false;
	std::mutex m_lacat_pagina;
	std::condition_variable m_luata;
	int m_ceruta = -1;                    /* page of the menu that the next picture of the film takes along */
	unsigned m_ceruta_cereri = 0;
	Dreptunghi m_fereastra = { 0, 0, 0, 0 }, m_fereastra_noua = { 0, 0, 0, 0 };   /* w = 0: the whole screen */
	unsigned m_cereri = 0, m_cereri_puse = 0;
	std::chrono::steady_clock::time_point m_ora_cererii;
	std::mutex m_lacat_ecran;             /* one change of the screen at a time; taken before m_lacat_pagina */
	Dreptunghi m_sursa = { 0, 0, 0, 0 };  /* the picture on the screen */
	uint64_t m_lat = 0, m_ina = 0;
	bool puneFereastra(unsigned cereri);
	void aseaza(Dreptunghi &sursa, Dreptunghi &ecran, uint64_t lat, uint64_t ina) const;
	bool punePlan(uint32_t fb, const Dreptunghi &sursa, const Dreptunghi &ecran);
	std::chrono::steady_clock::time_point m_ultima_poza, m_penultima_poza;
	bool pregatesteAtomic();
	bool aplica(uint32_t fb_video, const Dreptunghi *sursa, const Dreptunghi *ecran, uint32_t fb_meniu, bool pornire = false);
	bool cauta(int w, int h, int pas);
	int proprietate(uint32_t obiect, uint32_t tip, const char *nume, uint64_t &valoare);
};

#endif
