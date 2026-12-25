kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_strings_str_format_internal_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/strings/internal/str_format/arg.h
  - external/abseil-cpp/absl/strings/internal/str_format/bind.h
  - external/abseil-cpp/absl/strings/internal/str_format/checker.h
  - external/abseil-cpp/absl/strings/internal/str_format/constexpr_parser.h
  - external/abseil-cpp/absl/strings/internal/str_format/extension.h
  - external/abseil-cpp/absl/strings/internal/str_format/float_conversion.h
  - external/abseil-cpp/absl/strings/internal/str_format/output.h
  - external/abseil-cpp/absl/strings/internal/str_format/parser.h

config:
  ninja-file: absl_strings_str_format_internal_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_strings_str_format_internal_hdrs
