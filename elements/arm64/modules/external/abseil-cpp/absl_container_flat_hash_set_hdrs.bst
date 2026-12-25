kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_container_flat_hash_set_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/container/flat_hash_set.h

config:
  ninja-file: absl_container_flat_hash_set_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_container_flat_hash_set_hdrs
