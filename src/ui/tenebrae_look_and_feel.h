#pragma once

#include <juce_gui_basics/juce_gui_basics.h>

namespace tenebrae
{
class TenebraeLookAndFeel : public juce::LookAndFeel_V4
{
public:
    TenebraeLookAndFeel();

    static juce::Font displayFont(float height);
    static juce::Font uiFont(float height);

    static const juce::Colour background;
    static const juce::Colour gold;
    static const juce::Colour cream;
    static const juce::Colour dim;
};
} // namespace tenebrae
