kind: import

runtime-depends:
- x86_64/headers/external/pcre/include.bst
- x86_64/headers/external/pcre/src.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/pcre
  except:
  - external/pcre/include
  - external/pcre/src
