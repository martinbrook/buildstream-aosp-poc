kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_base_config_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/base/config.h
  - external/abseil-cpp/absl/base/options.h
  - external/abseil-cpp/absl/base/policy_checks.h

config:
  ninja-file: absl_base_config_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_base_config_hdrs
