#pragma once

#include <juce_audio_processors/juce_audio_processors.h>

namespace tenebrae
{
class TenebraeAudioProcessorEditor : public juce::AudioProcessorEditor
{
public:
    explicit TenebraeAudioProcessorEditor(juce::AudioProcessor& processor);
    ~TenebraeAudioProcessorEditor() override;

    void paint(juce::Graphics& g) override;

private:
    struct LookAndFeelHolder;

    std::unique_ptr<LookAndFeelHolder> lookAndFeel_;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(TenebraeAudioProcessorEditor)
};
} // namespace tenebrae
