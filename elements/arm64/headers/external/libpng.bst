kind: import

runtime-depends:
- arm64/headers/external/libpng/arm.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/libpng
  except:
  - external/libpng/arm
