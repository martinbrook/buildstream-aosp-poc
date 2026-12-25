# Everything in this repository, but for what is generated from all of Android (see README.md)

kind: stack

depends:
- system.bst

(?):
- target_arch == "x86_64":
    depends:
      (>):
      - runtime/bionic-x86_64.bst
      - runtime/malloc-shim.bst
- target_arch == "arm64":
    depends:
      (>):
      - runtime/bionic-arm64.bst
