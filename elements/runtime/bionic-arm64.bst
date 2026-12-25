# Android 17's dynamic linker and C library to run arm64 binaries with, built
# from source: the prebuilt one in the Android 17 tag is of API level 34.

kind: script

build-depends:
- android-tools/base.bst
- arm64/runtime.bst

(@):
- include/install.yml
