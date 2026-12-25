kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_numeric_int128_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/numeric/int128.h
  - external/abseil-cpp/absl/numeric/int128_have_intrinsic.inc
  - external/abseil-cpp/absl/numeric/int128_no_intrinsic.inc

config:
  ninja-file: absl_numeric_int128_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_numeric_int128_hdrs
