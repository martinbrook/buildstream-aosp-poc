kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_synchronization_kernel_timeout_internal_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/synchronization/internal/kernel_timeout.h

config:
  ninja-file: absl_synchronization_kernel_timeout_internal_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_synchronization_kernel_timeout_internal_hdrs
