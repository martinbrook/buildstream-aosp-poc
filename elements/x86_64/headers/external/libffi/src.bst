kind: import

runtime-depends:
- x86_64/headers/external/libffi/src/x86.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/libffi/src
  except:
  - external/libffi/src/x86
