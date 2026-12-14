#include "spotlight_overlay.h"

#include "layout_loader.h"

namespace tenebrae
{
SpotlightOverlay::SpotlightOverlay(const AdvancedLayoutData& l)
    : layout(l)
{
    setInterceptsMouseClicks(false, false);
}

void SpotlightOverlay::paint(juce::Graphics& g)
{
    if (! active)
        return;
    const auto& sp = layout.spotlight;
    const auto& tabSpec = layout.getTab(tab);
    const auto& base = LayoutData::instance();

    juce::Graphics::ScopedSaveState state(g);
    g.addTransform(juce::AffineTransform(designScale, 0.0f, 0.0f, 0.0f, designScale, 0.0f));

    juce::Path veil;
    veil.setUsingNonZeroWinding(false);
    veil.addRectangle(sp.veilBounds);
    if (! sp.labelCutout.isEmpty())
        veil.addRectangle(sp.labelCutout);
    for (const auto& id : tabSpec.spotlight)
        for (const auto& knob : base.knobs)
            if (id == knob.id)
                veil.addEllipse(juce::Rectangle<float>(sp.holeRadius * 2.0f,
                                                       sp.holeRadius * 2.0f)
                                    .withCentre(knob.center));

    g.setColour(sp.colour.withAlpha(sp.alpha));
    g.fillPath(veil);

    for (const auto& id : tabSpec.spotlight)
        for (const auto& knob : base.knobs)
            if (id == knob.id)
            {
                const float r = sp.glowRadius;
                g.setColour(sp.glowColour.withAlpha(0.88f));
                g.drawEllipse(juce::Rectangle<float>(r * 2.0f, r * 2.0f)
                                  .withCentre(knob.center),
                              sp.glowWidth);
                g.setColour(sp.glowColour.withAlpha(0.18f));
                g.drawEllipse(juce::Rectangle<float>((r + 3.0f) * 2.0f,
                                                     (r + 3.0f) * 2.0f)
                                  .withCentre(knob.center),
                              1.0f);
            }
}
} // namespace tenebrae
