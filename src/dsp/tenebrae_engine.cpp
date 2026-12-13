#include "tenebrae_engine.h"

#include "PolyphaseIir2Designer.h"
#include "Downsampler2xSse.h"
#include "Upsampler2xSse.h"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace tenebrae
{

namespace
{
constexpr int kHiirCoefs = 12;
constexpr double kHiirTransition = 0.10;
constexpr double kSilenceDbfs = -96.0;
constexpr double kSilenceLinear = 1.5848931924611136e-05; // 10^(-96/20)
constexpr double kLimiterKnee = 0.80;
constexpr double kLimiterCeiling = 0.9885530946569389; // -0.1 dBFS
} // namespace

struct TenebraeEngine::HiirStage
{
    using Up = hiir::Upsampler2xSse<kHiirCoefs>;
    using Down = hiir::Downsampler2xSse<kHiirCoefs>;

    bool isUp = true;
    std::vector<std::unique_ptr<Up>> ups;
    std::vector<std::unique_ptr<Down>> downs;

    void init(bool upKind, int channels)
    {
        isUp = upKind;
        double coefs[kHiirCoefs];
        hiir::PolyphaseIir2Designer::compute_coefs_spec_order_tbw(coefs, kHiirCoefs, kHiirTransition);
        ups.clear();
        downs.clear();
        ups.reserve(static_cast<std::size_t>(channels));
        downs.reserve(static_cast<std::size_t>(channels));
        for (int ch = 0; ch < channels; ++ch)
        {
            if (isUp)
            {
                auto stage = std::make_unique<Up>();
                stage->set_coefs(coefs);
                stage->clear_buffers();
                ups.push_back(std::move(stage));
            }
            else
            {
                auto stage = std::make_unique<Down>();
                stage->set_coefs(coefs);
                stage->clear_buffers();
                downs.push_back(std::move(stage));
            }
        }
        reset();
    }

    void reset()
    {
        for (auto& s : ups)
            s->clear_buffers();
        for (auto& s : downs)
            s->clear_buffers();
    }

    void up(int channel, float* out, const float* in, int numSamples) noexcept
    {
        ups[static_cast<std::size_t>(channel)]->process_block(out, in, numSamples);
    }

    void down(int channel, float* out, const float* in, int numSamples) noexcept
    {
        downs[static_cast<std::size_t>(channel)]->process_block(out, in, numSamples);
    }
};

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
    buffer2x_.assign(size * 2u, 0.0f);
    buffer4x_.assign(size * 4u, 0.0f);
    wet4x_.assign(size * 4u, 0.0f);
    mixed4x_.assign(size * 4u, 0.0f);
    fadeInScratch_.assign(size, 0.0f);

    up2_ = std::make_unique<HiirStage>();
    up2_->init(true, numChannels_);
    up4_ = std::make_unique<HiirStage>();
    up4_->init(true, numChannels_);
    down4_ = std::make_unique<HiirStage>();
    down4_->init(false, numChannels_);
    down2_ = std::make_unique<HiirStage>();
    down2_->init(false, numChannels_);
}

void TenebraeEngine::resetDspState()
{
    if (up2_)
        up2_->reset();
    if (up4_)
        up4_->reset();
    if (down4_)
        down4_->reset();
    if (down2_)
        down2_->reset();
    std::fill(buffer2x_.begin(), buffer2x_.end(), 0.0f);
    std::fill(buffer4x_.begin(), buffer4x_.end(), 0.0f);
    std::fill(wet4x_.begin(), wet4x_.end(), 0.0f);
    std::fill(mixed4x_.begin(), mixed4x_.end(), 0.0f);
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

    // Hibernation gate (active path only). Block-level wake is sample-accurate
    // because any non-silent block is fully processed.
    bool blockSilent = true;
    float blockPeak = 0.0f;
    for (int ch = 0; ch < channels; ++ch)
    {
        for (int i = 0; i < numSamples; ++i)
            blockPeak = std::max(blockPeak, std::fabs(inputs[ch][i]));
    }
    blockSilent = blockPeak < static_cast<float>(kSilenceLinear);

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

    const float mix = std::clamp(snapshot[Param::SYS_MIX] / 100.0f, 0.0f, 1.0f);
    const float pushGain = std::pow(10.0f, snapshot[Param::CORE_PUSH] / 20.0f);
    const float outputGain = std::pow(10.0f, snapshot[Param::SYS_OUTPUT] / 20.0f);

    for (int ch = 0; ch < channels; ++ch)
        processChannel(ch, inputs[ch], outputs[ch], numSamples, snapshot, active, mix, pushGain, outputGain);

    if (enteringBypass && wetGain_ <= 0.0)
    {
        bypassLatched_ = true;
        resetDspState();
    }

    diagnostics_.bypassLatched = bypassLatched_;
    diagnostics_.sleeping = sleeping_;
    updatePeaks(inputs[0], outputs[0], numSamples);
}

void TenebraeEngine::processChannel(int channel, const float* in, float* out, int numSamples,
                                    const ParameterSnapshot& snapshot, bool active, float mix, float pushGain,
                                    float outputGain) noexcept
{
    (void)snapshot;
    (void)active;

    // 2x stage, then 4x stage. Both dry and wet stay inside the same HIIR
    // domain, so a 50/50 blend cannot create a comb filter.
    up2_->up(channel, buffer2x_.data(), in, numSamples);
    up4_->up(channel, buffer4x_.data(), buffer2x_.data(), numSamples * 2);

    const int osSamples = numSamples * 4;
    for (int i = 0; i < osSamples; ++i)
        wet4x_[static_cast<std::size_t>(i)] = buffer4x_[static_cast<std::size_t>(i)];

    for (int i = 0; i < osSamples; ++i)
    {
        const auto dry = buffer4x_[static_cast<std::size_t>(i)];
        const auto wet = wet4x_[static_cast<std::size_t>(i)];
        mixed4x_[static_cast<std::size_t>(i)] = (1.0f - mix) * dry + mix * wet;
    }

    down4_->down(channel, buffer2x_.data(), mixed4x_.data(), numSamples * 2);
    down2_->down(channel, out, buffer2x_.data(), numSamples);

    for (int i = 0; i < numSamples; ++i)
    {
        float x = out[i] * pushGain * outputGain;
        const float ax = std::fabs(x);
        if (ax > static_cast<float>(kLimiterKnee))
        {
            const auto sign = (x < 0.0f) ? -1.0f : 1.0f;
            const auto range = static_cast<float>(kLimiterCeiling - kLimiterKnee);
            x = sign * (static_cast<float>(kLimiterKnee) + range * std::tanh((ax - static_cast<float>(kLimiterKnee)) / range));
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
