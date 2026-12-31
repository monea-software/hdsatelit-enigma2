/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only */
package com.hdsatelit.mirror;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.net.Uri;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

/** The few pieces all the screens are made of: large, and with the chosen one seen from the couch. */
final class Ui {
    static final int BACK = 0xff0a122c, PANEL = 0xee0f1a38, ROW = 0xff16213f, CHOSEN = 0xffffc845, ON_CHOSEN = 0xff101728, TEXT = Color.WHITE, SOFT = 0xffa9b6d3, LINE = 0xff2a3a66, BLUE = 0xff4c84ff;

    private Ui() { }

    static int dp(Context c, float x) { return Math.round(x * c.getResources().getDisplayMetrics().density); }

    static GradientDrawable box(Context c, int color) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(c, 8));
        return g;
    }

    /** the background of something that can be chosen */
    static StateListDrawable choice(Context c, int color) {
        StateListDrawable s = new StateListDrawable();
        s.addState(new int[] {android.R.attr.state_focused}, box(c, CHOSEN));
        s.addState(new int[] {android.R.attr.state_pressed}, box(c, CHOSEN));
        s.addState(new int[] {}, box(c, color));
        return s;
    }

    /** the background of a place to write in */
    static StateListDrawable field(Context c) {
        GradientDrawable on = box(c, ROW);
        on.setStroke(dp(c, 3), CHOSEN);
        GradientDrawable off = box(c, ROW);
        off.setStroke(dp(c, 1), LINE);
        StateListDrawable s = new StateListDrawable();
        s.addState(new int[] {android.R.attr.state_focused}, on);
        s.addState(new int[] {}, off);
        return s;
    }

    static ColorStateList choiceText(int color) {
        return new ColorStateList(new int[][] {{android.R.attr.state_focused}, {android.R.attr.state_pressed}, {}}, new int[] {ON_CHOSEN, ON_CHOSEN, color});
    }

    static TextView text(Context c, CharSequence s, float size, int color) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(color);
        t.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        return t;
    }

    static TextView bold(TextView t) {
        t.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return t;
    }

    static int width(Activity a, int dp) {
        return Math.min(dp(a, dp), a.getResources().getDisplayMetrics().widthPixels - dp(a, 64));
    }

    static Button button(Activity a, LinearLayout l, CharSequence text, final Runnable f) {
        Button b = new Button(a);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(19);
        b.setStateListAnimator(null);
        b.setBackground(choice(a, ROW));
        b.setTextColor(choiceText(TEXT));
        b.setPadding(dp(a, 16), dp(a, 8), dp(a, 16), dp(a, 8));
        b.setMinHeight(dp(a, 48));
        b.setOnClickListener(v -> f.run());
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(l.getOrientation() == LinearLayout.VERTICAL ? width(a, 560) : ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        p.topMargin = dp(a, 7);
        p.setMarginEnd(l.getOrientation() == LinearLayout.VERTICAL ? 0 : dp(a, 10));
        l.addView(b, p);
        if (l.getTag() == null) { l.setTag(b); b.requestFocus(); }
        return b;
    }

    @SuppressWarnings("deprecation")
    static void fullScreen(View root) {
        root.setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
            | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
    }

    /** Opens a page in the browser of the television; many have none, then the address is shown, to be typed on a phone. */
    static void page(Activity a, ViewGroup root, String url, Runnable back) {
        try {
            a.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        } catch (Exception e) {
            Sheet.say(a, root, a.getString(R.string.app_name), a.getString(R.string.open_on_phone, url), back);
        }
    }
}
