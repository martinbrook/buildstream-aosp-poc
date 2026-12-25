kind: import

runtime-depends:
- arm64/headers/external/libffi/src/aarch64.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/libffi/src
  except:
  - external/libffi/src/aarch64
