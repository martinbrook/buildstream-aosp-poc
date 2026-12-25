kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_strings_cord_internal_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/strings/internal/cord_data_edge.h
  - external/abseil-cpp/absl/strings/internal/cord_internal.h
  - external/abseil-cpp/absl/strings/internal/cord_rep_btree.h
  - external/abseil-cpp/absl/strings/internal/cord_rep_btree_navigator.h
  - external/abseil-cpp/absl/strings/internal/cord_rep_btree_reader.h
  - external/abseil-cpp/absl/strings/internal/cord_rep_consume.h
  - external/abseil-cpp/absl/strings/internal/cord_rep_crc.h
  - external/abseil-cpp/absl/strings/internal/cord_rep_flat.h

config:
  ninja-file: absl_strings_cord_internal_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_strings_cord_internal_hdrs
