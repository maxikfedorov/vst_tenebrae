#pragma once

#include <juce_audio_processors/juce_audio_processors.h>

#include "parameter_registry.h"
#include "tenebrae_engine.h"

namespace tenebrae
{
class TenebraeAudioProcessor : public juce::AudioProcessor
{
public:
    TenebraeAudioProcessor();
    ~TenebraeAudioProcessor() override;

    void prepareToPlay(double sampleRate, int samplesPerBlock) override;
    void releaseResources() override;
    bool isBusesLayoutSupported(const BusesLayout& layouts) const override;
    void processBlock(juce::AudioBuffer<float>& buffer, juce::MidiBuffer& midiMessages) override;

    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override { return true; }

    const juce::String getName() const override { return "Tenebrae"; }
    bool acceptsMidi() const override { return false; }
    bool producesMidi() const override { return false; }
    bool isMidiEffect() const override { return false; }
    double getTailLengthSeconds() const override { return 0.0; }

    int getNumPrograms() override { return 1; }
    int getCurrentProgram() override { return 0; }
    void setCurrentProgram(int) override {}
    const juce::String getProgramName(int) override { return {}; }
    void changeProgramName(int, const juce::String&) override {}

    void getStateInformation(juce::MemoryBlock& destData) override;
    void setStateInformation(const void* data, int sizeInBytes) override;

    juce::AudioProcessorValueTreeState& parameters() noexcept { return apvts_; }

private:
    juce::AudioProcessorValueTreeState apvts_;
    juce::UndoManager undoManager_;
    TenebraeEngine engine_;
    ParameterSnapshot snapshot_ = makeDefaultSnapshot();
    std::array<std::atomic<float>*, static_cast<std::size_t>(kParamCount)> rawParameters_{};

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(TenebraeAudioProcessor)
};
} // namespace tenebrae
