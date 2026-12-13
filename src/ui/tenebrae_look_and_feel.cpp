#include "tenebrae_look_and_feel.h"

#include <BinaryData.h>

namespace tenebrae
{
const juce::Colour TenebraeLookAndFeel::background = juce::Colour(0xFF14110D);
const juce::Colour TenebraeLookAndFeel::gold = juce::Colour(0xFFB08D57);
const juce::Colour TenebraeLookAndFeel::cream = juce::Colour(0xFFE8DCC8);
const juce::Colour TenebraeLookAndFeel::dim = juce::Colour(0xFF7A6F5C);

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

} // namespace tenebrae
