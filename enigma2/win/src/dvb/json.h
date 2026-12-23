/*
 * json.h - citire JSON mica, pentru raspunsurile pluginului (CONTRACT-TUNER.md: doar intregi, chei ASCII, UTF-8).
 * Autor: Monea Software (moneasoftware.com) pentru HD Satelit (hdsatelit.com)
 */
#ifndef HDS_JSON_H
#define HDS_JSON_H

#include <stdint.h>
#include <stddef.h>

enum { J_NULL, J_FALS, J_ADEVARAT, J_NUMAR, J_TEXT, J_LISTA, J_OBIECT };

struct jv {
	int tip;
	int64_t numar;
	char *text;          /* J_TEXT: sir terminat cu 0 (UTF-8) */
	int n;               /* J_LISTA, J_OBIECT: numarul de elemente */
	struct jv *copii;    /* tablou de n */
	char **chei;         /* J_OBIECT: n chei */
};

/* Intoarce radacina sau NULL. Totul se elibereaza cu j_elibereaza(radacina). */
struct jv *j_citeste(const char *s, size_t n);
void j_elibereaza(struct jv *v);

struct jv *j_cheie(const struct jv *o, const char *cheie);          /* NULL daca lipseste sau nu e obiect */
int64_t j_int(const struct jv *o, const char *cheie, int64_t implicit);
const char *j_text(const struct jv *o, const char *cheie);          /* NULL daca lipseste */
int j_bool(const struct jv *o, const char *cheie, int implicit);
struct jv *j_elem(const struct jv *l, int i);

/* scriere de text JSON cu ghilimele si escape, in b de marime m; intoarce lungimea scrisa */
int j_scrie_text(char *b, int m, const char *s);

#endif
