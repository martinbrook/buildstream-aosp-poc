kind: import

runtime-depends:
- arm64/headers/bionic/libc/upstream-openbsd/android/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - bionic/libc/upstream-openbsd/android
  except:
  - bionic/libc/upstream-openbsd/android/include
