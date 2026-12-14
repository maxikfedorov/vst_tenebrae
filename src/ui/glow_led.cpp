#include "glow_led.h"

#include "tenebrae_look_and_feel.h"

namespace tenebrae
{
GlowLed::GlowLed(const LedSpec& led) : spec(led)
{
    setInterceptsMouseClicks(false, false);
}

void GlowLed::setOn(bool shouldBeOn)
{
    if (on != shouldBeOn)
    {
        on = shouldBeOn;
        repaint();
    }
}

bool GlowLed::hitTest(int x, int y)
{
    const auto c = getLocalBounds().toFloat().getCentre();
    return c.getDistanceFrom({ (float) x, (float) y }) <= spec.lensRadius * designScale;
}

void GlowLed::paint(juce::Graphics& g)
{
    const auto centre = getLocalBounds().toFloat().getCentre();
    const float rLens = spec.lensRadius * designScale;
    const float rGlow = spec.glowZeroRadius * designScale;
    if (rLens < 0.5f)
        return;

    if (on)
    {
        // Additive-looking radial halo: alpha exactly 0 at the bounds edge.
        juce::ColourGradient halo(spec.colour.withAlpha(0.52f), centre.x, centre.y,
                                  spec.colour.withAlpha(0.0f), centre.x + rGlow, centre.y, true);
        halo.addColour(0.34, spec.colour.withAlpha(0.26f));
        halo.addColour(0.68, spec.colour.withAlpha(0.08f));
        g.setGradientFill(halo);
        g.fillEllipse(juce::Rectangle<float>(rGlow * 2.0f, rGlow * 2.0f).withCentre(centre));

        juce::ColourGradient core(TenebraeLookAndFeel::cream.withAlpha(0.98f),
                                  centre.x, centre.y,
                                  spec.colour.withAlpha(0.62f),
                                  centre.x + rLens, centre.y, true);
        core.addColour(0.5, spec.colour.withAlpha(0.92f));
        core.addColour(1.0, spec.colour.withAlpha(0.30f));
        g.setGradientFill(core);
        g.fillEllipse(juce::Rectangle<float>(rLens * 2.0f, rLens * 2.0f).withCentre(centre));
    }
    else
    {
        juce::ColourGradient glass(juce::Colour(0xFF1D1913), centre.x, centre.y - rLens,
                                   juce::Colour(0xFF070605), centre.x, centre.y + rLens, false);
        g.setGradientFill(glass);
        g.fillEllipse(juce::Rectangle<float>(rLens * 2.0f, rLens * 2.0f).withCentre(centre));
    }

    g.setColour(juce::Colour(0x66E8DCC8));
    g.drawEllipse(juce::Rectangle<float>(rLens * 2.0f, rLens * 2.0f).withCentre(centre), 0.9f);
}
} // namespace tenebrae
