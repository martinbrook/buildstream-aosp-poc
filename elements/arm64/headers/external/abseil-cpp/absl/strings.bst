kind: import

runtime-depends:
- arm64/headers/external/abseil-cpp/absl/strings/internal.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/abseil-cpp/absl/strings
  except:
  - external/abseil-cpp/absl/strings/internal
