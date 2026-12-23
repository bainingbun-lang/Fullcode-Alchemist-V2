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

std::wstring utf8_to_wide(LPCSTR input, size_t byteCount) {
    const auto *bytes = reinterpret_cast<const unsigned char *>(input);
    std::wstring output;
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
        bool sequenceValid = sequenceLength != 0 && offset + sequenceLength <= byteCount;
        for (size_t index = 1; sequenceValid && index < sequenceLength; ++index) {
            const unsigned char continuation = bytes[offset + index];
            if ((continuation & 0xc0) != 0x80) {
                sequenceValid = false;
            } else {
                value = (value << 6) | (continuation & 0x3f);
            }
        }
        if (sequenceValid && (value < minimum || value > 0x10ffff ||
                              (value >= 0xd800 && value <= 0xdfff))) {
            sequenceValid = false;
        }
        if (!sequenceValid) {
            value = replacement_character;
            sequenceLength = 1;
        }
        output.push_back(static_cast<WCHAR>(value));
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

std::string wide_to_utf8(LPCWSTR input, size_t characterCount) {
    std::string output;
    output.reserve(characterCount * 2);
    for (size_t offset = 0; offset < characterCount; ++offset) {
        char32_t value = static_cast<char32_t>(input[offset]);
        if (value > 0x10ffff || (value >= 0xd800 && value <= 0xdfff)) {
            value = replacement_character;
        }
        append_utf8(output, value);
    }
    return output;
}

size_t input_size(LPCSTR input, INT length) {
    return length == -1 ? std::char_traits<char>::length(input) + 1
                        : static_cast<size_t>(length);
}

size_t input_size(LPCWSTR input, INT length) {
    return length == -1 ? std::char_traits<WCHAR>::length(input) + 1
                        : static_cast<size_t>(length);
}

}

std::wstring fca_wide_from_utf8(LPCSTR input, size_t length) {
    return input ? utf8_to_wide(input, length) : std::wstring{};
}

extern "C" {

INT MultiByteToWideChar(UINT codePage, DWORD, LPCSTR input, INT inputLength,
                        LPWSTR output, INT outputLength) {
    if (!input || inputLength < -1 || outputLength < 0 || !supported_code_page(codePage)) {
        SetLastError(error_invalid_parameter);
        return 0;
    }
    const auto converted = utf8_to_wide(input, input_size(input, inputLength));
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
    const auto converted = wide_to_utf8(input, input_size(input, inputLength));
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

INT lstrlenA(LPCSTR text) {
    return text ? static_cast<INT>(std::char_traits<char>::length(text)) : 0;
}

INT lstrlenW(LPCWSTR text) {
    return text ? static_cast<INT>(std::char_traits<WCHAR>::length(text)) : 0;
}

LPSTR lstrcpyA(LPSTR destination, LPCSTR source) {
    if (!destination || !source) {
        return nullptr;
    }
    std::char_traits<char>::copy(destination, source, input_size(source, -1));
    return destination;
}

LPWSTR lstrcpyW(LPWSTR destination, LPCWSTR source) {
    if (!destination || !source) {
        return nullptr;
    }
    std::char_traits<WCHAR>::copy(destination, source, input_size(source, -1));
    return destination;
}

FILE *_wfopen(LPCWSTR fileName, LPCWSTR mode) {
    if (!fileName || !mode) {
        SetLastError(error_invalid_parameter);
        return nullptr;
    }
    const std::string nativeFileName = wide_to_utf8(fileName, input_size(fileName, -1));
    const std::string nativeMode = wide_to_utf8(mode, input_size(mode, -1));
    return std::fopen(nativeFileName.c_str(), nativeMode.c_str());
}

void OutputDebugStringW(LPCWSTR text) {
    if (text) {
        OutputDebugStringA(wide_to_utf8(text, input_size(text, -1)).c_str());
    }
}

BOOL DeleteFileA(LPCSTR fileName) {
    if (!fileName) {
        SetLastError(error_invalid_parameter);
        return FALSE;
    }
    return unlink(fileName) == 0 ? TRUE : FALSE;
}

BOOL DeleteFileW(LPCWSTR fileName) {
    return DeleteFileA(fileName ? wide_to_utf8(fileName, input_size(fileName, -1)).c_str()
                                : nullptr);
}

}
