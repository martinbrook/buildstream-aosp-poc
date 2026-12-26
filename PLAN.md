# Plan

The goal is a whole x86_64 Cuttlefish phone of Android 17, planned by `tools/bp2bst` and built by BuildStream, with Soong's build of the same phone as the measure. README.md says what is done and with what result.

## The phone

1. **Planning**: the same modules, variants and dependencies as Soong's. Done.
2. **Native code**: C, C++, generated sources, AIDL, Rust and the tools for these. Done.
3. **Java and apps**. Done.
4. **Packaging**: SELinux policy, APEX packages with their licence pages, and the partition images. In progress.
5. **Booting the phone** from these images.
6. **Remote execution**, last looked at before Android 17.

In every phase, the commands are compared with Soong's first, then the files, byte for byte. What still differs is explained or fixed.

## Follow-up projects

These start after the phone boots from our own images. Neither is needed for it.

### Bazel

A second output of the generator: one Bazel action for each command, from the same planning. It starts with a trial on `libbase`.

### Our own toolchains instead of the prebuilts

Today the compilers and tools are Android's prebuilts. The idea is to build them with BuildStream, from a small binary seed, as the [freedesktop-sdk](https://gitlab.com/freedesktop-sdk/freedesktop-sdk) does for its own. All tools come in through the few elements in `elements/android-tools/`, so each can be replaced by a built one without a change to the generated elements.

| Step | What | Notes |
|---|---|---|
| 1 | Small tools (ninja, toybox, bash, m4, bison, flex) and Go | From the freedesktop-sdk through a BuildStream junction, which also brings its bootstrap. The cheapest trial |
| 2 | Clang and LLVM | The same revision with Android's patches, see `clang_source_info.md` and the manifest next to the prebuilt. Google builds it with `toolchain/llvm_android` |
| 3 | Rust | On top of that LLVM. Google builds it with `toolchain/android_rust`. From a real seed it needs a chain of older versions |
| 4 | JDK, then the Kotlin compiler, R8 and metalava | To check first: whether the exact sources of the JDK are public. The Java tools have large trees of dependencies, and Kotlin needs an older Kotlin |
| 5 | Kernel and its modules | From Google's public sources. It has a build system of its own |

The C library and GCC libraries for the build machine (glibc 2.17, GCC 4.8) go with step 1 or 2. A newer version is easier, but changes the tools that are linked against it.

Snapshots of older releases stay prebuilt: the VNDK libraries (v31 to v34), the released SDKs and androidx. They can't be made from the Android 17 sources.

**How to tell that it works**: build `libc` and `libbase` with our own Clang and compare them with today's, then all native code. If the output is the same, the results are still identical to Soong's, without Google's binaries. That is likely with the same revision and patches, but not yet tried. Whether the compilers themselves should also be identical to Google's is open. That is harder, as Google tunes its Clang with recorded profiles (PGO and BOLT).

**Costs**: LLVM and Rust are big builds that need several tens of GB while they run. Neither was measured. The results stay in the cache afterwards.
