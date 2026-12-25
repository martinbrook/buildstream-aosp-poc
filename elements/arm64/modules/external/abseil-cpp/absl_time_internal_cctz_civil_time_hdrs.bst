kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_time_internal_cctz_civil_time_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/time/internal/cctz/include/cctz/civil_time.h
  - external/abseil-cpp/absl/time/internal/cctz/include/cctz/civil_time_detail.h

config:
  ninja-file: absl_time_internal_cctz_civil_time_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_time_internal_cctz_civil_time_hdrs
