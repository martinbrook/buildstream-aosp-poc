kind: import

runtime-depends:
- arm64/headers/external/llvm-libc/src/math/generic.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/llvm-libc
  except:
  - external/llvm-libc/src/math/generic
