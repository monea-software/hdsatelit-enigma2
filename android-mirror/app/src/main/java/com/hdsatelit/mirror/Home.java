/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * The whole application: opened, it shows the screen of the HD Satelit receiver of the house, with its menus, and every key of the remote
 * control goes to it. The receiver is found once and remembered; a choice appears only when there is more than one.
 * The screen is the receiver's page /ecran, whole, in a WebView (browsers of televisions keep the arrows for a pointer of their own, and
 * Menu, Info, Guide, Back). The picture is not the page's: the television plays the receiver's own stream under it, with its own decoder
 * (some boxes cannot play a picture inside a WebView at all, and there the sound of most channels is missing).
 * AGREED WITH THAT PAGE, not to be changed: the words "HDSatelitEcran/" in the user agent, and hdsTasta(code, 1 = pressed, 2 = held,
 * 0 = let go), with the codes of Linux keys; and the names of Video below, with hdsVideoStare(0 = nothing yet, 1 = plays, 2 = does not
 * come, 3 = cannot be shown here). A page older than names() and press() has a band without our buttons; Back leads out anyway. */
package com.hdsatelit.mirror;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.res.Configuration;
import android.graphics.Color;
import android.os.Bundle;
import android.os.SystemClock;
import android.text.InputType;
import android.util.Log;
import android.util.SparseIntArray;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.SurfaceView;
import android.view.View;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.Tracks;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.ExoPlayer;

import org.json.JSONArray;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

@UnstableApi
public final class Home extends Activity {
    private static final String TAG = "HDSTV";
    private static final int REMEMBERED_MS = 10000, LOST_MS = 3000;

    private static final SparseIntArray KEYS = new SparseIntArray();
    static {
        int[][] t = {
            {KeyEvent.KEYCODE_DPAD_UP, 103}, {KeyEvent.KEYCODE_DPAD_DOWN, 108}, {KeyEvent.KEYCODE_DPAD_LEFT, 105}, {KeyEvent.KEYCODE_DPAD_RIGHT, 106},
            {KeyEvent.KEYCODE_DPAD_CENTER, 352}, {KeyEvent.KEYCODE_ENTER, 352}, {KeyEvent.KEYCODE_NUMPAD_ENTER, 352}, {KeyEvent.KEYCODE_BUTTON_A, 352},
            {KeyEvent.KEYCODE_ESCAPE, 174}, {KeyEvent.KEYCODE_BUTTON_B, 174},
            {KeyEvent.KEYCODE_MENU, 139}, {KeyEvent.KEYCODE_SETTINGS, 139}, {KeyEvent.KEYCODE_TV_CONTENTS_MENU, 139},
            {KeyEvent.KEYCODE_INFO, 358}, {KeyEvent.KEYCODE_GUIDE, 365}, {KeyEvent.KEYCODE_TV_TELETEXT, 388}, {KeyEvent.KEYCODE_CAPTIONS, 370},
            {KeyEvent.KEYCODE_CHANNEL_UP, 402}, {KeyEvent.KEYCODE_CHANNEL_DOWN, 403}, {KeyEvent.KEYCODE_PAGE_UP, 402}, {KeyEvent.KEYCODE_PAGE_DOWN, 403},
            {KeyEvent.KEYCODE_LAST_CHANNEL, 412},
            {KeyEvent.KEYCODE_PROG_RED, 398}, {KeyEvent.KEYCODE_PROG_GREEN, 399}, {KeyEvent.KEYCODE_PROG_YELLOW, 400}, {KeyEvent.KEYCODE_PROG_BLUE, 401},
            {KeyEvent.KEYCODE_F1, 398}, {KeyEvent.KEYCODE_F2, 399}, {KeyEvent.KEYCODE_F3, 400}, {KeyEvent.KEYCODE_F4, 401},
            {KeyEvent.KEYCODE_MEDIA_PLAY, 207}, {KeyEvent.KEYCODE_MEDIA_PAUSE, 119}, {KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE, 164}, {KeyEvent.KEYCODE_MEDIA_STOP, 128},
            {KeyEvent.KEYCODE_MEDIA_FAST_FORWARD, 208}, {KeyEvent.KEYCODE_MEDIA_REWIND, 168}, {KeyEvent.KEYCODE_MEDIA_RECORD, 167},
            {KeyEvent.KEYCODE_MEDIA_NEXT, 407}, {KeyEvent.KEYCODE_MEDIA_PREVIOUS, 412},
        };
        for (int[] x : t) KEYS.put(x[0], x[1]);
        KEYS.put(KeyEvent.KEYCODE_0, 11);
        KEYS.put(KeyEvent.KEYCODE_NUMPAD_0, 11);
        for (int i = 1; i <= 9; i++) {
            KEYS.put(KeyEvent.KEYCODE_0 + i, i + 1);
            KEYS.put(KeyEvent.KEYCODE_NUMPAD_0 + i, i + 1);
        }
    }

    private FrameLayout root;
    private WebView web;
    private Receiver receiver;
    private News news;
    private volatile int turn;               // what was asked for before the last step is not wanted any more
    private boolean away, held;

    /** For the tests of the texts, in the development build only: the language of this application alone, from shared_prefs/tests.xml. */
    @Override protected void attachBaseContext(Context c) {
        String l = BuildConfig.DEBUG ? c.getSharedPreferences("tests", MODE_PRIVATE).getString("language", "") : "";
        if (!l.isEmpty()) {
            Configuration f = new Configuration(c.getResources().getConfiguration());
            f.setLocale(new Locale(l));
            f.setLayoutDirection(new Locale(l));
            c = c.createConfigurationContext(f);
        }
        super.attachBaseContext(c);
    }

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        root = new FrameLayout(this);
        root.setBackgroundColor(Ui.BACK);
        setContentView(root);
        new Thread(() -> news = News.look()).start();
        // the address may come with the start, instead of being typed with a remote control (adb, another application)
        String given = getIntent().getStringExtra("address");
        if (given != null) ask(given, "", ""); else begin();
    }

    @Override public void onWindowFocusChanged(boolean has) {
        super.onWindowFocusChanged(has);
        if (has) Ui.fullScreen(root);
    }

    // ------------------------------------------------------------ which receiver
    private void logo(String text) {
        close();
        root.removeAllViews();
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setGravity(Gravity.CENTER);
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.logo);
        logo.setAdjustViewBounds(true);
        logo.setContentDescription(getString(R.string.app_name));
        l.addView(logo, new LinearLayout.LayoutParams(Ui.dp(this, 380), -2));
        ProgressBar p = new ProgressBar(this);
        LinearLayout.LayoutParams q = new LinearLayout.LayoutParams(Ui.dp(this, 44), Ui.dp(this, 44));
        q.topMargin = Ui.dp(this, 34);
        l.addView(p, q);
        TextView t = Ui.text(this, text, 19, Ui.SOFT);
        t.setTextAlignment(View.TEXT_ALIGNMENT_CENTER);
        t.setPadding(Ui.dp(this, 48), Ui.dp(this, 16), Ui.dp(this, 48), 0);
        l.addView(t);
        root.addView(l, new FrameLayout.LayoutParams(-1, -1));
    }

    private boolean old(int mine) { return mine != turn || isFinishing(); }

    /** The receiver of last time; the only one of the house; or a choice. */
    private void begin() {
        final int mine = ++turn;
        final Receiver last = Receiver.last(this);
        logo(last == null ? getString(R.string.searching) : last.title());
        new Thread(() -> {
            final long until = SystemClock.elapsedRealtime() + (last == null ? 0 : REMEMBERED_MS);
            Receiver r = last == null ? null : Receiver.ask(last.address, last.user, last.password, 2500);
            final List<Receiver> all = new ArrayList<>();
            if (r == null) {
                if (last != null) runOnUiThread(() -> { if (!old(mine)) logo(getString(R.string.no_answer, last.title())); });
                all.addAll(Search.all(null));
                // the same one at another address, or one that is only starting now
                if (last != null) for (Receiver x : all) if (!last.mac.isEmpty() && last.mac.equals(x.mac)) r = x;
                while (r == null && last != null && !old(mine) && SystemClock.elapsedRealtime() < until) r = Receiver.ask(last.address, last.user, last.password, 1500);
            }
            final Receiver one = r;
            runOnUiThread(() -> {
                if (old(mine)) return;
                if (one != null) { open(one); return; }
                List<Receiver> ours = new ArrayList<>();
                for (Receiver x : all) if (x.ours()) ours.add(x);
                if (ours.isEmpty()) nothing(!all.isEmpty());
                else if (ours.size() == 1 && last == null) open(ours.get(0));
                else {
                    Sheet s = window(last == null ? getString(R.string.which) : getString(R.string.no_answer_which, last.title()), this::finish);
                    for (Receiver x : ours) add(s, x);
                }
            });
        }).start();
    }

    /** The receivers in a window of their own, with the other ways to one always at the bottom. */
    private Sheet window(String title, Runnable back) {
        Sheet s = Sheet.open(this, root, title, () -> { turn++; back.run(); });
        s.foot(getString(R.string.search_again), this::look);
        s.foot(getString(R.string.type_address), this::type);
        return s;
    }

    private void add(Sheet s, final Receiver r) {
        String big = r.name.isEmpty() ? r.address : r.name;
        s.row(big, r.locked ? getString(R.string.locked) : r.image, r.name.isEmpty() ? "" : r.address, () -> { turn++; open(r); });
    }

    /** All the receivers with our image, as they are found; who already moves in the list stays on the same line. */
    private void look() {
        final int mine = ++turn;
        final Sheet s = window(getString(R.string.searching), this::before);
        // for the tests of a full house: am start ... --ei fake 12
        for (int i = 1; BuildConfig.DEBUG && i <= getIntent().getIntExtra("fake", 0); i++) {
            final Receiver r = new Receiver();
            r.address = "10.0.0." + i;
            r.name = "Receiver " + i;
            r.image = i % 3 == 0 ? "" : "HD Satelit 0.8." + i;
            r.locked = i % 5 == 0;
            root.postDelayed(() -> { if (!old(mine)) add(s, r); }, 700 * i);
        }
        new Thread(() -> {
            final List<Receiver> all = Search.all(r -> { if (r.ours()) runOnUiThread(() -> { if (!old(mine)) add(s, r); }); });
            runOnUiThread(() -> { if (!old(mine)) s.title(getString(s.count() > 0 ? R.string.which : all.isEmpty() ? R.string.none_found : R.string.other_image)); });
        }).start();
    }

    /** One step back from the list: the receiver on the screen, what was said about it, or out. */
    private void before() {
        if (web != null) toTheReceiver(); else if (receiver != null) open(receiver); else finish();
    }

    private void nothing(boolean others) {
        Sheet s = Sheet.open(this, root, getString(R.string.app_name), this::finish).text(getString(others ? R.string.other_image : R.string.none_found));
        s.foot(getString(R.string.search_again), this::begin);
        s.foot(getString(R.string.type_address), this::type);
        s.foot(getString(R.string.leave_name), this::finish);
    }

    private void type() {
        final Runnable no = receiver != null ? this::before : this::look;
        final Sheet s = Sheet.open(this, root, getString(R.string.type_address), no);
        final EditText[] a = new EditText[1];
        final Runnable ok = () -> {
            String t = a[0].getText().toString().trim().replaceFirst("^https?://", "").replaceFirst("/.*$", "");
            if (t.isEmpty()) no.run(); else ask(t, "", "");
        };
        a[0] = s.field(R.string.address_hint, receiver == null ? "" : receiver.address, InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI, ok);
        s.foot(getString(android.R.string.ok), ok);
        s.foot(getString(R.string.back), no);
    }

    private void login(final Receiver r) {
        final Sheet s = Sheet.open(this, root, getString(R.string.asks_password, r.address), this::look);
        final EditText[] f = new EditText[2];
        final Runnable ok = () -> ask(r.address, f[0].getText().toString(), f[1].getText().toString());
        f[0] = s.field(R.string.user, r.user.isEmpty() ? "root" : r.user, InputType.TYPE_CLASS_TEXT, ok);
        f[1] = s.field(R.string.password, r.password, InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD, ok);
        s.foot(getString(android.R.string.ok), ok);
        s.foot(getString(R.string.back), this::look);
    }

    private void ask(final String address, final String user, final String password) {
        final int mine = ++turn;
        logo(address);
        new Thread(() -> {
            final Receiver r = Receiver.ask(address, user, password, 6000);
            runOnUiThread(() -> {
                if (old(mine)) return;
                if (r != null && r.ours()) { open(r); return; }
                Sheet s = Sheet.open(this, root, getString(R.string.app_name), this::begin).text(r != null ? getString(R.string.other_image) : getString(R.string.nobody_there, address));
                s.foot(getString(R.string.type_address), this::type);
                s.foot(getString(R.string.search_again), this::look);
                s.foot(getString(R.string.leave_name), this::finish);
            });
        }).start();
    }

    // ------------------------------------------------------------ its screen
    private void open(Receiver r) {
        if (r.locked) { login(r); return; }
        receiver = r;
        r.keep(this);
        if (r.hasScreen) openScreen(); else withoutScreen(r);
    }

    /** HD Satelit without the part that sends its screen: it is to be updated; as soon as it answers, it opens by itself. */
    private void withoutScreen(final Receiver r) {
        final int mine = ++turn;
        close();
        final Sheet s = Sheet.open(this, root, r.title(), this::finish).text(getString(R.string.update_first));
        s.foot(getString(R.string.try_again), this::begin);
        s.foot(getString(R.string.another_receiver), this::look);
        s.foot(getString(R.string.leave_name), this::finish);
        until(mine, r, s, x -> x.hasScreen);
    }

    private interface Good { boolean is(Receiver r); }

    /** Asks a receiver again and again while a window about it is open; then it is opened. */
    private void until(final int mine, final Receiver r, final Sheet s, final Good good) {
        new Thread(() -> {
            while (!old(mine)) {
                try { Thread.sleep(LOST_MS); } catch (InterruptedException e) { return; }
                final Receiver x = Receiver.ask(r.address, r.user, r.password, 2500);
                if (x == null || !good.is(x)) continue;
                runOnUiThread(() -> { if (!old(mine) && s.isAttachedToWindow()) { s.close(); open(x); } });
                return;
            }
        }).start();
    }

    /** The receiver does not answer any more (it restarts, or it is switched off). */
    private void lost() {
        final int mine = ++turn;
        close();
        final Sheet s = Sheet.open(this, root, receiver.title(), this::finish).text(getString(R.string.lost));
        s.foot(getString(R.string.another_receiver), this::look);
        s.foot(getString(R.string.leave_name), this::finish);
        until(mine, receiver, s, x -> true);
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void openScreen() {
        turn++;
        close();
        root.removeAllViews();
        root.setBackgroundColor(Color.BLACK);
        away = false;
        try {
            web = new WebView(this);
        } catch (Exception e) {
            // a television without WebView, or with it being updated now
            Sheet s = Sheet.open(this, root, getString(R.string.app_name), this::finish).text(getString(R.string.no_webview));
            s.foot(getString(R.string.try_again), this::begin);
            s.foot(getString(R.string.leave_name), this::finish);
            return;
        }
        web.setBackgroundColor(Color.TRANSPARENT);
        web.addJavascriptInterface(new Video(), "hdsVideo");
        web.setFocusable(true);
        web.setVerticalScrollBarEnabled(false);
        web.setHorizontalScrollBarEnabled(false);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setSupportZoom(false);
        s.setUserAgentString(s.getUserAgentString() + " HDSatelitEcran/" + BuildConfig.VERSION_NAME + (television() ? " Android TV" : ""));
        if ((getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0) WebView.setWebContentsDebuggingEnabled(true);
        web.setWebViewClient(new WebViewClient() {
            @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) { if (v == web && r.isForMainFrame()) root.post(Home.this::lost); }
        });
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);        // a film is watched without a key; a question may be left alone
        surface = new SurfaceView(this);
        root.addView(surface, new FrameLayout.LayoutParams(-1, -1));
        shutter = new View(this);
        shutter.setBackgroundColor(Color.BLACK);
        root.addView(shutter, new FrameLayout.LayoutParams(-1, -1));
        root.addView(web, new FrameLayout.LayoutParams(-1, -1));
        note = Ui.text(this, "", 19, Ui.TEXT);
        note.setBackground(Ui.box(this, Ui.PANEL | 0xff000000));
        note.setPadding(Ui.dp(this, 22), Ui.dp(this, 12), Ui.dp(this, 22), Ui.dp(this, 12));
        note.setMaxWidth(Ui.width(this, 760));
        note.setVisibility(View.GONE);
        FrameLayout.LayoutParams q = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        q.bottomMargin = Ui.dp(this, 40);
        root.addView(note, q);
        web.requestFocus();
        String more = getIntent().getStringExtra("query");
        web.loadUrl("http://" + receiver.address + "/ecran" + (more == null ? "" : more));
        firstWords();
    }

    /** The first three times: how one gets out of here; then a newer version, when there is one. */
    private void firstWords() {
        SharedPreferences p = getSharedPreferences("screen", MODE_PRIVATE);
        int n = p.getInt("opened", 0);
        if (n < 3) {
            p.edit().putInt("opened", n + 1).apply();
            say(getString(R.string.screen_hint), 5000);
        } else if (news != null && !news.version.equals(p.getString("said", ""))) {
            p.edit().putString("said", news.version).apply();
            say(getString(R.string.new_version, news.version) + "\n" + news.page, 9000);
        }
    }

    // ------------------------------------------------------------ a line over the picture
    private TextView note;
    private final Runnable quiet = () -> { if (note != null) note.setVisibility(View.GONE); };

    /** @param ms 0 = until something else is said */
    private void say(String text, int ms) {
        if (note == null) return;
        root.removeCallbacks(quiet);
        note.setText(text);
        note.setVisibility(text.isEmpty() ? View.GONE : View.VISIBLE);
        if (ms > 0) root.postDelayed(quiet, ms);
    }

    // ------------------------------------------------------------ the picture
    private SurfaceView surface;
    private View shutter;                   // black, from the moment a channel is asked for until its picture comes
    private ExoPlayer player;
    private String channel = "";
    private int failures;
    private volatile long behind;
    private boolean waits;                  // the line about the channel is on the screen
    private boolean shown;                  // the picture asked for last has come
    private boolean mute;                   // it has a signal and sends nothing: scrambled, or off the air; the receiver writes on its own screen why
    private final Runnable again = () -> { if (web != null && !channel.isEmpty()) start(); };
    private final Runnable nothing = () -> { if (player != null) retry(false); };

    /** What the page asks for; its calls come on a thread of the WebView. */
    private final class Video {
        @JavascriptInterface public void play(final String ref) {
            root.post(() -> {
                if (web == null || ref.equals(channel) && player != null) return;
                if (!ref.equals(channel)) { failures = 0; mute = false; if (waits) { waits = false; say("", 0); } }
                channel = ref;
                shutter.setVisibility(View.VISIBLE);
                start();
            });
        }

        @JavascriptInterface public void stop() { root.post(() -> { channel = ""; stopPlayer(); if (shutter != null) shutter.setVisibility(View.VISIBLE); }); }

        /** Where the receiver has the picture now, in percentages of the screen: the whole of it, or the small window of a list. */
        @JavascriptInterface public void window(final double x, final double y, final double w, final double h) { root.post(() -> place(x, y, w, h)); }

        /** How much the picture is behind the receiver: a subtitle waits as long. */
        @JavascriptInterface public int behind() { return (int) behind; }

        /** Our own buttons, at the end of the page's band (OK held). */
        @JavascriptInterface public String names() {
            JSONArray a = new JSONArray();
            for (int n : new int[] {R.string.another_receiver, R.string.about, R.string.leave_name}) a.put(getString(n));
            return a.toString();
        }

        @JavascriptInterface public void press(final int which) {
            root.post(() -> { if (Sheet.isOpen(root)) return; if (which == 0) look(); else if (which == 1) about(); else finish(); });
        }
    }

    private void place(double x, double y, double w, double h) {
        if (surface == null) return;
        int rw = root.getWidth(), rh = root.getHeight();
        FrameLayout.LayoutParams p = new FrameLayout.LayoutParams((int) Math.round(rw * w / 100), (int) Math.round(rh * h / 100), Gravity.TOP | Gravity.LEFT);
        p.leftMargin = (int) Math.round(rw * x / 100);
        p.topMargin = (int) Math.round(rh * y / 100);
        surface.setLayoutParams(p);
    }

    private void start() {
        stopPlayer();
        shown = false;
        final String own = Receiver.addressIn(channel);
        // a film on the receiver's disk, a disc, an address that a program of the receiver opens (streamlink://...)
        if (own == null ? !channel.startsWith("1:0:") || channel.contains(":/") : !own.matches("(?is)https?://.*")) { tell(3); return; }
        if (!mute) tell(0);
        final long asked = SystemClock.elapsedRealtime();
        player = Playback.make(this, own == null ? receiver.authorization() : null, f -> say(getString(R.string.no_sound_decoder, Playback.kind(f)), 8000));
        player.setVideoSurfaceView(surface);
        player.addListener(new Player.Listener() {
            @Override public void onRenderedFirstFrame() {
                Log.i(TAG, "picture after " + (SystemClock.elapsedRealtime() - asked) + " ms");
                came();
            }
            @Override public void onTracksChanged(Tracks t) { if (!t.isEmpty() && !t.containsType(C.TRACK_TYPE_VIDEO) && t.containsType(C.TRACK_TYPE_AUDIO)) came(); }     // a radio channel
            @Override public void onPlaybackStateChanged(int s) {
                if (s == Player.STATE_ENDED) retry(false);
                // the stream has stopped, though its connection is open: the receiver may have lost its signal
                if (!shown) return;
                root.removeCallbacks(nothing);
                if (s == Player.STATE_BUFFERING) root.postDelayed(nothing, 5000);
            }
            @Override public void onPlayerError(PlaybackException e) { retry(Playback.refused(e)); }
        });
        player.setMediaItem(MediaItem.fromUri(receiver.stream(channel)));
        player.setPlayWhenReady(true);
        player.prepare();
        root.postDelayed(nothing, failures == 0 ? 5000 : 8000);        // a slow box, or a tuner that is only arriving, gets more time the second time
    }

    private void came() {
        failures = 0;
        mute = false;
        shown = true;
        root.removeCallbacks(nothing);
        shutter.setVisibility(View.GONE);
        if (waits) { waits = false; say("", 0); }
        tell(1);
        root.post(measure);
    }

    /** Asked for again by itself, at first at once; from the second time on, the receiver says what is wrong and it is written. */
    private void retry(final boolean refused) {
        stopPlayer();
        shutter.setVisibility(View.VISIBLE);
        // an address on the internet that does not play here, however often it is asked for
        if (!mute) tell(failures >= 3 && Receiver.addressIn(channel) != null ? 3 : 2);
        final String of = channel;
        root.postDelayed(again, failures < 2 ? 250 : failures < 5 ? 1500 : 4000);
        if (++failures < 2) return;
        new Thread(() -> {
            final Receiver.State s = receiver.state(of);
            Log.i(TAG, (refused ? "refused, " : "nothing came, ") + s);
            runOnUiThread(() -> {
                if (!of.equals(channel) || web == null || failures == 0) return;
                if (!refused && s.same && s.signal > 0 && !mute) { mute = true; tell(1); }
                int t = refused && s.same ? R.string.receiver_full : s.same && s.signal == 0 ? R.string.signal_lost : 0;
                if (t != 0) { waits = true; say(getString(t), 0); }
            });
        }).start();
    }

    private final Runnable measure = new Runnable() {
        @Override public void run() {
            if (player == null) return;
            behind = Math.max(0, Math.min(4000, player.getTotalBufferedDuration()));
            root.postDelayed(this, 1000);
        }
    };

    private void stopPlayer() {
        root.removeCallbacks(again);
        root.removeCallbacks(nothing);
        root.removeCallbacks(measure);
        behind = 0;
        if (player != null) { player.release(); player = null; }
    }

    private void tell(int what) { if (web != null) web.evaluateJavascript("window.hdsVideoStare&&hdsVideoStare(" + what + ")", null); }

    private boolean television() { return getPackageManager().hasSystemFeature("android.software.leanback"); }

    private void close() {
        channel = "";
        stopPlayer();
        root.removeCallbacks(quiet);
        waits = false;
        note = null;
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if (web == null) return;
        WebView w = web;
        web = null;
        w.loadUrl("about:blank");
        root.removeView(w);
        w.destroy();
    }

    // ------------------------------------------------------------ the keys
    @Override public boolean dispatchKeyEvent(KeyEvent e) {
        int k = e.getKeyCode();
        if (web == null || Sheet.isOpen(root)) {
            // on the screen with the logo: Back leaves at once
            if (k == KeyEvent.KEYCODE_BACK && !Sheet.isOpen(root)) { if (e.getAction() == KeyEvent.ACTION_UP) finish(); return true; }
            return super.dispatchKeyEvent(e);
        }
        if (k == KeyEvent.KEYCODE_BACK) { back(e); return true; }
        int code = KEYS.get(k, 0);
        if (code == 0) return super.dispatchKeyEvent(e);
        key(code, e.getAction() == KeyEvent.ACTION_UP ? 0 : e.getRepeatCount() > 0 ? 2 : 1);
        return true;
    }

    private long backAt = -9999;
    private String before = "";

    /** Back closes what the receiver has over the picture; with nothing there, or held, it is asked whether to leave. */
    private void back(KeyEvent e) {
        if (e.getAction() == KeyEvent.ACTION_DOWN) {
            if (e.getRepeatCount() == 0) held = false;
            else if (!held && (e.isLongPress() || e.getEventTime() - e.getDownTime() > 700)) { held = true; leave(); }
            return;
        }
        if (held) return;
        final long pause = e.getEventTime() - backAt, now = e.getEventTime();
        backAt = now;
        web.evaluateJavascript(MENUS, n -> {
            if (web == null || isFinishing() || Sheet.isOpen(root)) return;
            // "0" = nothing over the picture. The layer may also hold subtitles, a clock: then a second Back soon after one that has closed
            // nothing asks too. The lower quarter, where the subtitles change, is not compared
            if ("\"0\"".equals(n)) { leave(); return; }
            boolean pair = pause < 2000 && n.length() > 9;
            if (pair && pause >= REDRAWN_MS && !closed(before, n)) { leave(); return; }
            key(174, 1);
            key(174, 0);
            if (pair && pause < REDRAWN_MS) {
                // two quick ones: the receiver has not drawn the first yet (two menus may be closing); it is looked at a moment later
                root.postDelayed(() -> {
                    if (web == null || backAt != now) return;
                    web.evaluateJavascript(MENUS, m -> { if (web != null && backAt == now && m.length() > 9 && !closed(before, m) && !isFinishing() && !Sheet.isOpen(root)) leave(); });
                }, REDRAWN_MS);
            } else before = n;
        });
    }

    private static final int REDRAWN_MS = 800;

    /** are the two copies of the screen different enough for a menu that has gone (more than 3 % of what is compared) */
    private static boolean closed(String a, String b) {
        if (a.length() != b.length()) return true;
        int n = 0;
        for (int i = 0; i < a.length(); i++) if (Math.abs(a.charAt(i) - b.charAt(i)) > 1) n++;
        return n * 100 > a.length() * 3;
    }

    /** What the receiver has over the picture now, in a copy of 48 x 27: "0" = nothing at all; "9" = the band of the page itself; else one
     * letter for each point of the upper three quarters. A WebGL canvas is empty between two drawings, so the last one is made again first. */
    private static final String MENUS = "(function(){var b=document.getElementById('banda'),c=document.querySelector('canvas.ec-strat');if(!c||b&&b.className)return '9';var g=c.getContext('webgl');if(g)g.drawArrays(5,0,4);"
        + "var s=document.createElement('canvas');s.width=48;s.height=27;var x=s.getContext('2d');x.drawImage(c,0,0,48,27);var d=x.getImageData(0,0,48,27).data,n=0,t='';"
        + "for(var i=0;i<d.length;i+=4){if(d[i+3]>8)n++;if(i<4*48*20)t+=String.fromCharCode(65+((d[i]+d[i+1]+d[i+2]+d[i+3])>>6))}return n?t:'0'})()";

    private void key(int code, int phase) {
        if (web != null) web.evaluateJavascript("window.hdsTasta&&hdsTasta(" + code + "," + phase + ")", null);
    }

    private void toTheReceiver() { if (web != null) web.requestFocus(); }

    private void leave() {
        Sheet s = Sheet.open(this, root, getString(R.string.leave_app), this::toTheReceiver);
        s.foot(getString(R.string.leave), this::finish);
        s.foot(getString(R.string.stay), this::toTheReceiver);
        s.foot(getString(R.string.another_receiver), this::look);
        s.foot(getString(R.string.about), this::about);
    }

    /** the libraries inside, as in README.md and LICENSE */
    private static final String LIBRARIES = "AndroidX Media3 1.11.1 (exoplayer, hls, dash, ui)  ·  Apache 2.0\nJLayer 1.0.1  ·  LGPL 2.1",
        SOURCE = "https://github.com/monea-software/hdsatelit-enigma2/tree/main/android-mirror", COPYRIGHT = "Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)";

    /** What it is, its license and where its source is: whole on one screen. */
    private void about() {
        Sheet s = Sheet.open(this, root, getString(R.string.app_name) + " " + BuildConfig.VERSION_NAME, this::toTheReceiver);
        s.text(getString(R.string.about_text) + "\nstb.hdsatelit.com/televizor/\n\n" + getString(R.string.license_text) + "\n\n" + getString(R.string.libraries) + "\n" + LIBRARIES + "\n\n" + getString(R.string.source_code) + "\n" + SOURCE
            + "\n\n" + COPYRIGHT);
        s.foot(getString(R.string.back), this::toTheReceiver);
        final News n = news;
        if (n != null) s.foot(getString(R.string.new_version, n.version), () -> Ui.page(this, root, n.page, this::toTheReceiver));
    }

    // out of sight, the picture stops: the receiver sends to nobody. Opened again, it begins again: never left on something that was wrong
    @Override protected void onStop() {
        super.onStop();
        away = true;
        turn++;
        close();
    }

    @Override protected void onStart() {
        super.onStart();
        if (!away) return;
        away = false;
        root.removeAllViews();
        root.setBackgroundColor(Ui.BACK);
        begin();
    }

    @Override protected void onDestroy() {
        turn++;
        close();
        super.onDestroy();
    }
}
