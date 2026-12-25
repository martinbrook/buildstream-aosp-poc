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
  path: elements/arm64/modules/external/rust/android-crates-io/crates/icu_casemap_data/libicu_casemap_data/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/icu_casemap_data/src/lib.rs
  - external/rust/android-crates-io/crates/icu_casemap_data/README.md
  - external/rust/android-crates-io/crates/icu_casemap_data/build.rs
  - external/rust/android-crates-io/crates/icu_casemap_data/data/mod.rs
  - external/rust/android-crates-io/crates/icu_casemap_data/data/case_map_unfold_v1.rs.data
  - external/rust/android-crates-io/crates/icu_casemap_data/data/case_map_v1.rs.data

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/icu_casemap_data/libicu_casemap_data/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000
