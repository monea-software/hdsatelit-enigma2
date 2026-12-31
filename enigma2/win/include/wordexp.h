#include <hdswin.h>
typedef struct { size_t we_wordc; char **we_wordv; size_t we_offs; } wordexp_t;
#ifdef __cplusplus
extern "C" {
#endif
int wordexp(const char *w, wordexp_t *p, int flags);
void wordfree(wordexp_t *p);
#ifdef __cplusplus
}
#endif
