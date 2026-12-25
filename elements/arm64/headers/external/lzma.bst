kind: import

runtime-depends:
- arm64/headers/external/lzma/C.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/lzma
  except:
  - external/lzma/C
