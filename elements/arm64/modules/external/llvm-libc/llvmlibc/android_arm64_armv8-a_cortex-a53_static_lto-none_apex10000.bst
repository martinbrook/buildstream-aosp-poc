kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst

sources:
- kind: local
  path: elements/arm64/modules/external/llvm-libc/llvmlibc/android_arm64_armv8-a_cortex-a53_static_lto-none_apex10000.ninja

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_lto-none_apex10000.ninja
  output: out/soong/.intermediates/external/llvm-libc/llvmlibc/android_arm64_armv8-a_cortex-a53_static_lto-none_apex10000
