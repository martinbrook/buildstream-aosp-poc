kind: import

runtime-depends:
- arm64/headers/external/arm-optimized-routines/math/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/arm-optimized-routines/math
  except:
  - external/arm-optimized-routines/math/include
