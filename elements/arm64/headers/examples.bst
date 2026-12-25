kind: import

runtime-depends:
- arm64/headers/examples/api37.bst
- arm64/headers/examples/greet-app.bst
- arm64/headers/examples/hello.bst
- arm64/headers/examples/libgreet.bst
- arm64/headers/examples/smoke.bst

sources:
- kind: local
  path: examples/Android.bp
  directory: aosp/examples
- kind: local
  path: examples/malloc-shim/malloc.c
  directory: aosp/examples/malloc-shim
