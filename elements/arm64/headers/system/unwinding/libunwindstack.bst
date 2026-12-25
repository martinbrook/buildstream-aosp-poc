kind: import

runtime-depends:
- arm64/headers/system/unwinding/libunwindstack/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - system/unwinding/libunwindstack
  except:
  - system/unwinding/libunwindstack/include
