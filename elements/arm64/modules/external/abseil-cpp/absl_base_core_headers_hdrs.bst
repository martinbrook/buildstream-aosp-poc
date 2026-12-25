kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_base_core_headers_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/base/attributes.h
  - external/abseil-cpp/absl/base/const_init.h
  - external/abseil-cpp/absl/base/macros.h
  - external/abseil-cpp/absl/base/optimization.h
  - external/abseil-cpp/absl/base/port.h
  - external/abseil-cpp/absl/base/thread_annotations.h

config:
  ninja-file: absl_base_core_headers_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_base_core_headers_hdrs
