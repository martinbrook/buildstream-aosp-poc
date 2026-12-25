kind: import

runtime-depends:
- x86_64/headers/examples/api37.bst
- x86_64/headers/examples/greet-app.bst
- x86_64/headers/examples/hello.bst
- x86_64/headers/examples/libgreet.bst
- x86_64/headers/examples/malloc-shim.bst
- x86_64/headers/examples/smoke.bst

sources:
- kind: local
  path: examples/Android.bp
  directory: aosp/examples
