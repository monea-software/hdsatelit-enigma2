/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only */
package com.hdsatelit.mirror;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;

import org.json.JSONObject;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** A receiver of the house, through its web interface: /web/about says what it is, /ecran is its screen, port 8001 its stream. */
final class Receiver {
    static final int STREAM_PORT = 8001;

    String address = "", name = "", user = "", password = "";
    /** its image and the version, as it says them ("HD Satelit 0.8.2"); empty when it does not */
    String image = "", mac = "";
    boolean hdSatelit;
    /** it has the page /ecran, its own screen in a browser */
    boolean hasScreen;
    /** it asked for a user and a password */
    boolean locked;

    /** may be one this application is made for; one with a password has not said yet */
    boolean ours() { return hdSatelit || locked; }

    String authorization() { return user.isEmpty() && password.isEmpty() ? null : Net.basic(user, password); }

    String title() { return (name.isEmpty() ? "" : name + "  ·  ") + (image.isEmpty() ? "" : image + "  ·  ") + address; }

    // ------------------------------------------------------------ the one used last time
    private static SharedPreferences kept(Context c) { return c.getSharedPreferences("receiver", Context.MODE_PRIVATE); }

    static Receiver last(Context c) {
        SharedPreferences p = kept(c);
        if (p.getString("address", null) == null) return null;
        Receiver r = new Receiver();
        r.address = p.getString("address", "");
        r.name = p.getString("name", "");
        r.image = p.getString("image", "");
        r.mac = p.getString("mac", "");
        r.user = p.getString("user", "");
        r.password = p.getString("password", "");
        return r;
    }

    void keep(Context c) {
        kept(c).edit().putString("address", address).putString("name", name).putString("image", image).putString("mac", mac).putString("user", user).putString("password", password).apply();
    }

    // ------------------------------------------------------------ what it is
    /** What answers at an address. @return null when it is not an Enigma2 receiver with a web interface */
    static Receiver ask(String address, String user, String password, int ms) {
        Receiver r = new Receiver();
        r.address = address;
        r.user = user;
        r.password = password;
        try {
            Net.Answer a = Net.get("http://" + address + "/web/about", ms, r.authorization(), 262144);
            if (a.code == 401) {
                // anything may ask for a password; only an Enigma2 receiver also has the port of the streams
                if (!open(host(address), STREAM_PORT, 1000)) return null;
                r.locked = true;
                return r;
            }
            if (a.code != 200 || !a.text.contains("<e2about")) return null;
            r.name = between(a.text, "<e2model>", "</e2model>");
            r.hdSatelit = a.text.contains(">HDSatelit<");
            if (r.hdSatelit) r.image = ("HD Satelit " + between(a.text, "<e2imageversion>", "</e2imageversion>").replaceFirst("\\s.*$", "")).trim();
            r.mac = between(a.text, "<e2lanmac>", "</e2lanmac>").toUpperCase(Locale.ROOT);
            if (r.hdSatelit) {
                Net.Answer s = Net.get("http://" + address + "/ecran/ecran.js", ms, r.authorization(), 4096);
                r.hasScreen = s.code == 200 && s.text.contains("/ecran");
            }
            return r;
        } catch (Exception e) {
            return null;
        }
    }

    static boolean open(String host, int port, int ms) {
        try (Socket s = new Socket()) {
            s.connect(new InetSocketAddress(host, port), ms);
            return true;
        } catch (IOException e) {
            return false;
        }
    }

    static String host(String address) {
        int i = address.lastIndexOf(':');
        return i > 0 && address.indexOf(':') == i ? address.substring(0, i) : address;
    }

    private static String between(String t, String a, String b) {
        int i = t.indexOf(a), j = i < 0 ? -1 : t.indexOf(b, i);
        return j < 0 ? "" : android.text.Html.fromHtml(t.substring(i + a.length(), j)).toString().trim();
    }

    // ------------------------------------------------------------ what it is doing
    static final class State {
        /** it is on the frequency of the channel asked about, so the channel needs no tuner of its own */
        boolean same;
        /** the quality of its signal in percentages; -1 = not said */
        int signal = -1;

        @Override public String toString() { return (same ? "same frequency" : "another frequency") + ", signal " + signal; }
    }

    State state(String ref) {
        State s = new State();
        try {
            s.same = frequency(new JSONObject(read("/api/statusinfo")).optString("currservice_serviceref", "")).equals(frequency(ref));
            Matcher m = Pattern.compile("(\\d+)").matcher(between(read("/web/signal"), "<e2snr>", "</e2snr>"));
            if (m.find()) s.signal = Integer.parseInt(m.group(1));
        } catch (Exception e) {
            // it does not answer, or not like this: nothing is said about it
        }
        return s;
    }

    private String read(String path) throws IOException { return Net.get("http://" + address + path, 5000, authorization(), 1 << 20).text; }

    /** the stream, the network and the place on the sky, or on the cable */
    private static String frequency(String ref) {
        String[] f = ref.split(":", -1);
        return f.length < 7 ? ref : f[4] + ":" + f[5] + ":" + f[6];
    }

    // ------------------------------------------------------------ its stream
    /** An address of its own inside a reference: 4097:0:1:0:0:0:0:0:0:0:http%3a//server/stream:Name, or null. */
    static String addressIn(String ref) {
        String[] f = ref.split(":", -1);
        return f.length > 10 && f[10].toLowerCase(Locale.ROOT).contains("%3a//") ? Uri.decode(f[10]) : null;
    }

    String stream(String ref) {
        String own = addressIn(ref);
        return own != null ? own : "http://" + host(address) + ":" + STREAM_PORT + "/" + Uri.encode(ref, ":");
    }
}
