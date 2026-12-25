kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_debugging_debugging_internal_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/debugging/internal/address_is_readable.h
  - external/abseil-cpp/absl/debugging/internal/addresses.h
  - external/abseil-cpp/absl/debugging/internal/elf_mem_image.h
  - external/abseil-cpp/absl/debugging/internal/vdso_support.h

config:
  ninja-file: absl_debugging_debugging_internal_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_debugging_debugging_internal_hdrs
