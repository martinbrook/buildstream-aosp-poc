kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/bionic/libc/tools/gensyscalls/linux_glibc_x86_64.ninja
- kind: aosp_tree
  files:
  - bionic/libc/tools/gensyscalls.py

config:
  ninja-file: linux_glibc_x86_64.ninja
  output: out/soong/.intermediates/bionic/libc/tools/gensyscalls/linux_glibc_x86_64
  installs:
    out/host/linux-x86/python/gensyscalls/gensyscalls.pyc: out/soong/.intermediates/bionic/libc/tools/gensyscalls/linux_glibc_x86_64/python/gensyscalls.pyc
    out/host/linux-x86/bin/gensyscalls: out/soong/.intermediates/bionic/libc/tools/gensyscalls/linux_glibc_x86_64/gensyscalls
