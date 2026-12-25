kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/external/rust/android-crates-io/crates/serde/copy_serde_build_out.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/libcore.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/libcompiler_builtins.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/prebuilts/rust-toolchain/linux-x86/liballoc.rust_sysroot/android_arm64_armv8-a_cortex-a53_rlib_apex10000.bst
- arm64/modules/external/rust/android-crates-io/crates/serde_core/libserde_core/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.bst
- android-tools/rust.bst
- arm64/modules/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/quote/libquote/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/syn/libsyn/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/serde_derive/libserde_derive/linux_glibc_x86_64.bst
- android-tools/go-tools.bst
- arm64/crates/external/rust/android-crates-io/crates/serde_core/libserde_core.bst
- arm64/modules/external/rust/android-crates-io/crates/serde_core/copy_serde_core_build_out.bst
- arm64/crates/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident.bst
- arm64/crates/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2.bst
- arm64/crates/external/rust/android-crates-io/crates/quote/libquote.bst
- arm64/crates/external/rust/android-crates-io/crates/syn/libsyn.bst
- arm64/crates/external/rust/android-crates-io/crates/serde_derive/libserde_derive.bst

sources:
- kind: local
  path: elements/arm64/modules/external/rust/android-crates-io/crates/serde/libserde/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/serde/src/lib.rs
  - external/rust/android-crates-io/crates/serde/README.md
  - external/rust/android-crates-io/crates/serde/crates-io.md
  - external/rust/android-crates-io/crates/serde/build.rs
  - external/rust/android-crates-io/crates/serde/out/private.rs
  - external/rust/android-crates-io/crates/serde/src/integer128.rs
  - external/rust/android-crates-io/crates/serde/src/core/crate_root.rs
  - external/rust/android-crates-io/crates/serde/src/core/format.rs
  - external/rust/android-crates-io/crates/serde/src/core/lib.rs
  - external/rust/android-crates-io/crates/serde/src/core/macros.rs
  - external/rust/android-crates-io/crates/serde/src/core/std_error.rs
  - external/rust/android-crates-io/crates/serde/src/core/de/ignored_any.rs
  - external/rust/android-crates-io/crates/serde/src/core/de/impls.rs
  - external/rust/android-crates-io/crates/serde/src/core/de/mod.rs
  - external/rust/android-crates-io/crates/serde/src/core/de/value.rs
  - external/rust/android-crates-io/crates/serde/src/core/private/content.rs
  - external/rust/android-crates-io/crates/serde/src/core/private/doc.rs
  - external/rust/android-crates-io/crates/serde/src/core/private/mod.rs
  - external/rust/android-crates-io/crates/serde/src/core/private/seed.rs
  - external/rust/android-crates-io/crates/serde/src/core/private/size_hint.rs
  - external/rust/android-crates-io/crates/serde/src/core/private/string.rs
  - external/rust/android-crates-io/crates/serde/src/core/ser/fmt.rs
  - external/rust/android-crates-io/crates/serde/src/core/ser/impls.rs
  - external/rust/android-crates-io/crates/serde/src/core/ser/impossible.rs
  - external/rust/android-crates-io/crates/serde/src/core/ser/mod.rs
  - external/rust/android-crates-io/crates/serde/src/private/de.rs
  - external/rust/android-crates-io/crates/serde/src/private/mod.rs
  - external/rust/android-crates-io/crates/serde/src/private/ser.rs

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/serde/libserde/android_arm64_armv8-a_cortex-a53_rlib_rlib-core_apex10000
