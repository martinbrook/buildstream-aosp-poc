kind: import

runtime-depends:
- arm64/headers/external/protobuf/src/google/protobuf/json/internal.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/src/google/protobuf/json
  except:
  - external/protobuf/src/google/protobuf/json/internal
