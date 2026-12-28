/*
 * decodor.h - robinetul spre decodorul din software (punte.py + ffmpeg in emulator) si ceasul din PCR.
 * Autor: Monea Software (moneasoftware.com) pentru HD Satelit (hdsatelit.com)
 */
#ifndef DECODOR_H
#define DECODOR_H
#include <stdint.h>

/* la_mesaj: randul primit de la decodor (ex. "marime 1920 1080 1"); la_ceas: chemat din firul robinetului ~5 ori/s */
void dec_pornire(void (*la_mesaj)(const char *rand), void (*la_ceas)(void));
int dec_activ(void);                     /* 1 daca exista HDS_DECODOR */
void dec_piduri(int demux, int vpid, int apid, int ppid);
void dec_video_tip(int streamtype);      /* VIDEO_SET_STREAMTYPE */
void dec_audio_tip(int bypass);          /* AUDIO_SET_BYPASS_MODE */
void dec_video(const char *stare);       /* play, stop, freeze, clear */
void dec_audio(const char *stare);       /* play, stop, pause, clear */
void dec_pachet(int demux, const uint8_t *p);
void dec_goleste(void);
int dec_stc(uint64_t *stc);              /* 0 si STC (90 kHz, 33 biti) din ultimul PCR; -1 fara PCR */
/* /proc/stb/vmpeg/... -> /dev/shm/hds-stb/vmpeg/...; NULL daca p nu e o astfel de cale sau robinetul e oprit */
const char *dec_cale_stb(const char *p, char *tampon, int marime);
void dec_scrie_stb(const char *nume, const char *valoare);

/* For the Android application (android-enigma2/sistem/robinet.c, in the place of decodor.c): video0 and audio0 belong to another library, only the packets are wanted. */
int dec_robinet(void);                   /* 1: packets are wanted (dec_piduri, dec_pachet), also when dec_activ() is 0 */
void dec_cerere(int k, int fd, int nr, int arg);   /* a request to video0 (k 0) or audio0 (k 1) of that library has succeeded */
void dec_inchis(int fd);                 /* that descriptor is closed */
int dec_plin(void);                      /* 1: the decoder has enough, what is read from a dvr must wait */

#endif
