set(CMAKE_SYSTEM_NAME Android)
set(CMAKE_SYSTEM_VERSION ${FCA_API})
set(CMAKE_SYSTEM_PROCESSOR aarch64)
set(CMAKE_ANDROID_ARCH_ABI arm64-v8a)
set(ANDROID TRUE)
set(ANDROID_ABI arm64-v8a)
set(ANDROID_PLATFORM android-${FCA_API})
set(CMAKE_HOST_SYSTEM_NAME Linux)

# the compiler is already chosen here, so CMake must not look for an NDK or a gcc toolchain
set(__ANDROID_DETERMINE_COMPILER 1)
macro(__android_determine_compiler lang)
endmacro()

set(CMAKE_C_COMPILER clang)
set(CMAKE_CXX_COMPILER clang++)
set(CMAKE_C_COMPILER_TARGET aarch64-linux-android${FCA_API})
set(CMAKE_CXX_COMPILER_TARGET aarch64-linux-android${FCA_API})
set(CMAKE_ASM_COMPILER_TARGET aarch64-linux-android${FCA_API})
set(CMAKE_SYSROOT "${FCA_SYSROOT}")

set(_fca_bionic "-isystem ${CMAKE_CURRENT_LIST_DIR}/bionic -include ${CMAKE_CURRENT_LIST_DIR}/bionic/fca_bionic.h")
set(CMAKE_C_FLAGS_INIT "${_fca_bionic}")
set(CMAKE_CXX_FLAGS_INIT "${_fca_bionic}")

file(GLOB _fca_unwind "${FCA_SYSROOT}/../lib/clang/*/lib/linux/aarch64/libunwind.a")
set(CMAKE_EXE_LINKER_FLAGS_INIT "--unwindlib=none ${_fca_unwind} -L${FCA_LIBRARIES}")
set(CMAKE_SHARED_LINKER_FLAGS_INIT "--unwindlib=none ${_fca_unwind} -L${FCA_LIBRARIES}")
set(CMAKE_MODULE_LINKER_FLAGS_INIT "--unwindlib=none ${_fca_unwind} -L${FCA_LIBRARIES}")

set(CMAKE_LIBRARY_ARCHITECTURE aarch64-linux-android)
# the API level stubs must win over the static libc and libz one directory up
list(PREPEND CMAKE_LIBRARY_PATH "${FCA_SYSROOT}/usr/lib/aarch64-linux-android/${FCA_API}")
set(CMAKE_SYSTEM_LIBRARY_PATH /usr/lib/aarch64-linux-android/${FCA_API} /usr/lib/aarch64-linux-android)

# appended: a dependency build passes its own roots, which must survive
list(APPEND CMAKE_FIND_ROOT_PATH ${FCA_PREFIXES})
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY BOTH)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE BOTH)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE BOTH)
# pkg-config would answer with the libraries of the machine that builds
set(ENV{PKG_CONFIG_LIBDIR} "${FCA_LIBRARIES}/pkgconfig")
set(ENV{PKG_CONFIG_PATH} "")
if(DEFINED ENV{PREFIX})
  set(CMAKE_IGNORE_PREFIX_PATH "$ENV{PREFIX}")
  set(CMAKE_IGNORE_PATH "$ENV{PREFIX}/include;$ENV{PREFIX}/lib")
else()
  # on a desktop host, keep its own libraries out of the Android build
  set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
  set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
  set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)
endif()


if(FCA_STATIC_DEPS AND CMAKE_BINARY_DIR MATCHES "/_deps/(${FCA_STATIC_DEPS})/")
  get_property(_fca_static GLOBAL PROPERTY FCA_STATIC_LIBRARIES)
  if(NOT _fca_static)
    set_property(GLOBAL PROPERTY FCA_STATIC_LIBRARIES ON)
    function(add_library name)
      set(_args ${ARGN})
      # IN_LIST is unavailable under the old policies some dependencies ask for
      list(FIND _args "IMPORTED" _imported)
      if(_imported EQUAL -1)
        list(TRANSFORM _args REPLACE "^SHARED$" "STATIC")
      endif()
      _add_library(${name} ${_args})
    endfunction()
  endif()
endif()
