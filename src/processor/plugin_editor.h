#pragma once

#include <juce_audio_processors/juce_audio_processors.h>

#include "layout_loader.h"
#include "sprite_mip_cache.h"

namespace tenebrae
{
class TenebraeAudioProcessor;
class RotaryKnob;
class ToggleSwitch3Way;
class FootswitchButton;
class GlowLed;
class TopSystemBar;

class TenebraeAudioProcessorEditor : public juce::AudioProcessorEditor,
                                    private juce::Timer,
                                    private juce::AudioProcessorValueTreeState::Listener
{
public:
    explicit TenebraeAudioProcessorEditor(TenebraeAudioProcessor& processor);
    ~TenebraeAudioProcessorEditor() override;

    void paint(juce::Graphics&) override;
    void resized() override;

    // Snapshot / numeric-audit hooks (no live user interaction).
    void setSnapshotState(const juce::String& state, float reactive01);
    void setSnapshotFuzz(int index);
    void setSnapshotRegister(int index);
    void setSnapshotFootswitchPressed(bool pressed);
    void setSnapshotPresetName(const juce::String& name);
    void setSnapshotMeters(float inDb, float outDb);
    void setEditorScalePercent(int percent);
    juce::String currentArtState() const { return targetState_; }

    /** 4B-fix: the Top Bar's 20 Hz meter timer wakes this 60 FPS artwork timer
        when fresh audio appears after the faceplate has gone idle. */
    bool isArtworkAnimationActive() const noexcept { return isTimerRunning(); }
    void ensureArtworkAnimation();

private:
    struct LookAndFeelHolder;

    void timerCallback() override;
    void parameterChanged(const juce::String& parameterID, float newValue) override;
    juce::String computeTargetState() const;
    void applyLayout();
    void refreshFromParameters();
    void drawUnderglow(juce::Graphics&, juce::Rectangle<float>, juce::Colour, float);
    void drawEmissiveBloom(juce::Graphics&, juce::Rectangle<float>, const juce::String&,
                           float, float);

    TenebraeAudioProcessor& proc;
    const LayoutData& layout;
    SpriteMipCache mips;
    std::unique_ptr<LookAndFeelHolder> lookAndFeel_;
    std::unique_ptr<TopSystemBar> topBar;
    std::unique_ptr<juce::TooltipWindow> tooltipWindow;

    juce::OwnedArray<RotaryKnob> knobs;
    std::unique_ptr<RotaryKnob> fuzzKnob;
    std::unique_ptr<ToggleSwitch3Way> toggle;
    juce::OwnedArray<FootswitchButton> footswitches;
    juce::OwnedArray<GlowLed> leds;

    float designScale = 1.0f;
    float fadeProgress = 1.0f;
    juce::String fromState { "v1" }, targetState_ { "v1" };
    float smoothedReactive = 0.0f;
    double lastTimerMs = 0.0;

    juce::String forcedState;
    float forcedReactive01 = -1.0f;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(TenebraeAudioProcessorEditor)
};
} // namespace tenebrae
