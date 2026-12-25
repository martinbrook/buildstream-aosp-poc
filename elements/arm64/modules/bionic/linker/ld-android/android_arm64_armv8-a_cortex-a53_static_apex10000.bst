kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/headers/bionic/linker.bst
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
- arm64/headers/system/logging/liblog/include.bst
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
  path: elements/arm64/modules/bionic/linker/ld-android/android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
- kind: aosp_tree
  files:
  - bionic/linker/ld_android.cpp
  - bionic/linker/ElfReader_fuzzer.cpp
  - bionic/linker/dlfcn.cpp
  - bionic/linker/linked_list_test.cpp
  - bionic/linker/linker.cpp
  - bionic/linker/linker_auxv.cpp
  - bionic/linker/linker_block_allocator.cpp
  - bionic/linker/linker_block_allocator_test.cpp
  - bionic/linker/linker_cfi.cpp
  - bionic/linker/linker_config.cpp
  - bionic/linker/linker_config_test.cpp
  - bionic/linker/linker_crt_pad_segment_test.cpp
  - bionic/linker/linker_debug.cpp
  - bionic/linker/linker_debuggerd_android.cpp
  - bionic/linker/linker_debuggerd_stub.cpp
  - bionic/linker/linker_dlwarning.cpp
  - bionic/linker/linker_gdb_support.cpp
  - bionic/linker/linker_globals.cpp
  - bionic/linker/linker_gnu_hash_benchmark.cpp
  - bionic/linker/linker_gnu_hash_test.cpp
  - bionic/linker/linker_libc_support.c
  - bionic/linker/linker_libcxx_support.cpp
  - bionic/linker/linker_logger.cpp
  - bionic/linker/linker_main.cpp
  - bionic/linker/linker_mapped_file_fragment.cpp
  - bionic/linker/linker_memory.cpp
  - bionic/linker/linker_namespaces.cpp
  - bionic/linker/linker_note_gnu_property.cpp
  - bionic/linker/linker_note_gnu_property_test.cpp
  - bionic/linker/linker_phdr.cpp
  - bionic/linker/linker_phdr_16kib_compat.cpp
  - bionic/linker/linker_relocate.cpp
  - bionic/linker/linker_sdk_versions.cpp
  - bionic/linker/linker_sleb128_test.cpp
  - bionic/linker/linker_soinfo.cpp
  - bionic/linker/linker_test_globals.cpp
  - bionic/linker/linker_tls.cpp
  - bionic/linker/linker_translate_path.cpp
  - bionic/linker/linker_transparent_hugepage_support.cpp
  - bionic/linker/linker_utils.cpp
  - bionic/linker/linker_utils_test.cpp
  - bionic/linker/linker_wrapper.cpp
  - bionic/linker/rt.cpp
  - bionic/libc/arch-common/bionic/__dso_handle.h
  - bionic/libc/arch-common/bionic/pthread_atfork.h

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
  output: out/soong/.intermediates/bionic/linker/ld-android/android_arm64_armv8-a_cortex-a53_static_apex10000
