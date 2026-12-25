kind: import

runtime-depends:
- arm64/headers/external/abseil-cpp/absl/time/internal/cctz/src.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/abseil-cpp/absl/time
  except:
  - external/abseil-cpp/absl/time/internal/cctz/src
