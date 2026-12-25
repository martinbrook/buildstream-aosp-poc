kind: import

runtime-depends:
- arm64/headers/bionic/linker/arch/arm64.bst
- arm64/headers/bionic/linker/arch/arm_neon.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - bionic/linker
  except:
  - bionic/linker/arch/arm64
  - bionic/linker/arch/arm_neon
