kind: import

runtime-depends:
- x86_64/headers/bionic/libdl/include_private.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - bionic/libdl
  except:
  - bionic/libdl/include_private
