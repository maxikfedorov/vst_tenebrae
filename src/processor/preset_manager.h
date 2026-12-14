#pragma once

#include <juce_audio_processors/juce_audio_processors.h>
#include <map>
#include <vector>

namespace tenebrae
{
/** Factory (embedded presets_4b.json) + user presets (PropertiesFile). */
class PresetManager
{
public:
    PresetManager(juce::AudioProcessorValueTreeState&, juce::PropertiesFile* properties);

    void load();
    juce::StringArray names() const;
    int count() const noexcept { return (int) presets.size(); }
    int currentIndex() const noexcept { return current; }
    juce::String currentName() const;

    bool loadIndex(int index, bool preserveMix);
    bool loadPrevious(bool preserveMix);
    bool loadNext(bool preserveMix);
    bool saveUserPreset(const juce::String& name);
    bool removeUserPreset(const juce::String& name);
    int firstUserIndex() const noexcept;
    int factoryPresetCount() const noexcept;
    bool isUserPreset(int index) const noexcept;
    void resetToInit();
    bool valueForParameter(const juce::String& id, float& out) const;

private:
    struct Preset
    {
        juce::String name;
        bool factory = true;
        std::map<juce::String, float> values;
    };

    void apply(const Preset&);
    void parseFactory(const juce::String& json);
    void loadUserPresets();
    juce::String serialiseCurrent() const;

    juce::AudioProcessorValueTreeState& apvts;
    juce::PropertiesFile* props = nullptr;
    std::vector<Preset> presets;
    int current = -1;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(PresetManager)
};
} // namespace tenebrae
