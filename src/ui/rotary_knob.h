#pragma once

#include <juce_audio_processors/juce_audio_processors.h>

#include "layout_loader.h"
#include "sprite_mip_cache.h"

namespace tenebrae
{
/** Three-layer TENEBRAE knob.

    Layer 1: static directional shadow.
    Layer 2: knob_tenebrae.png rotated around its true optical centre.
    Layer 3: static procedural machined-aluminium specular (never rotates) so
             the white marker keeps razor contrast.

    Continuous knobs map -135..+135 deg; FUZZ MODE is a hard 3-detent control
    with the exact layout.json angles and no animation.
*/
class RotaryKnob : public juce::Component,
                   public juce::SettableTooltipClient
{
public:
    RotaryKnob(juce::AudioProcessorValueTreeState& state, const KnobSpec& spec,
               SpriteMipCache& cache);
    RotaryKnob(juce::AudioProcessorValueTreeState& state, const FuzzSpec& spec,
               SpriteMipCache& cache);

    void paint(juce::Graphics&) override;
    bool hitTest(int x, int y) override;

    void mouseDown(const juce::MouseEvent&) override;
    void mouseDrag(const juce::MouseEvent&) override;
    void mouseUp(const juce::MouseEvent&) override;
    void mouseDoubleClick(const juce::MouseEvent&) override;
    void mouseWheelMove(const juce::MouseEvent&, const juce::MouseWheelDetails&) override;
    void mouseEnter(const juce::MouseEvent&) override;
    void mouseExit(const juce::MouseEvent&) override;

    void setDesignScale(float scale) { designScale = scale; repaint(); }
    void setForceReadoutForSnapshot(bool on) { forceReadout = on; repaint(); }
    void setPresetValueProvider(std::function<bool(const juce::String&, float&)> provider)
    {
        presetValueProvider = std::move(provider);
    }
    void setMidiVisualState(bool mapped, bool learning)
    {
        midiMapped = mapped;
        midiLearning = learning;
        repaint();
    }
    std::function<void(const juce::String&)> onContextMenu;
    void setOutlineForSnapshot(float radiusScale, float thickness)
    {
        outlineScale = juce::jlimit(1.0f, 1.25f, radiusScale);
        outlineThickness = juce::jlimit(0.5f, 4.0f, thickness);
        repaint();
    }
    float normalised() const noexcept { return norm; }
    const juce::String& parameterId() const noexcept { return paramId; }

    bool readoutActive() const noexcept { return ! discrete && (hover || dragging || forceReadout); }
    juce::String readoutText() const;
    float visibleDiameterPx() const noexcept
    {
        return (discrete ? fuzz.visibleDiameter : knob.visibleDiameter) * designScale;
    }
    juce::Rectangle<float> visibleBoundsInParent() const
    {
        const float d = visibleDiameterPx();
        auto r = getBounds().toFloat();
        return { r.getCentreX() - d * 0.5f, r.getCentreY() - d * 0.5f, d, d };
    }

private:
    void setNorm(float newNorm, bool partOfGesture);
    void setDiscreteIndex(int index, bool complete);
    void paintSpecular(juce::Graphics&, juce::Point<float> centre, float diameter) const;
    float currentAngleDeg() const;

    juce::AudioProcessorValueTreeState& apvts;
    juce::RangedAudioParameter* param = nullptr;
    juce::ParameterAttachment attachment;
    SpriteMipCache& mips;

    bool discrete = false;
    KnobSpec knob;
    FuzzSpec fuzz;
    juce::String paramId, label;

    float norm = 0.0f;
    float value = 0.0f;
    float dragStartNorm = 0.0f;
    int dragStartIndex = 0;
    float dragAccum = 0.0f;
    bool dragging = false;
    bool fineDrag = false;
    bool hover = false;
    bool forceReadout = false;
    bool midiMapped = false;
    bool midiLearning = false;
    bool movedDuringDrag = false;
    float designScale = 1.0f;
    float outlineScale = 1.10f;
    float outlineThickness = 1.5f;
    std::function<bool(const juce::String&, float&)> presetValueProvider;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(RotaryKnob)
};
} // namespace tenebrae
