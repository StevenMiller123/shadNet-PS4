<!--
SPDX-FileCopyrightText: 2026 shadPS4 Emulator Project
SPDX-License-Identifier: GPL-2.0-or-later
-->

# shadNet PS4

This is a PS4 plugin designed to bring shadNet to jailbroken PS4s and PS5s (for PS4 games only, PS5 game support is not yet available). This is still extremely early in development, expect bugs.

## Compiling this project

This project relies on the [OpenOrbis PS4 Toolchain](https://github.com/StevenMiller123/OpenOrbis-PS4-Toolchain).

### Setting up the OpenOrbis PS4 Toolchain
Download the toolchain from https://github.com/StevenMiller123/OpenOrbis-PS4-Toolchain/releases/latest/download/openorbis_toolchain.tar.gz, \
then extract the toolchain and set the OO_PS4_TOOLCHAIN environment variable to the "PS4Toolchain" folder in the extracted contents.

### Windows instructions

#### Building the plugin

```pwsh
git clone https://github.com/StevenMiller123/shadNet-PS4.git --recursive
cd ./shadNet-PS4
cmake -S . -B build -G Ninja
cmake --build build --parallel $env:NUMBER_OF_PROCESSORS
```

### Linux instructions

#### Building the plugin

```bash
git clone https://github.com/StevenMiller123/shadNet-PS4.git --recursive
cd ./shadNet-PS4
cmake -S . -B build
cmake --build build --parallel $(nproc)
```

## Installing the plugin

We support [PS4HEN](https://github.com/Scene-Collective/ps4-hen), [GoldHEN](https://github.com/GoldHEN/GoldHEN) and [nexHEN](https://github.com/ItsJokerZz/nexHEN) on PS4, and [nexHEN](https://github.com/ItsJokerZz/nexHEN) on PS5. \
On PS4, nexHEN is recommended for improved stability. On PS5, at the time of writing, the only HEN with a compatible plugin loader is nexHEN.

After building, a .prx plugin will be in ./bin/plugins/prx_final. \
Follow the correct instructions for the HEN you're using:

### nexHEN

Copy the plugin to your console's /data/nexHEN/plugins directory. \
In the nexHEN toolbox, navigate to Plugins -> Autoload, select the game you want to use this for (or DEFAULT for turning it on for every game), and turn on the entry for shadNet-PS4 there. 

### GoldHEN

Copy the plugin to your console's /data/GoldHEN/plugins directory. \
You'll also need to go to /data/GoldHEN and add an entry in plugins.ini for the shadNet-PS4 plugin.

```
[CUSAXXXXX]
/data/GoldHEN/plugins/shadNet-PS4.prx
```
Add that entry to the ini, where [CUSAXXXXX] is the game's serial number. \
Alternatively, replace [CUSAXXXXX] with [default] if you want the plugin to load for all installed apps (not recommended).

### PS4HEN

Copy the plugin to your console's /data/hen/plugins directory. \
You'll also need to go to /data/hen and add an entry in plugins.ini for the shadNet-PS4 plugin.

For other HENs, please refer to their official documentation on plugin loading, which are usually very similar to the above examples.
