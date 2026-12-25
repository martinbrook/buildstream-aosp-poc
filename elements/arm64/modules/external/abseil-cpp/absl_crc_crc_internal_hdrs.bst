kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_crc_crc_internal_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/crc/internal/crc.h
  - external/abseil-cpp/absl/crc/internal/crc32_x86_arm_combined_simd.h
  - external/abseil-cpp/absl/crc/internal/crc_internal.h

config:
  ninja-file: absl_crc_crc_internal_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_crc_crc_internal_hdrs
