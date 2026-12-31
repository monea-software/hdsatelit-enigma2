// SPDX-License-Identifier: GPL-2.0-only
/*
 * Reboot reason for the boot firmware of the Amlogic GX boxes.
 *
 * The secure monitor of these boxes keeps a reason over the reset, and the
 * vendor U-Boot reads it (get_rebootmode) to choose what to start: "update"
 * runs aml_autoscript from the SD card or the USB stick, all others start
 * Android from the eMMC. The reason is the first argument of the PSCI call
 * SYSTEM_RESET. The PSCI driver of the mainline kernel always passes 0 there
 * and drops the string of "reboot update", so the box came up in Android.
 *
 * A restart without a string takes the reason of the parameter "fallback"
 * (/sys/module/amlgx_reboot_reason/parameters/fallback): "normal" as the
 * vendor kernels do, or "update" once a system on the card has set it, so
 * that "reboot -f", a panic or a flash program stay on the card as well.
 */
#define pr_fmt(fmt) KBUILD_MODNAME ": " fmt

#include <linux/arm-smccc.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/moduleparam.h>
#include <linux/notifier.h>
#include <linux/of.h>
#include <linux/reboot.h>
#include <linux/string.h>
#include <uapi/linux/psci.h>

/* what the boot firmware knows; the numbers are its interface */
static const struct {
	const char *name;
	unsigned long reason;
} reasons[] = {
	{ "cold_boot", 0 },
	{ "normal", 1 },
	{ "recovery", 2 },
	{ "factory_reset", 2 },
	{ "update", 3 },
	{ "fastboot", 4 },
	{ "bootloader", 7 },
};

static int reason_index(const char *name)
{
	int i;

	for (i = 0; i < ARRAY_SIZE(reasons); i++)
		if (sysfs_streq(name, reasons[i].name))
			return i;
	return -EINVAL;
}

static int fallback = 1;

static int fallback_set(const char *val, const struct kernel_param *kp)
{
	int i = reason_index(val);

	if (i < 0)
		return i;
	WRITE_ONCE(fallback, i);
	return 0;
}

static int fallback_get(char *buffer, const struct kernel_param *kp)
{
	return sysfs_emit(buffer, "%s\n", reasons[READ_ONCE(fallback)].name);
}

static const struct kernel_param_ops fallback_ops = {
	.set = fallback_set,
	.get = fallback_get,
};
module_param_cb(fallback, &fallback_ops, NULL, 0644);
MODULE_PARM_DESC(fallback, "reason of a restart without a string (default: normal)");

static int reason_restart(struct notifier_block *nb, unsigned long mode, void *cmd)
{
	struct arm_smccc_res res;
	int i = cmd ? reason_index(cmd) : -EINVAL;

	if (i < 0)
		i = READ_ONCE(fallback);
	pr_emerg("restart, reason %s\n", reasons[i].name);
	arm_smccc_smc(PSCI_0_2_FN_SYSTEM_RESET, reasons[i].reason, 0, 0, 0, 0, 0, 0, &res);
	/* only if the firmware refused: the PSCI driver is next */
	return NOTIFY_DONE;
}

static struct notifier_block reason_nb = {
	.notifier_call = reason_restart,
	/* before psci_sys_reset (129) */
	.priority = 192,
};

static int __init reason_init(void)
{
	static const char * const socs[] = {
		"amlogic,meson-gxbb", "amlogic,meson-gxl", "amlogic,meson-gxm", NULL
	};
	int i;

	for (i = 0; socs[i]; i++)
		if (of_machine_is_compatible(socs[i]))
			return register_restart_handler(&reason_nb);
	return -ENODEV;
}
module_init(reason_init);

static void __exit reason_exit(void)
{
	unregister_restart_handler(&reason_nb);
}
module_exit(reason_exit);

MODULE_DESCRIPTION("Reboot reason for the boot firmware of Amlogic GX boxes");
MODULE_LICENSE("GPL");
