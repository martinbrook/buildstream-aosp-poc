kind: import

sources:
- kind: aosp_tree
  directory: aosp
  files:
  - prebuilts/go/linux-x86
  - build/soong/cmd/bindgen_postprocess
  - build/soong/cmd/rustc_linker
  - build/soong/cmd/rustc_wrapper
  - build/soong/cmd/soong_env
  - build/soong/cmd/strip
  - build/soong/symbol_inject
  - external/boringssl/src/util/ar
  - external/boringssl/src/util/fipstools/fipscommon
  - external/boringssl/src/util/fipstools/inject_hash
