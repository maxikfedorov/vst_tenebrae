// TENEBRAE - clean C++20 DSP core (no JUCE, no APVTS, no NAM).
//
// Iteration 3C runs both poles inside one shared HIIR 2x/4x domain per channel:
//   DI Sculpt & Gate -> RegisterBrain sidechain ->
//   shared OS domain: CLANK, BOIL/SUB/FOLD, LR4 CORE, stack routing,
//                     transient ducking, shared glue, global SYS_MIX ->
//   shared down-sampler -> Amp Interface -> SYS_OUTPUT -> SafetyLimiter.
#pragma once

#include "amp_interface.h"
#include "boil_stage.h"
#include "clank_stage.h"
#include "di_sculpt_stage.h"
#include "hiir_domain.h"
#include "parameter_registry.h"
#include "param_smoother.h"
#include "register_brain.h"

#include <array>
#include <atomic>
#include <cstdint>
#include <vector>

namespace tenebrae
{

struct EngineDiagnostics
{
    bool bypassLatched = true;
    bool sleeping = false;
    long sleepTransitions = 0;
    long wakeTransitions = 0;
    long nonFiniteCount = 0;
};

class TenebraeEngine
{
public:
    TenebraeEngine();
    ~TenebraeEngine();

    TenebraeEngine(const TenebraeEngine&) = delete;
    TenebraeEngine& operator=(const TenebraeEngine&) = delete;

    void prepare(double sampleRate, int maxBlockSize, int numChannels);
    void reset();

    // Real-time path: no allocations, no locks, no exceptions.
    void process(const float* const* inputs, float* const* outputs, int numChannels, int numSamples,
                 const ParameterSnapshot& snapshot) noexcept;

    double sampleRate() const noexcept { return sampleRate_; }
    int latencySamples() const noexcept { return latencySamples_; }
    float inputPeakDb() const noexcept { return inPeakDb_.load(std::memory_order_relaxed); }
    float outputPeakDb() const noexcept { return outPeakDb_.load(std::memory_order_relaxed); }
    EngineDiagnostics diagnostics() const noexcept { return diagnostics_; }

    // Test-only access to the calibrated components (phase/parity probes).
    DiSculptStage& diSculptForTest() noexcept { return diSculpt_; }
    ClankStage& clankForTest() noexcept { return clank_; }
    BoilStage& boilForTest() noexcept { return boil_; }
    RegisterBrain& brainForTest() noexcept { return brain_; }
    const RegisterTelemetry& registerTelemetry() const noexcept { return brain_.telemetry(); }
    AmpInterface& ampForTest() noexcept { return amp_; }

    // Validation-only switches for the 3C A/B probes.
    void setTransientDuckingEnabled(bool enabled) noexcept { duckingEnabled_ = enabled; }
    void setGlueEnabled(bool enabled) noexcept { glueEnabled_ = enabled; }

    // Pole B static unity trim (Top System Bar toggle, saved outside APVTS).
    void setPoleBUnityTrimEnabled(bool enabled) noexcept
    {
        poleBUnityTrim_.store(enabled, std::memory_order_relaxed);
    }
    bool isPoleBUnityTrimEnabled() const noexcept
    {
        return poleBUnityTrim_.load(std::memory_order_relaxed);
    }

    // Isolates the shared OS dry/wet alignment from tone/diSculpt/amp shaping.
    void setPhaseProbe(bool enabled) noexcept { phaseProbe_ = enabled; }

private:
    void prepareBuffers();
    void resetDspState();
    void processChannel(int channel, const float* in, float* out, int numSamples, bool clankOn, bool boilOn,
                        float outputGain, int stackOrder, double dryMix) noexcept;
    void updatePeaks(const float* in, const float* out, int numSamples) noexcept;

    double sampleRate_ = 48000.0;
    int maxBlockSize_ = 512;
    int numChannels_ = 2;
    int latencySamples_ = 0;
    bool prepared_ = false;
    ParameterSnapshot lastSnapshot_ {};

    DiSculptStage diSculpt_;
    ClankStage clank_;
    BoilStage boil_;
    RegisterBrain brain_;
    AmpInterface amp_;
    HiirDomain hiir_;

    std::vector<float> stageBuf_;
    std::vector<float> clankPre_;
    std::vector<float> boilPre_;
    std::vector<float> boilCore_;
    std::vector<float> wetBase_;
    std::vector<float> duckBase_;
    std::vector<float> monoIn_;
    std::vector<float> monoOut_;
    std::vector<float> fadeInScratch_;
    std::vector<float> osDry_;
    std::vector<float> osDryAligned_;
    std::vector<float> osA_;
    std::vector<float> osB_;

    std::array<ZdfSvf, 2> postDc_ {};

    // Shared-domain dry alignment (2-tap half-sample FIR per ADAA1 stage).
    std::array<std::array<double, 2>, 2> dryFirPrev_ {};
    // Transient ducking envelopes / gain.
    std::array<double, 2> duckFast_ {};
    std::array<double, 2> duckSlow_ {};
    std::array<double, 2> duckGain_ {1.0, 1.0};
    // Shared glue ADAA1 state.
    std::array<double, 2> glueXPrev_ {};
    std::array<bool, 2> gluePrimed_ {};

    double wetGain_ = 0.0; // 0 = hard bypass, 1 = fully processed
    double wetGainStep_ = 1.0;
    bool bypassLatched_ = true;
    bool sleeping_ = false;
    long silentSamples_ = 0;
    bool duckingEnabled_ = true;
    bool glueEnabled_ = true;
    bool phaseProbe_ = false;
    alignas(64) std::atomic<bool> poleBUnityTrim_ { true };

    EngineDiagnostics diagnostics_{};
    alignas(64) std::atomic<float> inPeakDb_{-160.0f};
    alignas(64) std::atomic<float> outPeakDb_{-160.0f};
};

} // namespace tenebrae
