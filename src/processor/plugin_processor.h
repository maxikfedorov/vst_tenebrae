#pragma once

#include <juce_audio_processors/juce_audio_processors.h>

#include "parameter_registry.h"
#include "midi_cc_router.h"
#include "preset_manager.h"
#include "tenebrae_engine.h"

#include <cmath>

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
    bool acceptsMidi() const override { return true; }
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
    juce::UndoManager& undoManager() noexcept { return undoManager_; }
    PresetManager& presets() noexcept { return *presets_; }
    MidiCcRouter& midiCcRouter() noexcept { return midiCcRouter_; }
    const MidiCcRouter& midiCcRouter() const noexcept { return midiCcRouter_; }
    const RegisterTelemetry& registerTelemetry() const noexcept { return engine_.registerTelemetry(); }
    float snapshotValueForTest(int index) const noexcept
    {
        return (index >= 0 && index < static_cast<int>(kParamCount))
                   ? snapshot_.values[(size_t) index] : 0.0f;
    }

    float inputPeakDb() const noexcept { return engine_.inputPeakDb(); }
    float outputPeakDb() const noexcept { return engine_.outputPeakDb(); }
    float reactiveLevelDb() const noexcept { return engine_.outputPeakDb(); }
    /** Linear 0..1 output level used by the Top Bar 20 Hz wake-up check. */
    float getReactiveLevel() const noexcept
    {
        const float db = engine_.outputPeakDb();
        return db <= -160.0f ? 0.0f : std::pow(10.0f, db / 20.0f);
    }

    bool loadPreset(int index);
    bool loadPreviousPreset();
    bool loadNextPreset();
    bool saveUserPreset(const juce::String& name);
    bool isPresetDirty() const;
    juce::String currentPresetName() const;

    void toggleAB();
    void copyActiveSlotToOther();
    bool isShowingB() const noexcept { return showingB_; }

    bool isMixLocked() const noexcept { return mixLocked_; }
    void setMixLocked(bool locked) noexcept { mixLocked_ = locked; }

    bool isPoleBUnityTrimEnabled() const noexcept { return poleBUnityTrim_; }
    void setPoleBUnityTrimEnabled(bool enabled) noexcept
    {
        poleBUnityTrim_ = enabled;
        engine_.setPoleBUnityTrimEnabled(enabled);
    }

    bool reactiveArtworkEnabled() const noexcept { return reactiveArtwork_; }
    void setReactiveArtworkEnabled(bool enabled);
    bool tooltipsEnabled() const noexcept { return tooltips_; }
    void setTooltipsEnabled(bool enabled);

    int uiScalePercent() const noexcept { return uiScale_; }
    void setUiScalePercent(int percent);

private:
    juce::String presetSignature() const;

    juce::AudioProcessorValueTreeState apvts_;
    juce::UndoManager undoManager_;
    TenebraeEngine engine_;
    ParameterSnapshot snapshot_ = makeDefaultSnapshot();
    std::array<std::atomic<float>*, static_cast<std::size_t>(kParamCount)> rawParameters_{};
    MidiCcRouter midiCcRouter_;

    std::unique_ptr<juce::PropertiesFile> properties_;
    std::unique_ptr<PresetManager> presets_;
    juce::ValueTree slotA_, slotB_;
    bool showingB_ = false;
    bool mixLocked_ = false;
    bool poleBUnityTrim_ = true;
    bool reactiveArtwork_ = true;
    bool tooltips_ = true;
    int uiScale_ = 100;
    juce::String loadedSignature_;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(TenebraeAudioProcessor)
};
} // namespace tenebrae
