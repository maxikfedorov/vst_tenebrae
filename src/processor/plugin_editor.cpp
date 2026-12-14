#include "plugin_editor.h"

#include "about_overlay.h"
#include "advanced_drawer.h"
#include "advanced_layout.h"
#include "footswitch_button.h"
#include "glow_led.h"
#include "plugin_processor.h"
#include "rotary_knob.h"
#include "tenebrae_look_and_feel.h"
#include "toggle_switch_3way.h"
#include "midi_cc_router.h"
#include "spotlight_overlay.h"
#include "top_system_bar.h"

#include <cmath>

namespace tenebrae
{
namespace
{
float smoothstep(float edge0, float edge1, float x)
{
    if (edge0 == edge1)
        return x < edge0 ? 0.0f : 1.0f;
    const float t = juce::jlimit(0.0f, 1.0f, (x - edge0) / (edge1 - edge0));
    return t * t * (3.0f - 2.0f * t);
}

const char* stateName(const juce::String& s)
{
    if (s == "boil") return "BOIL";
    if (s == "eclipse") return "ECLIPSE";
    if (s == "skull_peak") return "SKULL PEAK";
    return "V1";
}
} // namespace

//==============================================================================
KnobReadoutOverlay::KnobReadoutOverlay()
{
    setInterceptsMouseClicks(false, false);
    setVisible(false);
}

void KnobReadoutOverlay::showReadout(const juce::String& newText, juce::Rectangle<float> anchor,
                                     bool belowTopBar, float scale)
{
    if (anchor.isEmpty() || newText.isEmpty())
    {
        hideReadout();
        return;
    }
    currentScale = juce::jmax(0.7f, scale);
    auto font = TenebraeLookAndFeel::boldFont(12.5f * currentScale);
    boxWidth = font.getStringWidthFloat(newText) + 18.0f * currentScale;
    boxHeight = 19.0f * currentScale;
    centreX = anchor.getCentreX();
    topY = belowTopBar ? 52.0f * currentScale
                       : anchor.getY() - 6.0f * currentScale - boxHeight;

    const int parentW = getParentComponent() != nullptr ? getParentComponent()->getWidth()
                                                        : juce::roundToInt(960.0f * currentScale);
    const float x = juce::jlimit(8.0f * currentScale,
                                 (float) parentW - 8.0f * currentScale - boxWidth,
                                 centreX - boxWidth * 0.5f);
    topY = juce::jmax(2.0f * currentScale, topY);
    text = newText;
    setBounds(juce::roundToInt(x), juce::roundToInt(topY),
              juce::roundToInt(boxWidth), juce::roundToInt(boxHeight));
    setVisible(true);
    toFront(false);
    repaint();
}

void KnobReadoutOverlay::hideReadout()
{
    if (isVisible())
        setVisible(false);
    text.clear();
}

void KnobReadoutOverlay::paint(juce::Graphics& g)
{
    if (text.isEmpty())
        return;
    const auto r = getLocalBounds().toFloat().reduced(0.5f);
    g.setColour(juce::Colour(0xF0181510));
    g.fillRoundedRectangle(r, 3.0f * currentScale);
    g.setColour(TenebraeLookAndFeel::gold.withAlpha(0.60f));
    g.drawRoundedRectangle(r, 3.0f * currentScale, 1.0f);
    g.setColour(TenebraeLookAndFeel::cream);
    g.setFont(TenebraeLookAndFeel::boldFont(12.5f * currentScale));
    g.drawText(text, r, juce::Justification::centred, false);
}

//==============================================================================
class TenebraeAudioProcessorEditor::ReadoutPoller : public juce::Timer
{
public:
    explicit ReadoutPoller(TenebraeAudioProcessorEditor& e) : editor(e) { startTimerHz(30); }
    void timerCallback() override { editor.updateReadoutOverlay(); }
private:
    TenebraeAudioProcessorEditor& editor;
};


struct TenebraeAudioProcessorEditor::LookAndFeelHolder
{
    TenebraeLookAndFeel lookAndFeel;
};

TenebraeAudioProcessorEditor::TenebraeAudioProcessorEditor(TenebraeAudioProcessor& processor)
    : juce::AudioProcessorEditor(processor), proc(processor), layout(LayoutData::instance())
{
    setName("TENEBRAE");
    lookAndFeel_ = std::make_unique<LookAndFeelHolder>();
    setLookAndFeel(&lookAndFeel_->lookAndFeel);
    setOpaque(true);

    mips.loadAll();
    jassert(mips.isLoaded());
    if (! mips.isLoaded())
        return;

    buildUnderglowImages();

    topBar = std::make_unique<TopSystemBar>(proc, layout, mips);
    topBar->onStateChanged = [this] { repaint(); };
    topBar->onReactiveWake = [this]
    {
        ensureArtworkAnimation();
        if (drawer != nullptr)
            drawer->audioActivityTick();
    };
    topBar->onBrandClicked = [this]
    {
        if (aboutOverlay != nullptr)
        {
            if (aboutOverlay->isOpen())
                aboutOverlay->close();
            else
                aboutOverlay->open();
        }
    };
    topBar->onAdvancedClicked = [this]
    {
        if (drawer != nullptr)
            requestDrawerOpen(! drawer->isOpen());
    };
    topBar->onMidiContextMenu = [this](const juce::String& id) { showMidiContextMenu(id); };
    topBar->onTooltipsToggled = [this](bool enabled)
    {
        if (enabled)
        {
            tooltipWindow = std::make_unique<juce::TooltipWindow>(this, 700);
            tooltipWindow->setOpaque(false);
        }
        else
            tooltipWindow.reset();
    };
    topBar->onScaleRequested = [this](int percent)
    {
        proc.setUiScalePercent(percent);
        setEditorScalePercent(percent);
    };
    addAndMakeVisible(*topBar);

    for (const auto& spec : layout.knobs)
    {
        auto* knob = new RotaryKnob(proc.parameters(), spec, mips);
        knobs.add(knob);
        addAndMakeVisible(knob);
    }

    fuzzKnob = std::make_unique<RotaryKnob>(proc.parameters(), layout.fuzz, mips);
    addAndMakeVisible(*fuzzKnob);

    toggle = std::make_unique<ToggleSwitch3Way>(proc.parameters(), layout.toggle, mips);
    addAndMakeVisible(*toggle);

    for (const auto& spec : layout.footswitches)
    {
        const bool latchAlways = spec.id == "CORE_CLANK_ON";
        auto* fs = new FootswitchButton(proc.parameters(), spec, mips, latchAlways,
                                        latchAlways ? juce::String() : juce::String("ADV_BOIL_LATCH"));
        footswitches.add(fs);
        addAndMakeVisible(fs);
    }

    for (const auto& spec : layout.leds)
    {
        auto* led = new GlowLed(spec);
        leds.add(led);
        addAndMakeVisible(led);
    }

    spotlightOverlay = std::make_unique<SpotlightOverlay>(AdvancedLayoutData::instance());
    addAndMakeVisible(*spotlightOverlay);
    spotlightOverlay->setVisible(false);

    drawer = std::make_unique<AdvancedDrawer>(proc, proc.midiCcRouter(), mips);
    addAndMakeVisible(*drawer);
    drawer->setVisible(false);
    drawer->onOpenStateChanged = [this] { updateDrawerVisibilityState(); };
    drawer->onSlideFinished = [this]
    {
        if (drawer == nullptr || spotlightOverlay == nullptr)
            return;
        if (drawerPhase == DrawerPhase::OpeningSlide)
        {
            if (drawer->isOpen())
            {
                // Phase 2 of opening: spotlight fades 0 -> 1 over 300 ms (smoothstep).
                drawerPhase = DrawerPhase::OpeningFade;
                spotlightOverlay->setActiveTab(drawer->getActiveTab());
                spotlightOverlay->snapAlpha(0.0f);
                spotlightOverlay->setSpotlightEnabled(true);
                spotlightOverlay->setVisible(true);
                spotlightOverlay->fadeTo(1.0f, 300);
            }
            else
            {
                drawerPhase = DrawerPhase::Idle;
            }
        }
        else if (drawerPhase == DrawerPhase::ClosingSlide)
        {
            drawerPhase = DrawerPhase::Idle;
            if (! drawer->isOpen())
            {
                spotlightOverlay->setSpotlightEnabled(false);
                spotlightOverlay->setVisible(false);
                spotlightOverlay->snapAlpha(0.0f);
            }
        }
        repaint();
    };
    spotlightOverlay->onFadeFinished = [this]
    {
        if (spotlightOverlay == nullptr)
            return;
        if (drawerPhase == DrawerPhase::OpeningFade)
        {
            drawerPhase = DrawerPhase::Idle;
            spotlightOverlay->setSpotlightEnabled(true);
        }
        else if (drawerPhase == DrawerPhase::ClosingFade && drawer != nullptr)
        {
            // Phase 2 of closing: drawer slides down after the spotlight is gone.
            drawerPhase = DrawerPhase::ClosingSlide;
            drawer->close(true);
        }
        repaint();
    };
    drawer->onActiveTabChanged = [this](int tab)
    {
        if (spotlightOverlay != nullptr)
        {
            spotlightOverlay->setActiveTab(tab);
            spotlightOverlay->setSpotlightEnabled(drawer != nullptr && drawer->isOpen()
                                                  && drawerPhase != DrawerPhase::OpeningSlide);
            spotlightOverlay->setVisible(drawer != nullptr && drawer->isOpen()
                                         && drawerPhase != DrawerPhase::OpeningSlide);
        }
        repaint();
    };

    aboutOverlay = std::make_unique<AboutOverlay>(mips);
    addAndMakeVisible(*aboutOverlay);
    aboutOverlay->setVisible(false);
    aboutOverlay->onDismiss = [this] { repaint(); };

    readoutOverlay = std::make_unique<KnobReadoutOverlay>();
    addAndMakeVisible(*readoutOverlay);
    readoutOverlay->hideReadout();
    readoutOverlay->toFront(false);
    readoutPoller = std::make_unique<ReadoutPoller>(*this);

    auto presetProvider = [this](const juce::String& id, float& value)
    {
        return proc.presets().valueForParameter(id, value);
    };
    for (auto* knob : knobs)
        knob->setPresetValueProvider(presetProvider);
    if (fuzzKnob != nullptr)
        fuzzKnob->setPresetValueProvider(presetProvider);
    if (toggle != nullptr)
        toggle->setPresetValueProvider(presetProvider);
    for (auto* fs : footswitches)
        fs->setPresetValueProvider(presetProvider);

    auto contextMenu = [this](const juce::String& id) { showMidiContextMenu(id); };
    for (auto* knob : knobs)
        knob->onContextMenu = contextMenu;
    if (fuzzKnob != nullptr)
        fuzzKnob->onContextMenu = contextMenu;
    if (toggle != nullptr)
        toggle->onContextMenu = contextMenu;
    for (auto* fs : footswitches)
        fs->onContextMenu = contextMenu;

    proc.midiCcRouter().onChanged = [this] { refreshMidiVisuals(); };
    refreshMidiVisuals();
    setWantsKeyboardFocus(true);

    if (proc.tooltipsEnabled())
    {
        tooltipWindow = std::make_unique<juce::TooltipWindow>(this, 700);
        tooltipWindow->setOpaque(false);
    }

    proc.parameters().addParameterListener("CORE_BOIL_ON", this);
    proc.parameters().addParameterListener("CORE_CLANK_ON", this);
    proc.parameters().addParameterListener("CORE_FUZZ_MODE", this);
    proc.parameters().addParameterListener("CORE_REGISTER", this);

    refreshFromParameters();
    fromState = targetState_ = computeTargetState();
    fadeProgress = 1.0f;

    setEditorScalePercent(proc.uiScalePercent());

    // JUCE 7 fixed-window contract (docs/runbooks/ui_juce7_hidpi_rules.md).
    setConstrainer(nullptr);
    setResizable(false, false);
    setSize(juce::roundToInt(960.0 * designScale), juce::roundToInt(720.0 * designScale));
    jassert(! isResizable());

    lastTimerMs = juce::Time::getMillisecondCounterHiRes();
    startTimerHz(60);
}

TenebraeAudioProcessorEditor::~TenebraeAudioProcessorEditor()
{
    stopTimer();
    proc.midiCcRouter().onChanged = nullptr;
    proc.parameters().removeParameterListener("CORE_BOIL_ON", this);
    proc.parameters().removeParameterListener("CORE_CLANK_ON", this);
    proc.parameters().removeParameterListener("CORE_FUZZ_MODE", this);
    proc.parameters().removeParameterListener("CORE_REGISTER", this);
    setLookAndFeel(nullptr);
}

void TenebraeAudioProcessorEditor::buildUnderglowImages()
{
    const auto source = mips.getSource("pedal_underglow.png");
    if (! source.isValid())
        return;
    auto tint = [&source](juce::Colour colour)
    {
        juce::Image out(juce::Image::ARGB, source.getWidth(), source.getHeight(), true);
        juce::Image::BitmapData src(source, juce::Image::BitmapData::readOnly);
        juce::Image::BitmapData dst(out, juce::Image::BitmapData::writeOnly);
        for (int y = 0; y < out.getHeight(); ++y)
            for (int x = 0; x < out.getWidth(); ++x)
            {
                const auto a = src.getPixelColour(x, y).getAlpha();
                dst.setPixelColour(x, y, colour.withAlpha(a));
            }
        return out;
    };
    underglowAmber = tint(TenebraeLookAndFeel::amber);
    underglowOrange = tint(TenebraeLookAndFeel::orange);
    underglowCrimson = tint(TenebraeLookAndFeel::crimson);
}

void TenebraeAudioProcessorEditor::drawUnderglow(juce::Graphics& g, const juce::Image& image,
                                                 float strength)
{
    if (strength <= 0.001f || ! image.isValid())
        return;
    g.setColour(juce::Colours::white);
    g.setOpacity(juce::jlimit(0.0f, 1.0f, strength));
    g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);
    g.drawImage(image, juce::Rectangle<float>(0.0f, 0.0f, (float) getWidth(), (float) getHeight()));
    g.setOpacity(1.0f);
}

void TenebraeAudioProcessorEditor::drawEmissiveBloom(juce::Graphics& g,
                                                     juce::Rectangle<float> bodyRect,
                                                     const juce::String& state,
                                                     float reactive, float strength)
{
    if (reactive <= 0.001f || state == "v1" || strength <= 0.001f)
        return;
    const juce::String asset = state == "skull_peak" ? "pedal_emissive_skull.png"
                              : state == "eclipse" ? "pedal_emissive_eclipse.png"
                              : state == "boil_v2" ? "pedal_boil_v2_bloom.png"
                                                   : "pedal_emissive_boil.png";
    const float psf = juce::jmax(1.0f, g.getInternalContext().getPhysicalPixelScaleFactor());
    auto bloom = mips.get(asset, bodyRect.getWidth(), psf, 1.5f);
    if (! bloom.isValid())
        bloom = mips.getSource(asset);
    if (! bloom.isValid())
        return;
    g.setColour(juce::Colours::white);
    g.setOpacity(juce::jlimit(0.0f, 1.0f, reactive * strength));
    g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);
    g.drawImage(bloom, bodyRect);
    g.setOpacity(1.0f);
}

juce::String TenebraeAudioProcessorEditor::computeTargetState() const
{
    // 5C two-pair logic: BOIL alone always uses pedal_boil.jpg in BOIL/SUB/FOLD;
    // only the true CLANK + BOIL stack uses pedal_eclipse.jpg. FUZZ_MODE no
    // longer switches the body plate.
    const auto boilOn = proc.parameters().getRawParameterValue("CORE_BOIL_ON")->load() > 0.5f;
    if (! boilOn)
        return "v1";
    const auto clankOn = proc.parameters().getRawParameterValue("CORE_CLANK_ON")->load() > 0.5f;
    return clankOn ? "eclipse" : "boil";
}

void TenebraeAudioProcessorEditor::refreshFromParameters()
{
    if (leds.size() >= 2)
    {
        leds[0]->setOn(proc.parameters().getRawParameterValue("CORE_CLANK_ON")->load() > 0.5f);
        leds[1]->setOn(proc.parameters().getRawParameterValue("CORE_BOIL_ON")->load() > 0.5f);
    }
    if (toggle != nullptr)
        toggle->snapAnimationToTarget();
    repaint();
}

void TenebraeAudioProcessorEditor::parameterChanged(const juce::String&, float)
{
    refreshFromParameters();
    if (forcedState.isEmpty())
    {
        const auto target = computeTargetState();
        if (target != targetState_)
        {
            fromState = targetState_;
            targetState_ = target;
            fadeProgress = 0.0f;
        }
        if (! isTimerRunning())
        {
            lastTimerMs = juce::Time::getMillisecondCounterHiRes();
            startTimerHz(60);
        }
    }
    repaint();
}

void TenebraeAudioProcessorEditor::timerCallback()
{
    if (forcedState.isNotEmpty())
    {
        if (isTimerRunning())
            stopTimer();
        return;
    }

    const double now = juce::Time::getMillisecondCounterHiRes();
    const float dt = (float) juce::jlimit(0.001, 0.1, (now - lastTimerMs) / 1000.0);
    lastTimerMs = now;

    const auto target = computeTargetState();
    if (target != targetState_)
    {
        fromState = targetState_;
        targetState_ = target;
        fadeProgress = 0.0f;
    }
    if (fadeProgress < 1.0f)
        fadeProgress = juce::jmin(1.0f, fadeProgress + dt / (layout.plateTransitionMs / 1000.0f));

    const float rawDb = proc.reactiveLevelDb();
    const float skullTarget = (proc.reactiveArtworkEnabled() && rawDb > layout.skullThresholdDb)
                                  ? smoothstep(-24.0f, -8.0f, rawDb)
                                  : 0.0f;
    const float tau = skullTarget > smoothedReactive ? 0.035f : 0.180f;
    smoothedReactive += (skullTarget - smoothedReactive) * (1.0f - std::exp(-dt / tau));

    const bool settled = fadeProgress >= 1.0f && smoothedReactive < 1.0e-4f
                         && std::abs(skullTarget) < 1.0e-4f;
    if (settled)
        stopTimer();
    else
        repaint();
}

void TenebraeAudioProcessorEditor::paint(juce::Graphics& g)
{
    const float W = (float) getWidth(), H = (float) getHeight();
    g.fillAll(TenebraeLookAndFeel::background);

    const float psf = juce::jmax(1.0f, g.getInternalContext().getPhysicalPixelScaleFactor());
    g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);

    auto bg = mips.get(layout.plateStates.empty() ? "pedal_body.png" : "bg_tenebrae.jpg",
                       W, psf, 1.0f);
    if (bg.isValid())
    {
        g.setColour(juce::Colours::white);
        g.setOpacity(1.0f);
        g.drawImage(bg, juce::Rectangle<float>(0.0f, 0.0f, W, H));
    }

    auto bodyRect = layout.bodyRect * designScale;
    if (bodyRect.isEmpty())
        return;

    // 4B-fix: no expanded 1.2% silhouette. A soft multi-layer underglow sits
    // strictly outside the opaque plate; the emissive bloom is generated from
    // the actual hot armour/lava/eye pixels and drawn over the plate below.
    const bool boilOn = proc.parameters().getRawParameterValue("CORE_BOIL_ON")->load() > 0.5f;
    const bool clankOn = proc.parameters().getRawParameterValue("CORE_CLANK_ON")->load() > 0.5f;
    const juce::String visualState = forcedState.isNotEmpty() ? forcedState : targetState_;
    const float reactive = forcedState.isNotEmpty() && forcedReactive01 >= 0.0f
                               ? forcedReactive01
                               : (proc.reactiveArtworkEnabled() ? smoothedReactive : 0.0f);
    {
        const juce::Image* underglow = visualState == "eclipse" || visualState == "skull_peak"
                                           ? &underglowCrimson
                                       : visualState == "boil" || visualState == "boil_v2"
                                               ? &underglowOrange
                                               : &underglowAmber;
        const float underBase = (visualState == "v1" && clankOn) ? 0.23f : 0.15f;
        drawUnderglow(g, *underglow, underBase + reactive * 0.28f);
    }

    auto plateImage = [&](const juce::String& state)
    {
        const juce::String asset = state == "boil" ? "pedal_boil.jpg"
                                  : state == "boil_v2" ? "pedal_boil_v2.jpg"
                                  : state == "eclipse" ? "pedal_eclipse.jpg"
                                  : state == "skull_peak" ? "pedal_skull.jpg"
                                  : "pedal_body.png";
        auto image = mips.get(asset, bodyRect.getWidth(), psf, 2.0f);
        if (! image.isValid())
            image = mips.getSource(asset);
        return image;
    };

    auto drawPlate = [&](const juce::String& state, float alpha)
    {
        if (alpha <= 0.001f)
            return;
        auto image = plateImage(state);
        if (! image.isValid())
            return;
        g.setColour(juce::Colours::white);
        g.setOpacity(alpha);
        g.drawImage(image, bodyRect);
        g.setOpacity(1.0f);
    };

    drawPlate(fromState, 1.0f);
    if (targetState_ != fromState)
        drawPlate(targetState_, fadeProgress);

    {
        const juce::String baseBloomState = (visualState == "boil" || visualState == "boil_v2")
                                                ? "boil"
                                            : visualState == "eclipse" ? "eclipse"
                                            : visualState == "skull_peak" ? "skull_peak"
                                            : (clankOn ? "boil" : "v1");
        drawEmissiveBloom(g, bodyRect, baseBloomState, reactive,
                          visualState == "v1" ? 0.38f : 1.0f);
        if (visualState == "boil" && reactive > 0.001f)
        {
            drawPlate("boil_v2", reactive);
            drawEmissiveBloom(g, bodyRect, "boil_v2", reactive, 1.0f);
        }
        else if (visualState == "eclipse" && reactive > 0.001f)
        {
            drawPlate("skull_peak", reactive);
            drawEmissiveBloom(g, bodyRect, "skull_peak", reactive, 1.0f);
        }
    }
    drawFuzzModeWords(g);

    // Snapshot-only diagnostic caption in the empty lower air? No: keep the
    // plate clean. The state is reported numerically by tenebrae_ui_snapshot.
    juce::ignoreUnused(stateName(targetState_));

    // 1.0.0: the old 10 px dark shadow above the drawer top edge was removed;
    // only the clean 1 px gold line at y=304 drawn by AdvancedDrawer remains.
}

void TenebraeAudioProcessorEditor::drawFuzzModeWords(juce::Graphics& g)
{
    const float s = designScale;
    int active = 0;
    if (auto* raw = proc.parameters().getRawParameterValue("CORE_FUZZ_MODE"))
        active = juce::jlimit(0, 2, juce::roundToInt(raw->load()));
    for (int i = 0; i < 3; ++i)
    {
        const auto r = layout.fuzzWordRects[(size_t) i] * s;
        if (r.isEmpty() || i == active)
            continue;
        g.setColour(juce::Colour(0xFF0B0A08).withAlpha(0.48f));
        g.fillRoundedRectangle(r.expanded(2.0f * s), 2.5f * s);
    }
    const auto activeRect = layout.fuzzWordRects[(size_t) active] * s;
    if (! activeRect.isEmpty())
    {
        const auto c = activeRect.getCentre();
        const float radius = juce::jmax(activeRect.getWidth(), activeRect.getHeight()) * 0.9f
                             + 8.0f * s;
        juce::ColourGradient grad(juce::Colour(0xFFE8A848).withAlpha(0.24f), c.x, c.y,
                                  juce::Colour(0xFFE0662A).withAlpha(0.0f), c.x + radius, c.y,
                                  true);
        g.setGradientFill(grad);
        g.fillEllipse(juce::Rectangle<float>(radius * 2.0f, radius * 2.0f).withCentre(c));
    }
    const auto dot = layout.fuzzDotCenters[(size_t) active] * s;
    if (dot.x != 0.0f || dot.y != 0.0f)
    {
        const float dr = 13.0f * s;
        juce::ColourGradient grad(juce::Colour(0xFFE8A848).withAlpha(0.24f), dot.x, dot.y,
                                  juce::Colour(0xFFE0662A).withAlpha(0.0f), dot.x + dr, dot.y,
                                  true);
        g.setGradientFill(grad);
        g.fillEllipse(juce::Rectangle<float>(dr * 2.0f, dr * 2.0f).withCentre(dot));
    }
}

void TenebraeAudioProcessorEditor::resized()
{
    designScale = juce::jmax(0.5f, (float) getWidth() / 960.0f);
    applyLayout();
}

void TenebraeAudioProcessorEditor::applyLayout()
{
    const float s = designScale;
    if (topBar != nullptr)
    {
        topBar->setDesignScale(s);
        topBar->setBounds(0, 0, getWidth(), juce::roundToInt(48.0f * s));
    }

    for (int i = 0; i < knobs.size() && i < (int) layout.knobs.size(); ++i)
    {
        const auto& spec = layout.knobs[(size_t) i];
        const float d = spec.spriteSize * s;
        const float pad = 8.0f * s;
        const float cx = spec.center.x * s, cy = spec.center.y * s;
        knobs[i]->setDesignScale(s);
        knobs[i]->setBounds(juce::roundToInt(cx - d * 0.5f - pad),
                            juce::roundToInt(cy - d * 0.5f - pad),
                            juce::roundToInt(d + 2.0f * pad),
                            juce::roundToInt(d + 2.0f * pad));
    }

    if (fuzzKnob != nullptr)
    {
        const float d = layout.fuzz.spriteSize * s;
        const float pad = 8.0f * s;
        const float cx = layout.fuzz.center.x * s, cy = layout.fuzz.center.y * s;
        fuzzKnob->setDesignScale(s);
        fuzzKnob->setBounds(juce::roundToInt(cx - d * 0.5f - pad),
                            juce::roundToInt(cy - d * 0.5f - pad),
                            juce::roundToInt(d + 2.0f * pad),
                            juce::roundToInt(d + 2.0f * pad));
    }

    if (toggle != nullptr)
    {
        float left = layout.toggle.center.x - layout.toggle.leverSize * 0.5f;
        float top = layout.toggle.center.y - layout.toggle.leverSize * 0.5f;
        float right = left + layout.toggle.leverSize;
        float bottom = top + layout.toggle.leverSize;
        for (const auto& [name, r] : layout.toggle.labelHitboxes)
        {
            juce::ignoreUnused(name);
            right = juce::jmax(right, r.getRight());
            bottom = juce::jmax(bottom, r.getBottom());
        }
        toggle->setDesignScale(s);
        toggle->setBounds(juce::roundToInt(left * s), juce::roundToInt(top * s),
                          juce::roundToInt((right - left) * s), juce::roundToInt((bottom - top) * s));
    }

    for (int i = 0; i < footswitches.size() && i < (int) layout.footswitches.size(); ++i)
    {
        const auto& spec = layout.footswitches[(size_t) i];
        const float d = spec.spriteSize * s;
        const float cx = spec.center.x * s, cy = spec.center.y * s;
        footswitches[i]->setDesignScale(s);
        footswitches[i]->setBounds(juce::roundToInt(cx - d * 0.5f), juce::roundToInt(cy - d * 0.5f),
                                   juce::roundToInt(d), juce::roundToInt(d));
    }

    for (int i = 0; i < leds.size() && i < (int) layout.leds.size(); ++i)
    {
        const auto& spec = layout.leds[(size_t) i];
        const float d = 2.0f * spec.glowZeroRadius * s;
        const float cx = spec.center.x * s, cy = spec.center.y * s;
        leds[i]->setDesignScale(s);
        leds[i]->setBounds(juce::roundToInt(cx - d * 0.5f), juce::roundToInt(cy - d * 0.5f),
                           juce::roundToInt(d), juce::roundToInt(d));
    }

    if (spotlightOverlay != nullptr)
    {
        spotlightOverlay->setDesignScale(s);
        spotlightOverlay->setBounds(0, 0, getWidth(), getHeight());
    }
    if (drawer != nullptr)
        drawer->setDesignScale(s);
    if (aboutOverlay != nullptr)
        aboutOverlay->setBounds(0, 0, getWidth(), getHeight());
}

void TenebraeAudioProcessorEditor::ensureArtworkAnimation()
{
    if (forcedState.isNotEmpty() || isTimerRunning())
        return;
    lastTimerMs = juce::Time::getMillisecondCounterHiRes();
    startTimerHz(60);
}

void TenebraeAudioProcessorEditor::updateReadoutOverlay()
{
    if (readoutOverlay == nullptr)
        return;
    if (drawer != nullptr && drawer->isOpen() && drawer->hoverReadoutActive())
    {
        readoutOverlay->showReadout(drawer->hoverReadoutText(),
                                    drawer->hoverReadoutBoundsInEditor(), false, designScale);
        return;
    }
    for (auto* knob : knobs)
        if (knob->readoutActive())
        {
            readoutOverlay->showReadout(knob->readoutText(), knob->visibleBoundsInParent(),
                                        false, designScale);
            return;
        }
    if (topBar != nullptr && topBar->miniReadoutActive())
    {
        auto b = topBar->miniReadoutBounds();
        b.translate((float) topBar->getX(), (float) topBar->getY());
        readoutOverlay->showReadout(topBar->miniReadoutText(), b, true, designScale);
        return;
    }
    readoutOverlay->hideReadout();
}

void TenebraeAudioProcessorEditor::setSnapshotState(const juce::String& state, float reactive01)
{
    stopTimer();
    forcedState = state;
    forcedReactive01 = juce::jlimit(0.0f, 1.0f, reactive01);
    fromState = targetState_ = state;
    fadeProgress = 1.0f;
    smoothedReactive = forcedReactive01;
    repaint();
}

void TenebraeAudioProcessorEditor::setSnapshotKnobReadout(const juce::String& knobId)
{
    for (auto* knob : knobs)
        knob->setForceReadoutForSnapshot(knob->parameterId() == knobId);
    updateReadoutOverlay();
}

void TenebraeAudioProcessorEditor::setSnapshotKnobOutline(const juce::String& knobId,
                                                          float radiusScale, float thickness)
{
    for (auto* knob : knobs)
        if (knob->parameterId() == knobId)
        {
            knob->setOutlineForSnapshot(radiusScale, thickness);
            knob->setForceReadoutForSnapshot(true);
        }
    if (readoutOverlay != nullptr)
        readoutOverlay->hideReadout();
}

void TenebraeAudioProcessorEditor::setSnapshotFuzzHover(bool on)
{
    if (fuzzKnob != nullptr)
        fuzzKnob->setForceReadoutForSnapshot(on);
    updateReadoutOverlay();
}

void TenebraeAudioProcessorEditor::setSnapshotAB(bool showB)
{
    if (proc.isShowingB() != showB)
        proc.toggleAB();
    if (topBar != nullptr)
        topBar->refreshState();
}

bool TenebraeAudioProcessorEditor::readoutVisibleForSnapshot() const
{
    return readoutOverlay != nullptr && readoutOverlay->isVisible()
           && readoutOverlay->currentText().isNotEmpty();
}

juce::String TenebraeAudioProcessorEditor::readoutTextForSnapshot() const
{
    return readoutOverlay != nullptr ? readoutOverlay->currentText() : juce::String();
}

juce::Rectangle<int> TenebraeAudioProcessorEditor::readoutBoundsForSnapshot() const
{
    return readoutOverlay != nullptr ? readoutOverlay->getBounds() : juce::Rectangle<int>();
}

void TenebraeAudioProcessorEditor::setSnapshotFuzz(int index)
{
    if (auto* p = proc.parameters().getParameter("CORE_FUZZ_MODE"))
        p->setValueNotifyingHost(p->convertTo0to1((float) juce::jlimit(0, 2, index)));
    if (fuzzKnob != nullptr)
        fuzzKnob->repaint();
}

void TenebraeAudioProcessorEditor::setSnapshotRegister(int index)
{
    if (auto* p = proc.parameters().getParameter("CORE_REGISTER"))
        p->setValueNotifyingHost(p->convertTo0to1((float) juce::jlimit(0, 2, index)));
    if (toggle != nullptr)
        toggle->snapAnimationToTarget();
}

void TenebraeAudioProcessorEditor::setSnapshotFootswitchPressed(bool pressed)
{
    for (auto* fs : footswitches)
        fs->setPressedForSnapshot(pressed);
}

void TenebraeAudioProcessorEditor::setSnapshotPresetName(const juce::String& name)
{
    if (topBar != nullptr)
        topBar->setPresetNameOverrideForSnapshot(name);
}

void TenebraeAudioProcessorEditor::setSnapshotMeters(float inDb, float outDb)
{
    if (topBar != nullptr)
        topBar->snapMetersForSnapshot(inDb, outDb);
}

void TenebraeAudioProcessorEditor::setEditorScalePercent(int percent)
{
    const float p = juce::jlimit(85, 150, percent) / 100.0f;
    const int w = juce::roundToInt(960.0f * p);
    const int h = juce::roundToInt(720.0f * p);
    setSize(w, h);
    resized();
    jassert(! isResizable());
}

bool TenebraeAudioProcessorEditor::keyPressed(const juce::KeyPress& key)
{
    if (key.getKeyCode() == juce::KeyPress::escapeKey)
    {
        if (aboutOverlay != nullptr && aboutOverlay->isOpen())
        {
            aboutOverlay->close();
            repaint();
            return true;
        }
        if (proc.midiCcRouter().isLearning(proc.midiCcRouter().getLearnParamIndex()))
        {
            proc.midiCcRouter().cancelLearn();
            refreshMidiVisuals();
            return true;
        }
        if (drawer != nullptr && drawer->isOpen())
        {
            requestDrawerOpen(false);
            return true;
        }
    }
    return false;
}

void TenebraeAudioProcessorEditor::requestDrawerOpen(bool open)
{
    if (drawer == nullptr)
        return;
    if (open)
    {
        if (drawer->isOpen() && drawerPhase == DrawerPhase::Idle)
            return;
        drawerClosingPending = false;
        if (spotlightOverlay != nullptr)
        {
            spotlightOverlay->setVisible(false);
            spotlightOverlay->setSpotlightEnabled(false);
            spotlightOverlay->snapAlpha(0.0f);
        }
        drawerPhase = DrawerPhase::OpeningSlide;
        drawer->open(true);
        updateDrawerVisibilityState();
        return;
    }
    if (! drawer->isOpen())
    {
        drawerPhase = DrawerPhase::Idle;
        return;
    }
    if (spotlightOverlay != nullptr && spotlightOverlay->isVisible()
        && spotlightOverlay->currentAlpha() > 0.001f)
    {
        // Phase 1 of closing: spotlight fades 1 -> 0 over 240 ms, then the
        // slide starts from onFadeFinished.
        drawerPhase = DrawerPhase::ClosingFade;
        drawerClosingPending = true;
        spotlightOverlay->setSpotlightEnabled(true);
        spotlightOverlay->fadeTo(0.0f, 240);
    }
    else
    {
        drawerPhase = DrawerPhase::ClosingSlide;
        if (spotlightOverlay != nullptr)
        {
            spotlightOverlay->setVisible(false);
            spotlightOverlay->setSpotlightEnabled(false);
            spotlightOverlay->snapAlpha(0.0f);
        }
        drawer->close(true);
    }
    updateDrawerVisibilityState();
}

void TenebraeAudioProcessorEditor::updateDrawerVisibilityState()
{
    const bool open = drawer != nullptr && drawer->isOpen();
    if (topBar != nullptr)
        topBar->setAdvancedActive(open);
    if (spotlightOverlay != nullptr && drawer != nullptr)
    {
        spotlightOverlay->setActiveTab(drawer->getActiveTab());
        if (! open && drawerPhase == DrawerPhase::Idle && ! drawerClosingPending)
        {
            spotlightOverlay->setSpotlightEnabled(false);
            spotlightOverlay->setVisible(false);
            spotlightOverlay->snapAlpha(0.0f);
        }
    }
    if (drawerClosingPending && drawerPhase == DrawerPhase::Idle)
        drawerClosingPending = false;
    if (open && (aboutOverlay == nullptr || ! aboutOverlay->isOpen()))
        grabKeyboardFocus();
    repaint();
}

void TenebraeAudioProcessorEditor::setSnapshotDrawerTab(int tab)
{
    if (drawer == nullptr)
        return;
    drawerPhase = DrawerPhase::Idle;
    drawerClosingPending = false;
    drawer->setOpenImmediate(true);
    drawer->setActiveTab(tab);
    if (spotlightOverlay != nullptr)
    {
        spotlightOverlay->setActiveTab(tab);
        spotlightOverlay->snapAlpha(1.0f);
        spotlightOverlay->setSpotlightEnabled(true);
        spotlightOverlay->setVisible(true);
    }
    updateDrawerVisibilityState();
    repaint();
}

void TenebraeAudioProcessorEditor::setSnapshotDrawerOpen(bool open)
{
    if (drawer == nullptr)
        return;
    drawerPhase = DrawerPhase::Idle;
    drawerClosingPending = false;
    drawer->setOpenImmediate(open);
    if (spotlightOverlay != nullptr)
    {
        spotlightOverlay->snapAlpha(open ? 1.0f : 0.0f);
        spotlightOverlay->setSpotlightEnabled(open);
        spotlightOverlay->setVisible(open);
    }
    updateDrawerVisibilityState();
    repaint();
}

void TenebraeAudioProcessorEditor::setSnapshotAbout(bool show)
{
    if (aboutOverlay == nullptr)
        return;
    if (show)
        aboutOverlay->open();
    else
        aboutOverlay->close();
    repaint();
}

void TenebraeAudioProcessorEditor::setSnapshotBrainMock(bool on)
{
    if (drawer != nullptr)
        drawer->setSnapshotBrainMock(on);
}

bool TenebraeAudioProcessorEditor::isDrawerAnimationActive() const
{
    return drawer != nullptr && drawer->isAnimationActive();
}

bool TenebraeAudioProcessorEditor::isDrawerSlideBuffered() const
{
    return drawer != nullptr && drawer->isSlideBuffered();
}

bool TenebraeAudioProcessorEditor::isDrawerSlidePhaseForTest() const noexcept
{
    return drawerPhase == DrawerPhase::OpeningSlide || drawerPhase == DrawerPhase::ClosingSlide;
}

bool TenebraeAudioProcessorEditor::isSpotlightFadePhaseForTest() const noexcept
{
    return drawerPhase == DrawerPhase::OpeningFade || drawerPhase == DrawerPhase::ClosingFade;
}

float TenebraeAudioProcessorEditor::spotlightAlphaForTest() const noexcept
{
    return spotlightOverlay != nullptr ? spotlightOverlay->currentAlpha() : 0.0f;
}

bool TenebraeAudioProcessorEditor::isSpotlightFadeActiveForTest() const noexcept
{
    return spotlightOverlay != nullptr && spotlightOverlay->isFadeAnimating();
}

bool TenebraeAudioProcessorEditor::isSpotlightVisibleForTest() const noexcept
{
    return spotlightOverlay != nullptr && spotlightOverlay->isVisible();
}

bool TenebraeAudioProcessorEditor::isBrainMonitorActive() const
{
    return drawer != nullptr && drawer->isBrainMonitorActive();
}

bool TenebraeAudioProcessorEditor::isDrawerOpen() const
{
    return drawer != nullptr && drawer->isOpen();
}

bool TenebraeAudioProcessorEditor::isAboutOpen() const
{
    return aboutOverlay != nullptr && aboutOverlay->isOpen();
}

void TenebraeAudioProcessorEditor::startDrawerTransitionForTest(bool open)
{
    requestDrawerOpen(open);
}

void TenebraeAudioProcessorEditor::drawerAudioTickForTest()
{
    if (drawer != nullptr)
        drawer->audioActivityTick();
}

int TenebraeAudioProcessorEditor::drawerControlCount() const
{
    return drawer != nullptr ? drawer->registryControlCount() : 0;
}

bool TenebraeAudioProcessorEditor::runAdvancedSelfTest(int& passed, int& total,
                                                       juce::String& failure)
{
    if (drawer == nullptr)
    {
        failure = "drawer missing";
        return false;
    }
    return drawer->runControlSelfTest(passed, total, failure);
}

void TenebraeAudioProcessorEditor::refreshMidiVisuals()
{
    const auto& router = proc.midiCcRouter();
    auto apply = [&router](auto* control, const juce::String& id)
    {
        if (control == nullptr)
            return;
        const int index = router.getParamIndexForId(id);
        control->setMidiVisualState(index >= 0 && router.getCcForParam(index) >= 0,
                                    index >= 0 && router.isLearning(index));
    };
    for (int i = 0; i < knobs.size() && i < (int) layout.knobs.size(); ++i)
        apply(knobs[i], layout.knobs[(size_t) i].id);
    apply(fuzzKnob.get(), layout.fuzz.id);
    apply(toggle.get(), layout.toggle.id);
    for (int i = 0; i < footswitches.size() && i < (int) layout.footswitches.size(); ++i)
        apply(footswitches[i], layout.footswitches[(size_t) i].id);
    if (topBar != nullptr)
        topBar->refreshMidiVisuals(router);
    if (drawer != nullptr)
        drawer->refreshFromState();
    repaint();
}

void TenebraeAudioProcessorEditor::showMidiContextMenu(const juce::String& paramId)
{
    if (proc.parameters().getParameter(paramId) == nullptr)
        return;
    auto& router = proc.midiCcRouter();
    const int index = router.getParamIndexForId(paramId);
    if (index < 0)
        return;
    const int cc = router.getCcForParam(index);
    juce::PopupMenu menu;
    menu.addItem(1, "Learn MIDI CC...");
    if (cc >= 0)
        menu.addItem(2, "Clear CC#" + juce::String(cc));
    else
        menu.addItem(2, "Clear CC#--", false, false);
    menu.addSeparator();
    menu.addItem(3, "Reset to Preset Value");
    juce::Component::SafePointer<TenebraeAudioProcessorEditor> safe(this);
    menu.showMenuAsync(juce::PopupMenu::Options().withTargetComponent(this),
        [safe, paramId, index](int result)
        {
            if (safe == nullptr)
                return;
            auto& p = safe->proc;
            auto& r = p.midiCcRouter();
            if (result == 1)
                r.armLearnForId(paramId);
            else if (result == 2)
                r.clearParam(index);
            else if (result == 3)
            {
                if (auto* param = p.parameters().getParameter(paramId))
                {
                    float presetValue = 0.0f;
                    if (! p.presets().valueForParameter(paramId, presetValue))
                        presetValue = param->convertFrom0to1(param->getDefaultValue());
                    juce::ParameterAttachment attachment(*param, [](float) {}, &p.undoManager());
                    attachment.setValueAsCompleteGesture(presetValue);
                    p.parameters().copyState();
                }
            }
            safe->refreshMidiVisuals();
        });
}
} // namespace tenebrae
