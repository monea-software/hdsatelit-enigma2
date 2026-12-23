# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Plugins request a recording editor and lists for its extensions. The
# editor remains the image's; the lists keep only the extensions' recordings.
from RecordTimer import RecordTimerEntry as _RecordTimerEntry
from Screens.TimerEntry import TimerEntry as RecordTimerEdit


class RecordTimerEntry(_RecordTimerEntry):
	def __init__(self, *args, fixDescription=False, **kwargs):
		# The option is accepted, without an unproven description rewrite rule.
		super().__init__(*args, **kwargs)


# Evidence shows the registration of functions, but not the arguments or the time of
# calling. They are not called until their contract can be verified.
onRecordTimerChannelChange = []
onRecordTimerCreate = []
onRecordTimerSave = []
onRecordTimerSetup = []

__all__ = ["RecordTimerEdit", "RecordTimerEntry", "onRecordTimerChannelChange",
	"onRecordTimerCreate", "onRecordTimerSave", "onRecordTimerSetup"]
