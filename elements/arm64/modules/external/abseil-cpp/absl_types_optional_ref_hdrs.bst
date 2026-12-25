kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_types_optional_ref_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/types/optional_ref.h

config:
  ninja-file: absl_types_optional_ref_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_types_optional_ref_hdrs
