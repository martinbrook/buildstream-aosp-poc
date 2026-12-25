kind: aosp_ninja

build-depends:
- android-tools/base.bst
- arm64/modules/bionic/libc/tools/gensyscalls/linux_glibc_x86_64.bst

sources:
- kind: local
  path: elements/arm64/modules/bionic/libc/syscalls-arm64.ninja
- kind: aosp_tree
  files:
  - bionic/libc/SYSCALLS.TXT

config:
  ninja-file: syscalls-arm64.ninja
  output: out/soong/.intermediates/bionic/libc/syscalls-arm64
