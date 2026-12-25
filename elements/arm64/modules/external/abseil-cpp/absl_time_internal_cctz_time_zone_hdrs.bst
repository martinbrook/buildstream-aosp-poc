kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_time_internal_cctz_time_zone_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/time/internal/cctz/include/cctz/time_zone.h
  - external/abseil-cpp/absl/time/internal/cctz/include/cctz/zone_info_source.h
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_fixed.h
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_if.h
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_impl.h
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_info.h
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_libc.h
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_posix.h
  - external/abseil-cpp/absl/time/internal/cctz/src/tzfile.h
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_name_win.h

config:
  ninja-file: absl_time_internal_cctz_time_zone_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_time_internal_cctz_time_zone_hdrs
