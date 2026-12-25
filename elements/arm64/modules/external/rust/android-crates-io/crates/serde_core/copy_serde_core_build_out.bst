kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/rust/android-crates-io/crates/serde_core/copy_serde_core_build_out.ninja
- kind: aosp_tree
  files:
  - external/rust/android-crates-io/crates/serde_core/out/private.rs

config:
  ninja-file: copy_serde_core_build_out.ninja
  output: out/soong/.intermediates/external/rust/android-crates-io/crates/serde_core/copy_serde_core_build_out
