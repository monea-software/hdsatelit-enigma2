# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
obj-m := si2183-tbs.o
si2183-tbs-y := si2183.o
ccflags-y += -I$(KERNEL_SRC)/drivers/media/dvb-core
ccflags-y += -I$(KERNEL_SRC)/drivers/media/dvb/dvb-core

all:
	$(MAKE) -C $(KERNEL_SRC) M=$(CURDIR) modules

modules_install:
	$(MAKE) -C $(KERNEL_SRC) M=$(CURDIR) modules_install

clean:
	$(MAKE) -C $(KERNEL_SRC) M=$(CURDIR) clean
