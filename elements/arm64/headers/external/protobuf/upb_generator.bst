kind: import

runtime-depends:
- arm64/headers/external/protobuf/upb_generator/c.bst
- arm64/headers/external/protobuf/upb_generator/cmake.bst
- arm64/headers/external/protobuf/upb_generator/common.bst
- arm64/headers/external/protobuf/upb_generator/minitable.bst
- arm64/headers/external/protobuf/upb_generator/reflection.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/upb_generator
  except:
  - external/protobuf/upb_generator/c
  - external/protobuf/upb_generator/cmake
  - external/protobuf/upb_generator/common
  - external/protobuf/upb_generator/minitable
  - external/protobuf/upb_generator/reflection
