#include "tenebrae_look_and_feel.h"

#include <BinaryData.h>

namespace tenebrae
{
const juce::Colour TenebraeLookAndFeel::background = juce::Colour(0xFF14110D);
const juce::Colour TenebraeLookAndFeel::obsidian = juce::Colour(0xFF151311);
const juce::Colour TenebraeLookAndFeel::gold = juce::Colour(0xFFB08D57);
const juce::Colour TenebraeLookAndFeel::cream = juce::Colour(0xFFE8DCC8);
const juce::Colour TenebraeLookAndFeel::dim = juce::Colour(0xFFA99777);
const juce::Colour TenebraeLookAndFeel::amber = juce::Colour(0xFFE9AB45);
const juce::Colour TenebraeLookAndFeel::orange = juce::Colour(0xFFE0662A);
const juce::Colour TenebraeLookAndFeel::crimson = juce::Colour(0xFFC8241C);
const juce::Colour TenebraeLookAndFeel::ruby = juce::Colour(0xFFE54640);

namespace
{
juce::Typeface::Ptr loadTypeface(const char* data, int size)
{
    return juce::Typeface::createSystemTypefaceFor(data, static_cast<size_t>(size));
}
} // namespace

TenebraeLookAndFeel::TenebraeLookAndFeel()
{
    setColour(juce::ResizableWindow::backgroundColourId, background);
    setColour(juce::Label::textColourId, cream);
    setColour(juce::TextButton::textColourOffId, cream);
}

juce::Font TenebraeLookAndFeel::displayFont(float height)
{
    static const auto typeface = loadTypeface(BinaryData::EBGaramond12Bold_ttf, BinaryData::EBGaramond12Bold_ttfSize);
    return juce::Font(typeface).withHeight(height);
}

juce::Font TenebraeLookAndFeel::uiFont(float height)
{
    static const auto typeface = loadTypeface(BinaryData::UISansRegular_ttf, BinaryData::UISansRegular_ttfSize);
    return juce::Font(typeface).withHeight(height);
}

juce::Font TenebraeLookAndFeel::boldFont(float height)
{
    static const auto typeface = loadTypeface(BinaryData::UISansBold_ttf, BinaryData::UISansBold_ttfSize);
    return juce::Font(typeface).withHeight(height);
}

juce::Colour TenebraeLookAndFeel::colourFromString(const juce::String& value, juce::Colour fallback)
{
    const auto text = value.trim();
    if (text.isEmpty())
        return fallback;
    if (text.startsWith("#") && text.length() == 7)
        return juce::Colour::fromString("FF" + text.substring(1));
    if (text.startsWith("#") && text.length() == 9)
        return juce::Colour::fromString(text.substring(1));
    return juce::Colour::fromString(text);
}

} // namespace tenebrae
