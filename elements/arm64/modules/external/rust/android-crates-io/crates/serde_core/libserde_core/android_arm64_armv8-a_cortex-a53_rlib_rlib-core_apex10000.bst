kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/external/rust/android-crates-io/crates/serde_core/copy_serde_core_build_out.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/libcore.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/libcompiler_builtins.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/liballoc.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- android-tools/go-tools.bst
- android-tools/rust.bst

sources:
- kind: local
  path: elements/arm64/modules/external/rust/android-crates-io/crates/serde_core/libserde_core/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/serde_core/src/lib.rs
  - external/rust/android-crates-io/crates/serde_core/README.md
  - external/rust/android-crates-io/crates/serde_core/build.rs
  - external/rust/android-crates-io/crates/serde_core/out/private.rs
  - external/rust/android-crates-io/crates/serde_core/src/crate_root.rs
  - external/rust/android-crates-io/crates/serde_core/src/format.rs
  - external/rust/android-crates-io/crates/serde_core/src/macros.rs
  - external/rust/android-crates-io/crates/serde_core/src/std_error.rs
  - external/rust/android-crates-io/crates/serde_core/src/de/ignored_any.rs
  - external/rust/android-crates-io/crates/serde_core/src/de/impls.rs
  - external/rust/android-crates-io/crates/serde_core/src/de/mod.rs
  - external/rust/android-crates-io/crates/serde_core/src/de/value.rs
  - external/rust/android-crates-io/crates/serde_core/src/private/content.rs
  - external/rust/android-crates-io/crates/serde_core/src/private/doc.rs
  - external/rust/android-crates-io/crates/serde_core/src/private/mod.rs
  - external/rust/android-crates-io/crates/serde_core/src/private/seed.rs
  - external/rust/android-crates-io/crates/serde_core/src/private/size_hint.rs
  - external/rust/android-crates-io/crates/serde_core/src/private/string.rs
  - external/rust/android-crates-io/crates/serde_core/src/ser/fmt.rs
  - external/rust/android-crates-io/crates/serde_core/src/ser/impls.rs
  - external/rust/android-crates-io/crates/serde_core/src/ser/impossible.rs
  - external/rust/android-crates-io/crates/serde_core/src/ser/mod.rs

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/serde_core/libserde_core/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000
