#pragma once

#include <juce_gui_basics/juce_gui_basics.h>

#include <map>
#include <vector>

namespace tenebrae
{
struct AdvModeSpec
{
    juce::String asset, title;
    juce::StringArray lines;
};

struct AdvControlSpec
{
    juce::String id, type, widget, layoutKind;
    juce::String displayName, label, unit, role, hint, title;
    juce::Rectangle<float> bounds, labelRect, controlRect, valueRect, hintRect, barRect;
    bool hasLabelRect = false, hasControlRect = false, hasValueRect = false;
    bool hasHintRect = false, hasBarRect = false;
    float minValue = 0.0f, maxValue = 0.0f, defaultValue = 0.0f;
    bool logarithmic = false, defaultValueIsBool = false, defaultValueBool = false;
    int defaultValueChoice = 0;
    juce::StringArray choices, segLabels;
    bool hasDim = false, dimIsBool = false, dimBoolValue = false;
    float dimValue = 0.0f;
    juce::String dimParam, dimOp;

    juce::StringArray infoLines, infoColours, bars, buttons;
    std::vector<float> infoSizes;
    std::vector<bool> infoWrap;
    std::vector<float> mockWeights;
    float mockF0 = 0.0f;
    juce::String dimLabel;
    struct CcSample { juce::String name; int cc = 0; };
    juce::Array<CcSample> mockBindings;
};

struct AdvTabSpec
{
    int index = 0;
    juce::String id, number, label, title;
    juce::Rectangle<float> tabRect;
    juce::StringArray spotlight;
    juce::String codexAsset, captionTitle;
    juce::StringArray captionLines;
    bool hasCodexModes = false;
    std::map<juce::String, AdvModeSpec> codexModes;
    std::map<juce::String, juce::StringArray> dimByFuzzMode;
    juce::Array<AdvControlSpec> controls;

    const AdvControlSpec* findControl(const juce::String& controlId) const;
};

struct AboutElementSpec
{
    juce::String id, text, fontName, align;
    float size = 12.0f;
    juce::Colour colour;
    juce::Rectangle<float> bounds;
};

struct AboutSpec
{
    juce::Rectangle<float> cardBounds;
    float backdropAlpha = 0.72f;
    juce::Colour backdropColour, bgColour, frameOuterColour, frameInnerColour;
    float frameOuterWidth = 1.2f, frameInnerWidth = 0.8f, frameInnerInset = 6.0f;
    juce::String bannerAsset;
    juce::Rectangle<float> bannerBounds;
    std::map<juce::String, AboutElementSpec> elements;
};

/** Typed view over assets/advanced_layout.json (embedded binary data). */
class AdvancedLayoutData
{
public:
    static const AdvancedLayoutData& instance();

    bool isValid() const noexcept { return loaded; }
    int getNumTabs() const noexcept { return (int) tabs.size(); }
    const AdvTabSpec& getTab(int index) const noexcept;
    const AdvControlSpec* findControl(const juce::String& id) const;
    const AboutSpec& getAbout() const noexcept { return about; }

    juce::String displayNameForParameter(const juce::String& id) const;

    juce::Rectangle<float> drawerBounds, tabsBounds, closeBounds;
    juce::Rectangle<float> leftZone, rightZone;
    juce::Rectangle<float> codexCard, codexImage, codexFrame, codexCaption;
    juce::Rectangle<float> topLine, topShadow;
    float cardWidth = 157.5f, cardHeight = 162.0f, cardGap = 10.0f;
    float gridOriginX = 16.0f, gridOriginY = 358.0f;
    float airTop = 17.0f, airBottom = 28.0f;
    juce::String closeGlyph;

    juce::Colour drawerBg, panelBg, codexCardBg, codexCardBorder, codexFrameColour;
    juce::Colour topLineColour, topShadowColour;
    float topShadowAlphaStart = 0.55f, topShadowAlphaEnd = 0.0f;

    struct TabStyle
    {
        juce::Colour underline, glow, activeText, inactiveText, divider;
        float underlineH = 2.0f, glowAlpha = 0.18f, glowHeight = 28.0f;
    } tabStyle;

    struct SpotlightSpec
    {
        float alpha = 0.42f, holeRadius = 44.0f, glowRadius = 40.0f, glowWidth = 1.5f;
        float glowAlpha = 0.85f;
        int featherQuarterW = 240, featherQuarterH = 64;
        int featherBoxRadius = 5, featherPasses = 3;
        float ellipseRx = 46.0f, ellipseRy = 66.0f, ellipseCenterYOffset = 12.0f;
        juce::Colour colour, glowColour;
        juce::Rectangle<float> veilBounds;
    } spotlight;

    struct Typography
    {
        float floorTag = 10.0f, floorControl = 11.5f;
        float tabLabel = 11.5f, cardLabel = 11.5f, cardValue = 12.0f;
        float controlButton = 11.5f, cardHint = 10.5f;
        float infoTitle = 12.0f, infoBody = 10.5f;
        float captionTitle = 15.5f, captionBody = 12.0f, captionLineHeight = 15.5f;
        float aboutTitle = 24.0f, aboutBody = 11.5f;
    } typo;

    struct ContrastPair
    {
        juce::String role;
        juce::Colour fg, bg;
        float minRatio = 5.5f;
    };
    std::vector<ContrastPair> contrastPairs;

private:
    AdvancedLayoutData();
    void parse(const juce::var& root);

    std::vector<AdvTabSpec> tabs;
    AboutSpec about;
    std::map<juce::String, juce::String> displayNames;
    bool loaded = false;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(AdvancedLayoutData)
};
} // namespace tenebrae
