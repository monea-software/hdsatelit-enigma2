/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * Window animations drawn by enigma2: see lib/gdi/hdsanimatie.h.
 */
#include <lib/gdi/hdsanimatie.h>
#include <string.h>

int hdsAnimatieCurba(long t_us, long durata_us)
{
	if (durata_us <= 0 || t_us >= durata_us)
		return 256;
	if (t_us <= 0)
		return 0;
	/* 1 - (1 - t)^3, in virgula fixa (t in 1/4096) */
	long t = (t_us << 12) / durata_us;
	long r = 4096 - t;
	long r3 = (((r * r) >> 12) * r) >> 12;
	long e = 4096 - r3;
	return (int)((e * 256 + 2048) >> 12);
}

uint32_t hdsAnimatieAmesteca(uint32_t a, uint32_t b, unsigned f)
{
	if (f >= 256)
		return b;
	if (!(a >> 24))
	{
		if (!(b >> 24))
			return f < 128 ? a : b;
		a = b & 0x00FFFFFF;	/* transparent before: color from after, only opacity increases */
	}
	else if (!(b >> 24))
		b = a & 0x00FFFFFF;	/* transparent after: color from before, only opacity decreases */
	unsigned g = 256 - f;
	uint32_t rb = (((a & 0x00FF00FF) * g + (b & 0x00FF00FF) * f) >> 8) & 0x00FF00FF;
	uint32_t ag = (((a >> 8) & 0x00FF00FF) * g + ((b >> 8) & 0x00FF00FF) * f) & 0xFF00FF00;
	return rb | ag;
}

#if defined(__ARM_NEON) || defined(__ARM_NEON__)
#include <arm_neon.h>
#define HDS_ANIMATIE_NEON 1
#endif

/*
 * Blended row of two vectors (fade-in, slide rows, and scaling rows). On ARM with NEON (all our ARM receivers) 16 pixels
 * at a time: on the test receiver the pixel-by-pixel calculation of a 1776x1000 menu took 45-180 ms per frame, while copying to
 * video memory took only ~5 ms. Same rule as hdsAnimatieAmesteca (transparent takes the color of the other), with weights
 * f8 = 0..255 and exact division by 255: ends come out exact (f = 0: "before" to the eye; f = 256: exactly "after").
 */
static void amestecaRand(uint32_t *d, const uint32_t *a, const uint32_t *b, int w, unsigned f)
{
	if (f >= 256)
	{
		memcpy(d, b, (size_t)w * 4);
		return;
	}
	int x = 0;
#ifdef HDS_ANIMATIE_NEON
	unsigned f8 = (f * 255 + 128) >> 8;
	uint8x8_t vf = vdup_n_u8((uint8_t)f8), vg = vdup_n_u8((uint8_t)(255 - f8));
	uint8x16_t zero = vdupq_n_u8(0);
	for (; x + 16 <= w; x += 16)
	{
		uint8x16x4_t pa = vld4q_u8((const uint8_t *)(a + x));	/* val[0..3] = B, G, R, A */
		uint8x16x4_t pb = vld4q_u8((const uint8_t *)(b + x));
		uint8x16_t ta = vceqq_u8(pa.val[3], zero), tb = vceqq_u8(pb.val[3], zero);
		uint8x16_t numai_b = vbicq_u8(tb, ta);
		uint8x16x4_t r;
		for (int c = 0; c < 4; ++c)
		{
			uint8x16_t ca = pa.val[c], cb = pb.val[c];
			if (c < 3)
			{
				ca = vbslq_u8(ta, pb.val[c], pa.val[c]);	/* transparent before: color from after */
				cb = vbslq_u8(numai_b, pa.val[c], pb.val[c]);	/* transparent after: color from before */
			}
			uint16x8_t lo = vmlal_u8(vmull_u8(vget_low_u8(ca), vg), vget_low_u8(cb), vf);
			uint16x8_t hi = vmlal_u8(vmull_u8(vget_high_u8(ca), vg), vget_high_u8(cb), vf);
			/* x / 255 exact for x <= 255 * 255: (x + 128 + ((x + 128) >> 8)) >> 8 */
			lo = vaddq_u16(lo, vdupq_n_u16(128));
			hi = vaddq_u16(hi, vdupq_n_u16(128));
			r.val[c] = vcombine_u8(vshrn_n_u16(vsraq_n_u16(lo, lo, 8), 8), vshrn_n_u16(vsraq_n_u16(hi, hi, 8), 8));
		}
		vst4q_u8((uint8_t *)(d + x), r);
	}
#endif
	for (; x < w; ++x)
	{
		uint32_t pa = a[x], pb = b[x];
		d[x] = (pa == pb) ? pa : hdsAnimatieAmesteca(pa, pb, f);
	}
}

void hdsAnimatieCadru(uint32_t *dst, int pas_dst, const uint32_t *inainte, const uint32_t *dupa, int pas_src, int w, int h,
	int fel, int inchidere, int p, int *tabel)
{
	if (w <= 0 || h <= 0)
		return;
	if (p < 0)
		p = 0;
	if (p > 256)
		p = 256;
	unsigned f = (unsigned)p;
	static const uint32_t gol[1] = { 0 };
	/* Exact endpoints also avoid transforming an invisible image. */
	if (p == 0 || p == 256)
	{
		const uint32_t *src = p ? dupa : inainte;
		for (int y = 0; y < h; ++y)
			memcpy(dst + (long)y * pas_dst, src + (long)y * pas_src, (size_t)w * 4);
		return;
	}

	if (fel >= gHdsAnimatie::dinDreapta && fel <= gHdsAnimatie::deSus)
	{
		/* Move the incoming/outgoing snapshot over the stationary other screen.
		 * Only contiguous spans are copied; no per-pixel branch or extra frame. */
		bool orizontal = fel <= gHdsAnimatie::dinStanga;
		int distanta = orizontal ? w : h;
		int dep = (int)(((long long)distanta * (inchidere ? p : 256 - p) + 128) >> 8);
		if (fel == gHdsAnimatie::dinStanga || fel == gHdsAnimatie::deSus)
			dep = -dep;
		const uint32_t *fix = inchidere ? dupa : inainte;
		const uint32_t *mis = inchidere ? inainte : dupa;
		for (int y = 0; y < h; ++y)
		{
			uint32_t *dr = dst + (long)y * pas_dst;
			const uint32_t *fr = fix + (long)y * pas_src;
			int sy = orizontal ? y : y - dep;
			if (sy < 0 || sy >= h)
			{
				memcpy(dr, fr, (size_t)w * 4);
				continue;
			}
			const uint32_t *mr = mis + (long)sy * pas_src;
			int x0 = orizontal && dep > 0 ? dep : 0;
			int x1 = orizontal && dep < 0 ? w + dep : w;
			if (x0)
				memcpy(dr, fr, (size_t)x0 * 4);
			memcpy(dr + x0, mr + x0 - (orizontal ? dep : 0), (size_t)(x1 - x0) * 4);
			if (x1 < w)
				memcpy(dr + x1, fr + x1, (size_t)(w - x1) * 4);
		}
		return;
	}

	if (fel == gHdsAnimatie::marireTreptata || fel == gHdsAnimatie::pop)
	{
		/* Fit the whole window inside a centered rectangle, never overshoot.
		 * Precompute columns once, then gather contiguous destination rows. */
		int baza = fel == gHdsAnimatie::pop ? 192 : 230;
		int s = baza + (((256 - baza) * (inchidere ? 256 - p : p)) >> 8);
		int mw = (int)(((long long)w * s + 128) >> 8);
		int mh = (int)(((long long)h * s + 128) >> 8);
		if (mw < 1) mw = 1;
		if (mh < 1) mh = 1;
		int x0 = (w - mw) / 2, y0 = (h - mh) / 2;
		int *col = tabel;
		for (int x = 0; x < mw; ++x)
			col[x] = (int)((long long)x * w / mw);
		uint32_t *rand_mis = (uint32_t *)(tabel + w + h);
		const uint32_t *fix = inchidere ? dupa : inainte;
		const uint32_t *mis = inchidere ? inainte : dupa;
		for (int y = 0; y < h; ++y)
		{
			uint32_t *dr = dst + (long)y * pas_dst;
			const uint32_t *fr = fix + (long)y * pas_src;
			if (y < y0 || y >= y0 + mh)
			{
				memcpy(dr, fr, (size_t)w * 4);
				continue;
			}
			const uint32_t *mr = mis + (long)((long long)(y - y0) * h / mh) * pas_src;
			for (int x = 0; x < mw; ++x)
				rand_mis[x0 + x] = mr[col[x]];
			if (fel == gHdsAnimatie::pop)
			{
				memcpy(dr, fr, (size_t)x0 * 4);
				memcpy(dr + x0, rand_mis + x0, (size_t)mw * 4);
				memcpy(dr + x0 + mw, fr + x0 + mw, (size_t)(w - x0 - mw) * 4);
			}
			else
			{
				/* Blend full rows: aligned video writes avoid the large penalty
				 * of interleaved NEON stores at a moving, unaligned rectangle. */
				memcpy(rand_mis, fr, (size_t)x0 * 4);
				memcpy(rand_mis + x0 + mw, fr + x0 + mw, (size_t)(w - x0 - mw) * 4);
				if (inchidere)
					amestecaRand(dr, rand_mis, fr, w, f);
				else
					amestecaRand(dr, fr, rand_mis, w, f);
			}
		}
		return;
	}

	if (fel == gHdsAnimatie::alunecare)
	{
		/* distance: 1/24 of the area height, between 12 and 48 pixels */
		int d = h / 24;
		if (d < 12)
			d = 12;
		if (d > 48)
			d = 48;
		/* opening: "after" comes from below (displacement decreases toward 0); closing: "before" goes down (increases from 0) */
		int dep = inchidere ? (d * p + 128) >> 8 : (d * (256 - p) + 128) >> 8;
		uint32_t *gol_rand = (uint32_t *)(tabel + w + h);
		memset(gol_rand, 0, (size_t)w * 4);
		for (int y = 0; y < h; ++y)
		{
			uint32_t *dr = dst + (long)y * pas_dst;
			const uint32_t *ra = inainte + (long)y * pas_src, *rb = dupa + (long)y * pas_src;
			int ys = y - dep;	/* row from which the moving image comes */
			if (inchidere)
				ra = (ys >= 0) ? inainte + (long)ys * pas_src : 0;
			else
				rb = (ys >= 0) ? dupa + (long)ys * pas_src : 0;
			amestecaRand(dr, ra ? ra : gol_rand, rb ? rb : gol_rand, w, f);
		}
		return;
	}

	if (fel == gHdsAnimatie::marire)
	{
		/* scale in 1/256: opening 236 -> 256 (92% -> 100%) on "after"; closing 256 -> 236 on "before" */
		int s = inchidere ? 256 - ((20 * p) >> 8) : 236 + ((20 * p) >> 8);
		int cx = w / 2, cy = h / 2;
		int *col = tabel, *rnd = tabel + w;
		uint32_t *rand_mis = (uint32_t *)(tabel + w + h);
		/* columns: increasing, so those in the area are a single interval [cx0, cx1); outside it the pixel is transparent */
		int cx0 = w, cx1 = 0;
		for (int x = 0; x < w; ++x)
		{
			int sx = cx + (((x - cx) * 256) / s);
			col[x] = (sx >= 0 && sx < w) ? sx : -1;
			if (col[x] >= 0)
			{
				if (x < cx0)
					cx0 = x;
				cx1 = x + 1;
			}
		}
		for (int y = 0; y < h; ++y)
		{
			int sy = cy + (((y - cy) * 256) / s);
			rnd[y] = (sy >= 0 && sy < h) ? sy : -1;
		}
		for (int y = 0; y < h; ++y)
		{
			uint32_t *dr = dst + (long)y * pas_dst;
			const uint32_t *fix = (inchidere ? dupa : inainte) + (long)y * pas_src;
			const uint32_t *mis = (rnd[y] >= 0) ? (inchidere ? inainte : dupa) + (long)rnd[y] * pas_src : gol;
			/* scaled/resized row added first (pixel by pixel), then blended as in fade-in */
			if (rnd[y] < 0 || cx0 >= cx1)
				memset(rand_mis, 0, (size_t)w * 4);
			else
			{
				if (cx0 > 0)
					memset(rand_mis, 0, (size_t)cx0 * 4);
				for (int x = cx0; x < cx1; ++x)
					rand_mis[x] = mis[col[x]];
				if (cx1 < w)
					memset(rand_mis + cx1, 0, (size_t)(w - cx1) * 4);
			}
			if (inchidere)
				amestecaRand(dr, rand_mis, fix, w, f);
			else
				amestecaRand(dr, fix, rand_mis, w, f);
		}
		return;
	}

	/* fade-in (and any unknown type) */
	for (int y = 0; y < h; ++y)
		amestecaRand(dst + (long)y * pas_dst, inainte + (long)y * pas_src, dupa + (long)y * pas_src, w, f);
}

static volatile int s_oprire_generatie = 0;

void hdsAnimatieOpreste()
{
	__atomic_add_fetch(&s_oprire_generatie, 1, __ATOMIC_SEQ_CST);
}

#ifndef HDS_ANIMATIE_NUMAI_CADRE
#include <lib/gdi/gpixmap.h>
#include <lib/base/eerror.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

// Only the render thread owns streaks. A UI retry invalidates in-flight samples.
static unsigned s_paza_generatie = 0;
static unsigned s_rezerva_generatie = ~0u;
static unsigned s_masurare_generatie = ~0u;
static unsigned char s_lente[11] = {};

void hdsAnimatieReincearca()
{
	__atomic_add_fetch(&s_paza_generatie, 1u, __ATOMIC_ACQ_REL);
}

int hdsAnimatieRezerva()
{
	return __atomic_load_n(&s_rezerva_generatie, __ATOMIC_ACQUIRE) ==
		__atomic_load_n(&s_paza_generatie, __ATOMIC_ACQUIRE);
}

static void verificaPerformanta(int fel, int cadre, int64_t total, int oprita, unsigned generatie)
{
	if (generatie != __atomic_load_n(&s_paza_generatie, __ATOMIC_ACQUIRE) || hdsAnimatieRezerva())
		return;
	if (s_masurare_generatie != generatie)
	{
		memset(s_lente, 0, sizeof(s_lente));
		s_masurare_generatie = generatie;
	}
	if (fel < 1 || fel > 10 || oprita == 1 || cadre <= 0 || total <= 0)
		return;
	if ((int64_t)cadre * 1000000 >= total * 20)
		s_lente[fel] = 0;
	else if (++s_lente[fel] >= 3)
	{
		__atomic_store_n(&s_rezerva_generatie, generatie, __ATOMIC_RELEASE);
		eDebug("[HdsAnimatie] efect %d: trei animatii consecutive sub 20 FPS; aparitie treptata pana la repornire sau realegere", fel);
	}
}

static int64_t acumUs()
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return (int64_t)t.tv_sec * 1000000 + t.tv_nsec / 1000;
}

/* HDS_ANIM_PROBA=<folder> in environment (for testing only): middle frame and final frame, as PAM, in folder */
static void scrieProba(const char *nume, const uint32_t *src, int pas, int w, int h)
{
	const char *dosar = getenv("HDS_ANIM_PROBA");
	if (!dosar || !*dosar)
		return;
	char cale[512];
	snprintf(cale, sizeof(cale), "%s/%s.pam", dosar, nume);
	FILE *f = fopen(cale, "wb");
	if (!f)
		return;
	fprintf(f, "P7\nWIDTH %d\nHEIGHT %d\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n", w, h);
	unsigned char *rand = new unsigned char[w * 4];
	for (int y = 0; y < h; ++y)
	{
		const uint32_t *r = src + (long)y * pas;
		for (int x = 0; x < w; ++x)
		{
			rand[x * 4] = (r[x] >> 16) & 0xFF;
			rand[x * 4 + 1] = (r[x] >> 8) & 0xFF;
			rand[x * 4 + 2] = r[x] & 0xFF;
			rand[x * 4 + 3] = r[x] >> 24;
		}
		fwrite(rand, 1, w * 4, f);
	}
	delete[] rand;
	fclose(f);
}

int hdsAnimatieRuleaza(gSurface *ecran, const gSurface *inainte, const gSurface *dupa, const gHdsAnimatie &a,
	void (*arata)(void *), void *ctx)
{
	if (!ecran || !inainte || !dupa || !ecran->data || !inainte->data || !dupa->data)
		return 0;
	if (ecran->bpp != 32 || inainte->bpp != 32 || dupa->bpp != 32)
		return 0;
	/* area clipped on all three surfaces */
	int x0 = a.x < 0 ? 0 : a.x, y0 = a.y < 0 ? 0 : a.y;
	int x1 = a.x + a.w, y1 = a.y + a.h;
	const gSurface *s[3] = { ecran, inainte, dupa };
	for (int i = 0; i < 3; ++i)
	{
		if (x1 > s[i]->x)
			x1 = s[i]->x;
		if (y1 > s[i]->y)
			y1 = s[i]->y;
	}
	int w = x1 - x0, h = y1 - y0;
	if (w <= 0 || h <= 0)
		return 0;
	if (inainte->stride != dupa->stride)
		return 0;

	int pas_e = ecran->stride / 4, pas_s = inainte->stride / 4;
	uint32_t *de = (uint32_t *)ecran->data + (long)y0 * pas_e + x0;
	const uint32_t *ia = (const uint32_t *)inainte->data + (long)y0 * pas_s + x0;
	const uint32_t *du = (const uint32_t *)dupa->data + (long)y0 * pas_s + x0;

	int generatie = __atomic_load_n(&s_oprire_generatie, __ATOMIC_SEQ_CST);
	long durata = (long)(a.durata_ms > 0 ? a.durata_ms : 200) * 1000L;
	int *tabel = new int[2 * w + h];
	/* the frame is written directly to the viewed page (video memory receives wide writes at no high cost: on the test receiver, 7 MB in ~5 ms);
	   what costs is reading the two images from RAM: measured on the test receiver, 1920x1080 = 31 ms per frame with NEON, 44 without, with
	   the CPU idle, so memory bandwidth decides; an extra buffer would add another write and read of the area size */
	int64_t start = acumUs(), primul = 0, calcul = 0;
	int cadre = 0, oprita = 0, mijloc = 0;
	// Queued effects use fade too; no config value or file is changed.
	const unsigned paza_generatie = __atomic_load_n(&s_paza_generatie, __ATOMIC_ACQUIRE);
	const bool rezerva = hdsAnimatieRezerva();
	const int fel = rezerva && a.fel > 0 ? (int)gHdsAnimatie::treptata : a.fel;
	for (;;)
	{
		int64_t t = acumUs() - start;
		if (t >= durata)
			break;
		if (__atomic_load_n(&s_oprire_generatie, __ATOMIC_SEQ_CST) != generatie)
		{
			oprita = 1;
			break;
		}
		int p = hdsAnimatieCurba(t, durata);
		int64_t c0 = acumUs();
		hdsAnimatieCadru(de, pas_e, ia, du, pas_s, w, h, fel, a.inchidere, p, tabel);
		calcul += acumUs() - c0;
		if (arata)
			arata(ctx);
		++cadre;
		if (!mijloc && p >= 128)
		{
			mijloc = 1;
			scrieProba("cadru-mijloc", de, pas_e, w, h);
		}
		/* at most ~60 frames per second: a small window does not keep the CPU busy with frames the screen does not show */
		long ramas = 16000 - (acumUs() - start - t);
		if (ramas > 1000 && cadre > 1)
			usleep(ramas);
		if (cadre == 1)
		{
			primul = acumUs() - start - t;
			if (primul * 10 > durata * 6)
			{
				oprita = 2;	/* receiver too slow for this area: direct final image */
				break;
			}
		}
	}
	delete[] tabel;
	for (int y = 0; y < h; ++y)
		memcpy(de + (long)y * pas_e, du + (long)y * pas_s, (size_t)w * 4);
	if (arata)
		arata(ctx);
	int64_t total = acumUs() - start;
	if (!rezerva && !getenv("HDS_ANIM_PROBA"))
		verificaPerformanta(fel, cadre, total, oprita, paza_generatie);
	scrieProba("cadru-final", de, pas_e, w, h);
	eDebug("[HdsAnimatie] fel %d %s zona %dx%d: %d cadre in %ld ms (primul cadru %ld ms, in medie %ld ms pe cadru)%s",
		a.fel, a.inchidere ? "inchidere" : "deschidere", w, h, cadre, (long)(total / 1000), (long)(primul / 1000),
		cadre ? (long)(calcul / cadre / 1000) : 0,
		oprita == 1 ? ", oprita (tasta sau alta animatie)" : oprita == 2 ? ", sarita (cadrul prea lent)" : "");
	return cadre;
}
#endif
