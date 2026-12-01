idf_component_register(SRCS "acquisition.c" INCLUDE_DIRS "." REQUIRES esp_driver_touch_sens esp_timer esp_app_format)
execute_process(COMMAND git rev-parse HEAD WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
                OUTPUT_VARIABLE SPATIALCAP_SOURCE_SHA OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET)
if(NOT SPATIALCAP_SOURCE_SHA)
    set(SPATIALCAP_SOURCE_SHA "unknown")
endif()
configure_file(source_identity.h.in source_identity.h @ONLY)
target_include_directories(${COMPONENT_LIB} PRIVATE ${CMAKE_CURRENT_BINARY_DIR})
