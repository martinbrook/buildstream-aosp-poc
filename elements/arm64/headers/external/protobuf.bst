kind: import

runtime-depends:
- arm64/headers/external/protobuf/src.bst
- arm64/headers/external/protobuf/third_party/utf8_range.bst
- arm64/headers/external/protobuf/upb/base.bst
- arm64/headers/external/protobuf/upb/hash.bst
- arm64/headers/external/protobuf/upb/mem.bst
- arm64/headers/external/protobuf/upb/message.bst
- arm64/headers/external/protobuf/upb/mini_descriptor.bst
- arm64/headers/external/protobuf/upb/mini_table.bst
- arm64/headers/external/protobuf/upb/reflection.bst
- arm64/headers/external/protobuf/upb/util.bst
- arm64/headers/external/protobuf/upb/wire.bst
- arm64/headers/external/protobuf/upb_generator.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf
  except:
  - external/protobuf/src
  - external/protobuf/third_party/utf8_range
  - external/protobuf/upb/base
  - external/protobuf/upb/hash
  - external/protobuf/upb/mem
  - external/protobuf/upb/message
  - external/protobuf/upb/mini_descriptor
  - external/protobuf/upb/mini_table
  - external/protobuf/upb/reflection
  - external/protobuf/upb/util
  - external/protobuf/upb/wire
  - external/protobuf/upb_generator
