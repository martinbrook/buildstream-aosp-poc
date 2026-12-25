kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_debugging_stacktrace_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/debugging/stacktrace.h
  - external/abseil-cpp/absl/debugging/internal/stacktrace_aarch64-inl.inc
  - external/abseil-cpp/absl/debugging/internal/stacktrace_arm-inl.inc
  - external/abseil-cpp/absl/debugging/internal/stacktrace_config.h
  - external/abseil-cpp/absl/debugging/internal/stacktrace_emscripten-inl.inc
  - external/abseil-cpp/absl/debugging/internal/stacktrace_generic-inl.inc
  - external/abseil-cpp/absl/debugging/internal/stacktrace_powerpc-inl.inc
  - external/abseil-cpp/absl/debugging/internal/stacktrace_riscv-inl.inc
  - external/abseil-cpp/absl/debugging/internal/stacktrace_unimplemented-inl.inc
  - external/abseil-cpp/absl/debugging/internal/stacktrace_win32-inl.inc
  - external/abseil-cpp/absl/debugging/internal/stacktrace_x86-inl.inc

config:
  ninja-file: absl_debugging_stacktrace_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_debugging_stacktrace_hdrs
