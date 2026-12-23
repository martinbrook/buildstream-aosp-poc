# Uses all converted libraries, see tools/run-on-bionic.sh

kind: aosp_cc

build-depends:
- base/aosp-sdk.bst
- external/bzip2/libbz_cc.bst
- external/fmtlib/fmtlib.bst

depends:
- external/expat/libexpat.bst
- external/libffi/libffi.bst
- external/libpng/libpng.bst
- external/lz4/liblz4.bst
- external/pcre/libpcre2.bst
- external/zlib/libz.bst
- external/zstd/libzstd.bst

sources:
- kind: local
  path: sources/smoke

variables:
  module-name: smoke
  build-type: binary
  srcs: smoke.cpp
  external: "false"
  static-libs: libbz_cc fmtlib
  shared-libs: libexpat libffi libpng liblz4 libpcre2 libz libzstd
  (?):
  - target_arch == "x86_64":
      ffi-include-dir: linux-x86_64
  - target_arch == "arm64":
      ffi-include-dir: linux-arm64
  lib-include-dirs: >-
    libbz_cc/.
    fmtlib/include
    libexpat/lib
    libffi/%{ffi-include-dir}
    libffi/_gen/ffi_header
    libpng/.
    liblz4/.
    libpcre2/include
    libz/.
    libzstd/lib
