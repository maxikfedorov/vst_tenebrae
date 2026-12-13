// TENEBRAE - per-sample parameter smoothing (header only).
#pragma once

#include <cmath>

namespace tenebrae
{

// One-pole parameter ramp that must be advanced once per audio sample. It is
// deliberately tiny: no allocation, no branching in the hot path.
class ParamSmoother
{
public:
    void prepare(double sampleRate, double timeMs) noexcept
    {
        const double tau = std::max(timeMs, 0.1) * 0.001;
        coeff_ = 1.0 - std::exp(-1.0 / (tau * sampleRate));
    }

    void reset(double value) noexcept
    {
        current_ = value;
        target_ = value;
    }

    void setTarget(double value) noexcept { target_ = value; }

    double next() noexcept
    {
        current_ += coeff_ * (target_ - current_);
        return current_;
    }

    double current() const noexcept { return current_; }
    double target() const noexcept { return target_; }

private:
    double current_ = 0.0;
    double target_ = 0.0;
    double coeff_ = 0.1;
};

} // namespace tenebrae
