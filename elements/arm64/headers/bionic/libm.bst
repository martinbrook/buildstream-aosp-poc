kind: import

runtime-depends:
- arm64/headers/bionic/libm/upstream-freebsd/android/include.bst
- arm64/headers/bionic/libm/upstream-freebsd/lib/msun/bsdsrc.bst
- arm64/headers/bionic/libm/upstream-freebsd/lib/msun/ld128.bst
- arm64/headers/bionic/libm/upstream-freebsd/lib/msun/src.bst
- arm64/headers/bionic/libm/upstream-netbsd/lib/libm/complex.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - bionic/libm
  except:
  - bionic/libm/upstream-freebsd/android/include
  - bionic/libm/upstream-freebsd/lib/msun/bsdsrc
  - bionic/libm/upstream-freebsd/lib/msun/ld128
  - bionic/libm/upstream-freebsd/lib/msun/src
  - bionic/libm/upstream-netbsd/lib/libm/complex
