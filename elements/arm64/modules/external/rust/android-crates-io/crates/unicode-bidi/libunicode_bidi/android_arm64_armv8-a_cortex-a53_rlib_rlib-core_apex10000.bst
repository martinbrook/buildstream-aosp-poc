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
  path: elements/arm64/modules/external/rust/android-crates-io/crates/unicode-bidi/libunicode_bidi/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/unicode-bidi/src/lib.rs
  - external/rust/android-crates-io/crates/unicode-bidi/README.md
  - external/rust/android-crates-io/crates/unicode-bidi/src/data_source.rs
  - external/rust/android-crates-io/crates/unicode-bidi/src/deprecated.rs
  - external/rust/android-crates-io/crates/unicode-bidi/src/explicit.rs
  - external/rust/android-crates-io/crates/unicode-bidi/src/format_chars.rs
  - external/rust/android-crates-io/crates/unicode-bidi/src/implicit.rs
  - external/rust/android-crates-io/crates/unicode-bidi/src/level.rs
  - external/rust/android-crates-io/crates/unicode-bidi/src/prepare.rs
  - external/rust/android-crates-io/crates/unicode-bidi/src/utf16.rs
  - external/rust/android-crates-io/crates/unicode-bidi/src/char_data/mod.rs
  - external/rust/android-crates-io/crates/unicode-bidi/src/char_data/tables.rs

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/unicode-bidi/libunicode_bidi/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000
