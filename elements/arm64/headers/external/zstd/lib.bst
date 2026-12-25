kind: import

runtime-depends:
- arm64/headers/external/zstd/lib/common.bst
- arm64/headers/external/zstd/lib/compress.bst
- arm64/headers/external/zstd/lib/decompress.bst
- arm64/headers/external/zstd/lib/deprecated.bst
- arm64/headers/external/zstd/lib/dictBuilder.bst
- arm64/headers/external/zstd/lib/legacy.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/zstd/lib
  except:
  - external/zstd/lib/common
  - external/zstd/lib/compress
  - external/zstd/lib/decompress
  - external/zstd/lib/deprecated
  - external/zstd/lib/dictBuilder
  - external/zstd/lib/legacy
