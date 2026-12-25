kind: import

sources:
- kind: aosp_tree
  directory: aosp
  files:
  - external/rust/android-crates-io/crates/zerotrie/src/lib.rs
  - external/rust/android-crates-io/crates/zerotrie/README.md
  - external/rust/android-crates-io/crates/zerotrie/benches/overview.rs
  - external/rust/android-crates-io/crates/zerotrie/examples/first_weekday_for_region.rs
  - external/rust/android-crates-io/crates/zerotrie/src/cursor.rs
  - external/rust/android-crates-io/crates/zerotrie/src/dense.rs
  - external/rust/android-crates-io/crates/zerotrie/src/error.rs
  - external/rust/android-crates-io/crates/zerotrie/src/helpers.rs
  - external/rust/android-crates-io/crates/zerotrie/src/options.rs
  - external/rust/android-crates-io/crates/zerotrie/src/reader.rs
  - external/rust/android-crates-io/crates/zerotrie/src/serde.rs
  - external/rust/android-crates-io/crates/zerotrie/src/varint.rs
  - external/rust/android-crates-io/crates/zerotrie/src/zerotrie.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/branch_meta.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/dense.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/litemap.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/mod.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/slice_indices.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/konst/builder.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/konst/mod.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/konst/store.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/nonconst/builder.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/nonconst/mod.rs
  - external/rust/android-crates-io/crates/zerotrie/src/builder/nonconst/store.rs
  - external/rust/android-crates-io/crates/zerotrie/src/byte_phf/builder.rs
  - external/rust/android-crates-io/crates/zerotrie/src/byte_phf/cached_owned.rs
  - external/rust/android-crates-io/crates/zerotrie/src/byte_phf/mod.rs
  - external/rust/android-crates-io/crates/zerotrie/tests/asciitrie_test.rs
  - external/rust/android-crates-io/crates/zerotrie/tests/builder_test.rs
  - external/rust/android-crates-io/crates/zerotrie/tests/dense_test.rs
  - external/rust/android-crates-io/crates/zerotrie/tests/derive_test.rs
  - external/rust/android-crates-io/crates/zerotrie/tests/ignorecase_test.rs
  - external/rust/android-crates-io/crates/zerotrie/tests/locale_aux_test.rs
  - external/rust/android-crates-io/crates/zerotrie/tests/data/data.rs
