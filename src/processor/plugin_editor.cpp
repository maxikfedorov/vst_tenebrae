#include "plugin_editor.h"

#include "footswitch_button.h"
#include "glow_led.h"
#include "plugin_processor.h"
#include "rotary_knob.h"
#include "tenebrae_look_and_feel.h"
#include "toggle_switch_3way.h"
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

    topBar = std::make_unique<TopSystemBar>(proc, layout, mips);
    topBar->onStateChanged = [this] { repaint(); };
    topBar->onReactiveWake = [this] { ensureArtworkAnimation(); };
    topBar->onTooltipsToggled = [this](bool enabled)
    {
        if (enabled)
            tooltipWindow = std::make_unique<juce::TooltipWindow>(this, 700);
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

    if (proc.tooltipsEnabled())
        tooltipWindow = std::make_unique<juce::TooltipWindow>(this, 700);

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
    proc.parameters().removeParameterListener("CORE_BOIL_ON", this);
    proc.parameters().removeParameterListener("CORE_CLANK_ON", this);
    proc.parameters().removeParameterListener("CORE_FUZZ_MODE", this);
    proc.parameters().removeParameterListener("CORE_REGISTER", this);
    setLookAndFeel(nullptr);
}

void TenebraeAudioProcessorEditor::drawUnderglow(juce::Graphics& g, juce::Rectangle<float> bodyRect,
                                                 juce::Colour colour, float strength)
{
    if (strength <= 0.001f)
        return;
    // 8 concentric rounded rectangles, 14..32 px outside the plate, with a
    // quadratic alpha falloff and no hard outline anywhere.
    for (int i = 7; i >= 0; --i)
    {
        const float t = (float) i / 7.0f;
        const float expand = 14.0f + 18.0f * t;
        const float alpha = (0.06f - 0.055f * t * t) * strength;
        const auto r = bodyRect.expanded(expand * designScale, expand * designScale);
        g.setColour(colour.withAlpha(alpha));
        g.fillRoundedRectangle(r, 26.0f * designScale);
    }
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
    const auto boilOn = proc.parameters().getRawParameterValue("CORE_BOIL_ON")->load() > 0.5f;
    if (! boilOn)
        return "v1";
    const auto clankOn = proc.parameters().getRawParameterValue("CORE_CLANK_ON")->load() > 0.5f;
    const int fuzz = juce::roundToInt(proc.parameters().getRawParameterValue("CORE_FUZZ_MODE")->load());
    return (! clankOn && fuzz == 0) ? "boil" : "eclipse";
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
    const juce::Colour underColour = visualState == "eclipse" || visualState == "skull_peak"
                                         ? TenebraeLookAndFeel::crimson
                                     : visualState == "boil" ? TenebraeLookAndFeel::orange
                                     : clankOn ? TenebraeLookAndFeel::amber
                                               : TenebraeLookAndFeel::background;
    const float underStrength = visualState == "v1" ? (clankOn ? 0.55f : 0.0f) : 1.0f;
    drawUnderglow(g, bodyRect, underColour, underStrength);

    auto plateImage = [&](const juce::String& state)
    {
        const juce::String asset = state == "boil" ? "pedal_boil.jpg"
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

    const float reactive = forcedState.isNotEmpty() && forcedReactive01 >= 0.0f
                               ? forcedReactive01
                               : (proc.reactiveArtworkEnabled() ? smoothedReactive : 0.0f);
    const bool boilVisual = forcedState.isNotEmpty() ? forcedState != "v1" : boilOn;
    // Live emissive glow on the knight: steel glints on CLANK, lava/fire/eyes
    // heat up with the smoothed audio level on BOIL / ECLIPSE.
    drawEmissiveBloom(g, bodyRect, visualState != "v1" ? visualState
                                                       : (clankOn ? "boil" : "v1"),
                      reactive, visualState == "v1" ? 0.38f : 1.0f);
    if (boilVisual && reactive > 0.001f)
    {
        drawPlate("skull_peak", reactive);
        drawEmissiveBloom(g, bodyRect, "skull_peak", reactive, 1.0f);
    }

    // Snapshot-only diagnostic caption in the empty lower air? No: keep the
    // plate clean. The state is reported numerically by tenebrae_ui_snapshot.
    juce::ignoreUnused(stateName(targetState_));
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
        const float cx = spec.center.x * s, cy = spec.center.y * s;
        knobs[i]->setDesignScale(s);
        knobs[i]->setBounds(juce::roundToInt(cx - d * 0.5f), juce::roundToInt(cy - d * 0.5f),
                            juce::roundToInt(d), juce::roundToInt(d));
    }

    if (fuzzKnob != nullptr)
    {
        const float d = layout.fuzz.spriteSize * s;
        const float cx = layout.fuzz.center.x * s, cy = layout.fuzz.center.y * s;
        fuzzKnob->setDesignScale(s);
        fuzzKnob->setBounds(juce::roundToInt(cx - d * 0.5f), juce::roundToInt(cy - d * 0.5f),
                            juce::roundToInt(d), juce::roundToInt(d));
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
}

void TenebraeAudioProcessorEditor::ensureArtworkAnimation()
{
    if (forcedState.isNotEmpty() || isTimerRunning())
        return;
    lastTimerMs = juce::Time::getMillisecondCounterHiRes();
    startTimerHz(60);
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
} // namespace tenebrae
