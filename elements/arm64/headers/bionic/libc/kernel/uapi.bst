kind: import

runtime-depends:
- arm64/headers/bionic/libc/kernel/uapi/asm-arm64.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - bionic/libc/kernel/uapi
  except:
  - bionic/libc/kernel/uapi/asm-arm64
