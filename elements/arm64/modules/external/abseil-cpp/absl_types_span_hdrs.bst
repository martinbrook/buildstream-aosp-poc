kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_types_span_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/types/span.h
  - external/abseil-cpp/absl/types/internal/span.h

config:
  ninja-file: absl_types_span_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_types_span_hdrs
