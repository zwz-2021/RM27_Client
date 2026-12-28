cmake_minimum_required(VERSION 3.21)

# 只取本次构建使用的源包和安装目录，避免从 PATH 拿到其他版本的声明。
foreach(input IN ITEMS BUILD_DIR QT_ROOT MINGW_ROOT FFMPEG_ROOT)
    if(NOT IS_DIRECTORY "${${input}}")
        message(FATAL_ERROR "Missing directory: ${input}")
    endif()
endforeach()
if(NOT IS_ABSOLUTE "${OUTPUT_DIR}" OR EXISTS "${OUTPUT_DIR}")
    message(FATAL_ERROR "OUTPUT_DIR must be a new absolute directory")
endif()

function(collect source destination)
    foreach(name IN LISTS ARGN)
        set(path "${source}/${name}")
        if(NOT EXISTS "${path}" OR IS_DIRECTORY "${path}")
            message(FATAL_ERROR "Missing license or attribution: ${path}")
        endif()
        file(SIZE "${path}" size)
        if(size EQUAL 0)
            message(FATAL_ERROR "Empty license or attribution: ${path}")
        endif()
        file(COPY "${path}" DESTINATION "${OUTPUT_DIR}/${destination}")
    endforeach()
endfunction()

get_filename_component(root "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
collect("${root}/handbook" "." ThirdParty.md)
collect("${root}/simulator" FieldMap LICENSE)
collect("${root}/simulator/licenses" FieldMap upstream-public-assets.json)

set(deps "${BUILD_DIR}/_deps")
collect("${deps}/abseil-src" Abseil LICENSE AUTHORS)
collect("${deps}/protobuf-src" Protobuf LICENSE)
collect("${deps}/protobuf-src/third_party/utf8_range" Protobuf/utf8_range LICENSE)
collect("${deps}/paho_mqtt_c-src" Paho LICENSE NOTICE epl-v20 edl-v10 about.html notice.html)
collect("${FFMPEG_ROOT}" FFmpeg LICENSE README.txt)

set(licenses "${MINGW_ROOT}/licenses")
collect("${licenses}/gcc" MinGW/gcc COPYING COPYING.LIB COPYING.RUNTIME COPYING3 COPYING3.LIB)
collect("${licenses}/mingw-w64" MinGW/mingw-w64 COPYING COPYING.MinGW-w64-runtime.txt
    COPYING.MinGW-w64.txt DISCLAIMER DISCLAIMER.PD direct-x-COPYING.lib direct-x-readme.txt ddk-readme.txt)
collect("${licenses}/winpthreads" MinGW/winpthreads COPYING)

# 配套工具链提供的 GNU 许可原文分别为 GPLv3、LGPLv3 和 LGPLv2.1。
collect("${licenses}/gcc" Qt COPYING3 COPYING3.LIB COPYING.LIB)
foreach(module IN ITEMS qtbase qtdeclarative qtmultimedia qtsvg qttasktree)
    collect("${QT_ROOT}/sbom" Qt "${module}-6.11.2.spdx.json")
endforeach()
