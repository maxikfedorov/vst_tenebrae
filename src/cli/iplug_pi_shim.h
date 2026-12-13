// AudioDSPTools' LanczosResampler.h references iplug::PI but (in the pinned
// NAM v0.7.0 snapshot) the IPlugConstants include is commented out. The upstream
// NAM build supplies this constant; we provide the same value here.
#pragma once

namespace iplug
{
inline constexpr double PI = 3.14159265358979323846;
}

// AudioDSPTools ResamplingContainer.h uses DEFAULT_BLOCK_SIZE in a default
// argument without defining it; the upstream NAM build supplies it.
#ifndef DEFAULT_BLOCK_SIZE
#define DEFAULT_BLOCK_SIZE 512
#endif
