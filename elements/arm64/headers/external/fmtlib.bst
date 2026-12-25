kind: import

runtime-depends:
- arm64/headers/external/fmtlib/include.bst
- arm64/headers/external/fmtlib/src.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/fmtlib
  except:
  - external/fmtlib/include
  - external/fmtlib/src
