# Replacing Soong with BuildStream: plan and effort

Written on 24 December 2026, before the work began. The estimates and counts are from then, unless a line says otherwise. For what has been built and compared, see the [README](../README.md).

| Phase | Status on 29 December 2026 |
|---|---|
| 0. Reference | done |
| 1. Planning | done |
| 2. Native code | done, and the first 16 modules moved to the new generator |
| 3. Rust | done, together with phase 2 |
| 4. Java and apps | done |
| 5. Packaging | done |
| 6. Boot | done: boots to the home screen, and 80 CTS modules show no failure specific to our build |
| Next: `kw_arm64` | built, and starts in unkernel to the home screen, and touch works; sound and internet not tested yet |

## Summary

Replacing Soong is feasible for one product, and Claude could do most of the work in about 30 to 65 working hours, plus 60 to 120 hours of builds. The goal is an Android 17 image for the x86_64 Cuttlefish virtual phone that boots, with BuildStream running every build step and no Soong, Kati or Siso in the build.

Treat those figures as a rough range. Java and the final boot are the least certain parts, so the estimate should be redone after phase 2.

The first decision comes at the end of phase 1. By then we will know whether our own converter can work out the same set of modules as Soong. If it can't, the rest of the plan doesn't hold.

## What has to be replaced

A Cuttlefish phone (Google's virtual Android phone) needs roughly 11,100 of Android 17's modules, spread over about 560 repositories and 200 module types. At the start, the converter handled 16 modules, all C and C++.

| Part of the phone | Modules needed | State at the start |
|---|---|---|
| C and C++ | 3,430 | Basic device libraries and binaries work |
| Generated sources and file groups | 2,580 | Not started |
| Java, Kotlin and apps | 2,150 | Not started |
| Packaging, configuration and other | 1,240 | Not started |
| Rust | 970 | Not started |
| Interface languages (AIDL, HIDL, aconfig, sysprop) | 590 | Not started |
| Python, shell and Go tools | 135 | Not started |

The work is concentrated at first, then has a long tail. The 20 most common module types cover 81% of the modules and 60 types cover 96%. The last 4% is about 140 types, many of them needed to boot, such as SELinux policy and verified boot images.

Soong itself is about 300,000 lines of Go, plus 134,000 lines of tests. The 8,700-line packaging makefile that Soong-only builds avoid shows how the images used to be put together. We would not port all of it: IDE support, test suites, Windows and macOS builds and the SDK can be left out.

## Design

The converter in this repository grows until it does Soong's planning, and BuildStream plugins do its building. Dashed lines are checks, not build steps.

```mermaid
flowchart LR
  bp["Android.bp files<br/>unchanged, pinned commits"] --> conv
  prod["Product settings<br/>YAML instead of makefiles"] --> conv
  conv["bp2bst converter<br/>works out variants and<br/>dependencies, writes .bst files"] --> bst
  bst["BuildStream<br/>plugins for C++, Rust, Java,<br/>APEX, policy and images"] --> img
  img["Bootable images<br/>Cuttlefish x86_64 phone"] --> cmp
  ref["One reference Soong build<br/>made once per Android release"] -.-> cmp["Comparison and boot test<br/>files, symbols, flags"]
  ref -. "checks modules and flags" .-> conv
```

- **Keep `Android.bp` as the input.** Writing the elements by hand would mean redoing thousands of files at every Android release.
- **Use Soong only as an answer key.** One reference build shows which modules, compiler flags and files to expect. Nothing from it goes into the BuildStream result.
- **Replace the product makefiles with YAML.** Android 17 still uses makefiles for product settings. We would write the settings for one product and check them against the reference build.
- **Make one element per module variant.** A variant is a module built for one purpose, such as the device, the build machine or an APEX package. File groups and licences are folded into the elements that use them.
- **Keep Android's own prebuilts.** The compilers, the JDK and the Cuttlefish kernel stay prebuilt, as they are in a normal Android build. Building them is a [possible follow-up](#possible-follow-up-project-build-the-prebuilts-from-source).

BuildStream handled the element count in a test with empty elements. Loading 10,000 took 17 seconds and 30,000 took 93 seconds, with 836 MB of memory. Building 200 trivial ones took 8 seconds on 4 cores. Real modules will be slower, because each needs a toolchain set up in its sandbox.

## Phases and effort

Each phase ends with a test that either passes or doesn't. The hours are Claude's working time and leave out waiting for builds.

| Phase | What gets done | Done when | Hours |
|---|---|---|---|
| 0. Reference | Check out Android 17, build Cuttlefish once with Soong, write the comparison tool | The 16 modules we already build have been compared with Soong's | 1–2 |
| 1. Planning | Full `Android.bp` evaluation, module variants, product settings in YAML | Our list of modules and variants matches Soong's for Cuttlefish | 4–8 |
| 2. Native code | All C and C++, generated sources, AIDL and HIDL, tools for the build machine; last, the first 16 modules move to the new generator | Every native file in the image is built, and flags and symbols match; the old elements and their plugin are gone | 4–8 |
| 3. Rust | Libraries, macros, bindings, mixed Rust and C++ | All Rust files in the image are built and match | 2–4 |
| 4. Java and apps | Java and Kotlin, API stubs, resources, apps, dex and ahead-of-time compilation | The framework and system apps are built, and the hidden API lists match | 8–16 |
| 5. Packaging | APEX packages, SELinux policy, partition images, verified boot | The images contain the same files as the reference | 5–10 |
| 6. Boot | Fix what stops it from booting, then run a set of Android's own tests | Cuttlefish reaches the home screen, and the tests match the reference | 5–15 |
| **Total** | | | **about 30–65** |

**Build time comes on top: about 60 to 120 hours on a 6-core machine.** That assumes the equivalent of 10 to 20 full builds. [Google says](https://source.android.com/docs/setup/requirements) a full build takes about 6 hours on 6 cores and 40 minutes on 72, so a bigger machine cuts this sharply. On 20 cores it should come to roughly 20 to 45 hours.

**Elapsed time is about 4 to 8 days if work never paused.** In practice it will take longer, because it stops whenever a phase result or a question is waiting for an answer.

**After that, each new Android release needs more work.** A first guess is 5 to 15 hours, twice a year. Between Android 16 QPR2 and Android 17, Soong's repository gained 138,000 lines and lost 32,000.

The only measured data point is the Android 17 retarget, which took about 30 minutes for 16 C and C++ modules on two architectures. The other hours are judgements based on the module counts and the size of Soong's code for each language.

Not included: a complete arm64 phone, a physical phone, Google's own apps, and rebuilding the compilers or kernel from source. A complete arm64 phone should come next, since phase 2 ends with arm64 working for a first set of libraries.

## Last step of phase 2: retire the first elements

This step is done. The proof of concept began with 16 library elements in `elements/external/`, built for x86_64 and arm64 by an earlier converter. The steps were:

1. **Teach the generator arm64**, with the settings of Google's arm64 virtual phone, `aosp_cf_arm64_only_phone`, and check the options against the commands that Soong plans for it.
2. **Build the old libraries for both architectures** with the new generator, including bionic and libc++, which they link to.
3. **Move the examples and tests over.** `hello`, `greet-app`, `smoke` and `api37` use the new libraries. The generated elements they need are committed, so a fresh clone still builds without an Android checkout.
4. **Run the tests on both architectures.**
5. **Delete the old set**: the elements, the first converter and the `aosp_cc` plugin.

The toolchain elements in `elements/android-tools/` stay handwritten, because no `Android.bp` file describes them.

## Risks and when to stop

| Risk | What we would do | Stop or rethink if |
|---|---|---|
| Soong's variant rules are in Go code, not in `Android.bp`, so our converter may drift from them | Compare the full module list with the reference in phase 1 | Whole groups of modules still don't match at the end of phase 1 |
| Variants push the element count well past 30,000, and every `bst` command gets slow | Merge small modules, or split Android into several BuildStream projects | Loading the project takes more than about 5 minutes |
| The Java framework is one very large module, so small edits rebuild a lot | Accept it at first, then cache single compile steps through BuildStream's remote cache socket | Day-to-day rebuilds matter more than clean builds |
| Some modules have their own Go plugins outside Soong, such as ART and SELinux policy | Port each one that the phone needs | Phase 5 grows past twice its estimate |
| Android moves on faster than the converter | Stay on one tag until the phone boots | Upkeep takes more time than it is worth, twice a year |

Google's own attempt is a warning about scale. It [announced a move to Bazel in 2020](https://blog.bazel.build/2020/11/12/aosp_migrating_to_bazel.html), and in July 2024 a post on Bazel's mailing list [confirmed it was cancelled](https://groups.google.com/g/bazel-discuss/c/PYFb6FtoPFE), citing business priorities rather than technical problems. Google had to support every product and team, while this plan covers one virtual phone.

## What it needs

- A Linux machine with at least 400 GB of free disk and 64 GB of RAM, [Google's stated minimum](https://source.android.com/docs/setup/requirements). More disk is better, because BuildStream keeps its own copy of the sources and results.
- Access to hardware virtualization (KVM) on that machine, to boot Cuttlefish in phase 6.
- A go or no-go after phases 1 and 2.

## Open question: generated elements in git

Not decided yet. `elements/x86_64/` and `elements/arm64/` hold generated files that are kept in git, while the elements of the whole phone, in `elements/android/`, are generated but not kept. Nothing in the folder names says so, which confuses people who look at a file such as `elements/x86_64/libz.bst`.

They are in git so that a fresh clone builds `system.bst` without Android's build files and a run of the generator. `android-modules.yaml` lists what is kept.

1. **Make it obvious (recommended).** Move them to `elements/generated/x86_64/` and `elements/generated/arm64/`, with a short README there and a "generated, do not edit" line at the top of each file. A fresh clone still builds straight away. The elements are built once more, because their names change.
2. **Only add the README and the line in each file.** This is the smallest change, but the folder names stay unclear.
3. **Stop keeping them in git.** This is the cleanest repository, but everyone has to get Android's build files and run the generator before the first build.

## Next project: the arm64 phone for unkernel

Once Cuttlefish boots, the next step is to build `kw_arm64` with BuildStream. That is the arm64 Android of the unkernel project, which runs in a browser page with touch and keyboard. It stays on `android-17.0.0_r2`, the version this project builds, so `kw_arm64` moves to that version from `android-latest-release`. There is no time estimate yet.

1. **Move `kw_arm64` to Android 17.** Build it once with Soong at `android-17.0.0_r2` and start it in unkernel. This becomes the reference to compare with, and shows any problem of the move before BuildStream is involved.
2. **Add its product settings.** They cover its own vendor part, SELinux policy and device manifest. They go next to the two Cuttlefish products in `products/`.
3. **Build all of it for arm64.** The generator already plans native code for arm64. Java, apps, APEX packages and images have only been done for x86_64.
4. **Make its images.** They are simpler than Cuttlefish's: uncompressed `system` and `vendor` images and a ramdisk, without verified boot or a combined `super` image.
5. **Start it in unkernel.** Point the browser page at the new files.

It is done when the files match the Soong build and the home screen comes up in the browser page and reacts to touch. It will be slower than Cuttlefish, because unkernel emulates the processor.

A first look found the parts it takes from other projects, such as Mesa, the display composer, audio and key services, in `android-17.0.0_r2`. One flag setting and one source patch have to move along; the patch is in the network program loader (`NetBpfLoad.cpp`), because unkernel can't compile eBPF programs.

**State on 30 December 2026.**

| Step | State |
|---|---|
| 1. Move to Android 17 | done: built with Soong in 5 hours, and starts to the home screen in unkernel |
| 2. Product settings | done: `products/kw_arm64/` |
| 3. Build for arm64 | done: 22,554 elements, of which the packages and images need 22,177; nothing unsupported and no failures left |
| 4. Images | done: 3,503 of 3,552 entries of `system` and 384 of 392 of `vendor` have the same contents as Soong's |
| 5. Start in unkernel | done: starts to the home screen without crashes, and touch works |

The Soong build was started in unkernel's browser page with Linux 7.3.8. In headless Chromium with software graphics, booting took 307 seconds, next to 332 for the previous `kw_arm64` from `android-latest-release`. No app or system process crashed. In a desktop browser over a network, the home screen came after about 320 seconds on the first start and 140 on the second. These are single runs.

The Android built with BuildStream was started next to it in the same way, both at the same time. It finished booting after 312 seconds, Soong's after 324. No process crashed in either. These are single runs too, so the difference means nothing. In a desktop browser over a network, the boot animation of its first start ended after 285 seconds, next to 282 for Soong's, and touch works. Sound and internet have not been tested yet.

The build took about 8 hours for nearly all elements, over three runs, and another 1 hour 45 minutes for 1,242 elements after the last fixes. All paths, types, modes, owners and labels in `system` are the same as Soong's. What still differs:

- Dates and build numbers in `build.prop`, licence texts, and the order of type information in a few BPF programs. In 40 of the 42 APEX packages, only the licence text differs.
- The linker configuration of `system` names one library too many, `libclang_rt.hwasan.so`.
- Four device nodes in the ramdisk have mode 755 instead of 644.

It needed a second source patch, see [Keeping it up to date](#keeping-it-up-to-date).

**It needed disk space first.** The second Soong build did not fit in the 105 GB that were free on 26 December, so the disk was extended before step 1.

The Android Emulator would be another product of its own. It adds less, because it is x86_64 like Cuttlefish, so it is not planned.

## Keeping it up to date

Google publishes the full source about twice a year, in the second and fourth quarter, so the next release should come around Q2 2027. The elements are generated from Android's own `Android.bp` files, so most of an update is regenerating them.

| Kind of update | What it takes |
|---|---|
| Fixes on the same release | Pin the new commits, regenerate and rebuild. BuildStream rebuilds what changed and what depends on it. |
| A new release | The generator also has to learn what changed in Soong. The first guess is 5 to 15 hours of Claude's work each time, plus builds. |

No update has been done yet, so the estimate is unproven. These four things come next, now that `kw_arm64` works:

1. **One command to move to a new tag.** It replaces the manual steps under "Moving to another tag" in the README: the manifest, tool versions, compiler paths and product settings.
2. **A scheduled check for new tags.** It runs the generator on a new tag and lists what it can't handle, which shows the size of the job early.
3. **One Soong build for each full release.** It is the reference to compare with, followed by a boot in unkernel.
4. **One copy of the `kw_arm64` device files.** The Soong and BuildStream builds both use it.

Builds stay on a fixed tag, never on a moving branch such as `android-latest-release`, so that both builds always use the same source. The first step is to practise one update and note the effort of each part, before writing the script. Soong then only has to read the new release (`m nothing`, about 15 minutes) to show which product settings changed.

Two questions are open:

- **Security fixes between releases.** Google's `android17-security-release` branch is based on the June release, not on this one.
- **The patch in `NetBpfLoad.cpp`.** Google had moved the code it changes, so it had to be adapted by hand for this release. If unkernel handled this itself, or Google accepted the change, the patch would go away. A second patch there makes Android choose its network programs as if the kernel were 6.6: this release has none for unkernel's 7.3, and restarts without them. It can go when Android has programs for that version, or if unkernel's kernel reported 6.6.

## Possible follow-up project: Bazel

Once the phone boots, a Bazel version should take roughly 10 to 25 hours of Claude's work, plus builds. This is an untested estimate, and the work is not part of the phases above.

The `.bst` files would not be converted. The generator would get a second output format, because its planning (modules, variants, options, commands and dependencies) is not specific to BuildStream. The code that is comes to about 1,300 lines out of more than 10,000.

| Approach | Effort | Result |
|---|---|---|
| One Bazel step per module variant, running our ninja file | Smallest | Works like the BuildStream version, with little gained |
| One Bazel step per command (recommended) | 10–25 hours | Bazel caches each compile step, so small rebuilds are faster |
| Standard rules such as `cc_library` and `rust_library` | At least as much as this project | Files that are easy to edit, but Android's rules must be matched again |

Three things would take most of the work:

- **Inputs:** Bazel wants every input of a step listed, while many steps now get whole header folders.
- **Paths:** Bazel has its own output folders, and some paths end up inside the built files. Byte-for-byte matches need extra care.
- **Isolation:** Bazel's sandbox normally shows the machine's own C library and tools, so ours would have to be set up separately.

A first trial would be Android's `libbase` and what it depends on, about 130 elements. It would show how hard the paths and the sandbox are before anything larger starts. Until then, the planning code stays separate from the code that writes `.bst` files.

## Possible follow-up project: build the prebuilts from source

The compilers and tools that Android ships as binaries could be built with BuildStream too, after the phone boots. [freedesktop-sdk](https://gitlab.com/freedesktop-sdk/freedesktop-sdk) shows how: it starts from [one small pinned image](https://gitlab.com/freedesktop-sdk/freedesktop-sdk/-/merge_requests/11557) and builds its compilers and base system from that. There is no time estimate yet, and the work is not part of the phases above.

| Prebuilt | How it could be built | Difficulty |
|---|---|---|
| Ninja, make, bison, toybox and other small tools | From source in the Android tree with our generator, or taken from freedesktop-sdk | Low to medium |
| Go 1.25.9 | With an older Go, as freedesktop-sdk does | Low |
| glibc 2.17 for programs on the build machine | From source, plus Google's header changes | Medium |
| Clang r596125 | With Google's `llvm_android` scripts and an older Clang; [its manifest](https://android.googlesource.com/platform/prebuilts/clang/host/linux-x86/+/refs/tags/android-17.0.0_r2/clang-r596125/) pins the sources | High |
| Rust 1.96.0 and 1.95.0 | After Clang; Google [documents how to reproduce its toolchain](https://android.googlesource.com/toolchain/android_rust/+/refs/heads/main/README.md) | High |
| JDK 25 | From source, starting with an existing JDK; whether Google's exact sources are public is unchecked | Medium to high |
| Kotlin compiler, R8 and metalava | From source, with large trees of Java dependencies; Kotlin needs an older Kotlin | High |
| Cuttlefish kernel and its modules | From Google's public kernel sources, which use Bazel | Separate piece of work |

Some inputs would stay as they are. The AndroidX libraries come from a separate Gradle build. The vendor libraries (VNDK v31 to v34) and older SDK stubs belong to earlier Android releases, so this tree can't produce them.

1. **Small tools first.** Replace them one at a time and keep Android's compilers. A BuildStream junction to freedesktop-sdk is the cheapest trial.
2. **Then the compilers.** Build Clang, Rust, Go and the JDK, with the current prebuilts only as the starting point.
3. **Then the seed.** Start from freedesktop-sdk's seed, so that no Google toolchain binary is needed. Rust and Java are the hard part, because each normally needs an earlier version of itself.

The main test is whether our own Clang compiles Android to the same files as Google's, first for `libc` and `libbase`, then for all native code. If it does, the comparison with Soong still holds. This is untested, and Google's Clang is also tuned with recorded profiles.

Two costs are known. Every compiler change rebuilds the whole phone, and Clang and Rust probably need tens of gigabytes each while building. The tools already sit behind a few handwritten elements in `elements/android-tools/`, so most can be swapped without changing the generator much.

## How the numbers were made

The counts come from all 1,089 repositories of `android-17.0.0_r2`. The phone's module list was found by following names from the Cuttlefish and base product makefiles, not by running Soong. It may be off by a fair margin in either direction, and it counts each module once however many variants it has. Phase 1 replaced it with the exact list.
