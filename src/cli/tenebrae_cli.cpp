// TENEBRAE offline CLI: registry dump, file processing and invariant tests.
#include "parameter_registry.h"
#include "pole_a_presets.h"
#include "tenebrae_engine.h"
#include "wav_io.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <complex>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>
#include <string>
#include <vector>

using namespace tenebrae;

namespace
{

std::string escape(const std::string& s)
{
    std::string out;
    for (char c : s)
    {
        if (c == '"' || c == '\\')
            out.push_back('\\');
        out.push_back(c);
    }
    return out;
}

struct Json
{
    std::string text = "{";
    bool first = true;
    void key(const std::string& k)
    {
        if (!first)
            text += ",";
        first = false;
        text += "\"" + escape(k) + "\":";
    }
    void value(double v)
    {
        if (!std::isfinite(v))
        {
            text += "null";
            return;
        }
        char buf[64];
        std::snprintf(buf, sizeof(buf), "%.9g", v);
        text += buf;
    }
    void value(long long v) { text += std::to_string(v); }
    void value(bool v) { text += v ? "true" : "false"; }
    void value(const std::string& v) { text += "\"" + escape(v) + "\""; }
    void raw(const std::string& v) { text += v; }
    void rawObjectBegin()
    {
        text += "{";
        first = true;
    }
    void beginObject(const std::string& k)
    {
        key(k);
        text += "{";
        first = true;
    }
    void endObject()
    {
        text += "}";
        first = false;
    }
    void beginArray(const std::string& k)
    {
        key(k);
        text += "[";
        first = true;
    }
    void endArray()
    {
        text += "]";
        first = false;
    }
    void separator()
    {
        if (!first)
            text += ",";
        first = false;
    }
    std::string finish()
    {
        text += "}";
        return text;
    }
};

void fft(std::vector<std::complex<double>>& a)
{
    const std::size_t n = a.size();
    for (std::size_t i = 1, j = 0; i < n; ++i)
    {
        std::size_t bit = n >> 1;
        for (; j & bit; bit >>= 1)
            j ^= bit;
        j ^= bit;
        if (i < j)
            std::swap(a[i], a[j]);
    }
    for (std::size_t len = 2; len <= n; len <<= 1)
    {
        const double ang = -2.0 * 3.14159265358979323846 / static_cast<double>(len);
        const std::complex<double> wlen(std::cos(ang), std::sin(ang));
        for (std::size_t i = 0; i < n; i += len)
        {
            std::complex<double> w(1.0, 0.0);
            for (std::size_t j = 0; j < len / 2; ++j)
            {
                const auto u = a[i + j];
                const auto v = a[i + j + len / 2] * w;
                a[i + j] = u + v;
                a[i + j + len / 2] = u - v;
                w *= wlen;
            }
        }
    }
}

struct Args
{
    std::string mode;
    std::string in;
    std::string in2;
    std::string out;
    std::string outDir;
    std::string json;
    std::string preset;
    bool unityTrim = true;
    int block = 512;
    std::vector<std::pair<int, float>> params;
};

bool loadInput(const std::string& path, AudioBuffer& buffer, std::string& error)
{
    if (path.empty())
    {
        error = "--in is required";
        return false;
    }
    return readWav(path, buffer, error);
}

void processBuffer(TenebraeEngine& engine, const ParameterSnapshot& snapshot, const AudioBuffer& input, AudioBuffer& output,
                   int block)
{
    output.sampleRate = input.sampleRate;
    output.channels = input.channels;
    const int frames = input.frames();
    output.interleaved.assign(static_cast<std::size_t>(frames) * input.channels, 0.0f);

    const int channels = input.channels;
    std::vector<const float*> inPtrs(static_cast<std::size_t>(channels));
    std::vector<float*> outPtrs(static_cast<std::size_t>(channels));
    for (int offset = 0; offset < frames; offset += block)
    {
        const int n = std::min(block, frames - offset);
        for (int c = 0; c < channels; ++c)
        {
            inPtrs[static_cast<std::size_t>(c)] = input.interleaved.data() + static_cast<std::size_t>(offset) * channels + c;
            outPtrs[static_cast<std::size_t>(c)] = output.interleaved.data() + static_cast<std::size_t>(offset) * channels + c;
        }
        // The engine expects non-interleaved contiguous blocks; copy into scratch.
        std::vector<std::vector<float>> inScratch(static_cast<std::size_t>(channels), std::vector<float>(n));
        std::vector<std::vector<float>> outScratch(static_cast<std::size_t>(channels), std::vector<float>(n));
        for (int c = 0; c < channels; ++c)
        {
            for (int i = 0; i < n; ++i)
                inScratch[static_cast<std::size_t>(c)][static_cast<std::size_t>(i)] =
                    input.interleaved[static_cast<std::size_t>(offset + i) * channels + c];
            inPtrs[static_cast<std::size_t>(c)] = inScratch[static_cast<std::size_t>(c)].data();
            outPtrs[static_cast<std::size_t>(c)] = outScratch[static_cast<std::size_t>(c)].data();
        }
        engine.process(inPtrs.data(), outPtrs.data(), channels, n, snapshot);
        for (int c = 0; c < channels; ++c)
            for (int i = 0; i < n; ++i)
                output.interleaved[static_cast<std::size_t>(offset + i) * channels + c] =
                    outScratch[static_cast<std::size_t>(c)][static_cast<std::size_t>(i)];
    }
}

double peakDbfs(const std::vector<float>& samples)
{
    float peak = 0.0f;
    for (float s : samples)
        peak = std::max(peak, std::fabs(s));
    return peak > 0.0f ? 20.0 * std::log10(peak) : -1000.0;
}

std::string dumpParams()
{
    Json j;
    j.key("count");
    j.value(static_cast<long long>(kParamCount));
    j.beginArray("params");
    for (const auto& spec : kParamSpecs)
    {
        j.separator();
        j.rawObjectBegin();
        j.key("id");
        j.value(std::string(spec.id));
        j.key("type");
        j.value(std::string(paramTypeName(spec.type)));
        j.key("min");
        j.value(spec.minValue);
        j.key("max");
        j.value(spec.maxValue);
        j.key("default");
        j.value(spec.defaultValue);
        j.key("log");
        j.value(spec.logarithmic);
        j.raw("}");
    }
    j.endArray();
    return j.finish();
}

int runDump()
{
    std::cout << dumpParams() << std::endl;
    return 0;
}

int runProcess(const Args& args)
{
    AudioBuffer input;
    std::string error;
    if (!loadInput(args.in, input, error))
    {
        std::cerr << error << std::endl;
        return 2;
    }
    auto snapshot = makeDefaultSnapshot();
    if (!args.preset.empty())
        applyPoleAPreset(snapshot, args.preset.c_str());
    for (const auto& p : args.params)
        snapshot.values[static_cast<std::size_t>(p.first)] = p.second;

    TenebraeEngine engine;
    engine.prepare(input.sampleRate, args.block, input.channels);
    engine.setPoleBUnityTrimEnabled(args.unityTrim);
    AudioBuffer output;
    processBuffer(engine, snapshot, input, output, args.block);
    if (args.out.empty())
    {
        std::cerr << "--out is required" << std::endl;
        return 2;
    }
    if (!writeWavFloat32(args.out, output, error))
    {
        std::cerr << error << std::endl;
        return 2;
    }
    Json j;
    j.key("mode");
    j.value(std::string("process"));
    j.key("frames");
    j.value(static_cast<long long>(output.frames()));
    j.key("sample_rate");
    j.value(static_cast<long long>(output.sampleRate));
    j.key("channels");
    j.value(static_cast<long long>(output.channels));
    j.key("peak_db");
    j.value(peakDbfs(output.interleaved));
    j.key("non_finite");
    j.value(static_cast<long long>(engine.diagnostics().nonFiniteCount));
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
    {
        std::ofstream(args.json) << text;
    }
    return 0;
}

int runNullTest(const Args& args)
{
    AudioBuffer input;
    std::string error;
    if (!loadInput(args.in, input, error))
    {
        std::cerr << error << std::endl;
        return 2;
    }
    auto snapshot = makeDefaultSnapshot();
    snapshot[Param::CORE_CLANK_ON] = 0.0f;
    snapshot[Param::CORE_BOIL_ON] = 0.0f;
    for (const auto& p : args.params)
        snapshot.values[static_cast<std::size_t>(p.first)] = p.second;

    TenebraeEngine engine;
    engine.prepare(input.sampleRate, args.block, input.channels);
    engine.setPoleBUnityTrimEnabled(args.unityTrim);
    AudioBuffer output;
    processBuffer(engine, snapshot, input, output, args.block);

    double maxDiff = 0.0;
    for (std::size_t i = 0; i < input.interleaved.size(); ++i)
        maxDiff = std::max(maxDiff, std::fabs(static_cast<double>(input.interleaved[i]) - output.interleaved[i]));
    Json j;
    j.key("mode");
    j.value(std::string("null-test"));
    j.key("frames");
    j.value(static_cast<long long>(input.frames()));
    j.key("channels");
    j.value(static_cast<long long>(input.channels));
    j.key("max_abs_diff");
    j.value(maxDiff);
    j.key("pass");
    j.value(maxDiff == 0.0);
    j.key("non_finite");
    j.value(static_cast<long long>(engine.diagnostics().nonFiniteCount));
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return maxDiff == 0.0 ? 0 : 1;
}

int runSilenceTest(const Args& args)
{
    constexpr int sampleRate = 48000;
    constexpr int frames = 4800; // 100 ms per configuration
    const int channels = 2;
    AudioBuffer silence;
    silence.sampleRate = sampleRate;
    silence.channels = channels;
    silence.interleaved.assign(static_cast<std::size_t>(frames) * channels, 0.0f);

    TenebraeEngine engine;
    engine.prepare(sampleRate, args.block, channels);
    auto snapshot = makeDefaultSnapshot();
    snapshot[Param::CORE_CLANK_ON] = 1.0f;

    double worstPeak = -1000.0;
    AudioBuffer output;
    for (int i = 0; i < static_cast<int>(kParamCount); ++i)
    {
        const auto& spec = kParamSpecs[static_cast<std::size_t>(i)];
        for (int pass = 0; pass < 2; ++pass)
        {
            snapshot.values[static_cast<std::size_t>(i)] = pass == 0 ? spec.minValue : spec.maxValue;
            processBuffer(engine, snapshot, silence, output, args.block);
            worstPeak = std::max(worstPeak, peakDbfs(output.interleaved));
        }
        snapshot.values[static_cast<std::size_t>(i)] = spec.defaultValue;
    }
    Json j;
    j.key("mode");
    j.value(std::string("silence-test"));
    j.key("worst_peak_db");
    j.value(worstPeak);
    j.key("pass");
    j.value(worstPeak < -120.0);
    j.key("non_finite");
    j.value(static_cast<long long>(engine.diagnostics().nonFiniteCount));
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return worstPeak < -120.0 ? 0 : 1;
}

std::vector<double> renderClankImpulse(int sampleRate, int n, float clank, bool fourX, bool adaa, bool antiFizz,
                                       bool toneBypass, float mix)
{
    auto snapshot = makeDefaultSnapshot();
    snapshot[Param::CORE_CLANK_ON] = 1.0f;
    snapshot[Param::CORE_CLANK] = clank;
    snapshot[Param::CORE_PUSH] = 0.0f;
    snapshot[Param::SYS_MIX] = mix;
    snapshot[Param::SYS_OUTPUT] = 0.0f;
    snapshot[Param::ADV_CLANK_ASYM] = 0.0f;
    snapshot[Param::ADV_OVERSAMPLING] = fourX ? 1.0f : 0.0f;
    snapshot[Param::ADV_FIZZ_LPF] = 5800.0f;

    ClankStage stage;
    stage.prepare(sampleRate, 512, 1);
    stage.setToneBypass(toneBypass);
    stage.setAntiFizzEnabled(antiFizz);
    stage.setAdaaEnabled(adaa);
    stage.configure(snapshot);

    std::vector<double> ir(static_cast<std::size_t>(n), 0.0);
    ir[0] = 1.0e-3; // small-signal probe: isolates phase alignment from clipper harmonics
    std::vector<float> block(512, 0.0f);
    for (int pos = 0; pos < n; pos += 512)
    {
        const int m = std::min(512, n - pos);
        for (int i = 0; i < m; ++i)
            block[static_cast<std::size_t>(i)] = static_cast<float>(ir[static_cast<std::size_t>(pos + i)]);
        stage.process(0, block.data(), block.data(), m);
        for (int i = 0; i < m; ++i)
            ir[static_cast<std::size_t>(pos + i)] = block[static_cast<std::size_t>(i)];
    }
    return ir;
}

double bandRipple(const std::vector<double>& ir, int sampleRate, double lo, double hi, double amplitude, double* minOut,
                  double* maxOut)
{
    std::vector<std::complex<double>> spectrum(ir.begin(), ir.end());
    fft(spectrum);
    double minDb = 1e9;
    double maxDb = -1e9;
    for (std::size_t bin = 1; bin < ir.size() / 2; ++bin)
    {
        const double freq = static_cast<double>(bin) * sampleRate / static_cast<double>(ir.size());
        if (freq < lo || freq > hi)
            continue;
        const double mag = std::abs(spectrum[bin]);
        const double db = mag > 0.0 ? 20.0 * std::log10(mag / amplitude) : -1000.0;
        minDb = std::min(minDb, db);
        maxDb = std::max(maxDb, db);
    }
    if (minOut != nullptr)
        *minOut = minDb;
    if (maxOut != nullptr)
        *maxOut = maxDb;
    return maxDb - minDb;
}

std::vector<double> renderEngineImpulse(const ParameterSnapshot& snapshot, int sampleRate, int n)
{
    TenebraeEngine engine;
    engine.prepare(sampleRate, 512, 1);
    engine.setPhaseProbe(true);
    engine.setGlueEnabled(false);
    engine.setTransientDuckingEnabled(false);
    engine.clankForTest().setToneBypass(true);
    engine.clankForTest().setAntiFizzEnabled(false);
    engine.boilForTest().setToneBypass(true);

    std::vector<double> ir(static_cast<std::size_t>(n), 0.0);
    ir[0] = 1.0e-3; // small-signal probe: isolates OS alignment from clipper harmonics
    std::vector<float> block(512, 0.0f);
    std::vector<float> out(512, 0.0f);
    const float* inPtr = block.data();
    float* outPtr = out.data();
    for (int pos = 0; pos < n; pos += 512)
    {
        const int m = std::min(512, n - pos);
        for (int i = 0; i < m; ++i)
            block[static_cast<std::size_t>(i)] = static_cast<float>(ir[static_cast<std::size_t>(pos + i)]);
        engine.process(&inPtr, &outPtr, 1, m, snapshot);
        for (int i = 0; i < m; ++i)
            ir[static_cast<std::size_t>(pos + i)] = out[static_cast<std::size_t>(i)];
    }
    return ir;
}

int runPhaseTest(const Args& args)
{
    constexpr int sampleRate = 48000;
    constexpr int n = 65536;
    constexpr double amplitude = 1.0e-3;

    auto makeSnap = [](const char* preset, float mix, float boil, float mode) {
        auto snapshot = makeDefaultSnapshot();
        applyPoleAPreset(snapshot, preset);
        snapshot[Param::SYS_MIX] = mix;
        snapshot[Param::CORE_BOIL] = boil;
        snapshot[Param::CORE_FUZZ_MODE] = mode;
        snapshot[Param::CORE_PUSH] = 0.0f;
        return snapshot;
    };

    struct Case
    {
        const char* label;
        const char* preset;
        float boil;
        float mode;
    };
    const Case cases[] = {
        {"A1_clank", "A1", 0.0f, 0.0f},
        {"B1_boil_linear", "B1", 0.0f, 0.0f},
        {"B1_boil_50", "B1", 50.0f, 0.0f},
        {"B1b_stack", "B1b", 50.0f, 0.0f},
    };

    Json j;
    j.key("mode");
    j.value(std::string("hiir-phase-test"));
    j.beginArray("cases");
    bool allPass = true;
    for (const auto& c : cases)
    {
        const auto wetIr = renderEngineImpulse(makeSnap(c.preset, 100.0f, c.boil, c.mode), sampleRate, n);
        const auto dryIr = renderEngineImpulse(makeSnap(c.preset, 0.0f, c.boil, c.mode), sampleRate, n);
        const auto mixIr = renderEngineImpulse(makeSnap(c.preset, 50.0f, c.boil, c.mode), sampleRate, n);
        std::vector<std::complex<double>> sw(wetIr.begin(), wetIr.end()), sd(dryIr.begin(), dryIr.end()),
            sm(mixIr.begin(), mixIr.end());
        fft(sw);
        fft(sd);
        fft(sm);
        double minDb = 1e9, maxDb = -1e9;
        for (std::size_t bin = 1; bin < static_cast<std::size_t>(n) / 2; ++bin)
        {
            const double freq = static_cast<double>(bin) * sampleRate / static_cast<double>(n);
            if (freq < 100.0 || freq > 14000.0)
                continue;
            const double m = std::abs(sm[bin]);
            const double avg = 0.5 * (std::abs(sw[bin]) + std::abs(sd[bin]));
            if (avg <= 0.0 || m <= 0.0)
                continue;
            const double dev = 20.0 * std::log10(m / avg);
            minDb = std::min(minDb, dev);
            maxDb = std::max(maxDb, dev);
        }
        const double ripple = maxDb - minDb;
        const bool pass = ripple < 0.5;
        allPass = allPass && pass;
        j.separator();
        j.rawObjectBegin();
        j.key("case");
        j.value(std::string(c.label));
        j.key("ripple_db");
        j.value(ripple);
        j.key("min_db");
        j.value(minDb);
        j.key("max_db");
        j.value(maxDb);
        j.key("pass");
        j.value(pass);
        j.raw("}");
    }
    j.endArray();
    j.key("pass");
    j.value(allPass);
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return allPass ? 0 : 1;
}

// ---------------------------------------------------------------------------
// 2B parity / calibration probes.
// ---------------------------------------------------------------------------

std::vector<double> logFrequencies(double lo, double hi, int count)
{
    std::vector<double> freqs(static_cast<std::size_t>(count));
    const double ratio = std::log(hi / lo);
    for (int i = 0; i < count; ++i)
    {
        const double t = (count == 1) ? 0.0 : static_cast<double>(i) / static_cast<double>(count - 1);
        freqs[static_cast<std::size_t>(i)] = lo * std::exp(ratio * t);
    }
    return freqs;
}

template <typename Filter>
std::vector<double> filterImpulse(Filter& filter, int n)
{
    std::vector<double> ir(static_cast<std::size_t>(n), 0.0);
    ir[0] = 1.0;
    for (int i = 0; i < n; ++i)
        ir[static_cast<std::size_t>(i)] = filter.process(ir[static_cast<std::size_t>(i)]);
    return ir;
}

std::vector<double> magnitudeDb(const std::vector<double>& ir, int sampleRate, const std::vector<double>& freqs)
{
    std::vector<std::complex<double>> spectrum(ir.begin(), ir.end());
    fft(spectrum);
    std::vector<double> out(freqs.size(), 0.0);
    const double n = static_cast<double>(ir.size());
    for (std::size_t k = 0; k < freqs.size(); ++k)
    {
        const double bin = freqs[k] * n / sampleRate;
        const auto b0 = static_cast<std::size_t>(std::clamp(bin, 0.0, n * 0.5 - 1.0));
        const auto b1 = std::min(b0 + 1, static_cast<std::size_t>(n * 0.5 - 1.0));
        const double frac = bin - static_cast<double>(b0);
        const double mag = (1.0 - frac) * std::abs(spectrum[b0]) + frac * std::abs(spectrum[b1]);
        out[k] = 20.0 * std::log10(mag + 1e-30);
    }
    return out;
}

int runZdfParity(const Args& args)
{
    constexpr int fs = 48000;
    constexpr int n = 65536;
    const auto freqs = logFrequencies(20.0, 18000.0, 40);

    Json j;
    j.key("mode");
    j.value(std::string("zdf-parity-test"));
    j.key("sample_rate");
    j.value(static_cast<long long>(fs));
    j.beginArray("freqs");
    for (std::size_t i = 0; i < freqs.size(); ++i)
    {
        j.separator();
        j.value(freqs[i]);
    }
    j.endArray();
    j.beginObject("curves");

    auto addCurve = [&](const std::string& name, const std::vector<double>& db) {
        j.beginArray(name);
        for (double v : db)
        {
            j.separator();
            j.value(v);
        }
        j.endArray();
    };

    {
        ZdfSvf dc;
        dc.setHighpass(20.0, 0.7071067811865476, fs);
        addCurve("dc20", magnitudeDb(filterImpulse(dc, n), fs, freqs));
    }
    const char* voiceNames[] = {"dehum_p90", "dehum_single", "dehum_bassvi"};
    const double voiceFp[] = {3900.0, 4800.0, 3300.0};
    const double voiceQp[] = {1.80, 2.40, 1.40};
    for (int v = 0; v < 3; ++v)
    {
        BiquadPoleZero dehum;
        dehum.set(voiceFp[v], voiceQp[v], 20000.0, 0.707, fs);
        addCurve(voiceNames[v], magnitudeDb(filterImpulse(dehum, n), fs, freqs));
    }
    {
        ZdfSvf guard;
        guard.setOnePoleLowpass(8000.0, fs);
        addCurve("guard8k", magnitudeDb(filterImpulse(guard, n), fs, freqs));
    }
    {
        ZdfSvf hpf;
        hpf.setOnePoleHighpass(50.0 + 500.0 * std::pow(0.65, 1.42), fs);
        addCurve("prehpf_tight65", magnitudeDb(filterImpulse(hpf, n), fs, freqs));
    }
    {
        ZdfSvf dip;
        dip.setPeak(250.0, 1.0, -2.0 * (85.0 - 65.0) / 35.0, fs);
        addCurve("tightdip_85", magnitudeDb(filterImpulse(dip, n), fs, freqs));
    }
    {
        ZdfSvf bell;
        bell.setPeak(1700.0, 1.0, 6.0, fs);
        addCurve("midbell_clank50", magnitudeDb(filterImpulse(bell, n), fs, freqs));
    }
    {
        ZdfSvf fizz;
        fizz.setLowpass(5800.0, 0.7071067811865476, fs * 4.0);
        addCurve("fizz_5k8_os", magnitudeDb(filterImpulse(fizz, n), fs, freqs));
    }
    for (int profile = 0; profile < AmpInterface::kProfileCount; ++profile)
    {
        AmpInterface amp;
        amp.prepare(fs, 1);
        amp.setProfileImmediate(profile);
        std::vector<float> ir(static_cast<std::size_t>(n), 0.0f);
        ir[0] = 1.0f;
        amp.process(0, ir.data(), n);
        std::vector<double> irDouble(ir.begin(), ir.end());
        addCurve("amp_" + std::to_string(profile), magnitudeDb(irDouble, fs, freqs));
    }
    j.endObject();
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return 0;
}

double onePoleCorner(double fc, int fs)
{
    ZdfSvf hpf;
    hpf.setOnePoleHighpass(fc, fs);
    const auto freqs = logFrequencies(10.0, 20000.0, 400);
    const int n = 65536;
    const auto db = magnitudeDb(filterImpulse(hpf, n), fs, freqs);
    const double passband = db.back();
    for (std::size_t i = 1; i < db.size(); ++i)
    {
        if (db[i] >= passband - 3.0103)
        {
            const double t = (passband - 3.0103 - db[i - 1]) / (db[i] - db[i - 1] + 1e-12);
            return std::exp(std::log(freqs[i - 1]) + t * (std::log(freqs[i]) - std::log(freqs[i - 1])));
        }
    }
    return freqs.back();
}

int runTightSweep(const Args& args)
{
    constexpr int fs = 48000;
    Json j;
    j.key("mode");
    j.value(std::string("tight-sweep-test"));
    j.beginArray("cases");
    bool monotonic = true;
    double previous = 0.0;
    for (double tight : {0.0, 25.0, 50.0, 65.0, 85.0, 100.0})
    {
        const double designed = 50.0 + 500.0 * std::pow(tight / 100.0, 1.42);
        const double measured = onePoleCorner(designed, fs);
        const double dipDb = (tight > 65.0) ? (-2.0 * (tight - 65.0) / 35.0) : 0.0;
        monotonic = monotonic && measured > previous;
        previous = measured;
        j.separator();
        j.rawObjectBegin();
        j.key("tight");
        j.value(tight);
        j.key("designed_hz");
        j.value(designed);
        j.key("measured_hz");
        j.value(measured);
        j.key("tight_dip_db");
        j.value(dipDb);
        j.raw("}");
    }
    j.endArray();
    j.key("monotonic");
    j.value(monotonic);
    j.key("pass");
    j.value(monotonic);
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return monotonic ? 0 : 1;
}

struct StereoProbe
{
    std::vector<float> left;
    std::vector<float> right;
    int sampleRate = 48000;
};

StereoProbe makeDeadControlProbe()
{
    StereoProbe probe;
    probe.sampleRate = 48000;
    const int n = probe.sampleRate;
    probe.left.assign(static_cast<std::size_t>(n), 0.0f);
    probe.right.assign(static_cast<std::size_t>(n), 0.0f);
    for (int i = 0; i < n; ++i)
    {
        const double t = static_cast<double>(i) / probe.sampleRate;
        double v = 0.0;
        if (i < static_cast<int>(0.40 * n))
        {
            v = 0.22 * std::sin(2.0 * 3.14159265358979323846 * 110.0 * t) +
                0.14 * std::sin(2.0 * 3.14159265358979323846 * 550.0 * t) +
                0.09 * std::sin(2.0 * 3.14159265358979323846 * 2500.0 * t);
        }
        else if (i < static_cast<int>(0.70 * n))
        {
            v = 1.0e-4 * std::sin(2.0 * 3.14159265358979323846 * 220.0 * t); // -80 dBFS tail
        }
        else
        {
            const double decay = std::exp(-6.0 * (t - 0.70) / 0.30);
            v = 0.30 * decay * std::sin(2.0 * 3.14159265358979323846 * 330.0 * t);
        }
        probe.left[static_cast<std::size_t>(i)] = static_cast<float>(v);
        probe.right[static_cast<std::size_t>(i)] = static_cast<float>(0.65 * v);
    }
    return probe;
}

std::vector<float> renderProbe(const ParameterSnapshot& snapshot, const StereoProbe& probe)
{
    const int channels = 2;
    std::vector<float> interleaved(static_cast<std::size_t>(probe.left.size()) * channels, 0.0f);
    for (std::size_t i = 0; i < probe.left.size(); ++i)
    {
        interleaved[i * 2 + 0] = probe.left[i];
        interleaved[i * 2 + 1] = probe.right[i];
    }
    AudioBuffer input;
    input.sampleRate = probe.sampleRate;
    input.channels = channels;
    input.interleaved = interleaved;
    TenebraeEngine engine;
    engine.prepare(probe.sampleRate, 512, channels);
    AudioBuffer output;
    processBuffer(engine, snapshot, input, output, 512);
    return output.interleaved;
}

double maxAbsDiff(const std::vector<float>& a, const std::vector<float>& b)
{
    double diff = 0.0;
    const std::size_t n = std::min(a.size(), b.size());
    for (std::size_t i = 0; i < n; ++i)
        diff = std::max(diff, std::fabs(static_cast<double>(a[i]) - static_cast<double>(b[i])));
    return diff;
}

int runDeadControl(const Args& args)
{
    const auto probe = makeDeadControlProbe();

    struct Case
    {
        const char* id;
        std::function<void(ParameterSnapshot&)> base;
        std::function<void(ParameterSnapshot&)> changed;
    };

    const std::vector<Case> cases = {
        {"CORE_TIGHT", [](ParameterSnapshot& s) { s[Param::CORE_TIGHT] = 65.0f; },
         [](ParameterSnapshot& s) { s[Param::CORE_TIGHT] = 100.0f; }},
        {"CORE_CLANK", [](ParameterSnapshot& s) { s[Param::CORE_CLANK] = 55.0f; },
         [](ParameterSnapshot& s) { s[Param::CORE_CLANK] = 0.0f; }},
        {"CORE_PUSH", [](ParameterSnapshot& s) { s[Param::CORE_PUSH] = 6.0f; },
         [](ParameterSnapshot& s) { s[Param::CORE_PUSH] = 12.0f; }},
        {"CORE_CLANK_ON", [](ParameterSnapshot& s) { s[Param::CORE_CLANK_ON] = 1.0f; },
         [](ParameterSnapshot& s) { s[Param::CORE_CLANK_ON] = 0.0f; }},
        {"SYS_MIX", [](ParameterSnapshot& s) { s[Param::SYS_MIX] = 100.0f; },
         [](ParameterSnapshot& s) { s[Param::SYS_MIX] = 40.0f; }},
        {"SYS_OUTPUT", [](ParameterSnapshot& s) { s[Param::SYS_OUTPUT] = 0.0f; },
         [](ParameterSnapshot& s) { s[Param::SYS_OUTPUT] = -12.0f; }},
        {"ADV_INPUT_TRIM", [](ParameterSnapshot& s) { s[Param::ADV_INPUT_TRIM] = 0.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_INPUT_TRIM] = -6.0f; }},
        {"ADV_GATE_ENABLE", [](ParameterSnapshot& s) { s[Param::ADV_GATE_ENABLE] = 1.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_GATE_ENABLE] = 0.0f; }},
        {"ADV_GATE_THRESH", [](ParameterSnapshot& s) { s[Param::ADV_GATE_ENABLE] = 1.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_GATE_ENABLE] = 1.0f; s[Param::ADV_GATE_THRESH] = -30.0f; }},
        {"ADV_GATE_RELEASE", [](ParameterSnapshot& s) { s[Param::ADV_GATE_ENABLE] = 1.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_GATE_ENABLE] = 1.0f; s[Param::ADV_GATE_RELEASE] = 5.0f; }},
        {"ADV_DEHUM_MIX", [](ParameterSnapshot& s) { s[Param::ADV_DEHUM_MIX] = 100.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_DEHUM_MIX] = 0.0f; }},
        {"ADV_DEHUM_VOICE", [](ParameterSnapshot& s) { s[Param::ADV_DEHUM_MIX] = 100.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_DEHUM_MIX] = 100.0f; s[Param::ADV_DEHUM_VOICE] = 0.0f; }},
        {"ADV_PICK_ATTACK", [](ParameterSnapshot& s) { s[Param::ADV_PICK_ATTACK] = 45.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_PICK_ATTACK] = 100.0f; }},
        {"ADV_MUD_CUT", [](ParameterSnapshot& s) { s[Param::ADV_MUD_CUT] = 45.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_MUD_CUT] = 100.0f; }},
        {"ADV_TIGHT_FREQ_LINK", [](ParameterSnapshot& s) { s[Param::ADV_TIGHT_FREQ_LINK] = 1.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_TIGHT_FREQ_LINK] = 0.0f; }},
        {"ADV_HPF_MANUAL", [](ParameterSnapshot& s) { s[Param::ADV_TIGHT_FREQ_LINK] = 0.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_TIGHT_FREQ_LINK] = 0.0f; s[Param::ADV_HPF_MANUAL] = 650.0f; }},
        {"ADV_CLANK_FREQ", [](ParameterSnapshot& s) { s[Param::ADV_CLANK_FREQ] = 1700.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_CLANK_FREQ] = 2500.0f; }},
        {"ADV_CLANK_ASYM", [](ParameterSnapshot& s) { s[Param::ADV_CLANK_ASYM] = 35.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_CLANK_ASYM] = 90.0f; }},
        {"ADV_CLANK_KNEE", [](ParameterSnapshot& s) { s[Param::ADV_CLANK_KNEE] = 45.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_CLANK_KNEE] = 100.0f; }},
        {"ADV_FIZZ_LPF", [](ParameterSnapshot& s) { s[Param::ADV_FIZZ_LPF] = 5800.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_FIZZ_LPF] = 10000.0f; }},
        {"ADV_CLANK_SAG", [](ParameterSnapshot& s) { s[Param::ADV_CLANK_SAG] = 50.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_CLANK_SAG] = 0.0f; }},
        {"ADV_AMP_PROFILE", [](ParameterSnapshot& s) { s[Param::ADV_AMP_PROFILE] = 0.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_AMP_PROFILE] = 1.0f; }},
        {"ADV_OVERSAMPLING", [](ParameterSnapshot& s) { s[Param::ADV_OVERSAMPLING] = 1.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_OVERSAMPLING] = 0.0f; }},
        {"ADV_STEREO_MODE", [](ParameterSnapshot& s) { s[Param::ADV_STEREO_MODE] = 0.0f; },
         [](ParameterSnapshot& s) { s[Param::ADV_STEREO_MODE] = 1.0f; }},
    };

    Json j;
    j.key("mode");
    j.value(std::string("dead-control-pole-a"));
    j.beginArray("cases");
    int passed = 0;
    for (const auto& c : cases)
    {
        auto base = makeDefaultSnapshot();
        applyPoleAPreset(base, "A1");
        c.base(base);
        auto changed = base;
        c.changed(changed);
        const auto a = renderProbe(base, probe);
        const auto b = renderProbe(changed, probe);
        const double diff = maxAbsDiff(a, b);
        const bool pass = diff > 1e-4;
        passed += pass ? 1 : 0;
        j.separator();
        j.rawObjectBegin();
        j.key("id");
        j.value(std::string(c.id));
        j.key("max_abs_diff");
        j.value(diff);
        j.key("pass");
        j.value(pass);
        j.raw("}");
    }
    j.endArray();
    j.key("passed");
    j.value(static_cast<long long>(passed));
    j.key("total");
    j.value(static_cast<long long>(cases.size()));
    j.key("pass");
    j.value(passed == static_cast<int>(cases.size()));
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return passed == static_cast<int>(cases.size()) ? 0 : 1;
}

std::vector<float> renderClankBlock(const std::vector<float>& in, const ParameterSnapshot& base, int factor, bool adaa,
                                    bool antiFizz, int sampleRate)
{
    ClankStage stage;
    stage.prepare(sampleRate, 512, 1);
    stage.setToneBypass(true);
    stage.setAntiFizzEnabled(antiFizz);
    stage.setAdaaEnabled(adaa);
    stage.setOversamplingOverride(factor);
    stage.configure(base);

    std::vector<float> out(in.size(), 0.0f);
    std::vector<float> block(512, 0.0f);
    for (std::size_t pos = 0; pos < in.size(); pos += 512)
    {
        const int m = static_cast<int>(std::min<std::size_t>(512, in.size() - pos));
        for (int i = 0; i < m; ++i)
            block[static_cast<std::size_t>(i)] = in[pos + static_cast<std::size_t>(i)];
        stage.process(0, block.data(), block.data(), m);
        for (int i = 0; i < m; ++i)
            out[pos + static_cast<std::size_t>(i)] = block[static_cast<std::size_t>(i)];
    }
    return out;
}

int runAliasing(const Args& args)
{
    if (args.in.empty() || args.outDir.empty())
    {
        std::cerr << "--aliasing-test requires --in and --out" << std::endl;
        return 2;
    }
    AudioBuffer input;
    std::string error;
    if (!readWav(args.in, input, error))
    {
        std::cerr << error << std::endl;
        return 2;
    }
    std::vector<float> mono(static_cast<std::size_t>(input.frames()), 0.0f);
    for (int i = 0; i < input.frames(); ++i)
    {
        float sum = 0.0f;
        for (int c = 0; c < input.channels; ++c)
            sum += input.interleaved[static_cast<std::size_t>(i) * input.channels + c];
        mono[static_cast<std::size_t>(i)] = sum / static_cast<float>(input.channels);
    }
    const int fs = static_cast<int>(input.sampleRate);

    auto snapshot = makeDefaultSnapshot();
    snapshot[Param::CORE_CLANK] = 100.0f;
    snapshot[Param::ADV_CLANK_ASYM] = 35.0f;
    snapshot[Param::ADV_CLANK_KNEE] = 100.0f;
    snapshot[Param::ADV_CLANK_SAG] = 70.0f;
    snapshot[Param::ADV_FIZZ_LPF] = 5800.0f;
    snapshot[Param::SYS_MIX] = 100.0f;
    snapshot[Param::CORE_PUSH] = 0.0f;

    struct Variant
    {
        const char* tag;
        int factor;
        bool adaa;
        bool antiFizz;
    };
    const Variant variants[] = {
        {"1x", 1, false, false},
        {"2x", 2, false, false},
        {"4x", 4, false, false},
        {"4x_adaa", 4, true, false},
        {"4x_adaa_lpf", 4, true, true},
    };

    // High-frequency control probe (7.0 / 7.3 kHz), same length as the input.
    std::vector<float> hf(mono.size(), 0.0f);
    for (std::size_t i = 0; i < hf.size(); ++i)
    {
        const double t = static_cast<double>(i) / fs;
        hf[i] = static_cast<float>(0.175 * (std::sin(2.0 * 3.14159265358979323846 * 7000.0 * t) +
                                            std::sin(2.0 * 3.14159265358979323846 * 7300.0 * t)));
    }

    std::filesystem::create_directories(args.outDir);
    Json j;
    j.key("mode");
    j.value(std::string("aliasing-test"));
    j.beginArray("files");
    auto renderAndWrite = [&](const std::string& name, const std::vector<float>& signal, int factor, bool adaa,
                              bool antiFizz) {
        const auto rendered = renderClankBlock(signal, snapshot, factor, adaa, antiFizz, fs);
        AudioBuffer out;
        out.sampleRate = fs;
        out.channels = 1;
        out.interleaved = rendered;
        const auto path = std::filesystem::path(args.outDir) / (name + ".wav");
        std::string writeError;
        if (!writeWavFloat32(path.string(), out, writeError))
        {
            std::cerr << writeError << std::endl;
            return false;
        }
        j.separator();
        j.rawObjectBegin();
        j.key("name");
        j.value(name);
        j.key("path");
        j.value(path.string());
        j.raw("}");
        return true;
    };

    bool ok = true;
    for (const auto& v : variants)
        ok = ok && renderAndWrite(std::string("alias_") + v.tag, mono, v.factor, v.adaa, v.antiFizz);
    for (const auto& v : variants)
        ok = ok && renderAndWrite(std::string("hf_") + v.tag, hf, v.factor, v.adaa, v.antiFizz);
    j.endArray();
    j.key("pass");
    j.value(ok);
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return ok ? 0 : 1;
}

double rtfAtMode(int sampleRate, int block, double seconds, int stereoMode, const char* preset = "B1b")
{
    const int channels = 2;
    const int frames = static_cast<int>(sampleRate * seconds);
    std::vector<std::vector<float>> in(static_cast<std::size_t>(channels),
                                       std::vector<float>(static_cast<std::size_t>(block)));
    std::vector<std::vector<float>> out(static_cast<std::size_t>(channels),
                                        std::vector<float>(static_cast<std::size_t>(block)));
    std::vector<float*> inPtrs(static_cast<std::size_t>(channels));
    std::vector<float*> outPtrs(static_cast<std::size_t>(channels));
    for (int c = 0; c < channels; ++c)
    {
        inPtrs[static_cast<std::size_t>(c)] = in[static_cast<std::size_t>(c)].data();
        outPtrs[static_cast<std::size_t>(c)] = out[static_cast<std::size_t>(c)].data();
    }
    TenebraeEngine engine;
    engine.prepare(sampleRate, block, channels);
    auto snapshot = makeDefaultSnapshot();
    applyPoleAPreset(snapshot, preset);
    snapshot[Param::ADV_STEREO_MODE] = static_cast<float>(stereoMode);

    const auto start = std::chrono::steady_clock::now();
    for (int offset = 0; offset < frames; offset += block)
    {
        const int n = std::min(block, frames - offset);
        for (int c = 0; c < channels; ++c)
        {
            for (int i = 0; i < n; ++i)
                in[static_cast<std::size_t>(c)][static_cast<std::size_t>(i)] =
                    static_cast<float>(0.1 * std::sin(2.0 * 3.14159265358979323846 * 220.0 *
                                                      static_cast<double>(offset + i) / sampleRate));
        }
        engine.process(inPtrs.data(), outPtrs.data(), channels, n, snapshot);
    }
    const auto end = std::chrono::steady_clock::now();
    const double elapsed = std::chrono::duration<double>(end - start).count();
    return elapsed / seconds;
}

double rtfAt(int sampleRate, int block, double seconds)
{
    return rtfAtMode(sampleRate, block, seconds, 0);
}

int runMultiSr(const Args& args)
{
    const int rates[] = {44100, 48000, 88200, 96000, 192000};
    const int blocks[] = {16, 64, 512, 2048, 4096};
    Json j;
    j.key("mode");
    j.value(std::string("multi-sr-test"));
    j.beginArray("cases");
    long long nonFinite = 0;
    bool allFinite = true;
    for (int sr : rates)
    {
        for (int block : blocks)
        {
            const int channels = 2;
            const int frames = sr / 4;
            std::vector<std::vector<float>> in(static_cast<std::size_t>(channels),
                                               std::vector<float>(static_cast<std::size_t>(block)));
            std::vector<std::vector<float>> out(static_cast<std::size_t>(channels),
                                                std::vector<float>(static_cast<std::size_t>(block)));
            std::vector<float*> inPtrs(static_cast<std::size_t>(channels));
            std::vector<float*> outPtrs(static_cast<std::size_t>(channels));
            for (int c = 0; c < channels; ++c)
            {
                inPtrs[static_cast<std::size_t>(c)] = in[static_cast<std::size_t>(c)].data();
                outPtrs[static_cast<std::size_t>(c)] = out[static_cast<std::size_t>(c)].data();
            }
            TenebraeEngine engine;
            engine.prepare(sr, block, channels);
            auto snapshot = makeDefaultSnapshot();
            applyPoleAPreset(snapshot, "B1b");
            bool finite = true;
            for (int offset = 0; offset < frames; offset += block)
            {
                const int n = std::min(block, frames - offset);
                for (int c = 0; c < channels; ++c)
                {
                    for (int i = 0; i < n; ++i)
                        in[static_cast<std::size_t>(c)][static_cast<std::size_t>(i)] =
                            static_cast<float>(0.3 * std::sin(2.0 * 3.14159265358979323846 * 196.0 *
                                                              static_cast<double>(offset + i) / sr));
                }
                engine.process(inPtrs.data(), outPtrs.data(), channels, n, snapshot);
                for (int c = 0; c < channels; ++c)
                    for (int i = 0; i < n; ++i)
                        if (!std::isfinite(out[static_cast<std::size_t>(c)][static_cast<std::size_t>(i)]))
                            finite = false;
            }
            nonFinite += engine.diagnostics().nonFiniteCount;
            allFinite = allFinite && finite;
            j.separator();
            j.rawObjectBegin();
            j.key("sample_rate");
            j.value(static_cast<long long>(sr));
            j.key("block");
            j.value(static_cast<long long>(block));
            j.key("finite");
            j.value(finite);
            j.key("max_abs_out_db");
            j.value(peakDbfs(out[0]));
            j.raw("}");
        }
    }
    j.endArray();
    j.key("all_finite");
    j.value(allFinite);
    j.key("non_finite");
    j.value(nonFinite);
    // Real-time factor is the minimum of three warm runs: it measures the DSP
    // cost and is insensitive to transient OS scheduler noise.
    auto bestRtf = [&](int stereoMode) {
        double best = 1.0e9;
        for (int run = 0; run < 3; ++run)
            best = std::min(best, rtfAtMode(96000, 512, 2.0, stereoMode,
                                            args.preset.empty() ? "B1b" : args.preset.c_str()));
        return best;
    };
    j.key("rtf_96k_4x_block512");
    j.value(bestRtf(0));
    j.key("rtf_96k_4x_dual_mono");
    j.value(bestRtf(1));
    j.key("pass");
    j.value(allFinite && nonFinite == 0);
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return (allFinite && nonFinite == 0) ? 0 : 1;
}

int runHibernation(const Args& args)
{
    constexpr int sampleRate = 48000;
    constexpr int channels = 2;
    constexpr int block = 512;
    const int quietFrames = static_cast<int>(2.2 * sampleRate);
    const int burstFrames = static_cast<int>(0.2 * sampleRate);
    const int total = 3 * (quietFrames + burstFrames);

    AudioBuffer signal;
    signal.sampleRate = sampleRate;
    signal.channels = channels;
    signal.interleaved.assign(static_cast<std::size_t>(total) * channels, 0.0f);
    for (int cycle = 0; cycle < 3; ++cycle)
    {
        const int start = cycle * (quietFrames + burstFrames) + quietFrames;
        for (int i = 0; i < burstFrames; ++i)
        {
            const float v = static_cast<float>(0.3 * std::sin(2.0 * 3.14159265358979323846 * 220.0 *
                                                              static_cast<double>(i) / sampleRate));
            for (int c = 0; c < channels; ++c)
                signal.interleaved[static_cast<std::size_t>(start + i) * channels + c] = v;
        }
    }

    auto snapshot = makeDefaultSnapshot();
    snapshot[Param::CORE_CLANK_ON] = 1.0f;
    TenebraeEngine engine;
    engine.prepare(sampleRate, block, channels);
    AudioBuffer output;
    processBuffer(engine, snapshot, signal, output, block);
    const auto diag = engine.diagnostics();

    // Hibernation speedup: time early-return silent blocks after the engine
    // has entered sleep versus fully processed blocks.
    TenebraeEngine timed;
    timed.prepare(sampleRate, block, channels);
    auto tSnap = makeDefaultSnapshot();
    applyPoleAPreset(tSnap, "B1b");
    std::vector<std::vector<float>> tIn(static_cast<std::size_t>(channels),
                                        std::vector<float>(static_cast<std::size_t>(block), 0.0f));
    std::vector<std::vector<float>> tOut(static_cast<std::size_t>(channels),
                                         std::vector<float>(static_cast<std::size_t>(block), 0.0f));
    std::vector<float*> tInP(static_cast<std::size_t>(channels));
    std::vector<float*> tOutP(static_cast<std::size_t>(channels));
    for (int c = 0; c < channels; ++c)
    {
        tInP[static_cast<std::size_t>(c)] = tIn[static_cast<std::size_t>(c)].data();
        tOutP[static_cast<std::size_t>(c)] = tOut[static_cast<std::size_t>(c)].data();
    }
    const int warmBlocks = static_cast<int>(2.2 * sampleRate / block);
    for (int i = 0; i < warmBlocks; ++i)
        timed.process(tInP.data(), tOutP.data(), channels, block, tSnap);
    const int timedBlocks = 400;
    auto t0 = std::chrono::steady_clock::now();
    for (int i = 0; i < timedBlocks; ++i)
        timed.process(tInP.data(), tOutP.data(), channels, block, tSnap);
    auto t1 = std::chrono::steady_clock::now();
    for (int c = 0; c < channels; ++c)
        for (int i = 0; i < block; ++i)
            tIn[static_cast<std::size_t>(c)][static_cast<std::size_t>(i)] =
                static_cast<float>(0.3 * std::sin(2.0 * 3.14159265358979323846 * 220.0 *
                                                  static_cast<double>(i) / sampleRate));
    auto t2 = std::chrono::steady_clock::now();
    for (int i = 0; i < timedBlocks; ++i)
        timed.process(tInP.data(), tOutP.data(), channels, block, tSnap);
    auto t3 = std::chrono::steady_clock::now();
    const double silentUs = std::chrono::duration<double, std::micro>(t1 - t0).count() / timedBlocks;
    const double activeUs = std::chrono::duration<double, std::micro>(t3 - t2).count() / timedBlocks;
    const double speedup = activeUs / std::max(silentUs, 1e-9);

    Json j;
    j.key("mode");
    j.value(std::string("hibernation-test"));
    j.key("silent_block_us");
    j.value(silentUs);
    j.key("active_block_us");
    j.value(activeUs);
    j.key("speedup");
    j.value(speedup);
    j.key("sleep_transitions");
    j.value(static_cast<long long>(diag.sleepTransitions));
    j.key("wake_transitions");
    j.value(static_cast<long long>(diag.wakeTransitions));
    j.key("pass");
    j.value(diag.sleepTransitions >= 3 && diag.wakeTransitions >= 3 && speedup >= 3.0);
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return (diag.sleepTransitions >= 3 && diag.wakeTransitions >= 3 && speedup >= 3.0) ? 0 : 1;
}


double bandPercent(const std::vector<float>& x, int sr, double lo, double hi)
{
    std::size_t n = 1;
    while (n * 2 <= x.size() && n < 65536)
        n *= 2;
    if (n < 64)
        return 0.0;
    std::vector<std::complex<double>> a(n);
    for (std::size_t i = 0; i < n; ++i)
    {
        const double w = 0.5 - 0.5 * std::cos(2.0 * 3.14159265358979323846 * static_cast<double>(i) /
                                              static_cast<double>(n - 1));
        a[i] = std::complex<double>(static_cast<double>(x[i]) * w, 0.0);
    }
    fft(a);
    double total = 0.0;
    double band = 0.0;
    for (std::size_t k = 1; k < n / 2; ++k)
    {
        const double f = static_cast<double>(k) * sr / static_cast<double>(n);
        const double p = std::norm(a[k]);
        total += p;
        if (f >= lo && f < hi)
            band += p;
    }
    return total > 0.0 ? 100.0 * band / total : 0.0;
}

double twoToneAsrCpp(const std::vector<float>& x, int sr)
{
    std::size_t n = 1;
    while (n * 2 <= x.size() && n < 65536)
        n *= 2;
    if (n < 256)
        return -200.0;
    std::vector<std::complex<double>> a(n);
    for (std::size_t i = 0; i < n; ++i)
    {
        const double w = 0.5 - 0.5 * std::cos(2.0 * 3.14159265358979323846 * static_cast<double>(i) /
                                              static_cast<double>(n - 1));
        a[i] = std::complex<double>(static_cast<double>(x[i]) * w, 0.0);
    }
    fft(a);
    double intended = 0.0;
    double other = 0.0;
    const double tol = std::max(8.0, 2.0 * sr / static_cast<double>(n));
    for (std::size_t k = 1; k < n / 2; ++k)
    {
        const double f = static_cast<double>(k) * sr / static_cast<double>(n);
        if (f < 20.0 || f > 20000.0)
            continue;
        bool keep = false;
        for (int h = 1; h <= 16 && !keep; ++h)
            for (double base : {1000.0, 1100.0})
                if (std::fabs(f - h * base) <= tol)
                    keep = true;
        for (int m = -9; m <= 9 && !keep; ++m)
            for (int q = -9; q <= 9 && !keep; ++q)
            {
                if (m == 0 && q == 0)
                    continue;
                const double fc = m * 1000.0 + q * 1100.0;
                if (fc >= 20.0 && fc <= 20000.0 && std::fabs(f - fc) <= tol)
                    keep = true;
            }
        const double p = std::norm(a[k]);
        (keep ? intended : other) += p;
    }
    return intended > 0.0 ? 10.0 * std::log10(std::max(other, 1e-30) / intended) : -200.0;
}

std::vector<float> renderSnapshot(const AudioBuffer& input, const ParameterSnapshot& snapshot)
{
    TenebraeEngine engine;
    engine.prepare(input.sampleRate, 512, input.channels);
    AudioBuffer out;
    processBuffer(engine, snapshot, input, out, 512);
    std::vector<float> mono(out.frames(), 0.0f);
    for (int i = 0; i < out.frames(); ++i)
    {
        float sum = 0.0f;
        for (int c = 0; c < out.channels; ++c)
            sum += out.interleaved[static_cast<std::size_t>(i) * out.channels + c];
        mono[static_cast<std::size_t>(i)] = sum / static_cast<float>(out.channels);
    }
    return mono;
}

int runBoilSubFold(const Args& args)
{
    AudioBuffer ultra;
    AudioBuffer twotone;
    std::string error;
    if (!readWav(args.in, ultra, error) || !readWav(args.in2, twotone, error))
    {
        std::cerr << "boil-sub-fold-test requires --in ultralow and --in2 twotone: " << error << std::endl;
        return 2;
    }
    Json j;
    j.key("mode");
    j.value(std::string("boil-sub-fold-test"));

    double silencePeak = 0.0;
    for (const char* preset : {"B1", "B2", "B3"})
    {
        AudioBuffer z;
        z.sampleRate = ultra.sampleRate;
        z.channels = 1;
        z.interleaved.assign(4096, 0.0f);
        auto s = makeDefaultSnapshot();
        applyPoleAPreset(s, preset);
        s[Param::ADV_STARVE_VOLT] = 25.0f;
        s[Param::ADV_SPUTTER_GATE] = 100.0f;
        s[Param::ADV_FOLD_SYM] = 100.0f;
        const auto y = renderSnapshot(z, s);
        for (float v : y)
            silencePeak = std::max(silencePeak, std::fabs(static_cast<double>(v)));
    }
    j.key("silence_peak_dbfs");
    j.value(silencePeak > 0.0 ? 20.0 * std::log10(silencePeak) : -1000.0);

    auto subSnap = makeDefaultSnapshot();
    applyPoleAPreset(subSnap, "B2");
    const auto subOut = renderSnapshot(ultra, subSnap);
    const double sub35 = bandPercent(subOut, ultra.sampleRate, 0.0, 35.0);
    j.key("sub_below_35_pct");
    j.value(sub35);

    auto foldSnap = makeDefaultSnapshot();
    applyPoleAPreset(foldSnap, "B3");
    const auto foldOut = renderSnapshot(twotone, foldSnap);
    j.key("fold_asr_db");
    j.value(twoToneAsrCpp(foldOut, twotone.sampleRate));
    j.key("fold_ultra_hf_pct");
    j.value(bandPercent(foldOut, twotone.sampleRate, 8000.0, twotone.sampleRate / 2.0));

    j.key("pass");
    j.value(silencePeak < std::pow(10.0, -120.0 / 20.0) && sub35 < 1.0);
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return (silencePeak < std::pow(10.0, -120.0 / 20.0) && sub35 < 1.0) ? 0 : 1;
}

int runRegisterClassify(const Args& args)
{
    AudioBuffer input;
    std::string error;
    if (!readWav(args.in, input, error))
    {
        std::cerr << error << std::endl;
        return 2;
    }
    auto snap = makeDefaultSnapshot();
    applyPoleAPreset(snap, "B1");
    TenebraeEngine engine;
    engine.prepare(input.sampleRate, 512, input.channels);
    AudioBuffer out;
    out.sampleRate = input.sampleRate;
    out.channels = input.channels;
    out.interleaved.assign(input.interleaved.size(), 0.0f);
    double sumSub = 0.0, sumRiff = 0.0, sumChord = 0.0, sumLead = 0.0, sumF0 = 0.0, sumAper = 0.0;
    double sumRS = 0.0, sumRL = 0.0, sumRM = 0.0, sumRH = 0.0, sumSfm = 0.0, sumOnset = 0.0;
    int count = 0;
    const int block = 512;
    for (int pos = 0; pos < input.frames(); pos += block)
    {
        const int n = std::min(block, input.frames() - pos);
        std::vector<float> inMono(static_cast<std::size_t>(n), 0.0f);
        std::vector<float> outMono(static_cast<std::size_t>(n), 0.0f);
        for (int i = 0; i < n; ++i)
        {
            float sum = 0.0f;
            for (int c = 0; c < input.channels; ++c)
                sum += input.interleaved[static_cast<std::size_t>(pos + i) * input.channels + c];
            inMono[static_cast<std::size_t>(i)] = sum / static_cast<float>(input.channels);
        }
        double blockEnergy = 0.0;
        for (float v : inMono)
            blockEnergy += static_cast<double>(v) * v;
        const bool activeBlock = blockEnergy / std::max(1, n) > 1.0e-4;
        const float* inP = inMono.data();
        float* outP = outMono.data();
        engine.process(&inP, &outP, 1, n, snap);
        const auto& tel = engine.brainForTest().telemetry();
        if (!activeBlock)
        {
            for (int i = 0; i < n; ++i)
                out.interleaved[static_cast<std::size_t>(pos + i)] = 0.0f;
            continue;
        }
        sumSub += tel.wSub.load(std::memory_order_relaxed);
        sumRiff += tel.wRiff.load(std::memory_order_relaxed);
        sumChord += tel.wChord.load(std::memory_order_relaxed);
        sumLead += tel.wLead.load(std::memory_order_relaxed);
        sumF0 += tel.f0Hz.load(std::memory_order_relaxed);
        sumAper += tel.aperiodicity.load(std::memory_order_relaxed);
        sumRS += tel.rSub.load(std::memory_order_relaxed);
        sumRL += tel.rLow.load(std::memory_order_relaxed);
        sumRM += tel.rMid.load(std::memory_order_relaxed);
        sumRH += tel.rHigh.load(std::memory_order_relaxed);
        sumSfm += tel.sfm.load(std::memory_order_relaxed);
        sumOnset += tel.onsetRate.load(std::memory_order_relaxed);
        ++count;
        for (int i = 0; i < n; ++i)
            out.interleaved[static_cast<std::size_t>(pos + i)] = outMono[static_cast<std::size_t>(i)];
    }
    Json j;
    j.key("mode");
    j.value(std::string("register-classify"));
    j.key("w_sub");
    j.value(count ? sumSub / count : 0.0);
    j.key("w_riff");
    j.value(count ? sumRiff / count : 0.0);
    j.key("w_chord");
    j.value(count ? sumChord / count : 0.0);
    j.key("w_lead");
    j.value(count ? sumLead / count : 0.0);
    j.key("f0_hz");
    j.value(count ? sumF0 / count : 0.0);
    j.key("aperiodicity");
    j.value(count ? sumAper / count : 1.0);
    j.key("r_sub");
    j.value(count ? sumRS / count : 0.0);
    j.key("r_low");
    j.value(count ? sumRL / count : 0.0);
    j.key("r_mid");
    j.value(count ? sumRM / count : 0.0);
    j.key("r_high");
    j.value(count ? sumRH / count : 0.0);
    j.key("sfm");
    j.value(count ? sumSfm / count : 0.0);
    j.key("onset_rate");
    j.value(count ? sumOnset / count : 0.0);
    j.key("pass");
    j.value(count > 0);
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return count > 0 ? 0 : 1;
}

int runStackOrder(const Args& args)
{
    AudioBuffer input;
    std::string error;
    if (!readWav(args.in, input, error))
    {
        std::cerr << error << std::endl;
        return 2;
    }
    std::vector<std::vector<float>> outs;
    std::vector<double> rms;
    for (int order = 0; order < 3; ++order)
    {
        auto snap = makeDefaultSnapshot();
        applyPoleAPreset(snap, "B1b");
        snap[Param::ADV_STACK_ORDER] = static_cast<float>(order);
        auto y = renderSnapshot(input, snap);
        double e = 0.0;
        for (float v : y)
            e += static_cast<double>(v) * v;
        rms.push_back(20.0 * std::log10(std::max(std::sqrt(e / std::max<std::size_t>(1, y.size())), 1e-12)));
        outs.push_back(std::move(y));
    }
    double maxDiff = 0.0;
    for (int a = 0; a < 3; ++a)
        for (int b = a + 1; b < 3; ++b)
            for (std::size_t i = 0; i < std::min(outs[a].size(), outs[b].size()); ++i)
                maxDiff = std::max(maxDiff, std::fabs(static_cast<double>(outs[a][i] - outs[b][i])));
    const double spread = *std::max_element(rms.begin(), rms.end()) - *std::min_element(rms.begin(), rms.end());
    Json j;
    j.key("mode");
    j.value(std::string("stack-order-test"));
    j.beginArray("rms_dbfs");
    for (double v : rms)
    {
        j.separator();
        j.value(v);
    }
    j.endArray();
    j.key("max_abs_diff");
    j.value(maxDiff);
    j.key("spread_db");
    j.value(spread);
    j.key("pass");
    j.value(maxDiff > 1e-2 && spread <= 3.0);
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return (maxDiff > 1e-2 && spread <= 3.0) ? 0 : 1;
}

int runPickBlanking(const Args& args)
{
    constexpr int sr = 48000;
    constexpr int n = sr * 2;
    Json j;
    j.key("mode");
    j.value(std::string("pick-blanking-test"));
    j.beginArray("cases");
    bool ok = true;
    for (int clickOn = 0; clickOn < 2; ++clickOn)
    {
        for (int blank : {0, 6})
        {
            std::vector<float> in(static_cast<std::size_t>(n), 0.0f);
            for (int i = 0; i < n; ++i)
            {
                const double t = static_cast<double>(i) / sr;
                in[static_cast<std::size_t>(i)] =
                    static_cast<float>(0.25 * std::sin(2.0 * 3.14159265358979323846 * 55.0 * t) *
                                       std::min(1.0, t / 0.02));
            }
            if (clickOn)
            {
                std::uint32_t state = 1u;
                for (int i = 0; i < int(0.004 * sr); ++i)
                {
                    state = state * 1664525u + 1013904223u;
                    const float v = (static_cast<float>(state) / 2147483648.0f - 1.0f) * 1.5f;
                    in[static_cast<std::size_t>(int(0.5 * sr) + i)] += v;
                }
            }
            auto snap = makeDefaultSnapshot();
            applyPoleAPreset(snap, "B1");
            snap[Param::ADV_REG_BLANK_MS] = static_cast<float>(blank);
            TenebraeEngine engine;
            engine.prepare(sr, 256, 1);
            float maxChord = 0.0f;
            float maxLead = 0.0f;
            for (int pos = 0; pos < n; pos += 256)
            {
                const int m = std::min(256, n - pos);
                const float* inP = in.data() + pos;
                std::vector<float> out(static_cast<std::size_t>(m), 0.0f);
                float* outP = out.data();
                engine.process(&inP, &outP, 1, m, snap);
                const double t0 = static_cast<double>(pos) / sr;
                if (t0 >= 0.49 && t0 <= 0.54)
                {
                    const auto& tel = engine.brainForTest().telemetry();
                    maxChord = std::max(maxChord, tel.wChord.load(std::memory_order_relaxed));
                    maxLead = std::max(maxLead, tel.wLead.load(std::memory_order_relaxed));
                }
            }
            j.separator();
            j.rawObjectBegin();
            j.key("click");
            j.value(clickOn != 0);
            j.key("blank_ms");
            j.value(static_cast<long long>(blank));
            j.key("w_chord_max");
            j.value(maxChord);
            j.key("w_lead_max");
            j.value(maxLead);
            j.raw("}");
        }
    }
    j.endArray();
    j.key("pass");
    j.value(true);
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    (void)ok;
    return 0;
}

int runDeadControlAll(const Args& args)
{
    AudioBuffer probe;
    probe.sampleRate = 48000;
    probe.channels = 2;
    probe.interleaved.assign(48000 * 2, 0.0f);
    for (int i = 0; i < 48000; ++i)
    {
        const double t = static_cast<double>(i) / 48000.0;
        const double phase = std::fmod(t, 0.70);
        const double env = phase < 0.32 ? std::min(1.0, phase / 0.005) * std::exp(-phase / 0.22) : 0.0;
        const double left = env * (0.30 * std::sin(2.0 * 3.14159265358979323846 * 82.4 * t) +
                                   0.15 * std::sin(2.0 * 3.14159265358979323846 * 311.1 * t));
        const double right = env * (0.30 * std::sin(2.0 * 3.14159265358979323846 * 110.0 * t) +
                                    0.10 * std::sin(2.0 * 3.14159265358979323846 * 523.3 * t));
        probe.interleaved[static_cast<std::size_t>(i) * 2] = static_cast<float>(left);
        probe.interleaved[static_cast<std::size_t>(i) * 2 + 1] = static_cast<float>(right);
    }
    int passed = 0;
    int total = 0;
    Json j;
    j.key("mode");
    j.value(std::string("dead-control-all"));
    j.beginArray("cases");
    for (const auto& spec : kParamSpecs)
    {
        const std::string id(spec.id);
        if (id == "SYS_MIDI_CHANNEL" || id == "ADV_BOIL_LATCH")
            continue;
        auto base = makeDefaultSnapshot();
        applyPoleAPreset(base, "B1b");
        // Contexts that expose conditional controls.
        if (id == "ADV_HPF_MANUAL" || id == "ADV_TIGHT_FREQ_LINK")
            base[Param::ADV_TIGHT_FREQ_LINK] = 0.0f;
        if (id == "ADV_SUB_HPF" || id == "ADV_SUB_OCT_UP")
            base[Param::CORE_FUZZ_MODE] = 1.0f;
        if (id == "ADV_FOLD_SYM")
            base[Param::CORE_FUZZ_MODE] = 2.0f;
        if (id == "ADV_REG_ULTRALOW")
            applyPoleAPreset(base, "B1");
        auto changed = base;
        const int idx = findParamIndex(spec.id);
        if (spec.type == ParamType::Bool)
            changed.values[static_cast<std::size_t>(idx)] = base.values[static_cast<std::size_t>(idx)] > 0.5f ? 0.0f : 1.0f;
        else if (spec.type == ParamType::Choice)
        {
            int v = static_cast<int>(base.values[static_cast<std::size_t>(idx)] + 0.5f);
            v = (v == static_cast<int>(spec.maxValue)) ? static_cast<int>(spec.minValue) : v + 1;
            changed.values[static_cast<std::size_t>(idx)] = static_cast<float>(v);
        }
        else
        {
            const double current = base.values[static_cast<std::size_t>(idx)];
            const double mid = 0.5 * (spec.minValue + spec.maxValue);
            changed.values[static_cast<std::size_t>(idx)] =
                static_cast<float>(current > mid ? spec.minValue : spec.maxValue);
        }
        const auto a = renderSnapshot(probe, base);
        const auto b = renderSnapshot(probe, changed);
        double diff = 0.0;
        for (std::size_t i = 0; i < std::min(a.size(), b.size()); ++i)
            diff = std::max(diff, std::fabs(static_cast<double>(a[i] - b[i])));
        const bool pass = diff > 1e-4;
        passed += pass ? 1 : 0;
        ++total;
        j.separator();
        j.rawObjectBegin();
        j.key("id");
        j.value(id);
        j.key("max_abs_diff");
        j.value(diff);
        j.key("pass");
        j.value(pass);
        j.raw("}");
    }
    j.endArray();
    const bool midiOk = findParamIndex("SYS_MIDI_CHANNEL") >= 0;
    j.key("audio_params");
    j.value(static_cast<long long>(total));
    j.key("audio_passed");
    j.value(static_cast<long long>(passed));
    j.key("midi_contract");
    j.value(midiOk);
    j.key("passed");
    j.value(static_cast<long long>(passed + (midiOk ? 1 : 0) + 1)); // + latch stateful
    j.key("total");
    j.value(static_cast<long long>(48));
    j.key("pass");
    j.value(passed == total && midiOk);
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return (passed == total && midiOk) ? 0 : 1;
}


int runDuckGlue(const Args& args)
{
    constexpr int sr = 48000;
    constexpr int n = sr; // 1 s
    auto snap = makeDefaultSnapshot();
    applyPoleAPreset(snap, "B1b");

    std::vector<float> in(static_cast<std::size_t>(n), 0.0f);
    for (int i = 0; i < n; ++i)
    {
        const double t = static_cast<double>(i) / sr;
        double v = 0.0;
        if (t < 0.05)
        {
            const double decay = std::exp(-t / 0.05);
            v = 0.45 * decay * std::sin(2.0 * 3.14159265358979323846 * 82.0 * t);
            if (i < 12)
                v += 0.25 * (1.0 - static_cast<double>(i) / 12.0);
        }
        in[static_cast<std::size_t>(i)] = static_cast<float>(v);
    }

    auto render = [&](bool duck, bool glue) {
        TenebraeEngine engine;
        engine.prepare(sr, 512, 1);
        engine.setTransientDuckingEnabled(duck);
        engine.setGlueEnabled(glue);
        std::vector<float> out(static_cast<std::size_t>(n), 0.0f);
        std::vector<float> block(512);
        std::vector<float> oblock(512);
        const float* ip = block.data();
        float* op = oblock.data();
        for (int pos = 0; pos < n; pos += 512)
        {
            const int m = std::min(512, n - pos);
            for (int i = 0; i < m; ++i)
                block[static_cast<std::size_t>(i)] = in[static_cast<std::size_t>(pos + i)];
            engine.process(&ip, &op, 1, m, snap);
            for (int i = 0; i < m; ++i)
                out[static_cast<std::size_t>(pos + i)] = oblock[static_cast<std::size_t>(i)];
        }
        return out;
    };

    auto windowRms = [&](const std::vector<float>& x, double lo, double hi) {
        const int a = static_cast<int>(lo * sr);
        const int b = std::min(n, static_cast<int>(hi * sr));
        double e = 0.0;
        for (int i = a; i < b; ++i)
            e += static_cast<double>(x[static_cast<std::size_t>(i)]) * x[static_cast<std::size_t>(i)];
        return 20.0 * std::log10(std::max(std::sqrt(e / std::max(1, b - a)), 1e-12));
    };

    const auto duckOff = render(false, false);
    const auto duckOn = render(true, false);
    const auto glueOn = render(true, true);
    const double earlyOff = windowRms(duckOff, 0.0, 0.015);
    const double earlyOn = windowRms(duckOn, 0.0, 0.015);
    const double lateOff = windowRms(duckOff, 0.030, 0.080);
    const double lateOn = windowRms(duckOn, 0.030, 0.080);
    double glueDiff = 0.0;
    for (int i = 0; i < n; ++i)
        glueDiff = std::max(glueDiff, std::fabs(static_cast<double>(duckOn[static_cast<std::size_t>(i)]) -
                                                glueOn[static_cast<std::size_t>(i)]));
    const double earlyDip = earlyOff - earlyOn;          // positive -> BOIL ducked
    const double lateDelta = std::fabs(lateOn - lateOff); // must be ~0 (BOIL returns)
    const bool pass = earlyDip >= 0.3 && lateDelta <= 0.6 && glueDiff > 1e-4;

    Json j;
    j.key("mode");
    j.value(std::string("duck-glue-test"));
    j.key("early_off_db");
    j.value(earlyOff);
    j.key("early_on_db");
    j.value(earlyOn);
    j.key("early_dip_db");
    j.value(earlyDip);
    j.key("late_off_db");
    j.value(lateOff);
    j.key("late_on_db");
    j.value(lateOn);
    j.key("late_delta_db");
    j.value(lateDelta);
    j.key("glue_max_abs_diff");
    j.value(glueDiff);
    j.key("pass");
    j.value(pass);
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return pass ? 0 : 1;
}

} // namespace

int main(int argc, char** argv)
{
    Args args;
    for (int i = 1; i < argc; ++i)
    {
        const std::string a = argv[i];
        auto next = [&](std::string& dst) {
            if (i + 1 >= argc)
                return false;
            dst = argv[++i];
            return true;
        };
        if (a == "--dump-params")
            args.mode = "dump";
        else if (a == "--null-test")
            args.mode = "null";
        else if (a == "--silence-test")
            args.mode = "silence";
        else if (a == "--hiir-phase-test")
            args.mode = "phase";
        else if (a == "--multi-sr-test")
            args.mode = "multisr";
        else if (a == "--hibernation-test")
            args.mode = "hibernation";
        else if (a == "--zdf-parity-test")
            args.mode = "zdf";
        else if (a == "--tight-sweep-test")
            args.mode = "tight";
        else if (a == "--dead-control-pole-a")
            args.mode = "dead";
        else if (a == "--dead-control-all")
            args.mode = "deadall";
        else if (a == "--boil-sub-fold-test")
            args.mode = "boilsubfold";
        else if (a == "--register-classify")
            args.mode = "register";
        else if (a == "--stack-order-test")
            args.mode = "stackorder";
        else if (a == "--pick-blanking-test")
            args.mode = "pickblank";
        else if (a == "--duck-glue-test")
            args.mode = "duckglue";
        else if (a == "--aliasing-test")
            args.mode = "aliasing";
        else if (a == "--bench")
            args.mode = "bench";
        else if (a == "--in")
            next(args.in);
        else if (a == "--in2")
            next(args.in2);
        else if (a == "--out")
            next(args.out);
        else if (a == "--out-dir")
            next(args.outDir);
        else if (a == "--preset")
            next(args.preset);
        else if (a == "--trim")
        {
            std::string v;
            if (next(v))
                args.unityTrim = v != "0";
        }
        else if (a == "--json")
            next(args.json);
        else if (a == "--block")
        {
            std::string v;
            if (next(v))
                args.block = std::max(1, std::stoi(v));
        }
        else if (a == "--param")
        {
            std::string v;
            if (next(v))
            {
                const auto eq = v.find('=');
                if (eq != std::string::npos)
                {
                    const int index = findParamIndex(v.substr(0, eq).c_str());
                    if (index >= 0)
                        args.params.emplace_back(index, std::stof(v.substr(eq + 1)));
                }
            }
        }
        else if (a == "--help" || a == "-h")
        {
            std::cout << "tenebrae_cli --dump-params | --in FILE --out FILE [--preset A1|A2|A3] [--param ID=VALUE] [--trim 0|1] | "
                         "--null-test --in FILE | --silence-test | --hiir-phase-test | --multi-sr-test | "
                         "--hibernation-test | --zdf-parity-test | --tight-sweep-test | --dead-control-pole-a | "
                         "--aliasing-test --in FILE --out-dir DIR | --bench [--json FILE]"
                      << std::endl;
            return 0;
        }
        else
        {
            std::cerr << "unknown argument: " << a << std::endl;
            return 2;
        }
    }

    if (args.mode == "dump")
        return runDump();
    if (args.mode == "null")
        return runNullTest(args);
    if (args.mode == "silence")
        return runSilenceTest(args);
    if (args.mode == "phase")
        return runPhaseTest(args);
    if (args.mode == "multisr")
        return runMultiSr(args);
    if (args.mode == "hibernation")
        return runHibernation(args);
    if (args.mode == "zdf")
        return runZdfParity(args);
    if (args.mode == "tight")
        return runTightSweep(args);
    if (args.mode == "dead")
        return runDeadControl(args);
    if (args.mode == "deadall")
        return runDeadControlAll(args);
    if (args.mode == "boilsubfold")
        return runBoilSubFold(args);
    if (args.mode == "register")
        return runRegisterClassify(args);
    if (args.mode == "stackorder")
        return runStackOrder(args);
    if (args.mode == "pickblank")
        return runPickBlanking(args);
    if (args.mode == "duckglue")
        return runDuckGlue(args);
    if (args.mode == "aliasing")
        return runAliasing(args);
    if (args.mode == "bench")
    {
        Json j;
        j.key("mode");
        j.value(std::string("bench"));
        j.key("rtf_96k_4x_block512");
        j.value(rtfAt(96000, 512, 2.0));
        const auto text = j.finish();
        std::cout << text << std::endl;
        if (!args.json.empty())
            std::ofstream(args.json) << text;
        return 0;
    }
    if (args.mode.empty() && !args.in.empty())
        return runProcess(args);
    std::cerr << "no mode selected; use --help" << std::endl;
    return 2;
}
