#pragma once

#include <juce_gui_basics/juce_gui_basics.h>

#include "layout_loader.h"

namespace tenebrae
{
/** CLANK amber / BOIL ruby LED with an isotropic additive halo.

    Component bounds are 2 * glowZeroRadius / 0.95 (3 * lens radius); hitTest
    stays on the lens radius. The halo fades to alpha 0 before the component
    edge, so it can never show a square cut.
*/
class GlowLed : public juce::Component
{
public:
    explicit GlowLed(const LedSpec& spec);

    void setOn(bool shouldBeOn);
    bool isOn() const noexcept { return on; }
    void setDesignScale(float scale) { designScale = scale; repaint(); }

    void paint(juce::Graphics&) override;
    bool hitTest(int x, int y) override;

private:
    LedSpec spec;
    bool on = false;
    float designScale = 1.0f;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(GlowLed)
};
} // namespace tenebrae
