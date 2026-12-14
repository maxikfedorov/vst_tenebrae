#pragma once

#include <juce_audio_processors/juce_audio_processors.h>

#include "layout_loader.h"
#include "sprite_mip_cache.h"

namespace tenebrae
{
class TenebraeAudioProcessor;
class MidiCcRouter;

/** 28 px MIX / OUT mini knob with hover readout (no second TooltipWindow). */
class MiniKnob : public juce::Component
{
public:
    MiniKnob(juce::AudioProcessorValueTreeState&, const juce::String& paramId,
             const juce::String& label, int decimals, const juce::String& suffix,
             bool showSign);

    void paint(juce::Graphics&) override;
    void mouseDown(const juce::MouseEvent&) override;
    void mouseDrag(const juce::MouseEvent&) override;
    void mouseUp(const juce::MouseEvent&) override;
    void mouseDoubleClick(const juce::MouseEvent&) override;
    void mouseEnter(const juce::MouseEvent&) override;
    void mouseExit(const juce::MouseEvent&) override;

    bool active() const noexcept { return hover || dragging || forceReadout; }
    juce::String displayText() const;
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

private:
    void setNorm(float, bool partOfGesture);
    juce::AudioProcessorValueTreeState& apvts;
    juce::RangedAudioParameter* param = nullptr;
    juce::ParameterAttachment attachment;
    juce::String id, label, suffix;
    int decimals = 0;
    bool showSign = false;
    float norm = 0.0f, value = 0.0f, dragStart = 0.0f;
    bool dragging = false, hover = false, forceReadout = false;
    bool midiMapped = false, midiLearning = false;
    float designScale = 1.0f;
    std::function<bool(const juce::String&, float&)> presetValueProvider;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(MiniKnob)
};

/** 960 x 48 Top System Bar, FEDOROV grid, TENEBRAE palette. */
class TopSystemBar : public juce::Component, private juce::Timer
{
public:
    TopSystemBar(TenebraeAudioProcessor&, const LayoutData&, SpriteMipCache&);
    ~TopSystemBar() override;

    void paint(juce::Graphics&) override;
    void paintOverChildren(juce::Graphics&) override;
    void resized() override;
    void mouseMove(const juce::MouseEvent&) override;
    void mouseDown(const juce::MouseEvent&) override;
    void mouseExit(const juce::MouseEvent&) override;
    void setAdvancedActive(bool active);
    void refreshMidiVisuals(const MidiCcRouter&);

    void setDesignScale(float scale);
    void refreshState();
    void setLevels(float inDb, float outDb);
    void snapMetersForSnapshot(float inDb, float outDb);
    void setPresetNameOverrideForSnapshot(const juce::String& name);
    bool miniReadoutActive() const;
    juce::String miniReadoutText() const;
    juce::Rectangle<float> miniReadoutBounds() const;
    juce::Rectangle<float> presetRectForSnapshot() const;
    void setCopyFlashForSnapshot(float progress)
    {
        copyFlashSnapshot = true;
        copyFlashSnapshotProgress = juce::jlimit(0.0f, 1.0f, progress);
        repaint();
    }

    std::function<void()> onStateChanged;
    std::function<void(int)> onScaleRequested;
    std::function<void(bool)> onTooltipsToggled;
    std::function<void()> onReactiveWake;
    std::function<void()> onBrandClicked;
    std::function<void()> onAdvancedClicked;
    std::function<void(const juce::String&)> onMidiContextMenu;

private:
    class BarButton;
    class PresetBox;

    juce::Rectangle<float> scaled(const juce::String& id) const;
    void drawBrand(juce::Graphics&);
    void drawMeters(juce::Graphics&);
    void drawMiniReadouts(juce::Graphics&);
    void drawCopyFlash(juce::Graphics&);
    void startCopyFlash(bool toB);
    void showSettingsMenu();
    void timerCallback() override;

    TenebraeAudioProcessor& processor;
    const LayoutData& layout;
    SpriteMipCache& mips;

    juce::OwnedArray<BarButton> buttons;
    std::unique_ptr<PresetBox> presetBox;
    std::unique_ptr<MiniKnob> mixKnob, outKnob;
    BarButton* undoBtn = nullptr;
    BarButton* redoBtn = nullptr;
    BarButton* abA = nullptr;
    BarButton* abButton = nullptr;
    BarButton* abB = nullptr;
    BarButton* lockBtn = nullptr;
    BarButton* trimBtn = nullptr;
    BarButton* menuBtn = nullptr;
    BarButton* advancedBtn = nullptr;

    float designScale = 1.0f;
    float meterIn = -100.0f, meterOut = -100.0f;
    float holdIn = -100.0f, holdOut = -100.0f;
    double lastMeterMs = 0.0;
    juce::String presetOverride;
    bool presetOverrideDirty = false;
    double copyFlashStart = 0.0;
    bool copyFlashToB = false;
    bool copyFlashSnapshot = false;
    float copyFlashSnapshotProgress = 0.0f;
    bool brandHover = false;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(TopSystemBar)
};
} // namespace tenebrae
