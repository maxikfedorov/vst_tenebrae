// TENEBRAE - minimal deterministic RIFF/WAVE reader and writer.
// Supports PCM 16/24/32-bit, IEEE float32 and WAVE_FORMAT_EXTENSIBLE.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace tenebrae
{

struct AudioBuffer
{
    int sampleRate = 48000;
    int channels = 1;
    std::vector<float> interleaved;

    int frames() const noexcept
    {
        return channels > 0 ? static_cast<int>(interleaved.size() / static_cast<std::size_t>(channels)) : 0;
    }
};

bool readWav(const std::string& path, AudioBuffer& out, std::string& error);
bool writeWavFloat32(const std::string& path, const AudioBuffer& buffer, std::string& error);

// Deinterleave and average stereo to mono; mono passes through.
std::vector<float> toMono(const AudioBuffer& buffer);

} // namespace tenebrae
