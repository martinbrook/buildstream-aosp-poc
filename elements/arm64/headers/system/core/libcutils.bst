kind: import

runtime-depends:
- arm64/headers/system/core/libcutils/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - system/core/libcutils
  except:
  - system/core/libcutils/include
