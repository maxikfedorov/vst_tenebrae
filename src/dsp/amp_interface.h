// TENEBRAE - Amp Interface output profiles (header only).
//
// Four purely linear ZDF profiles with a 20 ms coefficient crossfade between
// them. No nonlinearity, no JUCE, no allocation in process().
#pragma once

#include "zdf_svf.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>

namespace tenebrae
{

class AmpInterface
{
public:
    static constexpr int kProfileCount = 4;

    void prepare(double sampleRate, int channels)
    {
        fs_ = sampleRate > 0.0 ? sampleRate : 48000.0;
        channels_ = std::clamp(channels, 1, 2);
        fadeStep_ = 1.0 / (0.020 * fs_);
        for (auto& ch : bankA_)
            configureBank(ch, 0);
        for (auto& ch : bankB_)
            configureBank(ch, 0);
        trimA_ = trimDb(0);
        trimB_ = trimA_;
        currentProfile_ = 0;
        crossfading_ = false;
        fadePosition_ = 1.0;
    }

    void reset()
    {
        for (auto& ch : bankA_)
            ch.reset();
        for (auto& ch : bankB_)
            ch.reset();
    }

    void setProfileImmediate(int profile)
    {
        profile = std::clamp(profile, 0, kProfileCount - 1);
        for (auto& ch : bankA_)
            configureBank(ch, profile);
        for (auto& ch : bankB_)
            configureBank(ch, profile);
        currentProfile_ = profile;
        trimA_ = trimDb(profile);
        trimB_ = trimA_;
        crossfading_ = false;
        fadePosition_ = 1.0;
    }

    void setProfile(int profile)
    {
        profile = std::clamp(profile, 0, kProfileCount - 1);
        if (profile == currentProfile_)
            return;
        for (auto& ch : bankB_)
        {
            configureBank(ch, profile);
            ch.reset();
        }
        trimB_ = trimDb(profile);
        currentProfile_ = profile;
        crossfading_ = true;
        fadePosition_ = 0.0;
    }

    void process(int channel, float* buffer, int numSamples) noexcept
    {
        const int ch = std::clamp(channel, 0, 1);
        auto& a = bankA_[static_cast<std::size_t>(ch)];
        auto& b = bankB_[static_cast<std::size_t>(ch)];
        const double gainA = detail::dbToLinear(trimA_);
        const double gainB = detail::dbToLinear(trimB_);

        double t = fadePosition_;
        for (int i = 0; i < numSamples; ++i)
        {
            const double x = static_cast<double>(buffer[i]);
            double y = a.process(x) * gainA;
            if (crossfading_)
            {
                const double yb = b.process(x) * gainB;
                y = (1.0 - t) * y + t * yb;
                t += fadeStep_;
                if (t >= 1.0)
                {
                    t = 1.0;
                    crossfading_ = false;
                    std::swap(a, b);
                    trimA_ = trimB_;
                }
            }
            buffer[i] = static_cast<float>(std::isfinite(y) ? y : 0.0);
        }
        fadePosition_ = t;
    }

private:
    struct Bank
    {
        std::array<ZdfSvf, 4> sections {};
        int count = 0;
        void reset()
        {
            for (auto& s : sections)
                s.reset();
        }
        double process(double x) noexcept
        {
            for (int i = 0; i < count; ++i)
                x = sections[static_cast<std::size_t>(i)].process(x);
            return x;
        }
    };

    static double trimDb(int profile)
    {
        switch (profile)
        {
            case 1:
                return -0.5;
            case 2:
                return 4.0;
            default:
                return 0.0;
        }
    }

    void configureBank(Bank& bank, int profile) noexcept
    {
        bank.count = 0;
        switch (profile)
        {
            case 0: // Modern (5150)
                bank.sections[0].setHighpass(130.0, 0.7071067811865476, fs_);
                bank.sections[1].setLowShelf(110.0, -1.5, fs_);
                bank.sections[2].setPeak(2200.0, 1.0, 1.8, fs_);
                bank.count = 3;
                break;
            case 1: // Dark (Diezel)
                bank.sections[0].setHighpass(60.0, 0.7071067811865476, fs_);
                bank.sections[1].setLowShelf(90.0, 2.0, fs_);
                bank.sections[2].setPeak(3200.0, 0.9, 2.2, fs_);
                bank.sections[3].setLowpass(8200.0, 0.7071067811865476, fs_);
                bank.count = 4;
                break;
            case 2: // Crunch (Marshall)
                bank.sections[0].setHighpass(85.0, 0.7071067811865476, fs_);
                bank.sections[1].setPeak(1200.0, 0.9, 3.0, fs_);
                bank.sections[2].setLowpass(6200.0, 0.7071067811865476, fs_);
                bank.count = 3;
                break;
            default: // Flat (Direct)
                bank.count = 0;
                break;
        }
        bank.reset();
    }

    double fs_ = 48000.0;
    int channels_ = 2;
    double fadeStep_ = 0.001;
    double fadePosition_ = 1.0;
    double trimA_ = 0.0;
    double trimB_ = 0.0;
    int currentProfile_ = 0;
    bool crossfading_ = false;
    std::array<Bank, 2> bankA_ {};
    std::array<Bank, 2> bankB_ {};
};

} // namespace tenebrae
