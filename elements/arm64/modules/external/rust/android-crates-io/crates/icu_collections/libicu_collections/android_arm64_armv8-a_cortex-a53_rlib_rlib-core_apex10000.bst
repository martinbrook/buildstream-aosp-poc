kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/libcore.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/libcompiler_builtins.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/liballoc.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/serde_core/libserde_core/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/writeable/libwriteable/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- android-tools/rust.bst
- arm64/modules/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/quote/libquote/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/syn/libsyn/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/serde_derive/libserde_derive/linux_glibc_x86_64.bst
- arm64/modules/external/rust/android-crates-io/crates/serde/libserde/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/stable_deref_trait/libstable_deref_trait/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/synstructure/libsynstructure/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/zerofrom-derive/libzerofrom_derive/linux_glibc_x86_64.bst
- arm64/modules/external/rust/android-crates-io/crates/zerofrom/libzerofrom/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/yoke-derive/libyoke_derive/linux_glibc_x86_64.bst
- arm64/modules/external/rust/android-crates-io/crates/yoke/libyoke/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/zerovec-derive/libzerovec_derive/linux_glibc_x86_64.bst
- arm64/modules/external/rust/android-crates-io/crates/zerovec/libzerovec/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/potential_utf/libpotential_utf/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/utf8_iter/libutf8_iter/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/displaydoc/libdisplaydoc/linux_glibc_x86_64.bst
- android-tools/go-tools.bst
- arm64/crates/external/rust/android-crates-io/crates/serde_core/libserde_core.bst
- arm64/modules/external/rust/android-crates-io/crates/serde_core/copy_serde_core_build_out.bst
- arm64/crates/external/rust/android-crates-io/crates/writeable/libwriteable.bst
- arm64/crates/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident.bst
- arm64/crates/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2.bst
- arm64/crates/external/rust/android-crates-io/crates/quote/libquote.bst
- arm64/crates/external/rust/android-crates-io/crates/syn/libsyn.bst
- arm64/crates/external/rust/android-crates-io/crates/serde_derive/libserde_derive.bst
- arm64/crates/external/rust/android-crates-io/crates/serde/libserde.bst
- arm64/modules/external/rust/android-crates-io/crates/serde/copy_serde_build_out.bst
- arm64/crates/external/rust/android-crates-io/crates/stable_deref_trait/libstable_deref_trait.bst
- arm64/crates/external/rust/android-crates-io/crates/synstructure/libsynstructure.bst
- arm64/crates/external/rust/android-crates-io/crates/zerofrom-derive/libzerofrom_derive.bst
- arm64/crates/external/rust/android-crates-io/crates/zerofrom/libzerofrom.bst
- arm64/crates/external/rust/android-crates-io/crates/yoke-derive/libyoke_derive.bst
- arm64/crates/external/rust/android-crates-io/crates/yoke/libyoke.bst
- arm64/crates/external/rust/android-crates-io/crates/zerovec-derive/libzerovec_derive.bst
- arm64/crates/external/rust/android-crates-io/crates/zerovec/libzerovec.bst
- arm64/crates/external/rust/android-crates-io/crates/potential_utf/libpotential_utf.bst
- arm64/crates/external/rust/android-crates-io/crates/utf8_iter/libutf8_iter.bst
- arm64/crates/external/rust/android-crates-io/crates/displaydoc/libdisplaydoc.bst

sources:
- kind: local
  path: elements/arm64/modules/external/rust/android-crates-io/crates/icu_collections/libicu_collections/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/icu_collections/src/lib.rs
  - external/rust/android-crates-io/crates/icu_collections/README.md
  - external/rust/android-crates-io/crates/icu_collections/benches/codepointtrie.rs
  - external/rust/android-crates-io/crates/icu_collections/benches/iai_cpt.rs
  - external/rust/android-crates-io/crates/icu_collections/benches/inv_list.rs
  - external/rust/android-crates-io/crates/icu_collections/benches/tries/gc_fast.rs
  - external/rust/android-crates-io/crates/icu_collections/benches/tries/gc_small.rs
  - external/rust/android-crates-io/crates/icu_collections/benches/tries/mod.rs
  - external/rust/android-crates-io/crates/icu_collections/src/iterator_utils.rs
  - external/rust/android-crates-io/crates/icu_collections/src/char16trie/mod.rs
  - external/rust/android-crates-io/crates/icu_collections/src/char16trie/trie.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointinvlist/builder.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointinvlist/conversions.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointinvlist/cpinvlist.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointinvlist/mod.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointinvlist/utils.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointinvliststringlist/mod.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointtrie/cptrie.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointtrie/error.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointtrie/impl_const.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointtrie/mod.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointtrie/planes.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointtrie/serde.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointtrie/toml.rs
  - external/rust/android-crates-io/crates/icu_collections/tests/char16trie.rs
  - external/rust/android-crates-io/crates/icu_collections/tests/cpt.rs

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/icu_collections/libicu_collections/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000
