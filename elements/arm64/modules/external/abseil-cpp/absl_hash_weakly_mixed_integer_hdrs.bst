kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_hash_weakly_mixed_integer_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/hash/internal/weakly_mixed_integer.h

config:
  ninja-file: absl_hash_weakly_mixed_integer_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_hash_weakly_mixed_integer_hdrs
