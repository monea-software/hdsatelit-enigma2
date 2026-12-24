/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only */
#ifndef HDS_PUBLIC_HTML_H
#define HDS_PUBLIC_HTML_H
#include <libsoup/soup.h>
#include <string.h>

typedef void (*HdsPublicHtmlReady)(const char *html, gpointer user);
typedef struct {
    SoupSession *session;
    SoupMessage *message;
    GInputStream *input;
    GCancellable *cancel;
    GByteArray *body;
    guint deadline;
    HdsPublicHtmlReady ready;
    gpointer user;
} HdsPublicHtml;

#define HDS_PUBLIC_HTML_LIMIT (2u * 1024u * 1024u)

static void hds_public_html_finish(HdsPublicHtml *s, gboolean good)
{
    if (s->deadline)
        g_source_remove(s->deadline);
    s->ready(good ? (const char *)s->body->data : NULL, s->user);
    if (s->input) {
        g_input_stream_close(s->input, NULL, NULL);
        g_object_unref(s->input);
    }
    g_byte_array_unref(s->body);
    g_object_unref(s->cancel);
    g_object_unref(s->message);
    g_object_unref(s->session);
    g_free(s);
}

static gboolean hds_public_html_deadline(gpointer data)
{
    HdsPublicHtml *s = data;
    s->deadline = 0;
    g_cancellable_cancel(s->cancel);
    return G_SOURCE_REMOVE;
}

static void hds_public_html_read(HdsPublicHtml *s);

static void hds_public_html_chunk(GObject *input, GAsyncResult *result, gpointer data)
{
    HdsPublicHtml *s = data;
    GError *error = NULL;
    GBytes *chunk = g_input_stream_read_bytes_finish(G_INPUT_STREAM(input), result, &error);
    if (!chunk) {
        g_clear_error(&error);
        hds_public_html_finish(s, FALSE);
        return;
    }
    gsize size = 0;
    const guint8 *bytes = g_bytes_get_data(chunk, &size);
    if (size > HDS_PUBLIC_HTML_LIMIT - s->body->len) {
        g_bytes_unref(chunk);
        hds_public_html_finish(s, FALSE);
        return;
    }
    if (size)
        g_byte_array_append(s->body, bytes, (guint)size);
    g_bytes_unref(chunk);
    if (!size) {
        gboolean valid = s->body->len && !memchr(s->body->data, 0, s->body->len)
            && g_utf8_validate((const char *)s->body->data, s->body->len, NULL);
        g_byte_array_append(s->body, (const guint8 *)"", 1);
        hds_public_html_finish(s, valid);
        return;
    }
    hds_public_html_read(s);
}

static void hds_public_html_read(HdsPublicHtml *s)
{
    g_input_stream_read_bytes_async(s->input, 16384, G_PRIORITY_DEFAULT, s->cancel,
        hds_public_html_chunk, s);
}

static void hds_public_html_sent(GObject *session, GAsyncResult *result, gpointer data)
{
    HdsPublicHtml *s = data;
    GError *error = NULL;
    s->input = soup_session_send_finish(SOUP_SESSION(session), result, &error);
    if (!s->input) {
        g_clear_error(&error);
        hds_public_html_finish(s, FALSE);
        return;
    }
    SoupMessageHeaders *headers = soup_message_get_response_headers(s->message);
    const char *mime = soup_message_headers_get_content_type(headers, NULL);
    goffset length = soup_message_headers_get_content_length(headers);
    gboolean html = mime && (!g_ascii_strcasecmp(mime, "text/html")
        || !g_ascii_strcasecmp(mime, "application/xhtml+xml")
        || !g_ascii_strcasecmp(mime, "application/vnd.hbbtv.xhtml+xml"));
    if (soup_message_get_status(s->message) != 200 || !html || length > HDS_PUBLIC_HTML_LIMIT) {
        hds_public_html_finish(s, FALSE);
        return;
    }
    hds_public_html_read(s);
}

/* The caller chooses a fixed public URI. No redirects, authentication or cookies are copied. */
static void hds_public_html_fetch(const char *uri, GCancellable *cancel, guint timeout_ms,
    HdsPublicHtmlReady ready, gpointer user)
{
    HdsPublicHtml *s = g_new0(HdsPublicHtml, 1);
    GProxyResolver *direct = g_simple_proxy_resolver_new(NULL, NULL);
    s->session = soup_session_new_with_options("proxy-resolver", direct,
        "user-agent", "HbbTV/1.2.1", NULL);
    g_object_unref(direct);
    s->message = soup_message_new("GET", uri);
    s->cancel = g_object_ref(cancel);
    s->body = g_byte_array_new();
    s->ready = ready;
    s->user = user;
    if (!s->message) {
        ready(NULL, user);
        g_byte_array_unref(s->body);
        g_object_unref(s->cancel);
        g_object_unref(s->session);
        g_free(s);
        return;
    }
    soup_message_set_flags(s->message, SOUP_MESSAGE_NO_REDIRECT);
    s->deadline = g_timeout_add(timeout_ms, hds_public_html_deadline, s);
    soup_session_send_async(s->session, s->message, G_PRIORITY_DEFAULT, s->cancel,
        hds_public_html_sent, s);
}
#endif
