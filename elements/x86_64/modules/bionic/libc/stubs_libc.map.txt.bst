kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/x86_64/modules/bionic/libc/stubs_libc.map.txt.ninja
- kind: aosp_tree
  files:
  - bionic/libc/libc.map.txt

config:
  ninja-file: stubs_libc.map.txt.ninja
  output: out/soong/.intermediates/bionic/libc/stubs_libc.map.txt
