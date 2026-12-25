kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_base_dynamic_annotations_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/base/dynamic_annotations.h
  - external/abseil-cpp/absl/base/internal/dynamic_annotations.h

config:
  ninja-file: absl_base_dynamic_annotations_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_base_dynamic_annotations_hdrs
