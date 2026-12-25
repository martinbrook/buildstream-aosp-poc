kind: import

runtime-depends:
- arm64/headers/external/protobuf/upb/mini_descriptor/internal.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/upb/mini_descriptor
  except:
  - external/protobuf/upb/mini_descriptor/internal
