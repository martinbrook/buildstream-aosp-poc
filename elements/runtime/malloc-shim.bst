# Works around a problem of bionic-x86_64.bst, see sources/malloc-shim/malloc.c

kind: aosp_cc

build-depends:
- base/aosp-sdk.bst

sources:
- kind: local
  path: sources/malloc-shim

variables:
  module-name: libmalloc_shim
  build-type: shared
  srcs: malloc.c
  # Do not turn malloc() and memset() into calloc()
  cflags: -fno-builtin
  stl: none
  external: "false"
