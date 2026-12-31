/* HD Satelit Windows (WIN1112C): fara decodor extern (video0/audio0): decodarea e a lui hdspcsession (GStreamer). Functiile din decodor.h, goale. */
#include "decodor.h"
void dec_pornire(void (*a)(const char *), void (*b)(void)) { (void)a; (void)b; }
int dec_activ(void) { return 0; }
void dec_piduri(int d, int v, int a, int p) { (void)d; (void)v; (void)a; (void)p; }
void dec_video_tip(int t) { (void)t; }
void dec_audio_tip(int t) { (void)t; }
void dec_video(const char *s) { (void)s; }
void dec_audio(const char *s) { (void)s; }
void dec_pachet(int d, const uint8_t *p) { (void)d; (void)p; }
void dec_goleste(void) {}
int dec_stc(uint64_t *s) { (void)s; return -1; }
const char *dec_cale_stb(const char *p, char *t, int m) { (void)p; (void)t; (void)m; return 0; }
void dec_scrie_stb(const char *n, const char *v) { (void)n; (void)v; }
