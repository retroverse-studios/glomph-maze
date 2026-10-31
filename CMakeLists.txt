# CMakeLists.txt - Modern build system for Glomph Maze
# Copyright 2025, modernization by Claude
# Based on simple.mk

cmake_minimum_required(VERSION 3.15)
project(glomph-maze VERSION 0.8.0 LANGUAGES C)

# C standard - upgraded to C17 for modern safety features
set(CMAKE_C_STANDARD 17)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)  # Disable GNU extensions, ensure portable C17

# Generate compile_commands.json for IDEs
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# POSIX declarations (fileno, strdup, getopt_long, ...) under strict -std=c17:
# glibc hides them without a feature-test macro, macOS does not.
add_compile_definitions(_POSIX_C_SOURCE=200809L _DEFAULT_SOURCE _DARWIN_C_SOURCE)

# Compiler warnings
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    add_compile_options(
        -Wall
        -Wextra
        -Wpedantic
        -Wno-unused-parameter
    )
endif()

# Optional audio support
option(ENABLE_AUDIO "Enable SDL2 audio support (requires SDL2_mixer)" OFF)

# Find curses library
find_package(Curses REQUIRED)

# Find SDL2 and SDL2_mixer if audio enabled
if(ENABLE_AUDIO)
    find_package(PkgConfig QUIET)
    if(PKG_CONFIG_FOUND)
        pkg_check_modules(SDL2 QUIET sdl2)
        pkg_check_modules(SDL2_MIXER QUIET SDL2_mixer)
        
        if(SDL2_FOUND AND SDL2_MIXER_FOUND)
            message(STATUS "SDL2 audio enabled (version ${SDL2_VERSION})")
            set(AUDIO_LIBRARIES ${SDL2_LIBRARIES} ${SDL2_MIXER_LIBRARIES})
            set(AUDIO_INCLUDE_DIRS ${SDL2_INCLUDE_DIRS} ${SDL2_MIXER_INCLUDE_DIRS})
            set(USE_SDL_AUDIO ON)
        else()
            message(WARNING "SDL2 or SDL2_mixer not found, building without audio")
            message(STATUS "Install with: brew install sdl2 sdl2_mixer")
            set(USE_SDL_AUDIO OFF)
        endif()
    else()
        message(WARNING "pkg-config not found, cannot detect SDL2")
        set(USE_SDL_AUDIO OFF)
    endif()
endif()

# Include directories
include_directories(
    ${CMAKE_CURRENT_SOURCE_DIR}/include
    ${CURSES_INCLUDE_DIR}
)

if(USE_SDL_AUDIO)
    include_directories(${AUDIO_INCLUDE_DIRS})
endif()

# Common source files
set(COMMON_SOURCES
    src/myman.c
    src/args.c
    src/utils.c
    src/logic.c
    src/render.c
    src/maze_io.c
    src/sprite_io.c
    src/game_state.c
    src/input_state.c
    src/render_state.c
)

# Define size variants with their tile/sprite files
set(SIZE_HUGE_TILES "chr5x3.txt")
set(SIZE_HUGE_SPRITES "spr10x6.txt")
set(SIZE_BIG_TILES "chr4.txt")  # Default
set(SIZE_BIG_SPRITES "spr8.txt")  # Default
set(SIZE_SMALL_TILES "khr2h.txt")
set(SIZE_SMALL_SPRITES "spr2h.txt")
set(SIZE_SQUARE_TILES "khr1.txt")
set(SIZE_SQUARE_SPRITES "spr1.txt")

# Helper macro to create size variant
macro(add_size_variant name size tiles sprites)
    add_executable(${name} ${COMMON_SOURCES})
    
    target_compile_definitions(${name} PRIVATE
        MYMANVERSION="${PROJECT_VERSION}"
        PRIVATEDATADIR="${CMAKE_INSTALL_PREFIX}/share/glomph-maze-${PROJECT_VERSION}"
        MYMANSIZE="${size}"
        TILEDIR="tiles"
        SPRITEDIR="sprites"
        MAZEDIR="mazes"
        SOUNDDIR="sounds"
        TILEFILE="tiles/${tiles}"
        SPRITEFILE="sprites/${sprites}"
    )
    
    # Add SDL audio support if enabled
    if(USE_SDL_AUDIO)
        target_compile_definitions(${name} PRIVATE USE_SDL_MIXER=1)
        target_include_directories(${name} PRIVATE ${AUDIO_INCLUDE_DIRS})
        target_link_directories(${name} PRIVATE ${SDL2_LIBRARY_DIRS} ${SDL2_MIXER_LIBRARY_DIRS})
        target_link_libraries(${name} ${CURSES_LIBRARIES} ${SDL2_LIBRARIES} ${SDL2_MIXER_LIBRARIES})
    else()
        target_link_libraries(${name} ${CURSES_LIBRARIES})
    endif()
    
    # Install target
    install(TARGETS ${name} DESTINATION bin)
endmacro()

# Create the four size variants
add_size_variant(glomph-xlarge "xlarge" ${SIZE_HUGE_TILES} ${SIZE_HUGE_SPRITES})
add_size_variant(glomph "standard" ${SIZE_BIG_TILES} ${SIZE_BIG_SPRITES})
add_size_variant(glomph-small "small" ${SIZE_SMALL_TILES} ${SIZE_SMALL_SPRITES})
add_size_variant(glomph-tiny "tiny" ${SIZE_SQUARE_TILES} ${SIZE_SQUARE_SPRITES})

# Default target (glomph is the main binary)
add_custom_target(glomph-maze ALL
    DEPENDS glomph
    COMMENT "Building glomph-maze (glomph is the default variant)"
)

# Install data files (paths match TILEDIR/SPRITEDIR/MAZEDIR/SOUNDDIR + PRIVATEDATADIR)
install(DIRECTORY assets/mazes/ DESTINATION share/glomph-maze-${PROJECT_VERSION}/mazes
    FILES_MATCHING PATTERN "*.txt" PATTERN "*.asc")
install(DIRECTORY assets/tiles/ DESTINATION share/glomph-maze-${PROJECT_VERSION}/tiles
    FILES_MATCHING PATTERN "*.txt" PATTERN "*.asc")
install(DIRECTORY assets/sprites/ DESTINATION share/glomph-maze-${PROJECT_VERSION}/sprites
    FILES_MATCHING PATTERN "*.txt" PATTERN "*.asc")
install(DIRECTORY assets/sounds/ DESTINATION share/glomph-maze-${PROJECT_VERSION}/sounds)

# Install documentation
install(FILES README.md LICENSE AUTHORS CHANGELOG.md
    DESTINATION share/doc/glomph-maze-${PROJECT_VERSION})

# Code quality targets
find_program(CLANG_FORMAT clang-format)
if(CLANG_FORMAT)
    add_custom_target(format
        COMMAND ${CLANG_FORMAT} -i
            ${CMAKE_CURRENT_SOURCE_DIR}/src/*.c
            ${CMAKE_CURRENT_SOURCE_DIR}/include/*.h
        WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
        COMMENT "Running clang-format"
    )
endif()

find_program(CLANG_TIDY clang-tidy)
if(CLANG_TIDY)
    add_custom_target(lint
        COMMAND ${CLANG_TIDY}
            ${CMAKE_CURRENT_SOURCE_DIR}/src/*.c
            ${CMAKE_CURRENT_SOURCE_DIR}/include/*.h
            --
            -I${CMAKE_CURRENT_SOURCE_DIR}/include
            -I${CMAKE_CURRENT_SOURCE_DIR}/src/getopt
            ${CURSES_INCLUDE_DIR}
        WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
        COMMENT "Running clang-tidy"
    )
endif()

# Testing support
enable_testing()

# Basic smoke test
add_test(NAME smoke_test_glomph
    COMMAND glomph --help
)
set_tests_properties(smoke_test_glomph PROPERTIES
    PASS_REGULAR_EXPRESSION "Usage:"
)

# Test all variants
add_test(NAME smoke_test_glomph_xlarge COMMAND glomph-xlarge --help)
add_test(NAME smoke_test_glomph_small COMMAND glomph-small --help)
add_test(NAME smoke_test_glomph_tiny COMMAND glomph-tiny --help)

# The default maze must load end-to-end (dump mode exits before gameplay).
# This catches arg-parsing regressions that help/version smokes cannot.
add_test(NAME maze_dump_glomph
    COMMAND glomph -M
    WORKING_DIRECTORY ${CMAKE_BINARY_DIR}
)
set_tests_properties(maze_dump_glomph PROPERTIES
    PASS_REGULAR_EXPRESSION "maze_data"
    DEPENDS data_symlinks
)

# A malformed maze header must be rejected, not crash or hang.
file(WRITE ${CMAKE_BINARY_DIR}/badmaze.txt "1 99999x99999\n#####\n")
add_test(NAME bad_maze_glomph
    COMMAND glomph -M -m badmaze.txt
    WORKING_DIRECTORY ${CMAKE_BINARY_DIR}
)
set_tests_properties(bad_maze_glomph PROPERTIES
    PASS_REGULAR_EXPRESSION "too large"
    DEPENDS data_symlinks
)

# Sanitizer build option
option(ENABLE_ASAN "Enable AddressSanitizer" OFF)
if(ENABLE_ASAN)
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
        add_compile_options(-fsanitize=address,undefined -fno-omit-frame-pointer -g)
        add_link_options(-fsanitize=address,undefined)
        message(STATUS "AddressSanitizer enabled")
    else()
        message(WARNING "AddressSanitizer requested but not supported by compiler")
    endif()
endif()

# Debug/Release configurations
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE "Release" CACHE STRING "Build type" FORCE)
endif()

message(STATUS "Build type: ${CMAKE_BUILD_TYPE}")
message(STATUS "C compiler: ${CMAKE_C_COMPILER_ID} ${CMAKE_C_COMPILER_VERSION}")
message(STATUS "Curses library: ${CURSES_LIBRARIES}")

# Create symlinks to asset directories in build folder for development
add_custom_target(data_symlinks ALL
    COMMAND ${CMAKE_COMMAND} -E create_symlink ${CMAKE_SOURCE_DIR}/assets/tiles ${CMAKE_BINARY_DIR}/tiles
    COMMAND ${CMAKE_COMMAND} -E create_symlink ${CMAKE_SOURCE_DIR}/assets/mazes ${CMAKE_BINARY_DIR}/mazes
    COMMAND ${CMAKE_COMMAND} -E create_symlink ${CMAKE_SOURCE_DIR}/assets/sprites ${CMAKE_BINARY_DIR}/sprites
    COMMAND ${CMAKE_COMMAND} -E create_symlink ${CMAKE_SOURCE_DIR}/assets/sounds ${CMAKE_BINARY_DIR}/sounds
    COMMENT "Creating symlinks to asset directories"
)
