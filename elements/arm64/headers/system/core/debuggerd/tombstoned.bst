kind: import

runtime-depends:
- arm64/headers/system/core/debuggerd/tombstoned/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - system/core/debuggerd/tombstoned
  except:
  - system/core/debuggerd/tombstoned/include
