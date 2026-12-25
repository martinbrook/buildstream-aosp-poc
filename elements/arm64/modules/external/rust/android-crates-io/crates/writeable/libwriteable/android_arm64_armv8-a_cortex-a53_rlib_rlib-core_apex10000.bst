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
  path: elements/arm64/modules/external/rust/android-crates-io/crates/writeable/libwriteable/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/writeable/src/lib.rs
  - external/rust/android-crates-io/crates/writeable/README.md
  - external/rust/android-crates-io/crates/writeable/benches/writeable.rs
  - external/rust/android-crates-io/crates/writeable/examples/writeable_message.rs
  - external/rust/android-crates-io/crates/writeable/src/cmp.rs
  - external/rust/android-crates-io/crates/writeable/src/concat.rs
  - external/rust/android-crates-io/crates/writeable/src/either.rs
  - external/rust/android-crates-io/crates/writeable/src/impls.rs
  - external/rust/android-crates-io/crates/writeable/src/ops.rs
  - external/rust/android-crates-io/crates/writeable/src/parts_write_adapter.rs
  - external/rust/android-crates-io/crates/writeable/src/replace.rs
  - external/rust/android-crates-io/crates/writeable/src/testing.rs
  - external/rust/android-crates-io/crates/writeable/src/to_string_or_borrow.rs
  - external/rust/android-crates-io/crates/writeable/src/try_writeable.rs
  - external/rust/android-crates-io/crates/writeable/tests/writeable.rs
  - external/rust/android-crates-io/crates/writeable/tests/data/data.rs

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/writeable/libwriteable/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000
