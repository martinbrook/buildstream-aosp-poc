kind: import

runtime-depends:
- x86_64/headers/external/libpng/intel.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/libpng
  except:
  - external/libpng/intel
