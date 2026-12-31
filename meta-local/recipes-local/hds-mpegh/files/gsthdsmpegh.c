/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: BSD-3-Clause
 */
#include <gst/audio/gstaudiodecoder.h>
#include <mpeghdec/mpeghdecoder.h>
#include <string.h>

#define PACKAGE "hds-mpegh"
#define VERSION "1.0"
#define HDS_TYPE_MPEGH (hds_mpegh_get_type())
typedef struct {
    GstAudioDecoder parent;
    HANDLE_MPEGH_DECODER_CONTEXT handle;
    int rate;
    unsigned pending;
    int32_t samples[3072 * 2];
} HdsMpegh;
typedef struct { GstAudioDecoderClass parent; } HdsMpeghClass;
G_DEFINE_TYPE(HdsMpegh, hds_mpegh, GST_TYPE_AUDIO_DECODER)

static GstStaticPadTemplate sink_template = GST_STATIC_PAD_TEMPLATE("sink",
    GST_PAD_SINK, GST_PAD_ALWAYS, GST_STATIC_CAPS("audio/x-mpeg-h; "
        "audio/x-gst-fourcc-mhm1; audio/x-gst-fourcc-mha1"));
static GstStaticPadTemplate src_template = GST_STATIC_PAD_TEMPLATE("src",
    GST_PAD_SRC, GST_PAD_ALWAYS,
    GST_STATIC_CAPS("audio/x-raw, format=(string)S32LE, layout=(string)interleaved, "
                   "channels=(int)2, rate=(int)[8000,192000]"));

static GstCaps *clock_caps(void)
{
    static gsize caps;
    if (g_once_init_enter(&caps)) {
        GstCaps *value = gst_caps_new_empty_simple("timestamp/x-hds-mpegh");
        g_once_init_leave(&caps, (gsize)value);
    }
    return (GstCaps *)caps;
}

static void close_decoder(HdsMpegh *self)
{
    if (self->handle)
        mpeghdecoder_destroy(self->handle);
    self->handle = NULL;
    self->rate = 0;
    self->pending = 0;
}

static gboolean set_format(GstAudioDecoder *decoder, GstCaps *caps)
{
    HdsMpegh *self = (HdsMpegh *)decoder;
    close_decoder(self);
    /* CICP 2 is stereo. Multichannel output is deliberately not advertised. */
    self->handle = mpeghdecoder_init(2);
    if (!self->handle)
        return FALSE;
    const GstStructure *structure = gst_caps_get_structure(caps, 0);
    const GValue *value = gst_structure_get_value(structure, "codec_data");
    if (value && GST_VALUE_HOLDS_BUFFER(value)) {
        GstMapInfo map;
        GstBuffer *buffer = gst_value_get_buffer(value);
        if (!gst_buffer_map(buffer, &map, GST_MAP_READ)) {
            close_decoder(self);
            return FALSE;
        }
        MPEGH_DECODER_ERROR result = map.size <= G_MAXUINT32 ?
            mpeghdecoder_setMhaConfig(self->handle, map.data, (uint32_t)map.size) :
            MPEGH_DEC_BUFFER_ERROR;
        gst_buffer_unmap(buffer, &map);
        if (result != MPEGH_DEC_OK) {
            close_decoder(self);
            return FALSE;
        }
    }
    return TRUE;
}

static GstFlowReturn pull_samples(GstAudioDecoder *decoder)
{
    HdsMpegh *self = (HdsMpegh *)decoder;
    /* The library queues at most a bounded number of audio frames per input. */
    for (unsigned frame = 0; frame < 64; ++frame) {
        MPEGH_DECODER_OUTPUT_INFO output = {0};
        MPEGH_DECODER_ERROR result = mpeghdecoder_getSamples(self->handle,
            self->samples, G_N_ELEMENTS(self->samples), &output);
        if (result == MPEGH_DEC_FEED_DATA)
            return GST_FLOW_OK;
        if (result != MPEGH_DEC_OK || output.numChannels != 2 ||
            output.numSamplesPerChannel <= 0 || output.numSamplesPerChannel > 3072 ||
            output.sampleRate < 8000 || output.sampleRate > 192000) {
            GST_ELEMENT_ERROR(self, STREAM, DECODE,
                ("MPEG-H audio could not be decoded."), ("decoder result=%d", result));
            return GST_FLOW_ERROR;
        }
        if (self->rate != output.sampleRate) {
            GstAudioInfo info;
            gst_audio_info_init(&info);
            gst_audio_info_set_format(&info, GST_AUDIO_FORMAT_S32LE,
                output.sampleRate, 2, NULL);
            if (!gst_audio_decoder_set_output_format(decoder, &info))
                return GST_FLOW_NOT_NEGOTIATED;
            self->rate = output.sampleRate;
        }
        gsize size = (gsize)output.numSamplesPerChannel * 2 * sizeof(int32_t);
        GstBuffer *buffer = gst_audio_decoder_allocate_output_buffer(decoder, size);
        if (!buffer)
            return GST_FLOW_ERROR;
        gst_buffer_fill(buffer, 0, self->samples, size);
        GstClockTime duration = gst_util_uint64_scale(output.numSamplesPerChannel,
            GST_SECOND, output.sampleRate);
        gst_buffer_add_reference_timestamp_meta(buffer, clock_caps(), output.pts, duration);
        GstFlowReturn flow = gst_audio_decoder_finish_subframe(decoder, buffer);
        if (flow != GST_FLOW_OK)
            return flow;
    }
    GST_ELEMENT_ERROR(self, STREAM, DECODE,
        ("MPEG-H audio could not be decoded."), ("too many output frames"));
    return GST_FLOW_ERROR;
}

static GstFlowReturn handle_frame(GstAudioDecoder *decoder, GstBuffer *buffer)
{
    HdsMpegh *self = (HdsMpegh *)decoder;
    if (!self->handle)
        return GST_FLOW_NOT_NEGOTIATED;
    MPEGH_DECODER_ERROR result;
    if (buffer) {
        self->pending++;
        GstMapInfo map;
        if (!gst_buffer_map(buffer, &map, GST_MAP_READ))
            return GST_FLOW_ERROR;
        GstClockTime pts = GST_BUFFER_PTS_IS_VALID(buffer) ? GST_BUFFER_PTS(buffer) : 0;
        result = map.size <= G_MAXUINT32 ? mpeghdecoder_process(self->handle,
            map.data, (uint32_t)map.size, pts) : MPEGH_DEC_BUFFER_ERROR;
        gst_buffer_unmap(buffer, &map);
    } else
        result = mpeghdecoder_flushAndGet(self->handle);
    if (result != MPEGH_DEC_OK && result != MPEGH_DEC_FEED_DATA) {
        GST_ELEMENT_ERROR(self, STREAM, DECODE,
            ("MPEG-H audio could not be decoded."), ("input result=%d", result));
        return GST_FLOW_ERROR;
    }
    GstFlowReturn flow = pull_samples(decoder);
    if (flow != GST_FLOW_OK)
        return flow;
    /* Retain one input frame while the library buffers delayed output. EOS must
     * still have a pending frame for its final decoded subframes. */
    if (self->pending > (buffer ? 1u : 0u)) {
        self->pending--;
        return gst_audio_decoder_finish_subframe(decoder, NULL);
    }
    return GST_FLOW_OK;
}

static GstFlowReturn pre_push(GstAudioDecoder *decoder, GstBuffer **buffer)
{
    (void)decoder;
    GstReferenceTimestampMeta *meta = gst_buffer_get_reference_timestamp_meta(*buffer, clock_caps());
    if (meta) {
        GST_BUFFER_PTS(*buffer) = meta->timestamp;
        GST_BUFFER_DURATION(*buffer) = meta->duration;
    }
    return GST_FLOW_OK;
}

static void flush_decoder(GstAudioDecoder *decoder, gboolean hard)
{
    (void)hard;
    HdsMpegh *self = (HdsMpegh *)decoder;
    if (self->handle)
        mpeghdecoder_flush(self->handle);
    self->pending = 0;
}

static gboolean stop_decoder(GstAudioDecoder *decoder)
{
    close_decoder((HdsMpegh *)decoder);
    return TRUE;
}

static void finalize(GObject *object)
{
    close_decoder((HdsMpegh *)object);
    G_OBJECT_CLASS(hds_mpegh_parent_class)->finalize(object);
}

static void hds_mpegh_class_init(HdsMpeghClass *klass)
{
    GstElementClass *element = GST_ELEMENT_CLASS(klass);
    gst_element_class_add_static_pad_template(element, &sink_template);
    gst_element_class_add_static_pad_template(element, &src_template);
    gst_element_class_set_static_metadata(element, "HD Satelit MPEG-H audio",
        "Codec/Decoder/Audio", "MPEG-H 3D audio to stereo PCM", "HD Satelit");
    GstAudioDecoderClass *decoder = GST_AUDIO_DECODER_CLASS(klass);
    decoder->set_format = set_format;
    decoder->handle_frame = handle_frame;
    decoder->pre_push = pre_push;
    decoder->flush = flush_decoder;
    decoder->stop = stop_decoder;
    G_OBJECT_CLASS(klass)->finalize = finalize;
}

static void hds_mpegh_init(HdsMpegh *self)
{
    gst_audio_decoder_set_needs_format(GST_AUDIO_DECODER(self), TRUE);
    gst_audio_decoder_set_drainable(GST_AUDIO_DECODER(self), TRUE);
}

static gboolean plugin_init(GstPlugin *plugin)
{
    return gst_element_register(plugin, "hdsmpeghdec", GST_RANK_PRIMARY,
        HDS_TYPE_MPEGH);
}

GST_PLUGIN_DEFINE(GST_VERSION_MAJOR, GST_VERSION_MINOR, hdsmpegh,
    "HD Satelit MPEG-H audio", plugin_init, VERSION, "BSD",
    "HD Satelit", "https://hdsatelit.com")
