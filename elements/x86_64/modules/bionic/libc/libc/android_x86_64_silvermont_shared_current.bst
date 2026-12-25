kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- x86_64/modules/bionic/libc/stubs_libc.map.txt.bst
- x86_64/modules/build/soong/cc/ndkstubgen/ndkstubgen/linux_glibc_x86_64.bst
- x86_64/headers/bionic/libc/async_safe/include.bst
- x86_64/headers/bionic/libc/platform.bst
- x86_64/headers/system/core/libcutils/include.bst
- x86_64/headers/bionic/libc.bst
- x86_64/headers/external/gwp_asan.bst
- x86_64/headers/system/logging/liblog/include.bst
- x86_64/headers/external/scudo/standalone/include.bst
- x86_64/headers/bionic/libc/system_properties/include.bst
- x86_64/headers/system/core/property_service/libpropertyinfoparser/include.bst
- x86_64/headers/bionic/libdl/include_private.bst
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

sources:
- kind: local
  path: elements/x86_64/modules/bionic/libc/libc/android_x86_64_silvermont_shared_current.ninja
- kind: aosp_tree
  files:
  - toolchain/pgo-profiles/sampling/15845954-next/bionic_libc_x86_64.afdo
  - toolchain/pgo-profiles/sampling/15845954-next/bionic_libc_arm64.afdo
  - bionic/libc/arch-arm/cortex-a53/string/memcpy_base.S

config:
  ninja-file: android_x86_64_silvermont_shared_current.ninja
  output: out/soong/.intermediates/bionic/libc/libc/android_x86_64_silvermont_shared_current
