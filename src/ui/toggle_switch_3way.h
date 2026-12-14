#pragma once

#include <juce_audio_processors/juce_audio_processors.h>

#include "layout_loader.h"
#include "sprite_mip_cache.h"

namespace tenebrae
{
/** REGISTER three-position lever: RAW (up) / SMART (centre) / CHORD (down).

    Variant B: the native baked chrome nut stays on the plate; only the
    sw_lever_* sprite, its live directional shadow and a 60 FPS spring are
    drawn. Clicking the upper/middle/lower third or a baked label hitbox
    selects that detent; clicking the active zone cycles to the next one.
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

    void setDesignScale(float scale) { designScale = scale; repaint(); }
    void snapAnimationToTarget();
    juce::Point<float> nutCentreLocal() const;

private:
    int indexFromPoint(juce::Point<float>) const;
    void setIndex(int newIndex, bool complete);
    void startSpring(float target);
    void timerCallback() override;
    void ensureTimer();

    juce::AudioProcessorValueTreeState& apvts;
    juce::RangedAudioParameter* param = nullptr;
    juce::ParameterAttachment attachment;
    SpriteMipCache& mips;
    ToggleSpec control;

    int index = 1;
    float animPos = 0.0f;
    float targetPos = 0.0f;
    float animVel = 0.0f;
    bool ready = false;
    float designScale = 1.0f;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(ToggleSwitch3Way)
};
} // namespace tenebrae
