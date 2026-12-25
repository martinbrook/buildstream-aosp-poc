kind: import

runtime-depends:
- arm64/headers/external/zstd/lib.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/zstd
  except:
  - external/zstd/lib
