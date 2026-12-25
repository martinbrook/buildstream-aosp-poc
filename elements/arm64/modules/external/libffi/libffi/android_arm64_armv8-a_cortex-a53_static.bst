kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/headers/external/libffi/linux-arm64.bst
- arm64/headers/external/libffi/include.bst
- arm64/headers/external/libffi.bst
- arm64/headers/external/scudo/standalone/include.bst
- arm64/headers/bionic/libc/async_safe/include.bst
- arm64/headers/system/logging/liblog/include.bst
- arm64/headers/bionic/libc/system_properties/include.bst
- arm64/headers/system/core/property_service/libpropertyinfoparser/include.bst
- arm64/modules/external/libffi/ffi_header.bst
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
- arm64/headers/external/libffi/src.bst
- arm64/headers/external/libffi/src/aarch64.bst

sources:
- kind: local
  path: elements/arm64/modules/external/libffi/libffi/android_arm64_armv8-a_cortex-a53_static.ninja
- kind: aosp_tree
  files:
  - external/libffi/src/closures.c
  - external/libffi/src/debug.c
  - external/libffi/src/java_raw_api.c
  - external/libffi/src/prep_cif.c
  - external/libffi/src/raw_api.c
  - external/libffi/src/tramp.c
  - external/libffi/src/types.c
  - external/libffi/src/aarch64/sysv.S
  - external/libffi/src/aarch64/ffi.c
  - external/libffi/src/dlmalloc.c
  - external/libffi/src/aarch64/win64_armasm.S
  - external/libffi/src/aarch64/ffitarget.h

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static.ninja
  output: out/soong/.intermediates/external/libffi/libffi/android_arm64_armv8-a_cortex-a53_static
