// TENEBRAE offline CLI: registry dump, file processing and invariant tests.
#include "parameter_registry.h"
#include "tenebrae_engine.h"
#include "wav_io.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <complex>
#include <cstdio>
#include <cstring>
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
    std::string out;
    std::string json;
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
    for (const auto& p : args.params)
        snapshot.values[static_cast<std::size_t>(p.first)] = p.second;

    TenebraeEngine engine;
    engine.prepare(input.sampleRate, args.block, input.channels);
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

int runPhaseTest(const Args& args)
{
    constexpr int sampleRate = 48000;
    constexpr int n = 65536;
    constexpr double impulseAmplitude = 0.1;
    AudioBuffer impulse;
    impulse.sampleRate = sampleRate;
    impulse.channels = 1;
    impulse.interleaved.assign(n, 0.0f);
    impulse.interleaved[4096] = static_cast<float>(impulseAmplitude); // after the 8 ms fade-in

    auto snapshot = makeDefaultSnapshot();
    snapshot[Param::CORE_CLANK_ON] = 1.0f;
    snapshot[Param::SYS_MIX] = 50.0f;
    snapshot[Param::SYS_OUTPUT] = 0.0f;
    snapshot[Param::CORE_PUSH] = 0.0f;

    TenebraeEngine engine;
    engine.prepare(sampleRate, 4096, 1);
    AudioBuffer output;
    processBuffer(engine, snapshot, impulse, output, 4096);

    std::vector<std::complex<double>> spectrum(output.interleaved.begin(), output.interleaved.end());
    fft(spectrum);

    double minDb = 1e9;
    double maxDb = -1e9;
    double maxDeviation = 0.0;
    for (int bin = 1; bin < n / 2; ++bin)
    {
        const double freq = static_cast<double>(bin) * sampleRate / n;
        if (freq < 100.0 || freq > 14000.0)
            continue;
        const double mag = std::abs(spectrum[static_cast<std::size_t>(bin)]);
        const double db = mag > 0.0 ? 20.0 * std::log10(mag / impulseAmplitude) : -1000.0;
        minDb = std::min(minDb, db);
        maxDb = std::max(maxDb, db);
        maxDeviation = std::max(maxDeviation, std::fabs(db));
    }
    const double ripple = maxDb - minDb;
    Json j;
    j.key("mode");
    j.value(std::string("hiir-phase-test"));
    j.key("min_db");
    j.value(minDb);
    j.key("max_db");
    j.value(maxDb);
    j.key("ripple_db");
    j.value(ripple);
    j.key("max_abs_deviation_db");
    j.value(maxDeviation);
    j.key("pass");
    j.value(ripple < 0.5);
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return ripple < 0.5 ? 0 : 1;
}

double rtfAt(int sampleRate, int block, double seconds)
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
    snapshot[Param::CORE_CLANK_ON] = 1.0f;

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

int runMultiSr(const Args& args)
{
    const int rates[] = {44100, 48000, 96000, 192000};
    const int blocks[] = {16, 64, 512, 2048};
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
            snapshot[Param::CORE_CLANK_ON] = 1.0f;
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
    j.key("rtf_96k_4x_block512");
    j.value(rtfAt(96000, 512, 2.0));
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

    Json j;
    j.key("mode");
    j.value(std::string("hibernation-test"));
    j.key("sleep_transitions");
    j.value(static_cast<long long>(diag.sleepTransitions));
    j.key("wake_transitions");
    j.value(static_cast<long long>(diag.wakeTransitions));
    j.key("pass");
    j.value(diag.sleepTransitions >= 3 && diag.wakeTransitions >= 3);
    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!args.json.empty())
        std::ofstream(args.json) << text;
    return (diag.sleepTransitions >= 3 && diag.wakeTransitions >= 3) ? 0 : 1;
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
        else if (a == "--bench")
            args.mode = "bench";
        else if (a == "--in")
            next(args.in);
        else if (a == "--out")
            next(args.out);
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
            std::cout << "tenebrae_cli --dump-params | --in FILE --out FILE [--param ID=VALUE] | "
                         "--null-test --in FILE | --silence-test | --hiir-phase-test | --multi-sr-test | "
                         "--hibernation-test | --bench [--json FILE]"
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
