/*
 * proba_vectori.c - cheile si MAC-ul din legatura.c fata de vectorii din CONTRACT-TUNER.md, sectiunile 15 si 16.
 * Autor: Monea Software (moneasoftware.com) pentru HD Satelit (hdsatelit.com)
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdarg.h>
#include "legatura.h"

void hds_chei_autentificare(const uint8_t *kp, const uint8_t *cid, const uint8_t *sid, const uint8_t *nc, const uint8_t *ns,
	uint8_t *dovada_c, uint8_t *dovada_s, uint8_t *k_ses);
void hds_dovada_date(const uint8_t *k_ses, const uint8_t *sesiune, int tuner, uint8_t *dovada);
void hds_mac(const uint8_t *cheie, uint8_t directie, const uint8_t *antet, const uint8_t *s, size_t n, uint8_t out[16]);

/* legatura.c cere aceste functii de la dvbfals.c */
void dev_ts(int k, const uint8_t *p, int n) {}
void dev_sectiune(int k, uint16_t pid, const uint8_t *s, int n) {}
void dev_eveniment(int k, uint32_t s) {}
void dev_statistici(int k, const struct statistici *s) {}
void dev_pierdut(int k, int m) {}
void dev_ceas(void) {}
int dev_piduri(int k, uint16_t *a, int *b, int c, uint16_t *d, int *e, int f) { *b = *e = 0; return 0; }
void jurnal(const char *fmt, ...) {}

static int greseli;

static void din_hex(const char *h, uint8_t *o)
{
	for (int i = 0; h[2 * i]; i++) sscanf(h + 2 * i, "%2hhx", &o[i]);
}

static void verifica(const char *nume, const uint8_t *v, int n, const char *asteptat)
{
	char h[200];
	for (int i = 0; i < n; i++) sprintf(h + 2 * i, "%02x", v[i]);
	int ok = !strcmp(h, asteptat);
	printf("%s %-12s %s\n", ok ? "OK    " : "GRESIT", nume, h);
	if (!ok) { printf("       asteptat     %s\n", asteptat); greseli++; }
}

int main(void)
{
	uint8_t cid[16], sid[16], nc[32], ns[32], kp[32], ses[8], dc[32], ds[32], ks[32], dd[32], mac[16];
	din_hex("000102030405060708090a0b0c0d0e0f", cid);
	din_hex("101112131415161718191a1b1c1d1e1f", sid);
	din_hex("202122232425262728292a2b2c2d2e2f303132333435363738393a3b3c3d3e3f", nc);
	din_hex("404142434445464748494a4b4c4d4e4f505152535455565758595a5b5c5d5e5f", ns);
	din_hex("53edcdb06dd48b7d494c86da47570e62846023ab4ca1ce38fef73949fe7c2627", kp);
	din_hex("6061626364656667", ses);
	hds_chei_autentificare(kp, cid, sid, nc, ns, dc, ds, ks);
	verifica("dovada_c", dc, 32, "d3a9176bce0d45dc1985abd757a3b5f61926beb53b69e563abbebe3eadc36146");
	verifica("dovada_s", ds, 32, "2c430645da3a11fe961c82b4e30ec4789638cfcc56e0bb8be477ace65c015f95");
	verifica("K_sesiune", ks, 32, "af74604556275a3fd06766e72166f313a352f8b9daca5b747085e9bbeb1da06c");
	hds_dovada_date(ks, ses, 1, dd);
	verifica("dovada_date", dd, 32, "0f5f1b6e159307ecc8e3d6b659256aae953faaf70edb61590086eeb32c16905b");
	/* sectiunea 15: CERERE {"id":1,"op":"INFO"}, secventa 3, cu MAC */
	uint8_t antet[16];
	din_hex("48540110ff01000000000003", antet);
	din_hex("00000014", antet + 12);
	const char *s = "{\"id\":1,\"op\":\"INFO\"}";
	hds_mac(ks, 'C', antet, (const uint8_t *)s, strlen(s), mac);
	verifica("MAC cerere", mac, 16, "5641c205b94a636dc20a165a6eb26625");
	printf("%s: %d greseli\n", greseli ? "VECTORI GRESITI" : "VECTORI BUNI", greseli);
	return greseli != 0;
}
