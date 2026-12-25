kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/external/abseil-cpp/absl_crc_non_temporal_arm_intrinsics/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_config/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_core_headers/linux_glibc_x86_64_static.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_crc_non_temporal_memcpy/linux_glibc_x86_64_static.ninja

config:
  ninja-file: linux_glibc_x86_64_static.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_crc_non_temporal_memcpy/linux_glibc_x86_64_static
