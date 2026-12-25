kind: import

sources:
- kind: aosp_tree
  directory: aosp
  files:
  - external/rust/android-crates-io/crates/icu_collections/src/lib.rs
  - external/rust/android-crates-io/crates/icu_collections/README.md
  - external/rust/android-crates-io/crates/icu_collections/benches/codepointtrie.rs
  - external/rust/android-crates-io/crates/icu_collections/benches/iai_cpt.rs
  - external/rust/android-crates-io/crates/icu_collections/benches/inv_list.rs
  - external/rust/android-crates-io/crates/icu_collections/benches/tries/gc_fast.rs
  - external/rust/android-crates-io/crates/icu_collections/benches/tries/gc_small.rs
  - external/rust/android-crates-io/crates/icu_collections/benches/tries/mod.rs
  - external/rust/android-crates-io/crates/icu_collections/src/iterator_utils.rs
  - external/rust/android-crates-io/crates/icu_collections/src/char16trie/mod.rs
  - external/rust/android-crates-io/crates/icu_collections/src/char16trie/trie.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointinvlist/builder.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointinvlist/conversions.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointinvlist/cpinvlist.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointinvlist/mod.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointinvlist/utils.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointinvliststringlist/mod.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointtrie/cptrie.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointtrie/error.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointtrie/impl_const.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointtrie/mod.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointtrie/planes.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointtrie/serde.rs
  - external/rust/android-crates-io/crates/icu_collections/src/codepointtrie/toml.rs
  - external/rust/android-crates-io/crates/icu_collections/tests/char16trie.rs
  - external/rust/android-crates-io/crates/icu_collections/tests/cpt.rs
