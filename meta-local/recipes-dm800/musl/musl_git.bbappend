# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DHD0412A (04.12.2026): Dreambox DM800 cu nucleul 2.6.18. musl (revizia OE c4e1bb3994) are deja rezerve pentru
# apelurile lipsa, dar epoll_create1 si inotify_init1 trec pe apelul vechi numai fara flaguri. Peticul le face sa
# mearga si cu EPOLL_CLOEXEC / IN_CLOEXEC / IN_NONBLOCK, ca pipe2, accept4 si socket din acelasi musl.
# Numai pe dm800 (singura masina cu musl si mips32el-nf), deci feedurile celorlalte modele nu se schimba.
FILESEXTRAPATHS:prepend:dm800 := "${THISDIR}/musl:"
SRC_URI:append:dm800 = " file://0001-hds-nucleu-2.6.18-epoll-inotify-cu-flaguri.patch"
