kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_numeric_bits_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/numeric/bits.h
  - external/abseil-cpp/absl/numeric/internal/bits.h

config:
  ninja-file: absl_numeric_bits_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_numeric_bits_hdrs
