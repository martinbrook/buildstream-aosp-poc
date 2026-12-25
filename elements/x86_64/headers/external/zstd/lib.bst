kind: import

runtime-depends:
- x86_64/headers/external/zstd/lib/common.bst
- x86_64/headers/external/zstd/lib/compress.bst
- x86_64/headers/external/zstd/lib/decompress.bst
- x86_64/headers/external/zstd/lib/deprecated.bst
- x86_64/headers/external/zstd/lib/dictBuilder.bst
- x86_64/headers/external/zstd/lib/legacy.bst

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
