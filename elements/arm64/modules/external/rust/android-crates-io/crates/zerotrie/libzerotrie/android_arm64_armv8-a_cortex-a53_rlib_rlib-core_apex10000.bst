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
- arm64/modules/external/rust/android-crates-io/crates/litemap/liblitemap/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/serde_derive/libserde_derive/linux_glibc_x86_64.bst
- arm64/modules/external/rust/android-crates-io/crates/serde/libserde/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/zerovec-derive/libzerovec_derive/linux_glibc_x86_64.bst
- arm64/modules/external/rust/android-crates-io/crates/zerovec/libzerovec/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/displaydoc/libdisplaydoc/linux_glibc_x86_64.bst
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
- arm64/crates/external/rust/android-crates-io/crates/litemap/liblitemap.bst
- arm64/crates/external/rust/android-crates-io/crates/serde_derive/libserde_derive.bst
- arm64/crates/external/rust/android-crates-io/crates/serde/libserde.bst
- arm64/modules/external/rust/android-crates-io/crates/serde/copy_serde_build_out.bst
- arm64/crates/external/rust/android-crates-io/crates/zerovec-derive/libzerovec_derive.bst
- arm64/crates/external/rust/android-crates-io/crates/zerovec/libzerovec.bst
- arm64/crates/external/rust/android-crates-io/crates/displaydoc/libdisplaydoc.bst

sources:
- kind: local
  path: elements/arm64/modules/external/rust/android-crates-io/crates/zerotrie/libzerotrie/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/zerotrie/src/lib.rs
  - external/rust/android-crates-io/crates/zerotrie/README.md
  - external/rust/android-crates-io/crates/zerotrie/benches/overview.rs
  - external/rust/android-crates-io/crates/zerotrie/examples/first_weekday_for_region.rs
  - external/rust/android-crates-io/crates/zerotrie/src/cursor.rs
  - external/rust/android-crates-io/crates/zerotrie/src/dense.rs
  - external/rust/android-crates-io/crates/zerotrie/src/error.rs
  - external/rust/android-crates-io/crates/zerotrie/src/helpers.rs
  - external/rust/android-crates-io/crates/zerotrie/src/options.rs
  - external/rust/android-crates-io/crates/zerotrie/src/reader.rs
  - external/rust/android-crates-io/crates/zerotrie/src/serde.rs
  - external/rust/android-crates-io/crates/zerotrie/src/varint.rs
  - external/rust/android-crates-io/crates/zerotrie/src/zerotrie.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/branch_meta.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/dense.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/litemap.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/mod.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/slice_indices.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/konst/builder.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/konst/mod.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/konst/store.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/nonconst/builder.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/nonconst/mod.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/nonconst/store.rs
  - external/rust/android-crates-io/crates/zerotrie/src/byte_phf/builder.rs
  - external/rust/android-crates-io/crates/zerotrie/src/byte_phf/cached_owned.rs
  - external/rust/android-crates-io/crates/zerotrie/src/byte_phf/mod.rs
  - external/rust/android-crates-io/crates/zerotrie/tests/asciitrie_test.rs
  - external/rust/android-crates-io/crates/zerotrie/tests/builder_test.rs
  - external/rust/android-crates-io/crates/zerotrie/tests/dense_test.rs
  - external/rust/android-crates-io/crates/zerotrie/tests/derive_test.rs
  - external/rust/android-crates-io/crates/zerotrie/tests/ignorecase_test.rs
  - external/rust/android-crates-io/crates/zerotrie/tests/locale_aux_test.rs
  - external/rust/android-crates-io/crates/zerotrie/tests/data/data.rs

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/zerotrie/libzerotrie/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000
