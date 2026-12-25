kind: import

runtime-depends:
- arm64/headers/external/protobuf/upb/reflection/cmake.bst
- arm64/headers/external/protobuf/upb/reflection/internal.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/upb/reflection
  except:
  - external/protobuf/upb/reflection/cmake
  - external/protobuf/upb/reflection/internal
