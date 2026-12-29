set(base_schema "${CMAKE_CURRENT_SOURCE_DIR}/proto/rm27_base.proto")
set(base_generated "${CMAKE_CURRENT_BINARY_DIR}/generated")
file(MAKE_DIRECTORY "${base_generated}")
add_custom_command(
    OUTPUT "${base_generated}/rm27_base.pb.cc" "${base_generated}/rm27_base.pb.h"
    COMMAND $<TARGET_FILE:protobuf::protoc>
        "--proto_path=${CMAKE_CURRENT_SOURCE_DIR}/proto"
        "--cpp_out=${base_generated}" "${base_schema}"
    DEPENDS "${base_schema}" protobuf::protoc
    VERBATIM
)
add_library(rm27_protocol STATIC
    BoardLinkParser.cpp BoardLinkParser.h
    ProtobufFieldReader.cpp ProtobufFieldReader.h
    WireValidation.cpp WireValidation.h
    EventValidation.cpp EventValidation.h
    OptionalScalar.h MatchFields.cpp MatchFields.h
    MapFields.cpp MapFields.h
    ReportFields.cpp ReportFields.h
    DownlinkValidation.cpp DownlinkValidation.h
    RobotFields.cpp RobotFields.h
    SeatFields.cpp SeatFields.h
    PerformanceFields.h UplinkCodec.cpp
    KeyboardMouseCodec.cpp
    BasicCodec.cpp BasicCodec.h
    CommonCommandCodec.cpp CommonCommandCodec.h RequestEncoding.h
    "${base_generated}/rm27_base.pb.cc" "${base_generated}/rm27_base.pb.h")
target_include_directories(rm27_protocol PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/.."
    PRIVATE "${base_generated}")
target_link_libraries(rm27_protocol PUBLIC rm27_domain Qt6::Core PRIVATE protobuf::libprotobuf)

if(BUILD_TESTING)
    add_executable(RM27_ProtocolCheck
        tests/BasicCodecCheck.cpp
        tests/BasicMessageJson.cpp
        tests/BasicMessageJson.h
    )
    target_link_libraries(RM27_ProtocolCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_ProtocolCheck PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME protocol_basic COMMAND RM27_ProtocolCheck)

    add_executable(RM27_CustomControlCheck tests/CustomControlCheck.cpp)
    target_link_libraries(RM27_CustomControlCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_CustomControlCheck PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME protocol_custom_control COMMAND RM27_CustomControlCheck)

    add_executable(RM27_MapClickCmdCheck tests/MapClickCmdCheck.cpp)
    target_link_libraries(RM27_MapClickCmdCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_MapClickCmdCheck PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME protocol_map_click_cmd COMMAND RM27_MapClickCmdCheck)

    add_executable(RM27_MapClickRecipientsCheck tests/MapClickRecipientsCheck.cpp)
    target_link_libraries(RM27_MapClickRecipientsCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_MapClickRecipientsCheck PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME map_click_recipients COMMAND RM27_MapClickRecipientsCheck)

    add_executable(RM27_MapClickContentCheck tests/MapClickContentCheck.cpp)
    target_link_libraries(RM27_MapClickContentCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_MapClickContentCheck PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME map_click_content COMMAND RM27_MapClickContentCheck)

    add_executable(RM27_RuneActivateCommandCheck tests/RuneActivateCommandCheck.cpp)
    target_link_libraries(RM27_RuneActivateCommandCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_RuneActivateCommandCheck PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME protocol_rune_activate COMMAND RM27_RuneActivateCommandCheck)

    add_executable(RM27_AssemblyCommandCheck tests/AssemblyCommandCheck.cpp)
    target_link_libraries(RM27_AssemblyCommandCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_AssemblyCommandCheck PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME protocol_assembly_command COMMAND RM27_AssemblyCommandCheck)

    add_executable(RM27_TechCoreMotionStateSyncCheck tests/TechCoreMotionStateSyncCheck.cpp)
    target_link_libraries(RM27_TechCoreMotionStateSyncCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_TechCoreMotionStateSyncCheck PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME protocol_tech_core_motion_state COMMAND RM27_TechCoreMotionStateSyncCheck)

    add_executable(RM27_PerformanceSyncCheck tests/PerformanceSyncCheck.cpp)
    target_link_libraries(RM27_PerformanceSyncCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_PerformanceSyncCheck PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME protocol_performance_sync COMMAND RM27_PerformanceSyncCheck)

    add_executable(RM27_SentryStatusSyncCheck tests/SentryStatusSyncCheck.cpp)
    target_link_libraries(RM27_SentryStatusSyncCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_SentryStatusSyncCheck PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME protocol_sentry_status_sync COMMAND RM27_SentryStatusSyncCheck)

    add_executable(RM27_SentryCtrlCheck tests/SentryCtrlCheck.cpp)
    target_link_libraries(RM27_SentryCtrlCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_SentryCtrlCheck PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME protocol_sentry_ctrl COMMAND RM27_SentryCtrlCheck)

    add_executable(RM27_PerformanceCommandCheck tests/PerformanceCommandCheck.cpp)
    target_link_libraries(RM27_PerformanceCommandCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_PerformanceCommandCheck PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME protocol_performance_command COMMAND RM27_PerformanceCommandCheck)

    add_executable(RM27_DartCheck tests/DartCheck.cpp)
    target_link_libraries(RM27_DartCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_DartCheck PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME protocol_dart COMMAND RM27_DartCheck)

    add_executable(RM27_CommonCommandCheck tests/CommonCommandCheck.cpp)
    target_link_libraries(RM27_CommonCommandCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_CommonCommandCheck PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME protocol_common_command COMMAND RM27_CommonCommandCheck)
endif()
