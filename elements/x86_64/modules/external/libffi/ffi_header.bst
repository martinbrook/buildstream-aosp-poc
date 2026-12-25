kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/x86_64/modules/external/libffi/ffi_header.ninja
- kind: aosp_tree
  files:
  - external/libffi/include/ffi.h.in
  - external/libffi/gen_ffi_header.sh

config:
  ninja-file: ffi_header.ninja
  output: out/soong/.intermediates/external/libffi/ffi_header
