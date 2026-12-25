kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_base_log_severity_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/base/log_severity.h

config:
  ninja-file: absl_base_log_severity_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_base_log_severity_hdrs
