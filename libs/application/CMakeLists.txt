add_library(rm27_application STATIC
    ControllerPort.h
    IDataSource.h
    SubscriptionReply.h
    ClientSession.cpp
    ClientSession.h
    HeavyControlInput.cpp
    HeavyControlInput.h
    HeavyControlScheduler.cpp
    HeavyControlScheduler.h
    HeavyControlWake.cpp
    HeavyControlWake.h
    HeavyControlWriteClock.h
    MapClickInterval.h
    MapClickValidation.cpp
    SampleFreshness.cpp
    SampleFreshness.h
    SessionActions.cpp
    CommandStatus.h
    SessionCommands.cpp
    SessionTopics.h
    SessionCommander.cpp
    SessionSentryMode.cpp
    SessionDart.cpp
    SessionResources.cpp
    SessionAssembly.cpp
    SessionAssemblyOrders.cpp
    SessionAmmo.cpp
    SessionMessages.cpp
    SessionSeatReports.cpp
    SessionTarget.cpp
    SessionByteBlock.cpp
    SessionEvents.cpp
    SessionIdentity.cpp
    SessionMatch.cpp
)
target_include_directories(rm27_application PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/..")
target_link_libraries(rm27_application PUBLIC rm27_domain Qt6::Core PRIVATE rm27_protocol)
