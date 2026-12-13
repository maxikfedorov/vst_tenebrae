// TENEBRAE - factory Pole A presets (header only).
#pragma once

#include "parameter_registry.h"

#include <cstring>

namespace tenebrae
{

inline void applyPoleAPreset(ParameterSnapshot& snapshot, const char* name) noexcept
{
    // Shared base for every factory preset.
    snapshot[Param::CORE_CLANK_ON] = 1.0f;
    snapshot[Param::CORE_BOIL_ON] = 0.0f;
    snapshot[Param::SYS_MIX] = 100.0f;
    snapshot[Param::SYS_OUTPUT] = 0.0f;
    snapshot[Param::ADV_INPUT_TRIM] = 0.0f;
    snapshot[Param::ADV_GATE_ENABLE] = 1.0f;
    snapshot[Param::ADV_GATE_THRESH] = -54.0f;
    snapshot[Param::ADV_GATE_RELEASE] = 60.0f;
    snapshot[Param::ADV_TIGHT_FREQ_LINK] = 1.0f;
    snapshot[Param::ADV_CLANK_FREQ] = 1700.0f;
    snapshot[Param::ADV_STACK_ORDER] = 0.0f;
    snapshot[Param::ADV_OVERSAMPLING] = 1.0f; // 4x
    snapshot[Param::ADV_STEREO_MODE] = 0.0f;

    if (name == nullptr || std::strcmp(name, "A1") == 0)
    {
        snapshot[Param::CORE_TIGHT] = 65.0f;
        snapshot[Param::CORE_CLANK] = 55.0f;
        snapshot[Param::CORE_PUSH] = 6.0f;
        snapshot[Param::ADV_DEHUM_MIX] = 100.0f;
        snapshot[Param::ADV_DEHUM_VOICE] = 2.0f; // Bass VI
        snapshot[Param::ADV_MUD_CUT] = 45.0f;
        snapshot[Param::ADV_PICK_ATTACK] = 45.0f;
        snapshot[Param::ADV_FIZZ_LPF] = 5800.0f;
        snapshot[Param::ADV_CLANK_ASYM] = 35.0f;
        snapshot[Param::ADV_CLANK_KNEE] = 45.0f;
        snapshot[Param::ADV_CLANK_SAG] = 50.0f;
        snapshot[Param::ADV_AMP_PROFILE] = 0.0f; // Modern
    }
    else if (std::strcmp(name, "A2") == 0)
    {
        // 2B calibrated update: surgical 447 Hz tightness, single-coil de-hum
        // at half depth (the full 4.8 kHz Single resonance pushed the Diezel
        // post-cab Presence/Clank ratio above 0.20), PUSH +14 kept.
        snapshot[Param::CORE_TIGHT] = 85.0f;
        snapshot[Param::CORE_CLANK] = 30.0f;
        snapshot[Param::CORE_PUSH] = 14.0f;
        snapshot[Param::ADV_DEHUM_MIX] = 50.0f;
        snapshot[Param::ADV_DEHUM_VOICE] = 1.0f; // Single
        snapshot[Param::ADV_MUD_CUT] = 65.0f;
        snapshot[Param::ADV_PICK_ATTACK] = 45.0f;
        snapshot[Param::ADV_FIZZ_LPF] = 5700.0f;
        snapshot[Param::ADV_CLANK_ASYM] = 30.0f;
        snapshot[Param::ADV_CLANK_KNEE] = 50.0f;
        snapshot[Param::ADV_CLANK_SAG] = 45.0f;
        snapshot[Param::ADV_AMP_PROFILE] = 0.0f;
    }
    else if (std::strcmp(name, "A3") == 0)
    {
        snapshot[Param::CORE_TIGHT] = 75.0f;
        snapshot[Param::CORE_CLANK] = 80.0f;
        snapshot[Param::CORE_PUSH] = 18.0f;
        snapshot[Param::ADV_DEHUM_MIX] = 100.0f;
        snapshot[Param::ADV_DEHUM_VOICE] = 0.0f; // P90
        snapshot[Param::ADV_MUD_CUT] = 50.0f;
        snapshot[Param::ADV_PICK_ATTACK] = 45.0f;
        snapshot[Param::ADV_FIZZ_LPF] = 6000.0f;
        snapshot[Param::ADV_CLANK_ASYM] = 60.0f;
        snapshot[Param::ADV_CLANK_KNEE] = 70.0f;
        snapshot[Param::ADV_CLANK_SAG] = 70.0f;
        snapshot[Param::ADV_AMP_PROFILE] = 0.0f;
    }
}

} // namespace tenebrae
