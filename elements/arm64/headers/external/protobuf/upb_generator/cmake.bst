kind: import

runtime-depends:
- arm64/headers/external/protobuf/upb_generator/cmake/google/protobuf/compiler.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/upb_generator/cmake
  except:
  - external/protobuf/upb_generator/cmake/google/protobuf/compiler
