/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 * Native license sessions. No commercial module, account or key is bundled.
 */
#include "hdswvlicense.h"
#include <gio/gio.h>
#include <algorithm>
#include <condition_variable>
#include <cstring>
#include <deque>
#include <memory>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <vector>

namespace {
struct Job {
    OpenCDMSession* session = nullptr;
    std::vector<guint8> bytes;
    bool init = false;
    unsigned generation = 0;
    uint64_t serial = 0;
};

struct State {
    OpenCDMSystem* system = nullptr;
    std::string endpoint, host, key_system;
    GSocketAddress* address = nullptr;
    GCancellable* cancel = g_cancellable_new();
    std::mutex mutex;
    std::condition_variable changed;
    std::deque<Job> jobs;
    std::set<std::string> seen;
    std::map<OpenCDMSession*, std::deque<Job>> challenges;
    std::map<OpenCDMSession*, unsigned> active;
    std::set<OpenCDMSession*> complete;
    std::vector<OpenCDMSession*> sessions;
    bool stopping = false;
    unsigned generation = 0;
    uint64_t serial = 0;
    unsigned pending = 0;
    ~State() {
        for (auto* session : sessions) {
            opencdm_session_close(session);
            opencdm_destruct_session(session);
        }
        if (system) opencdm_destruct_system(system);
        if (address) g_object_unref(address);
        g_object_unref(cancel);
    }
};

/* The endpoint is deliberately narrower than a general URL parser. Redirects,
 * DNS and external addresses never enter this transport. */
bool endpoint(const char* uri, State& state) {
    if (!uri || std::strlen(uri) > 160 || !g_str_has_prefix(uri, "http://127.0.0.1:")) return false;
    const char* start = uri + std::strlen("http://127.0.0.1:");
    char* end = nullptr;
    unsigned long port = std::strtoul(start, &end, 10);
    if (!end || end == start || port == 0 || port > 65535 || *end != '/') return false;
    for (const char* digit = start; digit < end; ++digit) if (*digit < '0' || *digit > '9') return false;
    std::string path(end);
    const std::string prefix = "/hds-native/", suffix = "/license";
    if (path.size() != prefix.size() + 64 + suffix.size() || path.compare(0, prefix.size(), prefix)
        || path.compare(path.size() - suffix.size(), suffix.size(), suffix)) return false;
    for (size_t i = prefix.size(); i < prefix.size() + 64; ++i)
        if (!g_ascii_isxdigit(path[i])) return false;
    GInetAddress* ip = g_inet_address_new_from_string("127.0.0.1");
    state.address = g_inet_socket_address_new(ip, static_cast<guint16>(port));
    g_object_unref(ip);
    state.endpoint = path;
    state.host = "127.0.0.1:" + std::to_string(port);
    return true;
}

bool exchange(State& state, const Job& job, GCancellable* cancel, std::vector<guint8>& body) {
    GSocketClient* client = g_socket_client_new();
    g_socket_client_set_timeout(client, 8);
    g_socket_client_set_enable_proxy(client, FALSE);
    GSocketConnection* connection = g_socket_client_connect(client, G_SOCKET_CONNECTABLE(state.address), cancel, nullptr);
    g_object_unref(client);
    if (!connection) return false;
    const std::string header = "POST " + state.endpoint + " HTTP/1.1\r\nHost: " + state.host + "\r\n"
        "Content-Type: application/octet-stream\r\nConnection: close\r\nContent-Length: "
        + std::to_string(job.bytes.size()) + "\r\n\r\n";
    GOutputStream* output = g_io_stream_get_output_stream(G_IO_STREAM(connection));
    gsize written = 0;
    bool ok = g_output_stream_write_all(output, header.data(), header.size(), &written, cancel, nullptr)
        && g_output_stream_write_all(output, job.bytes.data(), job.bytes.size(), &written, cancel, nullptr);
    GInputStream* input = g_io_stream_get_input_stream(G_IO_STREAM(connection));
    std::string head;
    char byte;
    while (ok && head.size() < 8192 && (head.size() < 4 || head.compare(head.size() - 4, 4, "\r\n\r\n"))) {
        ok = g_input_stream_read(input, &byte, 1, cancel, nullptr) == 1;
        if (ok) head += byte;
    }
    ok = ok && head.size() >= 4 && head.compare(head.size() - 4, 4, "\r\n\r\n") == 0
        && (g_str_has_prefix(head.c_str(), "HTTP/1.1 200 ") || g_str_has_prefix(head.c_str(), "HTTP/1.0 200 "));
    long length = -1;
    bool contentLength = false;
    size_t pos = head.find("\r\n");
    while (ok && pos != std::string::npos && pos + 2 < head.size() - 2) {
        size_t next = head.find("\r\n", pos + 2);
        if (next == std::string::npos) { ok = false; break; }
        std::string line = head.substr(pos + 2, next - pos - 2);
        if (!g_ascii_strncasecmp(line.c_str(), "content-length:", 15)) {
            const char* value = line.c_str() + 15;
            while (*value == ' ' || *value == '\t') ++value;
            char* tail = nullptr;
            length = std::strtol(value, &tail, 10);
            if (contentLength || tail == value || *tail || length <= 0 || length > 1024 * 1024) ok = false;
            contentLength = true;
        }
        if (!g_ascii_strncasecmp(line.c_str(), "transfer-encoding:", 18)) ok = false;
        pos = next;
    }
    ok = ok && contentLength && length > 0 && length <= 1024 * 1024;
    if (ok) {
        body.resize(static_cast<size_t>(length));
        gsize count = 0;
        ok = g_input_stream_read_all(input, body.data(), body.size(), &count, cancel, nullptr) && count == body.size();
    }
    g_io_stream_close(G_IO_STREAM(connection), nullptr, nullptr);
    g_object_unref(connection);
    if (!ok) body.clear();
    return ok;
}

void challenge(OpenCDMSession* session, void* opaque, const char*, const uint8_t bytes[], uint16_t length) {
    auto& state = *static_cast<State*>(opaque);
    /* OpenCDM prefixes a message type and ':Type:'. Keep the type for the
     * service adapter, including renewal and individualization messages. */
    if (!bytes || length <= 7 || bytes[0] < '0' || bytes[0] > '3'
        || std::memcmp(bytes + 1, ":Type:", 6)) return;
    std::lock_guard<std::mutex> lock(state.mutex);
    if (state.stopping || state.jobs.size() >= 32) return;
    Job job;
    job.session = session;
    job.generation = state.generation;
    job.bytes.assign(bytes, bytes + length);
    auto& previous = state.challenges[session];
    if (!previous.empty() && previous.back().bytes == job.bytes) {
        if (state.active.count(session)) return;
        job = previous.back();
        job.generation = state.generation;
    } else {
        if (state.pending >= 32) return;
        job.serial = ++state.serial;
        previous.push_back(job);
        ++state.pending;
    }
    state.complete.erase(session);
    /* UpdateSession may synchronously request renewal/individualization.
     * Keep each distinct message, including while its predecessor is active. */
    ++state.active[session];
    state.jobs.push_back(std::move(job));
    state.changed.notify_one();
}

void worker(std::shared_ptr<State> state) {
    OpenCDMSessionCallbacks callbacks = {};
    callbacks.process_challenge_callback = challenge;
    while (true) {
        Job job;
        GCancellable* cancel;
        {
            std::unique_lock<std::mutex> lock(state->mutex);
            state->changed.wait(lock, [&] { return state->stopping || !state->jobs.empty(); });
            if (state->stopping) break;
            job = std::move(state->jobs.front());
            state->jobs.pop_front();
            cancel = G_CANCELLABLE(g_object_ref(state->cancel));
        }
        if (job.init) {
            bool current;
            {
                std::lock_guard<std::mutex> lock(state->mutex);
                current = !state->stopping && job.generation == state->generation;
            }
            if (!current) {
                gchar* hash = g_compute_checksum_for_data(G_CHECKSUM_SHA256, job.bytes.data(), job.bytes.size());
                {
                    std::lock_guard<std::mutex> lock(state->mutex);
                    state->seen.erase(hash);
                }
                g_free(hash);
                g_object_unref(cancel);
                continue;
            }
            OpenCDMSession* session = nullptr;
            OpenCDMError result = opencdm_construct_session(state->system, Temporary, "cenc", job.bytes.data(),
                static_cast<uint32_t>(job.bytes.size()), nullptr, 0, &callbacks, state.get(), &session);
            if (result == ERROR_NONE && session) state->sessions.push_back(session);
        } else {
            std::vector<guint8> license;
            OpenCDMError result = ERROR_FAIL;
            if (exchange(*state, job, cancel, license)) {
                bool current;
                {
                    std::lock_guard<std::mutex> lock(state->mutex);
                    current = !state->stopping && job.generation == state->generation;
                }
                if (current)
                    result = opencdm_session_update(job.session, license.data(), static_cast<uint32_t>(license.size()));
            }
            {
                std::lock_guard<std::mutex> lock(state->mutex);
                if (result == ERROR_NONE) {
                    auto& pending = state->challenges[job.session];
                    auto done = std::find_if(pending.begin(), pending.end(), [&](const Job& value) { return value.serial == job.serial; });
                    if (done != pending.end()) {
                        pending.erase(done);
                        --state->pending;
                    }
                    if (pending.empty()) state->complete.insert(job.session);
                }
                if (job.generation == state->generation) {
                    auto pending = state->active.find(job.session);
                    if (pending != state->active.end() && --pending->second == 0) state->active.erase(pending);
                }
            }
        }
        g_object_unref(cancel);
    }
}
} // namespace

typedef struct { GObject parent; std::shared_ptr<State>* state; } HdsLicense;
typedef struct { GObjectClass parent; } HdsLicenseClass;
G_DEFINE_TYPE(HdsLicense, hds_license_object, G_TYPE_OBJECT)

static void finalize(GObject* object) {
    auto* owner = reinterpret_cast<HdsLicense*>(object);
    if (owner->state) {
        auto state = *owner->state;
        {
            std::lock_guard<std::mutex> lock(state->mutex);
            state->stopping = true;
            state->jobs.clear();
            g_cancellable_cancel(state->cancel);
            state->changed.notify_one();
        }
        /* Worker retains the system until any in-flight call has returned.
         * Closing a player never joins an HTTP worker on the UI thread. */
        delete owner->state;
    }
    G_OBJECT_CLASS(hds_license_object_parent_class)->finalize(object);
}
static void hds_license_object_class_init(HdsLicenseClass* klass) { G_OBJECT_CLASS(klass)->finalize = finalize; }
static void hds_license_object_init(HdsLicense* owner) { owner->state = nullptr; }

GObject* hds_license_owner(GstContext* context, OpenCDMSystem** system) {
    if (!gst_context_has_context_type(context, "hds-native-license")) return nullptr;
    const GstStructure* info = gst_context_get_structure(context);
    const char* uri = gst_structure_get_string(info, "endpoint");
    const char* keys = gst_structure_get_string(info, "key-system");
    if (!keys || (std::strcmp(keys, "com.widevine.alpha") && std::strcmp(keys, "org.w3.clearkey"))) return nullptr;
    auto state = std::make_shared<State>();
    if (!endpoint(uri, *state)) return nullptr;
    state->key_system = keys;
    state->system = opencdm_create_system(keys);
    if (!state->system) return nullptr;
    auto* owner = reinterpret_cast<HdsLicense*>(g_object_new(hds_license_object_get_type(), nullptr));
    owner->state = new std::shared_ptr<State>(state);
    auto* argument = new std::shared_ptr<State>(state);
    GThread* thread = g_thread_try_new("hds-license", [](gpointer value) -> gpointer {
        std::unique_ptr<std::shared_ptr<State>> held(static_cast<std::shared_ptr<State>*>(value));
        worker(*held);
        return nullptr;
    }, argument, nullptr);
    if (!thread) {
        delete argument;
        g_object_unref(owner);
        return nullptr;
    }
    g_thread_unref(thread);
    *system = state->system;
    return G_OBJECT(owner);
}

bool hds_license_init(GObject* object, const char* system, GstBuffer* data) {
    if (!object || !G_TYPE_CHECK_INSTANCE_TYPE(object, hds_license_object_get_type()) || !system || !data) return false;
    auto state = *reinterpret_cast<HdsLicense*>(object)->state;
    const char* expected = state->key_system == "org.w3.clearkey" ? "e2719d58-a985-b3c9-781a-b030af78d30e"
        : "edef8ba9-79d6-4ace-a3c8-27dcd51d21ed";
    size_t size = gst_buffer_get_size(data);
    if (g_ascii_strcasecmp(expected, system) || size == 0 || size > 65536) return false;
    Job job;
    job.init = true;
    job.bytes.resize(size);
    if (gst_buffer_extract(data, 0, job.bytes.data(), size) != size) return false;
    gchar* hash = g_compute_checksum_for_data(G_CHECKSUM_SHA256, job.bytes.data(), size);
    std::lock_guard<std::mutex> lock(state->mutex);
    bool ok = !state->stopping && (state->seen.count(hash) || (state->seen.size() < 16 && state->jobs.size() < 32));
    if (ok && !state->seen.count(hash)) {
        state->seen.insert(hash);
        job.generation = state->generation;
        state->jobs.push_back(std::move(job));
        state->changed.notify_one();
    } else if (ok) {
        /* A flush cancels transport, not valid keys. Replay only unfinished
         * challenges, without growing sessions on every seek. */
        for (auto& pending : state->challenges) {
            if (!state->complete.count(pending.first) && !state->active.count(pending.first) && state->jobs.size() < 32) {
                for (const auto& challenge : pending.second) {
                    if (state->jobs.size() >= 32) break;
                    Job retry = challenge;
                    retry.generation = state->generation;
                    ++state->active[pending.first];
                    state->jobs.push_back(std::move(retry));
                }
            }
        }
        state->changed.notify_one();
    }
    g_free(hash);
    return ok;
}

void hds_license_cancel(GObject* object) {
    if (!object || !G_TYPE_CHECK_INSTANCE_TYPE(object, hds_license_object_get_type())) return;
    auto state = *reinterpret_cast<HdsLicense*>(object)->state;
    std::lock_guard<std::mutex> lock(state->mutex);
    ++state->generation;
    for (auto& job : state->jobs) {
        if (job.init) {
            gchar* hash = g_compute_checksum_for_data(G_CHECKSUM_SHA256, job.bytes.data(), job.bytes.size());
            state->seen.erase(hash);
            g_free(hash);
        }
    }
    state->jobs.clear();
    state->active.clear();
    g_cancellable_cancel(state->cancel);
    g_object_unref(state->cancel);
    state->cancel = g_cancellable_new();
}
