kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- x86_64/headers/external/libffi/linux-x86.bst
- x86_64/headers/external/libffi/include.bst
- x86_64/headers/external/libffi.bst
- x86_64/headers/external/scudo/standalone/include.bst
- x86_64/headers/bionic/libc/async_safe/include.bst
- x86_64/headers/system/logging/liblog/include.bst
- x86_64/headers/bionic/libc/system_properties/include.bst
- x86_64/headers/system/core/property_service/libpropertyinfoparser/include.bst
- x86_64/modules/external/libffi/ffi_header.bst
- x86_64/headers/bionic/libc/include.bst
- x86_64/headers/bionic/libc/kernel/uapi/asm-x86.bst
- x86_64/headers/bionic/libc/kernel/uapi.bst
- x86_64/headers/bionic/libc/kernel/android/scsi.bst
- x86_64/headers/bionic/libc/kernel/android/uapi.bst
- x86_64/headers/system/core/include.bst
- x86_64/headers/system/core/libcutils/include/cutils.bst
- x86_64/headers/system/core/libsystem/include/system.bst
- x86_64/headers/system/core/libutils/include/utils.bst
- x86_64/headers/system/core/libutils/binder/include/utils.bst
- x86_64/headers/system/core/libcutils/include/private.bst
- x86_64/headers/system/media/audio/include.bst
- x86_64/headers/hardware/libhardware/include.bst
- x86_64/headers/hardware/libhardware/include_all/hardware.bst
- x86_64/headers/hardware/libhardware_legacy/include.bst
- x86_64/headers/hardware/ril/include.bst
- x86_64/headers/frameworks/native/include.bst
- x86_64/headers/frameworks/native/libs/binder/include/binder.bst
- x86_64/headers/frameworks/native/libs/gui/include/gui.bst
- x86_64/headers/frameworks/native/services/surfaceflinger/layerproto/include/layerproto.bst
- x86_64/headers/frameworks/native/headers/media_plugin/media.bst
- x86_64/headers/frameworks/native/libs/gui/include/private/gui.bst
- x86_64/headers/frameworks/native/libs/ui/include/ui.bst
- x86_64/headers/frameworks/native/opengl/include.bst
- x86_64/headers/frameworks/av/include.bst
- x86_64/headers/frameworks/av/media/libaudioprocessing/include/media.bst
- x86_64/headers/frameworks/av/media/libeffects/factory/include/media.bst
- x86_64/headers/frameworks/av/media/libmediaplayerservice/include.bst
- x86_64/headers/external/libffi/src.bst
- x86_64/headers/external/libffi/src/x86.bst

sources:
- kind: local
  path: elements/x86_64/modules/external/libffi/libffi/android_x86_64_silvermont_static.ninja
- kind: aosp_tree
  files:
  - external/libffi/src/closures.c
  - external/libffi/src/debug.c
  - external/libffi/src/java_raw_api.c
  - external/libffi/src/prep_cif.c
  - external/libffi/src/raw_api.c
  - external/libffi/src/tramp.c
  - external/libffi/src/types.c
  - external/libffi/src/x86/ffi64.c
  - external/libffi/src/x86/ffiw64.c
  - external/libffi/src/x86/unix64.S
  - external/libffi/src/x86/win64.S
  - external/libffi/src/dlmalloc.c
  - external/libffi/src/x86/ffi.c
  - external/libffi/src/x86/sysv.S
  - external/libffi/src/x86/sysv_intel.S
  - external/libffi/src/x86/win64_intel.S
  - external/libffi/linux-x86_64
  - external/libffi/src/x86/ffitarget.h

config:
  ninja-file: android_x86_64_silvermont_static.ninja
  output: out/soong/.intermediates/external/libffi/libffi/android_x86_64_silvermont_static
