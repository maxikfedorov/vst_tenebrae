// TENEBRAE - clean C++20 DSP skeleton (no JUCE, no APVTS, no NAM).
//
// Iteration 1B provides:
//   * one phase-matched HIIR SSE2 2x/4x domain,
//   * a bit-exact hard-bypass after an 8 ms complementary crossfade,
//   * SYS_MIX / CORE_PUSH / SYS_OUTPUT / SafetyLimiter wiring,
//   * zero-idle hibernation counters.
// The nonlinear CLANK/BOIL/CORE blocks are implemented in later iterations;
// the wet branch is an honest linear passthrough inside the shared OS domain.
#pragma once

#include "parameter_registry.h"

#include <atomic>
#include <cstdint>
#include <memory>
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

private:
    struct HiirStage;

    void prepareBuffers();
    void resetDspState();
    void processChannel(int channel, const float* in, float* out, int numSamples, const ParameterSnapshot& snapshot,
                        bool active, float mix, float pushGain, float outputGain) noexcept;
    void updatePeaks(const float* in, const float* out, int numSamples) noexcept;

    double sampleRate_ = 48000.0;
    int maxBlockSize_ = 512;
    int numChannels_ = 2;
    int latencySamples_ = 0;
    bool prepared_ = false;

    std::unique_ptr<HiirStage> up2_;
    std::unique_ptr<HiirStage> up4_;
    std::unique_ptr<HiirStage> down4_;
    std::unique_ptr<HiirStage> down2_;

    std::vector<float> buffer2x_;
    std::vector<float> buffer4x_;
    std::vector<float> wet4x_;
    std::vector<float> mixed4x_;
    std::vector<float> fadeInScratch_;

    double wetGain_ = 0.0; // 0 = hard bypass, 1 = fully processed
    double wetGainStep_ = 1.0;
    bool bypassLatched_ = true;
    bool sleeping_ = false;
    long silentSamples_ = 0;

    EngineDiagnostics diagnostics_{};
    alignas(64) std::atomic<float> inPeakDb_{-160.0f};
    alignas(64) std::atomic<float> outPeakDb_{-160.0f};
    alignas(64) mutable std::atomic<long> nonFiniteScratch_{0};
};

} // namespace tenebrae
