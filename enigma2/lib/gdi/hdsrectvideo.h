/* Copyright (C) 2026 moneasoftware.com si hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only */
#ifndef HDS_RECT_VIDEO_H
#define HDS_RECT_VIDEO_H
namespace hdsVideo {
struct Rect { int x, y, w, h; };
inline Rect fit(int left, int top, int width, int height, int screenW, int screenH, int videoW, int videoH)
{
 Rect r = {0, 0, screenW, screenH};
 if (width > 0 && height > 0) {
  r.x = left * screenW / 720;
  r.y = top * screenH / 576;
  r.w = (left + width) * screenW / 720 - r.x;
  r.h = (top + height) * screenH / 576 - r.y;
 }
 if (videoW <= 0 || videoH <= 0 || r.w <= 0 || r.h <= 0) return r;
 if ((long long)videoW * r.h > (long long)videoH * r.w) {
  int h = (int)((long long)videoH * r.w / videoW);
  r.y += (r.h - h) / 2; r.h = h;
 } else {
  int w = (int)((long long)videoW * r.h / videoH);
  r.x += (r.w - w) / 2; r.w = w;
 }
 return r;
}
}
#endif
