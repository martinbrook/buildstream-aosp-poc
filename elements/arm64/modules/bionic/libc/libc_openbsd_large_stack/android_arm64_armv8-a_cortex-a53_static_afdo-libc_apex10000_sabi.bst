kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/headers/bionic/libc/upstream-openbsd/android/include.bst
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
- arm64/headers/bionic/libc/upstream-openbsd/lib/libc/string.bst

sources:
- kind: local
  path: elements/arm64/modules/bionic/libc/libc_openbsd_large_stack/android_arm64_armv8-a_cortex-a53_static_afdo-libc_apex10000_sabi.ninja
- kind: aosp_tree
  files:
  - bionic/libc/upstream-openbsd/lib/libc/string/memmem.c
  - bionic/libc/upstream-openbsd/lib/libc/string/strstr.c
  - bionic/libc/upstream-openbsd/lib/libc/string/strcasestr.c
  - bionic/libc/upstream-openbsd/lib/libc/string/wcschr.c
  - bionic/libc/upstream-openbsd/lib/libc/string/wcscmp.c
  - bionic/libc/upstream-openbsd/lib/libc/string/wcslcat.c
  - bionic/libc/upstream-openbsd/lib/libc/string/wcslcpy.c
  - bionic/libc/upstream-openbsd/lib/libc/string/wcsncat.c
  - bionic/libc/upstream-openbsd/lib/libc/string/wcsncmp.c
  - bionic/libc/upstream-openbsd/lib/libc/string/wcsncpy.c
  - bionic/libc/upstream-openbsd/lib/libc/string/wcsnlen.c
  - bionic/libc/upstream-openbsd/lib/libc/string/wcsrchr.c
  - bionic/libc/upstream-openbsd/lib/libc/string/wcsstr.c
  - bionic/libc/upstream-openbsd/lib/libc/string/wmemcmp.c
  - bionic/libc/arch-arm/cortex-a53/string/memcpy_base.S

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_afdo-libc_apex10000_sabi.ninja
  output: out/soong/.intermediates/bionic/libc/libc_openbsd_large_stack/android_arm64_armv8-a_cortex-a53_static_afdo-libc_apex10000_sabi
