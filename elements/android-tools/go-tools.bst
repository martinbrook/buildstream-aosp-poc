# Tools that are written in Go, most of them of Soong

kind: script

build-depends:
- android-tools/base.bst
- android-tools/go.bst

environment:
  PATH: /aosp/prebuilts/build-tools/path/linux-x86

config:
  commands:
  - |
    export CGO_ENABLED=0 GO111MODULE=off GOTOOLCHAIN=local GOCACHE=/tmp/go-cache HOME=/tmp GOFLAGS=-trimpath
    export GOPATH=/tmp/go
    mkdir -p $GOPATH/src/android $GOPATH/src/boringssl.googlesource.com
    ln -s /aosp/build/soong $GOPATH/src/android/soong
    ln -s /aosp/external/boringssl/src $GOPATH/src/boringssl.googlesource.com/boringssl.git
    go=/aosp/prebuilts/go/linux-x86/bin/go
    bin=%{install-root}/aosp/out/host/linux-x86/bin
    mkdir -p $bin
    cd /aosp/build/soong/cmd
    for tool in bindgen_postprocess rustc_linker rustc_wrapper soong_env; do
      (cd $tool; $go build -o $bin/$tool $(ls *.go | grep -v _test.go))
    done
    (cd strip; $go build -o $bin/soong_strip main.go)
    $go build -o $bin/symbol_inject android/soong/symbol_inject/cmd
    $go build -o $bin/bssl_inject_hash boringssl.googlesource.com/boringssl.git/util/fipstools/inject_hash
