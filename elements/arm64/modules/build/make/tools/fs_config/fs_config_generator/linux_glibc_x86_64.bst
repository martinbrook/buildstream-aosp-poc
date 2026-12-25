kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/build/make/tools/fs_config/fs_config_generator/linux_glibc_x86_64.ninja
- kind: aosp_tree
  files:
  - build/make/tools/fs_config/fs_config_generator.py

config:
  ninja-file: linux_glibc_x86_64.ninja
  output: out/soong/.intermediates/build/make/tools/fs_config/fs_config_generator/linux_glibc_x86_64
  installs:
    out/host/linux-x86/python/fs_config_generator/fs_config_generator.pyc: out/soong/.intermediates/build/make/tools/fs_config/fs_config_generator/linux_glibc_x86_64/python/fs_config_generator.pyc
    out/host/linux-x86/bin/fs_config_generator: out/soong/.intermediates/build/make/tools/fs_config/fs_config_generator/linux_glibc_x86_64/fs_config_generator
