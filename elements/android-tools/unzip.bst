# A few genrules run unzip, which isn't in Android's prebuilts

kind: import

sources:
- kind: local
  path: sources/android-tools/unzip
  directory: aosp
