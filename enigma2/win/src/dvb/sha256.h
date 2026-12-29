/* sha256.h - Monea Software (moneasoftware.com) pentru HD Satelit (hdsatelit.com) */
#ifndef HDS_SHA256_H
#define HDS_SHA256_H
#include <stddef.h>
#include <stdint.h>

struct sha256 {
	uint32_t h[8];
	uint8_t buf[64];
	size_t n;
	uint64_t total;
};

void sha256_init(struct sha256 *c);
void sha256_update(struct sha256 *c, const uint8_t *d, size_t n);
void sha256_final(struct sha256 *c, uint8_t out[32]);
void hmac_sha256(const uint8_t *cheie, size_t ncheie, const uint8_t *d, size_t n, uint8_t out[32]);
/* HMAC peste mai multe bucati puse cap la cap (fara copiere) */
void hmac_sha256_parti(const uint8_t *cheie, size_t ncheie, const uint8_t **d, const size_t *n, int np, uint8_t out[32]);

#endif
