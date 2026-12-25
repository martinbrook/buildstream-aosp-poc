kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_crc_crc32c_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/crc/crc32c.h
  - external/abseil-cpp/absl/crc/internal/crc32c.h
  - external/abseil-cpp/absl/crc/internal/crc_memcpy.h
  - external/abseil-cpp/absl/crc/internal/crc32c_inline.h

config:
  ninja-file: absl_crc_crc32c_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_crc_crc32c_hdrs
