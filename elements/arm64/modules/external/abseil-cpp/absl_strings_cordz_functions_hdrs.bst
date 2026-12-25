kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_strings_cordz_functions_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/strings/internal/cordz_functions.h

config:
  ninja-file: absl_strings_cordz_functions_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_strings_cordz_functions_hdrs
