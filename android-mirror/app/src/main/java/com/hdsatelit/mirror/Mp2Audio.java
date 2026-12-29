/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only */
package com.hdsatelit.mirror;

import android.content.Context;
import android.os.Handler;

import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.audio.AudioProcessor;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.common.util.Util;
import androidx.media3.decoder.CryptoConfig;
import androidx.media3.decoder.DecoderException;
import androidx.media3.decoder.DecoderInputBuffer;
import androidx.media3.decoder.SimpleDecoder;
import androidx.media3.decoder.SimpleDecoderOutputBuffer;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.Renderer;
import androidx.media3.exoplayer.audio.AudioRendererEventListener;
import androidx.media3.exoplayer.audio.AudioSink;
import androidx.media3.exoplayer.audio.DecoderAudioRenderer;
import androidx.media3.exoplayer.audio.DefaultAudioSink;
import androidx.media3.exoplayer.audio.TeeAudioProcessor;
import androidx.media3.exoplayer.mediacodec.MediaCodecSelector;

import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayList;

import javazoom.jl.decoder.Bitstream;
import javazoom.jl.decoder.Decoder;
import javazoom.jl.decoder.Header;
import javazoom.jl.decoder.SampleBuffer;

/** The sound of most television channels is MPEG layer 2, which many Android boxes cannot decode (an S905X3 with Android 9 is silent).
 * Where the television can, it does; where not, JLayer decodes it here, in a few percent of one core. */
@UnstableApi
final class Mp2Audio {
    private Mp2Audio() { }

    static final class Renderers extends DefaultRenderersFactory {
        private final Silence silence;

        Renderers(Context c, Silence s) { super(c); silence = s; }

        @Override protected AudioSink buildAudioSink(Context c, boolean floats, boolean params) {
            return new DefaultAudioSink.Builder(c).setAudioProcessors(new AudioProcessor[] {new TeeAudioProcessor(silence)}).build();
        }

        @Override protected void buildAudioRenderers(Context c, int mode, MediaCodecSelector selector, boolean fallback, AudioSink sink, Handler h, AudioRendererEventListener l, ArrayList<Renderer> out) {
            super.buildAudioRenderers(c, mode, selector, fallback, sink, h, l, out);
            out.add(new Mp2Renderer(h, l, sink));       // last: used only when the ones above cannot
        }
    }

    private static final class Mp2Renderer extends DecoderAudioRenderer<Mp2Decoder> {
        Mp2Renderer(Handler h, AudioRendererEventListener l, AudioSink sink) { super(h, l, sink); }

        @Override public String getName() { return "Mp2Renderer"; }

        @Override protected int supportsFormatInternal(Format f) {
            if (!MimeTypes.AUDIO_MPEG_L2.equals(f.sampleMimeType)) return C.FORMAT_UNSUPPORTED_TYPE;
            return sinkSupportsFormat(pcm(f)) ? C.FORMAT_HANDLED : C.FORMAT_UNSUPPORTED_SUBTYPE;
        }

        @Override protected Mp2Decoder createDecoder(Format f, CryptoConfig crypto) { return new Mp2Decoder(f); }

        @Override protected Format getOutputFormat(Mp2Decoder d) { return pcm(d.format); }
    }

    private static Format pcm(Format f) { return Util.getPcmFormat(C.ENCODING_PCM_16BIT, Math.max(1, f.channelCount), f.sampleRate > 0 ? f.sampleRate : 48000); }

    /** JLayer reads a stream, and its decoder stays tied to the first one it sees: one stream for the whole channel, which ends after every
     * frame and goes on with the next. */
    private static final class Frames extends InputStream {
        private byte[] frame = new byte[0];
        private int at;

        void next(byte[] f) { frame = f; at = 0; }

        @Override public int read() { return at < frame.length ? frame[at++] & 255 : -1; }

        @Override public int read(byte[] b, int from, int n) {
            if (at >= frame.length) return -1;
            n = Math.min(n, frame.length - at);
            System.arraycopy(frame, at, b, from, n);
            at += n;
            return n;
        }
    }

    private static final class Mp2Decoder extends SimpleDecoder<DecoderInputBuffer, SimpleDecoderOutputBuffer, DecoderException> {
        final Format format;
        private final Frames frames = new Frames();
        private Bitstream stream;
        private Decoder decoder;

        Mp2Decoder(Format f) {
            super(new DecoderInputBuffer[16], new SimpleDecoderOutputBuffer[16]);
            format = f;
            setInitialInputBufferSize(4096);
        }

        @Override public String getName() { return "JLayer"; }

        @Override protected DecoderInputBuffer createInputBuffer() { return new DecoderInputBuffer(DecoderInputBuffer.BUFFER_REPLACEMENT_MODE_NORMAL); }

        @Override protected SimpleDecoderOutputBuffer createOutputBuffer() { return new SimpleDecoderOutputBuffer(this::releaseOutputBuffer); }

        @Override protected DecoderException createUnexpectedDecodeException(Throwable e) { return new DecoderException("MPEG layer 2", e); }

        /** One frame in, 1152 samples out. A damaged frame (bad reception) is silence, not the end of the channel. */
        @Override protected DecoderException decode(DecoderInputBuffer in, SimpleDecoderOutputBuffer out, boolean reset) {
            if (reset) stream = null;
            ByteBuffer d = in.data;
            byte[] frame = new byte[d.remaining()];
            d.get(frame);
            int channels = Math.max(1, format.channelCount), count = 1152 * channels;
            short[] samples = null;
            try {
                frames.next(frame);
                if (stream == null) { stream = new Bitstream(frames); decoder = new Decoder(); }
                Header h = stream.readFrame();
                if (h != null) {
                    SampleBuffer s = (SampleBuffer) decoder.decodeFrame(h, stream);
                    stream.closeFrame();
                    if (s.getChannelCount() == channels) { samples = s.getBuffer(); count = s.getBufferLength(); }
                }
            } catch (Exception e) {
                stream = null;
            }
            ByteBuffer o = out.init(in.timeUs, count * 2).order(ByteOrder.nativeOrder());
            for (int i = 0; i < count; i++) o.putShort(samples == null ? 0 : samples[i]);
            o.flip();
            return null;
        }
    }
}
