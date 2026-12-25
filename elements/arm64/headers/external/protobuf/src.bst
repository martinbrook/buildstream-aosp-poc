kind: import

runtime-depends:
- arm64/headers/external/protobuf/src/google/protobuf.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/src
  except:
  - external/protobuf/src/google/protobuf
