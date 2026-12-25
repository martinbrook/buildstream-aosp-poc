kind: import

runtime-depends:
- x86_64/headers/external/expat/expat/lib.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/expat
  except:
  - external/expat/expat/lib
