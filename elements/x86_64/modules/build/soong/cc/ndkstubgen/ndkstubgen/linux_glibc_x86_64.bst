kind: aosp_ninja

build-depends:
- android-tools/base.bst

sources:
- kind: local
  path: elements/x86_64/modules/build/soong/cc/ndkstubgen/ndkstubgen/linux_glibc_x86_64.ninja
- kind: aosp_tree
  files:
  - build/soong/cc/ndkstubgen/__init__.py
  - build/soong/cc/symbolfile/__init__.py

config:
  ninja-file: linux_glibc_x86_64.ninja
  output: out/soong/.intermediates/build/soong/cc/ndkstubgen/ndkstubgen/linux_glibc_x86_64
  installs:
    out/host/linux-x86/python/ndkstubgen/ndkstubgen/__init__.pyc: out/soong/.intermediates/build/soong/cc/ndkstubgen/ndkstubgen/linux_glibc_x86_64/python/ndkstubgen/__init__.pyc
    out/host/linux-x86/python/ndkstubgen/symbolfile/__init__.pyc: out/soong/.intermediates/build/soong/cc/ndkstubgen/ndkstubgen/linux_glibc_x86_64/python/symbolfile/__init__.pyc
    out/host/linux-x86/bin/ndkstubgen: out/soong/.intermediates/build/soong/cc/ndkstubgen/ndkstubgen/linux_glibc_x86_64/ndkstubgen
