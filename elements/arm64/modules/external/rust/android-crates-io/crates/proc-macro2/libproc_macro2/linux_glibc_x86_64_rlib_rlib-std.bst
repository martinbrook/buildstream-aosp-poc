kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/rust.bst
- arm64/modules/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident/linux_glibc_x86_64_rlib_rlib-std.bst
- android-tools/go-tools.bst
- android-tools/host-sysroot.bst
- arm64/crates/external/rust/android-crates-io/crates/unicode-ident/libunicode_ident.bst

sources:
- kind: local
  path: elements/arm64/modules/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2/linux_glibc_x86_64_rlib_rlib-std.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/proc-macro2/src/lib.rs
  - external/rust/android-crates-io/crates/proc-macro2/README.md
  - external/rust/android-crates-io/crates/proc-macro2/build.rs
  - external/rust/android-crates-io/crates/proc-macro2/src/detection.rs
  - external/rust/android-crates-io/crates/proc-macro2/src/extra.rs
  - external/rust/android-crates-io/crates/proc-macro2/src/fallback.rs
  - external/rust/android-crates-io/crates/proc-macro2/src/location.rs
  - external/rust/android-crates-io/crates/proc-macro2/src/marker.rs
  - external/rust/android-crates-io/crates/proc-macro2/src/num.rs
  - external/rust/android-crates-io/crates/proc-macro2/src/parse.rs
  - external/rust/android-crates-io/crates/proc-macro2/src/probe.rs
  - external/rust/android-crates-io/crates/proc-macro2/src/rcvec.rs
  - external/rust/android-crates-io/crates/proc-macro2/src/rustc_literal_escaper.rs
  - external/rust/android-crates-io/crates/proc-macro2/src/wrapper.rs
  - external/rust/android-crates-io/crates/proc-macro2/src/probe/proc_macro_span.rs
  - external/rust/android-crates-io/crates/proc-macro2/src/probe/proc_macro_span_file.rs
  - external/rust/android-crates-io/crates/proc-macro2/src/probe/proc_macro_span_location.rs
  - external/rust/android-crates-io/crates/proc-macro2/tests/comments.rs
  - external/rust/android-crates-io/crates/proc-macro2/tests/features.rs
  - external/rust/android-crates-io/crates/proc-macro2/tests/marker.rs
  - external/rust/android-crates-io/crates/proc-macro2/tests/test.rs
  - external/rust/android-crates-io/crates/proc-macro2/tests/test_fmt.rs
  - external/rust/android-crates-io/crates/proc-macro2/tests/test_size.rs

config:
  ninja-file: linux_glibc_x86_64_rlib_rlib-std.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/proc-macro2/libproc_macro2/linux_glibc_x86_64_rlib_rlib-std
