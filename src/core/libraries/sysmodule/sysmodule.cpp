// SPDX-FileCopyrightText: Copyright 2026 shadPS4 Emulator Project
// SPDX-License-Identifier: GPL-2.0-or-later

#include <atomic>

#include "common/shadnet_hook.h"
#include "core/libraries/sysmodule/sysmodule.h"
#include "core/libraries/sysmodule/sysmodule_error.h"

SHADNET_HOOK_DECLARE(Libraries::Sysmodule, sceSysmoduleLoadModule);
SHADNET_HOOK_DECLARE(Libraries::Sysmodule, sceSysmoduleLoadModuleInternal);
SHADNET_HOOK_DECLARE(Libraries::Sysmodule, sceSysmoduleIsLoaded);
SHADNET_HOOK_DECLARE(Libraries::Sysmodule, sceSysmoduleIsLoadedInternal);
SHADNET_HOOK_DECLARE(Libraries::Sysmodule, sceSysmoduleUnloadModule);
SHADNET_HOOK_DECLARE(Libraries::Sysmodule, sceSysmoduleUnloadModuleInternal);

static void RegisterSysmoduleHooks() {
    SHADNET_HOOK(Libraries::Sysmodule, sceSysmoduleLoadModule);
    SHADNET_HOOK(Libraries::Sysmodule, sceSysmoduleLoadModuleInternal);
    SHADNET_HOOK(Libraries::Sysmodule, sceSysmoduleIsLoaded);
    SHADNET_HOOK(Libraries::Sysmodule, sceSysmoduleIsLoadedInternal);
    SHADNET_HOOK(Libraries::Sysmodule, sceSysmoduleUnloadModule);
    SHADNET_HOOK(Libraries::Sysmodule, sceSysmoduleUnloadModuleInternal);
}

namespace Libraries::Sysmodule {

// Track which modules the plugin preloaded which should be hidden from the game
std::unordered_map<OrbisSysModule, std::atomic<s32>> g_preload_modules{};
std::unordered_map<OrbisSysModuleInternal, std::atomic<s32>> g_preload_internal_modules{};

s32 sceSysmoduleLoadModule(OrbisSysModule id) {
    if (g_preload_modules.contains(id)) {
        g_preload_modules[id]++;
    }
    return SHADNET_HOOK_CONTINUE(sceSysmoduleLoadModule, id);
}

s32 sceSysmoduleLoadModuleInternal(OrbisSysModuleInternal id) {
    if (g_preload_internal_modules.contains(id)) {
        g_preload_internal_modules[id]++;
    }
    return SHADNET_HOOK_CONTINUE(sceSysmoduleLoadModuleInternal, id);
}

s32 sceSysmoduleIsLoaded(OrbisSysModule id) {
    if (g_preload_modules.contains(id) && g_preload_modules[id] == 0) {
        // Preloaded modules should be shown as unloaded, unless the game's loaded it itself.
        return ORBIS_SYSMODULE_ERROR_UNLOADED;
    }
    return SHADNET_HOOK_CONTINUE(sceSysmoduleIsLoaded, id);
}

s32 sceSysmoduleIsLoadedInternal(OrbisSysModuleInternal id) {
    if (g_preload_internal_modules.contains(id) && g_preload_internal_modules[id] == 0) {
        return ORBIS_SYSMODULE_ERROR_UNLOADED;
    }
    return SHADNET_HOOK_CONTINUE(sceSysmoduleIsLoadedInternal, id);
}

s32 sceSysmoduleUnloadModule(OrbisSysModule id) {
    if (g_preload_modules.contains(id)) {
        // Don't allow unloads on preloaded libraries
        if (g_preload_modules[id] == 0) {
            return ORBIS_SYSMODULE_ERROR_UNLOADED;
        }
        if (g_preload_modules[id] > 0) {
            g_preload_modules[id]--;
        }
    }
    return SHADNET_HOOK_CONTINUE(sceSysmoduleUnloadModule, id);
}

s32 sceSysmoduleUnloadModuleInternal(OrbisSysModuleInternal id) {
    if (g_preload_internal_modules.contains(id)) {
        if (g_preload_internal_modules[id] == 0) {
            return ORBIS_SYSMODULE_ERROR_UNLOADED;
        }
        if (g_preload_internal_modules[id] > 0) {
            g_preload_internal_modules[id]--;
        }
    }
    return SHADNET_HOOK_CONTINUE(sceSysmoduleUnloadModuleInternal, id);
}

void LoadShadNetModule(OrbisSysModule id) {
    if (::sceSysmoduleIsLoaded(id) >= 0) {
        return;
    }
    s32 ret = ::sceSysmoduleLoadModule(id);
    if (ret >= 0) {
        g_preload_modules.emplace(id, 0);
    } else {
        LOG_ERROR(Lib_Sysmodule, "Preload failed for module {:#x}", static_cast<u16>(id));
    }
}

void LoadShadNetModuleInternal(OrbisSysModuleInternal id) {
    if (::sceSysmoduleIsLoadedInternal(id) >= 0) {
        // Firmware preload already loaded this
        return;
    }
    s32 ret = ::sceSysmoduleLoadModuleInternal(id);
    if (ret >= 0) {
        g_preload_internal_modules.emplace(id, 0);
    } else {
        LOG_ERROR(Lib_Sysmodule, "Preload failed for module {:#x}", static_cast<u32>(id));
    }
}

void PreloadModuleForShadNet() {
    // Load shadNet's required libraries
    LoadShadNetModuleInternal(ORBIS_SYSMODULE_INTERNAL_SYSTEM_SERVICE);
    LoadShadNetModuleInternal(ORBIS_SYSMODULE_INTERNAL_NET);
    LoadShadNetModuleInternal(ORBIS_SYSMODULE_INTERNAL_NETCTL);
    LoadShadNetModuleInternal(ORBIS_SYSMODULE_INTERNAL_SYS_UTIL);
    LoadShadNetModuleInternal(ORBIS_SYSMODULE_INTERNAL_USER_SERVICE);
    LoadShadNetModuleInternal(ORBIS_SYSMODULE_INTERNAL_NP_MANAGER);
    LoadShadNetModuleInternal(ORBIS_SYSMODULE_INTERNAL_NP_WEB_API);
    LoadShadNetModuleInternal(ORBIS_SYSMODULE_INTERNAL_NP_WEB_API2);
    LoadShadNetModuleInternal(ORBIS_SYSMODULE_INTERNAL_HTTP);
    LoadShadNetModuleInternal(ORBIS_SYSMODULE_INTERNAL_HTTP2);
    LoadShadNetModuleInternal(ORBIS_SYSMODULE_INTERNAL_COMMON_DIALOG);
    LoadShadNetModuleInternal(ORBIS_SYSMODULE_INTERNAL_PAD);
    LoadShadNetModule(ORBIS_SYSMODULE_NP_SCORE_RANKING);
    LoadShadNetModule(ORBIS_SYSMODULE_NP_AUTH);
    LoadShadNetModule(ORBIS_SYSMODULE_NP_SIGNALING);
    LoadShadNetModule(ORBIS_SYSMODULE_NP_MATCHING2);
    LoadShadNetModule(ORBIS_SYSMODULE_NP_UTILITY);
    LoadShadNetModule(ORBIS_SYSMODULE_NP_TUS);
    LoadShadNetModule(ORBIS_SYSMODULE_APP_CONTENT);
    LoadShadNetModule(ORBIS_SYSMODULE_MESSAGE_DIALOG);
    LoadShadNetModule(ORBIS_SYSMODULE_IME_DIALOG);
    LoadShadNetModule(ORBIS_SYSMODULE_INVITATION_DIALOG);
    LoadShadNetModule(ORBIS_SYSMODULE_NP_PROFILE_DIALOG);
    LoadShadNetModule(ORBIS_SYSMODULE_GAME_CUSTOM_DATA_DIALOG);
    LoadShadNetModule(ORBIS_SYSMODULE_NP_EA_ACCESS);
    LoadShadNetModule(ORBIS_SYSMODULE_NP_PARTNER_SUBSCRIPTION);
    LoadShadNetModule(ORBIS_SYSMODULE_NP_TROPHY);
    LoadShadNetModule(ORBIS_SYSMODULE_NP_SNS_FACEBOOK);
    LoadShadNetModule(ORBIS_SYSMODULE_SIGNIN_DIALOG);

    // Hook future sysmodule calls to hide our loaded libs.
    RegisterSysmoduleHooks();
}

} // namespace Libraries::Sysmodule