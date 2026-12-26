/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only */
package com.hdsatelit.mirror;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

/** Every window of this application: the whole screen, nothing seen through it, a title on top, a list that scrolls in the middle and the
 * buttons always at the bottom, inside the 5 % that some televisions cut away. While it is open the arrows cannot leave it: what lies under
 * it cannot take the focus. */
@SuppressLint("ViewConstructor")
final class Sheet extends FrameLayout {
    private final Activity a;
    private final ViewGroup root;
    private final Runnable back;
    private final LinearLayout rows, foot;
    private final TextView title;
    private final List<View> under = new ArrayList<>();
    private EditText last;
    private boolean touched, pressed;

    /** @param back what Back does, after the window is closed */
    private Sheet(Activity a, ViewGroup root, CharSequence name, Runnable back) {
        super(a);
        this.a = a;
        this.root = root;
        this.back = back;
        setBackgroundColor(Ui.BACK);
        setClickable(true);
        int w = a.getResources().getDisplayMetrics().widthPixels, h = a.getResources().getDisplayMetrics().heightPixels;
        setPadding(w * 5 / 100, h * 5 / 100, w * 5 / 100, h * 5 / 100);
        LinearLayout l = new LinearLayout(a);
        l.setOrientation(LinearLayout.VERTICAL);
        title = Ui.bold(Ui.text(a, name, 25, Ui.TEXT));
        title.setPadding(Ui.dp(a, 4), 0, Ui.dp(a, 4), Ui.dp(a, 8));
        l.addView(title);
        ScrollView s = new ScrollView(a);
        rows = new LinearLayout(a);
        rows.setOrientation(LinearLayout.VERTICAL);
        s.addView(rows);
        l.addView(s, new LinearLayout.LayoutParams(-1, 0, 1));
        foot = new LinearLayout(a);
        foot.setPadding(0, Ui.dp(a, 4), 0, 0);
        foot.setTag(this);           // Ui.button gives the focus to the first button of an untagged row; here the lines and the fields come first
        l.addView(foot);
        addView(l, new FrameLayout.LayoutParams(-1, -1));
    }

    static Sheet open(Activity a, ViewGroup root, CharSequence title, Runnable back) {
        Sheet s = new Sheet(a, root, title, back);
        for (int i = 0; i < root.getChildCount(); i++) {
            View v = root.getChildAt(i);
            if (v.getVisibility() == View.VISIBLE && v.hasFocusable()) s.under.add(v);
        }
        root.addView(s, new ViewGroup.LayoutParams(-1, -1));
        for (View v : s.under) v.setVisibility(View.INVISIBLE);
        return s;
    }

    /** A text to be read, with one button that closes it. */
    static Sheet say(Activity a, ViewGroup root, CharSequence title, CharSequence text, Runnable back) {
        Sheet s = open(a, root, title, back).text(text);
        s.foot(a.getString(R.string.back), back);
        return s;
    }

    static boolean isOpen(ViewGroup root) {
        for (int i = 0; root != null && i < root.getChildCount(); i++) if (root.getChildAt(i) instanceof Sheet) return true;
        return false;
    }

    void close() {
        ((InputMethodManager) a.getSystemService(Activity.INPUT_METHOD_SERVICE)).hideSoftInputFromWindow(getWindowToken(), 0);
        root.removeView(this);
        for (View v : under) v.setVisibility(View.VISIBLE);
    }

    void title(CharSequence t) { title.setText(t); }

    int count() { return rows.getChildCount(); }

    Sheet text(CharSequence t) {
        TextView v = Ui.text(a, t, t.length() < 300 ? 22 : 16, Ui.TEXT);       // a message is read from the couch; a license fits on one screen
        v.setLineSpacing(0, 1.12f);
        v.setPadding(Ui.dp(a, 4), 0, Ui.dp(a, 4), Ui.dp(a, 10));
        rows.addView(v);
        return this;
    }

    /** One line to be chosen. Added while the window is open, it changes nothing for who is already on another one. */
    void row(CharSequence big, CharSequence small, CharSequence right, final Runnable f) {
        final LinearLayout r = new LinearLayout(a);
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.setFocusable(true);
        r.setClickable(true);
        r.setBackground(Ui.choice(a, Ui.ROW));
        r.setPadding(Ui.dp(a, 20), Ui.dp(a, 9), Ui.dp(a, 20), Ui.dp(a, 9));
        r.setMinimumHeight(Ui.dp(a, 52));
        LinearLayout c = new LinearLayout(a);
        c.setOrientation(LinearLayout.VERTICAL);
        final TextView n = Ui.bold(Ui.text(a, big, 21, Ui.TEXT)), w = Ui.text(a, small, 15, Ui.SOFT), e = Ui.text(a, right, 15, Ui.SOFT);
        c.addView(n);
        if (small.length() > 0) c.addView(w);
        r.addView(c, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        e.setTextDirection(View.TEXT_DIRECTION_LTR);
        r.addView(e);
        r.setOnFocusChangeListener((v, has) -> {
            n.setTextColor(has ? Ui.ON_CHOSEN : Ui.TEXT);
            w.setTextColor(has ? Ui.ON_CHOSEN : Ui.SOFT);
            e.setTextColor(has ? Ui.ON_CHOSEN : Ui.SOFT);
        });
        r.setOnClickListener(v -> { close(); f.run(); });
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, ViewGroup.LayoutParams.WRAP_CONTENT);
        p.topMargin = rows.getChildCount() == 0 ? 0 : Ui.dp(a, 7);       // none under the last one: the list would take a press for itself there
        boolean first = !touched && !hasRow();
        rows.addView(r, p);
        if (first) r.requestFocus();
    }

    private boolean hasRow() {
        for (int i = 0; i < rows.getChildCount(); i++) if (rows.getChildAt(i).isFocusable()) return true;
        return false;
    }

    /** A button at the bottom, always in sight. */
    void foot(CharSequence name, final Runnable f) {
        android.widget.Button b = Ui.button(a, foot, name, () -> { close(); f.run(); });
        if (foot.getChildCount() == 1 && !hasRow() && last == null) b.requestFocus();
    }

    /** Something to be written; Done on the keyboard of the television is `ok`, without looking for the button. */
    EditText field(int hint, String value, int type, final Runnable ok) {
        EditText e = new EditText(a);
        e.setHint(hint);
        e.setText(value);
        e.setSingleLine(true);
        e.setInputType(type);
        e.setTextSize(21);
        e.setTextColor(Ui.TEXT);
        e.setHintTextColor(Ui.SOFT);
        e.setBackground(Ui.field(a));
        e.setPadding(Ui.dp(a, 16), Ui.dp(a, 10), Ui.dp(a, 16), Ui.dp(a, 10));
        e.setSelection(value.length());
        e.setImeOptions(EditorInfo.IME_ACTION_DONE);
        e.setOnEditorActionListener((v, action, k) -> {
            if (k == null || k.getAction() == KeyEvent.ACTION_DOWN) { close(); ok.run(); }
            return true;
        });
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, ViewGroup.LayoutParams.WRAP_CONTENT);
        p.bottomMargin = Ui.dp(a, 10);
        rows.addView(e, p);
        last = e;
        e.requestFocus();
        e.postDelayed(() -> { if (last == e && e.isAttachedToWindow()) ((InputMethodManager) a.getSystemService(Activity.INPUT_METHOD_SERVICE)).showSoftInput(e, 0); }, 250);
        return e;
    }

    @Override public boolean dispatchKeyEvent(KeyEvent e) {
        touched = true;
        if (e.getKeyCode() != KeyEvent.KEYCODE_BACK) return super.dispatchKeyEvent(e);
        // only a Back pressed here: the one held to open this window is still to be let go
        if (e.getAction() == KeyEvent.ACTION_DOWN && e.getRepeatCount() == 0) pressed = true;
        if (e.getAction() == KeyEvent.ACTION_UP && pressed && !e.isCanceled()) { close(); back.run(); }
        return true;
    }
}
