/* Copyright 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-or-later
 * PRP2112A: an RHVoice voice kept in memory, a process of its own next to enigma2.
 *   hds-paul DATA_DIR VOICE       (DATA_DIR/languages/Romanian, DATA_DIR/voices/paul)
 * stdin: three uint32 LE (bytes of text, pace in percent, loudness in percent), then the text (UTF-8).
 * stdout: one JSON line, then its "bytes" of PCM16 LE mono, 48 kHz (the rate of our player, so no converter is started for a
 * cue). Ends when stdin closes or after two minutes without a request.
 */
#include <RHVoice.h>
#include <math.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>

#define MAX_TEXT 4000
#define MAX_SAMPLES (48000 * 60)

static int rate;
static short *pcm;
static unsigned int count, room;

static int set_rate(int r, void *u) { (void)u; rate = r; return 1; }

static int play(const short *s, unsigned int n, void *u) {
    (void)u;
    if (count + n > MAX_SAMPLES) return 0;
    if (count + n > room) {
        unsigned int nou = (count + n) * 2;
        short *p = realloc(pcm, nou * sizeof *p);
        if (!p) return 0;
        pcm = p;
        room = nou;
    }
    memcpy(pcm + count, s, n * sizeof *s);
    count += n;
    return 1;
}

/* louder without cutting the peaks: straight up to 0.7 of full scale, bent above it */
static short loud(float x) {
    float a = fabsf(x) / 32768.f;
    if (a > 0.7f) {
        a = 0.7f + 0.29f * tanhf((a - 0.7f) / 0.29f);
        x = x < 0 ? -a * 32768.f : a * 32768.f;
    }
    return (short)x;
}

/* the cue at twice its rate (24 -> 48 kHz): the samples between, from the four around them */
static short *twice(float gain) {
    short *o = malloc((size_t)(count ? count : 1) * 4);
    if (!o) return NULL;
    for (unsigned int i = 0; i < count; ++i) {
        float a = pcm[i ? i - 1 : 0], b = pcm[i], c = pcm[i + 1 < count ? i + 1 : i], d = pcm[i + 2 < count ? i + 2 : count - 1];
        o[2 * i] = loud(b * gain);
        o[2 * i + 1] = loud((9.f * (b + c) - a - d) / 16.f * gain);
    }
    return o;
}

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    FILE *oom = fopen("/proc/self/oom_score_adj", "w");
    if (oom) { fputs("1000", oom); fclose(oom); }
    double t = now();
    RHVoice_init_params init;
    memset(&init, 0, sizeof init);
    init.data_path = init.config_path = argv[1];
    init.callbacks.set_sample_rate = set_rate;
    init.callbacks.play_speech = play;
    init.options = RHVoice_preload_voices;
    RHVoice_tts_engine e = RHVoice_new_tts_engine(&init);
    if (!e || !RHVoice_get_number_of_voices(e)) return 4;
    setvbuf(stdin, NULL, _IONBF, 0);
    printf("{\"ready\":true,\"load_s\":%.2f}\n", now() - t);
    fflush(stdout);
    static char text[MAX_TEXT + 1];
    for (;;) {
        struct pollfd fd = {STDIN_FILENO, POLLIN, 0};
        uint32_t h[3];
        if (poll(&fd, 1, 120000) <= 0 || fread(h, 4, 3, stdin) != 3 || !h[0] || h[0] > MAX_TEXT || fread(text, 1, h[0], stdin) != h[0]) break;
        RHVoice_synth_params p;
        memset(&p, 0, sizeof p);
        p.voice_profile = argv[2];
        p.relative_rate = h[1] >= 50 && h[1] <= 200 ? h[1] / 100.0 : 1.0;
        p.relative_pitch = p.relative_volume = 1.0;
        p.punctuation_mode = RHVoice_punctuation_default;
        p.capitals_mode = RHVoice_capitals_default;
        count = 0;
        t = now();
        RHVoice_message m = RHVoice_new_message(e, text, h[0], RHVoice_message_text, &p, NULL);
        int ok = m && RHVoice_speak(m) && rate == 24000 && count;
        if (m) RHVoice_delete_message(m);
        short *o = ok ? twice(h[2] >= 10 && h[2] <= 300 ? h[2] / 100.f : 1.f) : NULL;
        unsigned int bytes = o ? count * 4 : 0;
        struct rusage r;
        getrusage(RUSAGE_SELF, &r);
        printf("{\"ok\":%s,\"seconds\":%.3f,\"bytes\":%u,\"rss_kb\":%ld}\n", o ? "true" : "false", now() - t, bytes, r.ru_maxrss);
        if (o) fwrite(o, 1, bytes, stdout);
        fflush(stdout);
        free(o);
    }
    RHVoice_delete_tts_engine(e);
    return 0;
}
