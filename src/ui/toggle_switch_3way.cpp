#include "toggle_switch_3way.h"

#include "tenebrae_look_and_feel.h"

#include <cmath>

namespace tenebrae
{
namespace
{
float targetForIndex(int i) noexcept
{
    return i == 0 ? -1.0f : (i == 2 ? 1.0f : 0.0f);
}
} // namespace

ToggleSwitch3Way::ToggleSwitch3Way(juce::AudioProcessorValueTreeState& state,
                                   const ToggleSpec& spec, SpriteMipCache& cache)
    : apvts(state),
      attachment(*state.getParameter(spec.id),
                 [this](float v)
                 {
                     index = juce::jlimit(0, 2, juce::roundToInt(v));
                     const float target = targetForIndex(index);
                     if (! ready)
                     {
                         animPos = targetPos = target;
                         animVel = 0.0f;
                     }
                     else if (std::abs(target - targetPos) > 1.0e-6f)
                         startSpring(target);
                     repaint();
                 },
                 state.undoManager),
      mips(cache), control(spec)
{
    param = apvts.getParameter(control.id);
    setTooltip("REGISTER: RAW / SMART / CHORD");
    setMouseCursor(juce::MouseCursor::PointingHandCursor);
    attachment.sendInitialUpdate();
    animPos = targetPos = targetForIndex(index);
    ready = true;
}

juce::Point<float> ToggleSwitch3Way::nutCentreLocal() const
{
    return { control.leverSize * designScale * 0.5f, control.leverSize * designScale * 0.5f };
}

void ToggleSwitch3Way::snapAnimationToTarget()
{
    stopTimer();
    targetPos = targetForIndex(index);
    animPos = targetPos;
    animVel = 0.0f;
    repaint();
}

void ToggleSwitch3Way::ensureTimer()
{
    if (isTimerRunning())
        return;
    if (juce::MessageManager::getInstance()->isThisTheMessageThread())
        startTimerHz(60);
}

void ToggleSwitch3Way::startSpring(float target)
{
    targetPos = target;
    ensureTimer();
}

void ToggleSwitch3Way::timerCallback()
{
    constexpr float dt = 1.0f / 60.0f;
    constexpr float omega = 96.0f;
    constexpr float zeta = 0.58f;
    constexpr int steps = 4;
    const float h = dt / (float) steps;
    for (int i = 0; i < steps; ++i)
    {
        const float accel = omega * omega * (targetPos - animPos) - 2.0f * zeta * omega * animVel;
        animVel += accel * h;
        animPos += animVel * h;
        animPos = juce::jlimit(-1.08f, 1.08f, animPos);
    }
    if (std::abs(animPos - targetPos) < 0.002f && std::abs(animVel) < 0.01f)
    {
        animPos = targetPos;
        animVel = 0.0f;
        stopTimer();
    }
    repaint();
}

void ToggleSwitch3Way::paint(juce::Graphics& g)
{
    const float s = designScale;
    const float leverSide = control.leverSize * s;
    const auto hinge = nutCentreLocal();
    if (leverSide < 4.0f)
        return;

    // Native nut shadow (the nut itself is baked on the plate).
    const float nutR = control.nutOuterDiameter * s * 0.5f;
    g.setColour(juce::Colours::black.withAlpha(0.22f));
    g.fillEllipse(juce::Rectangle<float>(nutR * 2.0f, nutR * 2.0f)
                      .withCentre({ hinge.x + 1.2f * s, hinge.y + 1.9f * s }));

    const float psf = juce::jmax(1.0f, g.getInternalContext().getPhysicalPixelScaleFactor());
    const juce::String asset = index == 0 ? control.leverAssets[0]
                                          : (index == 2 ? control.leverAssets[2]
                                                        : control.leverAssets[1]);
    auto sprite = mips.get(asset, leverSide, psf, 2.0f);
    if (! sprite.isValid())
        sprite = mips.getSource(asset);
    jassert(sprite.isValid());
    if (! sprite.isValid())
        return;

    // Live dropping shadow follows the animated throw.
    {
        juce::Graphics::ScopedSaveState layer(g);
        const float dropX = 2.2f * s;
        const float dropY = juce::jmap(animPos, -1.0f, 1.0f, -1.4f * s, 3.2f * s);
        g.setColour(juce::Colours::black.withAlpha(0.26f));
        g.fillEllipse(juce::Rectangle<float>(nutR * 1.45f, nutR * 0.78f)
                          .withCentre({ hinge.x + dropX, hinge.y + dropY }));
    }

    // 4B-fix: close the black bore with a dark threaded steel bushing and a
    // convex chrome pivot dome. It sits under the lever but above the shadow,
    // so no black well is visible for RAW / SMART / CHORD.
    {
        const float boreR = control.nutInnerDiameter * s * 0.5f;
        const float domeR = boreR + 1.5f * s;
        const auto dome = juce::Rectangle<float>(domeR * 2.0f, domeR * 2.0f)
                              .withCentre(hinge);

        g.setColour(juce::Colour(0xFF23211F));
        g.fillEllipse(dome);
        g.setColour(juce::Colour(0xFF0E0D0C));
        g.drawEllipse(dome, 1.0f * s);

        // Machined thread rings.
        for (int i = 1; i <= 2; ++i)
        {
            const float rr = boreR * (0.62f + 0.16f * (float) i);
            g.setColour(juce::Colour(0xFF6A6660).withAlpha(0.30f));
            g.drawEllipse(juce::Rectangle<float>(rr * 2.0f, rr * 2.0f).withCentre(hinge),
                          0.8f * s);
        }

        const float ballR = boreR * 0.78f;
        const auto ball = juce::Rectangle<float>(ballR * 2.0f, ballR * 2.0f).withCentre(hinge);
        juce::ColourGradient chrome(juce::Colour(0xFFF2EEE6),
                                    hinge.x - ballR * 0.42f, hinge.y - ballR * 0.50f,
                                    juce::Colour(0xFF59544D),
                                    hinge.x + ballR * 0.55f, hinge.y + ballR * 0.60f, true);
        chrome.addColour(0.55, juce::Colour(0xFFB8B2A7));
        g.setGradientFill(chrome);
        g.fillEllipse(ball);
        g.setColour(juce::Colour(0xFF141210).withAlpha(0.55f));
        g.drawEllipse(ball, 0.9f * s);
    }

    // Lever sprite, pivot at the sprite centre (128,128 of the 256 canvas).
    {
        juce::Graphics::ScopedSaveState layer(g);
        g.setColour(juce::Colours::white);
        g.setOpacity(1.0f);
        g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);
        const float w = (float) sprite.getWidth();
        const float h = (float) sprite.getHeight();
        const float k = leverSide / w;
        const float compress = 1.0f - 0.05f * juce::jlimit(0.0f, 1.0f,
                                                           std::abs(targetPos - animPos));
        const auto transform = juce::AffineTransform::translation(-w * 0.5f, -h * 0.5f)
                                   .scaled(k, k * compress)
                                   .translated(hinge.x, hinge.y);
        g.drawImageTransformed(sprite, transform, false);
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
    const int zone = indexFromPoint(e.position);
    setIndex(zone == index ? (index + 1) % 3 : zone, true);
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
