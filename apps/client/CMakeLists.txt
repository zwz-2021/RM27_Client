qt_add_executable(RM27_Client WIN32
    main.cpp
    ClientApplication.cpp
    ClientApplication.h
    ConnectionPicker.cpp
    ConnectionPicker.h
    DisplayMetrics.cpp
    DisplayMetrics.h
    HeavyControlFocus.cpp
    HeavyControlFocus.h
    VideoPlayback.cpp
    VideoPlayback.h
    SimulationVideoTrace.cpp
    SimulationVideoTrace.h
    SimulationVideoTimeline.cpp
    SimulationVideoTimeline.h
    LinkRecorder.cpp
    LinkRecorder.h
    LinkDiagnostics.cpp
    LinkDiagnostics.h
    client.qrc
)
find_package(Qt6 REQUIRED COMPONENTS Concurrent)
target_link_libraries(RM27_Client PRIVATE
    rm27_config rm27_diagnostics rm27_transport rm27_presentation rm27_protocol
    Qt6::Gui Qt6::Qml Qt6::Quick Qt6::QuickControls2 Qt6::Multimedia Qt6::Concurrent
)
if(WIN32)
    target_link_libraries(RM27_Client PRIVATE bcrypt)
endif()
# 发行脚本只为归档的源码传入提交号。日常构建可能含本地改动。
set(RM27_SOURCE_REVISION "local" CACHE STRING "Git revision of the archived source")
if(NOT RM27_SOURCE_REVISION STREQUAL "local")
    string(LENGTH "${RM27_SOURCE_REVISION}" revision_length)
    if(NOT RM27_SOURCE_REVISION MATCHES "^[0-9a-f]+$" OR revision_length LESS 7 OR revision_length GREATER 40)
        message(FATAL_ERROR "RM27_SOURCE_REVISION must be local or a Git commit (7-40 hex digits)")
    endif()
endif()
target_compile_definitions(RM27_Client PRIVATE
    RM27_VERSION="${PROJECT_VERSION}+${RM27_SOURCE_REVISION}"
)
set_target_properties(RM27_Client PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
)

if(BUILD_TESTING)
    find_package(Qt6 REQUIRED COMPONENTS Test)
    add_executable(RM27_SessionCheck ../../tests/BasicSessionCheck.cpp)
    target_link_libraries(RM27_SessionCheck PRIVATE rm27_application rm27_config rm27_protocol)
    set_target_properties(RM27_SessionCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME basic_session COMMAND RM27_SessionCheck)

    add_executable(RM27_HeavyControlSessionCheck ../../tests/HeavyControlSessionCheck.cpp)
    target_link_libraries(RM27_HeavyControlSessionCheck PRIVATE rm27_application)
    set_target_properties(RM27_HeavyControlSessionCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME heavy_control_session COMMAND RM27_HeavyControlSessionCheck)

    add_executable(RM27_HeavyControlInputCheck ../../tests/HeavyControlInputCheck.cpp)
    target_link_libraries(RM27_HeavyControlInputCheck PRIVATE rm27_application)
    set_target_properties(RM27_HeavyControlInputCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME heavy_control_input COMMAND RM27_HeavyControlInputCheck)

    add_executable(RM27_HeavyControlSchedulerCheck ../../tests/HeavyControlSchedulerCheck.cpp)
    target_link_libraries(RM27_HeavyControlSchedulerCheck PRIVATE rm27_application)
    set_target_properties(RM27_HeavyControlSchedulerCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME heavy_control_scheduler COMMAND RM27_HeavyControlSchedulerCheck)

    add_executable(RM27_MapClickIntervalCheck ../../tests/MapClickIntervalCheck.cpp)
    target_link_libraries(RM27_MapClickIntervalCheck PRIVATE rm27_application)
    set_target_properties(RM27_MapClickIntervalCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME map_click_interval COMMAND RM27_MapClickIntervalCheck)

    add_executable(RM27_HeavyControlDeliveryCheck ../../tests/HeavyControlDeliveryCheck.cpp)
    target_link_libraries(RM27_HeavyControlDeliveryCheck PRIVATE rm27_application)
    set_target_properties(RM27_HeavyControlDeliveryCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME heavy_control_delivery COMMAND RM27_HeavyControlDeliveryCheck)

    # Requires an interactive desktop. Run separately from other window checks.
    add_executable(RM27_HeavyControlFocusCheck ../../tests/HeavyControlFocusCheck.cpp
        HeavyControlFocus.cpp HeavyControlFocus.h)
    target_include_directories(RM27_HeavyControlFocusCheck PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}")
    target_link_libraries(RM27_HeavyControlFocusCheck PRIVATE rm27_application Qt6::Gui Qt6::Test)
    set_target_properties(RM27_HeavyControlFocusCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")

    add_executable(RM27_RuneViewCheck ../../tests/RuneViewCheck.cpp)
    target_link_libraries(RM27_RuneViewCheck PRIVATE rm27_presentation)
    set_target_properties(RM27_RuneViewCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME rune_view COMMAND RM27_RuneViewCheck)

    add_executable(RM27_PerformanceViewCheck ../../tests/PerformanceViewCheck.cpp)
    target_link_libraries(RM27_PerformanceViewCheck PRIVATE rm27_presentation rm27_protocol)
    set_target_properties(RM27_PerformanceViewCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME performance_view COMMAND RM27_PerformanceViewCheck)

    add_executable(RM27_SentryStatusViewCheck ../../tests/SentryStatusViewCheck.cpp)
    target_link_libraries(RM27_SentryStatusViewCheck PRIVATE rm27_presentation rm27_protocol)
    set_target_properties(RM27_SentryStatusViewCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME sentry_status_view COMMAND RM27_SentryStatusViewCheck)

    add_executable(RM27_TechCoreMotionStateViewCheck ../../tests/TechCoreMotionStateViewCheck.cpp)
    target_link_libraries(RM27_TechCoreMotionStateViewCheck PRIVATE rm27_presentation rm27_protocol)
    set_target_properties(RM27_TechCoreMotionStateViewCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME tech_core_motion_state_view COMMAND RM27_TechCoreMotionStateViewCheck)

    add_executable(RM27_DartStatusViewCheck ../../tests/DartStatusViewCheck.cpp)
    target_link_libraries(RM27_DartStatusViewCheck PRIVATE rm27_presentation rm27_protocol)
    set_target_properties(RM27_DartStatusViewCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME dart_status_view COMMAND RM27_DartStatusViewCheck)

    add_executable(RM27_SentryCtrlResultViewCheck ../../tests/SentryCtrlResultViewCheck.cpp)
    target_link_libraries(RM27_SentryCtrlResultViewCheck PRIVATE rm27_presentation rm27_protocol)
    set_target_properties(RM27_SentryCtrlResultViewCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME sentry_ctrl_result_view COMMAND RM27_SentryCtrlResultViewCheck)

    add_executable(RM27_PerformanceSessionCheck ../../tests/PerformanceSessionCheck.cpp)
    target_link_libraries(RM27_PerformanceSessionCheck PRIVATE rm27_application rm27_protocol)
    set_target_properties(RM27_PerformanceSessionCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME performance_session COMMAND RM27_PerformanceSessionCheck)

    add_executable(RM27_SentryCtrlSessionCheck ../../tests/SentryCtrlSessionCheck.cpp)
    target_link_libraries(RM27_SentryCtrlSessionCheck PRIVATE rm27_application rm27_protocol)
    set_target_properties(RM27_SentryCtrlSessionCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME sentry_ctrl_session COMMAND RM27_SentryCtrlSessionCheck)

    add_executable(RM27_DartOpportunityCheck ../../tests/DartOpportunityCheck.cpp)
    target_link_libraries(RM27_DartOpportunityCheck PRIVATE rm27_application rm27_protocol)
    set_target_properties(RM27_DartOpportunityCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME dart_opportunity COMMAND RM27_DartOpportunityCheck)

    add_executable(RM27_AssemblyTimeCheck ../../tests/AssemblyTimeCheck.cpp)
    target_link_libraries(RM27_AssemblyTimeCheck PRIVATE rm27_domain)
    set_target_properties(RM27_AssemblyTimeCheck PROPERTIES AUTOMOC OFF RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME assembly_time COMMAND RM27_AssemblyTimeCheck)

    add_executable(RM27_AssemblyPrerequisiteCheck ../../tests/AssemblyPrerequisiteCheck.cpp)
    target_link_libraries(RM27_AssemblyPrerequisiteCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_AssemblyPrerequisiteCheck PROPERTIES AUTOMOC OFF RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME assembly_prerequisite COMMAND RM27_AssemblyPrerequisiteCheck)

    add_executable(RM27_AssemblyTimeSessionCheck ../../tests/AssemblyTimeSessionCheck.cpp)
    target_link_libraries(RM27_AssemblyTimeSessionCheck PRIVATE rm27_application rm27_protocol)
    set_target_properties(RM27_AssemblyTimeSessionCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME assembly_time_session COMMAND RM27_AssemblyTimeSessionCheck)

    add_executable(RM27_TechCoreMotionStateSessionCheck ../../tests/TechCoreMotionStateSessionCheck.cpp)
    target_link_libraries(RM27_TechCoreMotionStateSessionCheck PRIVATE rm27_application rm27_protocol)
    set_target_properties(RM27_TechCoreMotionStateSessionCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME tech_core_motion_state_session COMMAND RM27_TechCoreMotionStateSessionCheck)

    add_executable(RM27_DartStatusSessionCheck ../../tests/DartStatusSessionCheck.cpp)
    target_link_libraries(RM27_DartStatusSessionCheck PRIVATE rm27_application rm27_protocol)
    set_target_properties(RM27_DartStatusSessionCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME dart_status_session COMMAND RM27_DartStatusSessionCheck)

    add_executable(RM27_SentryStatusSessionCheck ../../tests/SentryStatusSessionCheck.cpp)
    target_link_libraries(RM27_SentryStatusSessionCheck PRIVATE rm27_application rm27_protocol)
    set_target_properties(RM27_SentryStatusSessionCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME sentry_status_session COMMAND RM27_SentryStatusSessionCheck)

    add_executable(RM27_RuneSessionCheck ../../tests/RuneSessionCheck.cpp)
    target_link_libraries(RM27_RuneSessionCheck PRIVATE rm27_application)
    set_target_properties(RM27_RuneSessionCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME rune_session COMMAND RM27_RuneSessionCheck)

    add_executable(RM27_RuneReadingCheck ../../tests/RuneReadingCheck.cpp)
    target_link_libraries(RM27_RuneReadingCheck PRIVATE rm27_protocol)
    set_target_properties(RM27_RuneReadingCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME rune_reading COMMAND RM27_RuneReadingCheck)

    add_executable(RM27_ModuleStatusCheck ../../tests/ModuleStatusCheck.cpp)
    target_link_libraries(RM27_ModuleStatusCheck PRIVATE rm27_presentation rm27_protocol)
    set_target_properties(RM27_ModuleStatusCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME module_status COMMAND RM27_ModuleStatusCheck)

    add_executable(RM27_ReceiveSelfCheckCheck ../../tests/ReceiveSelfCheckCheck.cpp)
    target_link_libraries(RM27_ReceiveSelfCheckCheck PRIVATE rm27_presentation)
    set_target_properties(RM27_ReceiveSelfCheckCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME receive_self_check COMMAND RM27_ReceiveSelfCheckCheck)

    add_executable(RM27_LinkDiagnosticsCheck ../../tests/LinkDiagnosticsCheck.cpp
        LinkDiagnostics.cpp LinkDiagnostics.h)
    target_include_directories(RM27_LinkDiagnosticsCheck PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}")
    target_link_libraries(RM27_LinkDiagnosticsCheck PRIVATE rm27_presentation)
    set_target_properties(RM27_LinkDiagnosticsCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME link_diagnostics COMMAND RM27_LinkDiagnosticsCheck)

    qt_add_executable(RM27_OverviewRowsCheck ../../tests/OverviewRowsCheck.cpp client.qrc)
    target_link_libraries(RM27_OverviewRowsCheck PRIVATE rm27_presentation
        Qt6::Gui Qt6::Qml Qt6::Quick Qt6::QuickControls2)
    set_target_properties(RM27_OverviewRowsCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME overview_rows COMMAND RM27_OverviewRowsCheck)
    set_tests_properties(overview_rows PROPERTIES TIMEOUT 30
        ENVIRONMENT "QT_QPA_PLATFORM=offscreen;QT_QUICK_BACKEND=software")

    qt_add_executable(RM27_MqttCheck ../../tests/MqttReceiveCheck.cpp client.qrc)
    target_link_libraries(RM27_MqttCheck PRIVATE rm27_transport rm27_presentation rm27_config
        Qt6::Gui Qt6::Qml Qt6::Quick Qt6::QuickControls2 Qt6::Test)
    set_target_properties(RM27_MqttCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")

    if(RM27_FFMPEG_EXECUTABLE)
        get_filename_component(ffmpeg_dir "${RM27_FFMPEG_EXECUTABLE}" DIRECTORY)
        function(add_simulation_video_check name source)
            set(target RM27_${source})
            add_executable(${target} ../../tests/${source}.cpp VideoPlayback.cpp VideoPlayback.h
                SimulationVideoTrace.cpp SimulationVideoTrace.h
                SimulationVideoTimeline.cpp SimulationVideoTimeline.h)
            target_include_directories(${target} PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}")
            target_link_libraries(${target} PRIVATE rm27_transport Qt6::Multimedia Qt6::Test)
            if(WIN32)
                target_link_libraries(${target} PRIVATE bcrypt)
            endif()
            set_target_properties(${target} PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
            add_test(NAME ${name} COMMAND ${target})
            set_tests_properties(${name} PROPERTIES TIMEOUT 30 ENVIRONMENT "RM27_TEST_FFMPEG_DIR=${ffmpeg_dir}")
        endfunction()
        add_simulation_video_check(simulation_frame_delivery SimulationFrameDeliveryCheck)
        add_simulation_video_check(simulation_replay_omissions SimulationReplayOmissionCheck)
        add_simulation_video_check(simulation_video_timeline SimulationVideoTimelineCheck)
    endif()
endif()
