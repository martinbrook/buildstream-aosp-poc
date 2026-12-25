kind: import

runtime-depends:
- arm64/headers/external/protobuf/upb/mini_table/internal.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/upb/mini_table
  except:
  - external/protobuf/upb/mini_table/internal
