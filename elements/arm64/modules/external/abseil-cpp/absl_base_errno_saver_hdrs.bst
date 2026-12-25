kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_base_errno_saver_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/base/internal/errno_saver.h

config:
  ninja-file: absl_base_errno_saver_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_base_errno_saver_hdrs
