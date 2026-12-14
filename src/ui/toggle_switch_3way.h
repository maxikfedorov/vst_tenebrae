#pragma once

#include <juce_audio_processors/juce_audio_processors.h>

#include "layout_loader.h"
#include "sprite_mip_cache.h"

namespace tenebrae
{
/** REGISTER three-position lever: RAW (up) / SMART (centre) / CHORD (down).

    4B-fix2: three complete 256x256 sprites with an integrated hex nut and
    chrome pivot. RAW <-> CHORD uses a 55 ms crossfade through the centre
    sprite; all other changes snap. Clicking the upper/middle/lower third or a
    baked label hitbox selects that detent; clicking the active zone cycles.
*/
class ToggleSwitch3Way : public juce::Component,
                         public juce::SettableTooltipClient,
                         private juce::Timer
{
public:
    ToggleSwitch3Way(juce::AudioProcessorValueTreeState&, const ToggleSpec&,
                     SpriteMipCache&);

    void paint(juce::Graphics&) override;
    bool hitTest(int x, int y) override { juce::ignoreUnused(x, y); return true; }

    void mouseDown(const juce::MouseEvent&) override;
    void mouseDoubleClick(const juce::MouseEvent&) override;

    void setDesignScale(float scale) { designScale = scale; repaint(); }
    void setPresetValueProvider(std::function<bool(const juce::String&, float&)> provider)
    {
        presetValueProvider = std::move(provider);
    }
    void snapAnimationToTarget();
    void setMidiVisualState(bool mapped, bool learning)
    {
        midiMapped = mapped;
        midiLearning = learning;
        repaint();
    }
    std::function<void(const juce::String&)> onContextMenu;
    juce::Point<float> nutCentreLocal() const;

private:
    int indexFromPoint(juce::Point<float>) const;
    void setIndex(int newIndex, bool complete);
    void startTransition(int from, int to);
    void timerCallback() override;
    void ensureTimer();
    void drawSprite(juce::Graphics&, int stateIndex, float alpha);

    juce::AudioProcessorValueTreeState& apvts;
    juce::RangedAudioParameter* param = nullptr;
    juce::ParameterAttachment attachment;
    SpriteMipCache& mips;
    ToggleSpec control;

    int index = 1;
    int visualFrom = 1, visualTo = 1;
    float transitionT = 1.0f;
    bool transitioning = false;
    bool ready = false;
    bool midiMapped = false;
    bool midiLearning = false;
    float designScale = 1.0f;
    std::function<bool(const juce::String&, float&)> presetValueProvider;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(ToggleSwitch3Way)
};
} // namespace tenebrae
