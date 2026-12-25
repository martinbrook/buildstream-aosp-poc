kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_debugging_demangle_internal_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/debugging/internal/demangle.h

config:
  ninja-file: absl_debugging_demangle_internal_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_debugging_demangle_internal_hdrs
