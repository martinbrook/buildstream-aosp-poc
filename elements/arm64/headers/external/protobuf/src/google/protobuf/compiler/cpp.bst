kind: import

runtime-depends:
- arm64/headers/external/protobuf/src/google/protobuf/compiler/cpp/field_generators.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/src/google/protobuf/compiler/cpp
  except:
  - external/protobuf/src/google/protobuf/compiler/cpp/field_generators
