kind: import

sources:
- kind: aosp_tree
  directory: aosp
  files:
  - external/rust/android-crates-io/crates/litemap/src/lib.rs
  - external/rust/android-crates-io/crates/litemap/README.md
  - external/rust/android-crates-io/crates/litemap/benches/litemap.rs
  - external/rust/android-crates-io/crates/litemap/examples/language_names_hash_map.rs
  - external/rust/android-crates-io/crates/litemap/examples/language_names_lite_map.rs
  - external/rust/android-crates-io/crates/litemap/examples/litemap_bincode.rs
  - external/rust/android-crates-io/crates/litemap/examples/litemap_postcard.rs
  - external/rust/android-crates-io/crates/litemap/src/databake.rs
  - external/rust/android-crates-io/crates/litemap/src/map.rs
  - external/rust/android-crates-io/crates/litemap/src/serde.rs
  - external/rust/android-crates-io/crates/litemap/src/serde_helpers.rs
  - external/rust/android-crates-io/crates/litemap/src/testing.rs
  - external/rust/android-crates-io/crates/litemap/src/store/mod.rs
  - external/rust/android-crates-io/crates/litemap/src/store/slice_impl.rs
  - external/rust/android-crates-io/crates/litemap/src/store/vec_impl.rs
  - external/rust/android-crates-io/crates/litemap/tests/rkyv.rs
  - external/rust/android-crates-io/crates/litemap/tests/serde.rs
  - external/rust/android-crates-io/crates/litemap/tests/store.rs
