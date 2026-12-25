kind: import

runtime-depends:
- arm64/headers/external/zlib/contrib/bench.bst
- arm64/headers/external/zlib/contrib/optimizations.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/zlib
  except:
  - external/zlib/contrib/bench
  - external/zlib/contrib/optimizations
