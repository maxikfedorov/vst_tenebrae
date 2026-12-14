#include "toggle_switch_3way.h"

#include "tenebrae_look_and_feel.h"

#include <cmath>

namespace tenebrae
{

ToggleSwitch3Way::ToggleSwitch3Way(juce::AudioProcessorValueTreeState& state,
                                   const ToggleSpec& spec, SpriteMipCache& cache)
    : apvts(state),
      attachment(*state.getParameter(spec.id),
                 [this](float v)
                 {
                     const int newIndex = juce::jlimit(0, 2, juce::roundToInt(v));
                     const int oldIndex = index;
                     index = newIndex;
                     if (! ready)
                     {
                         visualFrom = visualTo = index;
                         transitionT = 1.0f;
                         transitioning = false;
                     }
                     else if (newIndex != oldIndex)
                     {
                         if (std::abs(newIndex - oldIndex) == 2)
                             startTransition(oldIndex, newIndex);
                         else
                         {
                             visualFrom = visualTo = index;
                             transitionT = 1.0f;
                             transitioning = false;
                             stopTimer();
                         }
                     }
                     repaint();
                 },
                 state.undoManager),
      mips(cache), control(spec)
{
    param = apvts.getParameter(control.id);
    setTooltip("REGISTER: RAW / SMART / CHORD");
    setMouseCursor(juce::MouseCursor::PointingHandCursor);
    attachment.sendInitialUpdate();
    visualFrom = visualTo = index;
    ready = true;
}

juce::Point<float> ToggleSwitch3Way::nutCentreLocal() const
{
    return { control.leverSize * designScale * 0.5f, control.leverSize * designScale * 0.5f };
}

void ToggleSwitch3Way::snapAnimationToTarget()
{
    stopTimer();
    visualFrom = visualTo = index;
    transitionT = 1.0f;
    transitioning = false;
    repaint();
}

void ToggleSwitch3Way::ensureTimer()
{
    if (isTimerRunning())
        return;
    if (juce::MessageManager::getInstance()->isThisTheMessageThread())
        startTimerHz(60);
}

void ToggleSwitch3Way::startTransition(int from, int to)
{
    visualFrom = juce::jlimit(0, 2, from);
    visualTo = juce::jlimit(0, 2, to);
    transitionT = 0.0f;
    transitioning = true;
    ensureTimer();
}

void ToggleSwitch3Way::timerCallback()
{
    transitionT = juce::jmin(1.0f, transitionT + (1.0f / 60.0f) / 0.055f);
    if (transitionT >= 1.0f)
    {
        visualFrom = visualTo = index;
        transitionT = 1.0f;
        transitioning = false;
        stopTimer();
    }
    repaint();
}

void ToggleSwitch3Way::drawSprite(juce::Graphics& g, int stateIndex, float alpha)
{
    if (alpha <= 0.001f)
        return;
    const float leverSide = control.leverSize * designScale;
    const float psf = juce::jmax(1.0f, g.getInternalContext().getPhysicalPixelScaleFactor());
    const juce::String asset = stateIndex == 0 ? control.leverAssets[0]
                              : stateIndex == 2 ? control.leverAssets[2]
                                                : control.leverAssets[1];
    auto sprite = mips.get(asset, leverSide, psf, 2.0f);
    if (! sprite.isValid())
        sprite = mips.getSource(asset);
    if (! sprite.isValid())
        return;
    const auto hinge = nutCentreLocal();
    juce::Graphics::ScopedSaveState layer(g);
    g.setColour(juce::Colours::white);
    g.setOpacity(juce::jlimit(0.0f, 1.0f, alpha));
    g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);
    const float w = (float) sprite.getWidth();
    const float h = (float) sprite.getHeight();
    const float k = leverSide / w;
    const auto transform = juce::AffineTransform::translation(-w * 0.5f, -h * 0.5f)
                               .scaled(k, k)
                               .translated(hinge.x, hinge.y);
    g.drawImageTransformed(sprite, transform, false);
    g.setOpacity(1.0f);
}

void ToggleSwitch3Way::paint(juce::Graphics& g)
{
    const float s = designScale;
    if (midiMapped)
    {
        g.setColour(juce::Colour(0xFFE54640));
        g.fillEllipse(juce::Rectangle<float>(4.0f, 4.0f)
                          .withCentre({ (float) getWidth() - 7.0f * s, 7.0f * s }));
    }
    if (midiLearning)
    {
        g.setColour(TenebraeLookAndFeel::amber);
        g.setFont(TenebraeLookAndFeel::boldFont(10.0f));
        g.drawText("LEARN", getLocalBounds().removeFromTop(12), juce::Justification::centred, false);
    }
    const float leverSide = control.leverSize * s;
    const auto hinge = nutCentreLocal();
    if (leverSide < 4.0f)
        return;

    // Soft contact shadow under the integrated hex nut.
    const float nutR = control.nutOuterDiameter * s * 0.5f;
    g.setColour(juce::Colours::black.withAlpha(0.24f));
    g.fillEllipse(juce::Rectangle<float>(nutR * 1.75f, nutR * 1.75f)
                      .withCentre({ hinge.x + 1.4f * s, hinge.y + 2.4f * s }));

    if (transitioning)
    {
        if (transitionT < 0.5f)
        {
            const float k = transitionT * 2.0f;
            drawSprite(g, visualFrom, 1.0f - k);
            drawSprite(g, 1, k);
        }
        else
        {
            const float k = (transitionT - 0.5f) * 2.0f;
            drawSprite(g, 1, 1.0f - k);
            drawSprite(g, visualTo, k);
        }
    }
    else
    {
        drawSprite(g, index, 1.0f);
    }
}

int ToggleSwitch3Way::indexFromPoint(juce::Point<float> p) const
{
    const auto designPoint = (p + getPosition().toFloat()) / juce::jmax(0.01f, designScale);
    for (int i = 0; i < 3; ++i)
    {
        static const char* names[] = { "RAW", "SMART", "CHORD" };
        const auto it = control.labelHitboxes.find(names[i]);
        if (it != control.labelHitboxes.end() && it->second.contains(designPoint))
            return i;
    }
    const float side = control.leverSize * designScale;
    if (p.y < side / 3.0f)
        return 0;
    if (p.y > side * 2.0f / 3.0f)
        return 2;
    return 1;
}

void ToggleSwitch3Way::mouseDown(const juce::MouseEvent& e)
{
    if (e.mods.isPopupMenu())
    {
        if (onContextMenu)
            onContextMenu(control.id);
        return;
    }
    const int zone = indexFromPoint(e.position);
    setIndex(zone == index ? (index + 1) % 3 : zone, true);
    apvts.copyState();
}

void ToggleSwitch3Way::mouseDoubleClick(const juce::MouseEvent&)
{
    float presetValue = 0.0f;
    if (presetValueProvider && presetValueProvider(control.id, presetValue))
        setIndex(juce::roundToInt(presetValue), true);
    else if (param != nullptr)
        setIndex(juce::roundToInt(param->convertFrom0to1(param->getDefaultValue())), true);
    apvts.copyState();
}

void ToggleSwitch3Way::setIndex(int newIndex, bool complete)
{
    if (param == nullptr)
        return;
    newIndex = juce::jlimit(0, 2, newIndex);
    attachment.beginGesture();
    if (complete)
        attachment.setValueAsCompleteGesture((float) newIndex);
    else
        attachment.setValueAsPartOfGesture((float) newIndex);
    attachment.endGesture();
    repaint();
}
} // namespace tenebrae
