/* Copyright (C) 2026 HD Satelit. SPDX-License-Identifier: GPL-2.0-only */
#include "EGLNativeTypeHdsFB.h"
#include "hds-kodi-size.h"
#include <EGL/egl.h>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <linux/fb.h>
#include <sys/ioctl.h>
#include <unistd.h>

bool CEGLNativeTypeHdsFB::GetNativeResolution(RESOLUTION_INFO* res) const
{
  if (!res) return false;
  fb_var_screeninfo v{};
  const char* device = std::getenv("HDS_KODI_FB_DEVICE");
  const int fd = open(device ? device : "/dev/fb0", O_RDONLY | O_CLOEXEC);
  if (fd < 0) return false;
  const bool valid = ioctl(fd, FBIOGET_VSCREENINFO, &v) == 0;
  close(fd);
  if (!valid || !v.xres || !v.yres || v.xres > 4096 || v.yres > 2160) return false;
  res->bFullScreen = true;
  res->dwFlags = 0;
  res->fRefreshRate = 60.0f;
  char mode[40]{};
  const int modefd = open("/proc/stb/video/videomode", O_RDONLY | O_CLOEXEC);
  if (modefd >= 0)
  {
    const ssize_t size = read(modefd, mode, sizeof(mode) - 1);
    close(modefd);
    if (size > 0)
    {
      const char* rate = std::strchr(mode, 'p');
      if (!rate) rate = std::strchr(mode, 'i');
      const float value = rate ? std::strtof(rate + 1, nullptr) : 0.0f;
      if (value >= 20.0f && value <= 120.0f) res->fRefreshRate = value;
    }
  }
  unsigned width, height;
  hds_kodi_render_size(v.xres, v.yres, &width, &height);
  res->iWidth = width; res->iScreenWidth = v.xres;
  res->iHeight = height; res->iScreenHeight = v.yres;
  res->fPixelRatio = 1.0f;
  res->iSubtitles = static_cast<int>(height * 0.965f);
  res->Overscan.left = res->Overscan.top = 0;
  res->Overscan.right = width;
  res->Overscan.bottom = height;
  res->strId = std::to_string(width) + "x" + std::to_string(height);
  res->strMode = res->strId;
  return true;
}

bool CEGLNativeTypeHdsFB::CheckCompatibility()
{
  RESOLUTION_INFO res;
  return GetNativeResolution(&res);
}

bool CEGLNativeTypeHdsFB::CreateNativeDisplay()
{
  m_nativeDisplay = EGL_DEFAULT_DISPLAY;
  return true;
}

bool CEGLNativeTypeHdsFB::CreateNativeWindow()
{
  m_nativeWindow = (XBNativeWindowType)0;
  return CheckCompatibility();
}

bool CEGLNativeTypeHdsFB::GetNativeDisplay(XBNativeDisplayType** display) const
{
  if (!display) return false;
  *display = (XBNativeDisplayType*)&m_nativeDisplay;
  return true;
}

bool CEGLNativeTypeHdsFB::GetNativeWindow(XBNativeWindowType** window) const
{
  if (!window) return false;
  *window = (XBNativeWindowType*)&m_nativeWindow;
  return true;
}

bool CEGLNativeTypeHdsFB::SetNativeResolution(const RESOLUTION_INFO& requested)
{
  RESOLUTION_INFO current;
  return GetNativeResolution(&current) && current.iWidth == requested.iWidth &&
         current.iHeight == requested.iHeight;
}

bool CEGLNativeTypeHdsFB::ProbeResolutions(std::vector<RESOLUTION_INFO>& modes)
{
  RESOLUTION_INFO res;
  modes.clear();
  if (!GetNativeResolution(&res)) return false;
  modes.push_back(res);
  return true;
}

bool CEGLNativeTypeHdsFB::GetPreferredResolution(RESOLUTION_INFO* res) const
{
  return GetNativeResolution(res);
}
