kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_profiling_sample_recorder_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/profiling/internal/sample_recorder.h

config:
  ninja-file: absl_profiling_sample_recorder_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_profiling_sample_recorder_hdrs
