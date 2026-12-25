kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/libcore.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/libcompiler_builtins.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/liballoc.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/serde_core/libserde_core/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/stable_deref_trait/libstable_deref_trait/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- android-tools/rust.bst
- arm64/modules/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/quote/libquote/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/syn/libsyn/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/synstructure/libsynstructure/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/zerofrom-derive/libzerofrom_derive/linux_glibc_x86_64.bst
- arm64/modules/external/rust/android-crates-io/crates/zerofrom/libzerofrom/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/yoke-derive/libyoke_derive/linux_glibc_x86_64.bst
- arm64/modules/external/rust/android-crates-io/crates/yoke/libyoke/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- android-tools/go-tools.bst
- arm64/crates/external/rust/android-crates-io/crates/serde_core/libserde_core.bst
- arm64/modules/external/rust/android-crates-io/crates/serde_core/copy_serde_core_build_out.bst
- arm64/crates/external/rust/android-crates-io/crates/stable_deref_trait/libstable_deref_trait.bst
- arm64/crates/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident.bst
- arm64/crates/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2.bst
- arm64/crates/external/rust/android-crates-io/crates/quote/libquote.bst
- arm64/crates/external/rust/android-crates-io/crates/syn/libsyn.bst
- arm64/crates/external/rust/android-crates-io/crates/synstructure/libsynstructure.bst
- arm64/crates/external/rust/android-crates-io/crates/zerofrom-derive/libzerofrom_derive.bst
- arm64/crates/external/rust/android-crates-io/crates/zerofrom/libzerofrom.bst
- arm64/crates/external/rust/android-crates-io/crates/yoke-derive/libyoke_derive.bst
- arm64/crates/external/rust/android-crates-io/crates/yoke/libyoke.bst

sources:
- kind: local
  path: elements/arm64/modules/external/rust/android-crates-io/crates/litemap/liblitemap/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/litemap/src/lib.rs
  - external/rust/android-crates-io/crates/litemap/README.md
  - external/rust/android-crates-io/crates/litemap/benches/litemap.rs
  - external/rust/android-crates-io/crates/litemap/examples/language_names_hash_map.rs
  - external/rust/android-crates-io/crates/litemap/examples/language_names_lite_map.rs
  - external/rust/android-crates-io/crates/litemap/examples/litemap_bincode.rs
  - external/rust/android-crates-io/crates/litemap/examples/litemap_postcard.rs
  - external/rust/android-crates-io/crates/litemap/src/databake.rs
  - external/rust/android-crates-io/crates/litemap/src/map.rs
  - external/rust/android-crates-io/crates/litemap/src/serde.rs
  - external/rust/android-crates-io/crates/litemap/src/serde_helpers.rs
  - external/rust/android-crates-io/crates/litemap/src/testing.rs
  - external/rust/android-crates-io/crates/litemap/src/store/mod.rs
  - external/rust/android-crates-io/crates/litemap/src/store/slice_impl.rs
  - external/rust/android-crates-io/crates/litemap/src/store/vec_impl.rs
  - external/rust/android-crates-io/crates/litemap/tests/rkyv.rs
  - external/rust/android-crates-io/crates/litemap/tests/serde.rs
  - external/rust/android-crates-io/crates/litemap/tests/store.rs

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/litemap/liblitemap/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000
