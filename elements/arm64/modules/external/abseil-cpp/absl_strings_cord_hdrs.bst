kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_strings_cord_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/strings/cord.h
  - external/abseil-cpp/absl/strings/cord_buffer.h
  - external/abseil-cpp/absl/strings/cord_analysis.h

config:
  ninja-file: absl_strings_cord_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_strings_cord_hdrs
