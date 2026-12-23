# What would go on the device: /system/bin and /system/lib64, without the
# headers, static libraries and debug information

kind: compose

build-depends:
- runtime/libcxx.bst
- greet-app.bst
- hello.bst
- external/zlib/zlib_bench.bst
- tests/api37.bst
- tests/smoke.bst

config:
  include:
  - runtime
