kind: import

runtime-depends:
- arm64/headers/bionic/libm/upstream-freebsd/android/include.bst
- arm64/headers/bionic/libm/upstream-freebsd/lib/msun/ld128.bst
- arm64/headers/bionic/libm/upstream-freebsd/lib/msun/src.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - bionic/libm
  except:
  - bionic/libm/upstream-freebsd/android/include
  - bionic/libm/upstream-freebsd/lib/msun/ld128
  - bionic/libm/upstream-freebsd/lib/msun/src
