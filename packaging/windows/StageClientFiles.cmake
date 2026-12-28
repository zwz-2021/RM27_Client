cmake_minimum_required(VERSION 3.21)

# 只在本次新建的发行目录落盘。按清单复制，不能把本机授权文件带给其他席位。
if(NOT IS_ABSOLUTE "${OUTPUT_DIR}" OR EXISTS "${OUTPUT_DIR}")
    message(FATAL_ERROR "OUTPUT_DIR must be a new absolute directory")
endif()
get_filename_component(root "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
file(MAKE_DIRECTORY "${OUTPUT_DIR}/configs" "${OUTPUT_DIR}/handbook")
foreach(SEAT IN ITEMS infantry heavy commander)
    configure_file("${CMAKE_CURRENT_LIST_DIR}/Start-seat.cmd.in"
        "${OUTPUT_DIR}/Start-${SEAT}.cmd" @ONLY NEWLINE_STYLE CRLF)
    file(COPY "${root}/configs/${SEAT}.official.example.json" DESTINATION "${OUTPUT_DIR}/configs")
endforeach()
file(COPY "${root}/configs/Permissions.md" DESTINATION "${OUTPUT_DIR}/configs")
foreach(guide IN ITEMS Start Subscriptions UiData Operations Handoff)
    file(COPY "${root}/handbook/${guide}.md" DESTINATION "${OUTPUT_DIR}/handbook")
endforeach()
