# Only the H8 CPU backend is needed by its software graphics renderer.
LLVM_TARGETS_TO_BUILD:class-target:h8 = "ARM"
LLVM_TARGETS_GPU:class-target:h8 = ""
DEBUG_LEVELFLAG:class-target:h8 = "-g0"

# Native recipes drop machine overrides. Scope the helper explicitly so other
# machines retain the complete upstream compiler backend configuration.
python __anonymous() {
    if d.getVar('PN') == 'llvm-native' and d.getVar('MACHINE') == 'h8':
        d.setVar('LLVM_TARGETS_TO_BUILD', 'X86')
}
