kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/rust.bst
- arm64/modules/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/quote/libquote/linux_glibc_x86_64_rlib_rlib-std.bst
- arm64/modules/external/rust/android-crates-io/crates/syn/libsyn/linux_glibc_x86_64_rlib_rlib-std.bst
- android-tools/go-tools.bst
- android-tools/host-sysroot.bst
- arm64/crates/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident.bst
- arm64/crates/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2.bst
- arm64/crates/external/rust/android-crates-io/crates/quote/libquote.bst
- arm64/crates/external/rust/android-crates-io/crates/syn/libsyn.bst

sources:
- kind: local
  path: elements/arm64/modules/external/rust/android-crates-io/crates/displaydoc/libdisplaydoc/linux_glibc_x86_64.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/displaydoc/src/lib.rs
  - external/rust/android-crates-io/crates/displaydoc/CHANGELOG.md
  - external/rust/android-crates-io/crates/displaydoc/README.md
  - external/rust/android-crates-io/crates/displaydoc/src/attr.rs
  - external/rust/android-crates-io/crates/displaydoc/src/expand.rs
  - external/rust/android-crates-io/crates/displaydoc/src/fmt.rs
  - external/rust/android-crates-io/crates/displaydoc/tests/compile_tests.rs
  - external/rust/android-crates-io/crates/displaydoc/tests/happy.rs
  - external/rust/android-crates-io/crates/displaydoc/tests/no_std.rs
  - external/rust/android-crates-io/crates/displaydoc/tests/num_in_field.rs
  - external/rust/android-crates-io/crates/displaydoc/tests/variantless.rs
  - external/rust/android-crates-io/crates/displaydoc/tests/ui/enum_prefix.rs
  - external/rust/android-crates-io/crates/displaydoc/tests/ui/enum_prefix_missing.rs
  - external/rust/android-crates-io/crates/displaydoc/tests/ui/multi_line.rs
  - external/rust/android-crates-io/crates/displaydoc/tests/ui/multi_line_allow.rs
  - external/rust/android-crates-io/crates/displaydoc/tests/ui/multi_line_line_break.rs
  - external/rust/android-crates-io/crates/displaydoc/tests/ui/multi_line_line_break_block.rs
  - external/rust/android-crates-io/crates/displaydoc/tests/ui/multiple.rs
  - external/rust/android-crates-io/crates/displaydoc/tests/ui/without.rs

config:
  ninja-file: linux_glibc_x86_64.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/displaydoc/libdisplaydoc/linux_glibc_x86_64
