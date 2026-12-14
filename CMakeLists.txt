cmake_minimum_required(VERSION 3.22)

project(Tenebrae VERSION 1.0.0 LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

set(TENEBRAE_ARCH_FLAGS "")
if(CMAKE_SYSTEM_PROCESSOR MATCHES "x86_64|AMD64" OR CMAKE_CROSSCOMPILING)
    set(TENEBRAE_ARCH_FLAGS -O3 -fno-math-errno -ffp-contract=fast -mfpmath=sse -msse2)
endif()

if(CMAKE_CROSSCOMPILING)
    include_directories(BEFORE "${CMAKE_CURRENT_SOURCE_DIR}/cmake/mingw-case-shim")
endif()

# ---------------------------------------------------------------------------
# External pinned dependencies (cloned into gitignored external/).
# ---------------------------------------------------------------------------
set(HIIR_DIR "${CMAKE_CURRENT_SOURCE_DIR}/external/hiir")
set(JUCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/external/JUCE")
set(NAM_DIR "${CMAKE_CURRENT_SOURCE_DIR}/external/NeuralAmpModelerCore")

if(NOT EXISTS "${HIIR_DIR}/Upsampler2xSse.h")
    message(FATAL_ERROR "HIIR v1.50 is missing at external/hiir")
endif()

if(EXISTS "${JUCE_DIR}/CMakeLists.txt")
    add_subdirectory("${JUCE_DIR}" EXCLUDE_FROM_ALL)
else()
    message(FATAL_ERROR "JUCE 7.0.12 is missing at external/JUCE")
endif()

# ---------------------------------------------------------------------------
# tenebrae_dsp — pure C++20, no JUCE / APVTS / NAM.
# ---------------------------------------------------------------------------
add_library(tenebrae_dsp STATIC
    src/dsp/tenebrae_engine.cpp
)
target_include_directories(tenebrae_dsp
    PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/src/dsp" "${HIIR_DIR}" "${CMAKE_CURRENT_SOURCE_DIR}/external"
)
target_compile_options(tenebrae_dsp PRIVATE ${TENEBRAE_ARCH_FLAGS})
target_compile_features(tenebrae_dsp PUBLIC cxx_std_20)

# Minimal deterministic WAV I/O shared by the native CLIs.
add_library(tenebrae_wavio STATIC src/cli/wav_io.cpp)
target_include_directories(tenebrae_wavio PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/src/cli")

# ---------------------------------------------------------------------------
# Embedded assets.
# ---------------------------------------------------------------------------
file(GLOB TENEBRAE_ASSET_FILES CONFIGURE_DEPENDS
     "${CMAKE_CURRENT_SOURCE_DIR}/assets/*.ttf"
     "${CMAKE_CURRENT_SOURCE_DIR}/assets/*.png"
     "${CMAKE_CURRENT_SOURCE_DIR}/assets/*.jpg"
     "${CMAKE_CURRENT_SOURCE_DIR}/assets/layout.json"
     "${CMAKE_CURRENT_SOURCE_DIR}/assets/advanced_layout.json")
juce_add_binary_data(TenebraeAssets SOURCES ${TENEBRAE_ASSET_FILES}
     "${CMAKE_CURRENT_SOURCE_DIR}/docs/iterations/iter_4a/presets_4b.json")

# ---------------------------------------------------------------------------
# tenebrae_ui — look and feel and shared UI resources.
# ---------------------------------------------------------------------------
add_library(tenebrae_ui STATIC
    src/ui/tenebrae_look_and_feel.cpp
    src/ui/layout_loader.cpp
    src/ui/sprite_mip_cache.cpp
    src/ui/rotary_knob.cpp
    src/ui/toggle_switch_3way.cpp
    src/ui/footswitch_button.cpp
    src/ui/glow_led.cpp
    src/ui/top_system_bar.cpp
    src/ui/advanced_layout.cpp
    src/ui/spotlight_overlay.cpp
    src/ui/adv_controls.cpp
    src/ui/advanced_drawer.cpp
    src/ui/about_overlay.cpp
    src/processor/midi_cc_router.cpp
    src/processor/preset_manager.cpp
)
target_include_directories(tenebrae_ui PUBLIC
    "${CMAKE_CURRENT_SOURCE_DIR}/src/ui"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/processor"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/dsp"
    "${HIIR_DIR}"
    "${CMAKE_CURRENT_SOURCE_DIR}/external")
target_link_libraries(tenebrae_ui
    PUBLIC TenebraeAssets
           juce::juce_gui_basics
           juce::juce_graphics
           juce::juce_audio_processors
)
target_compile_definitions(tenebrae_ui PUBLIC
    JUCE_WEB_BROWSER=0
    JUCE_USE_CURL=0
    JUCE_VST3_CAN_REPLACE_VST2=0
    JUCE_DISPLAY_SPLASH_SCREEN=0
    JUCE_REPORT_APP_USAGE=0
)
target_compile_options(tenebrae_ui PRIVATE ${TENEBRAE_ARCH_FLAGS})

# ---------------------------------------------------------------------------
# TenebraePlugin — processor/editor boundary and APVTS adapter.
# ---------------------------------------------------------------------------
add_library(TenebraePlugin STATIC
    src/processor/parameter_layout.cpp
    src/processor/plugin_processor.cpp
    src/processor/plugin_editor.cpp
)
target_include_directories(TenebraePlugin PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/src/processor")
target_link_libraries(TenebraePlugin
    PUBLIC tenebrae_dsp
           tenebrae_ui
           juce::juce_audio_processors
           juce::juce_audio_utils
           juce::juce_gui_extra
)
target_compile_definitions(TenebraePlugin PUBLIC
    JUCE_WEB_BROWSER=0
    JUCE_USE_CURL=0
    JUCE_VST3_CAN_REPLACE_VST2=0
    JUCE_DISPLAY_SPLASH_SCREEN=0
    JUCE_REPORT_APP_USAGE=0
)
target_compile_options(TenebraePlugin PRIVATE ${TENEBRAE_ARCH_FLAGS})

# ---------------------------------------------------------------------------
# Plugin + standalone.
# ---------------------------------------------------------------------------
juce_add_plugin(Tenebrae
    COMPANY_NAME "FEDOROV"
    BUNDLE_ID "com.fedorov.tenebrae"
    IS_SYNTH FALSE
    NEEDS_MIDI_INPUT TRUE
    NEEDS_MIDI_OUTPUT FALSE
    EDITOR_WANTS_KEYBOARD_FOCUS FALSE
    COPY_PLUGIN_AFTER_BUILD FALSE
    PLUGIN_MANUFACTURER_CODE Fedr
    PLUGIN_CODE Tnbr
    VST3_CATEGORIES "Fx"
    FORMATS VST3 Standalone
    VST3_AUTO_MANIFEST FALSE
)
target_sources(Tenebrae PRIVATE
    src/processor/parameter_layout.cpp
    src/processor/plugin_processor.cpp
    src/processor/plugin_editor.cpp
)
target_link_libraries(Tenebrae PRIVATE
    tenebrae_dsp
    tenebrae_ui
    juce::juce_audio_processors
    juce::juce_audio_utils
    juce::juce_gui_extra
)
target_compile_definitions(Tenebrae PUBLIC
    JUCE_WEB_BROWSER=0
    JUCE_USE_CURL=0
    JUCE_VST3_CAN_REPLACE_VST2=0
    JUCE_DISPLAY_SPLASH_SCREEN=0
    JUCE_REPORT_APP_USAGE=0
)
target_compile_options(Tenebrae PRIVATE ${TENEBRAE_ARCH_FLAGS})

if(CMAKE_CROSSCOMPILING)
    enable_language(RC)
    target_sources(Tenebrae_Standalone PRIVATE
        "${CMAKE_CURRENT_SOURCE_DIR}/installer/tenebrae.rc")
    set_source_files_properties("${CMAKE_CURRENT_SOURCE_DIR}/installer/tenebrae.rc"
        PROPERTIES COMPILE_FLAGS "-I${CMAKE_CURRENT_SOURCE_DIR}/installer")

    set(TENEBRAE_STRIP x86_64-w64-mingw32-strip)
    foreach(target Tenebrae_VST3 Tenebrae_Standalone)
        if(TARGET ${target})
            add_custom_command(TARGET ${target} POST_BUILD
                COMMAND ${TENEBRAE_STRIP} --strip-unneeded "$<TARGET_FILE:${target}>"
                COMMENT "strip ${target}")
        endif()
    endforeach()
endif()

# ---------------------------------------------------------------------------
# Native Linux CLIs.
# ---------------------------------------------------------------------------
if(NOT CMAKE_CROSSCOMPILING)
    add_executable(tenebrae_cli src/cli/tenebrae_cli.cpp)
    target_link_libraries(tenebrae_cli PRIVATE tenebrae_dsp tenebrae_wavio)
    target_compile_options(tenebrae_cli PRIVATE ${TENEBRAE_ARCH_FLAGS})

    add_executable(tenebrae_ui_snapshot src/cli/tenebrae_ui_snapshot.cpp)
    target_link_libraries(tenebrae_ui_snapshot PRIVATE TenebraePlugin juce::juce_audio_utils juce::juce_gui_extra)
    target_compile_options(tenebrae_ui_snapshot PRIVATE ${TENEBRAE_ARCH_FLAGS})
    target_compile_definitions(tenebrae_ui_snapshot PRIVATE
        JUCE_MODAL_LOOPS_PERMITTED=1
        JUCE_DISPLAY_SPLASH_SCREEN=0
        JUCE_REPORT_APP_USAGE=0)

    # NAM is Linux-only and never linked into the plugin or Windows targets.
    if(CMAKE_SYSTEM_NAME STREQUAL "Linux" AND EXISTS "${NAM_DIR}/NAM/get_dsp.cpp")
        file(GLOB TENEBRAE_NAM_SOURCES CONFIGURE_DEPENDS
            "${NAM_DIR}/NAM/*.cpp"
            "${NAM_DIR}/NAM/standard/*/*.cpp"
            "${NAM_DIR}/NAM/wavenet/*.cpp")
        add_library(tenebrae_nam STATIC ${TENEBRAE_NAM_SOURCES})
        target_include_directories(tenebrae_nam PUBLIC
            "${NAM_DIR}"
            "${NAM_DIR}/Dependencies/nlohmann"
            "${NAM_DIR}/Dependencies/eigen"
            "${NAM_DIR}/Dependencies/AudioDSPTools"
        )
        target_compile_options(tenebrae_nam PRIVATE -O3 -fno-fast-math -ffp-contract=off -w)
        target_compile_features(tenebrae_nam PUBLIC cxx_std_20)

        add_executable(nam_reamp_cli src/cli/nam_reamp_cli.cpp)
        # Whole-archive keeps the static config-parser registrations (WaveNet,
        # SlimmableContainer, Linear) alive; otherwise the linker drops them.
        target_link_libraries(nam_reamp_cli PRIVATE
            -Wl,--whole-archive tenebrae_nam -Wl,--no-whole-archive
            tenebrae_wavio)
        target_include_directories(nam_reamp_cli PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src/cli")
        set_source_files_properties(src/cli/nam_reamp_cli.cpp PROPERTIES COMPILE_OPTIONS "-fpermissive;-w")
        target_compile_options(nam_reamp_cli PRIVATE -O3 -fno-fast-math -ffp-contract=off)
    endif()
endif()
