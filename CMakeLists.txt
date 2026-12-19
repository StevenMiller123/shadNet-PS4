# SPDX-FileCopyrightText: Copyright 2026 shadPS4 Emulator Project
# SPDX-License-Identifier: GPL-2.0-or-later

cmake_minimum_required(VERSION 3.20)
include(ExternalProject)

if(NOT CMAKE_TOOLCHAIN_FILE)
    set(CMAKE_TOOLCHAIN_FILE "${CMAKE_CURRENT_SOURCE_DIR}/cmake/ps4-toolchain.cmake" CACHE FILEPATH "PS4 toolchain")
endif()

# generate git revision information
include("${CMAKE_CURRENT_SOURCE_DIR}/externals/cmake-modules/GetGitRevisionDescription.cmake")
get_git_head_revision(GIT_REF_SPEC GIT_REV)
git_describe(GIT_DESC --always --long --dirty)
git_branch_name(GIT_BRANCH)
string(TIMESTAMP BUILD_DATE "%Y-%m-%d %H:%M:%S")

message("start git things")

execute_process(
  COMMAND git rev-list --count @
  OUTPUT_VARIABLE GIT_REV_LIST_NUMBER
  RESULT_VARIABLE GIT_REV_LIST_RESULT
  ERROR_QUIET
  OUTPUT_STRIP_TRAILING_WHITESPACE
)

# Try to get the upstream remote and branch
message("check for remote and branch")
execute_process(
  COMMAND git rev-parse --abbrev-ref --symbolic-full-name @{u}
  OUTPUT_VARIABLE GIT_REMOTE_NAME
  RESULT_VARIABLE GIT_REMOTE_RESULT
  ERROR_QUIET
  OUTPUT_STRIP_TRAILING_WHITESPACE
)

# If there's no upstream set or the command failed, check remote.pushDefault
if (GIT_REMOTE_RESULT OR GIT_REMOTE_NAME STREQUAL "")
  message(STATUS "check default push")
  execute_process(
    COMMAND git config --get remote.pushDefault
    OUTPUT_VARIABLE GIT_REMOTE_NAME
    RESULT_VARIABLE GIT_REMOTE_RESULT
    ERROR_QUIET
    OUTPUT_STRIP_TRAILING_WHITESPACE
  )
  message(STATUS "got remote: ${GIT_REMOTE_NAME}")
endif()

# If running in GitHub Actions and the above fails
if (GIT_REMOTE_RESULT OR GIT_REMOTE_NAME STREQUAL "")
  message(STATUS "check github")
  set(GIT_REMOTE_NAME "origin")

  # Retrieve environment variables
  if (DEFINED ENV{GITHUB_HEAD_REF} AND NOT "$ENV{GITHUB_HEAD_REF}" STREQUAL "")
    message(STATUS "github head ref: $ENV{GITHUB_HEAD_REF}")
    set(GITHUB_HEAD_REF "$ENV{GITHUB_HEAD_REF}")
  else()
    set(GITHUB_HEAD_REF "")
  endif()

  if (DEFINED ENV{GITHUB_REF} AND NOT "$ENV{GITHUB_REF}" STREQUAL "")
    message(STATUS "github ref: $ENV{GITHUB_REF}")
    string(REGEX REPLACE "^refs/[^/]*/" "" GITHUB_BRANCH "$ENV{GITHUB_REF}")
    string(REGEX MATCH "refs/pull/([0-9]+)/merge" MATCHED_REF "$ENV{GITHUB_REF}")
    if (MATCHED_REF)
      set(PR_NUMBER "${CMAKE_MATCH_1}")
      set(GITHUB_BRANCH "")
      message(STATUS "PR number: ${PR_NUMBER}")
    else()
      set(PR_NUMBER "")
    endif()
  else()
    set(GITHUB_BRANCH "")
    set(PR_NUMBER "")
  endif()

  if (NOT "${PR_NUMBER}" STREQUAL "" AND NOT "${GITHUB_HEAD_REF}" STREQUAL "")
    set(GIT_BRANCH "pr-${PR_NUMBER}-${GITHUB_HEAD_REF}")
  elseif (NOT "${PR_NUMBER}" STREQUAL "" AND NOT "${GITHUB_BRANCH}" STREQUAL "")
    set(GIT_BRANCH "pr-${PR_NUMBER}-${GITHUB_BRANCH}")
  elseif (NOT "${PR_NUMBER}" STREQUAL "")
    set(GIT_BRANCH "pr-${PR_NUMBER}")
  elseif ("${PR_NUMBER}" STREQUAL "" AND NOT "${GITHUB_HEAD_REF}" STREQUAL "")
    set(GIT_BRANCH "${GITHUB_HEAD_REF}")
  elseif ("${PR_NUMBER}" STREQUAL "" AND NOT "${GITHUB_BRANCH}" STREQUAL "")
    set(GIT_BRANCH "${GITHUB_BRANCH}")
  elseif ("${PR_NUMBER}" STREQUAL "" AND NOT "${GITHUB_REF}" STREQUAL "")
    set(GIT_BRANCH "${GITHUB_REF}")
  elseif("${GIT_BRANCH}" STREQUAL "")
    message(STATUS "couldn't find branch")
    set(GIT_BRANCH "detached-head")
  endif()
else()
  # Extract remote name if the output contains a remote/branch format
  string(FIND "${GIT_REMOTE_NAME}" "/" INDEX)
  if (INDEX GREATER -1)
    string(SUBSTRING "${GIT_REMOTE_NAME}" 0 "${INDEX}" GIT_REMOTE_NAME)
  elseif("${GIT_REMOTE_NAME}" STREQUAL "")
    message(STATUS "reset to origin")
    set(GIT_REMOTE_NAME "origin")
  endif()
endif()

# Get remote link
message(STATUS "getting remote link")
execute_process(
  COMMAND git config --get remote.${GIT_REMOTE_NAME}.url
  OUTPUT_VARIABLE GIT_REMOTE_URL
  OUTPUT_STRIP_TRAILING_WHITESPACE
)

# Set Version
set(APP_VERSION "${GIT_REV_LIST_NUMBER}")

configure_file("${CMAKE_CURRENT_SOURCE_DIR}/src/common/scm_rev.cpp.in" "${CMAKE_CURRENT_BINARY_DIR}/src/common/scm_rev.cpp" @ONLY)

if(CMAKE_GENERATOR MATCHES "Visual Studio")
    message(FATAL_ERROR "Visual Studio build system is not supported, use Ninja")
endif()

get_filename_component(PLUGIN_NAME "${CMAKE_CURRENT_SOURCE_DIR}" NAME)
project(${PLUGIN_NAME} LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 26)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON CACHE INTERNAL "")
set(CMAKE_COLOR_DIAGNOSTICS ON)

set(PLUGIN_HOST_EXE_SUFFIX "")
set(PLUGIN_LLVM_HINTS "")
foreach(LLVM_ENV_VAR LLVM_DIR LLVM_PATH)
    if(NOT "$ENV{${LLVM_ENV_VAR}}" STREQUAL "")
        file(TO_CMAKE_PATH "$ENV{${LLVM_ENV_VAR}}" LLVM_ENV_PATH)
        list(APPEND PLUGIN_LLVM_HINTS "${LLVM_ENV_PATH}/bin")
    endif()
endforeach()
if(CMAKE_HOST_SYSTEM_NAME STREQUAL "Linux")
    set(PLUGIN_CDIR "linux")
elseif(CMAKE_HOST_SYSTEM_NAME STREQUAL "Darwin")
    set(PLUGIN_CDIR "macos")
    list(APPEND PLUGIN_LLVM_HINTS "/usr/local/opt/llvm/bin" "/opt/homebrew/opt/llvm/bin")
elseif(CMAKE_HOST_SYSTEM_NAME STREQUAL "Windows")
    set(PLUGIN_CDIR "windows")
    set(PLUGIN_HOST_EXE_SUFFIX ".exe")
    list(APPEND PLUGIN_LLVM_HINTS "C:/Program Files/LLVM/bin")
else()
    message(FATAL_ERROR "Unsupported host platform: ${CMAKE_HOST_SYSTEM_NAME}")
endif()

find_program(PLUGIN_LD NAMES ld.lld HINTS ${PLUGIN_LLVM_HINTS})
if(NOT PLUGIN_LD)
    message(FATAL_ERROR "ld.lld not found")
endif()

option(PLUGIN_DEBUG "Build debug configuration" OFF)

if(PLUGIN_DEBUG)
    set(PLUGIN_DEBUG_FLAG "-D__FINAL__=0")
    set(PLUGIN_BUILD_TYPE "_debug")
else()
    set(PLUGIN_DEBUG_FLAG "-D__FINAL__=1")
    set(PLUGIN_BUILD_TYPE "_final")
endif()
set(PLUGIN_LOG_TYPE "-D__USE_PRINTF__")

set(PROJ_DIR       "${CMAKE_CURRENT_SOURCE_DIR}/src")
set(EXTERNALS_DIR  "${CMAKE_CURRENT_SOURCE_DIR}/externals")
set(BUILD_FOLDER   "${CMAKE_CURRENT_SOURCE_DIR}/bin/plugins")

set(TARGET_PRX_DIR "${BUILD_FOLDER}/prx${PLUGIN_BUILD_TYPE}")
set(TARGET_ELF_DIR "${BUILD_FOLDER}/elf${PLUGIN_BUILD_TYPE}")
set(TARGET_ELF     "${TARGET_ELF_DIR}/${PLUGIN_NAME}")
set(TARGET_PRX     "${TARGET_PRX_DIR}/${PLUGIN_NAME}.prx")
# Same plugin as a PS5 native module: EI_ABIVERSION 3 and no R+X segment.
set(TARGET_ELF_PS5 "${TARGET_ELF_DIR}/shadNet-PS5")
set(TARGET_PRX_PS5 "${TARGET_PRX_DIR}/shadNet-PS5.sprx")
set(PLUGIN_PS5_ABI_VERSION 3)
# SDK versions written into the PS5 module param, the same values as PS5 SDK 10.00 modules.
# A PS5 refuses modules whose SDK version is newer than its firmware.
set(PLUGIN_PS5_PS4_SDK_VERSION 0x12090001)
set(PLUGIN_PS5_SDK_VERSION 0x10000040)

# Python writes the PS5 copy of the plugin.
find_package(Python3 REQUIRED COMPONENTS Interpreter)

if(NOT DEFINED OO_PS4_TOOLCHAIN)
    set(OO_PS4_TOOLCHAIN "$ENV{OO_PS4_TOOLCHAIN}")
endif()
if(OO_PS4_TOOLCHAIN STREQUAL "")
    message(FATAL_ERROR "OO_PS4_TOOLCHAIN is not set")
endif()

if(NOT DEFINED GOLDHEN_SDK)
    set(GOLDHEN_SDK "${EXTERNALS_DIR}/goldhen_plugins_sdk")
endif()

file(TO_CMAKE_PATH "${OO_PS4_TOOLCHAIN}" OO_PS4_TOOLCHAIN)
file(TO_CMAKE_PATH "${GOLDHEN_SDK}" GOLDHEN_SDK)
string(REGEX REPLACE "/+$" "" OO_PS4_TOOLCHAIN "${OO_PS4_TOOLCHAIN}")
string(REGEX REPLACE "/+$" "" GOLDHEN_SDK "${GOLDHEN_SDK}")

message("OpenOrbis Toolchain at ${OO_PS4_TOOLCHAIN}")
message("GoldHEN Plugins SDK at ${GOLDHEN_SDK}")

set(PLUGIN_CREATE_FSELF "${OO_PS4_TOOLCHAIN}/bin/${PLUGIN_CDIR}/create-fself${PLUGIN_HOST_EXE_SUFFIX}"
    CACHE FILEPATH "Path to OpenOrbis create-fself for this host")

file(MAKE_DIRECTORY "${TARGET_PRX_DIR}")
file(MAKE_DIRECTORY "${TARGET_ELF_DIR}")

# The PS5 rejects native modules with an R+X segment. OpenOrbis's link.x puts the read-only
# sections right after .text, so the PS5 link script starts them on a new page. That lets
# cmake/make_ps5_prx.py split them into their own read-only segment and make .text execute-only.
set(PLUGIN_LINK_SCRIPT "${OO_PS4_TOOLCHAIN}/link.x")
set(PLUGIN_LINK_SCRIPT_PS5 "${CMAKE_CURRENT_BINARY_DIR}/link_ps5.x")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${PLUGIN_LINK_SCRIPT}")
file(READ "${PLUGIN_LINK_SCRIPT}" PLUGIN_LINK_SCRIPT_CONTENT)
string(REPLACE "\r\n" "\n" PLUGIN_LINK_SCRIPT_CONTENT "${PLUGIN_LINK_SCRIPT_CONTENT}")
set(PLUGIN_LINK_SCRIPT_TEXT_END "\t\t*(.text .text.*)\n\t}\n")
string(FIND "${PLUGIN_LINK_SCRIPT_CONTENT}" "${PLUGIN_LINK_SCRIPT_TEXT_END}" PLUGIN_LINK_SCRIPT_TEXT_POS)
if(PLUGIN_LINK_SCRIPT_TEXT_POS EQUAL -1)
    message(FATAL_ERROR "Could not find the end of .text in ${PLUGIN_LINK_SCRIPT}")
endif()
string(REPLACE "${PLUGIN_LINK_SCRIPT_TEXT_END}"
    "${PLUGIN_LINK_SCRIPT_TEXT_END}\n\t# PS5: read-only data starts on its own page.\n\t.dynsym : ALIGN(0x4000) {\n\t\t*(.dynsym)\n\t}\n"
    PLUGIN_LINK_SCRIPT_CONTENT "${PLUGIN_LINK_SCRIPT_CONTENT}")
file(WRITE "${PLUGIN_LINK_SCRIPT_PS5}" "${PLUGIN_LINK_SCRIPT_CONTENT}")

set(PLUGIN_LIBS
    -lSceLibcInternal
    -lGoldHEN_SDK
    -lgh_crtprx
    -lkernel
    -lc
    -lc++
    -lSceAppContent
    -lSceCommonDialog
    -lSceImeDialog
    -lSceInvitationDialog
    -lSceMsgDialog
    -lScePad
    -lSceSsl
    -lSceSysmodule
    -lSceNet
    -lSceNetBwe
    -lSceNetCtlAp
    -lSceNetCtlApIpcInt
    -lSceNetCtlForNpToolkit
    -lSceNetCtlV6
    -lSceNetCtl
    -lSceNpAuth
    -lSceNpCommon
    -lSceNpProfileDialog
    -lSceGameCustomDataDialog
    -lSceNpManager
    -lSceNpManagerForToolkit
    -lSceNpMatching2
    -lSceNpPartner001
    -lSceNpPartnerSubscription
    -lSceNpScore
    -lSceNpSignaling
    -lSceNpSnsFacebookDialog
    -lSceNpTrophy
    -lSceNpTus
    -lSceNpUbisoftPlus
    -lSceNpUtility
    -lSceNpWebApi
    -lSceNpWebApi2
    -lSceSystemService
    -lSceUserService
    -lSceSigninDialog
    -lSceHttp
    -lSceHttp2
)

set(SHADNET_PROTO_OUT "${CMAKE_CURRENT_BINARY_DIR}/shadnet_proto_gen")
file(MAKE_DIRECTORY "${SHADNET_PROTO_OUT}")

set(COMMON_SOURCES src/common/libjbc/jailbreak.c
                   src/common/libjbc/kernelrw.c
                   src/common/libjbc/utils.c
                   src/common/logging/logger.cpp
                   src/common/error.cpp
                   src/common/plugin_common.cpp
                   src/common/string_util.cpp
                   src/common/thread.cpp
                   ${CMAKE_CURRENT_BINARY_DIR}/src/common/scm_rev.cpp
)

set(CORE_SOURCES src/core/file_format/npbind.cpp
                 src/core/file_format/psf.cpp
                 src/core/libraries/app_content/app_content.cpp
                 src/core/libraries/game_custom_data_dialog/game_custom_data_dialog_ui.cpp
                 src/core/libraries/game_custom_data_dialog/game_custom_data_dialog.cpp
                 src/core/libraries/invitation_dialog/invitation_dialog_ui.cpp
                 src/core/libraries/invitation_dialog/invitation_dialog.cpp
                 src/core/libraries/kernel/kernel_socket.cpp
                 src/core/libraries/kernel/kernel.cpp
                 src/core/libraries/msg_dialog/msg_dialog.cpp
                 src/core/libraries/network/http/http.cpp
                 src/core/libraries/network/http2/http2.cpp
                 src/core/libraries/network/net/net.cpp
                 src/core/libraries/network/net_ctl/net_ctl_callbacks.cpp
                 src/core/libraries/network/net_ctl/net_ctl.cpp
                 src/core/libraries/np/np_auth/np_auth.cpp
                 src/core/libraries/np/np_handler/np_handler_auth.cpp
                 src/core/libraries/np/np_handler/np_handler_friends.cpp
                 src/core/libraries/np/np_handler/np_handler_game_custom_data.cpp
                 src/core/libraries/np/np_handler/np_handler_invitation.cpp
                 src/core/libraries/np/np_handler/np_handler_lookup.cpp
                 src/core/libraries/np/np_handler/np_handler_score.cpp
                 src/core/libraries/np/np_handler/np_handler_trophy.cpp
                 src/core/libraries/np/np_handler/np_handler_tus.cpp
                 src/core/libraries/np/np_handler/np_handler_web_api.cpp
                 src/core/libraries/np/np_handler/np_handler.cpp
                 src/core/libraries/np/np_manager/np_manager_callbacks.cpp
                 src/core/libraries/np/np_manager/np_manager_in_game_message.cpp
                 src/core/libraries/np/np_manager/np_manager_requests.cpp
                 src/core/libraries/np/np_manager/np_manager.cpp
                 src/core/libraries/np/np_matching2/np_matching2_internal.cpp
                 src/core/libraries/np/np_matching2/np_matching2_mm.cpp
                 src/core/libraries/np/np_matching2/np_matching2_signaling.cpp
                 src/core/libraries/np/np_matching2/np_matching2.cpp
                 src/core/libraries/np/np_partner/np_partner.cpp
                 src/core/libraries/np/np_profile_dialog/np_profile_dialog_ui.cpp
                 src/core/libraries/np/np_profile_dialog/np_profile_dialog.cpp
                 src/core/libraries/np/np_score/np_score.cpp
                 src/core/libraries/np/np_signaling/np_signaling_handler.cpp
                 src/core/libraries/np/np_signaling/np_signaling_helpers.cpp
                 src/core/libraries/np/np_signaling/np_signaling_state.cpp
                 src/core/libraries/np/np_signaling/np_signaling_transport.cpp
                 src/core/libraries/np/np_signaling/np_signaling.cpp
                 src/core/libraries/np/np_sns/facebook_dialog/np_sns_facebook_dialog.cpp
                 src/core/libraries/np/np_trophy/np_trophy.cpp
                 src/core/libraries/np/np_tus/np_tus.cpp
                 src/core/libraries/np/np_utility/np_utility_lookup.cpp
                 src/core/libraries/np/np_utility/np_utility_word_filter.cpp
                 src/core/libraries/np/np_utility/np_utility.cpp
                 src/core/libraries/np/np_web_api/np_web_api.cpp
                 src/core/libraries/np/np_web_api/np_web_api_internal.cpp
                 src/core/libraries/np/np_web_api2/np_web_api2.cpp
                 src/core/libraries/np/np_web_api2/np_web_api2_context.cpp
                 src/core/libraries/np/np_web_api2/np_web_api2_internal.cpp
                 src/core/libraries/np/np_web_api2/np_web_api2_push_event.cpp
                 src/core/libraries/pad/pad.cpp
                 src/core/libraries/signin_dialog/signin_dialog.cpp
                 src/core/libraries/system_service/system_service.cpp
                 src/core/libraries/user_service/user_service.cpp
)

set(NETWORKING_SOURCES src/core/net_util/net_p2p.cpp
                       src/core/net_util/net_upnp.cpp
                       src/core/net_util/net_util.cpp
)

set(SHADNET_SOURCES src/shadnet/dialogs/friends_page.cpp
                    src/shadnet/dialogs/invitation_prompt.cpp
                    src/shadnet/dialogs/message_dialog.cpp
                    src/shadnet/dialogs/plugin_menu.cpp
                    src/shadnet/dialogs/settings_page.cpp
                    src/shadnet/client.cpp
                    src/shadnet/config.cpp
                    src/shadnet/server_probe.cpp
                    ${SHADNET_PROTO_OUT}/shadnet.pb.cc
)

set(MAIN_SOURCES src/client_main.cpp
                 src/main.c
)

set(ALL_SOURCES ${COMMON_SOURCES}
                ${CORE_SOURCES}
                ${NETWORKING_SOURCES}
                ${SHADNET_SOURCES}
                ${MAIN_SOURCES}
)

if(NOT ALL_SOURCES)
    message(FATAL_ERROR "No source files found under ${PROJ_DIR}")
endif()

add_library(plugin_objects OBJECT ${ALL_SOURCES})

target_include_directories(plugin_objects PRIVATE
    "${GOLDHEN_SDK}/include"
    "${PROJ_DIR}"
    "${SHADNET_PROTO_OUT}"
)

target_compile_options(plugin_objects PRIVATE
    ${PLUGIN_DEBUG_FLAG} ${PLUGIN_LOG_TYPE} -Wall -mstackrealign -Wno-deprecated-literal-operator -Wunused-private-field
)

set(PROTOBUF_HOST_SOURCE_DIR "${EXTERNALS_DIR}/protobuf")
set(PROTOBUF_HOST_BUILD_DIR  "${CMAKE_CURRENT_BINARY_DIR}/protobuf-host")
set(PROTOC_EXECUTABLE "${PROTOBUF_HOST_BUILD_DIR}/protoc${PLUGIN_HOST_EXE_SUFFIX}")

set(PROTOC_HOST_C_COMPILER   "" CACHE FILEPATH "Optional C compiler for the host-native protoc build")
set(PROTOC_HOST_CXX_COMPILER "" CACHE FILEPATH "Optional C++ compiler for the host-native protoc build")
set(PROTOC_HOST_EXTRA_ARGS "")
if(PROTOC_HOST_C_COMPILER)
    list(APPEND PROTOC_HOST_EXTRA_ARGS "-DCMAKE_C_COMPILER=${PROTOC_HOST_C_COMPILER}")
endif()
if(PROTOC_HOST_CXX_COMPILER)
    list(APPEND PROTOC_HOST_EXTRA_ARGS "-DCMAKE_CXX_COMPILER=${PROTOC_HOST_CXX_COMPILER}")
endif()
if(CMAKE_MAKE_PROGRAM)
    list(APPEND PROTOC_HOST_EXTRA_ARGS "-DCMAKE_MAKE_PROGRAM=${CMAKE_MAKE_PROGRAM}")
endif()

if(IS_DIRECTORY "${PROTOBUF_HOST_SOURCE_DIR}")
    ExternalProject_Add(protobuf_host
        SOURCE_DIR       "${PROTOBUF_HOST_SOURCE_DIR}"
        BINARY_DIR       "${PROTOBUF_HOST_BUILD_DIR}"
        CMAKE_ARGS
            -DCMAKE_BUILD_TYPE=Release
            -Dprotobuf_BUILD_TESTS=OFF
            -Dprotobuf_BUILD_SHARED_LIBS=OFF
            -Dprotobuf_ABSL_PROVIDER=module
            -Dprotobuf_WITH_ZLIB=OFF
            -DCMAKE_C_COMPILER_LAUNCHER=${CMAKE_C_COMPILER_LAUNCHER}
            -DCMAKE_CXX_COMPILER_LAUNCHER=${CMAKE_CXX_COMPILER_LAUNCHER}
            ${PROTOC_HOST_EXTRA_ARGS}
        BUILD_BYPRODUCTS "${PROTOC_EXECUTABLE}"
        INSTALL_COMMAND ""
    )

    add_executable(protobuf::protoc IMPORTED GLOBAL)
    set_target_properties(protobuf::protoc PROPERTIES IMPORTED_LOCATION "${PROTOC_EXECUTABLE}")
    add_dependencies(protobuf::protoc protobuf_host)

    add_custom_command(
        OUTPUT
            "${SHADNET_PROTO_OUT}/shadnet.pb.cc"
            "${SHADNET_PROTO_OUT}/shadnet.pb.h"
        COMMAND protobuf::protoc
            "--proto_path=${CMAKE_CURRENT_SOURCE_DIR}/src/shadnet"
            "--cpp_out=${SHADNET_PROTO_OUT}"
            "${CMAKE_CURRENT_SOURCE_DIR}/src/shadnet/shadnet.proto"
        DEPENDS
            "${CMAKE_CURRENT_SOURCE_DIR}/src/shadnet/shadnet.proto"
            protobuf::protoc
            "${PROTOC_EXECUTABLE}"
        COMMENT "Generating shadnet protobuf sources"
        VERBATIM
    )
endif()

set(EXTERNAL_LINK_FILES "")
set(EXTERNAL_BUILD_DEPS "")

function(shadnet_collect_targets_recursive DIR OUT_VAR)
    set(RESULT "")
    get_property(DIR_TARGETS DIRECTORY "${DIR}" PROPERTY BUILDSYSTEM_TARGETS)
    list(APPEND RESULT ${DIR_TARGETS})
 
    get_property(SUBDIRS DIRECTORY "${DIR}" PROPERTY SUBDIRECTORIES)
    foreach(SUBDIR ${SUBDIRS})
        shadnet_collect_targets_recursive("${SUBDIR}" SUB_RESULT)
        list(APPEND RESULT ${SUB_RESULT})
    endforeach()
 
    set(${OUT_VAR} ${RESULT} PARENT_SCOPE)
endfunction()

function(shadnet_add_cmake_external EXT_NAME)
    set(EXT_ROOT "${EXTERNALS_DIR}/${EXT_NAME}")
    if(NOT EXISTS "${EXT_ROOT}/CMakeLists.txt")
        return()
    endif()

    add_subdirectory("${EXT_ROOT}" "${CMAKE_CURRENT_BINARY_DIR}/externals/${EXT_NAME}" EXCLUDE_FROM_ALL)


    shadnet_collect_targets_recursive("${EXT_ROOT}" EXT_TARGETS)
    set(REAL_LIB_TARGETS "")
    set(LOCAL_LINK_FILES "")
    foreach(TGT ${EXT_TARGETS})
        if(NOT TARGET ${TGT})
            continue()
        endif()
        get_target_property(TGT_TYPE ${TGT} TYPE)
        if(TGT_TYPE STREQUAL "STATIC_LIBRARY" OR TGT_TYPE STREQUAL "SHARED_LIBRARY")
            list(APPEND LOCAL_LINK_FILES "$<TARGET_FILE:${TGT}>")
            list(APPEND REAL_LIB_TARGETS ${TGT})
        elseif(TGT_TYPE STREQUAL "OBJECT_LIBRARY")
            list(APPEND LOCAL_LINK_FILES "$<TARGET_OBJECTS:${TGT}>")
            list(APPEND REAL_LIB_TARGETS ${TGT})
        elseif(TGT_TYPE STREQUAL "INTERFACE_LIBRARY")
            list(APPEND REAL_LIB_TARGETS ${TGT})
        endif()
    endforeach()

    if(REAL_LIB_TARGETS)
        target_link_libraries(plugin_objects PRIVATE ${REAL_LIB_TARGETS})
    endif()

    set(EXTERNAL_LINK_FILES ${EXTERNAL_LINK_FILES} ${LOCAL_LINK_FILES} PARENT_SCOPE)
    set(EXTERNAL_BUILD_DEPS ${EXTERNAL_BUILD_DEPS} ${REAL_LIB_TARGETS} PARENT_SCOPE)
    message(STATUS "Added ${EXT_NAME}")
endfunction()

set(SHADNET_HANDLED_EXTERNALS "")

if(IS_DIRECTORY "${EXTERNALS_DIR}/abseil-cpp")
    shadnet_add_cmake_external(abseil-cpp)
    list(APPEND SHADNET_HANDLED_EXTERNALS abseil-cpp)
endif()

if(IS_DIRECTORY "${EXTERNALS_DIR}/protobuf")
    set(protobuf_BUILD_PROTOC_BINARIES OFF CACHE BOOL "" FORCE)
    set(protobuf_PROTOC_EXE "${PROTOC_EXECUTABLE}" CACHE FILEPATH "" FORCE)
    set(utf8_range_ENABLE_INSTALL OFF CACHE BOOL "" FORCE)
    set(protobuf_INSTALL OFF CACHE BOOL "" FORCE)
    set(protobuf_BUILD_TESTS OFF CACHE BOOL "" FORCE)
    set(protobuf_BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)

    shadnet_add_cmake_external(protobuf)
    list(APPEND SHADNET_HANDLED_EXTERNALS protobuf)
endif()

if(IS_DIRECTORY "${EXTERNALS_DIR}/miniupnp")
    set(UPNPC_BUILD_STATIC ON CACHE BOOL "" FORCE)
    set(UPNPC_BUILD_SHARED OFF CACHE BOOL "" FORCE)
    set(UPNPC_BUILD_TESTS OFF CACHE BOOL "" FORCE)
    set(UPNPC_BUILD_SAMPLE OFF CACHE BOOL "" FORCE)
    set(UPNPC_NO_INSTALL ON CACHE BOOL "" FORCE)

    shadnet_add_cmake_external(miniupnp/miniupnpc)
    list(APPEND SHADNET_HANDLED_EXTERNALS miniupnp)
endif()

if(IS_DIRECTORY "${EXTERNALS_DIR}/goldhen_plugins_sdk")
    shadnet_add_cmake_external(goldhen_plugins_sdk)
    list(APPEND SHADNET_HANDLED_EXTERNALS goldhen_plugins_sdk)
endif()

if(IS_DIRECTORY "${EXTERNALS_DIR}")
    file(GLOB EXTERNAL_CANDIDATES RELATIVE "${EXTERNALS_DIR}" "${EXTERNALS_DIR}/*")
    foreach(CANDIDATE ${EXTERNAL_CANDIDATES})
        if(NOT IS_DIRECTORY "${EXTERNALS_DIR}/${CANDIDATE}")
            continue()
        endif()
        list(FIND SHADNET_HANDLED_EXTERNALS "${CANDIDATE}" ALREADY_HANDLED)
        if(NOT ALREADY_HANDLED EQUAL -1)
            continue()
        endif()

        if(EXISTS "${EXTERNALS_DIR}/${CANDIDATE}/CMakeLists.txt")
            shadnet_add_cmake_external(${CANDIDATE})
        else()
            set(EXT_ROOT "${EXTERNALS_DIR}/${CANDIDATE}")
            if(IS_DIRECTORY "${EXT_ROOT}/include")
                target_include_directories(plugin_objects PRIVATE "${EXT_ROOT}/include")
            elseif(IS_DIRECTORY "${EXT_ROOT}/src")
                target_include_directories(plugin_objects PRIVATE "${EXT_ROOT}/src")
            else()
                target_include_directories(plugin_objects PRIVATE "${EXT_ROOT}")
            endif()

            file(GLOB EXT_ROOT_C   "${EXT_ROOT}/*.c")
            file(GLOB EXT_ROOT_CC  "${EXT_ROOT}/*.cc")
            file(GLOB EXT_ROOT_CPP "${EXT_ROOT}/*.cpp")
            file(GLOB EXT_SRC_C    "${EXT_ROOT}/src/*.c")
            file(GLOB EXT_SRC_CC   "${EXT_ROOT}/src/*.cc")
            file(GLOB EXT_SRC_CPP  "${EXT_ROOT}/src/*.cpp")
            set(EXT_ALL_SOURCES ${EXT_ROOT_C} ${EXT_ROOT_CC} ${EXT_ROOT_CPP} ${EXT_SRC_C} ${EXT_SRC_CC} ${EXT_SRC_CPP})

            if(EXT_ALL_SOURCES)
                set(EXT_TARGET "ext_${CANDIDATE}")
                add_library(${EXT_TARGET} OBJECT ${EXT_ALL_SOURCES})
                list(APPEND EXTERNAL_LINK_FILES "$<TARGET_OBJECTS:${EXT_TARGET}>")
                list(APPEND EXTERNAL_BUILD_DEPS ${EXT_TARGET})
                message(STATUS "Added ${CANDIDATE}")
            endif()
        endif()
    endforeach()
endif()

find_package(Git QUIET)
add_custom_target(build_info ALL
    COMMAND ${CMAKE_COMMAND}
        -DPROJ_DIR=${PROJ_DIR}
        -DGIT_EXECUTABLE=${GIT_EXECUTABLE}
        -P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/GenerateGitVersion.cmake
    COMMENT "Generating git_ver.h"
    VERBATIM
)
add_dependencies(plugin_objects build_info)
if(EXTERNAL_BUILD_DEPS)
    add_dependencies(plugin_objects ${EXTERNAL_BUILD_DEPS})
endif()

set(ALL_LINK_OBJECTS "$<TARGET_OBJECTS:plugin_objects>" ${EXTERNAL_LINK_FILES})

set(PLUGIN_LINK_RSP "${CMAKE_CURRENT_BINARY_DIR}/plugin_link.rsp")
set(PLUGIN_RSP_CONTENT "--start-group\n")
foreach(ITEM ${ALL_LINK_OBJECTS})
    string(APPEND PLUGIN_RSP_CONTENT "\"$<JOIN:${ITEM},\"\n\">\"\n")
endforeach()
foreach(LIB ${PLUGIN_LIBS})
    string(APPEND PLUGIN_RSP_CONTENT "${LIB}\n")
endforeach()
string(APPEND PLUGIN_RSP_CONTENT "--end-group\n")
file(GENERATE OUTPUT "${PLUGIN_LINK_RSP}" CONTENT "${PLUGIN_RSP_CONTENT}")

if(CMAKE_HOST_WIN32)
    set(PLUGIN_CHMOD_COMMAND "")
else()
    set(PLUGIN_CHMOD_COMMAND COMMAND chmod +x "${TARGET_PRX}" "${TARGET_PRX_PS5}")
endif()

set(PLUGIN_LINK_ARGS
    -m elf_x86_64 -shared -Bsymbolic-non-weak
    "--version-script=${CMAKE_CURRENT_SOURCE_DIR}/cmake/plugin_exports.map"
    -e _init --eh-frame-hdr
    "-L${OO_PS4_TOOLCHAIN}/lib"
    "-L${CMAKE_CURRENT_BINARY_DIR}"
    "@${PLUGIN_LINK_RSP}"
)

add_custom_command(
    OUTPUT "${TARGET_PRX}" "${TARGET_PRX_PS5}"
    COMMAND "${PLUGIN_LD}" ${PLUGIN_LINK_ARGS}
            --script "${PLUGIN_LINK_SCRIPT}"
            -o "${TARGET_ELF}.elf"
    COMMAND "${PLUGIN_CREATE_FSELF}"
            "-in=${TARGET_ELF}.elf"
            "-out=${TARGET_ELF}.oelf"
            "--lib=${TARGET_PRX}"
            --paid 0x3800000000000011
    COMMAND "${PLUGIN_LD}" ${PLUGIN_LINK_ARGS}
            --script "${PLUGIN_LINK_SCRIPT_PS5}"
            -o "${TARGET_ELF_PS5}.elf"
    COMMAND "${PLUGIN_CREATE_FSELF}"
            "-in=${TARGET_ELF_PS5}.elf"
            "-out=${TARGET_ELF_PS5}.fself.oelf"
            "--lib=${TARGET_ELF_PS5}.fself.prx"
            --paid 0x3800000000000011
    COMMAND "${Python3_EXECUTABLE}" -I "${CMAKE_CURRENT_SOURCE_DIR}/cmake/make_ps5_prx.py"
            "${TARGET_ELF_PS5}.elf" "${TARGET_ELF_PS5}.fself.oelf" "${TARGET_ELF_PS5}.fself.prx"
            "${TARGET_ELF_PS5}.oelf" "${TARGET_PRX_PS5}" ${PLUGIN_PS5_ABI_VERSION}
            ${PLUGIN_PS5_PS4_SDK_VERSION} ${PLUGIN_PS5_SDK_VERSION}
    ${PLUGIN_CHMOD_COMMAND}
    DEPENDS plugin_objects ${EXTERNAL_BUILD_DEPS} ${ALL_LINK_OBJECTS} "${PLUGIN_LINK_RSP}"
            "${PLUGIN_LINK_SCRIPT_PS5}"
            "${CMAKE_CURRENT_SOURCE_DIR}/cmake/make_ps5_prx.py"
    COMMENT "Linking ${PLUGIN_NAME}.prx and shadNet-PS5.sprx"
    VERBATIM
)
add_custom_target(plugin_prx ALL DEPENDS "${TARGET_PRX}" "${TARGET_PRX_PS5}")