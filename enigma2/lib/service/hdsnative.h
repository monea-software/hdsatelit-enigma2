/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 */
#ifndef HDS_NATIVE_PLAYBACK_H
#define HDS_NATIVE_PLAYBACK_H
#include <gst/gst.h>
#include <cstring>
#include <string>

namespace hdsnative {
inline GstContext* context(const char* uri) {
    const char* prefix = "http://127.0.0.1:";
    if (!uri || std::strlen(uri) > 180 || !g_str_has_prefix(uri, prefix)) return nullptr;
    const char* port = uri + std::strlen(prefix);
    const char* path = std::strchr(port, '/');
    if (!path || path == port || path - port > 5) return nullptr;
    unsigned number = 0;
    for (const char* c = port; c < path; ++c) {
        if (*c < '0' || *c > '9') return nullptr;
        number = number * 10 + *c - '0';
    }
    if (number == 0 || number > 65535) return nullptr;
    const char* start = "/hds-native/";
    const char* end = "/manifest.mpd";
    const size_t n = std::strlen(start), m = std::strlen(end);
    if (std::strlen(path) != n + 64 + m || std::strncmp(path, start, n)
        || std::strcmp(path + n + 64, end)) return nullptr;
    for (size_t i = n; i < n + 64; ++i)
        if (!g_ascii_isxdigit(path[i])) return nullptr;
    std::string endpoint(uri, static_cast<size_t>(path + n + 64 - uri));
    endpoint += "/license";
    GstContext* result = gst_context_new("hds-native-license", FALSE);
    gst_structure_set(gst_context_writable_structure(result), "endpoint", G_TYPE_STRING, endpoint.c_str(),
        "key-system", G_TYPE_STRING, "com.widevine.alpha", nullptr);
    return result;
}

G_GNUC_BEGIN_IGNORE_DEPRECATIONS
inline GValueArray* factories(GstElement*, GstPad*, GstCaps* caps, gpointer) {
    if (!caps || gst_caps_is_empty(caps)) return g_value_array_new(0);
    const GstStructure* info = gst_caps_get_structure(caps, 0);
    if (std::strcmp(gst_structure_get_name(info), "application/x-cenc")) {
        /* This signal replaces the default factory lookup. Retain the normal
         * ranked, sink-compatible candidates for every unencrypted format. */
        GList* all = gst_element_factory_list_get_elements(GST_ELEMENT_FACTORY_TYPE_DECODABLE, GST_RANK_MARGINAL);
        GList* matched = gst_element_factory_list_filter(all, caps, GST_PAD_SINK, FALSE);
        GValueArray* result = g_value_array_new(g_list_length(matched));
        for (GList* row = matched; row; row = row->next) {
            GValue value = G_VALUE_INIT;
            g_value_init(&value, GST_TYPE_ELEMENT_FACTORY);
            g_value_set_object(&value, row->data);
            g_value_array_append(result, &value);
            g_value_unset(&value);
        }
        gst_plugin_feature_list_free(matched);
        gst_plugin_feature_list_free(all);
        return result;
    }
    const char* system = gst_structure_get_string(info, "protection-system");
    if (!system || (std::strcmp(system, "edef8ba9-79d6-4ace-a3c8-27dcd51d21ed")
        && std::strcmp(system, "e2719d58-a985-b3c9-781a-b030af78d30e"))) return g_value_array_new(0);
    /* Only the explicitly licensed pipeline receives this handler. No registry
     * rank changes and no effect on a normal DVB/IPTV pipeline. */
    GValueArray* result = g_value_array_new(1);
    GstElementFactory* factory = gst_element_factory_find("hdswvdecrypt");
    if (factory) {
        GValue value = G_VALUE_INIT;
        g_value_init(&value, GST_TYPE_ELEMENT_FACTORY);
        g_value_take_object(&value, factory);
        g_value_array_append(result, &value);
        g_value_unset(&value);
    }
    return result;
}
G_GNUC_END_IGNORE_DEPRECATIONS

inline void element(GstElement* pipeline, GstElement* child) {
    GstContext* native = gst_element_get_context(pipeline, "hds-native-license");
    if (!native) return;
    GstElementFactory* factory = gst_element_get_factory(child);
    const char* name = factory ? GST_OBJECT_NAME(factory) : "";
    if (!std::strcmp(name, "hdswvdecrypt")) gst_element_set_context(child, native);
    if ((!std::strcmp(name, "decodebin") || !std::strcmp(name, "uridecodebin")) && !g_object_get_data(G_OBJECT(child), "hds-native-hook")) {
        g_object_set_data(G_OBJECT(child), "hds-native-hook", GINT_TO_POINTER(1));
        g_signal_connect(child, "autoplug-factories", G_CALLBACK(factories), nullptr);
    }
    gst_context_unref(native);
}
} // namespace
#endif
