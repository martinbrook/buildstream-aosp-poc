kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/headers/bionic/libc/upstream-netbsd/android/include.bst
- arm64/headers/bionic/libc/upstream-netbsd/lib/libc/include.bst
- arm64/headers/bionic/libc/async_safe/include.bst
- arm64/headers/bionic/libc/platform.bst
- arm64/headers/system/core/libcutils/include.bst
- arm64/headers/bionic/libc.bst
- arm64/headers/system/logging/liblog/include.bst
- arm64/headers/bionic/libc/include.bst
- arm64/headers/bionic/libc/kernel/uapi/asm-arm64.bst
- arm64/headers/bionic/libc/kernel/uapi.bst
- arm64/headers/bionic/libc/kernel/android/scsi.bst
- arm64/headers/bionic/libc/kernel/android/uapi.bst
- arm64/headers/system/core/include.bst
- arm64/headers/system/core/libcutils/include/cutils.bst
- arm64/headers/system/core/libsystem/include/system.bst
- arm64/headers/system/core/libutils/include/utils.bst
- arm64/headers/system/core/libutils/binder/include/utils.bst
- arm64/headers/system/core/libcutils/include/private.bst
- arm64/headers/system/media/audio/include.bst
- arm64/headers/hardware/libhardware/include.bst
- arm64/headers/hardware/libhardware/include_all/hardware.bst
- arm64/headers/hardware/libhardware_legacy/include.bst
- arm64/headers/hardware/ril/include.bst
- arm64/headers/frameworks/native/include.bst
- arm64/headers/frameworks/native/libs/binder/include/binder.bst
- arm64/headers/frameworks/native/libs/gui/include/gui.bst
- arm64/headers/frameworks/native/services/surfaceflinger/layerproto/include/layerproto.bst
- arm64/headers/frameworks/native/headers/media_plugin/media.bst
- arm64/headers/frameworks/native/libs/gui/include/private/gui.bst
- arm64/headers/frameworks/native/libs/ui/include/ui.bst
- arm64/headers/frameworks/native/opengl/include.bst
- arm64/headers/frameworks/av/include.bst
- arm64/headers/frameworks/av/media/libaudioprocessing/include/media.bst
- arm64/headers/frameworks/av/media/libeffects/factory/include/media.bst
- arm64/headers/frameworks/av/media/libmediaplayerservice/include.bst
- arm64/headers/bionic/libc/upstream-netbsd/common/lib/libc/stdlib.bst
- arm64/headers/bionic/libc/upstream-netbsd/lib/libc/gen.bst
- arm64/headers/bionic/libc/upstream-netbsd/lib/libc/inet.bst
- arm64/headers/bionic/libc/upstream-netbsd/lib/libc/regex.bst
- arm64/headers/bionic/libc/upstream-netbsd/lib/libc/stdlib.bst

sources:
- kind: local
  path: elements/arm64/modules/bionic/libc/libc_netbsd/android_arm64_armv8-a_cortex-a53_static_afdo-libc_apex10000_sabi.ninja
- kind: aosp_tree
  files:
  - bionic/libc/upstream-netbsd/common/lib/libc/stdlib/random.c
  - bionic/libc/upstream-netbsd/lib/libc/gen/nice.c
  - bionic/libc/upstream-netbsd/lib/libc/inet/nsap_addr.c
  - bionic/libc/upstream-netbsd/lib/libc/regex/regcomp.c
  - bionic/libc/upstream-netbsd/lib/libc/regex/regerror.c
  - bionic/libc/upstream-netbsd/lib/libc/regex/regexec.c
  - bionic/libc/upstream-netbsd/lib/libc/regex/regfree.c
  - bionic/libc/upstream-netbsd/lib/libc/stdlib/drand48.c
  - bionic/libc/upstream-netbsd/lib/libc/stdlib/erand48.c
  - bionic/libc/upstream-netbsd/lib/libc/stdlib/jrand48.c
  - bionic/libc/upstream-netbsd/lib/libc/stdlib/lcong48.c
  - bionic/libc/upstream-netbsd/lib/libc/stdlib/lrand48.c
  - bionic/libc/upstream-netbsd/lib/libc/stdlib/mrand48.c
  - bionic/libc/upstream-netbsd/lib/libc/stdlib/nrand48.c
  - bionic/libc/upstream-netbsd/lib/libc/stdlib/_rand48.c
  - bionic/libc/upstream-netbsd/lib/libc/stdlib/rand_r.c
  - bionic/libc/upstream-netbsd/lib/libc/stdlib/seed48.c
  - bionic/libc/upstream-netbsd/lib/libc/stdlib/srand48.c
  - bionic/libc/upstream-netbsd/lib/libc/regex/engine.c
  - bionic/libc/arch-arm/cortex-a53/string/memcpy_base.S

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_afdo-libc_apex10000_sabi.ninja
  output: out/soong/.intermediates/bionic/libc/libc_netbsd/android_arm64_armv8-a_cortex-a53_static_afdo-libc_apex10000_sabi
