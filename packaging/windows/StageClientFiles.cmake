cmake_minimum_required(VERSION 3.21)

# 只在本次新建的发行目录落盘。按清单复制，不能把本机授权文件带给其他席位。
if(NOT IS_ABSOLUTE "${OUTPUT_DIR}" OR EXISTS "${OUTPUT_DIR}")
    message(FATAL_ERROR "OUTPUT_DIR must be a new absolute directory")
endif()
get_filename_component(root "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
file(MAKE_DIRECTORY "${OUTPUT_DIR}/configs" "${OUTPUT_DIR}/handbook")
# 发行包只通过 RM27_Client.exe 选机。样例留在源码包，运行时按环境与编号读取本机设置。
file(COPY "${root}/configs/Permissions.md" DESTINATION "${OUTPUT_DIR}/configs")
foreach(guide IN ITEMS Start Subscriptions UiData Operations Handoff)
    file(COPY "${root}/handbook/${guide}.md" DESTINATION "${OUTPUT_DIR}/handbook")
endforeach()
