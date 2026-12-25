kind: import

runtime-depends:
- arm64/headers/bionic/libc/async_safe/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - bionic/libc/async_safe
  except:
  - bionic/libc/async_safe/include
