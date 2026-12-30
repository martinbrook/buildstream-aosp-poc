# device/kw/kw_arm64

The device project of `kw_arm64`, the Android of the [unkernel](https://github.com/martinbrook/unkernel) project, for `android-17.0.0_r2`. It is a copy of `android/device/kw/kw_arm64` there (branch `android-rebase`, commit f6b7083), with an entry for the release configuration `cp4a`. Its README has the instructions for a build with Soong.

The BuildStream build adds this directory to the Android tree, see `local` in `../settings.yaml`. It does not use the makefiles (`*.mk`): what they set is in `settings.yaml` and `images.bp`.
