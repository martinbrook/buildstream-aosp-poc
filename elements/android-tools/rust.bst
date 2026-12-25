# The Rust compiler, with the libraries for the build machine. The compiler finds the sources of the standard
# library by itself, and they change the hash of a crate that uses its macros.

kind: import

sources:
- kind: aosp_tree
  directory: aosp
  files:
  - prebuilts/rust-toolchain/linux-x86/1.96.0/bin/rustc
  - prebuilts/rust-toolchain/linux-x86/1.96.0/bin/rustfmt
  - prebuilts/rust-toolchain/linux-x86/1.96.0/lib/librustc_driver-baa7bc78af24d826.so
  - prebuilts/rust-toolchain/linux-x86/1.96.0/lib/rustlib/i686-unknown-linux-gnu
  - prebuilts/rust-toolchain/linux-x86/1.96.0/lib/rustlib/src/rust/library
  - prebuilts/rust-toolchain/linux-x86/1.96.0/lib/rustlib/x86_64-unknown-linux-gnu
  - prebuilts/rust-toolchain/linux-x86/1.96.0/lib64

runtime-depends:
- android-tools/base.bst
- android-tools/clang.bst
