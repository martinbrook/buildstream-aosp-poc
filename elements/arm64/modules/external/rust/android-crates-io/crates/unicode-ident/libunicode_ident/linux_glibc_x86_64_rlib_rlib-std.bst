kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/rust.bst
- android-tools/go-tools.bst
- android-tools/host-sysroot.bst

sources:
- kind: local
  path: elements/arm64/modules/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident/linux_glibc_x86_64_rlib_rlib-std.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/unicode-ident/src/lib.rs
  - external/rust/android-crates-io/crates/unicode-ident/README.md
  - external/rust/android-crates-io/crates/unicode-ident/benches/xid.rs
  - external/rust/android-crates-io/crates/unicode-ident/src/tables.rs
  - external/rust/android-crates-io/crates/unicode-ident/tests/compare.rs
  - external/rust/android-crates-io/crates/unicode-ident/tests/static_size.rs
  - external/rust/android-crates-io/crates/unicode-ident/tests/fst/mod.rs
  - external/rust/android-crates-io/crates/unicode-ident/tests/roaring/mod.rs
  - external/rust/android-crates-io/crates/unicode-ident/tests/tables/mod.rs
  - external/rust/android-crates-io/crates/unicode-ident/tests/tables/tables.rs
  - external/rust/android-crates-io/crates/unicode-ident/tests/trie/mod.rs
  - external/rust/android-crates-io/crates/unicode-ident/tests/trie/trie.rs

config:
  ninja-file: linux_glibc_x86_64_rlib_rlib-std.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident/linux_glibc_x86_64_rlib_rlib-std
