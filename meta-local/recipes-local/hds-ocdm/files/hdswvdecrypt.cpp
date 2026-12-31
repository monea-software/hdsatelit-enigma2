/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * Native CENC/CBCS transform. Licensing belongs to the application: it supplies a
 * "hds-opencdm-system" GstContext with "system" (OpenCDMSystem pointer) and
 * "owner" (GObject retaining that system). No account or key is a plugin property.
 * Explicit rank NONE keeps unconfigured pipelines unchanged.
 */
#include <gst/base/gstbasetransform.h>
#include <gst/gstprotection.h>
#include "open_cdm_adapter.h"
#include "hdswvlicense.h"
#include <cstring>

#ifndef PACKAGE
#define PACKAGE "hds-ocdm"
#endif

typedef struct _HdsWvDecrypt {
    GstBaseTransform parent;
    GMutex mutex;
    OpenCDMSystem* system;
    GObject* owner;
    gchar* native_tag;
    gint flushing;
    gint wait_ms;
} HdsWvDecrypt;

typedef struct _HdsWvDecryptClass {
    GstBaseTransformClass parent;
} HdsWvDecryptClass;

G_DEFINE_TYPE(HdsWvDecrypt, hds_wv_decrypt, GST_TYPE_BASE_TRANSFORM)

static const char* const systems[] = {
    "edef8ba9-79d6-4ace-a3c8-27dcd51d21ed", "e2719d58-a985-b3c9-781a-b030af78d30e"
};

static GstStaticPadTemplate sink_template = GST_STATIC_PAD_TEMPLATE("sink", GST_PAD_SINK, GST_PAD_ALWAYS,
    GST_STATIC_CAPS("application/x-cenc, protection-system=(string){ "
        "edef8ba9-79d6-4ace-a3c8-27dcd51d21ed, e2719d58-a985-b3c9-781a-b030af78d30e }"));
static GstStaticPadTemplate src_template = GST_STATIC_PAD_TEMPLATE("src", GST_PAD_SRC, GST_PAD_ALWAYS,
    GST_STATIC_CAPS("video/x-h264; video/x-h265; video/x-vp9; video/x-av1; "
        "audio/mpeg; audio/x-ac3; audio/x-eac3; audio/x-opus"));

enum { PROP_ZERO, PROP_KEY_WAIT_MS };

static void set_context(GstElement* element, GstContext* context)
{
    HdsWvDecrypt* self = reinterpret_cast<HdsWvDecrypt*>(element);
    if (gst_context_has_context_type(context, "hds-native-license")) {
        const GstStructure* info = gst_context_get_structure(context);
        const char* endpoint = gst_structure_get_string(info, "endpoint");
        const char* keys = gst_structure_get_string(info, "key-system");
        gchar* tag = endpoint && keys ? g_strdup_printf("%s|%s", endpoint, keys) : nullptr;
        g_mutex_lock(&self->mutex);
        bool same = tag && self->native_tag && !std::strcmp(tag, self->native_tag);
        g_mutex_unlock(&self->mutex);
        OpenCDMSystem* system = nullptr;
        GObject* owner = same ? nullptr : hds_license_owner(context, &system);
        if (owner) {
            g_mutex_lock(&self->mutex);
            GObject* old = self->owner;
            self->owner = owner;
            self->system = system;
            g_free(self->native_tag);
            self->native_tag = tag;
            tag = nullptr;
            g_mutex_unlock(&self->mutex);
            if (old) g_object_unref(old);
            g_atomic_int_set(&self->wait_ms, 10000);
        }
        g_free(tag);
    }
    if (gst_context_has_context_type(context, "hds-opencdm-system")) {
        gpointer system = nullptr;
        GObject* owner = nullptr;
        const GstStructure* info = gst_context_get_structure(context);
        if (gst_structure_get(info, "system", G_TYPE_POINTER, &system, "owner", G_TYPE_OBJECT, &owner, nullptr) && system && owner) {
            g_mutex_lock(&self->mutex);
            GObject* old = self->owner;
            self->owner = owner;
            self->system = static_cast<OpenCDMSystem*>(system);
            g_mutex_unlock(&self->mutex);
            if (old)
                g_object_unref(old);
        } else if (owner) {
            g_object_unref(owner);
        }
    }
    GST_ELEMENT_CLASS(hds_wv_decrypt_parent_class)->set_context(element, context);
}

static GstCaps* transform_caps(GstBaseTransform* base, GstPadDirection direction, GstCaps* caps, GstCaps* filter)
{
    GstCaps* result = gst_caps_new_empty();
    if (gst_caps_is_any(caps)) {
        gst_caps_unref(result);
        result = gst_pad_get_pad_template_caps(direction == GST_PAD_SINK ? GST_BASE_TRANSFORM_SRC_PAD(base) : GST_BASE_TRANSFORM_SINK_PAD(base));
    } else {
        for (guint i = 0; i < gst_caps_get_size(caps); ++i) {
            const GstStructure* input = gst_caps_get_structure(caps, i);
            if (direction == GST_PAD_SINK) {
                const gchar* original = gst_structure_get_string(input, "original-media-type");
                if (!original) {
                    gst_caps_append(result, gst_static_pad_template_get_caps(&src_template));
                    continue;
                }
                if (!g_str_has_prefix(original, "video/") && !g_str_has_prefix(original, "audio/"))
                    continue;
                GstStructure* output = gst_structure_copy(input);
                gst_structure_set_name(output, original);
                gst_structure_remove_fields(output, "original-media-type", "protection-system", "cipher-mode",
                    "crypt_byte_block", "skip_byte_block", "iv_size", nullptr);
                gst_caps_append_structure(result, output);
            } else {
                const gchar* original = gst_structure_get_name(input);
                for (const char* system : systems) {
                    GstStructure* output = gst_structure_copy(input);
                    gst_structure_set_name(output, "application/x-cenc");
                    gst_structure_set(output, "original-media-type", G_TYPE_STRING, original,
                        "protection-system", G_TYPE_STRING, system, nullptr);
                    gst_caps_append_structure(result, output);
                }
            }
        }
    }
    if (filter) {
        GstCaps* intersected = gst_caps_intersect_full(filter, result, GST_CAPS_INTERSECT_FIRST);
        gst_caps_unref(result);
        result = intersected;
    }
    return result;
}

static gboolean start(GstBaseTransform* base)
{
    HdsWvDecrypt* self = reinterpret_cast<HdsWvDecrypt*>(base);
    g_atomic_int_set(&self->flushing, FALSE);
    g_mutex_lock(&self->mutex);
    const bool missing = !self->system || !self->owner;
    g_mutex_unlock(&self->mutex);
    if (missing)
        gst_element_post_message(GST_ELEMENT(self), gst_message_new_need_context(GST_OBJECT(self), "hds-opencdm-system"));
    return TRUE;
}

static gboolean stop(GstBaseTransform* base)
{
    HdsWvDecrypt* self = reinterpret_cast<HdsWvDecrypt*>(base);
    g_atomic_int_set(&self->flushing, TRUE);
    g_mutex_lock(&self->mutex);
    hds_license_cancel(self->owner);
    g_mutex_unlock(&self->mutex);
    return TRUE;
}

static gboolean sink_event(GstBaseTransform* base, GstEvent* event)
{
    HdsWvDecrypt* self = reinterpret_cast<HdsWvDecrypt*>(base);
    if (GST_EVENT_TYPE(event) == GST_EVENT_FLUSH_START) {
        g_atomic_int_set(&self->flushing, TRUE);
        g_mutex_lock(&self->mutex);
        hds_license_cancel(self->owner);
        g_mutex_unlock(&self->mutex);
    }
    if (GST_EVENT_TYPE(event) == GST_EVENT_FLUSH_STOP)
        g_atomic_int_set(&self->flushing, FALSE);
    if (GST_EVENT_TYPE(event) == GST_EVENT_PROTECTION) {
        const char* system = nullptr;
        GstBuffer* data = nullptr;
        gst_event_parse_protection(event, &system, &data, nullptr);
        g_mutex_lock(&self->mutex);
        GObject* owner = self->owner ? G_OBJECT(g_object_ref(self->owner)) : nullptr;
        g_mutex_unlock(&self->mutex);
        hds_license_init(owner, system, data);
        if (owner) g_object_unref(owner);
    }
    return GST_BASE_TRANSFORM_CLASS(hds_wv_decrypt_parent_class)->sink_event(base, event);
}

static GstFlowReturn transform_ip(GstBaseTransform* base, GstBuffer* buffer)
{
    HdsWvDecrypt* self = reinterpret_cast<HdsWvDecrypt*>(base);
    if (g_atomic_int_get(&self->flushing))
        return GST_FLOW_FLUSHING;
    GstProtectionMeta* meta = gst_buffer_get_protection_meta(buffer);
    if (!meta || !meta->info || gst_buffer_get_size(buffer) > 32 * 1024 * 1024) {
        GST_ELEMENT_ERROR(self, STREAM, DECRYPT, ("Datele DRM ale cadrului lipsesc sau sunt invalide."), (nullptr));
        return GST_FLOW_ERROR;
    }
    gboolean encrypted = TRUE;
    if (gst_structure_get_boolean(meta->info, "encrypted", &encrypted) && !encrypted)
        return gst_buffer_remove_meta(buffer, &meta->meta) ? GST_FLOW_OK : GST_FLOW_ERROR;
    guint subsamples = 0;
    if (gst_structure_get_uint(meta->info, "subsample_count", &subsamples) && subsamples > 65536)
        return GST_FLOW_ERROR;
    const char* scheme = gst_structure_get_string(meta->info, "cipher-mode");
    if (scheme && std::strcmp(scheme, "cenc") && std::strcmp(scheme, "cbcs"))
        return GST_FLOW_ERROR;
    const GValue* value = gst_structure_get_value(meta->info, "kid");
    GstBuffer* kid = value && GST_VALUE_HOLDS_BUFFER(value) ? gst_value_get_buffer(value) : nullptr;
    guint8 key_id[16];
    if (!kid || gst_buffer_get_size(kid) != sizeof(key_id) || gst_buffer_extract(kid, 0, key_id, sizeof(key_id)) != sizeof(key_id))
        return GST_FLOW_ERROR;

    g_mutex_lock(&self->mutex);
    OpenCDMSystem* system = self->system;
    GObject* owner = self->owner ? G_OBJECT(g_object_ref(self->owner)) : nullptr;
    g_mutex_unlock(&self->mutex);
    OpenCDMSession* session = nullptr;
    const gint64 deadline = g_get_monotonic_time() + static_cast<gint64>(g_atomic_int_get(&self->wait_ms)) * 1000;
    while (system && owner && !g_atomic_int_get(&self->flushing)) {
        const gint64 remaining = deadline - g_get_monotonic_time();
        const guint wait = remaining <= 0 ? 0 : static_cast<guint>(MIN(static_cast<gint64>(20), (remaining + 999) / 1000));
        session = opencdm_get_system_session(system, key_id, sizeof(key_id), wait);
        if (session || g_get_monotonic_time() >= deadline)
            break;
    }
    OpenCDMError result = ERROR_INVALID_SESSION;
    if (session) {
        if (!g_atomic_int_get(&self->flushing))
            result = opencdm_gstreamer_session_decrypt_buffer(session, buffer, nullptr);
        opencdm_destruct_session(session);
    }
    if (owner)
        g_object_unref(owner);
    if (g_atomic_int_get(&self->flushing))
        return GST_FLOW_FLUSHING;
    if (result != ERROR_NONE) {
        GST_ELEMENT_ERROR(self, STREAM, DECRYPT, ("Licența DRM a cadrului nu este disponibilă."), ("code=%u", static_cast<unsigned>(result)));
        return GST_FLOW_ERROR;
    }
    return gst_buffer_remove_meta(buffer, &meta->meta) ? GST_FLOW_OK : GST_FLOW_ERROR;
}

static void set_property(GObject* object, guint id, const GValue* value, GParamSpec* pspec)
{
    if (id == PROP_KEY_WAIT_MS)
        g_atomic_int_set(&reinterpret_cast<HdsWvDecrypt*>(object)->wait_ms, g_value_get_uint(value));
    else
        G_OBJECT_WARN_INVALID_PROPERTY_ID(object, id, pspec);
}

static void get_property(GObject* object, guint id, GValue* value, GParamSpec* pspec)
{
    if (id == PROP_KEY_WAIT_MS)
        g_value_set_uint(value, g_atomic_int_get(&reinterpret_cast<HdsWvDecrypt*>(object)->wait_ms));
    else
        G_OBJECT_WARN_INVALID_PROPERTY_ID(object, id, pspec);
}

static void finalize(GObject* object)
{
    HdsWvDecrypt* self = reinterpret_cast<HdsWvDecrypt*>(object);
    if (self->owner)
        g_object_unref(self->owner);
    g_free(self->native_tag);
    g_mutex_clear(&self->mutex);
    G_OBJECT_CLASS(hds_wv_decrypt_parent_class)->finalize(object);
}

static void hds_wv_decrypt_class_init(HdsWvDecryptClass* klass)
{
    GObjectClass* object = G_OBJECT_CLASS(klass);
    GstElementClass* element = GST_ELEMENT_CLASS(klass);
    GstBaseTransformClass* transform = GST_BASE_TRANSFORM_CLASS(klass);
    object->set_property = set_property;
    object->get_property = get_property;
    object->finalize = finalize;
    g_object_class_install_property(object, PROP_KEY_WAIT_MS, g_param_spec_uint("key-wait-ms", "Key wait",
        "Maximum wait on the streaming worker; flush cancels within 20 ms", 0, 10000, 2500,
        static_cast<GParamFlags>(G_PARAM_READWRITE | G_PARAM_STATIC_STRINGS)));
    element->set_context = set_context;
    gst_element_class_set_static_metadata(element, "HD Satelit native CENC decryptor", "Codec/Decryptor",
        "CENC/CBCS through the licensed OpenCDM system of the application", "HD Satelit");
    gst_element_class_add_static_pad_template(element, &sink_template);
    gst_element_class_add_static_pad_template(element, &src_template);
    transform->transform_caps = transform_caps;
    transform->start = start;
    transform->stop = stop;
    transform->sink_event = sink_event;
    transform->transform_ip = transform_ip;
    transform->passthrough_on_same_caps = FALSE;
}

static void hds_wv_decrypt_init(HdsWvDecrypt* self)
{
    g_mutex_init(&self->mutex);
    self->system = nullptr;
    self->owner = nullptr;
    self->native_tag = nullptr;
    g_atomic_int_set(&self->flushing, FALSE);
    g_atomic_int_set(&self->wait_ms, 2500);
    gst_base_transform_set_in_place(GST_BASE_TRANSFORM(self), TRUE);
    gst_base_transform_set_passthrough(GST_BASE_TRANSFORM(self), FALSE);
}

static gboolean plugin_init(GstPlugin* plugin)
{
    return gst_element_register(plugin, "hdswvdecrypt", GST_RANK_NONE, hds_wv_decrypt_get_type());
}

GST_PLUGIN_DEFINE(GST_VERSION_MAJOR, GST_VERSION_MINOR, hdswvdecrypt, "HD Satelit CENC/CBCS decryption",
    plugin_init, "0.1", "GPL", "HD Satelit", "https://github.com/monea-software/hdsatelit-enigma2")
