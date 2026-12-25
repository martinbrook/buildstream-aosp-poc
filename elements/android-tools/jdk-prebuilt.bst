kind: import

sources:
- kind: aosp_tree
  directory: aosp
  files:
  - prebuilts/jdk/jdk25/linux-x86
- kind: local
  path: sources/android-tools/jdk
  directory: tools
