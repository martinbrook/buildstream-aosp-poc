# A binary that uses the shared library of another element

kind: aosp_cc

build-depends:
- base/aosp-sdk.bst

depends:
- libgreet.bst

sources:
- kind: local
  path: sources/greet-app

variables:
  module-name: greet-app
  build-type: binary
  srcs: main.cpp
  lib-include-dirs: libgreet/.
  shared-libs: libgreet
  external: "false"
