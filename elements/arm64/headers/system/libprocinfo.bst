kind: import

runtime-depends:
- arm64/headers/system/libprocinfo/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - system/libprocinfo
  except:
  - system/libprocinfo/include
