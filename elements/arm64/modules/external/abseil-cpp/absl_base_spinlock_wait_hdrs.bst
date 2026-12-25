kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_base_spinlock_wait_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/base/internal/spinlock_wait.h
  - external/abseil-cpp/absl/base/internal/spinlock_akaros.inc
  - external/abseil-cpp/absl/base/internal/spinlock_linux.inc
  - external/abseil-cpp/absl/base/internal/spinlock_posix.inc
  - external/abseil-cpp/absl/base/internal/spinlock_win32.inc

config:
  ninja-file: absl_base_spinlock_wait_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_base_spinlock_wait_hdrs
