#pragma once

#include <juce_gui_basics/juce_gui_basics.h>

#include "advanced_layout.h"

namespace tenebrae
{
class SpotlightOverlay : public juce::Component
{
public:
    explicit SpotlightOverlay(const AdvancedLayoutData&);

    void paint(juce::Graphics&) override;
    void setActiveTab(int index) { tab = index; repaint(); }
    void setDesignScale(float scale) { designScale = juce::jmax(0.5f, scale); repaint(); }
    void setSpotlightEnabled(bool enabled) { active = enabled; repaint(); }
    int activeTab() const noexcept { return tab; }

private:
    const AdvancedLayoutData& layout;
    int tab = 0;
    float designScale = 1.0f;
    bool active = true;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(SpotlightOverlay)
};
} // namespace tenebrae
