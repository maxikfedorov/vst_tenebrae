#pragma once

#include <juce_graphics/juce_graphics.h>
#include <juce_core/juce_core.h>
#include <array>
#include <map>
#include <vector>

namespace tenebrae
{
/** Typed view over the embedded assets/layout.json contract.
    All 4B coordinates come from this file; the UI code contains no magic
    geometry. Canvas is 960 x 720 design px with a 48 px Top System Bar.
*/
struct TopBarElement
{
    juce::String id;
    juce::Rectangle<float> rect;
};

struct KnobSpec
{
    juce::String id, label;
    juce::Point<float> center;
    float visibleDiameter = 72.0f;
    float spriteSize = 74.0f;
    float startAngleDeg = -135.0f;
    float endAngleDeg = 135.0f;
};

struct FootswitchSpec
{
    juce::String id, label;
    juce::Point<float> center;
    float ringOuterDiameter = 82.0f;
    float holeDiameter = 52.0f;
    float buttonDiameter = 56.0f;
    float spriteSize = 62.0f;
    float pressedScale = 0.955f;
    float pressedDy = 1.1f;
    float pressedBrightness = 0.84f;
};

struct LedSpec
{
    juce::String id;
    juce::Point<float> center;
    float lensRadius = 15.0f;
    float glowZeroRadius = 43.0f;
    juce::Colour colour;
    juce::String paramId;
};

struct ToggleSpec
{
    juce::String id;
    juce::Point<float> center;
    float nutOuterDiameter = 46.0f;
    float nutInnerDiameter = 19.6f;
    float leverSize = 80.0f;
    std::array<juce::String, 3> leverAssets;
    std::map<juce::String, juce::Rectangle<float>> labelHitboxes;
};

struct FuzzSpec
{
    juce::String id;
    juce::Point<float> center;
    float visibleDiameter = 55.0f;
    float spriteSize = 56.6f;
    std::array<float, 3> anglesDeg { -34.055f, 0.26f, 34.175f };
    std::array<juce::Point<float>, 3> dots;
    float dragPxPerStep = 26.0f;
};

class LayoutData
{
public:
    static const LayoutData& instance();

    bool isValid() const noexcept { return loaded; }
    float canvasWidth() const noexcept { return canvasW; }
    float canvasHeight() const noexcept { return canvasH; }
    float topBarHeight() const noexcept { return topBarH; }

    juce::Rectangle<float> bodyRect;
    juce::Rectangle<float> backgroundRect;
    std::vector<KnobSpec> knobs;
    ToggleSpec toggle;
    FuzzSpec fuzz;
    std::array<juce::Rectangle<float>, 3> fuzzWordRects;
    std::array<juce::Point<float>, 3> fuzzDotCenters;
    std::vector<FootswitchSpec> footswitches;
    std::vector<LedSpec> leds;
    std::map<juce::String, TopBarElement> topBar;
    std::map<juce::String, juce::String> plateStates;
    std::array<int, 5> uiScales { 85, 100, 115, 130, 150 };
    float plateTransitionMs = 380.0f;
    float glowMaxAlpha = 0.14f;
    float glowBandPx = 26.0f;
    float skullThresholdDb = -12.0f;

    const KnobSpec* findKnob(const juce::String& id) const;
    const TopBarElement* findTopBar(const juce::String& id) const;
    const FootswitchSpec* findFootswitch(const juce::String& id) const;

private:
    LayoutData();
    bool loaded = false;
    float canvasW = 960.0f, canvasH = 720.0f, topBarH = 48.0f;
};
} // namespace tenebrae
