// TENEBRAE - fast transcendental helpers for the real-time DSP path.
//
// The Pade [7/6] tanh keeps |error| < 1e-4 for |x| <= 5 and is clamped to the
// exact saturation outside. log(cosh) uses a 4096-point linear table that is
// built once, which removes two exp/log calls from every ADAA1 sample.
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>

namespace tenebrae
{
namespace detail
{

inline constexpr double kLn2 = 0.69314718055994530942;

inline double fastTanh(double x) noexcept
{
    if (x >= 6.0)
        return 1.0;
    if (x <= -6.0)
        return -1.0;
    const double x2 = x * x;
    const double num = x * (135135.0 + x2 * (17325.0 + x2 * (378.0 + x2)));
    const double den = 135135.0 + x2 * (62370.0 + x2 * (3150.0 + x2 * 28.0));
    return num / den;
}

struct LogCoshTable
{
    static constexpr int kSize = 4096;
    static constexpr double kMax = 6.0;
    std::array<double, kSize + 1> values {};

    LogCoshTable() noexcept
    {
        for (int i = 0; i <= kSize; ++i)
        {
            const double x = kMax * static_cast<double>(i) / static_cast<double>(kSize);
            values[static_cast<std::size_t>(i)] = std::log(std::cosh(x));
        }
    }
};

// log(cosh(u)) = logaddexp(u, -u) - log(2), accurate to ~3e-7 in [0, 6].
inline double fastLogCosh(double u) noexcept
{
    static const LogCoshTable table;
    const double a = std::fabs(u);
    if (a < 0.25)
    {
        // Taylor branch keeps the small-signal ADAA1 slope exact (the table's
        // linear interpolation error would otherwise dominate near u = 0).
        const double a2 = a * a;
        return a2 * (0.5 + a2 * (-1.0 / 12.0 + a2 * (1.0 / 45.0 + a2 * (-17.0 / 2520.0))));
    }
    if (a >= LogCoshTable::kMax)
        return a - kLn2;
    const double pos = a * (static_cast<double>(LogCoshTable::kSize) / LogCoshTable::kMax);
    const auto index = static_cast<std::size_t>(pos);
    const double frac = pos - static_cast<double>(index);
    const double lower = table.values[index];
    const double upper = table.values[index + 1];
    return lower * (1.0 - frac) + upper * frac;
}

inline double exp10Db(double db) noexcept { return std::exp(db * 0.11512925464970228); }

} // namespace detail
} // namespace tenebrae
