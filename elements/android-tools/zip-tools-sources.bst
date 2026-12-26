kind: import

sources:
- kind: aosp_tree
  directory: aosp
  files:
  - build/blueprint
  - build/soong/cmd/extract_jar_packages
  - build/soong/cmd/merge_zips
  - build/soong/cmd/package_check
  - build/soong/cmd/split_zips
  - build/soong/cmd/zip2zip
  - build/soong/cmd/zipsync
  - build/soong/jar
  - build/soong/response
  - build/soong/third_party/zip
  - build/soong/zip
