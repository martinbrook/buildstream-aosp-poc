kind: import

sources:
- kind: aosp_tree
  directory: aosp
  files:
  - external/rust/android-crates-io/crates/yoke/src/lib.rs
  - external/rust/android-crates-io/crates/yoke/README.md
  - external/rust/android-crates-io/crates/yoke/src/cartable_ptr.rs
  - external/rust/android-crates-io/crates/yoke/src/either.rs
  - external/rust/android-crates-io/crates/yoke/src/erased.rs
  - external/rust/android-crates-io/crates/yoke/src/kinda_sorta_dangling.rs
  - external/rust/android-crates-io/crates/yoke/src/macro_impls.rs
  - external/rust/android-crates-io/crates/yoke/src/utils.rs
  - external/rust/android-crates-io/crates/yoke/src/yoke.rs
  - external/rust/android-crates-io/crates/yoke/src/yokeable.rs
  - external/rust/android-crates-io/crates/yoke/src/zero_from.rs
  - external/rust/android-crates-io/crates/yoke/tests/bincode.rs
  - external/rust/android-crates-io/crates/yoke/tests/miri.rs
