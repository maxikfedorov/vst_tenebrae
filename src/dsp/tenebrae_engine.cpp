#include "tenebrae_engine.h"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace tenebrae
{

namespace
{
constexpr double kSilenceDbfs = -96.0;
constexpr double kSilenceLinear = 1.5848931924611136e-05; // 10^(-96/20)
constexpr double kLimiterKnee = 0.80;
constexpr double kLimiterCeiling = 0.9885530946569389; // -0.1 dBFS
} // namespace

TenebraeEngine::TenebraeEngine() = default;
TenebraeEngine::~TenebraeEngine() = default;

void TenebraeEngine::prepare(double sampleRate, int maxBlockSize, int numChannels)
{
    sampleRate_ = (sampleRate > 0.0) ? sampleRate : 48000.0;
    maxBlockSize_ = std::max(1, maxBlockSize);
    numChannels_ = std::clamp(numChannels, 1, 2);
    wetGainStep_ = 1.0 / (0.008 * sampleRate_);
    prepared_ = true;
    prepareBuffers();
    reset();
}

void TenebraeEngine::prepareBuffers()
{
    const auto size = static_cast<std::size_t>(maxBlockSize_);
    stageBuf_.assign(size, 0.0f);
    dryBuf_.assign(size, 0.0f);
    parallelBuf_.assign(size, 0.0f);
    monoIn_.assign(size, 0.0f);
    monoOut_.assign(size, 0.0f);
    fadeInScratch_.assign(size, 0.0f);

    diSculpt_.prepare(sampleRate_, numChannels_);
    clank_.prepare(sampleRate_, maxBlockSize_, numChannels_);
    boil_.prepare(sampleRate_, maxBlockSize_, numChannels_);
    brain_.prepare(sampleRate_, numChannels_);
    amp_.prepare(sampleRate_, numChannels_);
    amp_.setProfileImmediate(0);
}

void TenebraeEngine::resetDspState()
{
    diSculpt_.reset();
    clank_.reset();
    boil_.reset();
    brain_.reset();
    amp_.reset();
    std::fill(stageBuf_.begin(), stageBuf_.end(), 0.0f);
    std::fill(dryBuf_.begin(), dryBuf_.end(), 0.0f);
    std::fill(parallelBuf_.begin(), parallelBuf_.end(), 0.0f);
    std::fill(monoIn_.begin(), monoIn_.end(), 0.0f);
    std::fill(monoOut_.begin(), monoOut_.end(), 0.0f);
}

void TenebraeEngine::reset()
{
    resetDspState();
    wetGain_ = 0.0;
    bypassLatched_ = true;
    sleeping_ = false;
    silentSamples_ = 0;
    diagnostics_ = EngineDiagnostics{};
    inPeakDb_.store(-160.0f, std::memory_order_relaxed);
    outPeakDb_.store(-160.0f, std::memory_order_relaxed);
}

void TenebraeEngine::process(const float* const* inputs, float* const* outputs, int numChannels, int numSamples,
                             const ParameterSnapshot& snapshot) noexcept
{
    if (!prepared_ || numSamples <= 0)
        return;

    const int channels = std::min({numChannels, numChannels_, 2});
    const bool active = snapshot.flag(Param::CORE_CLANK_ON) || snapshot.flag(Param::CORE_BOIL_ON);

    if (channels <= 0)
        return;

    if (!active && bypassLatched_)
    {
        for (int ch = 0; ch < channels; ++ch)
            std::memcpy(outputs[ch], inputs[ch], sizeof(float) * static_cast<std::size_t>(numSamples));
        diagnostics_.bypassLatched = true;
        sleeping_ = false;
        silentSamples_ = 0;
        updatePeaks(inputs[0], outputs[0], numSamples);
        return;
    }

    // Hibernation gate (active path only). Wake is sample-accurate because any
    // non-silent block is fully processed.
    float blockPeak = 0.0f;
    for (int ch = 0; ch < channels; ++ch)
    {
        for (int i = 0; i < numSamples; ++i)
            blockPeak = std::max(blockPeak, std::fabs(inputs[ch][i]));
    }
    const bool blockSilent = blockPeak < static_cast<float>(kSilenceLinear);

    if (sleeping_)
    {
        if (blockSilent)
        {
            for (int ch = 0; ch < channels; ++ch)
                std::memset(outputs[ch], 0, sizeof(float) * static_cast<std::size_t>(numSamples));
            updatePeaks(inputs[0], outputs[0], numSamples);
            return;
        }
        sleeping_ = false;
        diagnostics_.wakeTransitions += 1;
        resetDspState();
        silentSamples_ = 0;
    }
    else if (blockSilent)
    {
        silentSamples_ += numSamples;
        if (silentSamples_ >= static_cast<long>(2.0 * sampleRate_))
        {
            sleeping_ = true;
            diagnostics_.sleepTransitions += 1;
            resetDspState();
        }
    }
    else
    {
        silentSamples_ = 0;
    }

    if (active && bypassLatched_)
    {
        resetDspState();
        bypassLatched_ = false;
        wetGain_ = 0.0;
    }

    // Sample-accurate complementary fade, shared by both channels.
    const bool enteringBypass = !active;
    double gain = wetGain_;
    for (int i = 0; i < numSamples; ++i)
    {
        if (enteringBypass)
        {
            gain -= wetGainStep_;
            if (gain < 0.0)
                gain = 0.0;
        }
        else
        {
            gain += wetGainStep_;
            if (gain > 1.0)
                gain = 1.0;
        }
        fadeInScratch_[static_cast<std::size_t>(i)] = static_cast<float>(gain);
    }
    wetGain_ = gain;

    // Configure the calibrated two-pole chain once per block.
    const bool clankOn = snapshot.flag(Param::CORE_CLANK_ON);
    const bool boilOn = snapshot.flag(Param::CORE_BOIL_ON);
    const int stackOrder = snapshot.choice(Param::ADV_STACK_ORDER);
    const double dryMix = std::clamp(static_cast<double>(snapshot[Param::SYS_MIX]) / 100.0, 0.0, 1.0);

    lastSnapshot_ = snapshot;
    diSculpt_.configure(snapshot);
    brain_.configure(snapshot);
    // CLANK keeps its internal SYS_MIX for the A-only path. When BOIL is on the
    // global mix is performed once at the engine output, so CLANK must not
    // apply a second dry/wet blend.
    ParameterSnapshot clankSnap = snapshot;
    if (boilOn)
        clankSnap[Param::SYS_MIX] = 100.0f;
    clank_.configure(clankSnap);
    amp_.setProfile(snapshot.choice(Param::ADV_AMP_PROFILE));
    const float outputGain = std::pow(10.0f, snapshot[Param::SYS_OUTPUT] / 20.0f);

    const bool monoSum = (channels == 2 && snapshot.choice(Param::ADV_STEREO_MODE) == 0);
    if (active && monoSum)
    {
        for (int i = 0; i < numSamples; ++i)
            monoIn_[static_cast<std::size_t>(i)] = 0.5f * (inputs[0][i] + inputs[1][i]);
        processChannel(0, monoIn_.data(), monoOut_.data(), numSamples, clankOn, boilOn, outputGain, stackOrder,
                       dryMix);
        for (int ch = 0; ch < 2; ++ch)
            std::memcpy(outputs[ch], monoOut_.data(), sizeof(float) * static_cast<std::size_t>(numSamples));
    }
    else
    {
        for (int ch = 0; ch < channels; ++ch)
            processChannel(ch, inputs[ch], outputs[ch], numSamples, clankOn, boilOn, outputGain, stackOrder, dryMix);
    }

    if (enteringBypass && wetGain_ <= 0.0)
    {
        bypassLatched_ = true;
        resetDspState();
    }

    diagnostics_.bypassLatched = bypassLatched_;
    diagnostics_.sleeping = sleeping_;
    updatePeaks(inputs[0], outputs[0], numSamples);
}

void TenebraeEngine::processChannel(int channel, const float* in, float* out, int numSamples, bool clankOn, bool boilOn,
                                    float outputGain, int stackOrder, double dryMix) noexcept
{
    // Stage 0 at base rate.
    diSculpt_.process(channel, in, stageBuf_.data(), numSamples);

    if (boilOn)
        std::copy_n(stageBuf_.data(), numSamples, dryBuf_.data());

    // RegisterBrain is a zero-latency sidechain: it reads the sculpted DI and
    // publishes controls for the next block.
    brain_.process(channel, stageBuf_.data(), numSamples);
    boil_.configure(lastSnapshot_, brain_.controls());

    static constexpr double kTrimDb[3] = {-0.5, 1.2, 3.9};
    double trims = 1.0;

    if (boilOn && clankOn)
    {
        if (stackOrder == 2)
        {
            std::copy_n(stageBuf_.data(), numSamples, parallelBuf_.data());
            clank_.process(channel, stageBuf_.data(), stageBuf_.data(), numSamples);
            boil_.process(channel, parallelBuf_.data(), parallelBuf_.data(), numSamples);
            for (int i = 0; i < numSamples; ++i)
                stageBuf_[static_cast<std::size_t>(i)] =
                    0.5f * (stageBuf_[static_cast<std::size_t>(i)] + parallelBuf_[static_cast<std::size_t>(i)]);
        }
        else if (stackOrder == 1)
        {
            boil_.process(channel, stageBuf_.data(), stageBuf_.data(), numSamples);
            clank_.process(channel, stageBuf_.data(), stageBuf_.data(), numSamples);
        }
        else
        {
            clank_.process(channel, stageBuf_.data(), stageBuf_.data(), numSamples);
            boil_.process(channel, stageBuf_.data(), stageBuf_.data(), numSamples);
        }
        trims = std::pow(10.0, kTrimDb[std::clamp(stackOrder, 0, 2)] / 20.0);
    }
    else if (boilOn)
    {
        boil_.process(channel, stageBuf_.data(), stageBuf_.data(), numSamples);
        trims = 1.0;
    }
    else if (clankOn)
    {
        clank_.process(channel, stageBuf_.data(), stageBuf_.data(), numSamples);
    }

    if (boilOn && dryMix < 1.0)
    {
        for (int i = 0; i < numSamples; ++i)
            stageBuf_[static_cast<std::size_t>(i)] =
                static_cast<float>((1.0 - dryMix) * dryBuf_[static_cast<std::size_t>(i)] +
                                   dryMix * stageBuf_[static_cast<std::size_t>(i)]);
    }

    // Amp Interface is linear and lives at base rate.
    amp_.process(channel, stageBuf_.data(), numSamples);

    for (int i = 0; i < numSamples; ++i)
    {
        float x = static_cast<float>(static_cast<double>(stageBuf_[static_cast<std::size_t>(i)]) * trims * outputGain);
        const float ax = std::fabs(x);
        if (ax > static_cast<float>(kLimiterKnee))
        {
            const auto sign = (x < 0.0f) ? -1.0f : 1.0f;
            const auto range = static_cast<float>(kLimiterCeiling - kLimiterKnee);
            x = sign * (static_cast<float>(kLimiterKnee) +
                        range * std::tanh((ax - static_cast<float>(kLimiterKnee)) / range));
        }
        if (!std::isfinite(x))
        {
            x = 0.0f;
            diagnostics_.nonFiniteCount += 1;
        }
        const float g = fadeInScratch_[static_cast<std::size_t>(i)];
        out[i] = (1.0f - g) * in[i] + g * x;
    }
}

void TenebraeEngine::updatePeaks(const float* in, const float* out, int numSamples) noexcept
{
    float inPeak = 0.0f;
    float outPeak = 0.0f;
    for (int i = 0; i < numSamples; ++i)
    {
        inPeak = std::max(inPeak, std::fabs(in[i]));
        outPeak = std::max(outPeak, std::fabs(out[i]));
    }
    const auto toDb = [](float linear) {
        return (linear > 0.0f) ? 20.0f * std::log10(linear) : -160.0f;
    };
    inPeakDb_.store(toDb(inPeak), std::memory_order_relaxed);
    outPeakDb_.store(toDb(outPeak), std::memory_order_relaxed);
}

} // namespace tenebrae
