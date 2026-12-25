kind: import

runtime-depends:
- arm64/headers/system/libziparchive/incfs_support/include.bst
- arm64/headers/system/libziparchive/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - system/libziparchive
  except:
  - system/libziparchive/incfs_support/include
  - system/libziparchive/include
