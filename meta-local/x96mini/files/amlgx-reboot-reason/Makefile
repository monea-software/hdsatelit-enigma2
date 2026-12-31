# SPDX-License-Identifier: GPL-2.0-only
obj-m := amlgx-reboot-reason.o

modules modules_install:
	$(MAKE) -C $(KERNEL_SRC) M=$(CURDIR) $@

clean:
	$(MAKE) -C $(KERNEL_SRC) M=$(CURDIR) clean

.PHONY: modules modules_install clean
