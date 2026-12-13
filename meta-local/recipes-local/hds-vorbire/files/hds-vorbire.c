/* Copyright 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: Apache-2.0
 * Standalone recognizer. stdin: uint32 LE sample count + PCM16 LE, 16kHz mono.
 * stdout: one bounded JSON result per request. No audio files, no network.
 */
#include "c-api.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/resource.h>
#include <poll.h>
#include <unistd.h>

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}
static double cpu(void) {
    struct rusage r;
    getrusage(RUSAGE_SELF, &r);
    return r.ru_utime.tv_sec + r.ru_utime.tv_usec/1e6 + r.ru_stime.tv_sec + r.ru_stime.tv_usec/1e6;
}
static char *path(const char *dir, const char *file) {
    size_t n = strlen(dir) + strlen(file) + 2;
    char *p = malloc(n);
    if (!p) exit(3);
    snprintf(p, n, "%s/%s", dir, file);
    return p;
}
int main(int argc, char **argv) {
    if ((argc != 3 && argc != 4) || (strcmp(argv[1], "moonshine") && strcmp(argv[1], "zipformer") && strcmp(argv[1], "zipformer-flux"))) return 2;
    int threads = argc == 4 ? atoi(argv[3]) : 1;
    if (threads < 1 || threads > 2) return 2;
    /* Enforced here too, including direct launches outside the image client. */
    if (setpriority(PRIO_PROCESS, 0, 19)) return 3;
    FILE *oom = fopen("/proc/self/oom_score_adj", "w");
    if (oom) { fputs("1000", oom); fclose(oom); }
    int streaming = strcmp(argv[1], "moonshine") != 0;
    int persistent = !strcmp(argv[1], "zipformer-flux");
    const SherpaOnnxOnlineStream *continuing = NULL;
    const SherpaOnnxOfflineRecognizer *off = NULL;
    const SherpaOnnxOnlineRecognizer *on = NULL;
    if (streaming) {
        SherpaOnnxOnlineRecognizerConfig c = {0};
        c.feat_config.sample_rate = 16000;
        c.feat_config.feature_dim = 80;
        c.model_config.num_threads = threads;
        c.model_config.provider = "cpu";
        c.model_config.tokens = path(argv[2], "tokens.txt");
        c.model_config.transducer.encoder = path(argv[2], "encoder-epoch-99-avg-1.int8.onnx");
        c.model_config.transducer.decoder = path(argv[2], "decoder-epoch-99-avg-1.onnx");
        c.model_config.transducer.joiner = path(argv[2], "joiner-epoch-99-avg-1.int8.onnx");
        c.decoding_method = "greedy_search";
        on = SherpaOnnxCreateOnlineRecognizer(&c);
        if (!on) return 4;
    } else {
        SherpaOnnxOfflineRecognizerConfig c = {0};
        c.feat_config.sample_rate = 16000;
        c.feat_config.feature_dim = 80;
        c.model_config.num_threads = threads;
        c.model_config.provider = "cpu";
        c.model_config.tokens = path(argv[2], "tokens.txt");
        c.model_config.moonshine.preprocessor = path(argv[2], "preprocess.onnx");
        c.model_config.moonshine.encoder = path(argv[2], "encode.int8.onnx");
        c.model_config.moonshine.uncached_decoder = path(argv[2], "uncached_decode.int8.onnx");
        c.model_config.moonshine.cached_decoder = path(argv[2], "cached_decode.int8.onnx");
        c.decoding_method = "greedy_search";
        off = SherpaOnnxCreateOfflineRecognizer(&c);
        if (!off) return 4;
    }
    /* No idle resident process if the caller disappears or stops sending. */
    setvbuf(stdin, NULL, _IONBF, 0);
    puts("{\"ready\":true}");
    fflush(stdout);
    for (;;) {
        struct pollfd fd = {STDIN_FILENO, POLLIN, 0};
        if (poll(&fd, 1, 15000) <= 0) break;
        unsigned char h[4];
        if (fread(h, 1, 4, stdin) != 4) break;
        uint32_t n = (uint32_t)h[0] | (uint32_t)h[1]<<8 | (uint32_t)h[2]<<16 | (uint32_t)h[3]<<24;
        int finish = (n & 0x80000000u) != 0;
        n &= 0x7fffffffu;
        if (!n || n > 16000*8) break;
        unsigned char *raw = malloc(n*2);
        float *samples = malloc((n+8000)*sizeof(float));
        if (!raw || !samples) return 3;
        if (fread(raw, 2, n, stdin) != n) { free(raw); free(samples); break; }
        for (uint32_t i=0; i<n; ++i) samples[i] = (int16_t)((uint16_t)raw[2*i] | (uint16_t)raw[2*i+1]<<8) / 32768.f;
        free(raw);
        double t = now(), u = cpu();
        const char *result = NULL;
        const SherpaOnnxOfflineStream *s = NULL;
        const SherpaOnnxOnlineStream *z = NULL;
        if (streaming) {
            z = persistent && continuing ? continuing : SherpaOnnxCreateOnlineStream(on);
            if (persistent) continuing = z;
            if (!z) return 4;
            /* Feed 100ms steps: encoder state is retained within the utterance. */
            for (uint32_t i=0; i<n; i+=1600) {
                uint32_t k = n-i < 1600 ? n-i : 1600;
                SherpaOnnxOnlineStreamAcceptWaveform(z, 16000, samples+i, k);
                while (SherpaOnnxIsOnlineStreamReady(on, z)) SherpaOnnxDecodeOnlineStream(on, z);
            }
            if (!persistent || finish) {
                memset(samples, 0, 8000*sizeof(float));
                SherpaOnnxOnlineStreamAcceptWaveform(z, 16000, samples, 8000);
                SherpaOnnxOnlineStreamInputFinished(z);
            }
            while (SherpaOnnxIsOnlineStreamReady(on, z)) SherpaOnnxDecodeOnlineStream(on, z);
            result = SherpaOnnxGetOnlineStreamResultAsJson(on, z);
        } else {
            s = SherpaOnnxCreateOfflineStream(off);
            if (!s) return 4;
            SherpaOnnxAcceptWaveformOffline(s, 16000, samples, n);
            SherpaOnnxDecodeOfflineStream(off, s);
            result = SherpaOnnxGetOfflineStreamResultAsJson(s);
        }
        struct rusage r;
        getrusage(RUSAGE_SELF, &r);
        if (!result || strlen(result) > 32768) return 5;
        printf("{\"result\":%s,\"language\":\"en\",\"seconds\":%.6f,\"cpu_s\":%.6f,\"rss_kb\":%ld}\n", result, now()-t, cpu()-u, r.ru_maxrss);
        fflush(stdout);
        if (streaming) {
            SherpaOnnxDestroyOnlineStreamResultJson(result);
            if (!persistent || finish) { SherpaOnnxDestroyOnlineStream(z); continuing = NULL; }
        }
        else { SherpaOnnxDestroyOfflineStreamResultJson(result); SherpaOnnxDestroyOfflineStream(s); }
        free(samples);
    }
    if (continuing) SherpaOnnxDestroyOnlineStream(continuing);
    if (on) SherpaOnnxDestroyOnlineRecognizer(on);
    if (off) SherpaOnnxDestroyOfflineRecognizer(off);
    return 0;
}
