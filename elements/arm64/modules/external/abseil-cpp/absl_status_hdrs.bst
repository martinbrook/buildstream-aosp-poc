kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_status_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/status/status.h
  - external/abseil-cpp/absl/status/status_payload_printer.h
  - external/abseil-cpp/absl/status/internal/status_internal.h

config:
  ninja-file: absl_status_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_status_hdrs
