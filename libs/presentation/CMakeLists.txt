add_library(rm27_presentation STATIC
    ControllerMonitor.h
    ControllerMonitor.cpp
    ClientViewModel.cpp
    ClientViewModel.h
    FieldView.cpp
    FieldReadings.cpp
    FieldReadings.h
    DiagnosticSnapshot.cpp
    TopicRows.cpp
    PositionText.cpp
    DartReading.cpp
    SentryQuotes.cpp
    SentryCommandText.cpp
    SentryReading.cpp
    OperatorStateText.cpp
    BuffText.cpp
    AssemblyReading.cpp
    InfantryReadings.cpp
    ModuleStatusText.cpp
    RobotLifeText.cpp
    EventText.cpp
    MatchStatusText.cpp
    RobotStatusText.cpp
    DisplayText.cpp
    ConnectionText.cpp
    VideoSelfCheck.cpp
    ReceiveCheck.h
    VideoStatusText.cpp
    DisplayText.h
    FieldProjection.cpp
    FieldProjection.h
    HeavyResources.cpp
    MapClickDraft.cpp
    ReceiveSelfCheck.cpp
)
target_include_directories(rm27_presentation PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/..")
target_link_libraries(rm27_presentation PUBLIC rm27_application Qt6::Core)
