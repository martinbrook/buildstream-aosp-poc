kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/libcore.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/libcompiler_builtins.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/liballoc.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- android-tools/rust.bst
- arm64/modules/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/quote/libquote/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/syn/libsyn/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/synstructure/libsynstructure/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/zerofrom-derive/libzerofrom_derive/linux_glibc_x86_64.bst
- android-tools/go-tools.bst
- arm64/crates/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident.bst
- arm64/crates/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2.bst
- arm64/crates/external/rust/android-crates-io/crates/quote/libquote.bst
- arm64/crates/external/rust/android-crates-io/crates/syn/libsyn.bst
- arm64/crates/external/rust/android-crates-io/crates/synstructure/libsynstructure.bst
- arm64/crates/external/rust/android-crates-io/crates/zerofrom-derive/libzerofrom_derive.bst

sources:
- kind: local
  path: elements/arm64/modules/external/rust/android-crates-io/crates/zerofrom/libzerofrom/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/zerofrom/src/lib.rs
  - external/rust/android-crates-io/crates/zerofrom/README.md
  - external/rust/android-crates-io/crates/zerofrom/src/macro_impls.rs
  - external/rust/android-crates-io/crates/zerofrom/src/zero_from.rs

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/zerofrom/libzerofrom/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000
