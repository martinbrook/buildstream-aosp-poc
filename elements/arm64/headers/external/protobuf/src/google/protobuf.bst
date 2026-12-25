kind: import

runtime-depends:
- arm64/headers/external/protobuf/src/google/protobuf/compiler.bst
- arm64/headers/external/protobuf/src/google/protobuf/io.bst
- arm64/headers/external/protobuf/src/google/protobuf/json.bst
- arm64/headers/external/protobuf/src/google/protobuf/stubs.bst
- arm64/headers/external/protobuf/src/google/protobuf/testing.bst
- arm64/headers/external/protobuf/src/google/protobuf/util.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/src/google/protobuf
  except:
  - external/protobuf/src/google/protobuf/compiler
  - external/protobuf/src/google/protobuf/io
  - external/protobuf/src/google/protobuf/json
  - external/protobuf/src/google/protobuf/stubs
  - external/protobuf/src/google/protobuf/testing
  - external/protobuf/src/google/protobuf/util
