// Uses each of the converted libraries, to be run on bionic.

#include <unistd.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include <bzlib.h>
#include <expat.h>
#include <ffi.h>
#include <fmt/format.h>
#include <lz4.h>
#include <png.h>
#include <zlib.h>
#include <zstd.h>

#define PCRE2_CODE_UNIT_WIDTH 8
#include <pcre2.h>

namespace {

int failures = 0;

void check(const char* name, const std::string& version, bool ok) {
    printf("%-10s %-24s %s\n", name, version.c_str(), ok ? "ok" : "FAILED");
    failures += !ok;
}

// Large enough to use the vectorized code paths, and compressible
std::string test_data() {
    std::string data;
    for (int i = 0; data.size() < 1000000; i++) {
        data += fmt::format("line {} of {:x}\n", i, i * 2654435761u);
    }
    return data;
}

bool test_zlib(const std::string& data) {
    uLongf size = compressBound(data.size());
    std::string compressed(size, 0), output(data.size(), 0);
    if (compress(reinterpret_cast<Bytef*>(compressed.data()), &size,
                 reinterpret_cast<const Bytef*>(data.data()), data.size()) != Z_OK) return false;
    uLongf output_size = output.size();
    return uncompress(reinterpret_cast<Bytef*>(output.data()), &output_size,
                      reinterpret_cast<const Bytef*>(compressed.data()), size) == Z_OK &&
           size < data.size() && output == data &&
           crc32(0, reinterpret_cast<const Bytef*>("123456789"), 9) == 0xcbf43926;
}

bool test_bzip2(const std::string& data) {
    unsigned size = data.size() + data.size() / 100 + 600;
    std::string compressed(size, 0), output(data.size(), 0);
    if (BZ2_bzBuffToBuffCompress(compressed.data(), &size, const_cast<char*>(data.data()),
                                 data.size(), 9, 0, 0) != BZ_OK) return false;
    unsigned output_size = output.size();
    return BZ2_bzBuffToBuffDecompress(output.data(), &output_size, compressed.data(), size, 0, 0) ==
                   BZ_OK &&
           size < data.size() && output == data;
}

bool test_lz4(const std::string& data) {
    std::string compressed(LZ4_compressBound(data.size()), 0), output(data.size(), 0);
    int size = LZ4_compress_default(data.data(), compressed.data(), data.size(), compressed.size());
    return size > 0 && static_cast<size_t>(size) < data.size() &&
           LZ4_decompress_safe(compressed.data(), output.data(), size, output.size()) ==
                   static_cast<int>(data.size()) &&
           output == data;
}

bool test_zstd(const std::string& data) {
    std::string compressed(ZSTD_compressBound(data.size()), 0), output(data.size(), 0);
    size_t size = ZSTD_compress(compressed.data(), compressed.size(), data.data(), data.size(), 3);
    return !ZSTD_isError(size) && size < data.size() &&
           ZSTD_decompress(output.data(), output.size(), compressed.data(), size) == data.size() &&
           output == data;
}

bool test_png() {
    constexpr unsigned kSize = 64;
    std::vector<png_byte> pixels(kSize * kSize * 4), decoded(pixels.size());
    for (size_t i = 0; i < pixels.size(); i++) pixels[i] = i * 7 + i / 256;

    png_image image = {};
    image.version = PNG_IMAGE_VERSION;
    image.width = image.height = kSize;
    image.format = PNG_FORMAT_RGBA;
    png_alloc_size_t size = 0;
    if (!png_image_write_to_memory(&image, nullptr, &size, 0, pixels.data(), 0, nullptr)) return false;
    std::vector<png_byte> file(size);
    if (!png_image_write_to_memory(&image, file.data(), &size, 0, pixels.data(), 0, nullptr)) return false;

    png_image input = {};
    input.version = PNG_IMAGE_VERSION;
    if (!png_image_begin_read_from_memory(&input, file.data(), size)) return false;
    input.format = PNG_FORMAT_RGBA;
    return png_image_finish_read(&input, nullptr, decoded.data(), 0, nullptr) && decoded == pixels;
}

bool test_expat() {
    int elements = 0;
    XML_Parser parser = XML_ParserCreate(nullptr);
    XML_SetUserData(parser, &elements);
    XML_SetStartElementHandler(
            parser, [](void* count, const XML_Char*, const XML_Char**) { ++*static_cast<int*>(count); });
    const char* good = "<a><b x='1'/><b/></a>";
    bool ok = XML_Parse(parser, good, strlen(good), 1) == XML_STATUS_OK && elements == 3;
    XML_ParserReset(parser, nullptr);
    ok = ok && XML_Parse(parser, "<a></b>", 7, 1) == XML_STATUS_ERROR;
    XML_ParserFree(parser);
    return ok;
}

bool test_pcre2() {
    int error;
    PCRE2_SIZE offset;
    auto pattern = reinterpret_cast<PCRE2_SPTR>("(\\w+) (\\d+)$");
    auto subject = reinterpret_cast<PCRE2_SPTR>("this is Android 17");
    pcre2_code* code = pcre2_compile(pattern, PCRE2_ZERO_TERMINATED, 0, &error, &offset, nullptr);
    if (!code) return false;
    pcre2_match_data* match = pcre2_match_data_create_from_pattern(code, nullptr);
    int groups = pcre2_match(code, subject, PCRE2_ZERO_TERMINATED, 0, 0, match, nullptr);
    PCRE2_SIZE* offsets = pcre2_get_ovector_pointer(match);
    bool ok = groups == 3 && offsets[2] == 8 && offsets[4] == 16;
    pcre2_match_data_free(match);
    pcre2_code_free(code);
    return ok;
}

double callee(int a, double b) { return a * b; }

bool test_ffi() {
    ffi_cif cif;
    ffi_type* types[] = {&ffi_type_sint, &ffi_type_double};
    if (ffi_prep_cif(&cif, FFI_DEFAULT_ABI, 2, &ffi_type_double, types) != FFI_OK) return false;
    int a = 6;
    double b = 7.5, result = 0;
    void* values[] = {&a, &b};
    ffi_call(&cif, FFI_FN(callee), &result, values);
    return result == 45;
}

}  // namespace

int main() {
    const std::string data = test_data();

    printf("built for API level %d, page size %d\n", __ANDROID_API__, getpagesize());
    check("bzip2", BZ2_bzlibVersion(), test_bzip2(data));
    check("expat", XML_ExpatVersion(), test_expat());
    check("fmtlib", std::to_string(FMT_VERSION), fmt::format("{:>5.1f}|{:#x}", 3.14159, 255) == "  3.1|0xff");
    check("libffi", "", test_ffi());
    check("libpng", png_get_libpng_ver(nullptr), test_png());
    check("lz4", LZ4_versionString(), test_lz4(data));
    check("pcre2", "", test_pcre2());
    check("zlib", zlibVersion(), test_zlib(data));
    check("zstd", ZSTD_versionString(), test_zstd(data));
    return failures ? EXIT_FAILURE : EXIT_SUCCESS;
}
