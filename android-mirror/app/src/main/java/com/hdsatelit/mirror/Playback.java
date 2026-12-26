/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only */
package com.hdsatelit.mirror;

import android.content.Context;

import androidx.media3.common.AudioAttributes;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.datasource.DefaultDataSource;
import androidx.media3.datasource.DefaultHttpDataSource;
import androidx.media3.datasource.HttpDataSource;
import androidx.media3.exoplayer.DefaultLoadControl;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory;
import androidx.media3.extractor.DefaultExtractorsFactory;
import androidx.media3.extractor.ts.DefaultTsPayloadReaderFactory;

import java.util.Collections;
import java.util.Locale;

/** The player of the picture that lies under the menus of the receiver. */
@UnstableApi
final class Playback {
    /** no byte for so long = the connection is dead */
    private static final int NOTHING_MS = 12000;

    private Playback() { }

    /** @param noSound called when the channel has only a sound this device decodes to nothing */
    static ExoPlayer make(Context c, String authorization, Silence.NoSound noSound) {
        DefaultLoadControl load = new DefaultLoadControl.Builder().setBufferDurationsMs(15000, 50000, 500, 1500).setPrioritizeTimeOverSizeThresholds(true).build();
        // German channels in HD have no IDR pictures: without the first flag they would never start
        DefaultExtractorsFactory ts = new DefaultExtractorsFactory().setTsExtractorFlags(DefaultTsPayloadReaderFactory.FLAG_ALLOW_NON_IDR_KEYFRAMES | DefaultTsPayloadReaderFactory.FLAG_DETECT_ACCESS_UNITS);
        DefaultHttpDataSource.Factory http = new DefaultHttpDataSource.Factory().setUserAgent("HDSatelitMirror/" + BuildConfig.VERSION_NAME).setAllowCrossProtocolRedirects(true)
            .setConnectTimeoutMs(6000).setReadTimeoutMs(NOTHING_MS);
        if (authorization != null) http.setDefaultRequestProperties(Collections.singletonMap("Authorization", authorization));
        Silence silence = new Silence(c, noSound);
        ExoPlayer p = new ExoPlayer.Builder(c, new Mp2Audio.Renderers(c, silence).setEnableDecoderFallback(true))
            .setLoadControl(load).setMediaSourceFactory(new DefaultMediaSourceFactory(new DefaultDataSource.Factory(c, http), Absent.over(ts))).build();
        if (BuildConfig.DEBUG) p.addAnalyticsListener(new androidx.media3.exoplayer.util.EventLogger("HDSTV"));
        p.setAudioAttributes(new AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_MOVIE).build(), true);
        p.setTrackSelectionParameters(p.getTrackSelectionParameters().buildUpon().setPreferredAudioLanguage(Locale.getDefault().getLanguage()).setPreferredTextLanguage(Locale.getDefault().getLanguage())
            .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true).build());
        silence.of(p);
        return p;
    }

    /** the receiver answers that it cannot give this channel now (503): no free tuner, or as many streams as it can send */
    static boolean refused(PlaybackException e) {
        for (Throwable t = e; t != null; t = t.getCause()) if (t instanceof HttpDataSource.InvalidResponseCodeException) return ((HttpDataSource.InvalidResponseCodeException) t).responseCode == 503;
        return false;
    }

    /** the name people know for a sound or a picture */
    static String kind(Format f) {
        String m = String.valueOf(f.sampleMimeType);
        if (m.equals(MimeTypes.AUDIO_MPEG_L2) || m.equals(MimeTypes.AUDIO_MPEG)) return "MPEG";
        if (m.equals(MimeTypes.AUDIO_AC3)) return "Dolby Digital";
        if (m.startsWith(MimeTypes.AUDIO_E_AC3)) return "Dolby Digital Plus";
        if (m.equals(MimeTypes.AUDIO_AAC)) return "AAC";
        return m.replaceFirst("^.*/", "").toUpperCase(Locale.ROOT);
    }
}
