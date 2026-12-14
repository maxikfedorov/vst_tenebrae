#pragma once

#include <juce_audio_processors/juce_audio_processors.h>

#include "advanced_layout.h"
#include "sprite_mip_cache.h"

#include <functional>

namespace tenebrae
{
class TenebraeAudioProcessor;
class MidiCcRouter;
class AdvControlComponent;

/** Sliding Advanced drawer: 5 tabs, 36 registry controls, 7 codex plates,
    spotlight metadata and live info cells. 170 ms ease-out slide moves only
    the top-left position (layout done once) and enables buffered-to-image
    while moving, 60 FPS timer stops at rest (0% GUI CPU).
*/
class AdvancedDrawer : public juce::Component,
                       private juce::Timer,
                       private juce::AudioProcessorValueTreeState::Listener
{
public:
    AdvancedDrawer(TenebraeAudioProcessor&, MidiCcRouter&, SpriteMipCache&);
    ~AdvancedDrawer() override;

    void paint(juce::Graphics&) override;
    void mouseDown(const juce::MouseEvent&) override;
    void mouseMove(const juce::MouseEvent&) override;
    void mouseExit(const juce::MouseEvent&) override;

    void setDesignScale(float scale);
    void open(bool animate = true);
    void close(bool animate = true);
    void toggle();
    void setOpenImmediate(bool shouldOpen);
    bool isOpen() const noexcept { return targetOpen; }
    bool isFullyOpen() const noexcept { return progress >= 0.999f; }
    float visibilityProgress() const noexcept { return progress; }
    bool isAnimationActive() const noexcept { return isTimerRunning(); }
    bool isSlideBuffered() const noexcept { return slideBuffered; }

    void setActiveTab(int index);
    int getActiveTab() const noexcept { return activeTab; }
    void refreshFromState();

    void setSnapshotBrainMock(bool on) { brainMock = on; repaint(); }
    void audioActivityTick() { ensureBrainMonitor(); }
    bool isBrainMonitorActive() const noexcept;

    bool hoverReadoutActive() const;
    juce::String hoverReadoutText() const;
    juce::Rectangle<float> hoverReadoutBoundsInEditor() const;

    bool runControlSelfTest(int& passed, int& total, juce::String& failure);
    int registryControlCount() const;

    std::function<void()> onOpenStateChanged;
    std::function<void()> onSlideFinished;
    std::function<void(int)> onActiveTabChanged;

private:
    class BrainTimer;

    void timerCallback() override;
    void parameterChanged(const juce::String& parameterID, float newValue) override;
    void applyLayoutSize();
    void updateSlidePosition();
    void setSlideBuffered(bool enabled);
    void layoutControls();
    void rebuildControlsForTab();
    void notifyOpenState();
    bool isDimmed(const AdvControlSpec&) const;
    int currentFuzzMode() const;
    juce::String currentFuzzName() const;
    void ensureBrainMonitor();
    void drawTabs(juce::Graphics&);
    void drawCodex(juce::Graphics&);
    void drawInfoCells(juce::Graphics&);
    void drawClankReadout(juce::Graphics&, const AdvControlSpec&);
    void drawBrainMonitor(juce::Graphics&, const AdvControlSpec&);
    void drawCcMap(juce::Graphics&, const AdvControlSpec&);
    void ccButtonRects(const AdvControlSpec&, juce::Rectangle<float>& clearR,
                       juce::Rectangle<float>& clearAllR) const;
    void handleInfoClick(juce::Point<float> designPoint);
    void updateTabThumbnails();

    TenebraeAudioProcessor& processor;
    MidiCcRouter& router;
    SpriteMipCache& mips;
    const AdvancedLayoutData& layout;

    juce::OwnedArray<AdvControlComponent> controls;
    std::unique_ptr<BrainTimer> brainTimer;

    int activeTab = 0;
    int hoveredTab = -1;
    bool hoverClose = false;
    bool targetOpen = false;
    float progress = 0.0f;
    float animStartProgress = 0.0f;
    double animStartMs = 0.0;
    bool animateToTarget = false;
    bool slideBuffered = false;
    float designScale = 1.0f;
    bool brainMock = false;
    int selectedCcParam = -1;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(AdvancedDrawer)
};
} // namespace tenebrae
