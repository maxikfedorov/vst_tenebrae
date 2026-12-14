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
    else if (std::strcmp(name, "B1") == 0 || std::strcmp(name, "B1_pure_boil") == 0)
    {
        // Pure boiling synth body: no CLANK, full-band BOIL input.
        snapshot[Param::CORE_CLANK_ON] = 0.0f;
        snapshot[Param::CORE_BOIL_ON] = 1.0f;
        snapshot[Param::CORE_TIGHT] = 55.0f;
        snapshot[Param::CORE_BOIL] = 85.0f;
        snapshot[Param::CORE_WEIGHT] = 80.0f;
        snapshot[Param::CORE_CORE] = 25.0f;
        snapshot[Param::CORE_REGISTER] = 1.0f;
        snapshot[Param::CORE_FUZZ_MODE] = 0.0f;
        snapshot[Param::CORE_PUSH] = 4.0f;
        snapshot[Param::ADV_STARVE_VOLT] = 55.0f;
        snapshot[Param::ADV_SPUTTER_GATE] = 60.0f;
        snapshot[Param::ADV_FUZZ_TONE] = 4200.0f;
        snapshot[Param::ADV_BOIL_GAIN] = 5.0f;
        snapshot[Param::ADV_DEHUM_MIX] = 100.0f;
        snapshot[Param::ADV_DEHUM_VOICE] = 2.0f;
        snapshot[Param::ADV_MUD_CUT] = 45.0f;
        snapshot[Param::ADV_PICK_ATTACK] = 45.0f;
        snapshot[Param::ADV_AMP_PROFILE] = 0.0f;
    }
    else if (std::strcmp(name, "B1b") == 0 || std::strcmp(name, "B1b_boil_stack") == 0)
    {
        snapshot[Param::CORE_CLANK_ON] = 1.0f;
        snapshot[Param::CORE_BOIL_ON] = 1.0f;
        snapshot[Param::ADV_STACK_ORDER] = 2.0f; // Parallel
        snapshot[Param::ADV_OVERSAMPLING] = 0.0f; // 2x dual-pole CPU fast path
        snapshot[Param::CORE_TIGHT] = 65.0f;
        snapshot[Param::CORE_CLANK] = 55.0f;
        snapshot[Param::CORE_BOIL] = 85.0f;
        snapshot[Param::CORE_WEIGHT] = 75.0f;
        snapshot[Param::CORE_CORE] = 45.0f;
        snapshot[Param::CORE_REGISTER] = 1.0f;
        snapshot[Param::CORE_FUZZ_MODE] = 0.0f;
        snapshot[Param::CORE_PUSH] = 5.0f;
        snapshot[Param::ADV_STARVE_VOLT] = 55.0f;
        snapshot[Param::ADV_SPUTTER_GATE] = 55.0f;
        snapshot[Param::ADV_FUZZ_TONE] = 4300.0f;
        snapshot[Param::ADV_BOIL_GAIN] = 4.0f;
        snapshot[Param::ADV_DEHUM_MIX] = 100.0f;
        snapshot[Param::ADV_DEHUM_VOICE] = 2.0f;
        snapshot[Param::ADV_MUD_CUT] = 45.0f;
        snapshot[Param::ADV_PICK_ATTACK] = 45.0f;
        snapshot[Param::ADV_FIZZ_LPF] = 5800.0f;
        snapshot[Param::ADV_AMP_PROFILE] = 0.0f;
    }
    else if (std::strcmp(name, "B2") == 0 || std::strcmp(name, "B2_sub_wall") == 0)
    {
        snapshot[Param::CORE_CLANK_ON] = 0.0f;
        snapshot[Param::CORE_BOIL_ON] = 1.0f;
        snapshot[Param::CORE_TIGHT] = 50.0f;
        snapshot[Param::CORE_BOIL] = 85.0f;
        snapshot[Param::CORE_WEIGHT] = 85.0f;
        snapshot[Param::CORE_CORE] = 35.0f;
        snapshot[Param::CORE_REGISTER] = 1.0f;
        snapshot[Param::CORE_FUZZ_MODE] = 1.0f; // SUB
        snapshot[Param::CORE_PUSH] = 4.0f;
        snapshot[Param::ADV_STARVE_VOLT] = 60.0f;
        snapshot[Param::ADV_SPUTTER_GATE] = 45.0f;
        snapshot[Param::ADV_SUB_HPF] = 40.0f;
        snapshot[Param::ADV_SUB_OCT_UP] = 55.0f;
        snapshot[Param::ADV_FUZZ_TONE] = 3000.0f;
        snapshot[Param::ADV_BOIL_GAIN] = 8.0f;
        snapshot[Param::ADV_DEHUM_MIX] = 100.0f;
        snapshot[Param::ADV_DEHUM_VOICE] = 2.0f;
        snapshot[Param::ADV_MUD_CUT] = 45.0f;
        snapshot[Param::ADV_PICK_ATTACK] = 45.0f;
        snapshot[Param::ADV_AMP_PROFILE] = 0.0f;
    }
    else if (std::strcmp(name, "B3") == 0 || std::strcmp(name, "B3_fold_perc") == 0)
    {
        snapshot[Param::CORE_CLANK_ON] = 1.0f;
        snapshot[Param::CORE_BOIL_ON] = 1.0f;
        snapshot[Param::ADV_STACK_ORDER] = 0.0f;
        snapshot[Param::CORE_TIGHT] = 70.0f;
        snapshot[Param::CORE_CLANK] = 45.0f;
        snapshot[Param::CORE_BOIL] = 85.0f;
        snapshot[Param::CORE_WEIGHT] = 80.0f;
        snapshot[Param::CORE_CORE] = 40.0f;
        snapshot[Param::CORE_REGISTER] = 1.0f;
        snapshot[Param::CORE_FUZZ_MODE] = 2.0f; // FOLD
        snapshot[Param::CORE_PUSH] = 6.0f;
        snapshot[Param::ADV_STARVE_VOLT] = 65.0f;
        snapshot[Param::ADV_SPUTTER_GATE] = 40.0f;
        snapshot[Param::ADV_FOLD_SYM] = 15.0f;
        snapshot[Param::ADV_FUZZ_TONE] = 5500.0f;
        snapshot[Param::ADV_BOIL_GAIN] = 1.0f;
        snapshot[Param::ADV_DEHUM_MIX] = 100.0f;
        snapshot[Param::ADV_DEHUM_VOICE] = 2.0f;
        snapshot[Param::ADV_MUD_CUT] = 45.0f;
        snapshot[Param::ADV_PICK_ATTACK] = 45.0f;
        snapshot[Param::ADV_FIZZ_LPF] = 5600.0f;
        snapshot[Param::ADV_AMP_PROFILE] = 0.0f;
    }
    else if (std::strcmp(name, "B4") == 0 || std::strcmp(name, "B4_shogaze_chord") == 0)
    {
        snapshot[Param::CORE_CLANK_ON] = 1.0f;
        snapshot[Param::CORE_BOIL_ON] = 1.0f;
        snapshot[Param::ADV_STACK_ORDER] = 2.0f;
        snapshot[Param::ADV_OVERSAMPLING] = 0.0f;
        snapshot[Param::CORE_TIGHT] = 55.0f;
        snapshot[Param::CORE_CLANK] = 50.0f;
        snapshot[Param::CORE_BOIL] = 65.0f;
        snapshot[Param::CORE_WEIGHT] = 55.0f;
        snapshot[Param::CORE_CORE] = 55.0f;
        snapshot[Param::CORE_REGISTER] = 2.0f; // CHORD
        snapshot[Param::CORE_FUZZ_MODE] = 0.0f;
        snapshot[Param::CORE_PUSH] = 5.0f;
        snapshot[Param::ADV_STARVE_VOLT] = 75.0f;
        snapshot[Param::ADV_SPUTTER_GATE] = 25.0f;
        snapshot[Param::ADV_FUZZ_TONE] = 3800.0f;
        snapshot[Param::ADV_BOIL_GAIN] = 2.0f;
        snapshot[Param::ADV_DEHUM_MIX] = 100.0f;
        snapshot[Param::ADV_DEHUM_VOICE] = 2.0f;
        snapshot[Param::ADV_MUD_CUT] = 50.0f;
        snapshot[Param::ADV_PICK_ATTACK] = 45.0f;
        snapshot[Param::ADV_FIZZ_LPF] = 5800.0f;
        snapshot[Param::ADV_AMP_PROFILE] = 0.0f;
    }
}

} // namespace tenebrae
