kind: import

runtime-depends:
- arm64/headers/external/gwp_asan/gwp_asan.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/gwp_asan
  except:
  - external/gwp_asan/gwp_asan
