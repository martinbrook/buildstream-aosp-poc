kind: import

runtime-depends:
- arm64/headers/bionic/libc/system_properties/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - bionic/libc/system_properties
  except:
  - bionic/libc/system_properties/include
