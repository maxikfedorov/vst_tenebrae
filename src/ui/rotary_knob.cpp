#include "rotary_knob.h"

#include "tenebrae_look_and_feel.h"

#include <cmath>

namespace tenebrae
{
namespace
{
juce::String valueText(const juce::String& id, float v)
{
    if (id == "CORE_PUSH")
        return (v > 0.0f ? "+" : "") + juce::String(v, 1) + " dB";
    return juce::String(juce::roundToInt(v)) + " %";
}
} // namespace

RotaryKnob::RotaryKnob(juce::AudioProcessorValueTreeState& state, const KnobSpec& spec,
                       SpriteMipCache& cache)
    : apvts(state), mips(cache), knob(spec), paramId(spec.id), label(spec.label),
      attachment(*state.getParameter(spec.id),
                 [this](float v)
                 {
                     value = v;
                     norm = param != nullptr ? param->convertTo0to1(v) : juce::jlimit(0.0f, 1.0f, v);
                     repaint();
                 },
                 state.undoManager)
{
    param = apvts.getParameter(paramId);
    setMouseCursor(juce::MouseCursor::PointingHandCursor);
    attachment.sendInitialUpdate();
}

RotaryKnob::RotaryKnob(juce::AudioProcessorValueTreeState& state, const FuzzSpec& spec,
                       SpriteMipCache& cache)
    : apvts(state), mips(cache), discrete(true), fuzz(spec), paramId(spec.id),
      attachment(*state.getParameter(spec.id),
                 [this](float v)
                 {
                     value = v;
                     norm = param != nullptr ? param->convertTo0to1(v) : juce::jlimit(0.0f, 1.0f, v / 2.0f);
                     repaint();
                 },
                 state.undoManager)
{
    param = apvts.getParameter(paramId);
    static const char* kNames[] = { "BOIL", "SUB", "FOLD" };
    label = kNames[juce::jlimit(0, 2, juce::roundToInt(value))];
    setMouseCursor(juce::MouseCursor::PointingHandCursor);
    attachment.sendInitialUpdate();
}

bool RotaryKnob::hitTest(int x, int y)
{
    const auto c = getLocalBounds().toFloat().getCentre();
    const float d = (float) juce::jmin(getWidth(), getHeight());
    return c.getDistanceFrom({ (float) x, (float) y }) <= d * 0.55f;
}

float RotaryKnob::currentAngleDeg() const
{
    if (discrete)
    {
        const int idx = juce::jlimit(0, 2, juce::roundToInt(
            param != nullptr ? (float) param->convertFrom0to1(norm) : value));
        return fuzz.anglesDeg[(size_t) idx];
    }
    return knob.startAngleDeg + norm * (knob.endAngleDeg - knob.startAngleDeg);
}

void RotaryKnob::paint(juce::Graphics& g)
{
    const auto centre = getLocalBounds().toFloat().getCentre();
    const float d = (float) juce::jmin(getWidth(), getHeight());
    const float s = designScale;
    const float spriteSize = discrete ? fuzz.spriteSize * s : knob.spriteSize * s;
    if (d < 2.0f || spriteSize < 2.0f)
        return;

    // Layer 1: static directional shadow (down/right).
    for (int i = 2; i >= 0; --i)
    {
        const float grow = 1.0f + (float) i * 0.05f;
        const float rad = d * 0.48f * grow;
        g.setColour(juce::Colours::black.withAlpha(i == 0 ? 0.28f : 0.075f));
        g.fillEllipse(juce::Rectangle<float>(rad * 2.0f, rad * 2.0f)
                          .withCentre({ centre.x + 1.6f * s, centre.y + 3.2f * s }));
    }

    // Layer 2: rotated sprite.
    const float psf = juce::jmax(1.0f, g.getInternalContext().getPhysicalPixelScaleFactor());
    auto sprite = mips.get("knob_tenebrae.png", spriteSize, psf, 2.0f);
    if (! sprite.isValid())
        sprite = mips.getSource("knob_tenebrae.png");
    jassert(sprite.isValid());

    if (sprite.isValid())
    {
        juce::Graphics::ScopedSaveState state(g);
        g.setColour(juce::Colours::white);
        g.setOpacity(1.0f);
        g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);
        const float angle = juce::degreesToRadians(currentAngleDeg());
        const float w = (float) sprite.getWidth();
        const float h = (float) sprite.getHeight();
        const float k = spriteSize / w;
        const auto transform = juce::AffineTransform::translation(-w * 0.5f, -h * 0.5f)
                                   .scaled(k, k)
                                   .translated(centre.x, centre.y)
                                   .rotated(angle, centre.x, centre.y);
        g.drawImageTransformed(sprite, transform, false);
    }

    // Layer 3: static procedural specular.
    paintSpecular(g, centre, discrete ? fuzz.visibleDiameter * s : knob.visibleDiameter * s);

    if (hover || dragging || forceReadout)
    {
        g.setColour(TenebraeLookAndFeel::gold.withAlpha(0.40f));
        g.drawEllipse(juce::Rectangle<float>(d * 1.02f, d * 1.02f).withCentre(centre), 1.0f);
    }

    if (hover || dragging || forceReadout)
    {
        const auto text = readoutText();
        const float fs = juce::jmax(11.5f, d * 0.19f);
        const auto font = TenebraeLookAndFeel::boldFont(fs);
        const float w = juce::jmax(d * 1.15f, font.getStringWidthFloat(text) + 10.0f);
        const float h = fs * 1.55f;
        juce::Rectangle<float> box(w, h);
        box.setCentre({ centre.x, centre.y - d * 0.72f });
        box = box.constrainedWithin(getLocalBounds().toFloat().expanded(d * 0.4f)
                                        .constrainedWithin(getParentComponent() != nullptr
                                                               ? getParentComponent()->getLocalBounds().toFloat()
                                                               : getLocalBounds().toFloat()));
        g.setColour(juce::Colour(0xF0181510));
        g.fillRoundedRectangle(box, 3.0f);
        g.setColour(TenebraeLookAndFeel::gold.withAlpha(0.55f));
        g.drawRoundedRectangle(box, 3.0f, 1.0f);
        g.setColour(TenebraeLookAndFeel::cream);
        g.setFont(font);
        g.drawText(text, box, juce::Justification::centred, false);
    }
}

void RotaryKnob::paintSpecular(juce::Graphics& g, juce::Point<float> centre, float diameter) const
{
    const float r = diameter * 0.5f;
    if (r <= 1.0f)
        return;

    juce::Graphics::ScopedSaveState state(g);
    g.setColour(juce::Colours::white);
    g.setOpacity(1.0f);

    // Upper-left satin sheen on the machined cap (very restrained).
    {
        juce::ColourGradient light(juce::Colours::white.withAlpha(0.075f),
                                   centre.x - r * 0.38f, centre.y - r * 0.46f,
                                   juce::Colours::white.withAlpha(0.0f),
                                   centre.x + r * 0.08f, centre.y + r * 0.10f, true);
        g.setGradientFill(light);
        g.fillEllipse(juce::Rectangle<float>(r * 1.10f, r * 1.10f).withCentre(centre));
    }

    // Thin bright bezel rim, biased to the upper-left, plus a clean chamfer.
    {
        juce::ColourGradient rim(TenebraeLookAndFeel::cream.withAlpha(0.20f),
                                 centre.x - r * 0.45f, centre.y - r * 0.55f,
                                 TenebraeLookAndFeel::cream.withAlpha(0.015f),
                                 centre.x + r * 0.55f, centre.y + r * 0.55f, true);
        g.setGradientFill(rim);
        g.drawEllipse(juce::Rectangle<float>(r * 1.86f, r * 1.86f).withCentre(centre), 0.8f);
        g.setColour(juce::Colours::black.withAlpha(0.10f));
        g.drawEllipse(juce::Rectangle<float>(r * 1.80f, r * 1.80f).withCentre(centre), 0.7f);
    }

    // Lower-right depth, barely there.
    {
        juce::ColourGradient dark(juce::Colours::black.withAlpha(0.0f),
                                  centre.x - r * 0.25f, centre.y - r * 0.25f,
                                  juce::Colours::black.withAlpha(0.16f),
                                  centre.x + r * 0.62f, centre.y + r * 0.66f, true);
        g.setGradientFill(dark);
        g.fillEllipse(juce::Rectangle<float>(r * 1.30f, r * 1.30f).withCentre(centre));
    }
}

juce::String RotaryKnob::readoutText() const
{
    if (discrete)
    {
        static const char* kNames[] = { "BOIL", "SUB", "FOLD" };
        return kNames[juce::jlimit(0, 2, juce::roundToInt(value))];
    }
    return label + ": " + valueText(paramId, value);
}

void RotaryKnob::setNorm(float newNorm, bool partOfGesture)
{
    if (param == nullptr)
        return;
    norm = juce::jlimit(0.0f, 1.0f, newNorm);
    const float denorm = param->convertFrom0to1(norm);
    if (partOfGesture)
        attachment.setValueAsPartOfGesture(denorm);
    else
        attachment.setValueAsCompleteGesture(denorm);
    repaint();
}

void RotaryKnob::setDiscreteIndex(int index, bool complete)
{
    if (param == nullptr)
        return;
    index = juce::jlimit(0, 2, index);
    const float denorm = (float) index;
    if (complete)
        attachment.setValueAsCompleteGesture(denorm);
    else
        attachment.setValueAsPartOfGesture(denorm);
    repaint();
}

void RotaryKnob::mouseDown(const juce::MouseEvent&)
{
    dragging = true;
    movedDuringDrag = false;
    fineDrag = false;
    dragStartNorm = norm;
    dragStartIndex = juce::jlimit(0, 2, juce::roundToInt(value));
    dragAccum = 0.0f;
    attachment.beginGesture();
    repaint();
}

void RotaryKnob::mouseDrag(const juce::MouseEvent& e)
{
    if (! dragging)
        return;
    const float dy = (float) (e.getMouseDownY() - e.y);
    if (std::abs(dy) > 1.0f)
        movedDuringDrag = true;

    if (discrete)
    {
        const float stepPx = juce::jmax(8.0f, fuzz.dragPxPerStep * designScale);
        dragAccum = dy;
        const int steps = (int) std::floor(dragAccum / stepPx);
        setDiscreteIndex(dragStartIndex + steps, true);
    }
    else
    {
        const float range = 170.0f * juce::jmax(0.5f, designScale);
        setNorm(dragStartNorm + (dy / range), true);
    }
    repaint();
}

void RotaryKnob::mouseUp(const juce::MouseEvent&)
{
    if (! dragging)
        return;

    if (discrete && ! movedDuringDrag)
        setDiscreteIndex((dragStartIndex + 1) % 3, true);

    dragging = false;
    attachment.endGesture();
    apvts.copyState();
    repaint();
}

void RotaryKnob::mouseDoubleClick(const juce::MouseEvent&)
{
    if (param == nullptr || discrete)
        return;
    attachment.setValueAsCompleteGesture(param->getDefaultValue());
    apvts.copyState();
}

void RotaryKnob::mouseWheelMove(const juce::MouseEvent&, const juce::MouseWheelDetails& wheel)
{
    if (discrete)
    {
        const int idx = juce::jlimit(0, 2, juce::roundToInt(value));
        if (std::abs(wheel.deltaY) > 0.01f)
            setDiscreteIndex(idx + (wheel.deltaY > 0.0f ? 1 : -1), true);
        apvts.copyState();
        return;
    }
    attachment.beginGesture();
    setNorm(norm + wheel.deltaY * 0.35f, true);
    attachment.endGesture();
    apvts.copyState();
}

void RotaryKnob::mouseEnter(const juce::MouseEvent&) { hover = true; repaint(); }
void RotaryKnob::mouseExit(const juce::MouseEvent&) { hover = false; repaint(); }
} // namespace tenebrae
