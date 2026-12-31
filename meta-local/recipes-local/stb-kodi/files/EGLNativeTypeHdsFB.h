/* Copyright (C) 2026 HD Satelit. SPDX-License-Identifier: GPL-2.0-only */
#pragma once
#include "EGLNativeType.h"

class CEGLNativeTypeHdsFB : public CEGLNativeType
{
public:
  std::string GetNativeName() const override { return "hdsfb"; }
  bool CheckCompatibility() override;
  void Initialize() override {}
  void Destroy() override {}
  int GetQuirks() override { return EGL_QUIRK_NONE; }
  bool CreateNativeDisplay() override;
  bool CreateNativeWindow() override;
  bool GetNativeDisplay(XBNativeDisplayType** display) const override;
  bool GetNativeWindow(XBNativeWindowType** window) const override;
  bool DestroyNativeWindow() override { return true; }
  bool DestroyNativeDisplay() override { return true; }
  bool GetNativeResolution(RESOLUTION_INFO* res) const override;
  bool SetNativeResolution(const RESOLUTION_INFO& res) override;
  bool ProbeResolutions(std::vector<RESOLUTION_INFO>& modes) override;
  bool GetPreferredResolution(RESOLUTION_INFO* res) const override;
  bool ShowWindow(bool) override { return true; }
};
