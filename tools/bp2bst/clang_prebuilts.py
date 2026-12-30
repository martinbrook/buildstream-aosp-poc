"""What the load hooks in prebuilts/clang/host/linux-x86/soong/clangprebuilts.go add to the libraries of the compiler."""

from typing import Dict

from .variants import Target

# The names of architectures in the paths of the compiler
LIBCXX_ARCHES = {"arm64": "aarch64", "x86": "i386"}
RUNTIME_ARCHES = {"arm64": "aarch64", "x86": "i686"}

NO_STL = {"stl": "none"}
RUNTIME = {"system_shared_libs": [], "stl": "none"}

LIBCXX = {
    "libc++": ("platform", "libc++.so", "libc++.so"),
    "ndk_libc++_shared": ("ndk", "libc++_shared.so", ""),
    "libc++_static": ("platform", "libc++_static.a", "libc++.a"),
    "libc++_static_noexcept": ("platform_noexcept", "libc++_static_noexcept.a", ""),
    "ndk_libc++_static": ("ndk", "libc++_static.a", ""),
    "libc++demangle": ("platform", "libc++demangle.a", ""),
    "libc++demangle_noexcept": ("platform_noexcept", "libc++demangle_noexcept.a", ""),
    "ndk_libc++abi": ("ndk", "libc++abi.a", ""),
    "libc++abi_static": ("", "", "libc++abi.a"),
    "libc++abi_shared": ("", "", "libc++abi.so"),
}


def _llvm_source(name: str, target: Target, clang: str, runtime: str) -> str:
    arch = LIBCXX_ARCHES.get(target.arch, target.arch)
    host = f"{clang}/lib/{arch}-unknown-linux-gnu"
    if name in LIBCXX:
        directory, device_file, host_file = LIBCXX[name]
        if target.is_device:
            return device_file and f"{clang}/android_libc++/{directory}/{arch}/lib/{device_file}"
        return host_file and f"{host}/{host_file}"
    if target.is_device:
        return f"{runtime}/{arch}/{name}.a"
    if target.arch == "x86_64":
        return {"libclang-cpp_host": f"{clang}/lib/libclang-cpp.so",
                "libsimpleperf_readelf": f"{host}/{name}.a"}.get(name, "")
    return ""


def load_hook(kind: str, name: str, own: Dict[str, str], is_llndk: bool, moved_to_apex: bool, target: Target, clang: str) -> Dict:
    """The properties for a module, given its own lib_name and suffix. Paths are relative to its directory."""
    name = name.removeprefix("prebuilt_")
    runtime = f"{clang}/lib/clang/*/lib/linux"
    if kind.startswith(("llvm_prebuilt_library", "ndk_prebuilt_")):
        source = _llvm_source(name, target, clang, runtime)
        return {**({} if "static" in kind else NO_STL), **({"srcs": [source]} if source else {})}
    if kind == "libclang_rt_prebuilt_object":
        arch = LIBCXX_ARCHES.get(target.arch, target.arch)
        return {**RUNTIME, "srcs": [f"{runtime}/../{arch}-unknown-linux-gnu/{name}.o"]}
    if not kind.startswith("libclang_rt_prebuilt_library"):
        return {}

    name, suffix = own.get("lib_name") or name, own.get("suffix") or ""
    if "static" in kind:
        name = name.removesuffix(".static")
    if target.is_device:
        arch = RUNTIME_ARCHES.get(target.arch, target.arch)
        directory, stem = runtime, f"{name}-{arch}-android{suffix}"
    else:
        arch = LIBCXX_ARCHES.get(target.arch, target.arch)
        directory, stem = f"{runtime}/../{arch}-unknown-linux-gnu", f"{name}{suffix}"
    result = {**RUNTIME, "no_libcrt": True}
    if "static" in kind:
        return {**result, "srcs": [f"{directory}/{stem}.a"]}
    result.update(srcs=[f"{directory}/{stem}.so"], stem=stem, sanitize={"never": True}, strip={"none": True},
                  pack_relocations=False)
    if is_llndk:
        symbols = f"{runtime}/{stem}.map.txt"
        result.update(stubs={"versions": ["29", "10000"], "symbol_file": symbols}, llndk={"symbol_file": symbols, "moved_to_apex": moved_to_apex})
    return result
