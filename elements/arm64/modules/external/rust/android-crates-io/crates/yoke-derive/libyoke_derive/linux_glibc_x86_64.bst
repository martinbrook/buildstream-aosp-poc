kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/rust.bst
- arm64/modules/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/quote/libquote/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/syn/libsyn/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/synstructure/libsynstructure/linux_glibc_x86_64_rlib_rlib-std.bst
- android-tools/go-tools.bst
- android-tools/host-sysroot.bst
- arm64/crates/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident.bst
- arm64/crates/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2.bst
- arm64/crates/external/rust/android-crates-io/crates/quote/libquote.bst
- arm64/crates/external/rust/android-crates-io/crates/syn/libsyn.bst
- arm64/crates/external/rust/android-crates-io/crates/synstructure/libsynstructure.bst

sources:
- kind: local
  path: elements/arm64/modules/external/rust/android-crates-io/crates/yoke-derive/libyoke_derive/linux_glibc_x86_64.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/yoke-derive/src/lib.rs
  - external/rust/android-crates-io/crates/yoke-derive/README.md
  - external/rust/android-crates-io/crates/yoke-derive/examples/yoke_derive.rs
  - external/rust/android-crates-io/crates/yoke-derive/src/lifetimes.rs
  - external/rust/android-crates-io/crates/yoke-derive/src/visitor.rs

config:
  ninja-file: linux_glibc_x86_64.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/yoke-derive/libyoke_derive/linux_glibc_x86_64
