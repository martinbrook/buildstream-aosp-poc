kind: import

runtime-depends:
- arm64/headers/external/abseil-cpp/absl/status/internal.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/abseil-cpp/absl/status
  except:
  - external/abseil-cpp/absl/status/internal
