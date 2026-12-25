kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/libcore.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/libcompiler_builtins.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/liballoc.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- android-tools/go-tools.bst
- android-tools/rust.bst

sources:
- kind: local
  path: elements/arm64/modules/system/librustutils/no_std/libbionic_panic_abort/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000_sabi.ninja
- kind: aosp_tree
  files:
  - system/librustutils/no_std/panic_abort.rs
  - system/librustutils/no_std/libc_alloc.rs

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000_sabi.ninja
  output: out/soong/.intermediates/system/librustutils/no_std/libbionic_panic_abort/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000_sabi
