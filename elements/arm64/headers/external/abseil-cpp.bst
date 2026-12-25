kind: import

runtime-depends:
- arm64/headers/external/abseil-cpp/absl/base.bst
- arm64/headers/external/abseil-cpp/absl/container/internal.bst
- arm64/headers/external/abseil-cpp/absl/crc.bst
- arm64/headers/external/abseil-cpp/absl/debugging.bst
- arm64/headers/external/abseil-cpp/absl/hash/internal.bst
- arm64/headers/external/abseil-cpp/absl/log.bst
- arm64/headers/external/abseil-cpp/absl/numeric.bst
- arm64/headers/external/abseil-cpp/absl/profiling/internal.bst
- arm64/headers/external/abseil-cpp/absl/status.bst
- arm64/headers/external/abseil-cpp/absl/strings.bst
- arm64/headers/external/abseil-cpp/absl/synchronization.bst
- arm64/headers/external/abseil-cpp/absl/time.bst
- arm64/headers/external/abseil-cpp/absl/types.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/abseil-cpp
  except:
  - external/abseil-cpp/absl/base
  - external/abseil-cpp/absl/container/internal
  - external/abseil-cpp/absl/crc
  - external/abseil-cpp/absl/debugging
  - external/abseil-cpp/absl/hash/internal
  - external/abseil-cpp/absl/log
  - external/abseil-cpp/absl/numeric
  - external/abseil-cpp/absl/profiling/internal
  - external/abseil-cpp/absl/status
  - external/abseil-cpp/absl/strings
  - external/abseil-cpp/absl/synchronization
  - external/abseil-cpp/absl/time
  - external/abseil-cpp/absl/types
