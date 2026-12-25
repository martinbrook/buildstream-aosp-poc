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
  path: elements/arm64/modules/external/rust/android-crates-io/crates/utf8_iter/libutf8_iter/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/utf8_iter/src/lib.rs
  - external/rust/android-crates-io/crates/utf8_iter/README.md
  - external/rust/android-crates-io/crates/utf8_iter/src/indices.rs
  - external/rust/android-crates-io/crates/utf8_iter/src/report.rs

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/utf8_iter/libutf8_iter/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000
