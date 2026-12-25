kind: import

runtime-depends:
- arm64/headers/external/protobuf/upb/wire/internal.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/upb/wire
  except:
  - external/protobuf/upb/wire/internal
