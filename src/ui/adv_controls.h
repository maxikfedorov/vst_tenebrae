#pragma once

#include <juce_audio_processors/juce_audio_processors.h>

#include "advanced_layout.h"
#include "sprite_mip_cache.h"

#include <functional>

namespace tenebrae
{
class TenebraeAudioProcessor;
class MidiCcRouter;

/** Offline self-test wait hook: production builds never loop modal dispatchers.
    tenebrae_ui_snapshot installs a runDispatchLoopUntil() hook; otherwise the
    self-test falls back to juce::Thread::sleep().
*/
void setAdvSelfTestWaitHook(std::function<void(int)> hook);

/** One Advanced card: Float knob with 56 px sprite, or Bool/Choice selector.
    Uses ParameterAttachment + UndoManager, double-click preset reset and the
    shared right-click MIDI-learn menu.
*/
class AdvControlComponent : public juce::Component
{
public:
    AdvControlComponent(TenebraeAudioProcessor&, MidiCcRouter&, const AdvControlSpec&,
                        SpriteMipCache&);
    ~AdvControlComponent() override;

    void paint(juce::Graphics&) override;
    void mouseDown(const juce::MouseEvent&) override;
    void mouseDrag(const juce::MouseEvent&) override;
    void mouseUp(const juce::MouseEvent&) override;
    void mouseDoubleClick(const juce::MouseEvent&) override;
    void mouseEnter(const juce::MouseEvent&) override;
    void mouseExit(const juce::MouseEvent&) override;

    void setDesignScale(float scale) { designScale = juce::jmax(0.5f, scale); repaint(); }
    void setDimProvider(std::function<bool()> provider) { dimProvider = std::move(provider); repaint(); }
    void setSelectedCcParam(bool selected) { ccSelected = selected; repaint(); }
    void refresh() { repaint(); }

    const juce::String& parameterId() const noexcept { return spec.id; }
    const AdvControlSpec& controlSpec() const noexcept { return spec; }
    bool isFloatKnob() const noexcept { return spec.type == "Float"; }

    bool readoutActive() const noexcept { return spec.type == "Float" && (hover || dragging); }
    juce::String readoutText() const;
    juce::Rectangle<float> readoutBoundsInDesign() const;

    float currentNormalisedValue() const noexcept { return norm; }
    float currentValue() const noexcept { return value; }
    bool runSelfTest(juce::String& failure);

private:
    void setValueComplete(float denormalised);
    void resetToPresetValue();
    void setFromNorm(float newNorm, bool partOfGesture);
    void showContextMenu();
    bool isDimmed() const;
    float normalisedForBar() const;
    int currentChoiceIndex() const;
    void handleSelectorClick(juce::Point<float> designPoint);
    void drawSelector(juce::Graphics&, bool dim);

    TenebraeAudioProcessor& processor;
    MidiCcRouter& router;
    const AdvControlSpec& spec;
    SpriteMipCache& mips;
    juce::AudioProcessorValueTreeState& apvts;
    juce::RangedAudioParameter* param = nullptr;
    juce::ParameterAttachment attachment;
    int paramIndex = -1;

    float value = 0.0f;
    float norm = 0.0f;
    float dragStartNorm = 0.0f;
    bool dragging = false;
    bool hover = false;
    bool ccSelected = false;
    float designScale = 1.0f;
    std::function<bool()> dimProvider;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(AdvControlComponent)
};
} // namespace tenebrae
