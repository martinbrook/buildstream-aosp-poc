kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_functional_any_invocable_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/functional/any_invocable.h
  - external/abseil-cpp/absl/functional/internal/any_invocable.h

config:
  ninja-file: absl_functional_any_invocable_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_functional_any_invocable_hdrs
