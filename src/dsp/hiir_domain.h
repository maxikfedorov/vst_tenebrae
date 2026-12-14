// TENEBRAE - single shared HIIR 2x/4x oversampling domain (header only).
//
// Iteration 3C: every non-linear stage runs inside one shared oversampled
// mixing domain per channel. Linear pre-filters stay at the base rate, so the
// OS domain only carries the clipper / synth-fuzz cores, the stack routing,
// the transient ducking, the shared glue and the global SYS_MIX. One shared
// down-sampler returns the mixed wet signal to the base rate.
//
// ``streams`` are only the pre-filtered pole inputs (dry, CLANK, BOIL); they
// all feed the same mixing buffer and the same down-sampler, so there is never
// a second independent oversampling domain that could rounded-differ from the
// first one.
#pragma once

#include "Downsampler2xSse.h"
#include "PolyphaseIir2Designer.h"
#include "Upsampler2xSse.h"

#include <algorithm>
#include <cstddef>
#include <memory>
#include <vector>

namespace tenebrae
{

class HiirDomain
{
public:
    static constexpr int kCoefs = 8;
    static constexpr double kTransition = 0.10;

    void prepare(int maxBlockSize, int numChannels, int streams)
    {
        maxBlock_ = std::max(1, maxBlockSize);
        channels_ = std::clamp(numChannels, 1, 2);
        streams_ = std::clamp(streams, 1, 4);
        double coefs[kCoefs];
        hiir::PolyphaseIir2Designer::compute_coefs_spec_order_tbw(coefs, kCoefs, kTransition);
        ups_.clear();
        downs_.clear();
        for (int stream = 0; stream < streams_; ++stream)
        {
            for (int ch = 0; ch < channels_; ++ch)
            {
                for (int stage = 0; stage < 2; ++stage)
                {
                    auto up = std::make_unique<hiir::Upsampler2xSse<kCoefs>>();
                    up->set_coefs(coefs);
                    up->clear_buffers();
                    ups_.push_back(std::move(up));
                }
            }
        }
        for (int ch = 0; ch < channels_; ++ch)
        {
            for (int stage = 0; stage < 2; ++stage)
            {
                auto down = std::make_unique<hiir::Downsampler2xSse<kCoefs>>();
                down->set_coefs(coefs);
                down->clear_buffers();
                downs_.push_back(std::move(down));
            }
        }
        scratch_.assign(static_cast<std::size_t>(maxBlock_) * 4u, 0.0f);
    }

    void reset()
    {
        for (auto& up : ups_)
            up->clear_buffers();
        for (auto& down : downs_)
            down->clear_buffers();
        std::fill(scratch_.begin(), scratch_.end(), 0.0f);
    }

    void setFactor(int factor) noexcept { factor_ = (factor == 2) ? 2 : 4; }
    int factor() const noexcept { return factor_; }

    // Up-sample ``n`` base-rate samples of one stream into ``n*factor``.
    void up(int stream, int channel, const float* in, int n, float* out) noexcept
    {
        const std::size_t base =
            (static_cast<std::size_t>(std::clamp(stream, 0, streams_ - 1)) * static_cast<std::size_t>(channels_) +
             static_cast<std::size_t>(std::clamp(channel, 0, channels_ - 1))) *
            2u;
        if (factor_ == 2)
        {
            ups_[base]->process_block(out, in, n);
        }
        else
        {
            ups_[base]->process_block(scratch_.data(), in, n);
            ups_[base + 1]->process_block(out, scratch_.data(), n * 2);
        }
    }

    // Down-sample ``n*factor`` oversampled samples back to ``n`` base samples.
    void down(int channel, const float* in, int n, float* out) noexcept
    {
        const std::size_t base = static_cast<std::size_t>(std::clamp(channel, 0, channels_ - 1)) * 2u;
        if (factor_ == 2)
        {
            downs_[base]->process_block(out, in, n);
        }
        else
        {
            downs_[base]->process_block(scratch_.data(), in, n * 2);
            downs_[base + 1]->process_block(out, scratch_.data(), n);
        }
    }

private:
    int maxBlock_ = 512;
    int channels_ = 2;
    int streams_ = 1;
    int factor_ = 4;
    std::vector<std::unique_ptr<hiir::Upsampler2xSse<kCoefs>>> ups_;
    std::vector<std::unique_ptr<hiir::Downsampler2xSse<kCoefs>>> downs_;
    std::vector<float> scratch_;
};

} // namespace tenebrae
