kind: import

runtime-depends:
- arm64/headers/external/abseil-cpp/absl/crc/internal.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/abseil-cpp/absl/crc
  except:
  - external/abseil-cpp/absl/crc/internal
