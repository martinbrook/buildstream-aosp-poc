kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_container_common_policy_traits_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/container/internal/common_policy_traits.h

config:
  ninja-file: absl_container_common_policy_traits_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_container_common_policy_traits_hdrs
