kind: import

runtime-depends:
- arm64/headers/external/abseil-cpp/absl/strings/internal/str_format.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/abseil-cpp/absl/strings/internal
  except:
  - external/abseil-cpp/absl/strings/internal/str_format
