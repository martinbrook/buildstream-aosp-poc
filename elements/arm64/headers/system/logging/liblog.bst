kind: import

runtime-depends:
- arm64/headers/system/logging/liblog/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - system/logging/liblog
  except:
  - system/logging/liblog/include
