# Calls a function that is new in Android 17's C library

kind: aosp_cc

build-depends:
- base/aosp-sdk.bst

sources:
- kind: local
  path: sources/api37

variables:
  module-name: api37
  build-type: binary
  srcs: api37.cpp
  external: "false"
