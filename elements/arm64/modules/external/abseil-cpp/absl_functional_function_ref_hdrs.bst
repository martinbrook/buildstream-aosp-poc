kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_functional_function_ref_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/functional/function_ref.h
  - external/abseil-cpp/absl/functional/internal/function_ref.h

config:
  ninja-file: absl_functional_function_ref_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_functional_function_ref_hdrs
