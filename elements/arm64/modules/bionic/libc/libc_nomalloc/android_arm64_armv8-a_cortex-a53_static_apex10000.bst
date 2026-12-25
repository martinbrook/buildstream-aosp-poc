kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/external/arm-optimized-routines/libarm-optimized-routines-string/android_arm64_armv8-a_cortex-a53_static_lto-none_apex10000.bst
- arm64/modules/bionic/libc/async_safe/libasync_safe/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_bionic_portable_simd_arm64_neon_no_mte/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_bionic_portable_simd_arm64_neon_mte/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/system/core/property_service/libpropertyinfoparser/libpropertyinfoparser/android_arm64_armv8-a_cortex-a53_static_lto-none_apex10000.bst
- arm64/modules/bionic/libc/system_properties/libsystemproperties/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_bionic/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_bootstrap/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_dns/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_fortify/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_freebsd/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_freebsd_large_stack/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_freebsd_ldexp/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_gdtoa/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_netbsd/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_openbsd/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_openbsd_large_stack/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_syscalls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_tzcode/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libstdc++/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_init_static/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/bionic/libc/libc_unwind_static/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/external/llvm-libc/llvmlibc/android_arm64_armv8-a_cortex-a53_static_lto-none_apex10000.bst

sources:
- kind: local
  path: elements/arm64/modules/bionic/libc/libc_nomalloc/android_arm64_armv8-a_cortex-a53_static_apex10000.ninja

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
  output: out/soong/.intermediates/bionic/libc/libc_nomalloc/android_arm64_armv8-a_cortex-a53_static_apex10000
