// SPDX-FileCopyrightText: Copyright 2026 shadPS4 Emulator Project
// SPDX-License-Identifier: GPL-2.0-or-later

#pragma once

#include <orbis/Sysmodule.h>

#include "common/types.h"

namespace Libraries::Sysmodule {

s32 sceSysmoduleLoadModule(OrbisSysModule id);
s32 sceSysmoduleLoadModuleInternal(OrbisSysModuleInternal id);
s32 sceSysmoduleIsLoaded(OrbisSysModule id);
s32 sceSysmoduleIsLoadedInternal(OrbisSysModuleInternal id);
s32 sceSysmoduleUnloadModule(OrbisSysModule id);
s32 sceSysmoduleUnloadModuleInternal(OrbisSysModuleInternal id);

void PreloadModuleForShadNet();

} // namespace Libraries::Sysmodule