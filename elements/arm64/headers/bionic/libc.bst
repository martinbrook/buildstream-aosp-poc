kind: import

runtime-depends:
- arm64/headers/bionic/libc/arch-common/bionic.bst
- arm64/headers/bionic/libc/async_safe/include.bst
- arm64/headers/bionic/libc/bionic.bst
- arm64/headers/bionic/libc/include.bst
- arm64/headers/bionic/libc/kernel/android/scsi.bst
- arm64/headers/bionic/libc/kernel/android/uapi.bst
- arm64/headers/bionic/libc/kernel/uapi.bst
- arm64/headers/bionic/libc/platform.bst
- arm64/headers/bionic/libc/private.bst
- arm64/headers/bionic/libc/system_properties/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - bionic/libc
  except:
  - bionic/libc/arch-common/bionic
  - bionic/libc/async_safe/include
  - bionic/libc/bionic
  - bionic/libc/include
  - bionic/libc/kernel/android/scsi
  - bionic/libc/kernel/android/uapi
  - bionic/libc/kernel/uapi
  - bionic/libc/platform
  - bionic/libc/private
  - bionic/libc/system_properties/include
