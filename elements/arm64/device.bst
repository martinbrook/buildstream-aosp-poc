kind: stack

depends:
- arm64/modules/examples/api37/android_arm64_armv8-a_cortex-a53.bst
- arm64/modules/examples/greet-app/android_arm64_armv8-a_cortex-a53.bst
- arm64/modules/examples/hello/android_arm64_armv8-a_cortex-a53.bst
- arm64/modules/examples/libgreet/android_arm64_armv8-a_cortex-a53_shared.bst
- arm64/modules/examples/smoke/android_arm64_armv8-a_cortex-a53.bst
- arm64/modules/external/expat/libexpat/android_arm64_armv8-a_cortex-a53_shared.bst
- arm64/modules/external/libffi/libffi/android_arm64_armv8-a_cortex-a53_shared.bst
- arm64/modules/external/libpng/libpng/android_arm64_armv8-a_cortex-a53_shared.bst
- arm64/modules/external/lz4/lib/liblz4/android_arm64_armv8-a_cortex-a53_shared.bst
- arm64/modules/external/pcre/libpcre2/android_arm64_armv8-a_cortex-a53_shared.bst
- arm64/modules/external/zlib/libz/android_arm64_armv8-a_cortex-a53_shared.bst
- arm64/modules/external/zlib/zlib_bench/android_arm64_armv8-a_cortex-a53.bst
- arm64/modules/external/zstd/libzstd/android_arm64_armv8-a_cortex-a53_shared.bst
- arm64/modules/prebuilts/clang/host/linux-x86/libc++/android_arm64_armv8-a_cortex-a53_shared.bst
