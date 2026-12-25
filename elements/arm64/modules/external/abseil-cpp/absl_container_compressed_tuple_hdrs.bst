kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_container_compressed_tuple_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/container/internal/compressed_tuple.h

config:
  ninja-file: absl_container_compressed_tuple_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_container_compressed_tuple_hdrs
