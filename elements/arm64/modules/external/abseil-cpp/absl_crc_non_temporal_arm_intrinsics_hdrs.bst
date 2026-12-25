kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_crc_non_temporal_arm_intrinsics_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/crc/internal/non_temporal_arm_intrinsics.h

config:
  ninja-file: absl_crc_non_temporal_arm_intrinsics_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_crc_non_temporal_arm_intrinsics_hdrs
