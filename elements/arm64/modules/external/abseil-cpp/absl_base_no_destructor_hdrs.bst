kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_base_no_destructor_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/base/no_destructor.h

config:
  ninja-file: absl_base_no_destructor_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_base_no_destructor_hdrs
