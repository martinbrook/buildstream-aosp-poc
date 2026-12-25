kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_synchronization_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/synchronization/barrier.h
  - external/abseil-cpp/absl/synchronization/blocking_counter.h
  - external/abseil-cpp/absl/synchronization/internal/create_thread_identity.h
  - external/abseil-cpp/absl/synchronization/internal/futex.h
  - external/abseil-cpp/absl/synchronization/internal/futex_waiter.h
  - external/abseil-cpp/absl/synchronization/internal/per_thread_sem.h
  - external/abseil-cpp/absl/synchronization/internal/pthread_waiter.h
  - external/abseil-cpp/absl/synchronization/internal/sem_waiter.h
  - external/abseil-cpp/absl/synchronization/internal/stdcpp_waiter.h
  - external/abseil-cpp/absl/synchronization/internal/waiter.h
  - external/abseil-cpp/absl/synchronization/internal/waiter_base.h
  - external/abseil-cpp/absl/synchronization/internal/win32_waiter.h
  - external/abseil-cpp/absl/synchronization/mutex.h
  - external/abseil-cpp/absl/synchronization/notification.h

config:
  ninja-file: absl_synchronization_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_synchronization_hdrs
