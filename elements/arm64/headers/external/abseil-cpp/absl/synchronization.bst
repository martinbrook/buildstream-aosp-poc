kind: import

runtime-depends:
- arm64/headers/external/abseil-cpp/absl/synchronization/internal.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/abseil-cpp/absl/synchronization
  except:
  - external/abseil-cpp/absl/synchronization/internal
