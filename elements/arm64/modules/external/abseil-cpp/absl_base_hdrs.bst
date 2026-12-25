kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_base_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/base/call_once.h
  - external/abseil-cpp/absl/base/casts.h
  - external/abseil-cpp/absl/base/internal/cycleclock.h
  - external/abseil-cpp/absl/base/internal/low_level_scheduling.h
  - external/abseil-cpp/absl/base/internal/per_thread_tls.h
  - external/abseil-cpp/absl/base/internal/spinlock.h
  - external/abseil-cpp/absl/base/internal/sysinfo.h
  - external/abseil-cpp/absl/base/internal/thread_identity.h
  - external/abseil-cpp/absl/base/internal/tsan_mutex_interface.h
  - external/abseil-cpp/absl/base/internal/unscaledcycleclock.h

config:
  ninja-file: absl_base_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_base_hdrs
