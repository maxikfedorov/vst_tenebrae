// TENEBRAE - register-adaptive sidechain (header only).
//
// Two-contour detector calibrated in Iteration 3A:
//   * fast contour: 4 band energies (<65, 65-180, 180-650, >650 Hz), spectral
//     tilt at 350 Hz, 4-band SFM and rhythmic onset density;
//   * slow contour: anti-aliased decimation to ~6 kHz, 30 ms window, 4 ms hop
//     and YIN CMNDF for f0 + aperiodicity.
// It produces continuous smoothed weights and the musical action matrix. The
// class allocates only in prepare(); process() is real-time safe and publishes
// lock-free UI telemetry.
#pragma once

#include "fast_math.h"
#include "parameter_registry.h"
#include "zdf_svf.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <vector>

namespace tenebrae
{

struct RegisterControls
{
    double guard = 0.0;
    double clipScale = 1.0;
    double starveScale = 1.0;
    double coreBoost = 0.0;
    double leadBellCut = 0.0;
    double riffDrive = 1.0;
    double railBoost = 0.0;
    double leadTrim = 1.0;
    double f0Hz = 0.0;
};

struct RegisterTelemetry
{
    alignas(64) std::atomic<float> wSub {0.0f};
    alignas(64) std::atomic<float> wRiff {0.0f};
    alignas(64) std::atomic<float> wChord {0.0f};
    alignas(64) std::atomic<float> wLead {0.0f};
    alignas(64) std::atomic<float> f0Hz {0.0f};
    alignas(64) std::atomic<float> aperiodicity {1.0f};
    alignas(64) std::atomic<float> onsetRate {0.0f};
    alignas(64) std::atomic<float> rSub {0.0f};
    alignas(64) std::atomic<float> rLow {0.0f};
    alignas(64) std::atomic<float> rMid {0.0f};
    alignas(64) std::atomic<float> rHigh {0.0f};
    alignas(64) std::atomic<float> sfm {0.0f};
};

class RegisterBrain
{
public:
    void prepare(double sampleRate, int numChannels)
    {
        fs_ = sampleRate > 0.0 ? sampleRate : 48000.0;
        channels_ = std::clamp(numChannels, 1, 2);
        hopSamples_ = std::max(1, static_cast<int>(std::lround(0.008 * fs_)));
        blockSamples_ = std::max(1, static_cast<int>(std::lround(0.010 * fs_)));
        decim_ = std::max(1, static_cast<int>(std::lround(fs_ / 3000.0)));
        fsDec_ = fs_ / static_cast<double>(decim_);
        winDec_ = std::max(48, static_cast<int>(std::lround(0.030 * fsDec_)));
        winDec_ = std::min(winDec_, static_cast<int>(kRingSize) - 8);
        tauMin_ = std::max(2, static_cast<int>(std::lround(fsDec_ / 1000.0)));
        tauMax_ = std::min(static_cast<int>(std::lround(fsDec_ / 30.0)), winDec_ - 8);

        for (auto& ch : state_)
        {
            ch.lp65.setOnePoleLowpass(65.0, fs_);
            ch.lp180.setOnePoleLowpass(180.0, fs_);
            ch.lp650.setOnePoleLowpass(650.0, fs_);
            ch.lp4k.setOnePoleLowpass(std::min(4000.0, fs_ * 0.45), fs_);
            ch.lp350.setOnePoleLowpass(350.0, fs_);
            ch.aa.setOnePoleLowpass(std::min(0.45 * fsDec_, 2400.0), fs_);
            resetChannel(ch);
        }
        reset();
    }

    void reset() noexcept
    {
        for (auto& ch : state_)
            resetChannel(ch);
        primed_ = false;
        controls_ = RegisterControls{};
        wSub_ = wRiff_ = wChord_ = wLead_ = 0.25;
        telemetry_.wSub.store(0.25f, std::memory_order_relaxed);
        telemetry_.wRiff.store(0.25f, std::memory_order_relaxed);
        telemetry_.wChord.store(0.25f, std::memory_order_relaxed);
        telemetry_.wLead.store(0.25f, std::memory_order_relaxed);
        telemetry_.f0Hz.store(0.0f, std::memory_order_relaxed);
        telemetry_.aperiodicity.store(1.0f, std::memory_order_relaxed);
        telemetry_.onsetRate.store(0.0f, std::memory_order_relaxed);
    }

    void configure(const ParameterSnapshot& snapshot)
    {
        mode_ = snapshot.choice(Param::CORE_REGISTER);
        sens_ = static_cast<double>(snapshot[Param::ADV_REG_SENS]) / 100.0;
        ultralow_ = static_cast<double>(snapshot[Param::ADV_REG_ULTRALOW]) / 100.0;
        assist_ = static_cast<double>(snapshot[Param::ADV_REG_CHORD_ASSIST]) / 100.0;
        leadSmooth_ = static_cast<double>(snapshot[Param::ADV_REG_LEAD_SMOOTH]) / 100.0;
        attack_ = 1.0 - std::exp(-static_cast<double>(hopSamples_) /
                                 (std::max(1.0, static_cast<double>(snapshot[Param::ADV_REG_ATTACK_MS])) * 0.001 * fs_));
        release_ = 1.0 - std::exp(-static_cast<double>(hopSamples_) /
                                  (std::max(1.0, static_cast<double>(snapshot[Param::ADV_REG_RELEASE_MS])) * 0.001 * fs_));
        const double blankMs = std::max(2.0, static_cast<double>(snapshot[Param::ADV_REG_BLANK_MS]));
        blankFrames_ = std::max(1, static_cast<int>(std::lround((blankMs * 0.001 * fs_) / hopSamples_)));
    }

    void process(int channel, const float* in, int numSamples) noexcept
    {
        const int ch = std::clamp(channel, 0, channels_ - 1);
        auto& st = state_[static_cast<std::size_t>(ch)];
        for (int i = 0; i < numSamples; ++i)
        {
            const double x = static_cast<double>(in[i]);
            st.eTotal += x * x;

            st.sum65 += squared(st.lp65.process(x));
            st.sum180 += squared(st.lp180.process(x));
            st.sum650 += squared(st.lp650.process(x));
            st.sum4k += squared(st.lp4k.process(x));
            st.sum350 += squared(st.lp350.process(x));

            if (++st.hopCount >= hopSamples_)
            {
                updateHop(st);
                st.hopCount = 0;
                st.sum65 = st.sum180 = st.sum650 = st.sum4k = st.sum350 = st.eTotal = 0.0;
            }

            // Onset blocks (10 ms, non-overlapping).
            st.blockSum += x * x;
            if (++st.blockCount >= blockSamples_)
            {
                const double db = 10.0 * std::log10(st.blockSum / static_cast<double>(blockSamples_) + 1e-18);
                if (db > st.blockPeak - 25.0)
                    st.activeTime += 0.010;
                if (db > st.lastBlockDb + 4.0 && db > st.blockPeak - 25.0)
                    st.onsetCount += 1;
                st.lastBlockDb = db;
                st.blockPeak = std::max(db, st.blockPeak - 0.05); // slow peak decay
                st.blockSum = 0.0;
                st.blockCount = 0;
            }

            // Decimated YIN input.
            const double aa = st.aa.process(x);
            if (++st.decCount >= decim_)
            {
                st.decCount = 0;
                st.ring[static_cast<std::size_t>(st.ringWrite)] = aa;
                st.ringWrite = (st.ringWrite + 1) % static_cast<int>(kRingSize);
            }
        }
    }

    const RegisterControls& controls() const noexcept { return controls_; }
    const RegisterTelemetry& telemetry() const noexcept { return telemetry_; }

private:
    static constexpr std::size_t kRingSize = 4096;

    struct ChannelState
    {
        ZdfSvf lp65;
        ZdfSvf lp180;
        ZdfSvf lp650;
        ZdfSvf lp4k;
        ZdfSvf lp350;
        ZdfSvf aa;
        double sum65 = 0.0;
        double sum180 = 0.0;
        double sum650 = 0.0;
        double sum4k = 0.0;
        double sum350 = 0.0;
        double eTotal = 0.0;
        double blockSum = 0.0;
        double lastBlockDb = -120.0;
        double blockPeak = -120.0;
        double activeTime = 0.0;
        double onsetCount = 0.0;
        int hopCount = 0;
        int blockCount = 0;
        int decCount = 0;
        int ringWrite = 0;
        std::array<double, kRingSize> ring {};
        std::array<double, 25> f0History {};
        int hopTick = 0;
        double lastF0 = 0.0;
        double lastAper = 1.0;
        int f0Write = 0;
        bool weighted = false;
        double wSub = 0.25;
        double wRiff = 0.25;
        double wChord = 0.25;
        double wLead = 0.25;
    };

    static double squared(double v) noexcept { return v * v; }

    static void resetChannel(ChannelState& ch) noexcept
    {
        ch.lp65.reset();
        ch.lp180.reset();
        ch.lp650.reset();
        ch.lp4k.reset();
        ch.lp350.reset();
        ch.aa.reset();
        ch.sum65 = ch.sum180 = ch.sum650 = ch.sum4k = ch.sum350 = ch.eTotal = 0.0;
        ch.blockSum = 0.0;
        ch.lastBlockDb = -120.0;
        ch.blockPeak = -120.0;
        ch.activeTime = 0.0;
        ch.onsetCount = 0.0;
        ch.hopCount = 0;
        ch.blockCount = 0;
        ch.decCount = 0;
        ch.ringWrite = 0;
        ch.ring.fill(0.0);
        ch.f0History.fill(0.0);
        ch.f0Write = 0;
        ch.hopTick = 0;
        ch.lastF0 = 0.0;
        ch.lastAper = 1.0;
        ch.weighted = false;
        ch.wSub = ch.wRiff = ch.wChord = ch.wLead = 0.25;
    }

    double yin(const ChannelState& st, double& aperiodicity) noexcept
    {
        aperiodicity = 1.0;
        double frame[512] {};
        const int w = winDec_;
        if (w <= 0 || w > 512)
            return 0.0;
        for (int i = 0; i < w; ++i)
        {
            int idx = st.ringWrite - w + i;
            while (idx < 0)
                idx += static_cast<int>(kRingSize);
            frame[i] = st.ring[static_cast<std::size_t>(idx % static_cast<int>(kRingSize))];
        }
        const int span = tauMax_ - tauMin_ + 1;
        if (span <= 0)
            return 0.0;
        double d[512] {};
        double cmnd[512] {};
        double cumulative = 0.0;
        double best = 1.0;
        int bestTau = 0;
        for (int tau = 1; tau <= tauMax_; ++tau)
        {
            const int count = std::min(w, tauMax_ + 8);
            double diff = 0.0;
            const int lim = std::min(w - tau, count - tau);
            for (int j = 0; j < lim; ++j)
            {
                const double delta = frame[j] - frame[j + tau];
                diff += delta * delta;
            }
            d[tau] = diff;
            cumulative += diff;
            if (tau >= tauMin_)
                cmnd[tau] = (cumulative > 1e-18) ? diff * tau / cumulative : 1.0;
        }
        // YIN chooses the FIRST local minimum below 0.10; taking the global
        // minimum would lock onto a multiple of the period and report an
        // octave/sub-octave error.
        for (int tau = tauMin_ + 1; tau < tauMax_; ++tau)
        {
            if (cmnd[tau] < 0.10 && cmnd[tau] <= cmnd[tau - 1] && cmnd[tau] <= cmnd[tau + 1])
            {
                bestTau = tau;
                best = cmnd[tau];
                break;
            }
        }
        if (bestTau == 0)
        {
            for (int tau = tauMin_; tau <= tauMax_; ++tau)
            {
                if (cmnd[tau] < best)
                {
                    best = cmnd[tau];
                    bestTau = tau;
                }
            }
        }
        if (bestTau <= 0)
            return 0.0;
        aperiodicity = std::clamp(best, 0.0, 1.0);
        double tauEff = static_cast<double>(bestTau);
        if (bestTau > 1 && bestTau < tauMax_)
        {
            const double y0 = d[bestTau - 1];
            const double y1 = d[bestTau];
            const double y2 = d[bestTau + 1];
            const double denom = y0 - 2.0 * y1 + y2;
            if (std::fabs(denom) > 1e-18)
                tauEff += std::clamp(0.5 * (y0 - y2) / denom, -1.0, 1.0);
        }
        return fsDec_ / std::max(tauEff, 1e-3);
    }

    void updateHop(ChannelState& st) noexcept
    {
        const double hop = static_cast<double>(hopSamples_);
        const double e65 = st.sum65 / hop;
        const double e180 = st.sum180 / hop;
        const double e650 = st.sum650 / hop;
        const double e4k = st.sum4k / hop;
        const double et = st.eTotal / hop + 1e-18;
        const double totalBands = std::max(e4k, 1e-18);
        double rSub = std::clamp(e65 / totalBands, 0.0, 1.0);
        double rLow = std::clamp((e180 - e65) / totalBands, 0.0, 1.0);
        double rMid = std::clamp((e650 - e180) / totalBands, 0.0, 1.0);
        double rHigh = std::clamp((e4k - e650) / totalBands, 0.0, 1.0);
        const double sumR = rSub + rLow + rMid + rHigh + 1e-18;
        rSub /= sumR;
        rLow /= sumR;
        rMid /= sumR;
        rHigh /= sumR;

        const double b0 = std::max(e65, 1e-18);
        const double b1 = std::max(e180 - e65, 1e-18);
        const double b2 = std::max(e650 - e180, 1e-18);
        const double b3 = std::max(e4k - e650, 1e-18);
        const double geo = std::exp(0.25 * (std::log(b0) + std::log(b1) + std::log(b2) + std::log(b3)));
        const double arith = 0.25 * (b0 + b1 + b2 + b3) + 1e-18;
        const double sfm = std::clamp(geo / arith, 0.0, 1.0);

        double aper = st.lastAper;
        double f0min = st.lastF0;
        if ((st.hopTick & 3) == 0)
        {
            double f0 = yin(st, aper);
            if (f0 < 25.0)
                f0 = 0.0;
            // Weak-fundamental live DI: the lowest strong partial can sit an
            // octave above the written note. Only the low register is corrected.
            if (f0 >= 60.0 && f0 < 160.0 && rSub < 0.12)
                f0 *= 0.5;
            st.f0History[static_cast<std::size_t>(st.f0Write)] = f0;
            st.f0Write = (st.f0Write + 1) % static_cast<int>(st.f0History.size());
            double fmin = 1e9;
            for (double v : st.f0History)
                if (v > 0.0 && v < fmin)
                    fmin = v;
            if (fmin > 1e8)
                fmin = f0;
            st.lastF0 = fmin;
            st.lastAper = aper;
            f0min = fmin;
        }
        ++st.hopTick;

        const double periodicity = std::clamp(1.0 - aper, 0.0, 1.0);
        const double per = std::clamp(0.75 * periodicity + 0.25 * (1.0 - sfm), 0.0, 1.0);

        const double onsetRate = (st.activeTime > 0.5) ? st.onsetCount / st.activeTime : 0.0;
        const double rhythm = std::clamp(onsetRate / 18.0, 0.0, 1.5);
        const double palmGate = std::clamp(1.0 - 2.0 * rSub, 0.0, 1.0);
        const double palm = std::max(0.0, rhythm - 1.0) * palmGate;

        double zSub = 4.0 * rSub - 2.0 * per + 2.5 * std::clamp((58.0 - f0min) / 20.0, 0.0, 1.0);
        double zRiff = 4.0 * rLow + 2.0 * rSub - 0.3 * sfm + 3.5 * rhythm + 20.0 * palm;
        double zChord = 5.0 * (1.0 - per) + 1.0 * sfm + 3.0 * rMid + 4.0 * rLow -
                        4.0 * std::max(rHigh - 0.12, 0.0) - 8.0 * std::max(rHigh - 0.30, 0.0) -
                        1.2 * rhythm - 20.0 * palm - 4.0 * std::max(rHigh - 0.20, 0.0);
        const double zLead = 4.0 * rHigh + 2.0 * per - rSub - 2.0 * rLow -
                             2.0 * std::clamp((100.0 - f0min) / 50.0, 0.0, 1.0) +
                             4.0 * std::max(rHigh - 0.20, 0.0);
        if (mode_ == 2)
            zChord += 3.0 * assist_;

        const double scale = 0.9 * sens_;
        const double z[4] = {zSub * scale, zRiff * scale, zChord * scale, zLead * scale};
        const double zmax = *std::max_element(z, z + 4);
        double e[4];
        double sum = 0.0;
        for (int i = 0; i < 4; ++i)
        {
            e[i] = std::exp(z[i] - zmax);
            sum += e[i];
        }
        double target[4];
        for (int i = 0; i < 4; ++i)
            target[i] = e[i] / std::max(sum, 1e-18);

        // Pick-transient blanking freezes the weights for a few hop frames.
        const double hopDb = 10.0 * std::log10(st.eTotal / hop + 1e-18);
        if (hopDb > st.lastBlockDb + 6.0)
            blankLeft_ = blankFrames_;
        if (blankLeft_ > 0)
        {
            target[0] = st.wSub;
            target[1] = st.wRiff;
            target[2] = st.wChord;
            target[3] = st.wLead;
            --blankLeft_;
        }
        st.lastBlockDb = 0.5 * st.lastBlockDb + 0.5 * hopDb;

        const double coeff[4] = {
            target[0] > st.wSub ? attack_ : release_, target[1] > st.wRiff ? attack_ : release_,
            target[2] > st.wChord ? attack_ : release_, target[3] > st.wLead ? attack_ : release_};
        st.wSub += coeff[0] * (target[0] - st.wSub);
        st.wRiff += coeff[1] * (target[1] - st.wRiff);
        st.wChord += coeff[2] * (target[2] - st.wChord);
        st.wLead += coeff[3] * (target[3] - st.wLead);
        st.weighted = true;

        const double chordGain = mode_ == 0 ? 0.0 : 1.0;
        controls_.guard = chordGain * ultralow_ * st.wSub;
        controls_.clipScale = chordGain > 0.0 ? std::clamp(1.0 - 0.72 * assist_ * st.wChord, 0.15, 1.0) : 1.0;
        controls_.starveScale = chordGain > 0.0
                                    ? std::clamp((1.0 - 0.75 * assist_ * st.wChord) * (1.0 - 0.85 * leadSmooth_ * st.wLead),
                                                 0.05, 1.0)
                                    : 1.0;
        controls_.coreBoost = chordGain > 0.0 ? std::min(0.32 * assist_ * st.wChord, 0.25) : 0.0;
        controls_.leadBellCut = chordGain > 0.0 ? 6.0 * leadSmooth_ * st.wLead : 0.0;
        controls_.riffDrive = chordGain > 0.0 ? 1.0 + 0.15 * st.wRiff : 1.0;
        controls_.railBoost = chordGain > 0.0 ? 0.30 * leadSmooth_ * st.wLead : 0.0;
        controls_.leadTrim = chordGain > 0.0 ? std::clamp(1.0 - 0.25 * leadSmooth_ * st.wLead, 0.5, 1.0) : 1.0;
        controls_.f0Hz = f0min;

        telemetry_.wSub.store(static_cast<float>(st.wSub), std::memory_order_relaxed);
        telemetry_.wRiff.store(static_cast<float>(st.wRiff), std::memory_order_relaxed);
        telemetry_.wChord.store(static_cast<float>(st.wChord), std::memory_order_relaxed);
        telemetry_.wLead.store(static_cast<float>(st.wLead), std::memory_order_relaxed);
        telemetry_.f0Hz.store(static_cast<float>(f0min), std::memory_order_relaxed);
        telemetry_.aperiodicity.store(static_cast<float>(1.0 - per), std::memory_order_relaxed);
        telemetry_.onsetRate.store(static_cast<float>(onsetRate), std::memory_order_relaxed);
        telemetry_.rSub.store(static_cast<float>(rSub), std::memory_order_relaxed);
        telemetry_.rLow.store(static_cast<float>(rLow), std::memory_order_relaxed);
        telemetry_.rMid.store(static_cast<float>(rMid), std::memory_order_relaxed);
        telemetry_.rHigh.store(static_cast<float>(rHigh), std::memory_order_relaxed);
        telemetry_.sfm.store(static_cast<float>(sfm), std::memory_order_relaxed);
    }

    double fs_ = 48000.0;
    double fsDec_ = 6000.0;
    int channels_ = 1;
    int hopSamples_ = 192;
    int blockSamples_ = 480;
    int decim_ = 8;
    int winDec_ = 180;
    int tauMin_ = 6;
    int tauMax_ = 200;
    int blankFrames_ = 2;
    int blankLeft_ = 0;
    int mode_ = 1;
    double sens_ = 0.6;
    double ultralow_ = 0.7;
    double assist_ = 0.6;
    double leadSmooth_ = 0.6;
    double attack_ = 0.3;
    double release_ = 0.03;
    bool primed_ = false;
    double wSub_ = 0.25;
    double wRiff_ = 0.25;
    double wChord_ = 0.25;
    double wLead_ = 0.25;
    RegisterControls controls_ {};
    RegisterTelemetry telemetry_ {};
    std::array<ChannelState, 2> state_ {};
};

} // namespace tenebrae
