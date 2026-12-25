kind: import

runtime-depends:
- x86_64/headers/external/libffi/include.bst
- x86_64/headers/external/libffi/linux-x86.bst
- x86_64/headers/external/libffi/src.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/libffi
  except:
  - external/libffi/include
  - external/libffi/linux-x86
  - external/libffi/src
