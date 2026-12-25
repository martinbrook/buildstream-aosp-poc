kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/headers/system/libziparchive/include.bst
- arm64/headers/system/libziparchive/incfs_support/include.bst
- arm64/headers/system/libziparchive.bst
- arm64/headers/external/googletest/googletest/include.bst
- arm64/headers/system/logging/liblog/include.bst
- arm64/headers/system/libbase/include.bst
- arm64/headers/external/fmtlib/include.bst
- arm64/headers/external/zlib.bst
- arm64/headers/external/scudo/standalone/include.bst
- arm64/headers/bionic/libc/async_safe/include.bst
- arm64/headers/bionic/libc/system_properties/include.bst
- arm64/headers/system/core/property_service/libpropertyinfoparser/include.bst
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

sources:
- kind: local
  path: elements/arm64/modules/system/libziparchive/libziparchive/android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
- kind: aosp_tree
  files:
  - system/libziparchive/zip_archive.cc
  - system/libziparchive/zip_archive_stream_entry.cc
  - system/libziparchive/zip_cd_entry_map.cc
  - system/libziparchive/zip_error.cpp
  - system/libziparchive/zip_writer.cc
  - system/libziparchive/entry_name_utils_test.cc
  - system/libziparchive/libziparchive_fuzzer.cpp
  - system/libziparchive/libziparchive_writer_fuzzer.cpp
  - system/libziparchive/zip_archive_benchmark.cpp
  - system/libziparchive/zip_archive_test.cc
  - system/libziparchive/zip_writer_test.cc
  - system/libziparchive/ziptool.cpp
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

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
  output: out/soong/.intermediates/system/libziparchive/libziparchive/android_arm64_armv8-a_cortex-a53_static_apex10000
