cmake_minimum_required(VERSION 3.21)

# 从构建缓存取配套工具，避免把另一套 Qt 或编译器的运行库混入包内。
function(read_cache key output)
    file(STRINGS "${BUILD_DIR}/CMakeCache.txt" lines REGEX "^${key}:[^=]+=")
    list(LENGTH lines count)
    if(NOT count EQUAL 1)
        message(FATAL_ERROR "Missing build setting: ${key}")
    endif()
    string(REGEX REPLACE "^[^=]+=" "" value "${lines}")
    set(${output} "${value}" PARENT_SCOPE)
endfunction()

function(stage_licenses)
    set(OUTPUT_DIR "${OUTPUT_DIR}/licenses")
    include("${CMAKE_CURRENT_LIST_DIR}/CollectLicenses.cmake")
endfunction()

function(require_file name)
    if(NOT EXISTS "${OUTPUT_DIR}/${name}" OR IS_DIRECTORY "${OUTPUT_DIR}/${name}")
        message(FATAL_ERROR "Missing release file: ${name}")
    endif()
    file(SIZE "${OUTPUT_DIR}/${name}" bytes)
    if(bytes EQUAL 0)
        message(FATAL_ERROR "Empty release file: ${name}")
    endif()
endfunction()

read_cache(CMAKE_HOME_DIRECTORY source)
read_cache(CMAKE_BUILD_TYPE config)
read_cache(Qt6_DIR qtConfig)
read_cache(CMAKE_CXX_COMPILER compiler)
file(REAL_PATH "${CMAKE_CURRENT_LIST_DIR}/../.." root)
file(REAL_PATH "${source}" source)
if(NOT source STREQUAL root OR NOT config STREQUAL "Release")
    message(FATAL_ERROR "Use the Release build and packaging scripts from the same source directory")
endif()

get_filename_component(QT_ROOT "${qtConfig}/../../.." ABSOLUTE)
get_filename_component(compilerBin "${compiler}" DIRECTORY)
get_filename_component(MINGW_ROOT "${compilerBin}/.." ABSOLUTE)
set(qtBin "${QT_ROOT}/bin")
set(client "RM27_Client.exe")
if(NOT EXISTS "${FFMPEG_ROOT}/bin/ffmpeg.exe")
    message(FATAL_ERROR "Set FFMPEG_ROOT to the FFmpeg distribution containing bin/ffmpeg.exe")
endif()

include("${CMAKE_CURRENT_LIST_DIR}/StageClientFiles.cmake")
stage_licenses()
file(COPY "${BUILD_DIR}/bin/${client}" DESTINATION "${OUTPUT_DIR}")
file(COPY "${FFMPEG_ROOT}/bin/ffmpeg.exe" DESTINATION "${OUTPUT_DIR}/runtime/ffmpeg")
foreach(runtime IN ITEMS libgcc_s_seh-1.dll libstdc++-6.dll libwinpthread-1.dll)
    file(COPY "${compilerBin}/${runtime}" DESTINATION "${OUTPUT_DIR}")
endforeach()

# 扫描实际 QML 导入。系统图形组件由目标 Windows 提供，调试插件不进入联调包。
set(ENV{PATH} "${qtBin};${compilerBin};$ENV{PATH}")
unset(ENV{QT_PLUGIN_PATH})
unset(ENV{QML_IMPORT_PATH})
unset(ENV{QML2_IMPORT_PATH})
execute_process(
    COMMAND "${qtBin}/windeployqt.exe" --release --no-translations --no-compiler-runtime
        --no-opengl-sw --no-system-d3d-compiler --no-system-dxc-compiler
        --skip-plugin-types qmltooling,generic --qmldir "${root}/apps/client/qml"
        --dir "${OUTPUT_DIR}" --plugindir "${OUTPUT_DIR}"
        --qml-deploy-dir "${OUTPUT_DIR}/qml" "${OUTPUT_DIR}/${client}"
    COMMAND_ERROR_IS_FATAL ANY
)
file(WRITE "${OUTPUT_DIR}/qt.conf" "[Paths]\nPrefix=.\nPlugins=.\nQmlImports=qml\n")

foreach(item IN ITEMS RM27_Client.exe Qt6Core.dll Qt6Gui.dll Qt6Network.dll Qt6Qml.dll
        Qt6Quick.dll Qt6QuickControls2.dll Qt6Multimedia.dll platforms/qwindows.dll
        qml/QtQuick/qmldir qml/QtQuick/Layouts/qmldir qml/QtQuick/Controls/qmldir
        qml/QtQuick/Controls/Basic/qtquickcontrols2basicstyleplugin.dll
        qml/QtMultimedia/quickmultimediaplugin.dll multimedia/windowsmediaplugin.dll
        libgcc_s_seh-1.dll libstdc++-6.dll libwinpthread-1.dll runtime/ffmpeg/ffmpeg.exe)
    require_file("${item}")
endforeach()
