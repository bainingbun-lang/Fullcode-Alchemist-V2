#include "windows.h"

#include <cstdio>
#include <string>
#include <unistd.h>

namespace {

constexpr DWORD error_insufficient_buffer = 122;
constexpr DWORD error_invalid_parameter = 87;
constexpr char32_t replacement_character = 0xfffd;

bool supported_code_page(UINT codePage) {
    return codePage == CP_UTF8 || codePage == CP_ACP;
}

void append_utf16(std::u16string &output, char32_t value) {
    if (value <= 0xffff) {
        output.push_back(static_cast<char16_t>(value));
        return;
    }
    value -= 0x10000;
    output.push_back(static_cast<char16_t>(0xd800 + (value >> 10)));
    output.push_back(static_cast<char16_t>(0xdc00 + (value & 0x3ff)));
}

std::u16string utf8_to_utf16(LPCSTR input, INT inputLength) {
    const size_t byteCount = inputLength == -1
        ? std::char_traits<char>::length(input) + 1
        : static_cast<size_t>(inputLength);
    const auto *bytes = reinterpret_cast<const unsigned char *>(input);
    std::u16string output;
    output.reserve(byteCount);
    for (size_t offset = 0; offset < byteCount;) {
        const unsigned char lead = bytes[offset];
        size_t sequenceLength = 0;
        char32_t value = 0;
        char32_t minimum = 0;
        if (lead <= 0x7f) {
            sequenceLength = 1;
            value = lead;
        } else if (lead >= 0xc2 && lead <= 0xdf) {
            sequenceLength = 2;
            value = lead & 0x1f;
            minimum = 0x80;
        } else if (lead >= 0xe0 && lead <= 0xef) {
            sequenceLength = 3;
            value = lead & 0x0f;
            minimum = 0x800;
        } else if (lead >= 0xf0 && lead <= 0xf4) {
            sequenceLength = 4;
            value = lead & 0x07;
            minimum = 0x10000;
        }
        bool valid = sequenceLength != 0 && offset + sequenceLength <= byteCount;
        for (size_t index = 1; valid && index < sequenceLength; ++index) {
            const unsigned char continuation = bytes[offset + index];
            if ((continuation & 0xc0) != 0x80) {
                valid = false;
            } else {
                value = (value << 6) | (continuation & 0x3f);
            }
        }
        if (valid && (value < minimum || value > 0x10ffff ||
                      (value >= 0xd800 && value <= 0xdfff))) {
            valid = false;
        }
        if (!valid) {
            value = replacement_character;
            sequenceLength = 1;
        }
        append_utf16(output, value);
        offset += sequenceLength;
    }
    return output;
}

void append_utf8(std::string &output, char32_t value) {
    if (value <= 0x7f) {
        output.push_back(static_cast<char>(value));
    } else if (value <= 0x7ff) {
        output.push_back(static_cast<char>(0xc0 | (value >> 6)));
        output.push_back(static_cast<char>(0x80 | (value & 0x3f)));
    } else if (value <= 0xffff) {
        output.push_back(static_cast<char>(0xe0 | (value >> 12)));
        output.push_back(static_cast<char>(0x80 | ((value >> 6) & 0x3f)));
        output.push_back(static_cast<char>(0x80 | (value & 0x3f)));
    } else {
        output.push_back(static_cast<char>(0xf0 | (value >> 18)));
        output.push_back(static_cast<char>(0x80 | ((value >> 12) & 0x3f)));
        output.push_back(static_cast<char>(0x80 | ((value >> 6) & 0x3f)));
        output.push_back(static_cast<char>(0x80 | (value & 0x3f)));
    }
}

std::string utf16_to_utf8(LPCWSTR input, INT inputLength) {
    const size_t unitCount = inputLength == -1
        ? std::char_traits<WCHAR>::length(input) + 1
        : static_cast<size_t>(inputLength);
    std::string output;
    output.reserve(unitCount * 2);
    for (size_t offset = 0; offset < unitCount; ++offset) {
        char32_t value = input[offset];
        if (value >= 0xd800 && value <= 0xdbff) {
            if (offset + 1 < unitCount && input[offset + 1] >= 0xdc00 &&
                input[offset + 1] <= 0xdfff) {
                value = 0x10000 + ((value - 0xd800) << 10) +
                    (input[++offset] - 0xdc00);
            } else {
                value = replacement_character;
            }
        } else if (value >= 0xdc00 && value <= 0xdfff) {
            value = replacement_character;
        }
        append_utf8(output, value);
    }
    return output;
}

}

extern "C" {

INT MultiByteToWideChar(UINT codePage, DWORD, LPCSTR input, INT inputLength,
                        LPWSTR output, INT outputLength) {
    if (!input || inputLength < -1 || outputLength < 0 || !supported_code_page(codePage)) {
        SetLastError(error_invalid_parameter);
        return 0;
    }
    const std::u16string converted = utf8_to_utf16(input, inputLength);
    if (!output || outputLength == 0) {
        return static_cast<INT>(converted.size());
    }
    if (static_cast<size_t>(outputLength) < converted.size()) {
        SetLastError(error_insufficient_buffer);
        return 0;
    }
    converted.copy(output, converted.size());
    return static_cast<INT>(converted.size());
}

INT WideCharToMultiByte(UINT codePage, DWORD, LPCWSTR input, INT inputLength,
                        LPSTR output, INT outputLength, LPCSTR, LPBOOL) {
    if (!input || inputLength < -1 || outputLength < 0 || !supported_code_page(codePage)) {
        SetLastError(error_invalid_parameter);
        return 0;
    }
    const std::string converted = utf16_to_utf8(input, inputLength);
    if (!output || outputLength == 0) {
        return static_cast<INT>(converted.size());
    }
    if (static_cast<size_t>(outputLength) < converted.size()) {
        SetLastError(error_insufficient_buffer);
        return 0;
    }
    converted.copy(output, converted.size());
    return static_cast<INT>(converted.size());
}

FILE *_wfopen(LPCWSTR fileName, LPCWSTR mode) {
    if (!fileName || !mode) {
        SetLastError(error_invalid_parameter);
        return nullptr;
    }
    const std::string nativeFileName = utf16_to_utf8(fileName, -1);
    const std::string nativeMode = utf16_to_utf8(mode, -1);
    return std::fopen(nativeFileName.c_str(), nativeMode.c_str());
}

BOOL DeleteFileW(LPCWSTR fileName) {
    if (!fileName) {
        SetLastError(error_invalid_parameter);
        return FALSE;
    }
    const std::string nativeFileName = utf16_to_utf8(fileName, -1);
    return unlink(nativeFileName.c_str()) == 0 ? TRUE : FALSE;
}

}
