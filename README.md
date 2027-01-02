# BuildStream AOSP Proof of Concept

Building **Android 17** with [BuildStream](https://docs.buildstream.build/) instead of Soong.

The target is `android-17.0.0_r2` (API level 37, release configuration `cp4a`). The goal is a whole x86_64 Cuttlefish phone. All of it is built: native code, Java code, apps, APEX packages and partition images, with the same files on every partition as in Soong's build. The phone [boots to the home screen](#booting-the-phone) on Cuttlefish. A second one, for arm64, [starts in a browser page](#the-arm64-phone-for-unkernel).

## What it demonstrates

1. **A generator that takes over Soong's planning**: `tools/bp2bst` reads the `Android.bp` files, works out the variants, options and dependencies of each module, and writes a BuildStream element with a small ninja file for each. Soong does not run.
2. **The same result as Soong's**: the files are compared byte for byte with a Soong build of the same phone. See [Native code](#native-code-of-a-phone), [Java and apps](#java-and-apps-of-a-phone) and [Packages and images](#packages-and-images-of-a-phone).
3. **Android's own toolchain in the BuildStream sandbox**: Clang 22, Rust, Go and the JDK of Android's prebuilts. Nothing in the sandbox comes from the host or from another distribution.
4. **Pinned sources**: everything is fetched from [android.googlesource.com](https://android.googlesource.com/) at fixed commits. A `repo` checkout is not needed, but [can be used](#using-a-local-aosp-tree).

### What was run

A small part of Android is kept in this repository as generated elements, for x86_64 and arm64: seven libraries, a benchmark, and the programs in `examples/`. For arm64 also Android's C library (`libc`, `libm`, `libdl`) and dynamic linker.

| | x86_64 | arm64 (on an x86_64 machine) |
|---|---|---|
| `bst build all.bst` | builds | builds |
| C library used to run the examples | Android 17's, in its workstation build | Android 17's, built here, under QEMU |
| `hello`, `greet-app`, `smoke` (calls 9 of Android's libraries) | pass | pass |
| `api37` (calls `sched_getattr()`, new in API level 37) | passes | passes |

The arm64 programs also passed on a booted arm64 Android 17 (API level 37, on an emulated CPU), both with its own C library and with the one built here. For x86_64, an earlier version of these programs, with simpler compiler options, passed on the Android 17 emulator images `system-images;android-37.0;default;x86_64` and `system-images;android-37.0;google_apis_ps16k;x86_64`. Nothing was run on a physical device.

## Quick start

This needs an x86_64 Linux machine with Python 3.10 or later, git and bubblewrap (`apt install bubblewrap`). It was tested with BuildStream 2.8.2.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install BuildStream==2.8.2 pyyaml pytest

bst build all.bst                               # x86_64
bst --option target_arch arm64 build all.bst    # arm64

# Everything that belongs on a device, as /system/bin and /system/lib64
bst artifact checkout --deps none --directory out system.bst

tools/run-on-bionic.sh hello
tools/run-on-bionic.sh smoke
```

`./run-poc.sh` is a shortcut that also sets up the virtual environment.

## Building the whole phone

From an empty machine to a running phone. These steps were last checked on 2026-12-27; the full build ran on Debian 13.

You need x86_64 Linux, Python 3.10 or later, git, bubblewrap and a network connection to android.googlesource.com. Our build machine has 200 GB of memory and used about 50 GB with 14 builders. For the disk, plan about 300 GB: BuildStream's cache takes 150 GB with the limit below, and the sources come on top. Both are estimates for other machines.

1. **Get the project and BuildStream.**

   ```bash
   sudo apt install git python3-venv bubblewrap
   git clone https://github.com/martinbrook/buildstream-aosp-poc
   cd buildstream-aosp-poc
   python3 -m venv .venv
   source .venv/bin/activate
   pip install BuildStream==2.8.2 pyyaml pytest
   ```

2. **Limit the cache**, in `~/.config/buildstream.conf`. Without this it grows until the disk is nearly full.

   ```yaml
   cache:
     quota: 150G
   ```

3. **Get the descriptions of Android's modules** (about 1 GB, a few minutes) into a directory next to the project. No `repo` checkout is needed.

   ```bash
   python3 -m tools.bp2bst.android ../aosp-bp --checkout
   ```

4. **Write the elements** to `elements/android/`. This takes about 10 minutes the first time. It lists about 100 missing files at the end and exits with 1, which is normal.

   ```bash
   python3 -m tools.bp2bst.android ../aosp-bp --packaging
   ```

5. **Build.** This fetches the sources as it needs them. It took 8 h 20 min on our machine with 14 builders and the sources already there. After an interruption, the same command goes on where it stopped.

   ```bash
   bst --builders 8 --max-jobs 4 build android/packaging.bst android/apexes.bst android/images.bst
   ```

   Use fewer builders with less memory.

6. **Collect the images** that the phone starts from in one folder.

   ```bash
   tools/collect-images.sh ../images
   ```

7. **Start it**: see [Booting the phone](#booting-the-phone).

Without a reference build by Soong there is nothing to compare with, but it isn't needed for building.

## Running the results

On a device or emulator, with `system.bst` checked out to `out` as above:

```bash
adb shell mkdir -p /data/local/tmp/bst
adb push out/system/bin out/system/lib64 /data/local/tmp/bst/
adb shell 'chmod 755 /data/local/tmp/bst/bin/*'
adb shell LD_LIBRARY_PATH=/data/local/tmp/bst/lib64 /data/local/tmp/bst/bin/smoke
```

`tools/run-on-bionic.sh [x86_64|arm64] COMMAND` runs them without a device, on Android 17's C library and dynamic linker:

- **x86_64** uses the prebuilt workstation build (`linux_bionic`) from the Android 17 runtime SDK. Its memory allocator recurses endlessly when started this way, so `runtime/malloc-shim.bst` replaces `malloc()`. The shim is only for this script and is not in `system.bst`.
- **arm64** uses the one for devices, built from source as `runtime/bionic-arm64.bst`. The prebuilt one in the Android 17 tag is of API level 34 and lacks newer functions. On an x86_64 machine this needs `qemu-aarch64-static`.

## How it fits together

```
android-tools/**             the compilers and tools of Android's prebuilts, and a few tools built from source
    ├── x86_64/**, arm64/**  generated: the small part of Android that is kept in this repository
    │       └── system.bst   its files as on a device
    └── android/**           generated, not in git: all native code of the phone, as android/native.bst
```

| Path | Contents |
|---|---|
| `android-modules.yaml` | Which modules are kept in this repository |
| `elements/x86_64/`, `elements/arm64/` | Generated from these, do not edit |
| `elements/android-tools/` | Written by hand, as no `Android.bp` describes these tools |
| `docs/plan.md` | The plan for replacing Soong, with its state and possible follow-up projects |
| `examples/` | Our own programs, with an `Android.bp` like that of any module |
| `products/` | The settings and images of the phones. `kw_arm64` also has its device project and two source patches |
| `elements/unkernel/images.bst` | Written by hand: the files that [unkernel](https://github.com/martinbrook/unkernel) starts `kw_arm64` from |
| `manifests/` | The git projects of the Android release with their commits |
| `plugins/elements/aosp_ninja.py` | Runs a ninja file in an Android tree with only the declared files |
| `plugins/sources/` | `aosp_tree` stages files by their path in the Android tree, `aosp_git` files of one git project |
| `tools/bp2bst/` | The generator and its tests |
| `tools/compare/` | Compares libraries and programs with those of a Soong build |

The Cuttlefish phone, by its elements:

![Android 17 in 25,458 BuildStream elements: 20,003 modules, 4,603 shared headers, 795 Rust crates, 30 handwritten and 27 others](docs/graphics/bst-elements-cuttlefish.png)

## The generator

It needs the `Android.bp` files, `build/soong` and `build/release` of the release, which it can fetch itself (`--checkout`, once). The options of the compilers are read from Soong's source code as text.

```bash
python3 -m tools.bp2bst.android AOSP --checkout     # get these files into the directory AOSP
python3 -m tools.bp2bst.android AOSP --selection    # update elements/x86_64 and elements/arm64
python3 -m tools.bp2bst.android AOSP --native       # write elements/android, for the phone
python3 -m tools.bp2bst.android AOSP --java         # the same for Java, Kotlin and apps
python3 -m tools.bp2bst.android AOSP --packaging    # the same for APEX packages and images
python3 -m tools.bp2bst.android AOSP libz@android_x86_64_silvermont_shared    # or only some modules
pytest tools
```

To keep another module in this repository, add it to a group in `android-modules.yaml` and run it with `--selection`. A program of our own goes into `examples/Android.bp` first.

There is an element for each variant of a module, one for each directory with headers that others include, and one for the sources of each Rust crate. The first kind has a ninja file next to it with the commands for its files. Outputs are at the same paths as Soong's (`out/soong/.intermediates/...`), since some of these paths end up in the files.

## Native code of a phone

`elements/android/native.bst` is all native code that the image of `aosp_cf_x86_64_only_phone` needs, with the tools that generate some of it: about 21,900 elements.

```bash
bst --max-jobs 4 --builders 8 build android/native.bst
python3 -m tools.bp2bst.check_files AOSP --cache CACHE    # compare with the out/ of a Soong build in AOSP
```

All of it builds, except for seven stub libraries without any symbols, for which the linker refuses Soong's commands, too. In the comparison of 2026-12-26, 119,291 files were identical to Soong's and 91 (0.1%) different.

The cause of each is known. Python programs are scripts here and archives in Soong (40 files), `libchrome` has the names of temporary directories in it (25), and the output of clang for BPF programs and `libvixl` depends on the C library that clang runs on (16). The rest is the name and the time of the build (7), and the order of the lines in generated `mod.rs` files (3).

The planning can be checked without building anything, against lists from a Soong run: see `tools/bp2bst/check.py`.

## Java and apps of a phone

All Java, Kotlin and apps of the x86_64 phone build, and the files that Soong installs on the phone for them are all identical to Soong's:

| Installed files | Identical | Different |
|---|---|---|
| Apps (`.apk`) | 124 | 0 |
| Java archives (`.jar`), such as `framework.jar` and `services.jar` | 43 | 0 |
| Code compiled ahead of time (`.odex`, `.vdex`, `.art`, `.oat`) and its profiles | 369 | 0 |

- The lists of the hidden API (`hiddenapi-flags.csv`, `hiddenapi-stub-flags.txt`) are identical too.
- For 15 `.vdex` files of the boot image, Soong installs a copy that it validated. The content is the same as here.

Of all the Java archives that are made on the way, 12,771 are identical and 43 differ. Most of these are stubs for Kotlin's annotation processing, which have the folder of the sources in them. None is on the phone.

`elements/android/java.bst` is every library, app and API description that the phone needs, about 11,000 elements with the tools. Three parts are split off from the element of a module, as there would be circles otherwise:

- `dexpreopt`: ahead-of-time compilation, which needs the compiled boot class path.
- `with-hidden-api`: marks the hidden API in `.dex` files. The list of it is made from the same modules.
- `r8`: the rules for R8 in a library for the build machine, as R8 is made of such libraries itself.

`tools/bp2bst/java_actions.py` works out the steps, and `java_steps.py` has a command for each kind of step. `python3 -m tools.bp2bst.check java-commands` compares them with Soong's.

Soong leaves out resource files that are links to other files, without a message. In `ServiceConnectivityResources` these are the settings for five mobile networks (`mcc310-mnc590`, `mcc310-mnc599`, `mcc311-mnc270`, `mcc311-mnc280` and `mcc311-mnc480`). It is probably a mistake there, but the generator does the same so that the files can be compared.

## Packages and images of a phone

`python3 -m tools.bp2bst.android AOSP --packaging` writes three groups of elements:

- `android/packaging.bst`: the SELinux policy and the small files, such as properties, configuration, kernel modules and licence notices.
- `android/apexes.bst`: the APEX packages.
- `android/images.bst`: the file system of each partition, and the boot, vbmeta, system_other and super images.

`products/*/images.bp` has the modules that Soong makes up for the partitions while it runs. Packages and images are signed with the test keys of Android.

In the comparison of 2026-12-27, the partitions had exactly the files of Soong's: 3,578 are identical and 17 different, none is missing or extra. 89 of the 91 APEX packages that are built here are identical byte for byte, with their signatures. What still differs:

| Where | Difference |
|---|---|
| `build.prop` of each partition | date, user, host and ID of the build |
| `com.android.media.swcodec` | the file system is one block larger, as `apexer` adds up the sizes of folders on the build machine. The files in it are the same |
| `com.android.tethering` and four `.bpf` files of system | the order of the type descriptions. The code is the same |
| `NOTICE.xml.gz` of product and system_ext | six entries, see below |
| `empty_erofs.img` | the owner of its empty root folder |
| Sizes, hashes and signatures of images | follow from the above, and from the time stamps: files have one fixed time here |

The four VNDK packages of older Android versions are prebuilts, as in Soong.

`tools/bp2bst/installs.py` works out which files a module puts where. Two tools compare the results with a Soong build: `check_packages` the steps, and `list_installed` the files on each partition.

The notices with the licences of each partition (`NOTICE.xml.gz`) come from a small database for each partition, where Soong has one for the whole build.
In the notices of product and system_ext, six entries name `protobuf` for a library where Soong has `Android`. Two modules make the same file there, and Soong takes the one that comes first among all modules, which is not the one in the app.

## Booting the phone

On 2026-12-27, the images booted on Cuttlefish on the first try, on a PC with Debian 13 and an Intel HD 530. Soong's images of the same phone were booted there too:

| | Soong | BuildStream |
|---|---|---|
| First boot completed after | 31.1 s | 29.6 s |
| Later boots (6 and 7) | 22.9 to 25.1 s | 23.1 to 25.4 s |
| APEX packages, apps, services | 88, 153, 368 | the same |
| SELinux | enforcing, no denials | enforcing, no denials |
| dm-verity | enforcing | enforcing |
| Crashes, tombstones, restarting services | none | none |

The home screen, the app drawer, Settings and Gallery opened, and touch worked in the browser. Mobile data, Wi-Fi, the camera, storage and a reboot work, with the same results as in Soong's build. Sound was only followed to the phone's audio output.

A selection of 80 modules of Android's Compatibility Test Suite (CTS 17.2 R1, x86) ran on both on 2026-12-28, among them the C and Java libraries, ART, API signatures, SELinux, permissions, networking and graphics. No failure is specific to the BuildStream build:

| Main run | Soong | BuildStream |
|---|---|---|
| Passed | 63,772 | 63,806 |
| Failed | 15 | 14 |

- 13 tests failed on both. Of the 3 others, repeats showed one passing on both, one failing on both every time, and one OpenGL test (`EglConfigTest`) that comes and goes on both: it failed 8 of 16 times on Soong's build and 9 of 16 on this one.
- The graphics app crashed on both in the main run. A second run without the tests that crash or hang gave the same results on both, with 2,328 passed and 1 failed.
- `AImageDecoderTest`, `ImageDecoderTest`, `MatchContentFrameRateTest` and two tests of `BitmapFactoryTest` are left out there. Those that decode 10-bit AVIF images stop the whole virtual machine, in the graphics emulation of this PC.
- This is not a full CTS run, and the causes of the failures that both have were not looked into.

To repeat it, install [Google's host packages](https://github.com/google/android-cuttlefish#installing-the-packages) (tested with version 1.60.2), and unpack the launcher (`cvd-host_package.tar.gz`) that Soong builds for this phone. It is not built with BuildStream yet. The images come from `tools/collect-images.sh`, see [Building the whole phone](#building-the-whole-phone). In a shell of its own, as this changes `HOME`, with `images` and the launcher in the current directory:

```bash
mkdir cvd-host run && tar -xzf cvd-host_package.tar.gz -C cvd-host
cp -r images run/images     # the launcher unpacks super.img and userdata.img in place
export HOME=$PWD/run ANDROID_HOST_OUT=$PWD/cvd-host ANDROID_SOONG_HOST_OUT=$PWD/cvd-host
export ANDROID_PRODUCT_OUT=$PWD/run/images PATH=$PWD/cvd-host/bin:$PATH
export EGL_PLATFORM=surfaceless     # only without a desktop session, such as over SSH
cd run
launch_cvd --system_image_dir=$ANDROID_PRODUCT_OUT --daemon --report_anonymous_usage_stats=n --cpus=4 --memory_mb=4096
stop_cvd                    # when done
```

The screen is in the browser at the address that the launcher prints, below `https://localhost:1443`. From another computer on the network, use the name of the PC instead of `localhost`.

## The arm64 phone for unkernel

`products/kw_arm64` is the Android of [unkernel](https://github.com/martinbrook/unkernel), which runs in a browser page. Built with BuildStream, it starts there to the home screen like the one that Soong builds, and touch works. Sound and internet have not been tested yet. The [plan](docs/plan.md#next-project-the-arm64-phone-for-unkernel) has the results. `elements/android/` holds one phone at a time, so use a second clone to keep the Cuttlefish one.

```bash
python3 -m tools.bp2bst.android ../aosp-bp --packaging --product-dir products/kw_arm64
bst --builders 8 --max-jobs 4 build unkernel/images.bst
bst artifact checkout --deps none --directory ../android-serve unkernel/images.bst
```

The last directory then has `system.raw`, `vendor.raw` and `initrd.cpio`. With unkernel's `kernel.wasm` next to them, it can be its `KW_ANDROID_DIR`.

![kw_arm64 in 22,554 BuildStream elements: 17,646 modules, 4,270 shared headers, 579 Rust crates, 33 handwritten and 26 others](docs/graphics/bst-elements-kw_arm64.png)

How the groups depend on each other:

![From header folders, libraries and tools through generated files, C and C++, Rust and Java to APEX packages, images and the files for unkernel](docs/graphics/elements-flow-kw_arm64.png)

[elements-flow-kw_arm64.html](docs/graphics/elements-flow-kw_arm64.html) is the same as an interactive page: download it and open it in a browser. It counts only what the packages and images need, 22,177 elements.

## Building with Bazel

`tools/bst2bazel` writes a [Bazel](https://bazel.build/) workspace from the same elements. Both builds have one plan: the generator stays as it is, and the elements in `elements/android-tools` are converted too. Each command of a module becomes an action of its own, which is cached and can be run elsewhere, while BuildStream does this for a module at a time.

```bash
python3 -m tools.bp2bst.android AOSP --native                                  # the elements, if not done yet
python3 -m tools.bst2bazel.convert ../aosp-bazel android/native.bst            # or only some elements
(cd ../aosp-bazel && bazel build //:native)
python3 -m tools.bst2bazel.compare ../aosp-bazel android/native.bst            # after building them with BuildStream, too
```

This was tested with Bazel 9.4.0. The workspace has:

- a package for each output directory, at Soong's path (`out/soong/.intermediates/...`), and a target with the name of each element in `//`
- `aosp/`, the files of Android that are needed, as the repository `@aosp`. The commands run in there, unchanged
- `root/`, the shell and the C library of Android's prebuilts. Together with the inputs, these are all that the sandbox has

The sandbox takes much of the time, so there is a cheaper one: `bazel build --config=fast`. It still gives a command only links to its inputs, but the command could read other files of the computer.

Only the headers that a file includes count as inputs of its compilation, so a change to another one doesn't compile it again.

State on 2027-01-01, all for x86_64:

- All native code of the phone loads: 16,771 variants with 136,145 commands, in 33 seconds. It has not been built as a whole yet.
- 568 variants with 2,655 commands were built with both: `libbase`, `libc`, `toybox`, `libbinder`, `logd` and `aconfigd-system`, with everything they need, such as the AIDL compiler, Rust's libraries and generated protobuf code. All 2,872 files that both make are identical. BuildStream's artifacts have 220 more: lists of dependencies from `rustc`, which Bazel doesn't keep (190), copies of Android's own files (24) and `mod.rs` files that nothing reads (6).
- Java, APEX packages and images are not converted yet, and neither are `patches` of a product, which `kw_arm64` needs.

## Comparing with Soong

```bash
python3 -m tools.compare.cli ANDROID/out/target/product/NAME out
```

This compares a checkout of `system.bst` with the product directory of a Soong build. ELF files have to agree in symbols, dependencies, dynamic flags and alignment. Section sizes may differ, and are shown with `--sizes`.

## Moving to another tag

1. Write a file in `manifests/` with the projects of the new tag and their commits, and set it in `project.conf`, `android.py` and `find_includes.py`.
2. Update the commits in `elements/android-tools/` and `elements/runtime/`, and the paths there that have the version of a compiler in them.
3. Set `release_config` in `products/`, and compare the other settings with those of the new release.
4. Get the new files with `--checkout`, run `--selection` and `--native`, and build. What the generator can't handle is listed at the end.

This has not been done yet. New kinds of modules and changes in Soong's Go code will need changes in the generator.

## Using a local AOSP tree

BuildStream can fetch from a local `repo` checkout instead of the network. The projects have to be found below a directory called `platform`:

```bash
mkdir -p ~/aosp-mirror
ln -s /path/to/aosp ~/aosp-mirror/platform
```

Then add this to `~/.config/buildstream.conf`:

```yaml
projects:
  buildstream-aosp-poc:
    mirrors:
    - name: local
      aliases:
        aosp:
        - file:///home/you/aosp-mirror/
    default-mirror: local
```

The pinned commits have to be present in the tree, so it has to be at the same tag. Otherwise BuildStream falls back to the network. This was tested with a clone of `external/zlib` in that layout, not with a complete checkout.

## Remote cache and remote execution

Several computers can share finished elements (remote cache), and one can have its elements built by others (remote execution). BuildStream needs no changes to the elements for either. `tools/remote/` starts both kinds of service with Docker: [BuildGrid](https://gitlab.com/BuildGrid/buildgrid) hands out the commands, and BuildBox runs them and stores all files.

```bash
docker compose -f tools/remote/compose.yml up -d
bst --config tools/remote/buildstream.conf build x86_64/libz.bst
```

- Nothing asks for a password, and whoever reaches port 50051 can run commands on that computer. The services therefore listen only on the computer itself. To use them from another one, forward the ports with `ssh -N -L 50051:localhost:50051 -L 50052:localhost:50052 HOST`.
- Leave out the `remote-execution` part of `buildstream.conf` to use only the cache.
- `JOBS`, `CACHE_SIZE` and `WORKER_SIZE` are explained in `compose.yml`.
- More workers can be added: they only need to reach the two ports.
- Any worker for BuildStream has to use the files of an action as its root folder and accept the properties `unixUID` and `unixGID`. BuildGrid refuses these two unless they are listed, see `tools/remote/buildgrid.yml`. Buildbarn was not tested for Android 17.

Measured on 2026-12-28 with the APEX package `com.android.runtime` and all it needs: 1,149 elements, of which 728 run commands. The PC has 4 cores (i5-6400), the services ran on a server with 32 processors, and the link between them has 1 Gbit/s. Every run started with an empty BuildStream cache, but with the sources there.

| Run | Time | Against the PC alone |
|---|---|---|
| The PC alone | 21:58 min | 1 |
| Remote execution, nothing known to the services (2 runs) | 16:46 and 16:21 min | 1.3 times as fast |
| Remote execution of commands that the services have run before | 3:20 min | 6.6 times as fast |
| Finished package from the shared cache | 6 s | 220 times as fast |
| All 1,149 elements from the shared cache | 1:21 min | 16 times as fast |

- The files of the package were identical whether built on the PC, built remotely or fetched from the cache (the last row was only fetched, not compared).
- Remote execution alone gained little here. The server was only about 29% busy, while the PC sent 8 to 9 GB. The upload and elements that wait for each other are the likely limits, but this was not looked into.
- This was one package. Nothing is known about the whole phone, and the server was not timed building it on its own.

## Roadmap

- [x] Planning: the same modules, variants and dependencies as Soong's
- [x] Native code: C, C++, generated sources, AIDL, Rust and the tools for these
- [x] Java and apps
- [x] Packaging: APEX, SELinux policy and partition images
- [x] Booting the phone
- [x] A selection of Android's own tests on the phone
- [x] Remote cache and remote execution
- [x] An [arm64 phone](#the-arm64-phone-for-unkernel) that starts in a browser page
- [ ] The same phone [with Bazel](#building-with-bazel)

The [plan](docs/plan.md) has the phases in detail. The arm64 phone `kw_arm64` came after it. Work on [Bazel](#building-with-bazel) has started. Possible next: building the compilers and tools from source too.

## License

This repository is under the [MIT license](LICENSE), except for what comes from Android:

- The `Android.bp` files in `tools/bp2bst/tests/data/` are copies from Android and keep the licenses named in each of them.
- The header of the library permission files in `tools/bp2bst/java_classpath.py` is Soong's, under the [Apache License 2.0](LICENSES/Apache-2.0.txt).
- `products/kw_arm64/device/` and `products/kw_arm64/patches/` are the device project of unkernel and a change to Android's sources. They are under the Apache License 2.0 too, and two of the audio settings in `device/audio/` say that they come from Android.

`tools/bp2bst` follows the logic of [Soong](https://android.googlesource.com/platform/build/soong/), which is under the Apache License 2.0 as well. Android's sources and prebuilt tools are not in this repository. They are fetched during a build, and they and what is built from them keep their own licenses.
