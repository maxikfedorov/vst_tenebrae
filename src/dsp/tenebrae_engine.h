// TENEBRAE - clean C++20 DSP core (no JUCE, no APVTS, no NAM).
//
// Iteration 2B adds the calibrated Pole A chain:
//   DI Sculpt & Gate -> CLANK (4x ADAA1) -> PUSH -> Amp Interface,
// inside the same hard-bypass / hibernation / safety-limiter shell from 1B.
#pragma once

#include "amp_interface.h"
#include "boil_stage.h"
#include "clank_stage.h"
#include "di_sculpt_stage.h"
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
    AmpInterface& ampForTest() noexcept { return amp_; }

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

    std::vector<float> stageBuf_;
    std::vector<float> dryBuf_;
    std::vector<float> parallelBuf_;
    std::vector<float> monoIn_;
    std::vector<float> monoOut_;
    std::vector<float> fadeInScratch_;

    double wetGain_ = 0.0; // 0 = hard bypass, 1 = fully processed
    double wetGainStep_ = 1.0;
    bool bypassLatched_ = true;
    bool sleeping_ = false;
    long silentSamples_ = 0;

    EngineDiagnostics diagnostics_{};
    alignas(64) std::atomic<float> inPeakDb_{-160.0f};
    alignas(64) std::atomic<float> outPeakDb_{-160.0f};
};

} // namespace tenebrae
