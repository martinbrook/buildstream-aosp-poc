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
  path: elements/arm64/modules/external/rust/android-crates-io/crates/serde_derive/libserde_derive/linux_glibc_x86_64.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/serde_derive/src/lib.rs
  - external/rust/android-crates-io/crates/serde_derive/README.md
  - external/rust/android-crates-io/crates/serde_derive/crates-io.md
  - external/rust/android-crates-io/crates/serde_derive/src/bound.rs
  - external/rust/android-crates-io/crates/serde_derive/src/de.rs
  - external/rust/android-crates-io/crates/serde_derive/src/deprecated.rs
  - external/rust/android-crates-io/crates/serde_derive/src/dummy.rs
  - external/rust/android-crates-io/crates/serde_derive/src/fragment.rs
  - external/rust/android-crates-io/crates/serde_derive/src/pretend.rs
  - external/rust/android-crates-io/crates/serde_derive/src/ser.rs
  - external/rust/android-crates-io/crates/serde_derive/src/this.rs
  - external/rust/android-crates-io/crates/serde_derive/src/de/enum_.rs
  - external/rust/android-crates-io/crates/serde_derive/src/de/enum_adjacently.rs
  - external/rust/android-crates-io/crates/serde_derive/src/de/enum_externally.rs
  - external/rust/android-crates-io/crates/serde_derive/src/de/enum_internally.rs
  - external/rust/android-crates-io/crates/serde_derive/src/de/enum_untagged.rs
  - external/rust/android-crates-io/crates/serde_derive/src/de/identifier.rs
  - external/rust/android-crates-io/crates/serde_derive/src/de/struct_.rs
  - external/rust/android-crates-io/crates/serde_derive/src/de/tuple.rs
  - external/rust/android-crates-io/crates/serde_derive/src/de/unit.rs
  - external/rust/android-crates-io/crates/serde_derive/src/internals/ast.rs
  - external/rust/android-crates-io/crates/serde_derive/src/internals/attr.rs
  - external/rust/android-crates-io/crates/serde_derive/src/internals/case.rs
  - external/rust/android-crates-io/crates/serde_derive/src/internals/check.rs
  - external/rust/android-crates-io/crates/serde_derive/src/internals/ctxt.rs
  - external/rust/android-crates-io/crates/serde_derive/src/internals/mod.rs
  - external/rust/android-crates-io/crates/serde_derive/src/internals/name.rs
  - external/rust/android-crates-io/crates/serde_derive/src/internals/receiver.rs
  - external/rust/android-crates-io/crates/serde_derive/src/internals/respan.rs
  - external/rust/android-crates-io/crates/serde_derive/src/internals/symbol.rs

config:
  ninja-file: linux_glibc_x86_64.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/serde_derive/libserde_derive/linux_glibc_x86_64
