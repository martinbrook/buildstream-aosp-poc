kind: import

runtime-depends:
- x86_64/headers/bionic/libc/kernel/uapi/asm-x86.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - bionic/libc/kernel/uapi
  except:
  - bionic/libc/kernel/uapi/asm-x86
