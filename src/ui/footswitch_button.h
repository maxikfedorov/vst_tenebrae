#pragma once

#include <juce_audio_processors/juce_audio_processors.h>

#include "layout_loader.h"
#include "sprite_mip_cache.h"

namespace tenebrae
{
/** CLANK / BOIL footswitch, variant A.

    The chrome ring is baked into the plate; this control draws the dark-steel
    well backing, the fs_button cap, its live shadow and the approved press
    animation (scale 0.955, dy +1.1 px, brightness 0.84). ADv_BOIL_LATCH=false
    turns the right switch into a momentary hold.
*/
class FootswitchButton : public juce::Component,
                         public juce::SettableTooltipClient,
                         private juce::Timer
{
public:
    FootswitchButton(juce::AudioProcessorValueTreeState&, const FootswitchSpec&,
                     SpriteMipCache&, bool alwaysLatch,
                     const juce::String& latchParamId = {});

    void paint(juce::Graphics&) override;
    bool hitTest(int x, int y) override;

    void mouseDown(const juce::MouseEvent&) override;
    void mouseUp(const juce::MouseEvent&) override;
    void mouseDoubleClick(const juce::MouseEvent&) override;
    void mouseExit(const juce::MouseEvent&) override;

    void setDesignScale(float scale) { designScale = scale; repaint(); }
    void setPresetValueProvider(std::function<bool(const juce::String&, float&)> provider)
    {
        presetValueProvider = std::move(provider);
    }
    void setPressedForSnapshot(bool pressed);
    void snapAnimationToTarget();
    void setMidiVisualState(bool mapped, bool learning)
    {
        midiMapped = mapped;
        midiLearning = learning;
        repaint();
    }
    std::function<void(const juce::String&)> onContextMenu;

private:
    bool latchMode() const;
    void setParam(bool on, bool complete);
    void updateTarget();
    void timerCallback() override;

    juce::AudioProcessorValueTreeState& apvts;
    juce::RangedAudioParameter* param = nullptr;
    juce::RangedAudioParameter* latchParam = nullptr;
    juce::ParameterAttachment attachment;
    SpriteMipCache& mips;
    FootswitchSpec control;
    bool alwaysLatch = false;

    bool paramOn = false;
    bool mouseHeld = false;
    bool snapshotPressed = false;
    bool snapshotMode = false;
    bool gestureOpen = false;
    bool midiMapped = false;
    bool midiLearning = false;
    float press = 0.0f;
    float targetPress = 0.0f;
    double lastMs = 0.0;
    float designScale = 1.0f;
    std::function<bool(const juce::String&, float&)> presetValueProvider;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(FootswitchButton)
};
} // namespace tenebrae
