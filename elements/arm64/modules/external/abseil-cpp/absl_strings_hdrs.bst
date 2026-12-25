kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_strings_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/strings/ascii.h
  - external/abseil-cpp/absl/strings/charconv.h
  - external/abseil-cpp/absl/strings/escaping.h
  - external/abseil-cpp/absl/strings/has_absl_stringify.h
  - external/abseil-cpp/absl/strings/internal/damerau_levenshtein_distance.h
  - external/abseil-cpp/absl/strings/internal/string_constant.h
  - external/abseil-cpp/absl/strings/match.h
  - external/abseil-cpp/absl/strings/numbers.h
  - external/abseil-cpp/absl/strings/str_cat.h
  - external/abseil-cpp/absl/strings/str_join.h
  - external/abseil-cpp/absl/strings/str_replace.h
  - external/abseil-cpp/absl/strings/str_split.h
  - external/abseil-cpp/absl/strings/string_view.h
  - external/abseil-cpp/absl/strings/strip.h
  - external/abseil-cpp/absl/strings/substitute.h
  - external/abseil-cpp/absl/strings/internal/charconv_bigint.h
  - external/abseil-cpp/absl/strings/internal/charconv_parse.h
  - external/abseil-cpp/absl/strings/internal/memutil.h
  - external/abseil-cpp/absl/strings/internal/stl_type_traits.h
  - external/abseil-cpp/absl/strings/internal/str_join_internal.h
  - external/abseil-cpp/absl/strings/internal/str_split_internal.h
  - external/abseil-cpp/absl/strings/internal/stringify_sink.h

config:
  ninja-file: absl_strings_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_strings_hdrs
