kind: import

runtime-depends:
- arm64/headers/external/libffi/include.bst
- arm64/headers/external/libffi/linux-arm64.bst
- arm64/headers/external/libffi/src.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/libffi
  except:
  - external/libffi/include
  - external/libffi/linux-arm64
  - external/libffi/src
