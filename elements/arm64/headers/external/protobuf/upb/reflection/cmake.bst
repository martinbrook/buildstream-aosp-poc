kind: import

runtime-depends:
- arm64/headers/external/protobuf/upb/reflection/cmake/google/protobuf.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/upb/reflection/cmake
  except:
  - external/protobuf/upb/reflection/cmake/google/protobuf
