kind: import

runtime-depends:
- arm64/headers/examples/api37.bst
- arm64/headers/examples/greet-app.bst
- arm64/headers/examples/hello.bst
- arm64/headers/examples/libgreet.bst
- arm64/headers/examples/malloc-shim.bst
- arm64/headers/examples/smoke.bst

sources:
- kind: local
  path: examples/Android.bp
  directory: aosp/examples
