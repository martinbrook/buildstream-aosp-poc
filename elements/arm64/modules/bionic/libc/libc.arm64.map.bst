kind: aosp_ninja

build-depends:
- android-tools/base.bst
- arm64/modules/bionic/tools/generate-version-script/linux_glibc_x86_64.bst

sources:
- kind: local
  path: elements/arm64/modules/bionic/libc/libc.arm64.map.ninja
- kind: aosp_tree
  files:
  - bionic/libc/libc.map.txt

config:
  ninja-file: libc.arm64.map.ninja
  output: out/soong/.intermediates/bionic/libc/libc.arm64.map
