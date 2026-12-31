/*
 * json.c - citire JSON mica (coborare recursiva), fara biblioteci.
 * Autor: Monea Software (moneasoftware.com) pentru HD Satelit (hdsatelit.com)
 */
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include "json.h"

struct cit { const char *p, *e; int adancime; };

static void spatii(struct cit *c)
{
	while (c->p < c->e && (*c->p == ' ' || *c->p == '\t' || *c->p == '\n' || *c->p == '\r')) c->p++;
}

static void goleste(struct jv *v)
{
	if (!v) return;
	if (v->tip == J_TEXT) free(v->text);
	if (v->tip == J_LISTA || v->tip == J_OBIECT) {
		for (int i = 0; i < v->n; i++) {
			goleste(&v->copii[i]);
			if (v->chei) free(v->chei[i]);
		}
		free(v->copii);
		free(v->chei);
	}
	memset(v, 0, sizeof(*v));
}

static void pune_utf8(char *o, int *k, unsigned cp)
{
	if (cp < 0x80) o[(*k)++] = cp;
	else if (cp < 0x800) { o[(*k)++] = 0xC0 | (cp >> 6); o[(*k)++] = 0x80 | (cp & 0x3F); }
	else if (cp < 0x10000) { o[(*k)++] = 0xE0 | (cp >> 12); o[(*k)++] = 0x80 | ((cp >> 6) & 0x3F); o[(*k)++] = 0x80 | (cp & 0x3F); }
	else { o[(*k)++] = 0xF0 | (cp >> 18); o[(*k)++] = 0x80 | ((cp >> 12) & 0x3F); o[(*k)++] = 0x80 | ((cp >> 6) & 0x3F); o[(*k)++] = 0x80 | (cp & 0x3F); }
}

static int hex4(const char *p, unsigned *v)
{
	*v = 0;
	for (int i = 0; i < 4; i++) {
		char ch = p[i];
		*v <<= 4;
		if (ch >= '0' && ch <= '9') *v |= ch - '0';
		else if (ch >= 'a' && ch <= 'f') *v |= ch - 'a' + 10;
		else if (ch >= 'A' && ch <= 'F') *v |= ch - 'A' + 10;
		else return -1;
	}
	return 0;
}

static char *sir(struct cit *c)
{
	if (c->p >= c->e || *c->p != '"') return NULL;
	c->p++;
	const char *s = c->p;
	size_t lung = 0;
	while (s < c->e && *s != '"') { if (*s == '\\') s++; s++; lung++; }
	if (s >= c->e) return NULL;
	char *o = malloc(lung * 4 + 1);
	if (!o) return NULL;
	int k = 0;
	while (c->p < c->e && *c->p != '"') {
		char ch = *c->p++;
		if (ch != '\\') { o[k++] = ch; continue; }
		if (c->p >= c->e) break;
		ch = *c->p++;
		switch (ch) {
		case 'n': o[k++] = '\n'; break;
		case 't': o[k++] = '\t'; break;
		case 'r': o[k++] = '\r'; break;
		case 'b': o[k++] = '\b'; break;
		case 'f': o[k++] = '\f'; break;
		case 'u': {
			unsigned cp;
			if (c->e - c->p < 4 || hex4(c->p, &cp) < 0) { free(o); return NULL; }
			c->p += 4;
			if (cp >= 0xD800 && cp < 0xDC00 && c->e - c->p >= 6 && c->p[0] == '\\' && c->p[1] == 'u') {
				unsigned lo;
				if (hex4(c->p + 2, &lo) == 0 && lo >= 0xDC00 && lo < 0xE000) {
					cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
					c->p += 6;
				}
			}
			pune_utf8(o, &k, cp);
			break;
		}
		default: o[k++] = ch;
		}
	}
	if (c->p >= c->e) { free(o); return NULL; }
	c->p++;
	o[k] = 0;
	return o;
}

static int valoare(struct cit *c, struct jv *v);

static int adauga(struct jv *v, struct jv *x, char *cheie, int *cap)
{
	if (v->n == *cap) {
		int nc = *cap ? *cap * 2 : 4;
		struct jv *nx = realloc(v->copii, nc * sizeof(*nx));
		if (!nx) return -1;
		v->copii = nx;
		if (v->tip == J_OBIECT) {
			char **nk = realloc(v->chei, nc * sizeof(char *));
			if (!nk) return -1;
			v->chei = nk;
		}
		*cap = nc;
	}
	v->copii[v->n] = *x;
	if (v->tip == J_OBIECT) v->chei[v->n] = cheie;
	v->n++;
	return 0;
}

static int valoare(struct cit *c, struct jv *v)
{
	memset(v, 0, sizeof(*v));
	if (++c->adancime > 32) return -1;
	spatii(c);
	if (c->p >= c->e) return -1;
	char ch = *c->p;
	int r = 0;
	if (ch == '{' || ch == '[') {
		int obiect = ch == '{';
		v->tip = obiect ? J_OBIECT : J_LISTA;
		c->p++;
		int cap = 0;
		spatii(c);
		if (c->p < c->e && *c->p == (obiect ? '}' : ']')) { c->p++; goto gata; }
		for (;;) {
			char *cheie = NULL;
			spatii(c);
			if (obiect) {
				cheie = sir(c);
				if (!cheie) { r = -1; break; }
				spatii(c);
				if (c->p >= c->e || *c->p != ':') { free(cheie); r = -1; break; }
				c->p++;
			}
			struct jv x;
			if (valoare(c, &x) < 0 || adauga(v, &x, cheie, &cap) < 0) { goleste(&x); free(cheie); r = -1; break; }
			spatii(c);
			if (c->p < c->e && *c->p == ',') { c->p++; continue; }
			if (c->p < c->e && *c->p == (obiect ? '}' : ']')) { c->p++; break; }
			r = -1;
			break;
		}
	} else if (ch == '"') {
		v->tip = J_TEXT;
		v->text = sir(c);
		if (!v->text) r = -1;
	} else if (ch == '-' || (ch >= '0' && ch <= '9')) {
		v->tip = J_NUMAR;
		int neg = 0;
		if (*c->p == '-') { neg = 1; c->p++; }
		int64_t x = 0;
		while (c->p < c->e && *c->p >= '0' && *c->p <= '9') x = x * 10 + (*c->p++ - '0');
		/* zecimale sau exponent: nu apar in contract, se sar */
		while (c->p < c->e && (*c->p == '.' || *c->p == 'e' || *c->p == 'E' || *c->p == '+' || *c->p == '-' ||
			(*c->p >= '0' && *c->p <= '9'))) c->p++;
		v->numar = neg ? -x : x;
	} else if (c->e - c->p >= 4 && !memcmp(c->p, "true", 4)) {
		v->tip = J_ADEVARAT; v->numar = 1; c->p += 4;
	} else if (c->e - c->p >= 5 && !memcmp(c->p, "false", 5)) {
		v->tip = J_FALS; c->p += 5;
	} else if (c->e - c->p >= 4 && !memcmp(c->p, "null", 4)) {
		v->tip = J_NULL; c->p += 4;
	} else {
		r = -1;
	}
gata:
	c->adancime--;
	if (r < 0) goleste(v);
	return r;
}

struct jv *j_citeste(const char *s, size_t n)
{
	struct cit c = { s, s + n, 0 };
	struct jv *v = calloc(1, sizeof(*v));
	if (!v) return NULL;
	if (valoare(&c, v) < 0) { free(v); return NULL; }
	return v;
}

void j_elibereaza(struct jv *v)
{
	if (!v) return;
	goleste(v);
	free(v);
}

struct jv *j_cheie(const struct jv *o, const char *cheie)
{
	if (!o || o->tip != J_OBIECT) return NULL;
	for (int i = 0; i < o->n; i++)
		if (!strcmp(o->chei[i], cheie)) return &o->copii[i];
	return NULL;
}

int64_t j_int(const struct jv *o, const char *cheie, int64_t implicit)
{
	struct jv *v = j_cheie(o, cheie);
	return (v && (v->tip == J_NUMAR || v->tip == J_ADEVARAT || v->tip == J_FALS)) ? v->numar : implicit;
}

const char *j_text(const struct jv *o, const char *cheie)
{
	struct jv *v = j_cheie(o, cheie);
	return (v && v->tip == J_TEXT) ? v->text : NULL;
}

int j_bool(const struct jv *o, const char *cheie, int implicit)
{
	struct jv *v = j_cheie(o, cheie);
	if (!v) return implicit;
	if (v->tip == J_ADEVARAT) return 1;
	if (v->tip == J_FALS) return 0;
	return implicit;
}

struct jv *j_elem(const struct jv *l, int i)
{
	if (!l || (l->tip != J_LISTA && l->tip != J_OBIECT) || i < 0 || i >= l->n) return NULL;
	return &l->copii[i];
}

int j_scrie_text(char *b, int m, const char *s)
{
	int k = 0;
	if (m < 3) return 0;
	b[k++] = '"';
	for (; *s && k < m - 8; s++) {
		unsigned char ch = *s;
		if (ch == '"' || ch == '\\') { b[k++] = '\\'; b[k++] = ch; }
		else if (ch < 0x20) k += snprintf(b + k, m - k, "\\u%04x", ch);
		else b[k++] = ch;
	}
	b[k++] = '"';
	b[k] = 0;
	return k;
}
