kind: import

runtime-depends:
- x86_64/headers/bionic/libc/arch-common/bionic.bst
- x86_64/headers/bionic/libc/async_safe/include.bst
- x86_64/headers/bionic/libc/bionic.bst
- x86_64/headers/bionic/libc/include.bst
- x86_64/headers/bionic/libc/kernel/android/scsi.bst
- x86_64/headers/bionic/libc/kernel/android/uapi.bst
- x86_64/headers/bionic/libc/kernel/uapi.bst
- x86_64/headers/bionic/libc/platform.bst
- x86_64/headers/bionic/libc/private.bst
- x86_64/headers/bionic/libc/system_properties/include.bst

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
