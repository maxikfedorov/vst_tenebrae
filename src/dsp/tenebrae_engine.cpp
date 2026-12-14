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
constexpr double kGlueDrive = 1.334; // +2.5 dB into the glue saturator
constexpr double kGlueBias = 0.08;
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
    clankPre_.assign(size, 0.0f);
    boilPre_.assign(size, 0.0f);
    boilCore_.assign(size, 0.0f);
    wetBase_.assign(size, 0.0f);
    duckBase_.assign(size, 1.0f);
    monoIn_.assign(size, 0.0f);
    monoOut_.assign(size, 0.0f);
    fadeInScratch_.assign(size, 0.0f);
    osDry_.assign(size * 4u, 0.0f);
    osDryAligned_.assign(size * 4u, 0.0f);
    osA_.assign(size * 4u, 0.0f);
    osB_.assign(size * 4u, 0.0f);

    diSculpt_.prepare(sampleRate_, numChannels_);
    clank_.prepare(sampleRate_, maxBlockSize_, numChannels_);
    boil_.prepare(sampleRate_, maxBlockSize_, numChannels_);
    brain_.prepare(sampleRate_, numChannels_);
    amp_.prepare(sampleRate_, numChannels_);
    amp_.setProfileImmediate(0);
    hiir_.prepare(maxBlockSize_, numChannels_, 3);
    hiir_.setFactor(4);
    for (auto& dc : postDc_)
        dc.setHighpass(20.0, 0.7071067811865476, sampleRate_);
}

void TenebraeEngine::resetDspState()
{
    diSculpt_.reset();
    clank_.reset();
    boil_.reset();
    brain_.reset();
    amp_.reset();
    hiir_.reset();
    std::fill(stageBuf_.begin(), stageBuf_.end(), 0.0f);
    std::fill(monoIn_.begin(), monoIn_.end(), 0.0f);
    std::fill(monoOut_.begin(), monoOut_.end(), 0.0f);
    std::fill(osDry_.begin(), osDry_.end(), 0.0f);
    std::fill(osDryAligned_.begin(), osDryAligned_.end(), 0.0f);
    std::fill(osA_.begin(), osA_.end(), 0.0f);
    std::fill(osB_.begin(), osB_.end(), 0.0f);
    for (auto& dc : postDc_)
        dc.reset();
    for (auto& stages : dryFirPrev_)
        stages.fill(0.0);
    duckFast_.fill(0.0);
    duckSlow_.fill(0.0);
    duckGain_.fill(1.0);
    glueXPrev_.fill(0.0);
    gluePrimed_.fill(false);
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
    const int factor = snapshot.choice(Param::ADV_OVERSAMPLING) == 0 ? 2 : 4;
    hiir_.setFactor(factor);

    lastSnapshot_ = snapshot;
    diSculpt_.configure(snapshot);
    brain_.configure(snapshot);
    clank_.configureBase(snapshot, factor);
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
    const int ch = std::clamp(channel, 0, 1);
    const int factor = hiir_.factor();
    const int osN = numSamples * factor;
    const double fsOs = sampleRate_ * static_cast<double>(factor);

    // Stage 0 and the register sidechain live at the base rate.
    if (phaseProbe_)
        std::copy_n(in, numSamples, stageBuf_.data());
    else
        diSculpt_.process(ch, in, stageBuf_.data(), numSamples);
    if (!phaseProbe_)
    {
        brain_.process(ch, stageBuf_.data(), numSamples);
    }
    boil_.configure(lastSnapshot_, brain_.controls(), factor,
                    poleBUnityTrim_.load(std::memory_order_relaxed));

    // Linear pole pre-filters stay at the base rate.
    if (clankOn)
        clank_.processBase(ch, stageBuf_.data(), clankPre_.data(), numSamples);
    if (boilOn)
        boil_.processBase(ch, stageBuf_.data(), boilPre_.data(), boilCore_.data(), numSamples);

    // Global dry/wet: the dry is aligned inside the shared OS domain by the
    // actual number of consecutive ADAA1 stages.
    const bool clankActive = clankOn && lastSnapshot_[Param::CORE_CLANK] > 0.0f;
    const bool boilActive = boilOn && lastSnapshot_[Param::CORE_BOIL] > 0.0f;
    const bool boilAdaa = boilActive && lastSnapshot_.choice(Param::CORE_FUZZ_MODE) != 1;
    const bool needDry = dryMix < 1.0;
    if (needDry)
    {
        hiir_.up(0, ch, stageBuf_.data(), numSamples, osDry_.data());
        std::copy_n(osDry_.data(), static_cast<std::size_t>(osN), osDryAligned_.data());
        const int alignStages = (clankActive ? 1 : 0) + (boilAdaa ? 1 : 0);
        for (int stage = 0; stage < alignStages; ++stage)
        {
            double prev = dryFirPrev_[static_cast<std::size_t>(ch)][static_cast<std::size_t>(stage)];
            for (int i = 0; i < osN; ++i)
            {
                const double x = static_cast<double>(osDryAligned_[static_cast<std::size_t>(i)]);
                osDryAligned_[static_cast<std::size_t>(i)] = static_cast<float>(0.5 * (x + prev));
                prev = x;
            }
            dryFirPrev_[static_cast<std::size_t>(ch)][static_cast<std::size_t>(stage)] = prev;
        }
    }

    // One shared oversampled mixing buffer (osA_) for every topology.
    if (clankOn && boilOn)
    {
        if (stackOrder == 2)
        {
            hiir_.up(1, ch, clankPre_.data(), numSamples, osA_.data());
            clank_.processOs(ch, osA_.data(), osA_.data(), osN);
            hiir_.up(2, ch, boilPre_.data(), numSamples, osB_.data());
            boil_.processOs(ch, osB_.data(), osB_.data(), osN);
        }
        else if (stackOrder == 1)
        {
            hiir_.up(2, ch, boilPre_.data(), numSamples, osB_.data());
            boil_.processOs(ch, osB_.data(), osB_.data(), osN);
            clank_.processOs(ch, osB_.data(), osA_.data(), osN);
        }
        else
        {
            hiir_.up(1, ch, clankPre_.data(), numSamples, osA_.data());
            clank_.processOs(ch, osA_.data(), osA_.data(), osN);
            boil_.processOs(ch, osA_.data(), osA_.data(), osN);
        }
    }
    else if (clankOn)
    {
        hiir_.up(1, ch, clankPre_.data(), numSamples, osA_.data());
        clank_.processOs(ch, osA_.data(), osA_.data(), osN);
    }
    else if (boilOn)
    {
        hiir_.up(2, ch, boilPre_.data(), numSamples, osA_.data());
        boil_.processOs(ch, osA_.data(), osA_.data(), osN);
    }
    else
    {
        std::copy_n(osDry_.data(), static_cast<std::size_t>(osN), osA_.data());
    }

    // Transient ducking: the BOIL branch dips -4..-6 dB for 12-18 ms on a pick
    // attack so the CLANK click passes first, then the fuzz wall re-inflates.
    if (!phaseProbe_ && duckingEnabled_ && clankOn && boilOn && stackOrder == 2)
    {
        const double fastAtt = 1.0 - std::exp(-1.0 / (0.0005 * sampleRate_));
        const double fastRel = 1.0 - std::exp(-1.0 / (0.008 * sampleRate_));
        const double slowAtt = 1.0 - std::exp(-1.0 / (0.015 * sampleRate_));
        const double slowRel = 1.0 - std::exp(-1.0 / (0.060 * sampleRate_));
        const double duckAtt = 1.0 - std::exp(-1.0 / (0.002 * sampleRate_));
        const double duckRel = 1.0 - std::exp(-1.0 / (0.015 * sampleRate_));
        const double activity = std::clamp(0.5 + 0.8 * static_cast<double>(lastSnapshot_[Param::CORE_CORE]) / 100.0,
                                           0.0, 1.0);
        const double depthDb = 5.0 * activity;
        const double duckTarget = std::pow(10.0, -depthDb / 20.0);
        auto& fast = duckFast_[static_cast<std::size_t>(ch)];
        auto& slow = duckSlow_[static_cast<std::size_t>(ch)];
        auto& duck = duckGain_[static_cast<std::size_t>(ch)];
        for (int i = 0; i < numSamples; ++i)
        {
            const double mag = std::fabs(static_cast<double>(stageBuf_[static_cast<std::size_t>(i)]));
            fast += (mag > fast ? fastAtt : fastRel) * (mag - fast);
            slow += (mag > slow ? slowAtt : slowRel) * (mag - slow);
            const bool transient = (fast - 1.35 * slow) > 0.02;
            const double target = transient ? duckTarget : 1.0;
            duck += (target < duck ? duckAtt : duckRel) * (target - duck);
            duckBase_[static_cast<std::size_t>(i)] = static_cast<float>(duck);
        }
        const int shift = (factor == 4) ? 2 : 1;
        for (int i = 0; i < osN; ++i)
            osB_[static_cast<std::size_t>(i)] *=
                duckBase_[static_cast<std::size_t>(std::min(i >> shift, numSamples - 1))];
    }
    else
    {
        duckGain_[static_cast<std::size_t>(ch)] = 1.0;
    }

    if (clankOn && boilOn && stackOrder == 2)
    {
        for (int i = 0; i < osN; ++i)
            osA_[static_cast<std::size_t>(i)] =
                0.5f * (osA_[static_cast<std::size_t>(i)] + osB_[static_cast<std::size_t>(i)]);
    }

    if (needDry)
    {
        for (int i = 0; i < osN; ++i)
            osA_[static_cast<std::size_t>(i)] =
                static_cast<float>((1.0 - dryMix) * osDryAligned_[static_cast<std::size_t>(i)] +
                                   dryMix * osA_[static_cast<std::size_t>(i)]);
    }

    // One shared down-sampler returns the mixed wet signal to the base rate.
    hiir_.down(ch, osA_.data(), numSamples, wetBase_.data());

    const bool both = clankOn && boilOn;
    static constexpr double kTrimDb[3] = {-0.5, 2.2, 0.9};
    const double trims = both ? std::pow(10.0, kTrimDb[std::clamp(stackOrder, 0, 2)] / 20.0) : 1.0;
    const double pushGain = clankOn ? std::pow(10.0, static_cast<double>(lastSnapshot_[Param::CORE_PUSH]) / 20.0) : 1.0;

    if (boilOn)
        boil_.processPostBase(ch, wetBase_.data(), numSamples);

    // Shared glue: a gentle asymmetric ADAA1 saturator welds both layers into
    // one instrument. It runs at the base rate on the summed pole signal.
    const bool glueActive = glueEnabled_ && dryMix >= 1.0 &&
                            ((clankOn && boilOn) || static_cast<double>(lastSnapshot_[Param::CORE_CORE]) > 1.0);
    auto& dc = postDc_[static_cast<std::size_t>(ch)];
    auto& gxPrev = glueXPrev_[static_cast<std::size_t>(ch)];
    bool& gPrimed = gluePrimed_[static_cast<std::size_t>(ch)];
    const double fBias = detail::fastTanh(kGlueBias);
    for (int i = 0; i < numSamples; ++i)
    {
        double y = static_cast<double>(wetBase_[static_cast<std::size_t>(i)]);
        if (boilOn)
            y += static_cast<double>(boilCore_[static_cast<std::size_t>(i)]);
        if (glueActive)
        {
            double g;
            if (!gPrimed)
            {
                g = detail::fastTanh(kGlueDrive * y + kGlueBias) - fBias;
                gPrimed = true;
            }
            else
            {
                const double dy = y - gxPrev;
                if (std::fabs(dy) > 1e-9)
                {
                    const double f1 = detail::fastLogCosh(kGlueDrive * y + kGlueBias) / kGlueDrive - fBias * y;
                    const double f0 =
                        detail::fastLogCosh(kGlueDrive * gxPrev + kGlueBias) / kGlueDrive - fBias * gxPrev;
                    g = (f1 - f0) / dy;
                }
                else
                {
                    g = detail::fastTanh(kGlueDrive * 0.5 * (y + gxPrev) + kGlueBias) - fBias;
                }
                gxPrev = y;
                y = g / kGlueDrive;
            }
        }
        y = dc.process(y);
        y *= pushGain;
        wetBase_[static_cast<std::size_t>(i)] = static_cast<float>(y);
    }

    // Amp Interface is linear and lives at base rate.
    if (!phaseProbe_)
        amp_.process(ch, wetBase_.data(), numSamples);

    for (int i = 0; i < numSamples; ++i)
    {
        float x = static_cast<float>(static_cast<double>(wetBase_[static_cast<std::size_t>(i)]) * trims * outputGain);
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
