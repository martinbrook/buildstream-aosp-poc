kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_container_btree_hdrs.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/container/btree_map.h
  - external/abseil-cpp/absl/container/btree_set.h
  - external/abseil-cpp/absl/container/internal/btree.h
  - external/abseil-cpp/absl/container/internal/btree_container.h

config:
  ninja-file: absl_container_btree_hdrs.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_container_btree_hdrs
