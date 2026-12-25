kind: import

runtime-depends:
- arm64/headers/external/arm-optimized-routines/math.bst
- arm64/headers/external/arm-optimized-routines/string/aarch64.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/arm-optimized-routines
  except:
  - external/arm-optimized-routines/math
  - external/arm-optimized-routines/string/aarch64
