#include "footswitch_button.h"

#include "tenebrae_look_and_feel.h"

namespace tenebrae
{
FootswitchButton::FootswitchButton(juce::AudioProcessorValueTreeState& state,
                                   const FootswitchSpec& spec, SpriteMipCache& cache,
                                   bool latchAlways, const juce::String& latchParamId)
    : apvts(state),
      attachment(*state.getParameter(spec.id),
                 [this](float v)
                 {
                     paramOn = v > 0.5f;
                     updateTarget();
                     repaint();
                 },
                 state.undoManager),
      mips(cache), control(spec), alwaysLatch(latchAlways)
{
    param = apvts.getParameter(control.id);
    if (latchParamId.isNotEmpty())
        latchParam = apvts.getParameter(latchParamId);
    setTooltip(control.label + (alwaysLatch ? " latch" : " latch/momentary"));
    setMouseCursor(juce::MouseCursor::PointingHandCursor);
    attachment.sendInitialUpdate();
    lastMs = juce::Time::getMillisecondCounterHiRes();
}

bool FootswitchButton::latchMode() const
{
    if (alwaysLatch)
        return true;
    return latchParam != nullptr && latchParam->getValue() > 0.5f;
}

bool FootswitchButton::hitTest(int x, int y)
{
    const auto c = getLocalBounds().toFloat().getCentre();
    const float r = (float) juce::jmin(getWidth(), getHeight()) * 0.52f;
    return c.getDistanceFrom({ (float) x, (float) y }) <= r;
}

void FootswitchButton::updateTarget()
{
    const bool on = snapshotMode ? snapshotPressed : (paramOn || mouseHeld);
    targetPress = on ? 1.0f : 0.0f;
    if (! isTimerRunning())
    {
        lastMs = juce::Time::getMillisecondCounterHiRes();
        startTimerHz(60);
    }
}

void FootswitchButton::timerCallback()
{
    const double now = juce::Time::getMillisecondCounterHiRes();
    const double dt = juce::jmax(0.0, (now - lastMs) / 1000.0);
    lastMs = now;
    const float duration = targetPress > press ? 0.055f : 0.090f;
    const float step = (float) (dt / duration);
    press = press < targetPress ? juce::jmin(targetPress, press + step)
                                : juce::jmax(targetPress, press - step);
    repaint();
    if (std::abs(press - targetPress) < 1.0e-4f)
    {
        press = targetPress;
        stopTimer();
    }
}

void FootswitchButton::paint(juce::Graphics& g)
{
    const auto centre = getLocalBounds().toFloat().getCentre();
    const float visual = control.buttonDiameter * designScale;
    const float spriteSize = control.spriteSize * designScale;
    if (spriteSize < 2.0f)
        return;

    const float t = juce::jlimit(0.0f, 1.0f, press);
    const float scale = 1.0f - (1.0f - control.pressedScale) * t;
    const float dy = control.pressedDy * designScale * t;

    // Dark-steel well backing under the cap (no black holes while pressed).
    {
        const float r = visual * 0.55f;
        juce::ColourGradient steel(juce::Colour(0xFF6A6862), centre.x, centre.y - r,
                                   juce::Colour(0xFF211F1B), centre.x, centre.y + r, false);
        steel.addColour(0.55, juce::Colour(0xFF3A3833));
        g.setGradientFill(steel);
        g.fillEllipse(juce::Rectangle<float>(r * 2.0f, r * 2.0f).withCentre(centre));
    }

    // Shadow collapses with the press.
    for (int i = 2; i >= 0; --i)
    {
        const float r = visual * (0.54f + 0.035f * (float) i);
        g.setColour(juce::Colours::black.withAlpha(i == 0 ? 0.30f - 0.10f * t : 0.075f));
        g.fillEllipse(juce::Rectangle<float>(r * 2.0f, r * 2.0f)
                          .withCentre({ centre.x + (1.2f - 0.6f * t) * designScale,
                                        centre.y + (4.0f - 1.5f * t) * designScale }));
    }

    const float psf = juce::jmax(1.0f, g.getInternalContext().getPhysicalPixelScaleFactor());
    auto sprite = mips.get("fs_button.png", spriteSize, psf, 2.0f);
    if (! sprite.isValid())
        sprite = mips.getSource("fs_button.png");
    jassert(sprite.isValid());
    if (! sprite.isValid())
        return;

    juce::Graphics::ScopedSaveState state(g);
    g.setColour(juce::Colours::white);
    g.setOpacity(1.0f);
    g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);
    const float w = (float) sprite.getWidth();
    const float h = (float) sprite.getHeight();
    const float k = spriteSize / w;
    const auto transform = juce::AffineTransform::translation(-w * 0.5f, -h * 0.5f)
                               .scaled(k * scale, k * scale)
                               .translated(centre.x, centre.y + dy);
    g.drawImageTransformed(sprite, transform, false);

    if (t > 0.001f)
    {
        g.setColour(juce::Colours::white.withAlpha(0.06f * (1.0f - t)));
        g.drawEllipse(juce::Rectangle<float>(visual * scale, visual * scale)
                          .withCentre({ centre.x, centre.y + dy }), 1.0f);
    }

    // Brightness trim for the pressed cap.
    if (t > 0.001f)
    {
        g.setColour(juce::Colours::black.withAlpha((1.0f - control.pressedBrightness) * t * 0.55f));
        g.fillEllipse(juce::Rectangle<float>(visual * scale, visual * scale)
                          .withCentre({ centre.x, centre.y + dy }));
    }
    if (midiMapped)
    {
        g.setColour(juce::Colour(0xFFE54640));
        g.fillEllipse(juce::Rectangle<float>(4.0f, 4.0f)
                          .withCentre({ (float) getWidth() - 7.0f * designScale,
                                        7.0f * designScale }));
    }
    if (midiLearning)
    {
        g.setColour(TenebraeLookAndFeel::amber);
        g.drawEllipse(juce::Rectangle<float>(visual * 1.12f, visual * 1.12f).withCentre(centre),
                      1.8f);
    }
}

void FootswitchButton::setParam(bool on, bool complete)
{
    if (param == nullptr)
        return;
    const float v = param->convertTo0to1(on ? 1.0f : 0.0f);
    if (complete)
        attachment.setValueAsCompleteGesture(v);
    else
        attachment.setValueAsPartOfGesture(v);
}

void FootswitchButton::mouseDown(const juce::MouseEvent& e)
{
    if (e.mods.isPopupMenu())
    {
        if (onContextMenu)
            onContextMenu(control.id);
        return;
    }
    snapshotMode = false;
    mouseHeld = true;
    if (! gestureOpen)
    {
        attachment.beginGesture();
        gestureOpen = true;
    }
    if (! latchMode() && ! paramOn)
        setParam(true, false);
    updateTarget();
}

void FootswitchButton::mouseUp(const juce::MouseEvent&)
{
    if (! mouseHeld)
        return;
    mouseHeld = false;
    if (latchMode())
        setParam(! paramOn, false);
    else
        setParam(false, false);
    if (gestureOpen)
    {
        attachment.endGesture();
        apvts.copyState();
        gestureOpen = false;
    }
    updateTarget();
    repaint();
}

void FootswitchButton::mouseDoubleClick(const juce::MouseEvent&)
{
    float presetValue = 0.0f;
    if (presetValueProvider && presetValueProvider(control.id, presetValue))
        setParam(presetValue > 0.5f, true);
    else if (param != nullptr)
        setParam(param->convertFrom0to1(param->getDefaultValue()) > 0.5f, true);
    apvts.copyState();
}

void FootswitchButton::mouseExit(const juce::MouseEvent&)
{
    if (! mouseHeld)
        return;
    mouseHeld = false;
    if (! latchMode())
        setParam(false, false);
    if (gestureOpen)
    {
        attachment.endGesture();
        apvts.copyState();
        gestureOpen = false;
    }
    updateTarget();
}

void FootswitchButton::snapAnimationToTarget()
{
    stopTimer();
    press = targetPress;
    repaint();
}

void FootswitchButton::setPressedForSnapshot(bool pressed)
{
    snapshotMode = true;
    snapshotPressed = pressed;
    updateTarget();
    snapAnimationToTarget();
}
} // namespace tenebrae
