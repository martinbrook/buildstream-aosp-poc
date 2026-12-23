# A shared library with a header

kind: aosp_cc

build-depends:
- base/aosp-sdk.bst

sources:
- kind: local
  path: sources/libgreet

variables:
  module-name: libgreet
  build-type: shared
  srcs: greet.cpp
  export-include-dirs: .
  external: "false"
