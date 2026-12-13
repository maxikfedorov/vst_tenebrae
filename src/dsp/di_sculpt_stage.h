// TENEBRAE - Stage 0 "DI Sculpt & Gate" (header only).
//
// DC20 -> InputTrim -> Hysteresis Gate -> De-Humbucker RLC morph -> Guard LPF
// -> dynamic Mud Cut -> in-line Pick Attack.
//
// Every filter state, envelope and coefficient is double. The class is fed a
// ParameterSnapshot once per block; scalar depths are smoothed per sample and
// filter coefficients are refreshed once per block (<= ~10 ms at 48 kHz).
#pragma once

#include "fast_math.h"
#include "parameter_registry.h"
#include "param_smoother.h"
#include "zdf_svf.h"

#include <array>
#include <cmath>
#include <cstddef>

namespace tenebrae
{

namespace detail
{
struct DeHumProfile
{
    double fp;
    double qp;
    double fz;
    double qz;
};

inline constexpr DeHumProfile kDeHumSource {2100.0, 1.05, 20000.0, 0.707};
inline constexpr std::array<DeHumProfile, 3> kDeHumVoices {{
    {3900.0, 1.80, 20000.0, 0.707}, // P90
    {4800.0, 2.40, 20000.0, 0.707}, // Single
    {3300.0, 1.40, 20000.0, 0.707}, // Bass VI
}};

inline double onepoleCoeff(double timeMs, double fs) noexcept
{
    const double tau = std::max(timeMs, 1e-3) * 0.001;
    return 1.0 - std::exp(-1.0 / (tau * fs));
}
} // namespace detail

class DiSculptStage
{
public:
    enum class TestSignal
    {
        Normal,
        GateProbe
    };

    void prepare(double sampleRate, int channels)
    {
        fs_ = sampleRate > 0.0 ? sampleRate : 48000.0;
        channels_ = std::clamp(channels, 1, 2);
        trim_.prepare(fs_, 15.0);
        mudDepth_.prepare(fs_, 15.0);
        pickDepth_.prepare(fs_, 15.0);
        trim_.reset(1.0);
        mudDepth_.reset(0.0);
        pickDepth_.reset(0.0);
        for (auto& ch : channelsState_)
        {
            ch.dc.setHighpass(20.0, 0.7071067811865476, fs_);
            ch.guard.setOnePoleLowpass(8000.0, fs_);
            ch.mudBell.setPeak(320.0, 0.90, -9.0, fs_);
            ch.pickBell.setPeak(3200.0, 0.85, 9.0, fs_);
        }
        reset();
    }

    void reset()
    {
        configured_ = false;
        trim_.reset(trim_.current());
        mudDepth_.reset(0.0);
        pickDepth_.reset(0.0);
        for (auto& ch : channelsState_)
        {
            ch.dc.reset();
            ch.dehum.reset();
            ch.guard.reset();
            ch.mudBell.reset();
            ch.pickBell.reset();
            ch.detector = 0.0;
            ch.gateGain = 0.0;
            ch.mudAttack = 0.0;
            ch.mudRelease = 0.0;
            ch.pickFastAttack = 0.0;
            ch.pickFastRelease = 0.0;
            ch.pickSlowAttack = 0.0;
            ch.pickSlowRelease = 0.0;
        }
    }

    void configure(const ParameterSnapshot& snapshot)
    {
        const double trimDb = static_cast<double>(snapshot[Param::ADV_INPUT_TRIM]);
        const double trimTarget = detail::dbToLinear(trimDb);
        if (!configured_)
            trim_.reset(trimTarget);
        else
            trim_.setTarget(trimTarget);

        gateEnabled_ = snapshot.flag(Param::ADV_GATE_ENABLE);
        const double threshDb = static_cast<double>(snapshot[Param::ADV_GATE_THRESH]);
        const double releaseMs = std::max(1.0, static_cast<double>(snapshot[Param::ADV_GATE_RELEASE]));
        gateThreshold_ = std::pow(10.0, threshDb / 20.0);
        gateOpenThreshold_ = gateThreshold_ * std::pow(10.0, 5.0 / 20.0);
        gateAttackCoeff_ = detail::onepoleCoeff(1.5, fs_);
        gateReleaseCoeff_ = detail::onepoleCoeff(releaseMs, fs_);
        gateDetAttackCoeff_ = detail::onepoleCoeff(0.5, fs_);
        gateDetReleaseCoeff_ = detail::onepoleCoeff(std::max(releaseMs, 5.0), fs_);

        // De-Humbucker morph depth is driven only by ADV_DEHUM_MIX (2B fix).
        const double m = std::clamp(static_cast<double>(snapshot[Param::ADV_DEHUM_MIX]) / 100.0, 0.0, 1.0);
        const int voice = std::clamp(snapshot.choice(Param::ADV_DEHUM_VOICE), 0, 2);
        const auto& src = detail::kDeHumSource;
        const auto& dst = detail::kDeHumVoices[static_cast<std::size_t>(voice)];
        const double fp = src.fp * std::pow(dst.fp / src.fp, m);
        const double qp = src.qp * std::pow(dst.qp / src.qp, m);
        const double fz = src.fz * std::pow(dst.fz / src.fz, m);
        const double qz = src.qz * std::pow(dst.qz / src.qz, m);
        for (auto& ch : channelsState_)
            ch.dehum.set(fp, qp, fz, qz, fs_);

        const double mudTarget = std::clamp(static_cast<double>(snapshot[Param::ADV_MUD_CUT]) / 100.0, 0.0, 1.0);
        const double pickTarget = std::clamp(static_cast<double>(snapshot[Param::ADV_PICK_ATTACK]) / 100.0, 0.0, 1.0);
        if (!configured_)
        {
            mudDepth_.reset(mudTarget);
            pickDepth_.reset(pickTarget);
            configured_ = true;
        }
        else
        {
            mudDepth_.setTarget(mudTarget);
            pickDepth_.setTarget(pickTarget);
        }

        mudAttackCoeff_ = detail::onepoleCoeff(3.0, fs_);
        mudReleaseCoeff_ = detail::onepoleCoeff(60.0, fs_);
        pickFastAttackCoeff_ = detail::onepoleCoeff(0.2, fs_);
        pickFastReleaseCoeff_ = detail::onepoleCoeff(10.0, fs_);
        pickSlowAttackCoeff_ = detail::onepoleCoeff(20.0, fs_);
        pickSlowReleaseCoeff_ = detail::onepoleCoeff(120.0, fs_);
    }

    void process(int channel, const float* in, float* out, int numSamples) noexcept
    {
        auto& ch = channelsState_[static_cast<std::size_t>(std::clamp(channel, 0, 1))];
        for (int i = 0; i < numSamples; ++i)
        {
            double x = static_cast<double>(in[i]) * trim_.next();

            x = ch.dc.process(x);

            if (gateEnabled_)
            {
                const double level = std::fabs(x);
                if (level > ch.detector)
                    ch.detector += gateDetAttackCoeff_ * (level - ch.detector);
                else
                    ch.detector += gateDetReleaseCoeff_ * (level - ch.detector);

                const double openAt = (ch.gateGain < 0.5) ? gateOpenThreshold_ : gateThreshold_;
                const double target = ch.detector > openAt ? 1.0 : 0.0;
                const double coeff = (target > ch.gateGain) ? gateAttackCoeff_ : gateReleaseCoeff_;
                ch.gateGain += coeff * (target - ch.gateGain);
                x *= ch.gateGain;
            }

            x = ch.dehum.process(x);
            x = ch.guard.process(x);

            const double mud = mudDepth_.next();
            if (mud > 0.0)
            {
                const double magnitude = std::fabs(x);
                ch.mudAttack += mudAttackCoeff_ * (magnitude - ch.mudAttack);
                ch.mudRelease += mudReleaseCoeff_ * (magnitude - ch.mudRelease);
                const double env = std::max(ch.mudAttack, ch.mudRelease);
                const double r = detail::fastTanh(env / 0.20);
                const double component = ch.mudBell.process(x) - x;
                const double gainDb = -mud * r; // 2A reference: depth in dB
                x += (detail::exp10Db(gainDb) - 1.0) * component;
            }

            const double pick = pickDepth_.next();
            if (pick > 0.0)
            {
                const double magnitude = std::fabs(x);
                ch.pickFastAttack += pickFastAttackCoeff_ * (magnitude - ch.pickFastAttack);
                ch.pickFastRelease += pickFastReleaseCoeff_ * (magnitude - ch.pickFastRelease);
                ch.pickSlowAttack += pickSlowAttackCoeff_ * (magnitude - ch.pickSlowAttack);
                ch.pickSlowRelease += pickSlowReleaseCoeff_ * (magnitude - ch.pickSlowRelease);
                const double fast = std::max(ch.pickFastAttack, ch.pickFastRelease);
                const double slow = std::max(ch.pickSlowAttack, ch.pickSlowRelease);
                const double ratio = std::clamp((fast - slow) / (fast + 1e-9), 0.0, 1.0);
                const double r = ratio * detail::fastTanh(fast / 0.25);
                const double component = ch.pickBell.process(x) - x;
                const double gainDb = 9.0 * pick * r;
                x += (detail::exp10Db(gainDb) - 1.0) * component;
            }

            out[i] = static_cast<float>(std::isfinite(x) ? x : 0.0);
        }
    }

private:
    struct ChannelState
    {
        ZdfSvf dc;
        BiquadPoleZero dehum;
        ZdfSvf guard;
        ZdfSvf mudBell;
        ZdfSvf pickBell;
        double detector = 0.0;
        double gateGain = 0.0;
        double mudAttack = 0.0;
        double mudRelease = 0.0;
        double pickFastAttack = 0.0;
        double pickFastRelease = 0.0;
        double pickSlowAttack = 0.0;
        double pickSlowRelease = 0.0;
    };

    double fs_ = 48000.0;
    int channels_ = 2;
    std::array<ChannelState, 2> channelsState_ {};

    ParamSmoother trim_;
    ParamSmoother mudDepth_;
    ParamSmoother pickDepth_;

    bool configured_ = false;
    bool gateEnabled_ = true;
    double gateThreshold_ = 0.0;
    double gateOpenThreshold_ = 0.0;
    double gateAttackCoeff_ = 0.0;
    double gateReleaseCoeff_ = 0.0;
    double gateDetAttackCoeff_ = 0.0;
    double gateDetReleaseCoeff_ = 0.0;
    double mudAttackCoeff_ = 0.0;
    double mudReleaseCoeff_ = 0.0;
    double pickFastAttackCoeff_ = 0.0;
    double pickFastReleaseCoeff_ = 0.0;
    double pickSlowAttackCoeff_ = 0.0;
    double pickSlowReleaseCoeff_ = 0.0;
};

} // namespace tenebrae
