add_library(rm27_video STATIC
    HevcFileDecoder.cpp
    HevcFileDecoder.h
    HevcDecodeProcess.h
    HevcDecodeProcess.cpp
    HevcStreamDecoder.cpp
    HevcStreamDecoder.h
    VideoFrameAssembler.cpp
    VideoFrameAssembler.h
    UdpVideoStatus.h
    VideoReceiveHealth.h
)
target_include_directories(rm27_video PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/..")
target_link_libraries(rm27_video PUBLIC Qt6::Core PRIVATE Qt6::Network)

if(BUILD_TESTING)
    find_package(Qt6 REQUIRED COMPONENTS Test)
    add_executable(RM27_VideoFrameAssemblerCheck ../../tests/VideoFrameAssemblerCheck.cpp)
    target_link_libraries(RM27_VideoFrameAssemblerCheck PRIVATE rm27_video Qt6::Test)
    set_target_properties(RM27_VideoFrameAssemblerCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    add_test(NAME video_frame_assembler COMMAND RM27_VideoFrameAssemblerCheck)

    find_program(RM27_FFMPEG_EXECUTABLE ffmpeg)
    if(RM27_FFMPEG_EXECUTABLE)
        add_executable(RM27_HevcFileDecoderLifecycleCheck ../../tests/HevcFileDecoderLifecycleCheck.cpp)
        target_link_libraries(RM27_HevcFileDecoderLifecycleCheck PRIVATE rm27_video Qt6::Test)
        set_target_properties(RM27_HevcFileDecoderLifecycleCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
        add_test(NAME hevc_file_decoder_lifecycle COMMAND RM27_HevcFileDecoderLifecycleCheck)
        get_filename_component(ffmpeg_dir "${RM27_FFMPEG_EXECUTABLE}" DIRECTORY)
        add_executable(RM27_HevcStreamDecoderCheck ../../tests/HevcStreamDecoderCheck.cpp)
        target_link_libraries(RM27_HevcStreamDecoderCheck PRIVATE rm27_video Qt6::Test)
        set_target_properties(RM27_HevcStreamDecoderCheck PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
        add_test(NAME hevc_stream_decoder COMMAND RM27_HevcStreamDecoderCheck)
        if(WIN32)
            # The Python resource check supplies a measured recording and samples both processes.
            add_executable(RM27_HevcStreamResourceProbe ../../tests/HevcStreamResourceProbe.cpp)
            target_link_libraries(RM27_HevcStreamResourceProbe PRIVATE rm27_video bcrypt)
            set_target_properties(RM27_HevcStreamResourceProbe PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
        endif()
        set_tests_properties(hevc_file_decoder_lifecycle hevc_stream_decoder PROPERTIES
            TIMEOUT 30 ENVIRONMENT "RM27_TEST_FFMPEG_DIR=${ffmpeg_dir}")
    endif()
endif()
