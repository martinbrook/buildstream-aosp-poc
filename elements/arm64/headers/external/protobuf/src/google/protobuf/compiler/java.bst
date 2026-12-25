kind: import

runtime-depends:
- arm64/headers/external/protobuf/src/google/protobuf/compiler/java/full.bst
- arm64/headers/external/protobuf/src/google/protobuf/compiler/java/lite.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/src/google/protobuf/compiler/java
  except:
  - external/protobuf/src/google/protobuf/compiler/java/full
  - external/protobuf/src/google/protobuf/compiler/java/lite
