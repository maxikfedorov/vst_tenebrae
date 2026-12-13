// TENEBRAE - zero-delay-feedback state variable filters (header only).
//
// All state and coefficients are double. The low/high/band outputs use the
// Cytomic TPT/ZDF SVF topology (topology preserving transform, prewarped), the
// bell/shelf sections use the RBJ cookbook coefficients (the exact form the
// 2A calibration reference uses through scipy), and the one-pole sections use
// the TPT one-pole. This keeps the C++ magnitude response within 0.05 dB of
// the Python prototype while every state update stays numerically safe under
// per-block coefficient modulation.
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>

namespace tenebrae
{

namespace detail
{
inline constexpr double kPi = 3.14159265358979323846;

inline double clampFrequency(double fc, double fs) noexcept
{
    return std::clamp(fc, 5.0, std::max(5.0, fs * 0.49));
}

inline double dbToLinear(double db) noexcept { return std::pow(10.0, db / 20.0); }
} // namespace detail

// Generic ZDF filter with a single double-precision state.
class ZdfSvf
{
public:
    enum class Kind
    {
        TptLowpass,
        TptHighpass,
        TptBandpass,
        Biquad,
        OnePoleLowpass,
        OnePoleHighpass
    };

    void reset() noexcept
    {
        ic1_ = 0.0;
        ic2_ = 0.0;
        s_ = 0.0;
        z1_ = 0.0;
        z2_ = 0.0;
    }

    void setLowpass(double fc, double q, double fs) noexcept
    {
        setTpt(fc, q, fs);
        kind_ = Kind::TptLowpass;
    }

    void setHighpass(double fc, double q, double fs) noexcept
    {
        setTpt(fc, q, fs);
        kind_ = Kind::TptHighpass;
    }

    void setBandpass(double fc, double q, double fs) noexcept
    {
        setTpt(fc, q, fs);
        kind_ = Kind::TptBandpass;
    }

    // RBJ peaking EQ. Matches scipy.signal.tf2sos(peaking) from the reference.
    void setPeak(double fc, double q, double gainDb, double fs) noexcept
    {
        const double aGain = std::pow(10.0, gainDb / 40.0);
        const double w0 = 2.0 * detail::kPi * detail::clampFrequency(fc, fs) / fs;
        const double alpha = std::sin(w0) / (2.0 * std::max(q, 1e-3));
        const double cw = std::cos(w0);
        const double b0 = 1.0 + alpha * aGain;
        const double b1 = -2.0 * cw;
        const double b2 = 1.0 - alpha * aGain;
        const double a0 = 1.0 + alpha / aGain;
        const double a1 = -2.0 * cw;
        const double a2 = 1.0 - alpha / aGain;
        setBiquad(b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0);
    }

    // RBJ low shelf with slope S = 1 (identical to the 2A prototype).
    void setLowShelf(double fc, double gainDb, double fs) noexcept
    {
        const double aGain = std::pow(10.0, gainDb / 40.0);
        const double w0 = 2.0 * detail::kPi * detail::clampFrequency(fc, fs) / fs;
        const double alpha = std::sin(w0) / 2.0 * std::sqrt(2.0);
        const double cw = std::cos(w0);
        const double twoSqrtAAlpha = 2.0 * std::sqrt(aGain) * alpha;
        const double b0 = aGain * ((aGain + 1.0) - (aGain - 1.0) * cw + twoSqrtAAlpha);
        const double b1 = 2.0 * aGain * ((aGain - 1.0) - (aGain + 1.0) * cw);
        const double b2 = aGain * ((aGain + 1.0) - (aGain - 1.0) * cw - twoSqrtAAlpha);
        const double a0 = (aGain + 1.0) + (aGain - 1.0) * cw + twoSqrtAAlpha;
        const double a1 = -2.0 * ((aGain - 1.0) + (aGain + 1.0) * cw);
        const double a2 = (aGain + 1.0) + (aGain - 1.0) * cw - twoSqrtAAlpha;
        setBiquad(b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0);
    }

    void setHighShelf(double fc, double gainDb, double fs) noexcept
    {
        const double aGain = std::pow(10.0, gainDb / 40.0);
        const double w0 = 2.0 * detail::kPi * detail::clampFrequency(fc, fs) / fs;
        const double alpha = std::sin(w0) / 2.0 * std::sqrt(2.0);
        const double cw = std::cos(w0);
        const double twoSqrtAAlpha = 2.0 * std::sqrt(aGain) * alpha;
        const double b0 = aGain * ((aGain + 1.0) + (aGain - 1.0) * cw + twoSqrtAAlpha);
        const double b1 = -2.0 * aGain * ((aGain - 1.0) + (aGain + 1.0) * cw);
        const double b2 = aGain * ((aGain + 1.0) + (aGain - 1.0) * cw - twoSqrtAAlpha);
        const double a0 = (aGain + 1.0) - (aGain - 1.0) * cw + twoSqrtAAlpha;
        const double a1 = 2.0 * ((aGain - 1.0) - (aGain + 1.0) * cw);
        const double a2 = (aGain + 1.0) - (aGain - 1.0) * cw - twoSqrtAAlpha;
        setBiquad(b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0);
    }

    void setOnePoleLowpass(double fc, double fs) noexcept
    {
        const double g = std::tan(detail::kPi * detail::clampFrequency(fc, fs) / fs);
        g1_ = g / (1.0 + g);
        kind_ = Kind::OnePoleLowpass;
    }

    void setOnePoleHighpass(double fc, double fs) noexcept
    {
        const double g = std::tan(detail::kPi * detail::clampFrequency(fc, fs) / fs);
        g1_ = g / (1.0 + g);
        kind_ = Kind::OnePoleHighpass;
    }

    double process(double x) noexcept
    {
        switch (kind_)
        {
            case Kind::Biquad:
                return processBiquad(x);
            case Kind::OnePoleLowpass:
            case Kind::OnePoleHighpass:
                return processOnePole(x);
            case Kind::TptLowpass:
            case Kind::TptHighpass:
            case Kind::TptBandpass:
            default:
                return processTpt(x);
        }
    }

    double processLow(double x) noexcept { return processTpt(x, Output::Low); }
    double processHigh(double x) noexcept { return processTpt(x, Output::High); }
    double processBand(double x) noexcept { return processTpt(x, Output::Band); }

private:
    enum class Output
    {
        Low,
        High,
        Band
    };

    void setTpt(double fc, double q, double fs) noexcept
    {
        const double g = std::tan(detail::kPi * detail::clampFrequency(fc, fs) / fs);
        const double k = 1.0 / std::max(q, 1e-3);
        a1_ = 1.0 / (1.0 + g * (g + k));
        a2_ = g * a1_;
        a3_ = g * a2_;
        k_ = k;
    }

    void setBiquad(double b0, double b1, double b2, double a1, double a2) noexcept
    {
        b0_ = b0;
        b1_ = b1;
        b2_ = b2;
        a1d_ = a1;
        a2d_ = a2;
        kind_ = Kind::Biquad;
    }

    double processTpt(double x) noexcept
    {
        return processTpt(x, outputForKind());
    }

    Output outputForKind() const noexcept
    {
        switch (kind_)
        {
            case Kind::TptHighpass:
                return Output::High;
            case Kind::TptBandpass:
                return Output::Band;
            default:
                return Output::Low;
        }
    }

    double processTpt(double x, Output output) noexcept
    {
        const double v3 = x - ic2_;
        const double v1 = a1_ * ic1_ + a2_ * v3;
        const double v2 = ic2_ + a2_ * ic1_ + a3_ * v3;
        ic1_ = 2.0 * v1 - ic1_;
        ic2_ = 2.0 * v2 - ic2_;
        if (output == Output::Band)
            return v1;
        if (output == Output::High)
            return x - k_ * v1 - v2;
        return v2;
    }

    double processBiquad(double x) noexcept
    {
        const double y = b0_ * x + z1_;
        z1_ = b1_ * x - a1d_ * y + z2_;
        z2_ = b2_ * x - a2d_ * y;
        return y;
    }

    double processOnePole(double x) noexcept
    {
        const double v = (x - s_) * g1_;
        const double low = v + s_;
        s_ = low + v;
        return (kind_ == Kind::OnePoleHighpass) ? (x - low) : low;
    }

    Kind kind_ = Kind::TptLowpass;

    // TPT SVF state and coefficients.
    double a1_ = 0.0;
    double a2_ = 0.0;
    double a3_ = 0.0;
    double k_ = 1.0;
    double ic1_ = 0.0;
    double ic2_ = 0.0;

    // One-pole state.
    double g1_ = 0.0;
    double s_ = 0.0;

    // Biquad (DF2T) state and coefficients.
    double b0_ = 1.0;
    double b1_ = 0.0;
    double b2_ = 0.0;
    double a1d_ = 0.0;
    double a2d_ = 0.0;
    double z1_ = 0.0;
    double z2_ = 0.0;
};

// Minimum-phase pole/zero biquad for the De-Humbucker pickup resonance.
// Replicates scipy.signal.bilinear(num, den, fs) after prewarping fp/fz.
class BiquadPoleZero
{
public:
    void reset() noexcept
    {
        z1_ = 0.0;
        z2_ = 0.0;
    }

    void set(double fp, double qp, double fz, double qz, double fs) noexcept
    {
        fp = detail::clampFrequency(fp, fs);
        fz = detail::clampFrequency(fz, fs);
        qp = std::max(qp, 1e-3);
        qz = std::max(qz, 1e-3);

        const double wp = 2.0 * fs * std::tan(detail::kPi * fp / fs);
        const double wz = 2.0 * fs * std::tan(detail::kPi * fz / fs);
        const double gain = (wp * wp) / (wz * wz);

        // Analog polynomials, descending powers of s.
        const double n0 = gain;
        const double n1 = gain * wz / qz;
        const double n2 = gain * wz * wz;
        const double d0 = 1.0;
        const double d1 = wp / qp;
        const double d2 = wp * wp;

        const double k = 2.0 * fs;
        const double k2 = k * k;

        const double b0 = n0 * k2 + n1 * k + n2;
        const double b1 = -2.0 * n0 * k2 + 2.0 * n2;
        const double b2 = n0 * k2 - n1 * k + n2;
        const double a0 = d0 * k2 + d1 * k + d2;
        const double a1 = -2.0 * d0 * k2 + 2.0 * d2;
        const double a2 = d0 * k2 - d1 * k + d2;

        b0_ = b0 / a0;
        b1_ = b1 / a0;
        b2_ = b2 / a0;
        a1_ = a1 / a0;
        a2_ = a2 / a0;
    }

    double process(double x) noexcept
    {
        const double y = b0_ * x + z1_;
        z1_ = b1_ * x - a1_ * y + z2_;
        z2_ = b2_ * x - a2_ * y;
        return y;
    }

private:
    double b0_ = 1.0;
    double b1_ = 0.0;
    double b2_ = 0.0;
    double a1_ = 0.0;
    double a2_ = 0.0;
    double z1_ = 0.0;
    double z2_ = 0.0;
};

} // namespace tenebrae
