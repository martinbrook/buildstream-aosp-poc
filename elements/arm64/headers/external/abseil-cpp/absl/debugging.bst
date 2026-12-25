kind: import

runtime-depends:
- arm64/headers/external/abseil-cpp/absl/debugging/internal.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/abseil-cpp/absl/debugging
  except:
  - external/abseil-cpp/absl/debugging/internal
