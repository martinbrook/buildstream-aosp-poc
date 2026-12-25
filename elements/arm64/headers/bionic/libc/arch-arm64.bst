kind: import

runtime-depends:
- arm64/headers/bionic/libc/arch-arm64/bionic.bst
- arm64/headers/bionic/libc/arch-arm64/oryon.bst
- arm64/headers/bionic/libc/arch-arm64/string.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - bionic/libc/arch-arm64
  except:
  - bionic/libc/arch-arm64/bionic
  - bionic/libc/arch-arm64/oryon
  - bionic/libc/arch-arm64/string
