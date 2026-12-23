/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * Anti-aliased drawing on 32-bit surfaces. See desennetezit.h for conventions.
 *
 * How coverage is calculated: for each pixel, take the signed distance d from its center to the shape
 * edge (negative inside). Coverage is 0.5 - d, clamped to 0..1: a pixel with its center exactly on the
 * edge is half-covered, one half a pixel inside is full. On straight edges this is the exact covered
 * area of the pixel; on curves with a radius of a few pixels it is a very good approximation.
 *
 * What is traversed: only pixels that can be reached. For circle, ring and arc, on each row the band ends
 * are calculated directly (from r +- thickness/2 +- 1), not the whole square; for line, the band on each row is
 * taken from the distance to the support line. The polygon traverses its rectangle and is designed for small
 * shapes (antenna, arrows), as each pixel is measured against all sides.
 *
 * The arc sector is tested with cross products against the start and end directions, without atan2 per pixel.
 * Everything in float (on ARM without the NEON used here, float and double cost about the same; float is
 * enough for screen coordinates, and inputs over +-1e6 are rejected).
 */

#include <lib/gdi/desennetezit.h>

#include <math.h>
#include <stdint.h>

namespace
{

const float LIMITA_COORDONATE = 1000000.0f;
const unsigned int MAX_VARFURI = 4096;

inline bool finit(float v)
{
	return isfinite(v) && fabsf(v) <= LIMITA_COORDONATE;
}

inline float taie(float v, float jos, float sus)
{
	return v < jos ? jos : (v > sus ? sus : v);
}

/* Alpha "over" blend with straight alpha. `sa` = source opacity 0..255 (coverage x color opacity).
   Pixel in surface: 0xAARRGGBB with AA = opacity. */
inline void amesteca(uint32_t *p, int sr, int sg, int sb, int sa)
{
	if (sa <= 0)
		return;
	if (sa >= 255)
	{
		*p = 0xFF000000u | ((uint32_t)sr << 16) | ((uint32_t)sg << 8) | (uint32_t)sb;
		return;
	}
	uint32_t d = *p;
	int da = (int)(d >> 24), dr = (int)((d >> 16) & 0xFF), dg = (int)((d >> 8) & 0xFF), db = (int)(d & 0xFF);
	int rest = 255 - sa;
	if (da == 255)
	{
		/* usual case: canvas background is opaque */
		int r = (sr * sa + dr * rest + 127) / 255;
		int g = (sg * sa + dg * rest + 127) / 255;
		int b = (sb * sa + db * rest + 127) / 255;
		*p = 0xFF000000u | ((uint32_t)r << 16) | ((uint32_t)g << 8) | (uint32_t)b;
		return;
	}
	int dw = (da * rest + 127) / 255;	/* how much of the background opacity remains */
	int oa = sa + dw;
	if (oa <= 0)
	{
		*p = 0;
		return;
	}
	int r = (sr * sa + dr * dw + oa / 2) / oa;
	int g = (sg * sa + dg * dw + oa / 2) / oa;
	int b = (sb * sa + db * dw + oa / 2) / oa;
	if (r > 255) r = 255;
	if (g > 255) g = 255;
	if (b > 255) b = 255;
	*p = ((uint32_t)oa << 24) | ((uint32_t)r << 16) | ((uint32_t)g << 8) | (uint32_t)b;
}

/* color and its opacity, ready for blending */
struct Pensula
{
	int r, g, b, opac;
	uint32_t *pixeli;
	int pas;	/* bytes per row */

	inline void pune(int x, int y, float acoperire)
	{
		if (acoperire <= 0.0f)
			return;
		int a;
		if (acoperire >= 1.0f)
			a = opac;
		else
			a = (int)(acoperire * (float)opac + 0.5f);
		amesteca((uint32_t *)((uint8_t *)pixeli + (size_t)y * pas) + x, r, g, b, a);
	}
};

inline float acoperire(float d)
{
	return taie(0.5f - d, 0.0f, 1.0f);
}

/* distance from (px,py) to segment (ax,ay)-(bx,by) */
inline float distantaSegment(float px, float py, float ax, float ay, float bx, float by)
{
	float vx = bx - ax, vy = by - ay;
	float wx = px - ax, wy = py - ay;
	float l2 = vx * vx + vy * vy;
	float t = 0.0f;
	if (l2 > 0.0f)
		t = taie((wx * vx + wy * vy) / l2, 0.0f, 1.0f);
	float dx = wx - t * vx, dy = wy - t * vy;
	return sqrtf(dx * dx + dy * dy);
}

/* Working rectangle: shape boundaries (in float, already with +-1 for anti-aliasing) clipped to rectangle
   `r`, only then converted to integers. Returns false if nothing remains. */
inline bool fereastra(float fx0, float fy0, float fx1, float fy1, const eRect &r, int &x0, int &y0, int &x1, int &y1)
{
	fx0 = taie(floorf(fx0), (float)r.left(), (float)r.right());
	fx1 = taie(ceilf(fx1), (float)r.left(), (float)r.right());
	fy0 = taie(floorf(fy0), (float)r.top(), (float)r.bottom());
	fy1 = taie(ceilf(fy1), (float)r.top(), (float)r.bottom());
	x0 = (int)fx0; x1 = (int)fx1; y0 = (int)fy0; y1 = (int)fy1;
	return x0 < x1 && y0 < y1;
}

/* integer ends of an interval [a, b] on the row, clipped to [lo, hi) */
inline bool interval(float a, float b, int lo, int hi, int &i0, int &i1)
{
	a = taie(floorf(a), (float)lo, (float)hi);
	b = taie(ceilf(b), (float)lo, (float)hi);
	i0 = (int)a; i1 = (int)b;
	return i0 < i1;
}

/* ------------------------------------------------------------------ validated shapes, in surface coordinates */

struct Forma
{
	int tip;
	float x0, y0, x1, y1, raza, jum;	/* jum = grosime / 2 */
	bool inel_intreg;
	bool capete_rotunde;
	float u0x, u0y, u1x, u1y;		/* start and end directions of the arc */
	float unghi_arc;			/* 0 < unghi_arc < 360 */
	std::vector<float> puncte;
	float mx0, my0, mx1, my1;		/* boundaries, with +1 for anti-aliasing */
};

bool pregateste(const gDesenNetezit &d, float ox, float oy, Forma &f)
{
	f.tip = d.forma;
	switch (d.forma)
	{
	case gDesenNetezit::linie:
	{
		if (!finit(d.x0) || !finit(d.y0) || !finit(d.x1) || !finit(d.y1) || !finit(d.grosime) || !(d.grosime > 0.0f))
			return false;
		f.x0 = d.x0 + ox; f.y0 = d.y0 + oy; f.x1 = d.x1 + ox; f.y1 = d.y1 + oy;
		f.jum = d.grosime * 0.5f;
		float m = f.jum + 1.0f;
		f.mx0 = fminf(f.x0, f.x1) - m; f.mx1 = fmaxf(f.x0, f.x1) + m;
		f.my0 = fminf(f.y0, f.y1) - m; f.my1 = fmaxf(f.y0, f.y1) + m;
		return true;
	}
	case gDesenNetezit::disc:
	{
		if (!finit(d.x0) || !finit(d.y0) || !finit(d.raza) || !(d.raza > 0.0f))
			return false;
		f.x0 = d.x0 + ox; f.y0 = d.y0 + oy; f.raza = d.raza;
		float m = f.raza + 1.0f;
		f.mx0 = f.x0 - m; f.mx1 = f.x0 + m; f.my0 = f.y0 - m; f.my1 = f.y0 + m;
		return true;
	}
	case gDesenNetezit::dreptunghi:
	{
		if (!finit(d.x0) || !finit(d.y0) || !finit(d.x1) || !finit(d.y1) || !finit(d.raza)
			|| !finit(d.gradient_lungime) || !finit(d.gradient_decalaj) || d.gradient_lungime < 0.0f
			|| d.x1 <= d.x0 || d.y1 <= d.y0 || d.raza < 0.0f)
			return false;
		f.x0 = d.x0 + ox; f.y0 = d.y0 + oy; f.x1 = d.x1 + ox; f.y1 = d.y1 + oy;
		f.raza = fminf(d.raza, fminf(f.x1 - f.x0, f.y1 - f.y0) * 0.5f);
		f.mx0 = f.x0; f.my0 = f.y0; f.mx1 = f.x1; f.my1 = f.y1;
		return true;
	}
	case gDesenNetezit::arc:
	{
		if (!finit(d.x0) || !finit(d.y0) || !finit(d.raza) || !(d.raza > 0.0f) || !finit(d.grosime) || !(d.grosime > 0.0f)
			|| !isfinite(d.start) || !isfinite(d.unghi_arc))
			return false;
		f.x0 = d.x0 + ox; f.y0 = d.y0 + oy; f.raza = d.raza; f.jum = d.grosime * 0.5f;
		f.capete_rotunde = d.capete_rotunde != 0;
		float start = d.start, arc = d.unghi_arc;
		if (arc == 0.0f)
			return false;
		f.inel_intreg = fabsf(arc) >= 360.0f;
		if (!f.inel_intreg)
		{
			if (arc < 0.0f)
			{
				/* same arc, traversed in reverse: start from the other end */
				start += arc;
				arc = -arc;
			}
			start = fmodf(start, 360.0f);
			if (start < 0.0f)
				start += 360.0f;
			f.unghi_arc = arc;
			const float grad = (float)M_PI / 180.0f;
			f.u0x = cosf(start * grad); f.u0y = sinf(start * grad);
			f.u1x = cosf((start + arc) * grad); f.u1y = sinf((start + arc) * grad);
		}
		float m = f.raza + f.jum + 1.0f;
		f.mx0 = f.x0 - m; f.mx1 = f.x0 + m; f.my0 = f.y0 - m; f.my1 = f.y0 + m;
		return true;
	}
	case gDesenNetezit::poligon:
	{
		size_t n = d.puncte.size() / 2;
		if (n < 3 || n > MAX_VARFURI)
			return false;
		f.puncte.resize(n * 2);
		for (size_t i = 0; i < n; ++i)
		{
			float x = d.puncte[2 * i], y = d.puncte[2 * i + 1];
			if (!finit(x) || !finit(y))
				return false;
			f.puncte[2 * i] = x + ox;
			f.puncte[2 * i + 1] = y + oy;
			if (i == 0)
			{
				f.mx0 = f.mx1 = x + ox;
				f.my0 = f.my1 = y + oy;
			}
			else
			{
				f.mx0 = fminf(f.mx0, x + ox); f.mx1 = fmaxf(f.mx1, x + ox);
				f.my0 = fminf(f.my0, y + oy); f.my1 = fmaxf(f.my1, y + oy);
			}
		}
		f.mx0 -= 1.0f; f.my0 -= 1.0f; f.mx1 += 1.0f; f.my1 += 1.0f;
		return true;
	}
	default:
		return false;
	}
}

/* ------------------------------------------------------------------ rasterization, on a crop rectangle */

void linie(const Forma &f, const eRect &r, Pensula &p)
{
	int x0, y0, x1, y1;
	if (!fereastra(f.mx0, f.my0, f.mx1, f.my1, r, x0, y0, x1, y1))
		return;
	/* support line: nx*x + ny*y + c = 0, with unit (nx, ny); on the row, reached pixels are in the
	   band |nx*x + ny*y + c| <= jum + 1 (round ends also stay in this band) */
	float vx = f.x1 - f.x0, vy = f.y1 - f.y0;
	float l2 = vx * vx + vy * vy;
	float l = sqrtf(l2);
	float nx = 0.0f, ny = 0.0f, c = 0.0f;
	if (l > 0.0f)
	{
		nx = -vy / l; ny = vx / l;
		c = -(nx * f.x0 + ny * f.y0);
	}
	bool banda = l > 0.0f && fabsf(nx) > 1e-4f;
	/* core: pixels at most jum-0.5 from the support line and with projection inside the segment have
	   coverage 1, without square root (progress bar, for example, is almost all core) */
	float k = f.jum - 0.5f;
	bool are_miez = l > 0.0f && k > 0.0f;
	float m = f.jum + 1.0f;
	for (int y = y0; y < y1; ++y)
	{
		float py = (float)y + 0.5f;
		int a = x0, b = x1;
		if (banda)
		{
			float s0 = (-m - ny * py - c) / nx, s1 = (m - ny * py - c) / nx;
			if (s0 > s1) { float t = s0; s0 = s1; s1 = t; }
			if (!interval(s0 - 0.5f, s1 + 0.5f, x0, x1, a, b))
				continue;
		}
		int ma = b, mb = b;
		if (are_miez)
		{
			/* condition on distance to line: an interval of x (or the whole row, if the line is horizontal) */
			float lo = -1e30f, hi = 1e30f;
			if (banda)
			{
				float s0 = (-k - ny * py - c) / nx, s1 = (k - ny * py - c) / nx;
				lo = fminf(s0, s1); hi = fmaxf(s0, s1);
			}
			else if (fabsf(ny * py + c) > k)
				lo = 1e30f;
			/* projection on segment between 0 and 1: t = ((px-x0)*vx + (py-y0)*vy) / l2 */
			float w = (py - f.y0) * vy;
			if (fabsf(vx) > 1e-6f)
			{
				float t0 = f.x0 - w / vx, t1 = f.x0 + (l2 - w) / vx;
				lo = fmaxf(lo, fminf(t0, t1)); hi = fminf(hi, fmaxf(t0, t1));
			}
			else if (w < 0.0f || w > l2)
				lo = 1e30f;
			if (lo <= hi)
			{
				/* pixels with center x+0.5 in [lo, hi] */
				float s0 = ceilf(lo - 0.5f), s1 = floorf(hi - 0.5f);
				if (s0 <= s1)
				{
					ma = (int)taie(s0, (float)a, (float)b);
					mb = (int)taie(s1 + 1.0f, (float)a, (float)b);
				}
			}
		}
		for (int x = a; x < b; ++x)
		{
			if (x == ma && ma < mb)
			{
				for (; x < mb; ++x)
					p.pune(x, y, 1.0f);
				if (x >= b)
					break;
			}
			float d = distantaSegment((float)x + 0.5f, py, f.x0, f.y0, f.x1, f.y1) - f.jum;
			p.pune(x, y, acoperire(d));
		}
	}
}

void disc(const Forma &f, const eRect &r, Pensula &p)
{
	int x0, y0, x1, y1;
	if (!fereastra(f.mx0, f.my0, f.mx1, f.my1, r, x0, y0, x1, y1))
		return;
	float afara = f.raza + 1.0f, miez = f.raza - 1.0f;
	for (int y = y0; y < y1; ++y)
	{
		float dy = (float)y + 0.5f - f.y0;
		if (fabsf(dy) >= afara)
			continue;
		float xs = sqrtf(afara * afara - dy * dy);
		int a, b;
		if (!interval(f.x0 - xs - 0.5f, f.x0 + xs + 0.5f, x0, x1, a, b))
			continue;
		/* core, where coverage is definitely 1: no square root per pixel */
		int ma = b, mb = b;
		if (miez > 0.0f && fabsf(dy) < miez)
		{
			float xi = sqrtf(miez * miez - dy * dy);
			/* pixels with center at most radius-1 from center are full: nothing is calculated there anymore */
			float s0 = ceilf(f.x0 - xi - 0.5f), s1 = floorf(f.x0 + xi - 0.5f);
			if (s0 <= s1)
			{
				ma = (int)taie(s0, (float)a, (float)b);
				mb = (int)taie(s1 + 1.0f, (float)a, (float)b);
			}
		}
		for (int x = a; x < b; ++x)
		{
			if (x == ma && ma < mb)
			{
				for (; x < mb; ++x)
					p.pune(x, y, 1.0f);
				if (x >= b)
					break;
			}
			float dx = (float)x + 0.5f - f.x0;
			float d = sqrtf(dx * dx + dy * dy) - f.raza;
			p.pune(x, y, acoperire(d));
		}
	}
}

/* v in the sector starting from u0 and going unghi_arc degrees in the positive direction */
inline bool inSector(const Forma &f, float vx, float vy)
{
	float c0 = f.u0x * vy - f.u0y * vx;	/* > 0: v is after u0 */
	float c1 = vx * f.u1y - vy * f.u1x;	/* > 0: v is before u1 */
	if (f.unghi_arc <= 180.0f)
		return c0 >= 0.0f && c1 >= 0.0f;
	/* over 180: it is in the sector if it is NOT strictly in the remaining sector (from u1 to u0, under 180) */
	float r0 = f.u1x * vy - f.u1y * vx;
	float r1 = vx * f.u0y - vy * f.u0x;
	return !(r0 > 0.0f && r1 > 0.0f);
}

inline float distantaArc(const Forma &f, float vx, float vy)
{
	float lung = sqrtf(vx * vx + vy * vy);
	float inel = fabsf(lung - f.raza) - f.jum;
	if (f.inel_intreg)
		return inel;
	if (inSector(f, vx, vy))
	{
		if (f.capete_rotunde)
			return inel;
		/* straight ends: also distance to the two end radii, from the inside. A radius counts only for
		   points in front of it (dot product > 0) and on the sector side (cross product >= 0): for
		   arcs over 180 degrees, a point in the sector can be in front of the radius but on the other
		   side of it, far from the end (the 300-degree arc test caught this: a fifth was missing). */
		float e = 1e30f;
		float c0 = f.u0x * vy - f.u0y * vx, c1 = vx * f.u1y - vy * f.u1x;
		if (c0 >= 0.0f && vx * f.u0x + vy * f.u0y > 0.0f)
			e = fminf(e, c0);
		if (c1 >= 0.0f && vx * f.u1x + vy * f.u1y > 0.0f)
			e = fminf(e, c1);
		return fmaxf(inel, -e);
	}
	if (f.capete_rotunde)
	{
		float ax = f.raza * f.u0x - vx, ay = f.raza * f.u0y - vy;
		float bx = f.raza * f.u1x - vx, by = f.raza * f.u1y - vy;
		return sqrtf(fminf(ax * ax + ay * ay, bx * bx + by * by)) - f.jum;
	}
	/* straight ends: distance to the end segments (along the radius, from r-jum to r+jum) */
	float ri = f.raza - f.jum, re = f.raza + f.jum;
	float d0 = distantaSegment(vx, vy, ri * f.u0x, ri * f.u0y, re * f.u0x, re * f.u0y);
	float d1 = distantaSegment(vx, vy, ri * f.u1x, ri * f.u1y, re * f.u1x, re * f.u1y);
	return fminf(d0, d1);
}

void arc(const Forma &f, const eRect &r, Pensula &p)
{
	int x0, y0, x1, y1;
	if (!fereastra(f.mx0, f.my0, f.mx1, f.my1, r, x0, y0, x1, y1))
		return;
	float afara = f.raza + f.jum + 1.0f, gol = f.raza - f.jum - 1.0f;
	for (int y = y0; y < y1; ++y)
	{
		float dy = (float)y + 0.5f - f.y0;
		if (fabsf(dy) >= afara)
			continue;
		float xs = sqrtf(afara * afara - dy * dy);
		/* on row: one or two bands, [c-xs, c-xi] and [c+xi, c+xs], where xi is the middle gap */
		float xi = -1.0f;
		if (gol > 0.0f && fabsf(dy) < gol)
			xi = sqrtf(gol * gol - dy * dy);
		float benzi[2][2];
		int nb = 0;
		if (xi > 0.0f)
		{
			benzi[0][0] = f.x0 - xs - 0.5f; benzi[0][1] = f.x0 - xi + 0.5f;
			benzi[1][0] = f.x0 + xi - 0.5f; benzi[1][1] = f.x0 + xs + 0.5f;
			nb = 2;
		}
		else
		{
			benzi[0][0] = f.x0 - xs - 0.5f; benzi[0][1] = f.x0 + xs + 0.5f;
			nb = 1;
		}
		int ultim = x0;
		for (int k = 0; k < nb; ++k)
		{
			int a, b;
			if (!interval(benzi[k][0], benzi[k][1], x0, x1, a, b))
				continue;
			if (a < ultim)
				a = ultim;	/* bands do not overlap, but no pixel is blended twice */
			for (int x = a; x < b; ++x)
				p.pune(x, y, acoperire(distantaArc(f, (float)x + 0.5f - f.x0, dy)));
			if (b > ultim)
				ultim = b;
		}
	}
}

void poligon(const Forma &f, const eRect &r, Pensula &p)
{
	int x0, y0, x1, y1;
	if (!fereastra(f.mx0, f.my0, f.mx1, f.my1, r, x0, y0, x1, y1))
		return;
	const size_t n = f.puncte.size() / 2;
	const float *v = &f.puncte[0];
	for (int y = y0; y < y1; ++y)
	{
		float py = (float)y + 0.5f;
		for (int x = x0; x < x1; ++x)
		{
			float px = (float)x + 0.5f;
			float d2 = 1e30f;
			bool inauntru = false;
			for (size_t i = 0, j = n - 1; i < n; j = i++)
			{
				float ax = v[2 * j], ay = v[2 * j + 1], bx = v[2 * i], by = v[2 * i + 1];
				/* even-odd rule: horizontal ray to the right */
				if ((ay > py) != (by > py) && px < ax + (py - ay) * (bx - ax) / (by - ay))
					inauntru = !inauntru;
				float ex = bx - ax, ey = by - ay, wx = px - ax, wy = py - ay;
				float l2 = ex * ex + ey * ey;
				float t = l2 > 0.0f ? taie((wx * ex + wy * ey) / l2, 0.0f, 1.0f) : 0.0f;
				float dx = wx - t * ex, dy = wy - t * ey;
				float q = dx * dx + dy * dy;
				if (q < d2)
					d2 = q;
			}
			if (!inauntru && d2 >= 2.25f)
				continue;	/* further than 1.5 pixels from edge, on the outside: nothing */
			float d = sqrtf(d2);
			p.pune(x, y, acoperire(inauntru ? -d : d));
		}
	}
}

/* gradient color at `poz` points from the beginning of the shape, over a length `lung` */
struct CuloareDegrade
{
	int r, g, b, opac;
};

inline CuloareDegrade culoareDegrade(const gDesenNetezit &d, int n, float lung, float poz)
{
	float t = lung > 1.0f ? taie(poz / (lung - 1.0f), 0.0f, 1.0f) : 0.0f;
	t *= n - 1;
	int i = (int)t;
	if (i >= n - 1) i = n - 2;
	t -= i;
	const gRGB &c0 = d.gradient[i], &c1 = d.gradient[i + 1];
	CuloareDegrade c;
	c.r = (int)(c0.r + (c1.r - c0.r) * t + 0.5f);
	c.g = (int)(c0.g + (c1.g - c0.g) * t + 0.5f);
	c.b = (int)(c0.b + (c1.b - c0.b) * t + 0.5f);
	c.opac = 255 - (int)(c0.a + (c1.a - c0.a) * t + 0.5f);
	return c;
}

/* Gradient remains tied to the shape, not the clipping rectangle. Its color depends only on the row (vertical) or
   only on the column (horizontal), so it is calculated once per row or once per column, not per pixel (a 1920x1080
   gradient background). Chosen corners (d.colturi): an unchosen corner has radius 0 in its quadrant. */
void dreptunghi(const Forma &f, const eRect &r, Pensula &p, const gDesenNetezit &d)
{
	int x0, y0, x1, y1;
	if (!fereastra(f.mx0, f.my0, f.mx1, f.my1, r, x0, y0, x1, y1))
		return;
	float hx = (f.x1 - f.x0) * 0.5f, hy = (f.y1 - f.y0) * 0.5f;
	float cx = f.x0 + hx, cy = f.y0 + hy;
	int n = d.gradient.size();
	bool gradient = n == 2 || n == 3;
	bool toate = (d.colturi & 15) == 15;
	std::vector<CuloareDegrade> coloane;
	if (gradient && !d.gradient_vertical)
	{
		coloane.resize(x1 - x0);
		for (int x = x0; x < x1; ++x)
			coloane[x - x0] = culoareDegrade(d, n, d.gradient_lungime > 0 ? d.gradient_lungime : f.x1 - f.x0,
				x - f.x0 + (d.gradient_lungime > 0 ? d.gradient_decalaj : 0));
	}
	for (int y = y0; y < y1; ++y)
	{
		if (gradient && d.gradient_vertical)
		{
			CuloareDegrade c = culoareDegrade(d, n, d.gradient_lungime > 0 ? d.gradient_lungime : f.y1 - f.y0,
				y - f.y0 + (d.gradient_lungime > 0 ? d.gradient_decalaj : 0));
			p.r = c.r; p.g = c.g; p.b = c.b; p.opac = c.opac;
		}
		/* Full pixels of the row, [i0, i1): center at least half a point inside and outside the rounded corner band,
		   so coverage is 1 and they are set directly (like p.pune(x, y, 1)), without distance calculation. Full
		   radius is a safe margin even when some corners are straight. */
		int i0 = x1, i1 = x1;
		float py = fabsf(y + 0.5f - cy);
		if (py <= hy - 0.5f)
		{
			float w = py <= hy - f.raza ? hx - 0.5f : fminf(hx - f.raza, hx - 0.5f);
			if (w >= 0.0f)
			{
				float a0 = ceilf(cx - w - 0.5f), a1 = floorf(cx + w - 0.5f) + 1.0f;
				i0 = a0 < (float)x0 ? x0 : (a0 > (float)x1 ? x1 : (int)a0);
				i1 = a1 < (float)i0 ? i0 : (a1 > (float)x1 ? x1 : (int)a1);
			}
		}
		if (i0 < i1)
		{
			uint32_t *rand = (uint32_t *)((uint8_t *)p.pixeli + (size_t)y * p.pas);
			if (gradient && !d.gradient_vertical)
				for (int x = i0; x < i1; ++x)
				{
					const CuloareDegrade &c = coloane[x - x0];
					amesteca(rand + x, c.r, c.g, c.b, c.opac);
				}
			else
				for (int x = i0; x < i1; ++x)
					amesteca(rand + x, p.r, p.g, p.b, p.opac);
		}
		for (int x = x0; x < x1; ++x)
		{
			if (x == i0 && i0 < i1)
			{
				x = i1 - 1;
				continue;
			}
			float raza = f.raza;
			if (!toate)
			{
				int colt = y + 0.5f < cy ? (x + 0.5f < cx ? 1 : 2) : (x + 0.5f < cx ? 4 : 8);
				if (!(d.colturi & colt))
					raza = 0.0f;
			}
			float qx = fabsf(x + 0.5f - cx) - hx + raza;
			float qy = fabsf(y + 0.5f - cy) - hy + raza;
			float ax = fmaxf(qx, 0.0f), ay = fmaxf(qy, 0.0f);
			float dist = fminf(fmaxf(qx, qy), 0.0f) - raza;
			if (ax > 0.0f || ay > 0.0f)
				dist += sqrtf(ax * ax + ay * ay);
			float a = acoperire(dist);
			if (a <= 0.0f)
				continue;
			if (gradient && !d.gradient_vertical)
			{
				const CuloareDegrade &c = coloane[x - x0];
				p.r = c.r; p.g = c.g; p.b = c.b; p.opac = c.opac;
			}
			p.pune(x, y, a);
		}
	}
}

} /* namespace */

void deseneazaNetezit(gSurface *s, const gRegion &taiere, const ePoint &offset, const gDesenNetezit &d)
{
	if (!s || !s->data || s->bpp != 32 || s->x <= 0 || s->y <= 0)
		return;
	int opac = 255 - (int)d.culoare.a;
	if (opac <= 0 && !(d.forma == gDesenNetezit::dreptunghi
		&& (d.gradient.size() == 2 || d.gradient.size() == 3)))
		return;
	Forma f;
	if (!pregateste(d, (float)offset.x(), (float)offset.y(), f))
		return;

	Pensula p;
	p.r = d.culoare.r; p.g = d.culoare.g; p.b = d.culoare.b; p.opac = opac;
	p.pixeli = (uint32_t *)s->data;
	p.pas = s->stride;

	const eRect suprafata(0, 0, s->x, s->y);
	for (std::vector<eRect>::const_iterator i = taiere.rects.begin(); i != taiere.rects.end(); ++i)
	{
		eRect r = *i & suprafata;
		if (r.empty())
			continue;
		switch (f.tip)
		{
		case gDesenNetezit::linie: linie(f, r, p); break;
		case gDesenNetezit::disc: disc(f, r, p); break;
		case gDesenNetezit::arc: arc(f, r, p); break;
		case gDesenNetezit::poligon: poligon(f, r, p); break;
		case gDesenNetezit::dreptunghi: dreptunghi(f, r, p, d); break;
		}
	}
}

eRect margineDesenNetezit(const gDesenNetezit &d, const eRect &limite)
{
	Forma f;
	if (!pregateste(d, 0.0f, 0.0f, f))
		return eRect(0, 0, 0, 0);
	int x0, y0, x1, y1;
	if (!fereastra(f.mx0, f.my0, f.mx1, f.my1, limite, x0, y0, x1, y1))
		return eRect(0, 0, 0, 0);
	return eRect(x0, y0, x1 - x0, y1 - y0);
}
