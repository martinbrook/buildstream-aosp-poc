kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- x86_64/headers/external/libpng.bst
- x86_64/headers/external/zlib.bst
- x86_64/headers/external/scudo/standalone/include.bst
- x86_64/headers/bionic/libc/async_safe/include.bst
- x86_64/headers/system/logging/liblog/include.bst
- x86_64/headers/bionic/libc/system_properties/include.bst
- x86_64/headers/system/core/property_service/libpropertyinfoparser/include.bst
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
- x86_64/headers/external/libpng/intel.bst

sources:
- kind: local
  path: elements/x86_64/modules/external/libpng/libpng/android_x86_64_silvermont_static.ninja
- kind: aosp_tree
  files:
  - external/libpng/png.c
  - external/libpng/pngerror.c
  - external/libpng/pngget.c
  - external/libpng/pngmem.c
  - external/libpng/pngpread.c
  - external/libpng/pngread.c
  - external/libpng/pngrio.c
  - external/libpng/pngrtran.c
  - external/libpng/pngrutil.c
  - external/libpng/pngset.c
  - external/libpng/pngtrans.c
  - external/libpng/pngwio.c
  - external/libpng/pngwrite.c
  - external/libpng/pngwtran.c
  - external/libpng/pngwutil.c
  - external/libpng/intel/filter_sse2_intrinsics.c
  - external/libpng/intel/intel_init.c
  - external/libpng/example.c
  - external/libpng/pngtest.c
  - external/zlib/adler32.c
  - external/zlib/adler32_simd.c
  - external/zlib/compress.c
  - external/zlib/cpu_features.c
  - external/zlib/crc32.c
  - external/zlib/crc32_simd.c
  - external/zlib/crc_folding.c
  - external/zlib/deflate.c
  - external/zlib/gzclose.c
  - external/zlib/gzlib.c
  - external/zlib/gzread.c
  - external/zlib/gzwrite.c
  - external/zlib/infback.c
  - external/zlib/inffast.c
  - external/zlib/inflate.c
  - external/zlib/inftrees.c
  - external/zlib/trees.c
  - external/zlib/uncompr.c
  - external/zlib/zutil.c
  - external/libpng/png.h
  - external/libpng/pngconf.h
  - external/libpng/pngdebug.h
  - external/libpng/pnginfo.h
  - external/libpng/pnglibconf.h
  - external/libpng/pngpriv.h
  - external/libpng/pngstruct.h
  - external/libpng/pngusr.h

config:
  ninja-file: android_x86_64_silvermont_static.ninja
  output: out/soong/.intermediates/external/libpng/libpng/android_x86_64_silvermont_static
