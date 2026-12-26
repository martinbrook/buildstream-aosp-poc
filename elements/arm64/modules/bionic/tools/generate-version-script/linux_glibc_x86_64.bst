kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/arm64/modules/bionic/tools/generate-version-script/linux_glibc_x86_64.ninja
- kind: aosp_tree
  files:
  - bionic/tools/generate-version-script.py

config:
  ninja-file: linux_glibc_x86_64.ninja
  output: out/soong/.intermediates/bionic/tools/generate-version-script/linux_glibc_x86_64
  installs:
    out/host/linux-x86/python/generate-version-script/generate-version-script.pyc: out/soong/.intermediates/bionic/tools/generate-version-script/linux_glibc_x86_64/python/generate-version-script.pyc
    out/host/linux-x86/bin/generate-version-script: out/soong/.intermediates/bionic/tools/generate-version-script/linux_glibc_x86_64/generate-version-script
