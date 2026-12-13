// TENEBRAE - stable APVTS parameter registry (48 IDs).
//
// This header is pure C++20 and has no JUCE / APVTS / NAM dependency, so the
// DSP core and the offline CLI share exactly one source of truth with the
// plugin parameter layout. The order of TENEBRAE_PARAM_LIST defines both the
// `Param` enum and the registry table, which keeps them in sync by
// construction.
#pragma once

#include <array>
#include <cstddef>
#include <cstring>

namespace tenebrae
{

enum class ParamType
{
    Float = 0,
    Choice = 1,
    Bool = 2
};

struct ParamSpec
{
    const char* id;
    ParamType type;
    float minValue;
    float maxValue;
    float defaultValue;
    bool logarithmic;
    const char* choiceLabels; // pipe separated, nullptr for non-choice
};

// X(id, type, min, max, default, logarithmic, choice_labels)
#define TENEBRAE_PARAM_LIST(X)                                                                                       \
    X(CORE_TIGHT, Float, 0.0f, 100.0f, 50.0f, false, nullptr)                                                        \
    X(CORE_CLANK, Float, 0.0f, 100.0f, 50.0f, false, nullptr)                                                        \
    X(CORE_PUSH, Float, 0.0f, 20.0f, 0.0f, false, nullptr)                                                           \
    X(CORE_BOIL, Float, 0.0f, 100.0f, 50.0f, false, nullptr)                                                         \
    X(CORE_WEIGHT, Float, 0.0f, 100.0f, 50.0f, false, nullptr)                                                       \
    X(CORE_CORE, Float, 0.0f, 100.0f, 50.0f, false, nullptr)                                                         \
    X(CORE_REGISTER, Choice, 0.0f, 2.0f, 1.0f, false, "RAW|SMART|CHORD")                                             \
    X(CORE_FUZZ_MODE, Choice, 0.0f, 2.0f, 0.0f, false, "BOIL|SUB|FOLD")                                              \
    X(CORE_CLANK_ON, Bool, 0.0f, 1.0f, 1.0f, false, nullptr)                                                         \
    X(CORE_BOIL_ON, Bool, 0.0f, 1.0f, 0.0f, false, nullptr)                                                          \
    X(SYS_MIX, Float, 0.0f, 100.0f, 100.0f, false, nullptr)                                                          \
    X(SYS_OUTPUT, Float, -18.0f, 12.0f, 0.0f, false, nullptr)                                                        \
    X(SYS_MIDI_CHANNEL, Choice, 0.0f, 16.0f, 0.0f, false, "Omni|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16")            \
    X(ADV_INPUT_TRIM, Float, -12.0f, 12.0f, 0.0f, false, nullptr)                                                    \
    X(ADV_GATE_ENABLE, Bool, 0.0f, 1.0f, 1.0f, false, nullptr)                                                       \
    X(ADV_GATE_THRESH, Float, -72.0f, -18.0f, -54.0f, false, nullptr)                                                \
    X(ADV_GATE_RELEASE, Float, 5.0f, 250.0f, 60.0f, true, nullptr)                                                   \
    X(ADV_DEHUM_MIX, Float, 0.0f, 100.0f, 50.0f, false, nullptr)                                                     \
    X(ADV_DEHUM_VOICE, Choice, 0.0f, 2.0f, 0.0f, false, "P90|Single|Bass VI")                                        \
    X(ADV_PICK_ATTACK, Float, 0.0f, 100.0f, 35.0f, false, nullptr)                                                   \
    X(ADV_MUD_CUT, Float, 0.0f, 100.0f, 35.0f, false, nullptr)                                                       \
    X(ADV_TIGHT_FREQ_LINK, Bool, 0.0f, 1.0f, 1.0f, false, nullptr)                                                   \
    X(ADV_HPF_MANUAL, Float, 60.0f, 650.0f, 180.0f, true, nullptr)                                                   \
    X(ADV_CLANK_FREQ, Float, 900.0f, 2800.0f, 1700.0f, true, nullptr)                                                \
    X(ADV_CLANK_ASYM, Float, 0.0f, 100.0f, 35.0f, false, nullptr)                                                    \
    X(ADV_CLANK_KNEE, Float, 0.0f, 100.0f, 45.0f, false, nullptr)                                                    \
    X(ADV_FIZZ_LPF, Float, 3500.0f, 10000.0f, 5500.0f, true, nullptr)                                                \
    X(ADV_CLANK_SAG, Float, 0.0f, 100.0f, 50.0f, false, nullptr)                                                     \
    X(ADV_STARVE_VOLT, Float, 25.0f, 100.0f, 70.0f, false, nullptr)                                                  \
    X(ADV_SPUTTER_GATE, Float, 0.0f, 100.0f, 35.0f, false, nullptr)                                                  \
    X(ADV_SUB_HPF, Float, 32.0f, 80.0f, 38.0f, true, nullptr)                                                        \
    X(ADV_SUB_OCT_UP, Float, 0.0f, 100.0f, 35.0f, false, nullptr)                                                    \
    X(ADV_FOLD_SYM, Float, -100.0f, 100.0f, 0.0f, false, nullptr)                                                    \
    X(ADV_CORE_XOVER, Float, 250.0f, 1400.0f, 650.0f, true, nullptr)                                                 \
    X(ADV_FUZZ_TONE, Float, 1500.0f, 8000.0f, 4500.0f, true, nullptr)                                                \
    X(ADV_BOIL_GAIN, Float, -12.0f, 12.0f, 0.0f, false, nullptr)                                                     \
    X(ADV_REG_SENS, Float, 0.0f, 100.0f, 60.0f, false, nullptr)                                                      \
    X(ADV_REG_ULTRALOW, Float, 0.0f, 100.0f, 70.0f, false, nullptr)                                                  \
    X(ADV_REG_CHORD_ASSIST, Float, 0.0f, 100.0f, 60.0f, false, nullptr)                                              \
    X(ADV_REG_LEAD_SMOOTH, Float, 0.0f, 100.0f, 60.0f, false, nullptr)                                               \
    X(ADV_REG_ATTACK_MS, Float, 4.0f, 30.0f, 10.0f, true, nullptr)                                                   \
    X(ADV_REG_RELEASE_MS, Float, 50.0f, 250.0f, 140.0f, true, nullptr)                                               \
    X(ADV_REG_BLANK_MS, Float, 2.0f, 12.0f, 6.0f, false, nullptr)                                                    \
    X(ADV_AMP_PROFILE, Choice, 0.0f, 3.0f, 0.0f, false, "Modern (5150)|Dark (Diezel)|Crunch (Marshall)|Flat (Direct)") \
    X(ADV_STACK_ORDER, Choice, 0.0f, 2.0f, 0.0f, false, "Clank -> Boil|Boil -> Clank|Parallel")                      \
    X(ADV_BOIL_LATCH, Bool, 0.0f, 1.0f, 1.0f, false, nullptr)                                                        \
    X(ADV_OVERSAMPLING, Choice, 0.0f, 1.0f, 1.0f, false, "2x|4x")                                                    \
    X(ADV_STEREO_MODE, Choice, 0.0f, 1.0f, 0.0f, false, "Mono Sum|Dual Mono")

enum Param : int
{
#define TENEBRAE_ENUM_ENTRY(id, type, mn, mx, df, loga, labels) id,
    TENEBRAE_PARAM_LIST(TENEBRAE_ENUM_ENTRY)
#undef TENEBRAE_ENUM_ENTRY
        kParamCount
};

inline constexpr std::array<ParamSpec, static_cast<std::size_t>(kParamCount)> kParamSpecs = {{
#define TENEBRAE_SPEC_ENTRY(id, type, mn, mx, df, loga, labels) {#id, ParamType::type, mn, mx, df, loga, labels},
    TENEBRAE_PARAM_LIST(TENEBRAE_SPEC_ENTRY)
#undef TENEBRAE_SPEC_ENTRY
}};

static_assert(kParamCount == 48, "TENEBRAE APVTS contract is exactly 48 parameters");
static_assert(kParamSpecs.size() == 48, "registry table must hold 48 parameters");

// Flat POD snapshot passed to the DSP exactly once per block.
struct ParameterSnapshot
{
    std::array<float, static_cast<std::size_t>(kParamCount)> values{};

    float& operator[](Param p) noexcept { return values[static_cast<std::size_t>(p)]; }
    const float& operator[](Param p) const noexcept { return values[static_cast<std::size_t>(p)]; }

    bool flag(Param p) const noexcept { return values[static_cast<std::size_t>(p)] >= 0.5f; }
    int choice(Param p) const noexcept
    {
        return static_cast<int>(values[static_cast<std::size_t>(p)] + 0.5f);
    }
};

inline ParameterSnapshot makeDefaultSnapshot() noexcept
{
    ParameterSnapshot snapshot;
    for (std::size_t i = 0; i < kParamSpecs.size(); ++i)
        snapshot.values[i] = kParamSpecs[i].defaultValue;
    return snapshot;
}

inline int findParamIndex(const char* id) noexcept
{
    if (id == nullptr)
        return -1;
    for (std::size_t i = 0; i < kParamSpecs.size(); ++i)
    {
        if (std::strcmp(kParamSpecs[i].id, id) == 0)
            return static_cast<int>(i);
    }
    return -1;
}

inline const char* paramTypeName(ParamType type) noexcept
{
    switch (type)
    {
        case ParamType::Float:
            return "Float";
        case ParamType::Choice:
            return "Choice";
        case ParamType::Bool:
            return "Bool";
    }
    return "Unknown";
}

} // namespace tenebrae
