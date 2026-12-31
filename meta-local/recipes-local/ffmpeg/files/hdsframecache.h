/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: LGPL-2.1-or-later
 * Optional backing for large video planes in the separate software player.
 */
#ifndef AVCODEC_HDSFRAMECACHE_H
#define AVCODEC_HDSFRAMECACHE_H
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>

typedef struct HdsMappedFrame {
    size_t size;
    int fd;
} HdsMappedFrame;

static pthread_mutex_t hds_frame_mutex = PTHREAD_MUTEX_INITIALIZER;
static size_t hds_frame_bytes;

static void hds_frame_release(size_t size)
{
    pthread_mutex_lock(&hds_frame_mutex);
    hds_frame_bytes -= size;
    pthread_mutex_unlock(&hds_frame_mutex);
}

static void hds_frame_free(void *opaque, uint8_t *data)
{
    HdsMappedFrame *frame = opaque;
    munmap(data, frame->size);
    close(frame->fd);
    hds_frame_release(frame->size);
    av_free(frame);
}

static AVBufferRef *hds_frame_alloc(size_t size)
{
    const size_t maximum = 512U * 1024U * 1024U;
    const char *directory;
    char path[4096];
    int fd, length;
    uint8_t *data;
    HdsMappedFrame *frame;
    AVBufferRef *buffer;

    if (size < 1024U * 1024U || !(directory = getenv("HDS_FFMPEG_FRAME_DIR")) || !*directory)
        return av_buffer_allocz(size);
    length = snprintf(path, sizeof(path), "%s/frame-XXXXXX", directory);
    if (length < 0 || (size_t)length >= sizeof(path))
        return NULL;
    pthread_mutex_lock(&hds_frame_mutex);
    if (size > maximum - hds_frame_bytes) {
        pthread_mutex_unlock(&hds_frame_mutex);
        return NULL;
    }
    hds_frame_bytes += size;
    pthread_mutex_unlock(&hds_frame_mutex);

    fd = mkstemp(path);
    if (fd < 0) {
        hds_frame_release(size);
        return NULL;
    }
    /* No file names or decoded pictures survive the process or a forced stop. */
    if (unlink(path) < 0 || ftruncate(fd, (off_t)size) < 0) {
        close(fd);
        unlink(path);
        hds_frame_release(size);
        return NULL;
    }
    fcntl(fd, F_SETFD, FD_CLOEXEC);
    data = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (data == MAP_FAILED) {
        close(fd);
        hds_frame_release(size);
        return NULL;
    }
    frame = av_mallocz(sizeof(*frame));
    if (!frame) {
        munmap(data, size);
        close(fd);
        hds_frame_release(size);
        return NULL;
    }
    frame->size = size;
    frame->fd = fd;
    buffer = av_buffer_create(data, size, hds_frame_free, frame, 0);
    if (!buffer)
        hds_frame_free(frame, data);
    return buffer;
}
#endif
