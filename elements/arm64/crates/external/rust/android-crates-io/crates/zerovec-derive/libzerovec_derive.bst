kind: import

sources:
- kind: aosp_tree
  directory: aosp
  files:
  - external/rust/android-crates-io/crates/zerovec-derive/src/lib.rs
  - external/rust/android-crates-io/crates/zerovec-derive/README.md
  - external/rust/android-crates-io/crates/zerovec-derive/examples/derives.rs
  - external/rust/android-crates-io/crates/zerovec-derive/examples/make.rs
  - external/rust/android-crates-io/crates/zerovec-derive/examples/make_var.rs
  - external/rust/android-crates-io/crates/zerovec-derive/src/make_ule.rs
  - external/rust/android-crates-io/crates/zerovec-derive/src/make_varule.rs
  - external/rust/android-crates-io/crates/zerovec-derive/src/ule.rs
  - external/rust/android-crates-io/crates/zerovec-derive/src/utils.rs
  - external/rust/android-crates-io/crates/zerovec-derive/src/varule.rs
  - external/rust/android-crates-io/crates/zerovec-derive/tests/derive_ule_test.rs
  - external/rust/android-crates-io/crates/zerovec-derive/tests/make_varule_miri_test.rs
  - external/rust/android-crates-io/crates/zerovec-derive/tests/sparse_enum_test.rs
