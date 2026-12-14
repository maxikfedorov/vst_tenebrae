#pragma once

#include <juce_gui_basics/juce_gui_basics.h>

#include "advanced_layout.h"

namespace tenebrae
{
/** Soft feathered spotlight over the top row. A quarter-resolution alpha
    mask (240x64 for [0,48,960,256]) is blurred with three separable box
    passes on every tab change and upsampled with high resampling quality.
*/
class SpotlightOverlay : public juce::Component
{
public:
    explicit SpotlightOverlay(const AdvancedLayoutData&);

    void paint(juce::Graphics&) override;
    void setActiveTab(int index);
    void setDesignScale(float scale) { designScale = juce::jmax(0.5f, scale); repaint(); }
    void setSpotlightEnabled(bool enabled) { active = enabled; repaint(); }
    int activeTab() const noexcept { return tab; }
    bool hasFeatheredMask() const noexcept { return veilMask.isValid(); }

private:
    void rebuildMask();

    const AdvancedLayoutData& layout;
    int tab = 0;
    float designScale = 1.0f;
    bool active = true;
    juce::Image veilMask;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(SpotlightOverlay)
};
}
