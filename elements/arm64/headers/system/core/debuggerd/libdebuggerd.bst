kind: import

runtime-depends:
- arm64/headers/system/core/debuggerd/libdebuggerd/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - system/core/debuggerd/libdebuggerd
  except:
  - system/core/debuggerd/libdebuggerd/include
