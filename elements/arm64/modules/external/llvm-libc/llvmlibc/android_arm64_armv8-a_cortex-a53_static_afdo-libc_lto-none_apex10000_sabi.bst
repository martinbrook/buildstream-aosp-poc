kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst

sources:
- kind: local
  path: elements/arm64/modules/external/llvm-libc/llvmlibc/android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi.ninja

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi.ninja
  output: out/soong/.intermediates/external/llvm-libc/llvmlibc/android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi
