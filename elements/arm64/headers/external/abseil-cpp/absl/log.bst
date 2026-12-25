kind: import

runtime-depends:
- arm64/headers/external/abseil-cpp/absl/log/internal.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/abseil-cpp/absl/log
  except:
  - external/abseil-cpp/absl/log/internal
