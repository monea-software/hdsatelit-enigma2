/*
 * sha256.c - SHA-256 si HMAC-SHA256 (FIPS 180-4, RFC 2104), fara biblioteci: biblioteca se leaga doar de libc-ul imaginii.
 * Autor: Monea Software (moneasoftware.com) pentru HD Satelit (hdsatelit.com)
 */
#include <stdint.h>
#include <string.h>
#include "sha256.h"

static const uint32_t K[64] = {
	0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
	0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
	0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
	0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
	0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
	0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
	0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
	0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
};

#define ROT(x, n) (((x) >> (n)) | ((x) << (32 - (n))))

static void bloc(struct sha256 *c, const uint8_t *b)
{
	uint32_t w[64];
	for (int i = 0; i < 16; i++)
		w[i] = (uint32_t)b[i * 4] << 24 | (uint32_t)b[i * 4 + 1] << 16 | (uint32_t)b[i * 4 + 2] << 8 | b[i * 4 + 3];
	for (int i = 16; i < 64; i++) {
		uint32_t s0 = ROT(w[i - 15], 7) ^ ROT(w[i - 15], 18) ^ (w[i - 15] >> 3);
		uint32_t s1 = ROT(w[i - 2], 17) ^ ROT(w[i - 2], 19) ^ (w[i - 2] >> 10);
		w[i] = w[i - 16] + s0 + w[i - 7] + s1;
	}
	uint32_t a = c->h[0], bb = c->h[1], cc = c->h[2], d = c->h[3];
	uint32_t e = c->h[4], f = c->h[5], g = c->h[6], h = c->h[7];
	for (int i = 0; i < 64; i++) {
		uint32_t t1 = h + (ROT(e, 6) ^ ROT(e, 11) ^ ROT(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i];
		uint32_t t2 = (ROT(a, 2) ^ ROT(a, 13) ^ ROT(a, 22)) + ((a & bb) ^ (a & cc) ^ (bb & cc));
		h = g; g = f; f = e; e = d + t1;
		d = cc; cc = bb; bb = a; a = t1 + t2;
	}
	c->h[0] += a; c->h[1] += bb; c->h[2] += cc; c->h[3] += d;
	c->h[4] += e; c->h[5] += f; c->h[6] += g; c->h[7] += h;
}

void sha256_init(struct sha256 *c)
{
	static const uint32_t h0[8] = { 0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
		0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19 };
	memcpy(c->h, h0, sizeof(h0));
	c->n = 0;
	c->total = 0;
}

void sha256_update(struct sha256 *c, const uint8_t *d, size_t n)
{
	c->total += n;
	while (n) {
		size_t k = 64 - c->n;
		if (k > n) k = n;
		memcpy(c->buf + c->n, d, k);
		c->n += k; d += k; n -= k;
		if (c->n == 64) { bloc(c, c->buf); c->n = 0; }
	}
}

void sha256_final(struct sha256 *c, uint8_t out[32])
{
	uint64_t biti = c->total * 8;
	uint8_t pad = 0x80;
	sha256_update(c, &pad, 1);
	pad = 0;
	while (c->n != 56) sha256_update(c, &pad, 1);
	uint8_t len[8];
	for (int i = 0; i < 8; i++) len[i] = biti >> (56 - 8 * i);
	sha256_update(c, len, 8);
	for (int i = 0; i < 8; i++) {
		out[i * 4] = c->h[i] >> 24;
		out[i * 4 + 1] = c->h[i] >> 16;
		out[i * 4 + 2] = c->h[i] >> 8;
		out[i * 4 + 3] = c->h[i];
	}
}

void hmac_sha256_parti(const uint8_t *cheie, size_t ncheie, const uint8_t **d, const size_t *n, int np, uint8_t out[32])
{
	uint8_t k[64], ip[64], op[64], interior[32];
	memset(k, 0, sizeof(k));
	if (ncheie > 64) {
		struct sha256 c;
		sha256_init(&c);
		sha256_update(&c, cheie, ncheie);
		sha256_final(&c, k);
	} else if (ncheie) {
		memcpy(k, cheie, ncheie);
	}
	for (int i = 0; i < 64; i++) { ip[i] = k[i] ^ 0x36; op[i] = k[i] ^ 0x5c; }
	struct sha256 c;
	sha256_init(&c);
	sha256_update(&c, ip, 64);
	for (int i = 0; i < np; i++) sha256_update(&c, d[i], n[i]);
	sha256_final(&c, interior);
	sha256_init(&c);
	sha256_update(&c, op, 64);
	sha256_update(&c, interior, 32);
	sha256_final(&c, out);
}

void hmac_sha256(const uint8_t *cheie, size_t ncheie, const uint8_t *d, size_t n, uint8_t out[32])
{
	uint8_t k[64], ip[64], op[64], interior[32];
	memset(k, 0, sizeof(k));
	if (ncheie > 64) {
		struct sha256 c;
		sha256_init(&c);
		sha256_update(&c, cheie, ncheie);
		sha256_final(&c, k);
	} else if (ncheie) {
		memcpy(k, cheie, ncheie);
	}
	for (int i = 0; i < 64; i++) { ip[i] = k[i] ^ 0x36; op[i] = k[i] ^ 0x5c; }
	struct sha256 c;
	sha256_init(&c);
	sha256_update(&c, ip, 64);
	sha256_update(&c, d, n);
	sha256_final(&c, interior);
	sha256_init(&c);
	sha256_update(&c, op, 64);
	sha256_update(&c, interior, 32);
	sha256_final(&c, out);
}
