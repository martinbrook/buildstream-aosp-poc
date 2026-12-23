# The shell and command line tools (bash, toybox, ...) that Android's own
# build is restricted to

kind: import

sources:
- kind: aosp_git
  url: aosp:platform/prebuilts/build-tools
  track: android-17.0.0_r2
  ref: e140418eb4753f83275e36ab4490d4724dea3e0e
  paths:
  - path/linux-x86
  - linux-x86/bin/bash
  - linux-x86/bin/one-true-awk
  - linux-x86/bin/toybox
  - linux-x86/lib64/libc++.so
  directory: aosp/prebuilts/build-tools
- kind: local
  path: sources/sandbox-root
