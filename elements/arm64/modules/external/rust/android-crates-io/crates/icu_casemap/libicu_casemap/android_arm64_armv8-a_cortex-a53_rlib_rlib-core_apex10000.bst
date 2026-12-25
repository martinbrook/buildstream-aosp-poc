kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/libcore.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/libcompiler_builtins.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/liballoc.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/icu_casemap_data/libicu_casemap_data/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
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
- arm64/modules/external/rust/android-crates-io/crates/icu_collections/libicu_collections/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/litemap/liblitemap/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/tinystr/libtinystr/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/icu_locale_core/libicu_locale_core/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/icu_properties_data/libicu_properties_data/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/zerotrie/libzerotrie/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/icu_provider/libicu_provider/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/unicode-bidi/libunicode_bidi/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/icu_properties/libicu_properties/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- android-tools/go-tools.bst
- arm64/crates/external/rust/android-crates-io/crates/icu_casemap_data/libicu_casemap_data.bst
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
- arm64/crates/external/rust/android-crates-io/crates/icu_collections/libicu_collections.bst
- arm64/crates/external/rust/android-crates-io/crates/litemap/liblitemap.bst
- arm64/crates/external/rust/android-crates-io/crates/tinystr/libtinystr.bst
- arm64/crates/external/rust/android-crates-io/crates/icu_locale_core/libicu_locale_core.bst
- arm64/crates/external/rust/android-crates-io/crates/icu_properties_data/libicu_properties_data.bst
- arm64/crates/external/rust/android-crates-io/crates/zerotrie/libzerotrie.bst
- arm64/crates/external/rust/android-crates-io/crates/icu_provider/libicu_provider.bst
- arm64/crates/external/rust/android-crates-io/crates/unicode-bidi/libunicode_bidi.bst
- arm64/crates/external/rust/android-crates-io/crates/icu_properties/libicu_properties.bst

sources:
- kind: local
  path: elements/arm64/modules/external/rust/android-crates-io/crates/icu_casemap/libicu_casemap/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/icu_casemap/src/lib.rs
  - external/rust/android-crates-io/crates/icu_casemap/README.md
  - external/rust/android-crates-io/crates/icu_casemap/benches/casemap.rs
  - external/rust/android-crates-io/crates/icu_casemap/src/casemapper.rs
  - external/rust/android-crates-io/crates/icu_casemap/src/closer.rs
  - external/rust/android-crates-io/crates/icu_casemap/src/internals.rs
  - external/rust/android-crates-io/crates/icu_casemap/src/set.rs
  - external/rust/android-crates-io/crates/icu_casemap/src/titlecase.rs
  - external/rust/android-crates-io/crates/icu_casemap/src/greek_to_me/data.rs
  - external/rust/android-crates-io/crates/icu_casemap/src/greek_to_me/mod.rs
  - external/rust/android-crates-io/crates/icu_casemap/src/provider/data.rs
  - external/rust/android-crates-io/crates/icu_casemap/src/provider/exception_helpers.rs
  - external/rust/android-crates-io/crates/icu_casemap/src/provider/exceptions.rs
  - external/rust/android-crates-io/crates/icu_casemap/src/provider/exceptions_builder.rs
  - external/rust/android-crates-io/crates/icu_casemap/src/provider/mod.rs
  - external/rust/android-crates-io/crates/icu_casemap/src/provider/unfold.rs
  - external/rust/android-crates-io/crates/icu_casemap/tests/conversions.rs
  - external/rust/android-crates-io/crates/icu_casemap/tests/gen_greek_to_me.rs

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/icu_casemap/libicu_casemap/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000
