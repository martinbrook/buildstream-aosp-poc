kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_base_cycleclock_internal_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/base/internal/cycleclock_config.h
  - external/abseil-cpp/absl/base/internal/unscaledcycleclock_config.h

config:
  ninja-file: absl_base_cycleclock_internal_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_base_cycleclock_internal_hdrs
