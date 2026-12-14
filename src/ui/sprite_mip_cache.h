#pragma once

#include <juce_graphics/juce_graphics.h>
#include <map>
#include <vector>

namespace tenebrae
{
/** Synchronous embedded-sprite cache.

    Every raster asset is decoded exactly once in loadAll() on the message
    thread before the first paint. Rotated/scaled sprites request a mip whose
    width is >= target * physicalScale * 2, so the software renderer always
    downsamples. The three full-plate JPEGs receive the alpha channel of
    pedal_body.png here, once, so paint() only blits an already-masked image.
*/
class SpriteMipCache
{
public:
    SpriteMipCache() = default;

    void loadAll();
    bool isLoaded() const noexcept { return loaded; }

    juce::Image get(const juce::String& assetName, float targetPx,
                    float pixelScale = 1.0f, float oversample = 1.0f) const;
    juce::Image getSource(const juce::String& assetName) const;
    bool contains(const juce::String& assetName) const;
    float sourceWidth(const juce::String& assetName) const;

    /** Alpha-masked plate source (body alpha already applied). */
    juce::Image plate(const juce::String& state) const;

private:
    struct Entry
    {
        juce::Image source;
        std::vector<std::pair<int, juce::Image>> levels;
    };

    void add(const juce::String& name, juce::Image source, bool buildLevels = true);
    void buildLevels(Entry&) const;

    std::map<juce::String, Entry> entries;
    bool loaded = false;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(SpriteMipCache)
};
} // namespace tenebrae
