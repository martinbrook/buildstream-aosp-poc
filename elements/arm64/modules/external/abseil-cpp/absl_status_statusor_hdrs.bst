kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_status_statusor_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/status/statusor.h
  - external/abseil-cpp/absl/status/internal/statusor_internal.h

config:
  ninja-file: absl_status_statusor_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_status_statusor_hdrs
