/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only */
package com.hdsatelit.mirror;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;

import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.Player;
import androidx.media3.common.Tracks;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.common.util.Util;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.audio.TeeAudioProcessor;

import java.nio.ByteBuffer;

/** Boxes without a Dolby license often have a decoder for it all the same, which gives only zeros (an X96 mini with Android 7): a picture
 * without sound, and no error anywhere. Here the first seconds of every sound are looked at; when a Dolby one is nothing but zeros, another
 * sound of the channel is taken (most have one in MPEG or AAC too), and remembered for the next channels; when there is none, it is said. */
@UnstableApi
final class Silence implements TeeAudioProcessor.AudioBufferSink {
    interface NoSound { void with(Format f); }

    private static final int MS = 4000;
    private static final String[] PLAIN = {MimeTypes.AUDIO_MPEG_L2, MimeTypes.AUDIO_AAC, MimeTypes.AUDIO_MPEG};

    private final Context context;
    private final NoSound say;
    private final Handler main = new Handler(Looper.getMainLooper());
    private ExoPlayer player;
    private long zeros, enough;
    private boolean known = true;

    Silence(Context c, NoSound say) {
        context = c.getApplicationContext();
        this.say = say;
    }

    private android.content.SharedPreferences kept() { return context.getSharedPreferences("player", Context.MODE_PRIVATE); }

    void of(ExoPlayer p) {
        player = p;
        if (kept().getBoolean("dolby_silent", false)) p.setTrackSelectionParameters(p.getTrackSelectionParameters().buildUpon().setPreferredAudioMimeTypes(PLAIN).build());
    }

    // ------------------------------------------------------------ on the thread of the player: a new sound begins, and its samples
    @Override public void flush(int rate, int channels, int encoding) {
        enough = (long) MS * rate / 1000 * Util.getPcmFrameSize(encoding, channels);
        zeros = 0;
        known = false;
    }

    @Override public void handleBuffer(ByteBuffer b) {
        if (BuildConfig.DEBUG) measure(b);
        if (known) return;
        for (int i = b.position(); i < b.limit(); i++) if (b.get(i) != 0) { known = true; return; }
        zeros += b.remaining();
        if (zeros < enough) return;
        known = true;
        main.post(this::silent);
    }

    private int peak, looked;

    /** in the development build: how loud the decoded sound is, every 2 seconds, for who tests with the television muted */
    private void measure(ByteBuffer b) {
        java.nio.ShortBuffer x = b.duplicate().order(java.nio.ByteOrder.nativeOrder()).asShortBuffer();
        looked += x.remaining();
        while (x.hasRemaining()) peak = Math.max(peak, Math.abs((int) x.get()));
        if (looked < 192000) return;
        android.util.Log.i("HDSTV", String.format(java.util.Locale.ROOT, "decoded sound, peak %.1f dB", peak == 0 ? -96.0 : 20 * Math.log10(peak / 32768.0)));
        peak = looked = 0;
    }

    // ------------------------------------------------------------ on the main thread
    private static boolean dolby(Format f) {
        String m = String.valueOf(f.sampleMimeType);
        return m.equals(MimeTypes.AUDIO_AC3) || m.startsWith(MimeTypes.AUDIO_E_AC3) || m.equals(MimeTypes.AUDIO_AC4) || m.startsWith(MimeTypes.AUDIO_DTS);
    }

    private void silent() {
        if (player == null || player.isReleased() || player.getPlaybackState() != Player.STATE_READY) return;
        Format now = null;
        boolean other = false;
        for (Tracks.Group g : player.getCurrentTracks().getGroups()) {
            if (g.getType() != C.TRACK_TYPE_AUDIO) continue;
            for (int k = 0; k < g.length; k++) {
                if (g.isTrackSelected(k)) now = g.getTrackFormat(k);
                other |= g.isTrackSupported(k) && !dolby(g.getTrackFormat(k));
            }
        }
        if (now == null || !dolby(now)) return;        // a quiet moment of the channel, not a decoder that gives nothing
        android.util.Log.i("HDSTV", "only zeros from " + now.sampleMimeType + (other ? ", another sound is taken" : ", and no other sound"));
        kept().edit().putBoolean("dolby_silent", true).apply();
        if (other) player.setTrackSelectionParameters(player.getTrackSelectionParameters().buildUpon().clearOverridesOfType(C.TRACK_TYPE_AUDIO).setPreferredAudioMimeTypes(PLAIN).build());
        else say.with(now);
    }
}
