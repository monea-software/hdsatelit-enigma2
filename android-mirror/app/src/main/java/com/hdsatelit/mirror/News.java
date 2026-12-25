/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only */
package com.hdsatelit.mirror;

import org.json.JSONObject;

/** Is there a newer version on our site: one small file, read when the application opens. Nothing about this television is sent, and
 * nothing is installed: the person opens the page. No network, or anything that is not that file, means nothing new. */
final class News {
    static final String PAGE = "https://stb.hdsatelit.com/televizor/";
    private static final String FILE = "https://stb.hdsatelit.com/mirror-app.json";

    final String version, page;

    private News(String version, String page) {
        this.version = version;
        this.page = page;
    }

    static News look() {
        try {
            Net.Answer a = Net.get(FILE, 6000, null, 16384);
            if (a.code != 200) return null;
            JSONObject o = new JSONObject(a.text);
            if (o.getInt("versionCode") <= BuildConfig.VERSION_CODE) return null;
            String page = o.optString("page", PAGE);
            return new News(o.getString("versionName"), page.startsWith("https://") ? page : PAGE);
        } catch (Exception e) {
            return null;
        }
    }
}
