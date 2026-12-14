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
    static juce::Font boldFont(float height);

    /** Safe hex parse: forces an opaque alpha channel. */
    static juce::Colour colourFromString(const juce::String& value, juce::Colour fallback);

    static const juce::Colour background;
    static const juce::Colour obsidian;
    static const juce::Colour gold;
    static const juce::Colour cream;
    static const juce::Colour dim;
    static const juce::Colour amber;
    static const juce::Colour orange;
    static const juce::Colour crimson;
    static const juce::Colour ruby;
};
} // namespace tenebrae
