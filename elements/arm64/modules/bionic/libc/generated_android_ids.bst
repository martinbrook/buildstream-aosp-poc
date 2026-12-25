kind: aosp_ninja

build-depends:
- android-tools/base.bst
- arm64/modules/build/make/tools/fs_config/fs_config_generator/linux_glibc_x86_64.bst

sources:
- kind: local
  path: elements/arm64/modules/bionic/libc/generated_android_ids.ninja
- kind: aosp_tree
  files:
  - system/core/libcutils/include/private/android_filesystem_config.h

config:
  ninja-file: generated_android_ids.ninja
  output: out/soong/.intermediates/bionic/libc/generated_android_ids
