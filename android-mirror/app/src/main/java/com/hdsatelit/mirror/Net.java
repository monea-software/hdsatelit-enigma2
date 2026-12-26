/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only */
package com.hdsatelit.mirror;

import android.util.Base64;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/** Small requests, answered whole. Never on the main thread. */
final class Net {
    static final class Answer {
        int code;
        String text = "";
    }

    private Net() { }

    static String basic(String user, String password) {
        return "Basic " + Base64.encodeToString((user + ":" + password).getBytes(), Base64.NO_WRAP);
    }

    /** @param authorization value of the Authorization header, or null. Throws when nothing answers. */
    static Answer get(String url, int ms, String authorization, int most) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(ms);
        c.setReadTimeout(ms);
        c.setUseCaches(false);
        c.setRequestProperty("User-Agent", "HDSatelitMirror/" + BuildConfig.VERSION_NAME);
        if (authorization != null) c.setRequestProperty("Authorization", authorization);
        Answer a = new Answer();
        try {
            a.code = c.getResponseCode();
            InputStream i = a.code >= 400 ? c.getErrorStream() : c.getInputStream();
            if (i != null) {
                ByteArrayOutputStream o = new ByteArrayOutputStream();
                byte[] b = new byte[16384];
                int n;
                while ((n = i.read(b)) > 0 && o.size() < most) o.write(b, 0, n);
                a.text = o.toString("UTF-8");
            }
            return a;
        } finally {
            c.disconnect();
        }
    }
}
