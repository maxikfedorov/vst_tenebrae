// TENEBRAE NAM re-amp utility (Linux only).
//
// Loads a NeuralAmpModelerCore model, applies the physically correct input
// calibration, processes a mono/stereo WAV and writes strict OOD telemetry.
// The final gain convention is:
//     gain_in_db = gain_db + (di_dbu - input_level_dbu)
// so a DI captured at +12 dBu fed into a model trained at +18 dBu is
// attenuated by 6 dB, exactly like the official NAM plugin.
#include "NAM/dsp.h"
#include "NAM/get_dsp.h"
#include "NAM/nam_file.h"

#include "iplug_pi_shim.h"
#include "dsp/ResamplingContainer/ResamplingContainer.h"

#include "wav_io.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <optional>
#include <string>
#include <vector>

using namespace tenebrae;

namespace
{
constexpr double kDefaultDiDbu = 12.0;
constexpr double kNormalizedReferenceDb = -18.0;

struct Options
{
    std::string model;
    std::string input;
    std::string output;
    std::string telemetry;
    std::string outputMode = "normalized";
    double diDbu = kDefaultDiDbu;
    std::optional<double> outDbu;
    double gainDb = 0.0;
    bool gainDbExplicit = false;
    bool strict = false;
    std::optional<double> overrideInDbu;
    int blockSize = 64;
    bool calibrationSelftest = false;
};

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
    void null() { text += "null"; }
    void raw(const std::string& v) { text += v; }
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

double computeInputGainDb(double gainDb, double diDbu, double modelInDbu)
{
    return gainDb + (diDbu - modelInDbu);
}

struct ResampleResult
{
    std::vector<double> samples;
    bool resampled = false;
};

ResampleResult resampleMono(const std::vector<double>& input, double inputRate, double modelRate)
{
    ResampleResult result;
    if (std::abs(inputRate - modelRate) < 0.5)
    {
        result.samples = input;
        return result;
    }
    result.resampled = true;
    const int block = 4096;
    dsp::ResamplingContainer<double, 1, 12> container(modelRate);
    container.Reset(inputRate, block);

    const auto outFrames = static_cast<std::size_t>(
        std::llround(static_cast<double>(input.size()) * modelRate / inputRate));
    const int latency = std::max(0, container.GetLatency());

    std::vector<double> inBlock(static_cast<std::size_t>(block));
    std::vector<double> outBlock(static_cast<std::size_t>(block));
    double* inPtr = inBlock.data();
    double* outPtr = outBlock.data();

    std::vector<double> collected;
    collected.reserve(static_cast<std::size_t>(input.size()) + static_cast<std::size_t>(latency) + block * 4);

    auto func = [](double** in, double** out, int n) {
        for (int i = 0; i < n; ++i)
            out[0][i] = in[0][i];
    };

    std::size_t pos = 0;
    while (pos < input.size())
    {
        const int n = std::min<std::size_t>(block, input.size() - pos);
        std::fill(inBlock.begin(), inBlock.end(), 0.0);
        for (int i = 0; i < n; ++i)
            inBlock[static_cast<std::size_t>(i)] = input[pos + static_cast<std::size_t>(i)];
        container.ProcessBlock(&inPtr, &outPtr, n, func);
        collected.insert(collected.end(), outBlock.begin(), outBlock.begin() + n);
        pos += static_cast<std::size_t>(n);
    }

    // Flush enough silence to push the whole file through the resampler.
    const std::size_t needed = static_cast<std::size_t>(latency) + outFrames + block;
    int guard = 0;
    while (collected.size() < needed && guard < 64)
    {
        std::fill(inBlock.begin(), inBlock.end(), 0.0);
        container.ProcessBlock(&inPtr, &outPtr, block, func);
        collected.insert(collected.end(), outBlock.begin(), outBlock.end());
        ++guard;
    }

    if (collected.size() < static_cast<std::size_t>(latency) + outFrames)
    {
        result.samples.assign(outFrames, 0.0);
        return result;
    }
    result.samples.assign(collected.begin() + latency, collected.begin() + latency + static_cast<long>(outFrames));
    return result;
}

bool runCalibrationSelftest()
{
    Json j;
    j.key("di_dbu_a");
    j.value(12.0);
    j.key("model_in_dbu_a");
    j.value(18.0);
    j.key("gain_in_db_a");
    j.value(computeInputGainDb(0.0, 12.0, 18.0));
    j.key("di_dbu_b");
    j.value(18.0);
    j.key("model_in_dbu_b");
    j.value(12.0);
    j.key("gain_in_db_b");
    j.value(computeInputGainDb(0.0, 18.0, 12.0));
    j.key("pass");
    j.value(std::abs(computeInputGainDb(0.0, 12.0, 18.0) + 6.0) < 1e-9 &&
            std::abs(computeInputGainDb(0.0, 18.0, 12.0) - 6.0) < 1e-9);
    std::cout << j.finish() << std::endl;
    return 0;
}

} // namespace

int main(int argc, char** argv)
{
    Options opt;
    for (int i = 1; i < argc; ++i)
    {
        const std::string a = argv[i];
        auto next = [&](std::string& dst) {
            if (i + 1 >= argc)
                return false;
            dst = argv[++i];
            return true;
        };
        try
        {
            if (a == "--model")
                next(opt.model);
            else if (a == "--in")
                next(opt.input);
            else if (a == "--out")
                next(opt.output);
            else if (a == "--json")
                next(opt.telemetry);
            else if (a == "--di-dbu")
            {
                std::string v;
                if (next(v))
                    opt.diDbu = std::stod(v);
            }
            else if (a == "--out-dbu")
            {
                std::string v;
                if (next(v))
                    opt.outDbu = std::stod(v);
            }
            else if (a == "--gain-db")
            {
                std::string v;
                if (next(v))
                {
                    opt.gainDb = std::stod(v);
                    opt.gainDbExplicit = true;
                }
            }
            else if (a == "--output-mode")
                next(opt.outputMode);
            else if (a == "--override-in-dbu")
            {
                std::string v;
                if (next(v))
                    opt.overrideInDbu = std::stod(v);
            }
            else if (a == "--strict-calibration")
                opt.strict = true;
            else if (a == "--block-size")
            {
                std::string v;
                if (next(v))
                    opt.blockSize = std::clamp(std::stoi(v), 1, 4096);
            }
            else if (a == "--calibration-selftest")
                opt.calibrationSelftest = true;
            else if (a == "--help" || a == "-h")
            {
                std::cout << "nam_reamp_cli --model M.nam --in in.wav --out out.wav [--di-dbu 12] [--out-dbu X] "
                             "[--gain-db 0] [--output-mode normalized|calibrated|raw] [--strict-calibration] "
                             "[--override-in-dbu X] [--block-size 64] [--json telemetry.json]"
                          << std::endl;
                return 0;
            }
            else
            {
                std::cerr << "unknown argument: " << a << std::endl;
                return 2;
            }
        }
        catch (const std::exception& e)
        {
            std::cerr << "bad argument value: " << e.what() << std::endl;
            return 2;
        }
    }

    if (opt.calibrationSelftest)
        return runCalibrationSelftest();

    if (opt.model.empty() || opt.input.empty() || opt.output.empty())
    {
        std::cerr << "--model, --in and --out are required" << std::endl;
        return 2;
    }
    if (opt.outputMode != "normalized" && opt.outputMode != "calibrated" && opt.outputMode != "raw")
    {
        std::cerr << "invalid --output-mode" << std::endl;
        return 2;
    }

    std::string error;
    AudioBuffer input;
    if (!readWav(opt.input, input, error))
    {
        std::cerr << error << std::endl;
        return 2;
    }
    const auto mono = toMono(input);
    std::vector<double> samples(mono.begin(), mono.end());

    nlohmann::json config;
    try
    {
        config = nam::validate_nam_file(opt.model);
    }
    catch (const std::exception& e)
    {
        std::cerr << "NAM validation failed: " << e.what() << std::endl;
        return 3;
    }

    nam::DspLoadOptions loadOptions;
    loadOptions.prewarm = false;
    std::unique_ptr<nam::DSP> dsp;
    try
    {
        dsp = nam::get_dsp(std::filesystem::path(opt.model), loadOptions);
    }
    catch (const std::exception& e)
    {
        std::cerr << "NAM load failed: " << e.what() << std::endl;
        return 3;
    }
    if (!dsp)
    {
        std::cerr << "NAM returned no DSP" << std::endl;
        return 3;
    }
    if (dsp->NumInputChannels() != 1 || dsp->NumOutputChannels() != 1)
    {
        std::cerr << "only 1-in/1-out models are supported" << std::endl;
        return 3;
    }

    double modelRate = dsp->GetExpectedSampleRate();
    if (!(modelRate > 0.0))
        modelRate = input.sampleRate;

    const auto resample = resampleMono(samples, input.sampleRate, modelRate);
    samples = resample.samples;

    dsp->SetPrewarmOnReset(false);
    dsp->Reset(modelRate, 4096);
    dsp->prewarm();

    // Calibration.
    bool fallback = false;
    std::vector<std::string> fallbackReasons;
    std::string source = "metadata";

    bool hasInLevel = dsp->HasInputLevel();
    double modelInLevel = 0.0;
    if (opt.overrideInDbu.has_value())
    {
        modelInLevel = *opt.overrideInDbu;
        hasInLevel = true;
        source = "override";
    }
    else if (hasInLevel)
    {
        modelInLevel = dsp->GetInputLevel();
    }
    else
    {
        fallback = true;
        fallbackReasons.push_back("missing input_level_dbu");
    }

    if (opt.gainDbExplicit)
        source = "manual";

    double gainInDb = opt.gainDb;
    if (hasInLevel)
        gainInDb = computeInputGainDb(opt.gainDb, opt.diDbu, modelInLevel);
    else
        fallbackReasons.push_back("input gain left at 0 dB");

    const double outDbu = opt.outDbu.value_or(opt.diDbu);
    double gainOutDb = 0.0;
    if (opt.outputMode == "calibrated")
    {
        if (dsp->HasOutputLevel())
            gainOutDb = dsp->GetOutputLevel() - outDbu;
        else
        {
            fallback = true;
            fallbackReasons.push_back("missing output_level_dbu");
        }
    }
    else if (opt.outputMode == "normalized")
    {
        if (dsp->HasLoudness())
            gainOutDb = kNormalizedReferenceDb - dsp->GetLoudness();
        else
        {
            fallback = true;
            fallbackReasons.push_back("missing loudness");
        }
    }

    if (opt.strict)
    {
        if (opt.gainDbExplicit)
        {
            std::cerr << "strict calibration rejects manual --gain-db" << std::endl;
            return 4;
        }
        if (!fallbackReasons.empty())
        {
            std::cerr << "strict calibration failed:";
            for (const auto& r : fallbackReasons)
                std::cerr << " " << r;
            std::cerr << std::endl;
            return 4;
        }
    }

    const double gainIn = std::pow(10.0, gainInDb / 20.0);
    const double gainOut = std::pow(10.0, gainOutDb / 20.0);

    std::vector<double> namOut(samples.size(), 0.0);
    std::vector<double> blockIn(static_cast<std::size_t>(opt.blockSize));
    std::vector<double> blockOut(static_cast<std::size_t>(opt.blockSize));
    NAM_SAMPLE* inPtr = blockIn.data();
    NAM_SAMPLE* outPtr = blockOut.data();

    double peakIn = 0.0;
    double maxAbsOut = 0.0;
    double dcSum = 0.0;
    long long oodCount = 0;
    long long nonFinite = 0;
    long long total = 0;

    for (std::size_t offset = 0; offset < samples.size(); offset += static_cast<std::size_t>(opt.blockSize))
    {
        const int n = static_cast<int>(std::min<std::size_t>(static_cast<std::size_t>(opt.blockSize), samples.size() - offset));
        for (int i = 0; i < n; ++i)
        {
            const double x = samples[offset + static_cast<std::size_t>(i)] * gainIn;
            blockIn[static_cast<std::size_t>(i)] = x;
            peakIn = std::max(peakIn, std::fabs(x));
            if (std::fabs(x) > 1.0)
                oodCount += 1;
        }
        dsp->process(&inPtr, &outPtr, n);
        for (int i = 0; i < n; ++i)
        {
            double y = blockOut[static_cast<std::size_t>(i)];
            if (!std::isfinite(y))
            {
                y = 0.0;
                nonFinite += 1;
            }
            y *= gainOut;
            namOut[offset + static_cast<std::size_t>(i)] = y;
            maxAbsOut = std::max(maxAbsOut, std::fabs(y));
            dcSum += y;
            total += 1;
        }
    }

    AudioBuffer outBuffer;
    outBuffer.sampleRate = static_cast<int>(std::llround(modelRate));
    outBuffer.channels = 1;
    outBuffer.interleaved.assign(namOut.begin(), namOut.end());
    if (!writeWavFloat32(opt.output, outBuffer, error))
    {
        std::cerr << error << std::endl;
        return 2;
    }

    const double dcOffset = total > 0 ? dcSum / static_cast<double>(total) : 0.0;
    const auto metadata = config.value("metadata", nlohmann::json::object());

    Json j;
    j.key("model_path");
    j.value(opt.model);
    j.key("output_mode");
    j.value(opt.outputMode);
    j.key("di_dbu");
    j.value(opt.diDbu);
    j.key("out_dbu");
    j.value(outDbu);
    j.key("effective_gain_in_db");
    j.value(gainInDb);
    j.key("effective_gain_out_db");
    j.value(gainOutDb);
    j.key("calibration_source");
    j.value(source);
    j.key("calibration_fallback");
    j.value(fallback);
    j.beginArray("calibration_fallback_reasons");
    for (const auto& r : fallbackReasons)
    {
        j.separator();
        j.value(r);
    }
    j.endArray();
    j.key("ood_fraction");
    j.value(total > 0 ? static_cast<double>(oodCount) / static_cast<double>(total) : 0.0);
    j.key("peak_in_dbfs");
    j.value(peakIn > 0.0 ? 20.0 * std::log10(peakIn) : -1000.0);
    j.key("dc_offset");
    j.value(dcOffset);
    j.key("max_abs_out");
    j.value(maxAbsOut);
    j.key("non_finite_count");
    j.value(nonFinite);
    j.key("input_sample_rate");
    j.value(static_cast<long long>(input.sampleRate));
    j.key("model_sample_rate");
    j.value(modelRate);
    j.key("resampled");
    j.value(resample.resampled);
    j.key("resampler");
    j.value(resample.resampled ? std::string("lanczos_a12") : std::string("none"));
    j.key("frames");
    j.value(static_cast<long long>(namOut.size()));
    j.key("block_size");
    j.value(static_cast<long long>(opt.blockSize));
    j.beginObject("metadata");
    j.key("name");
    if (metadata.contains("name") && metadata["name"].is_string())
        j.value(metadata["name"].get<std::string>());
    else
        j.null();
    j.key("input_level_dbu");
    if (metadata.contains("input_level_dbu") && metadata["input_level_dbu"].is_number())
        j.value(metadata["input_level_dbu"].get<double>());
    else
        j.null();
    j.key("output_level_dbu");
    if (metadata.contains("output_level_dbu") && metadata["output_level_dbu"].is_number())
        j.value(metadata["output_level_dbu"].get<double>());
    else
        j.null();
    j.key("loudness");
    if (metadata.contains("loudness") && metadata["loudness"].is_number())
        j.value(metadata["loudness"].get<double>());
    else
        j.null();
    j.key("version");
    j.value(config.value("version", std::string("")));
    j.key("architecture");
    j.value(config.value("architecture", std::string("")));
    j.key("sample_rate");
    j.value(config.value("sample_rate", 0.0));
    j.endObject();

    const auto text = j.finish();
    std::cout << text << std::endl;
    if (!opt.telemetry.empty())
        std::ofstream(opt.telemetry) << text;

    return nonFinite > 0 ? 1 : 0;
}
