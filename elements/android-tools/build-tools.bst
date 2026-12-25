kind: import

sources:
- kind: aosp_tree
  directory: aosp
  files:
  - prebuilts/build-tools/common/bison
  - prebuilts/build-tools/linux-x86
  - prebuilts/build-tools/path/linux-x86
  - build/soong/cc/config
  - build/soong/scripts
  except:
  - prebuilts/build-tools/linux-x86/asan
# The numbers of the Android releases, as in Soong's android/api_levels.go
- kind: local
  path: sources/android-tools/files
  directory: aosp
- kind: local
  path: sources/sandbox-root
# Scripts refer to /usr/bin/env
- kind: local
  path: sources/android-tools/root
