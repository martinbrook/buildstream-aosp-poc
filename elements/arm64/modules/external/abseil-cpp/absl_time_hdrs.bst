kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_time_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/time/civil_time.h
  - external/abseil-cpp/absl/time/clock.h
  - external/abseil-cpp/absl/time/time.h
  - external/abseil-cpp/absl/time/internal/get_current_time_chrono.inc
  - external/abseil-cpp/absl/time/internal/get_current_time_posix.inc

config:
  ninja-file: absl_time_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_time_hdrs
