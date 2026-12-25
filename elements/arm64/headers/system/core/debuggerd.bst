kind: import

runtime-depends:
- arm64/headers/system/core/debuggerd/common/include.bst
- arm64/headers/system/core/debuggerd/handler.bst
- arm64/headers/system/core/debuggerd/include.bst
- arm64/headers/system/core/debuggerd/libdebuggerd.bst
- arm64/headers/system/core/debuggerd/proto.bst
- arm64/headers/system/core/debuggerd/tombstoned.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - system/core/debuggerd
  except:
  - system/core/debuggerd/common/include
  - system/core/debuggerd/handler
  - system/core/debuggerd/include
  - system/core/debuggerd/libdebuggerd
  - system/core/debuggerd/proto
  - system/core/debuggerd/tombstoned
