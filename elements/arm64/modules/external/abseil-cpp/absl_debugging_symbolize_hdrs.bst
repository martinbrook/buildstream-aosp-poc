kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_debugging_symbolize_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/debugging/internal/symbolize.h
  - external/abseil-cpp/absl/debugging/symbolize.h
  - external/abseil-cpp/absl/debugging/symbolize_darwin.inc
  - external/abseil-cpp/absl/debugging/symbolize_elf.inc
  - external/abseil-cpp/absl/debugging/symbolize_emscripten.inc
  - external/abseil-cpp/absl/debugging/symbolize_unimplemented.inc
  - external/abseil-cpp/absl/debugging/symbolize_win32.inc

config:
  ninja-file: absl_debugging_symbolize_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_debugging_symbolize_hdrs
