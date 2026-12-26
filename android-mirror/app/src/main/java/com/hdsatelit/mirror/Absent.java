/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only */
package com.hdsatelit.mirror;

import android.os.SystemClock;

import androidx.media3.common.C;
import androidx.media3.common.DataReader;
import androidx.media3.common.Format;
import androidx.media3.common.ParserException;
import androidx.media3.common.util.ParsableByteArray;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.extractor.Extractor;
import androidx.media3.extractor.ExtractorInput;
import androidx.media3.extractor.ExtractorOutput;
import androidx.media3.extractor.ExtractorsFactory;
import androidx.media3.extractor.PositionHolder;
import androidx.media3.extractor.SeekMap;
import androidx.media3.extractor.TrackOutput;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

/** Right after a change of frequency the stream of the receiver may begin badly, and stays so for as long as it is open (seen on HD Satelit
 * 0.8.2, in every third change); the player then waits for ever. Here each of the three is noticed and got over:
 * - the first table is still the one of the old frequency: the reading begins again from here, on the same connection;
 * - a sound that the table announces is never sent (the second language, Dolby): it is declared as one that nobody can play;
 * - the picture itself does not come (seen once in 100 changes, not explained): an error at once, and the stream is asked for again. */
@UnstableApi
final class Absent implements Extractor {
    private static final int SOUND_MS = 500, PICTURE_MS = 1200;
    private static final Format NOTHING = new Format.Builder().setSampleMimeType("audio/x-absent").build();

    static ExtractorsFactory over(final ExtractorsFactory f) {
        return new ExtractorsFactory() {
            @Override public Extractor[] createExtractors() { return wrapped(f, f.createExtractors()); }
            @Override public Extractor[] createExtractors(android.net.Uri u, java.util.Map<String, List<String>> h) { return wrapped(f, f.createExtractors(u, h)); }
        };
    }

    private static boolean ts(Extractor e) { return e.getUnderlyingImplementation() instanceof androidx.media3.extractor.ts.TsExtractor; }

    private static Extractor[] wrapped(ExtractorsFactory f, Extractor[] l) {
        for (int i = 0; i < l.length; i++) if (ts(l[i])) l[i] = new Absent(f, l[i]);
        return l;
    }

    private final ExtractorsFactory factory;
    private Extractor real;
    private ExtractorOutput output;
    private final List<Track> tracks = new ArrayList<>();
    private long began;                // when this reading began; 0 = not yet
    // the two tables (which channels there are, what this one has) come at most every half second each: one reading must have time for both
    private long tableMs = 1200;
    private long announced;            // when the table was read; 0 = not yet, -1 = nothing to wait for any more

    private Absent(ExtractorsFactory f, Extractor e) {
        factory = f;
        real = e;
    }

    /** passes everything on, and knows what has come */
    private static final class Track implements TrackOutput {
        final TrackOutput to;
        final int type;
        boolean known, any;            // what it is; at least one piece of it

        Track(TrackOutput to, int type) { this.to = to; this.type = type; }

        @Override public void format(Format f) { known = true; to.format(f); }
        @Override public int sampleData(DataReader d, int n, boolean end, int part) throws IOException { any = true; return to.sampleData(d, n, end, part); }
        @Override public void sampleData(ParsableByteArray d, int n, int part) { any |= n > 0; to.sampleData(d, n, part); }
        @Override public void sampleMetadata(long us, int flags, int size, int offset, CryptoData c) { to.sampleMetadata(us, flags, size, offset, c); }
    }

    @Override public void init(final ExtractorOutput o) {
        output = new ExtractorOutput() {
            @Override public TrackOutput track(int id, int type) {
                Track t = new Track(o.track(id, type), type);
                tracks.add(t);
                return t;
            }
            @Override public void endTracks() { announced = SystemClock.elapsedRealtime(); o.endTracks(); }
            @Override public void seekMap(SeekMap m) { o.seekMap(m); }
        };
        real.init(output);
    }

    @Override public int read(ExtractorInput i, PositionHolder p) throws IOException {
        int r = real.read(i, p);
        if (announced < 0) return r;
        long now = SystemClock.elapsedRealtime();
        if (began == 0) began = now;
        if (announced == 0) {
            if (now - began > tableMs) {
                began = now;
                tableMs *= 2;
                for (Extractor e : factory.createExtractors()) if (ts(e)) { real = e; e.init(output); }
                android.util.Log.i("HDSTV", "no table for this channel: read again from here");
            }
            return r;
        }
        boolean picture = false, sound = false, all = true;
        Track video = null;
        for (Track t : tracks) {
            all &= t.known;
            if (t.type == C.TRACK_TYPE_VIDEO) { video = t; picture |= t.known; }
            sound |= t.any && t.type == C.TRACK_TYPE_AUDIO;
        }
        long since = now - announced;
        if (all) announced = -1;
        else if (picture && since > SOUND_MS || video == null && sound && since > 3 * SOUND_MS) {
            boolean waits = false;
            for (Track t : tracks) if (!t.known && t.type != C.TRACK_TYPE_VIDEO) { if (t.any && since < 5 * SOUND_MS) waits = true; else { t.known = true; t.to.format(NOTHING); } }
            if (!waits) announced = -1;
        } else if (video != null && !video.any && sound && since > PICTURE_MS) {
            throw ParserException.createForMalformedContainer("the receiver does not send the picture", null);
        }
        return r;
    }

    @Override public boolean sniff(ExtractorInput i) throws IOException { return real.sniff(i); }
    @Override public void seek(long position, long us) { real.seek(position, us); }
    @Override public void release() { real.release(); }
    @Override public Extractor getUnderlyingImplementation() { return real.getUnderlyingImplementation(); }
}
