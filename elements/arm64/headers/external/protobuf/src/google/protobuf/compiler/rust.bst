kind: import

runtime-depends:
- arm64/headers/external/protobuf/src/google/protobuf/compiler/rust/accessors.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/src/google/protobuf/compiler/rust
  except:
  - external/protobuf/src/google/protobuf/compiler/rust/accessors
