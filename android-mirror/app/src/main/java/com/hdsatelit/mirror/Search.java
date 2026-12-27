/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only */
package com.hdsatelit.mirror;

import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/** Finds the Enigma2 receivers of the house: every address of the local network is asked on port 80. No name service, which many routers
 * and televisions do not let through. */
final class Search {
    private Search() { }

    /** The addresses of the networks of this device, its nearest neighbours first; at most 1022 for a network. */
    private static List<String> addresses() {
        Set<String> l = new LinkedHashSet<>();
        try {
            for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!n.isUp() || n.isLoopback() || n.isVirtual()) continue;
                for (InterfaceAddress a : n.getInterfaceAddresses()) {
                    InetAddress ip = a.getAddress();
                    if (!(ip instanceof Inet4Address) || !ip.isSiteLocalAddress()) continue;
                    int bits = Math.max(22, Math.min(30, a.getNetworkPrefixLength()));
                    byte[] b = ip.getAddress();
                    int own = ((b[0] & 255) << 24) | ((b[1] & 255) << 16) | ((b[2] & 255) << 8) | (b[3] & 255);
                    int mask = -1 << (32 - bits), net = own & mask, end = net | ~mask;
                    for (int i = 1; i < end - net; i++) {
                        for (int x : new int[] {own - i, own + i}) {
                            if (x > net && x < end) l.add(((x >> 24) & 255) + "." + ((x >> 16) & 255) + "." + ((x >> 8) & 255) + "." + (x & 255));
                        }
                    }
                }
            }
        } catch (Exception e) {
            // no network now: the list stays empty and the screen says it
        }
        return new ArrayList<>(l);
    }

    interface Found { void one(Receiver r); }

    /** Takes about 5 seconds. The ones with the HD Satelit image first; a receiver with cable and Wi-Fi answers twice and counts once.
     * @param f told of each one when it is found, on a thread of the search; or null */
    static List<Receiver> all(final Found f) {
        final List<Receiver> found = Collections.synchronizedList(new ArrayList<Receiver>());
        ExecutorService threads = Executors.newFixedThreadPool(48);
        for (final String ip : addresses()) {
            threads.execute(() -> {
                if (!Receiver.open(ip, 80, 700)) return;
                Receiver r = Receiver.ask(ip, "", "", 4000);
                if (r == null) return;
                synchronized (found) {
                    for (Receiver x : found) if (!r.mac.isEmpty() && r.mac.equals(x.mac)) return;
                    found.add(r);
                }
                if (f != null) f.one(r);
            });
        }
        threads.shutdown();
        try {
            threads.awaitTermination(25, TimeUnit.SECONDS);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        List<Receiver> l = new ArrayList<>(found);
        Collections.sort(l, (a, b) -> {
            if (a.hdSatelit != b.hdSatelit) return a.hdSatelit ? -1 : 1;
            if (a.locked != b.locked) return a.locked ? 1 : -1;
            return a.address.length() != b.address.length() ? a.address.length() - b.address.length() : a.address.compareTo(b.address);
        });
        return l;
    }
}
