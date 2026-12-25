kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_container_fixed_array_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/container/fixed_array.h

config:
  ninja-file: absl_container_fixed_array_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_container_fixed_array_hdrs
