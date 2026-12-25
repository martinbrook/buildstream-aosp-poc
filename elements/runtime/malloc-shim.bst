# Works around a problem of bionic-x86_64.bst, see examples/malloc-shim/malloc.c

kind: script

build-depends:
- android-tools/base.bst
- x86_64/workstation.bst

(@):
- include/install.yml
