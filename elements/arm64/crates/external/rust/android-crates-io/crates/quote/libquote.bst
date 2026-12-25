kind: import

sources:
- kind: aosp_tree
  directory: aosp
  files:
  - external/rust/android-crates-io/crates/quote/src/lib.rs
  - external/rust/android-crates-io/crates/quote/README.md
  - external/rust/android-crates-io/crates/quote/build.rs
  - external/rust/android-crates-io/crates/quote/src/ext.rs
  - external/rust/android-crates-io/crates/quote/src/format.rs
  - external/rust/android-crates-io/crates/quote/src/ident_fragment.rs
  - external/rust/android-crates-io/crates/quote/src/runtime.rs
  - external/rust/android-crates-io/crates/quote/src/spanned.rs
  - external/rust/android-crates-io/crates/quote/src/to_tokens.rs
  - external/rust/android-crates-io/crates/quote/tests/compiletest.rs
  - external/rust/android-crates-io/crates/quote/tests/test.rs
  - external/rust/android-crates-io/crates/quote/tests/ui/does-not-have-iter-interpolated-dup.rs
  - external/rust/android-crates-io/crates/quote/tests/ui/does-not-have-iter-interpolated.rs
  - external/rust/android-crates-io/crates/quote/tests/ui/does-not-have-iter-separated.rs
  - external/rust/android-crates-io/crates/quote/tests/ui/does-not-have-iter.rs
  - external/rust/android-crates-io/crates/quote/tests/ui/not-quotable.rs
  - external/rust/android-crates-io/crates/quote/tests/ui/not-repeatable.rs
  - external/rust/android-crates-io/crates/quote/tests/ui/wrong-type-span.rs
