kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_log_log_sink_registry_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/log/log_sink_registry.h

config:
  ninja-file: absl_log_log_sink_registry_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_log_log_sink_registry_hdrs
