# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# PCX1112B (cerinta Eduard 11.12 16:44): HD Satelit OS decodeaza pe procesor orice codec (libav cu FFmpeg-ul nostru complet: HEVC 10 biti, AV1, VVC,
# VC-1, TrueHD, DTS, E-AC3 ...) si pe placa video cand exista: VA-API (Intel/AMD) prin pluginul va; fara placa compatibila elementele va nu apar si
# decodebin alege singur decodorul software (rang). Numai pe masina hdspc.
PACKAGECONFIG:append:hdspc = " va"
