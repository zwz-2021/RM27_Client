add_library(rm27_domain STATIC
    RunMode.cpp
    RunMode.h
    ClientSnapshot.h
    FieldData.cpp
    FieldData.h
    BasicData.h
    MatchData.h
    ReportData.h
    BasicSample.h
    BasicState.h
    SeatReadings.h
    EventData.cpp
    EventData.h
    RobotIdentity.h
    RobotStaticData.h
    RobotStatusData.h
    SeatStatusData.h
    AssemblyCommand.h
    AssemblyPrerequisite.h
    CustomControl.h
    DartCommand.h
    MatchClock.h
    FieldBounds.h
    MapClickCmd.h
    MapClickContent.h
    MapClickRecipients.h
    PerformanceSelectionCommand.h
    ConnectionState.h
    RuneReading.cpp
    RuneReading.h
    PositionAccess.h
    OperatorSeat.h
)
set_target_properties(rm27_domain PROPERTIES AUTOMOC OFF)
target_include_directories(rm27_domain PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/..")
