#include "wav_io.h"

#include <cstring>
#include <fstream>
#include <limits>

namespace tenebrae
{
namespace
{
std::uint32_t readU32(const unsigned char* p)
{
    return static_cast<std::uint32_t>(p[0]) | (static_cast<std::uint32_t>(p[1]) << 8) |
           (static_cast<std::uint32_t>(p[2]) << 16) | (static_cast<std::uint32_t>(p[3]) << 24);
}
std::uint16_t readU16(const unsigned char* p)
{
    return static_cast<std::uint16_t>(p[0]) | static_cast<std::uint16_t>(p[1] << 8);
}
} // namespace

bool readWav(const std::string& path, AudioBuffer& out, std::string& error)
{
    std::ifstream file(path, std::ios::binary);
    if (!file)
    {
        error = "cannot open file: " + path;
        return false;
    }
    file.seekg(0, std::ios::end);
    const auto total = static_cast<std::size_t>(file.tellg());
    file.seekg(0, std::ios::beg);
    std::vector<unsigned char> data(total);
    if (total > 0 && !file.read(reinterpret_cast<char*>(data.data()), static_cast<std::streamsize>(total)))
    {
        error = "cannot read file: " + path;
        return false;
    }
    if (total < 12 || std::memcmp(data.data(), "RIFF", 4) != 0 || std::memcmp(data.data() + 8, "WAVE", 4) != 0)
    {
        error = "not a RIFF/WAVE file: " + path;
        return false;
    }

    std::uint16_t format = 0;
    std::uint16_t channels = 0;
    std::uint32_t sampleRate = 0;
    std::uint16_t bits = 0;
    const unsigned char* audio = nullptr;
    std::size_t audioBytes = 0;

    std::size_t pos = 12;
    while (pos + 8 <= data.size())
    {
        const auto* chunk = data.data() + pos;
        const std::uint32_t size = readU32(chunk + 4);
        const std::size_t body = pos + 8;
        if (body + size > data.size())
            break;
        if (std::memcmp(chunk, "fmt ", 4) == 0 && size >= 16)
        {
            format = readU16(data.data() + body);
            channels = readU16(data.data() + body + 2);
            sampleRate = readU32(data.data() + body + 4);
            bits = readU16(data.data() + body + 14);
            if (format == 0xFFFE && size >= 40)
            {
                // WAVE_FORMAT_EXTENSIBLE: sub-format GUID starts at byte 24.
                format = readU16(data.data() + body + 24);
            }
        }
        else if (std::memcmp(chunk, "data", 4) == 0)
        {
            audio = data.data() + body;
            audioBytes = size;
        }
        pos = body + size + (size & 1u);
    }

    if (audio == nullptr || channels == 0 || bits == 0 || sampleRate == 0)
    {
        error = "missing fmt/data chunks: " + path;
        return false;
    }
    if (format != 1 && format != 3)
    {
        error = "unsupported WAV format tag";
        return false;
    }
    const int bytesPerSample = bits / 8;
    if (bytesPerSample <= 0)
    {
        error = "invalid bit depth";
        return false;
    }
    const std::size_t frameBytes = static_cast<std::size_t>(bytesPerSample) * channels;
    const std::size_t frames = audioBytes / frameBytes;

    out.sampleRate = static_cast<int>(sampleRate);
    out.channels = channels;
    out.interleaved.resize(frames * channels);

    for (std::size_t f = 0; f < frames; ++f)
    {
        for (int c = 0; c < channels; ++c)
        {
            const auto offset = f * frameBytes + static_cast<std::size_t>(c) * bytesPerSample;
            float sample = 0.0f;
            if (format == 3 && bits == 32)
            {
                std::memcpy(&sample, audio + offset, 4);
            }
            else if (format == 1 && bits == 16)
            {
                std::int16_t v = 0;
                std::memcpy(&v, audio + offset, 2);
                sample = static_cast<float>(v) / 32768.0f;
            }
            else if (format == 1 && bits == 24)
            {
                const int v = (static_cast<int>(audio[offset + 2]) << 16) | (static_cast<int>(audio[offset + 1]) << 8) |
                              static_cast<int>(audio[offset]);
                const int signedV = (v & 0x800000) ? (v - 0x1000000) : v;
                sample = static_cast<float>(signedV) / 8388608.0f;
            }
            else if (format == 1 && bits == 32)
            {
                std::int32_t v = 0;
                std::memcpy(&v, audio + offset, 4);
                sample = static_cast<float>(v) / 2147483648.0f;
            }
            else
            {
                error = "unsupported WAV sample encoding";
                return false;
            }
            out.interleaved[f * channels + static_cast<std::size_t>(c)] = sample;
        }
    }
    return true;
}

bool writeWavFloat32(const std::string& path, const AudioBuffer& buffer, std::string& error)
{
    if (buffer.channels <= 0)
    {
        error = "invalid channel count";
        return false;
    }
    std::ofstream file(path, std::ios::binary);
    if (!file)
    {
        error = "cannot create file: " + path;
        return false;
    }
    const std::uint32_t dataBytes = static_cast<std::uint32_t>(buffer.interleaved.size() * sizeof(float));
    const std::uint32_t riffSize = 36 + dataBytes;
    auto writeU32 = [&file](std::uint32_t v) {
        const unsigned char b[4] = {static_cast<unsigned char>(v & 0xFF), static_cast<unsigned char>((v >> 8) & 0xFF),
                                    static_cast<unsigned char>((v >> 16) & 0xFF),
                                    static_cast<unsigned char>((v >> 24) & 0xFF)};
        file.write(reinterpret_cast<const char*>(b), 4);
    };
    auto writeU16 = [&file](std::uint16_t v) {
        const unsigned char b[2] = {static_cast<unsigned char>(v & 0xFF), static_cast<unsigned char>((v >> 8) & 0xFF)};
        file.write(reinterpret_cast<const char*>(b), 2);
    };
    file.write("RIFF", 4);
    writeU32(riffSize);
    file.write("WAVE", 4);
    file.write("fmt ", 4);
    writeU32(16);
    writeU16(3); // IEEE float
    writeU16(static_cast<std::uint16_t>(buffer.channels));
    writeU32(static_cast<std::uint32_t>(buffer.sampleRate));
    writeU32(static_cast<std::uint32_t>(buffer.sampleRate * buffer.channels * 4));
    writeU16(static_cast<std::uint16_t>(buffer.channels * 4));
    writeU16(32);
    file.write("data", 4);
    writeU32(dataBytes);
    file.write(reinterpret_cast<const char*>(buffer.interleaved.data()), dataBytes);
    return static_cast<bool>(file);
}

std::vector<float> toMono(const AudioBuffer& buffer)
{
    const int frames = buffer.frames();
    std::vector<float> mono(static_cast<std::size_t>(frames));
    if (buffer.channels == 1)
    {
        mono = buffer.interleaved;
        return mono;
    }
    for (int f = 0; f < frames; ++f)
    {
        float sum = 0.0f;
        for (int c = 0; c < buffer.channels; ++c)
            sum += buffer.interleaved[static_cast<std::size_t>(f) * buffer.channels + static_cast<std::size_t>(c)];
        mono[static_cast<std::size_t>(f)] = sum / static_cast<float>(buffer.channels);
    }
    return mono;
}

} // namespace tenebrae
