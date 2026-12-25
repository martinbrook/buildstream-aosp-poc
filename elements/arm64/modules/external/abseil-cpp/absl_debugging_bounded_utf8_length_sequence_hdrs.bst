kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_debugging_bounded_utf8_length_sequence_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/debugging/internal/bounded_utf8_length_sequence.h

config:
  ninja-file: absl_debugging_bounded_utf8_length_sequence_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_debugging_bounded_utf8_length_sequence_hdrs
