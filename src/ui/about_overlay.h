#pragma once

#include <juce_gui_basics/juce_gui_basics.h>

namespace tenebrae
{
class SpriteMipCache;

class AboutOverlay : public juce::Component
{
public:
    AboutOverlay(SpriteMipCache&);

    void paint(juce::Graphics&) override;
    void mouseDown(const juce::MouseEvent&) override;
    void mouseUp(const juce::MouseEvent&) override;
    void mouseMove(const juce::MouseEvent&) override;
    bool keyPressed(const juce::KeyPress&) override;

    void open();
    void close();
    bool isOpen() const noexcept { return isVisible(); }
    juce::Rectangle<float> cardBoundsDesign() const;
    std::function<void()> onDismiss;

private:
    void dismiss();
    float scale() const noexcept;
    juce::Point<float> toDesign(juce::Point<float> p) const;

    SpriteMipCache& mips;
    bool mouseDownInsideCard = false;
    bool hoverClose = false;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(AboutOverlay)
};
} // namespace tenebrae
