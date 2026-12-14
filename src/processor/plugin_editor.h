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
class AdvancedDrawer;
class SpotlightOverlay;
class AboutOverlay;

/** Dark obsidian/gold readout that lives above every control, never clipped. */
class KnobReadoutOverlay : public juce::Component
{
public:
    KnobReadoutOverlay();
    void paint(juce::Graphics&) override;

    void showReadout(const juce::String& text, juce::Rectangle<float> anchor,
                     bool belowTopBar, float scale);
    void hideReadout();
    juce::String currentText() const { return text; }
    bool isShowing() const noexcept { return isVisible(); }

private:
    juce::String text;
    float centreX = 0.0f;
    float topY = 0.0f;
    float boxWidth = 0.0f;
    float boxHeight = 0.0f;
    float currentScale = 1.0f;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(KnobReadoutOverlay)
};

class TenebraeAudioProcessorEditor : public juce::AudioProcessorEditor,
                                    private juce::Timer,
                                    private juce::AudioProcessorValueTreeState::Listener
{
public:
    explicit TenebraeAudioProcessorEditor(TenebraeAudioProcessor& processor);
    ~TenebraeAudioProcessorEditor() override;

    void paint(juce::Graphics&) override;
    void resized() override;
    bool keyPressed(const juce::KeyPress&) override;

    // Snapshot / numeric-audit hooks (no live user interaction).
    void setSnapshotState(const juce::String& state, float reactive01);
    void setSnapshotFuzz(int index);
    void setSnapshotRegister(int index);
    void setSnapshotFootswitchPressed(bool pressed);
    void setSnapshotPresetName(const juce::String& name);
    void setSnapshotMeters(float inDb, float outDb);
    void setEditorScalePercent(int percent);
    juce::String currentArtState() const { return targetState_; }

    /** 4B-fix2 snapshot hooks for readout / A>B direction audits. */
    void setSnapshotKnobReadout(const juce::String& knobId);
    void setSnapshotKnobOutline(const juce::String& knobId, float radiusScale, float thickness);
    void setSnapshotFuzzHover(bool on);
    void setSnapshotAB(bool showB);
    bool readoutVisibleForSnapshot() const;
    juce::String readoutTextForSnapshot() const;
    juce::Rectangle<int> readoutBoundsForSnapshot() const;

    /** 5B snapshot hooks for Advanced drawer / AboutOverlay / MIDI. */
    void setSnapshotDrawerTab(int tab);
    void setSnapshotDrawerOpen(bool open);
    void setSnapshotAbout(bool show);
    void setSnapshotBrainMock(bool on);
    bool isDrawerAnimationActive() const;
    bool isDrawerSlideBuffered() const;
    bool isDrawerSlidePhaseForTest() const noexcept;
    bool isSpotlightFadePhaseForTest() const noexcept;
    float spotlightAlphaForTest() const noexcept;
    bool isSpotlightFadeActiveForTest() const noexcept;
    bool isSpotlightVisibleForTest() const noexcept;
    bool isBrainMonitorActive() const;
    bool isDrawerOpen() const;
    bool isAboutOpen() const;
    void startDrawerTransitionForTest(bool open);
    void drawerAudioTickForTest();
    int drawerControlCount() const;
    bool runAdvancedSelfTest(int& passed, int& total, juce::String& failure);
    void showMidiContextMenu(const juce::String& paramId);
    void refreshMidiVisuals();

    /** 4B-fix: the Top Bar's 20 Hz meter timer wakes this 60 FPS artwork timer
        when fresh audio appears after the faceplate has gone idle. */
    bool isArtworkAnimationActive() const noexcept { return isTimerRunning(); }
    void ensureArtworkAnimation();

private:
    struct LookAndFeelHolder;
    class ReadoutPoller;

    void timerCallback() override;
    void parameterChanged(const juce::String& parameterID, float newValue) override;
    juce::String computeTargetState() const;
    void applyLayout();
    void refreshFromParameters();
    void updateReadoutOverlay();
    void buildUnderglowImages();
    void drawUnderglow(juce::Graphics&, const juce::Image&, float);
    void drawEmissiveBloom(juce::Graphics&, juce::Rectangle<float>, const juce::String&,
                           float, float);
    void drawFuzzModeWords(juce::Graphics&);
    void updateDrawerVisibilityState();
    void requestDrawerOpen(bool open);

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
    std::unique_ptr<SpotlightOverlay> spotlightOverlay;
    std::unique_ptr<AdvancedDrawer> drawer;
    std::unique_ptr<AboutOverlay> aboutOverlay;
    std::unique_ptr<KnobReadoutOverlay> readoutOverlay;
    std::unique_ptr<ReadoutPoller> readoutPoller;

    juce::Image underglowAmber, underglowOrange, underglowCrimson;
    float designScale = 1.0f;
    float fadeProgress = 1.0f;
    juce::String fromState { "v1" }, targetState_ { "v1" };
    float smoothedReactive = 0.0f;
    double lastTimerMs = 0.0;

    enum class DrawerPhase { Idle, OpeningSlide, OpeningFade, ClosingFade, ClosingSlide };
    DrawerPhase drawerPhase = DrawerPhase::Idle;
    bool drawerClosingPending = false;

    juce::String forcedState;
    float forcedReactive01 = -1.0f;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(TenebraeAudioProcessorEditor)
};
} // namespace tenebrae
