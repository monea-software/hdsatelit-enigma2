/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: MIT
 *
 * hds-suprafata.c: suprafata "linux" a libnsfb pentru navigatorul mic al receptoarelor HD Satelit fara WebKit
 * (NSF0512A, 05.12.2026; Eduard 05.12 13:23: „sa mearga din receptoarele lor”). libnsfb 0.2.2 (netsurf-all 3.11) nu
 * mai are deloc suprafata pentru framebuffer-ul Linux; asta e scrisa de la zero dupa ce face lansatorul navigatorului
 * nostru (hds-navigator.c), nu dupa alte programe:
 *
 *  - NetSurf deseneaza intr-o panza din memorie (XRGB8888, ca suprafata „ram”); la fiecare update() dreptunghiul
 *    schimbat se copiaza pe /dev/fb0 in PAGINA VIZIBILA (enigma2 tine doua pagini, yres_virtual = 2 * yres, si o alege
 *    cu FBIOPAN_DISPLAY: deplasarea vine din yoffset, citit la fiecare copiere);
 *  - la copiere octetul de alfa devine 0xFF: stratul grafic al receptorului amesteca fiecare punct cu canalul de sub
 *    el, iar NetSurf scrie alfa 0 (canalul s-ar vedea prin pagina); fb0 cu rosul la octetul 0 (ABGR) primeste R si B
 *    schimbate;
 *  - pe driverul „hifb” fara fisierul de stare /proc/msp/hifb0 stratul arata numai ce i s-a cerut cu FBIOPAN_DISPLAY,
 *    deci dupa fiecare copiere urmeaza un pan cu pagina de acum (aceeasi regula ca pan_hotarare din hds-navigator.c;
 *    HDS_NSF_PAN=da|nu hotaraste altfel);
 *  - tastele NU se citesc din /dev/input: enigma2 le trimite pe intrarea standard, cate una pe rand, „tasta <cod Linux>
 *    <1 apasata | 0 eliberata | 2 repetata>” (ca modul aplicatie al navigatorului: merg la fel telecomanda oricarui
 *    receptor, si cea de pe sh4 venita prin lircd, telecomanda din interfata web si tastatura USB); volumul ramane la
 *    enigma2. Alte comenzi: „iesire”, „ascunde” (enigma2 ia ecranul, nu se mai scrie pe fb0), „arata” (se copiaza toata
 *    panza din nou);
 *  - telecomanda e mouse: o apasare scurta a unei sageti muta sageata cu un pas (8 puncte, pentru tinte mici); tinuta
 *    peste 250 ms, sageata merge pe un ceas (pas la 30 ms, tot mai repede) pana la eliberare (fara repetare si fara
 *    eliberare 1 s, se opreste singura); lipita de marginea de sus sau de jos, cu tasta inca tinuta, pagina se
 *    deruleaza; OK = clic; restul tastelor devin comenzi de control pe care le intelege peticul frontend-ului
 *    (HDS_CTRL_*: inapoi, inainte, reincarca, adresa cu tastatura de pe ecran, pagina de start, pagina sus/jos, marire,
 *    derulare); cifrele si tastatura USB ajung ca taste obisnuite.
 *
 * Randurile de stare pe iesirea standard incep cu „HDS-NSF ” (PORNIT, DESEN la primul desen, ASCUNS, ARATAT, MEMORIE,
 * EROARE). Pentru probe (qemu, PC): HDS_NSF_FB=nimic deseneaza numai in memorie; HDS_NSF_CAPTURA=<fisier.ppm> scrie
 * panza la iesire; HDS_NSF_LINISTE=<ms> iese singur cand, dupa primul desen, nu s-a mai desenat nimic atata timp
 * (pagina s-a incarcat); HDS_NSF_ASCUNS=1 porneste fara sa scrie pe fb0 pana la „arata”.
 */

#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <linux/fb.h>
#include <linux/input.h>
#if defined(__GLIBC__)
#include <malloc.h>
#endif

#include "libnsfb.h"
#include "libnsfb_plot.h"
#include "libnsfb_plot_util.h"
#include "libnsfb_event.h"

#include "nsfb.h"
#include "surface.h"
#include "plot.h"
#include "cursor.h"

/* comenzile de control trimise frontend-ului (acelasi tabel in peticul gui.c al frontend-ului framebuffer) */
#define HDS_CTRL_INAPOI       0x4801
#define HDS_CTRL_INAINTE      0x4802
#define HDS_CTRL_REINCARCA    0x4803
#define HDS_CTRL_ADRESA       0x4804
#define HDS_CTRL_ACASA        0x4805
#define HDS_CTRL_PAGINA_SUS   0x4806
#define HDS_CTRL_PAGINA_JOS   0x4807
#define HDS_CTRL_MARIRE_PLUS  0x4808
#define HDS_CTRL_MARIRE_MINUS 0x4809
#define HDS_CTRL_DERULARE_SUS 0x480A   /* 100 de puncte, sageata tinuta la marginea de sus */
#define HDS_CTRL_DERULARE_JOS 0x480B   /* 100 de puncte, sageata tinuta la marginea de jos */

#define PAN_STARE_DRIVER "/proc/msp/hifb0"
#define COADA_MAX 64
#define PAS_MS 30            /* ceasul sagetii */
#define PAS_INCEPUT 8        /* puncte pe pas la inceput (o apasare scurta = un pas) */
#define PAS_MAXIM 28         /* puncte pe pas dupa ~0,9 s tinut */
#define INTARZIERE_MS 250    /* tasta tinuta: dupa cat timp porneste mersul */
#define FARA_ELIBERARE_MS 1000 /* fara repetare si fara eliberare atata timp: tasta se socoteste eliberata */
#define DERULARE_MS 120      /* derularea cu sageata lipita de margine */

/* codurile telecomenzilor Enigma2 care nu sunt in toate antetele vechi */
#ifndef KEY_OK
#define KEY_OK 0x160
#endif
#ifndef KEY_RED
#define KEY_RED 0x18e
#define KEY_GREEN 0x18f
#define KEY_YELLOW 0x190
#define KEY_BLUE 0x191
#endif
#ifndef KEY_CHANNELUP
#define KEY_CHANNELUP 0x192
#define KEY_CHANNELDOWN 0x193
#endif
#ifndef KEY_LAST
#define KEY_LAST 0x195
#endif
#ifndef KEY_NEXT
#define KEY_NEXT 0x197
#endif
#ifndef KEY_PREVIOUS
#define KEY_PREVIOUS 0x19c
#endif
#ifndef KEY_TEXT
#define KEY_TEXT 0x184
#endif
#ifndef KEY_EXIT
#define KEY_EXIT 174
#endif

typedef struct {
    /* ecranul */
    int fd;                  /* /dev/fb0; -1 = numai memorie */
    uint8_t *fbmem;
    size_t fbmarime;
    int fbw, fbh, fbpas;
    bool bgr;                /* fb0 are rosul la octetul 0 */
    bool pan;
    bool ascuns;
    int *hx, *hy;            /* marirea panzei pe ecran: punctul din panza pentru fiecare coloana / rand al ecranului */
    int hw, hh;              /* panza pentru care s-au facut hx/hy */
    /* intrarea standard */
    bool intrare;
    char linie[256];
    int lin_n;
    /* coada evenimentelor */
    nsfb_event_t coada[COADA_MAX];
    int c_cap, c_n;
    /* sageata */
    bool sageata_pusa;
    int px, py;
    int dx, dy;              /* -1/0/1 pe fiecare axa cat e tinuta */
    int pas;
    bool primul;             /* urmeaza primul pas al apasarii (dupa el, INTARZIERE_MS pana la mers) */
    uint64_t t_pas, t_viu, t_derulare;
    /* probe */
    const char *captura;
    int liniste_ms;
    uint64_t t_desen;
    unsigned long desene;
} hds_t;

static uint64_t acum_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000u + (uint64_t)(ts.tv_nsec / 1000000);
}

static void stare(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void stare(const char *fmt, ...)
{
    va_list ap;
    fputs("HDS-NSF ", stdout);
    va_start(ap, fmt);
    vfprintf(stdout, fmt, ap);
    va_end(ap);
    fputc('\n', stdout);
    fflush(stdout);
}

static const char *mediu(const char *nume, const char *implicit)
{
    const char *v = getenv(nume);
    return (v != NULL && *v != '\0') ? v : implicit;
}

/* ---------------------------------------------------------------- coada */

static void pune(hds_t *h, const nsfb_event_t *ev)
{
    if (h->c_n >= COADA_MAX)
        return;              /* coada plina: evenimentul se pierde (nu se intampla la viteza unei telecomenzi) */
    h->coada[(h->c_cap + h->c_n) % COADA_MAX] = *ev;
    h->c_n++;
}

static bool scoate(hds_t *h, nsfb_event_t *ev)
{
    if (h->c_n == 0)
        return false;
    *ev = h->coada[h->c_cap];
    h->c_cap = (h->c_cap + 1) % COADA_MAX;
    h->c_n--;
    return true;
}

static void pune_tasta(hds_t *h, enum nsfb_key_code_e k, bool jos)
{
    nsfb_event_t ev;
    ev.type = jos ? NSFB_EVENT_KEY_DOWN : NSFB_EVENT_KEY_UP;
    ev.value.keycode = k;
    pune(h, &ev);
}

static void pune_clic(hds_t *h, enum nsfb_key_code_e k)
{
    pune_tasta(h, k, true);
    pune_tasta(h, k, false);
}

static void pune_control(hds_t *h, int cod)
{
    nsfb_event_t ev;
    ev.type = NSFB_EVENT_CONTROL;
    ev.value.controlcode = (enum nsfb_control_e)cod;
    pune(h, &ev);
}

static void pune_mutare(hds_t *h, int x, int y, bool absoluta)
{
    nsfb_event_t ev;
    ev.type = absoluta ? NSFB_EVENT_MOVE_ABSOLUTE : NSFB_EVENT_MOVE_RELATIVE;
    ev.value.vector.x = x;
    ev.value.vector.y = y;
    ev.value.vector.z = 0;
    pune(h, &ev);
}

/* ---------------------------------------------------------------- ecranul */

static int pan_hotarare(const char *mod, const char *id_driver, int are_stare)
{
    if (strcmp(mod, "da") == 0)
        return 1;
    if (strcmp(mod, "nu") == 0)
        return 0;
    if (strncmp(id_driver, "hifb", 4) != 0)
        return 0;
    return are_stare ? 0 : 1;
}

static bool deschide_fb(hds_t *h)
{
    const char *cale = mediu("HDS_NSF_FB", "/dev/fb0");
    struct fb_var_screeninfo v;
    struct fb_fix_screeninfo f;
    char id[sizeof(f.id) + 1];

    if (strcmp(cale, "nimic") == 0)
        return false;
    h->fd = open(cale, O_RDWR | O_CLOEXEC);
    if (h->fd < 0) {
        stare("EROARE fb-deschidere %d", errno);
        return false;
    }
    if (ioctl(h->fd, FBIOGET_VSCREENINFO, &v) < 0 || ioctl(h->fd, FBIOGET_FSCREENINFO, &f) < 0) {
        stare("EROARE fb-ioctl %d", errno);
        goto rau;
    }
    if (v.bits_per_pixel != 32) {
        stare("EROARE fb-bpp %u", v.bits_per_pixel);
        goto rau;
    }
    h->fbmarime = f.smem_len;
    h->fbmem = mmap(NULL, h->fbmarime, PROT_READ | PROT_WRITE, MAP_SHARED, h->fd, 0);
    if (h->fbmem == MAP_FAILED) {
        h->fbmem = NULL;
        stare("EROARE fb-mmap %d", errno);
        goto rau;
    }
    h->fbw = (int)v.xres;
    h->fbh = (int)v.yres;
    h->fbpas = (int)f.line_length;
    h->bgr = (v.red.offset == 0);
    memcpy(id, f.id, sizeof(f.id));
    id[sizeof(f.id)] = '\0';
    h->pan = pan_hotarare(mediu("HDS_NSF_PAN", "auto"), id, access(PAN_STARE_DRIVER, F_OK) == 0) != 0;
    return true;
rau:
    close(h->fd);
    h->fd = -1;
    return false;
}

/* inceputul paginii vizibile in memoria fb0 */
static uint8_t *pagina_vizibila(hds_t *h)
{
    struct fb_var_screeninfo v;
    size_t dep;

    if (ioctl(h->fd, FBIOGET_VSCREENINFO, &v) < 0)
        return h->fbmem;
    dep = (size_t)v.yoffset * (size_t)h->fbpas + (size_t)v.xoffset * 4u;
    if (dep + (size_t)h->fbh * (size_t)h->fbpas > h->fbmarime)
        dep = 0;
    return h->fbmem + dep;
}

static void pan_acum(hds_t *h)
{
    struct fb_var_screeninfo v;
    if (!h->pan)
        return;
    if (ioctl(h->fd, FBIOGET_VSCREENINFO, &v) == 0)
        (void)ioctl(h->fd, FBIOPAN_DISPLAY, &v);
}

static inline uint32_t punct_fb(const hds_t *h, uint32_t p)
{
    if (h->bgr)
        return 0xFF000000u | ((p & 0xFFu) << 16) | (p & 0xFF00u) | ((p >> 16) & 0xFFu);
    return p | 0xFF000000u;
}

/* Panza mai mica decat fb0 (1280x720 pe stratul 1920x1080 al receptoarelor 4K/HD: de 2,25 ori mai putine puncte de
 * desenat si 4,6 MB mai putin): fiecare punct al ecranului ia punctul cel mai apropiat din panza (tabelele hx/hy,
 * facute o data). Dreptunghiul schimbat din panza devine dreptunghiul acoperit pe ecran. */
static bool harti_marire(nsfb_t *nsfb, hds_t *h)
{
    int i;
    if (h->hx != NULL && h->hw == nsfb->width && h->hh == nsfb->height)
        return true;
    free(h->hx);
    free(h->hy);
    h->hx = malloc(sizeof(int) * (size_t)h->fbw);
    h->hy = malloc(sizeof(int) * (size_t)h->fbh);
    if (h->hx == NULL || h->hy == NULL) {
        free(h->hx);
        free(h->hy);
        h->hx = h->hy = NULL;
        return false;
    }
    for (i = 0; i < h->fbw; i++)
        h->hx[i] = (int)(((long long)i * nsfb->width) / h->fbw);
    for (i = 0; i < h->fbh; i++)
        h->hy[i] = (int)(((long long)i * nsfb->height) / h->fbh);
    h->hw = nsfb->width;
    h->hh = nsfb->height;
    return true;
}

static void copiaza_marit(nsfb_t *nsfb, hds_t *h, uint8_t *pagina, int x0, int y0, int x1, int y1)
{
    /* dreptunghiul pe ecran: [X0, X1) x [Y0, Y1), cu marginea rotunjita in afara */
    int X0 = (int)(((long long)x0 * h->fbw) / nsfb->width);
    int Y0 = (int)(((long long)y0 * h->fbh) / nsfb->height);
    int X1 = (int)(((long long)x1 * h->fbw + nsfb->width - 1) / nsfb->width);
    int Y1 = (int)(((long long)y1 * h->fbh + nsfb->height - 1) / nsfb->height);
    int X, Y, sy = -1;
    const uint32_t *s = NULL;

    if (X1 > h->fbw) X1 = h->fbw;
    if (Y1 > h->fbh) Y1 = h->fbh;
    for (Y = Y0; Y < Y1; Y++) {
        uint32_t *d = (uint32_t *)(pagina + (size_t)Y * (size_t)h->fbpas);
        if (h->hy[Y] != sy) {
            sy = h->hy[Y];
            s = (const uint32_t *)(nsfb->ptr + (size_t)sy * (size_t)nsfb->linelen);
        }
        for (X = X0; X < X1; X++)
            d[X] = punct_fb(h, s[h->hx[X]]);
    }
}

/* copiaza dreptunghiul din panza pe fb0, cu alfa 0xFF */
static void copiaza(nsfb_t *nsfb, hds_t *h, int x0, int y0, int x1, int y1)
{
    uint8_t *pagina;
    int x, y;

    if (h->fd < 0 || h->ascuns || nsfb->ptr == NULL)
        return;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > nsfb->width) x1 = nsfb->width;
    if (y1 > nsfb->height) y1 = nsfb->height;
    if (x0 >= x1 || y0 >= y1)
        return;
    if ((nsfb->width < h->fbw || nsfb->height < h->fbh) && harti_marire(nsfb, h)) {
        copiaza_marit(nsfb, h, pagina_vizibila(h), x0, y0, x1, y1);
        pan_acum(h);
        return;
    }
    if (x1 > h->fbw) x1 = h->fbw;
    if (y1 > h->fbh) y1 = h->fbh;
    if (x0 >= x1 || y0 >= y1)
        return;
    pagina = pagina_vizibila(h);
    for (y = y0; y < y1; y++) {
        const uint32_t *s = (const uint32_t *)(nsfb->ptr + (size_t)y * (size_t)nsfb->linelen) + x0;
        uint32_t *d = (uint32_t *)(pagina + (size_t)y * (size_t)h->fbpas) + x0;
        if (h->bgr) {
            for (x = x0; x < x1; x++, s++, d++) {
                uint32_t p = *s;
                *d = 0xFF000000u | ((p & 0xFFu) << 16) | (p & 0xFF00u) | ((p >> 16) & 0xFFu);
            }
        } else {
            for (x = x0; x < x1; x++)
                *d++ = *s++ | 0xFF000000u;
        }
    }
    pan_acum(h);
}

static void scrie_captura(nsfb_t *nsfb, hds_t *h)
{
    FILE *f;
    int x, y;

    if (h->captura == NULL || nsfb->ptr == NULL)
        return;
    f = fopen(h->captura, "wb");
    if (f == NULL) {
        stare("EROARE captura %d", errno);
        return;
    }
    fprintf(f, "P6\n%d %d\n255\n", nsfb->width, nsfb->height);
    for (y = 0; y < nsfb->height; y++) {
        const uint32_t *s = (const uint32_t *)(nsfb->ptr + (size_t)y * (size_t)nsfb->linelen);
        for (x = 0; x < nsfb->width; x++) {
            uint32_t p = s[x];
            fputc((int)((p >> 16) & 0xFF), f);
            fputc((int)((p >> 8) & 0xFF), f);
            fputc((int)(p & 0xFF), f);
        }
    }
    fclose(f);
    stare("CAPTURA %s", h->captura);
}

static long camp_status_kb(const char *camp)
{
    char rand[128];
    long kb = -1;
    size_t n = strlen(camp);
    FILE *f = fopen("/proc/self/status", "r");
    if (f == NULL)
        return -1;
    while (fgets(rand, sizeof(rand), f) != NULL) {
        if (strncmp(rand, camp, n) == 0 && rand[n] == ':') {
            kb = strtol(rand + n + 1, NULL, 10);
            break;
        }
    }
    fclose(f);
    return kb;
}

static void scrie_memoria(void)
{
#if defined(__GLIBC__) && (__GLIBC__ > 2 || (__GLIBC__ == 2 && __GLIBC_MINOR__ >= 33))
    struct mallinfo2 mi = mallinfo2();
    stare("MEMORIE vmhwm=%ld vmrss=%ld heap-folosit=%zu heap-arena=%zu mmap=%zu", camp_status_kb("VmHWM"),
          camp_status_kb("VmRSS"), mi.uordblks, mi.arena, mi.hblkhd);
#else
    stare("MEMORIE vmhwm=%ld vmrss=%ld", camp_status_kb("VmHWM"), camp_status_kb("VmRSS"));
#endif
}

/* ---------------------------------------------------------------- tastele */

/* tastatura USB (si cifrele telecomenzii): codul Linux -> tasta NetSurf; 0 = nu e tasta de scris */
static enum nsfb_key_code_e tasta_scris(int cod)
{
    static const struct { unsigned short l; unsigned short n; } t[] = {
        { KEY_1, NSFB_KEY_1 }, { KEY_2, NSFB_KEY_2 }, { KEY_3, NSFB_KEY_3 }, { KEY_4, NSFB_KEY_4 },
        { KEY_5, NSFB_KEY_5 }, { KEY_6, NSFB_KEY_6 }, { KEY_7, NSFB_KEY_7 }, { KEY_8, NSFB_KEY_8 },
        { KEY_9, NSFB_KEY_9 }, { KEY_0, NSFB_KEY_0 },
        { KEY_A, NSFB_KEY_a }, { KEY_B, NSFB_KEY_b }, { KEY_C, NSFB_KEY_c }, { KEY_D, NSFB_KEY_d },
        { KEY_E, NSFB_KEY_e }, { KEY_F, NSFB_KEY_f }, { KEY_G, NSFB_KEY_g }, { KEY_H, NSFB_KEY_h },
        { KEY_I, NSFB_KEY_i }, { KEY_J, NSFB_KEY_j }, { KEY_K, NSFB_KEY_k }, { KEY_L, NSFB_KEY_l },
        { KEY_M, NSFB_KEY_m }, { KEY_N, NSFB_KEY_n }, { KEY_O, NSFB_KEY_o }, { KEY_P, NSFB_KEY_p },
        { KEY_Q, NSFB_KEY_q }, { KEY_R, NSFB_KEY_r }, { KEY_S, NSFB_KEY_s }, { KEY_T, NSFB_KEY_t },
        { KEY_U, NSFB_KEY_u }, { KEY_V, NSFB_KEY_v }, { KEY_W, NSFB_KEY_w }, { KEY_X, NSFB_KEY_x },
        { KEY_Y, NSFB_KEY_y }, { KEY_Z, NSFB_KEY_z },
        { KEY_SPACE, NSFB_KEY_SPACE }, { KEY_ENTER, NSFB_KEY_RETURN }, { KEY_KPENTER, NSFB_KEY_RETURN },
        { KEY_BACKSPACE, NSFB_KEY_BACKSPACE }, { KEY_TAB, NSFB_KEY_TAB }, { KEY_DELETE, NSFB_KEY_DELETE },
        { KEY_ESC, NSFB_KEY_ESCAPE }, { KEY_DOT, NSFB_KEY_PERIOD }, { KEY_COMMA, NSFB_KEY_COMMA },
        { KEY_SLASH, NSFB_KEY_SLASH }, { KEY_MINUS, NSFB_KEY_MINUS }, { KEY_EQUAL, NSFB_KEY_EQUALS },
        { KEY_SEMICOLON, NSFB_KEY_SEMICOLON }, { KEY_APOSTROPHE, NSFB_KEY_QUOTE },
        { KEY_LEFTBRACE, NSFB_KEY_LEFTBRACKET }, { KEY_RIGHTBRACE, NSFB_KEY_RIGHTBRACKET },
        { KEY_BACKSLASH, NSFB_KEY_BACKSLASH }, { KEY_GRAVE, NSFB_KEY_BACKQUOTE },
        { KEY_LEFTSHIFT, NSFB_KEY_LSHIFT }, { KEY_RIGHTSHIFT, NSFB_KEY_RSHIFT },
        { KEY_LEFTCTRL, NSFB_KEY_LCTRL }, { KEY_RIGHTCTRL, NSFB_KEY_RCTRL },
        { KEY_END, NSFB_KEY_END },
    };
    size_t i;
    for (i = 0; i < sizeof(t) / sizeof(t[0]); i++)
        if (t[i].l == cod)
            return (enum nsfb_key_code_e)t[i].n;
    return NSFB_KEY_UNKNOWN;
}

/* comanda de control pentru o tasta a telecomenzii; 0 = nu e comanda */
static int tasta_comanda(int cod)
{
    switch (cod) {
    case KEY_BACK: case KEY_LAST: case KEY_RED: case KEY_PREVIOUS:
        return HDS_CTRL_INAPOI;
    case KEY_NEXT:
        return HDS_CTRL_INAINTE;
    case KEY_YELLOW:
        return HDS_CTRL_REINCARCA;
    case KEY_GREEN: case KEY_TEXT:
        return HDS_CTRL_ADRESA;
    case KEY_BLUE: case KEY_HOME:
        return HDS_CTRL_ACASA;
    case KEY_CHANNELUP: case KEY_PAGEUP:
        return HDS_CTRL_PAGINA_SUS;
    case KEY_CHANNELDOWN: case KEY_PAGEDOWN:
        return HDS_CTRL_PAGINA_JOS;
    case KEY_FASTFORWARD:
        return HDS_CTRL_MARIRE_PLUS;
    case KEY_REWIND:
        return HDS_CTRL_MARIRE_MINUS;
    default:
        return 0;
    }
}

static void sageata_pune_la_mijloc(nsfb_t *nsfb, hds_t *h)
{
    if (h->sageata_pusa)
        return;
    h->sageata_pusa = true;
    h->px = nsfb->width / 2;
    h->py = nsfb->height / 2;
    pune_mutare(h, h->px, h->py, true);
}

static void sageata_pas(nsfb_t *nsfb, hds_t *h, uint64_t t)
{
    int nx, ny;

    if (h->dx == 0 && h->dy == 0)
        return;
    if (t - h->t_viu > FARA_ELIBERARE_MS) {
        h->dx = h->dy = 0;   /* eliberarea s-a pierdut: sageata nu fuge singura */
        return;
    }
    if (t < h->t_pas)
        return;
    /* o apasare scurta = un singur pas; numai tasta tinuta peste INTARZIERE_MS porneste mersul (ca repetarea unei
     * tastaturi), apoi tot mai repede */
    h->t_pas = t + (h->primul ? INTARZIERE_MS : PAS_MS);
    h->primul = false;
    nx = h->px + h->dx * h->pas;
    ny = h->py + h->dy * h->pas;
    if (nx < 0) nx = 0;
    if (ny < 0) ny = 0;
    if (nx > nsfb->width - 1) nx = nsfb->width - 1;
    if (ny > nsfb->height - 1) ny = nsfb->height - 1;
    if (nx != h->px || ny != h->py) {
        pune_mutare(h, nx - h->px, ny - h->py, false);
        h->px = nx;
        h->py = ny;
    } else if (h->dy != 0 && ny == h->py && (ny == 0 || ny >= nsfb->height - 1) && t >= h->t_derulare) {
        /* sageata lipita de marginea de sus sau de jos si tasta inca tinuta: pagina se deruleaza (comanda catre
         * frontend, nu rotita sub sageata: la margini sub sageata sunt bara de unelte si bara de stare, nu pagina) */
        h->t_derulare = t + DERULARE_MS;
        pune_control(h, h->dy > 0 ? HDS_CTRL_DERULARE_JOS : HDS_CTRL_DERULARE_SUS);
    }
    if (h->pas < PAS_MAXIM)
        h->pas++;
}

static void la_tasta(nsfb_t *nsfb, hds_t *h, int cod, int val)
{
    enum nsfb_key_code_e k;
    int c;
    uint64_t t = acum_ms();

    sageata_pune_la_mijloc(nsfb, h);

    if (cod == KEY_UP || cod == KEY_DOWN || cod == KEY_LEFT || cod == KEY_RIGHT) {
        int ax = (cod == KEY_LEFT) ? -1 : (cod == KEY_RIGHT) ? 1 : 0;
        int ay = (cod == KEY_UP) ? -1 : (cod == KEY_DOWN) ? 1 : 0;
        if (val == 0) {
            if (ax != 0 && h->dx == ax) h->dx = 0;
            if (ay != 0 && h->dy == ay) h->dy = 0;
            return;
        }
        h->t_viu = t;
        if (val == 1 || (ax != 0 && h->dx != ax) || (ay != 0 && h->dy != ay)) {
            if (ax != 0) h->dx = ax;
            if (ay != 0) h->dy = ay;
            if (val == 1) {
                h->pas = PAS_INCEPUT;
                h->t_pas = 0;        /* primul pas acum, urmatorul abia dupa INTARZIERE_MS */
                h->primul = true;
            }
        }
        sageata_pas(nsfb, h, t);
        return;
    }
    if (val == 0) {
        k = tasta_scris(cod);
        if (k != NSFB_KEY_UNKNOWN)
            pune_tasta(h, k, false);
        return;
    }
    if (cod == KEY_OK || cod == BTN_LEFT) {
        if (val == 1)
            pune_clic(h, NSFB_KEY_MOUSE_1);
        return;
    }
    if (cod == KEY_EXIT || cod == KEY_POWER) {
        if (val == 1) {
            nsfb_event_t ev;
            ev.type = NSFB_EVENT_CONTROL;
            ev.value.controlcode = NSFB_CONTROL_QUIT;
            pune(h, &ev);
        }
        return;
    }
    c = tasta_comanda(cod);
    if (c != 0) {
        if (val == 1 || c == HDS_CTRL_PAGINA_SUS || c == HDS_CTRL_PAGINA_JOS)
            pune_control(h, c);
        return;
    }
    k = tasta_scris(cod);
    if (k != NSFB_KEY_UNKNOWN)
        pune_tasta(h, k, true);  /* repetarea (2) da inca o apasare, ca pe o tastatura */
}

static void la_rand(nsfb_t *nsfb, hds_t *h, char *r)
{
    int cod, val;
    if (sscanf(r, "tasta %d %d", &cod, &val) == 2) {
        la_tasta(nsfb, h, cod, val);
    } else if (strcmp(r, "iesire") == 0) {
        nsfb_event_t ev;
        ev.type = NSFB_EVENT_CONTROL;
        ev.value.controlcode = NSFB_CONTROL_QUIT;
        pune(h, &ev);
    } else if (strcmp(r, "ascunde") == 0) {
        h->ascuns = true;
        stare("ASCUNS");
    } else if (strcmp(r, "arata") == 0) {
        h->ascuns = false;
        copiaza(nsfb, h, 0, 0, nsfb->width, nsfb->height);
        stare("ARATAT");
    }
}

static void citeste_intrarea(nsfb_t *nsfb, hds_t *h)
{
    char buf[512];
    ssize_t n, i;

    for (;;) {
        n = read(STDIN_FILENO, buf, sizeof(buf));
        if (n == 0) {
            /* enigma2 a inchis teava: lansatorul s-a dus, navigatorul iese si el */
            h->intrare = false;
            {
                nsfb_event_t ev;
                ev.type = NSFB_EVENT_CONTROL;
                ev.value.controlcode = NSFB_CONTROL_QUIT;
                pune(h, &ev);
            }
            return;
        }
        if (n < 0)
            return;          /* EAGAIN: tot ce era de citit s-a citit */
        for (i = 0; i < n; i++) {
            char c = buf[i];
            if (c == '\n') {
                h->linie[h->lin_n] = '\0';
                if (h->lin_n > 0 && h->linie[h->lin_n - 1] == '\r')
                    h->linie[h->lin_n - 1] = '\0';
                la_rand(nsfb, h, h->linie);
                h->lin_n = 0;
            } else if (h->lin_n < (int)sizeof(h->linie) - 1) {
                h->linie[h->lin_n++] = c;
            }
        }
    }
}

/* ---------------------------------------------------------------- functiile suprafetei */

static int hds_defaults(nsfb_t *nsfb)
{
    nsfb->width = 1280;
    nsfb->height = 720;
    nsfb->format = NSFB_FMT_XRGB8888;
    select_plotters(nsfb);
    return 0;
}

static int hds_geometry(nsfb_t *nsfb, int width, int height, enum nsfb_format_e format)
{
    hds_t *h = nsfb->surface_priv;
    uint8_t *p;
    (void)format;            /* panza e mereu XRGB8888; conversia spre fb0 o face copiaza() */

    if (width > 0)
        nsfb->width = width;
    if (height > 0)
        nsfb->height = height;
    nsfb->format = NSFB_FMT_XRGB8888;
    select_plotters(nsfb);
    nsfb->linelen = nsfb->width * 4;
    if (nsfb->ptr != NULL) {
        p = realloc(nsfb->ptr, (size_t)nsfb->linelen * (size_t)nsfb->height);
        if (p == NULL)
            return -1;
        nsfb->ptr = p;
        if (h != NULL && h->fd >= 0 && !h->ascuns)
            copiaza(nsfb, h, 0, 0, nsfb->width, nsfb->height);
    }
    return 0;
}

static int hds_initialise(nsfb_t *nsfb)
{
    hds_t *h;
    struct stat st;
    const char *v;

    h = calloc(1, sizeof(*h));
    if (h == NULL)
        return -1;
    h->fd = -1;
    nsfb->linelen = nsfb->width * 4;
    nsfb->ptr = calloc((size_t)nsfb->linelen * (size_t)nsfb->height, 1);
    if (nsfb->ptr == NULL) {
        free(h);
        return -1;
    }
    nsfb->surface_priv = h;

    h->ascuns = strcmp(mediu("HDS_NSF_ASCUNS", "0"), "1") == 0;
    h->captura = getenv("HDS_NSF_CAPTURA");
    v = getenv("HDS_NSF_LINISTE");
    h->liniste_ms = v ? atoi(v) : 0;
    deschide_fb(h);

    /* tastele vin pe intrarea standard numai cand e o teava sau un soclu (pornit de enigma2), nu de la terminal */
    if (strcmp(mediu("HDS_NSF_INTRARE", "auto"), "0") != 0 && fstat(STDIN_FILENO, &st) == 0 &&
        (S_ISFIFO(st.st_mode) || S_ISSOCK(st.st_mode))) {
        int fl = fcntl(STDIN_FILENO, F_GETFL);
        if (fl >= 0 && fcntl(STDIN_FILENO, F_SETFL, fl | O_NONBLOCK) == 0)
            h->intrare = true;
    }
    stare("PORNIT %d %d fb=%d %dx%d pan=%d bgr=%d intrare=%d", nsfb->width, nsfb->height, h->fd >= 0 ? 1 : 0,
          h->fbw, h->fbh, h->pan ? 1 : 0, h->bgr ? 1 : 0, h->intrare ? 1 : 0);
    return 0;
}

static int hds_finalise(nsfb_t *nsfb)
{
    hds_t *h = nsfb->surface_priv;

    if (h != NULL) {
        scrie_captura(nsfb, h);
        scrie_memoria();
        if (h->fbmem != NULL)
            munmap(h->fbmem, h->fbmarime);
        if (h->fd >= 0)
            close(h->fd);
        free(h->hx);
        free(h->hy);
        free(h);
        nsfb->surface_priv = NULL;
    }
    free(nsfb->ptr);
    nsfb->ptr = NULL;
    return 0;
}

static bool hds_input(nsfb_t *nsfb, nsfb_event_t *event, int timeout)
{
    hds_t *h = nsfb->surface_priv;
    uint64_t t, sfarsit;
    int asteapta;
    struct pollfd p;

    if (h == NULL)
        return false;
    if (scoate(h, event))
        return true;

    t = acum_ms();
    sfarsit = (timeout < 0) ? UINT64_MAX : t + (uint64_t)timeout;
    for (;;) {
        sageata_pas(nsfb, h, t);
        if (h->liniste_ms > 0 && h->desene > 0 && t - h->t_desen >= (uint64_t)h->liniste_ms) {
            stare("LINISTE %d ms dupa %lu desene", h->liniste_ms, h->desene);
            h->liniste_ms = 0;
            event->type = NSFB_EVENT_CONTROL;
            event->value.controlcode = NSFB_CONTROL_QUIT;
            return true;
        }
        if (scoate(h, event))
            return true;
        if (t >= sfarsit)
            break;

        /* cat asteptam: pana la timeout, dar cel mult pana la urmatorul pas al sagetii sau al probei */
        asteapta = (sfarsit == UINT64_MAX) ? -1 : (int)(sfarsit - t);
        if (h->dx != 0 || h->dy != 0) {
            int pana = (h->t_pas > t) ? (int)(h->t_pas - t) : 0;
            if (asteapta < 0 || pana < asteapta)
                asteapta = pana;
        }
        if (h->liniste_ms > 0 && (asteapta < 0 || asteapta > 250))
            asteapta = 250;
        if (h->intrare) {
            p.fd = STDIN_FILENO;
            p.events = POLLIN;
            p.revents = 0;
            if (poll(&p, 1, asteapta) > 0 && (p.revents & (POLLIN | POLLHUP | POLLERR)))
                citeste_intrarea(nsfb, h);
        } else if (asteapta != 0) {
            struct timespec ts;
            if (asteapta < 0)
                asteapta = 1000;
            ts.tv_sec = asteapta / 1000;
            ts.tv_nsec = (long)(asteapta % 1000) * 1000000L;
            nanosleep(&ts, NULL);
        }
        t = acum_ms();
    }
    event->type = NSFB_EVENT_CONTROL;
    event->value.controlcode = NSFB_CONTROL_TIMEOUT;
    return true;
}

static int hds_claim(nsfb_t *nsfb, nsfb_bbox_t *box)
{
    struct nsfb_cursor_s *c = nsfb->cursor;
    if (c != NULL && c->plotted && nsfb_plot_bbox_intersect(box, &c->loc))
        nsfb_cursor_clear(nsfb, c);
    return 0;
}

static int hds_update(nsfb_t *nsfb, nsfb_bbox_t *box)
{
    hds_t *h = nsfb->surface_priv;
    struct nsfb_cursor_s *c = nsfb->cursor;

    if (c != NULL && !c->plotted)
        nsfb_cursor_plot(nsfb, c);
    if (h == NULL)
        return 0;
    h->t_desen = acum_ms();
    if (h->desene++ == 0)
        stare("DESEN");
    copiaza(nsfb, h, box->x0, box->y0, box->x1, box->y1);
    return 0;
}

static int hds_cursor(nsfb_t *nsfb, struct nsfb_cursor_s *c)
{
    hds_t *h = nsfb->surface_priv;
    nsfb_bbox_t vechi, zona, ecran;

    if (c == NULL || !c->plotted)
        return true;
    vechi = c->loc;
    vechi.x0 -= c->hotspot_x;
    vechi.y0 -= c->hotspot_y;
    vechi.x1 -= c->hotspot_x;
    vechi.y1 -= c->hotspot_y;
    nsfb_plot_add_rect(&c->savloc, &vechi, &zona);
    ecran.x0 = 0;
    ecran.y0 = 0;
    ecran.x1 = nsfb->width;
    ecran.y1 = nsfb->height;
    nsfb_plot_clip(&ecran, &zona);
    nsfb_cursor_clear(nsfb, c);
    nsfb_cursor_plot(nsfb, c);
    if (h != NULL)
        copiaza(nsfb, h, zona.x0, zona.y0, zona.x1, zona.y1);
    return true;
}

const nsfb_surface_rtns_t hds_rtns = {
    .defaults = hds_defaults,
    .initialise = hds_initialise,
    .finalise = hds_finalise,
    .input = hds_input,
    .claim = hds_claim,
    .update = hds_update,
    .cursor = hds_cursor,
    .geometry = hds_geometry,
};

NSFB_SURFACE_DEF(linux, NSFB_SURFACE_LINUX, &hds_rtns)
