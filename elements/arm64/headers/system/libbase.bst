kind: import

runtime-depends:
- arm64/headers/system/libbase/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - system/libbase
  except:
  - system/libbase/include
