kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_strings_internal_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/strings/internal/escaping.h
  - external/abseil-cpp/absl/strings/internal/ostringstream.h
  - external/abseil-cpp/absl/strings/internal/resize_uninitialized.h
  - external/abseil-cpp/absl/strings/internal/utf8.h

config:
  ninja-file: absl_strings_internal_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_strings_internal_hdrs
