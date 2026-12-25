kind: import

runtime-depends:
- x86_64/headers/system/core/libcutils/include/cutils.bst
- x86_64/headers/system/core/libcutils/include/private.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - system/core/libcutils/include
  except:
  - system/core/libcutils/include/cutils
  - system/core/libcutils/include/private
