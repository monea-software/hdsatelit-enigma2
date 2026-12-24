SUMMARY = "Recover Python plugin source from bytecode"
HOMEPAGE = "https://github.com/ejfkdev/pycdc"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://LICENSE;md5=3b98d7594cb4d6709d8af3f107b2a0ce"

SRC_URI = "git://github.com/ejfkdev/pycdc.git;protocol=https;branch=main;destsuffix=${BP}"
SRCREV = "5fca9271a6143a6e79663ba424f9049985574805"
PR = "r1"

inherit cargo
require hds-pycdc-crates.inc

# Cargo uses the target specification supplied by OE, including ARM, AArch64
# and MIPS. The helper never links to a target Python interpreter.
CARGO_BUILD_FLAGS:append = " --bin pycdc"

do_install() {
    install -d ${D}${bindir}
    install -m 0755 ${B}/target/${CARGO_TARGET_SUBDIR}/pycdc ${D}${bindir}/hds-pycdc
}

BBCLASSEXTEND = "native"
