# hds-usb-ir (GPL-2.0): rc-core, the decoders, iMON and MCE, with the remote tables that the two drivers name.
ifneq ($(KERNELRELEASE),)
# rc-core loads a decoder only when it knows that it was built as a module (rc-core-priv.h)
ccflags-y := -DCONFIG_IR_NEC_DECODER_MODULE=1 -DCONFIG_IR_RC5_DECODER_MODULE=1 -DCONFIG_IR_RC6_DECODER_MODULE=1 -DCONFIG_IR_MCE_KBD_DECODER_MODULE=1
obj-m := rc-core.o ir-nec-decoder.o ir-rc5-decoder.o ir-rc6-decoder.o ir-mce_kbd-decoder.o imon.o mceusb.o
obj-m += keymaps/rc-imon-mce.o keymaps/rc-imon-pad.o keymaps/rc-rc6-mce.o keymaps/rc-tivo.o keymaps/rc-hauppauge.o keymaps/rc-pinnacle-pctv-hd.o
rc-core-y := rc-main.o rc-ir-raw.o
else
modules modules_install clean:
	$(MAKE) -C $(KERNEL_SRC) M=$(CURDIR) $@
.PHONY: modules modules_install clean
endif
