# USB Audio Class, inclusiv pe nucleele cu oldnoconfig.
python hds_microfon_configure() {
    import pathlib, re
    path = pathlib.Path(d.getVar("B")) / ".config"
    text = path.read_text()
    def enabled(key):
        return re.search(r"^CONFIG_" + key + r"=[ym]$", text, re.M)
    if not enabled("USB"):
        bb.note("Microfon USB: masina fara suport USB")
        return
    if enabled("SND_USB_AUDIO"):
        return
    module = "m" if enabled("MODULES") else "y"
    for key, value in (("SOUND", "y"), ("SND", module), ("SND_USB", "y"), ("SND_USB_AUDIO", module)):
        if not enabled(key):
            text = re.sub(r"^(?:# )?CONFIG_" + key + r"(?:=.*| is not set)$", "", text, flags=re.M)
            text += "\nCONFIG_%s=%s\n" % (key, value)
    path.write_text(text)
    bb.build.exec_func("hds_microfon_oldconfig", d)
    text = path.read_text()
    if not enabled("SND_USB_AUDIO"):
        bb.fatal("CONFIG_SND_USB_AUDIO lipseste pe %s dupa oldconfig" % d.getVar("MACHINE"))
}

hds_microfon_oldconfig() {
    if grep -qw olddefconfig ${S}/scripts/kconfig/Makefile; then
        oe_runmake -C ${S} O=${B} olddefconfig
    else
        oe_runmake -C ${S} O=${B} oldnoconfig
    fi
}

python __anonymous() {
    if bb.data.inherits_class("kernel", d):
        d.appendVarFlag("do_configure", "postfuncs", " hds_microfon_configure")
}
