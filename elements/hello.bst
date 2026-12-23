# The smallest Android 17 binary

kind: aosp_cc

build-depends:
- base/aosp-sdk.bst

sources:
- kind: local
  path: sources/hello

variables:
  module-name: hello
  build-type: binary
  srcs: hello.cpp
  external: "false"
