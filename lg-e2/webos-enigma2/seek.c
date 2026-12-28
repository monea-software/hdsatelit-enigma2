/* seek.c (webos.so): what the image asks and a television does not give in the same way.
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 * Library loaded before all others, only in the application for LG televisions.
 *
 * A jump in a film lands on a whole picture. The decoder of the television starts a new stream only from a picture that needs no
 * other one, and shows nothing until it has one. Enigma2 asks GStreamer for the exact moment, so the sinks begin in the middle of a group of pictures: here the
 * jump is moved to the last whole picture before that moment.
 *
 * The sinks of Enigma2 say that they take whatever a receiver could decode. The kinds that no LG television has, or not in this way (WMA), are taken out of what they say:
 * then GStreamer decodes them (oldfilm.c). Everything else still goes to the decoder of the television.
 *
 * A higher priority (nice -n -5, for the voice that reads the subtitles) is not allowed to an application: the program runs with the one it has, instead of not running. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>

enum { FLUSH = 1, ACCURATE = 2, KEY_UNIT = 4, SNAP_BEFORE = 32, SNAP_AFTER = 64 };		/* GstSeekFlags */
static int whole(int f) { return f & FLUSH && !(f & (ACCURATE | KEY_UNIT)) ? f | KEY_UNIT | SNAP_BEFORE : f; }

int gst_element_seek(void *element, double rate, int format, int flags, int kind, int64_t start, int until, int64_t stop)
{
	static int (*real)(void *, double, int, int, int, int64_t, int, int64_t);
	if (!real) real = dlsym(RTLD_NEXT, "gst_element_seek");
	return real(element, rate, format, whole(flags), kind, start, until, stop);
}
void *gst_event_new_seek(double rate, int format, int flags, int kind, int64_t start, int until, int64_t stop)
{
	static void *(*real)(double, int, int, int, int64_t, int, int64_t);
	if (!real) real = dlsym(RTLD_NEXT, "gst_event_new_seek");
	return real(rate, format, whole(flags), kind, start, until, stop);
}
int setpriority(int which, unsigned who, int priority)
{
	static int (*real)(int, unsigned, int);
	if (!real) real = dlsym(RTLD_NEXT, "setpriority");
	int r = real(which, who, priority);
	return r && (errno == EACCES || errno == EPERM) ? 0 : r;
}
int nice(int more)
{
	static int (*real)(int);
	if (!real) real = dlsym(RTLD_NEXT, "nice");
	errno = 0;
	int r = real(more);
	if (r == -1 && (errno == EPERM || errno == EACCES)) { errno = 0; r = real(0); }
	return r;
}
#define GST(type, name, ...) static type (*name)(__VA_ARGS__); if (!name) name = dlsym(RTLD_DEFAULT, "gst_" #name)
static void without_old(void *sink, int video)
{
	GST(void *, element_class_get_pad_template, void *, const char *); GST(void *, pad_template_get_caps, void *); GST(void *, mini_object_make_writable, void *);
	GST(unsigned, caps_get_size, const void *); GST(void *, caps_get_structure, const void *, unsigned); GST(const char *, structure_get_name, const void *); GST(void, caps_remove_structure, void *, unsigned);
	GST(void *, caps_from_string, const char *); GST(void, caps_append, void *, void *); GST(void *, pad_template_new, const char *, int, int, void *); GST(void, element_class_add_pad_template, void *, void *);
	void *class = *(void **)sink, *old = element_class_get_pad_template(class, "sink"), *caps;
	if (!old || !(caps = mini_object_make_writable(pad_template_get_caps(old)))) return;
	for (unsigned i = caps_get_size(caps); i--;) {
		const char *n = structure_get_name(caps_get_structure(caps, i));
		if (!strcmp(n, "audio/x-wma") || !strcmp(n, "video/x-msmpeg") || !strcmp(n, "video/x-divx") || !strcmp(n, "video/x-wmv") || !strcmp(n, "video/x-flash-video")) caps_remove_structure(caps, i);
	}
	if (video) caps_append(caps, caps_from_string("video/x-divx, divxversion=(int)[ 4, 5 ]; video/x-wmv, wmvversion=(int)3"));
	element_class_add_pad_template(class, pad_template_new("sink", 2, 0, caps));		/* GST_PAD_SINK, GST_PAD_ALWAYS */
}
void *gst_element_factory_make(const char *factory, const char *name)
{
	static void *(*real)(const char *, const char *); static void (*unref)(void *); static int done[2];
	if (!real) { real = dlsym(RTLD_NEXT, "gst_element_factory_make"); unref = dlsym(RTLD_NEXT, "gst_object_unref"); }
	void *e = real(factory, name);
	int video = factory && !strcmp(factory, "dvbvideosink");
	if (!e || (!video && (!factory || strcmp(factory, "dvbaudiosink"))) || done[video]) return e;
	done[video] = 1; without_old(e, video); unref(e);		/* this one was made with the old description */
	return real(factory, name);
}
