kind: import

runtime-depends:
- arm64/headers/external/protobuf/upb/message/internal.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/upb/message
  except:
  - external/protobuf/upb/message/internal
