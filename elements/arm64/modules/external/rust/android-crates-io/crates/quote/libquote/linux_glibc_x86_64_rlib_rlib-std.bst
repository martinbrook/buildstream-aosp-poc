kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/rust.bst
- arm64/modules/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2/linux_glibc_x86_64_rlib_rlib-std.bst
- android-tools/go-tools.bst
- android-tools/host-sysroot.bst
- arm64/crates/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident.bst
- arm64/crates/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2.bst

sources:
- kind: local
  path: elements/arm64/modules/external/rust/android-crates-io/crates/quote/libquote/linux_glibc_x86_64_rlib_rlib-std.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/quote/src/lib.rs
  - external/rust/android-crates-io/crates/quote/README.md
  - external/rust/android-crates-io/crates/quote/build.rs
  - external/rust/android-crates-io/crates/quote/src/ext.rs
  - external/rust/android-crates-io/crates/quote/src/format.rs
  - external/rust/android-crates-io/crates/quote/src/ident_fragment.rs
  - external/rust/android-crates-io/crates/quote/src/runtime.rs
  - external/rust/android-crates-io/crates/quote/src/spanned.rs
  - external/rust/android-crates-io/crates/quote/src/to_tokens.rs
  - external/rust/android-crates-io/crates/quote/tests/compiletest.rs
  - external/rust/android-crates-io/crates/quote/tests/test.rs
  - external/rust/android-crates-io/crates/quote/tests/ui/does-not-have-iter-interpolated-dup.rs
  - external/rust/android-crates-io/crates/quote/tests/ui/does-not-have-iter-interpolated.rs
  - external/rust/android-crates-io/crates/quote/tests/ui/does-not-have-iter-separated.rs
  - external/rust/android-crates-io/crates/quote/tests/ui/does-not-have-iter.rs
  - external/rust/android-crates-io/crates/quote/tests/ui/not-quotable.rs
  - external/rust/android-crates-io/crates/quote/tests/ui/not-repeatable.rs
  - external/rust/android-crates-io/crates/quote/tests/ui/wrong-type-span.rs

config:
  ninja-file: linux_glibc_x86_64_rlib_rlib-std.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/quote/libquote/linux_glibc_x86_64_rlib_rlib-std
