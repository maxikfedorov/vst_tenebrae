#include "layout_loader.h"

#include <BinaryData.h>

namespace tenebrae
{
namespace
{
juce::var child(const juce::var& v, const char* name)
{
    if (auto* obj = v.getDynamicObject())
        return obj->getProperty(name);
    return {};
}

float num(const juce::var& v, const char* name, float fallback = 0.0f)
{
    const auto p = child(v, name);
    return p.isVoid() ? fallback : (float) (double) p;
}

float arrayNum(const juce::var& v, int index, float fallback = 0.0f)
{
    if (auto* a = v.getArray())
        if (index < a->size())
            return (float) (double) (*a)[index];
    return fallback;
}

juce::Point<float> point(const juce::var& v)
{
    return { arrayNum(v, 0), arrayNum(v, 1) };
}

juce::Rectangle<float> rectFromArray(const juce::var& v)
{
    return { arrayNum(v, 0), arrayNum(v, 1), arrayNum(v, 2), arrayNum(v, 3) };
}

juce::Colour colourFrom(const juce::var& v, const char* name, juce::Colour fallback)
{
    const auto s = child(v, name).toString();
    if (s.isEmpty())
        return fallback;
    return juce::Colour::fromString(s.startsWith("#") ? "FF" + s.substring(1) : s);
}
} // namespace

LayoutData::LayoutData()
{
    auto text = juce::String::fromUTF8(BinaryData::layout_json, (int) BinaryData::layout_jsonSize);
    juce::var root;
    if (juce::JSON::parse(text, root).failed() || ! root.isObject())
        return;

    canvasW = arrayNum(child(root, "canvas"), 0, 960.0f);
    canvasH = arrayNum(child(root, "canvas"), 1, 720.0f);

    const auto body = child(root, "pedal_body");
    bodyRect = rectFromArray(child(body, "bounds"));

    const auto bg = child(root, "background");
    backgroundRect = rectFromArray(child(bg, "bounds"));

    const auto bar = child(root, "top_bar");
    topBarH = arrayNum(child(bar, "bounds"), 3, 48.0f);
    if (auto* elems = child(bar, "elements").getDynamicObject())
    {
        for (const auto& prop : elems->getProperties())
        {
            const auto& value = prop.value;
            TopBarElement e;
            e.id = prop.name.toString();
            if (auto* o = value.getDynamicObject())
                e.rect = rectFromArray(child(value, "rect"));
            topBar[e.id] = e;
        }
    }
    if (auto* scales = child(child(bar, "menu_items"), "scales").getArray())
    {
        for (int i = 0; i < juce::jmin(5, scales->size()); ++i)
            uiScales[(size_t) i] = (int) (double) (*scales)[i];
    }

    const auto plates = child(root, "plate_states");
    plateTransitionMs = num(plates, "transition_ms", 380.0f);
    const auto backlight = child(plates, "backlight");
    glowMaxAlpha = num(backlight, "max_alpha", 0.14f);
    glowBandPx = num(backlight, "band_px", 26.0f);
    skullThresholdDb = num(backlight, "reactive_skull_threshold_db", -12.0f);
    if (auto* states = child(plates, "states").getDynamicObject())
        for (const auto& prop : states->getProperties())
            if (! prop.value.isVoid())
                plateStates[prop.name.toString()] = prop.value.toString();

    if (auto* knobArray = child(root, "knobs").getArray())
    {
        for (const auto& k : *knobArray)
        {
            KnobSpec s;
            s.id = child(k, "id").toString();
            s.label = child(k, "label").toString();
            s.center = point(child(k, "center"));
            s.visibleDiameter = num(k, "visible_diameter", 72.0f);
            s.spriteSize = num(k, "sprite_size", s.visibleDiameter);
            if (auto* r = child(k, "rotation_range_deg").getArray())
                if (r->size() >= 2)
                {
                    s.startAngleDeg = (float) (double) (*r)[0];
                    s.endAngleDeg = (float) (double) (*r)[1];
                }
            knobs.push_back(s);
        }
    }

    const auto reg = child(root, "register");
    toggle.id = child(reg, "id").toString();
    toggle.center = point(child(reg, "center"));
    toggle.nutOuterDiameter = num(reg, "nut_outer_diameter", 46.0f);
    toggle.nutInnerDiameter = num(reg, "nut_inner_diameter", 19.6f);
    toggle.leverSize = num(reg, "lever_sprite_size", 80.0f);
    toggle.leverAssets[0] = "sw_pos_up.png";
    toggle.leverAssets[1] = "sw_pos_center.png";
    toggle.leverAssets[2] = "sw_pos_down.png";
    if (auto* hit = child(reg, "label_hitboxes").getDynamicObject())
        for (const auto& prop : hit->getProperties())
            toggle.labelHitboxes[prop.name.toString()] = rectFromArray(prop.value);

    const auto fz = child(root, "fuzz_mode");
    fuzz.id = child(fz, "id").toString();
    fuzz.center = point(child(fz, "center"));
    fuzz.visibleDiameter = num(fz, "visible_diameter", 55.0f);
    fuzz.spriteSize = num(fz, "sprite_size", 56.6f);
    fuzz.dragPxPerStep = num(fz, "drag_px_per_step", 26.0f);
    if (auto* a = child(fz, "fuzz_mode_angles_deg").getArray())
        for (int i = 0; i < juce::jmin(3, a->size()); ++i)
            fuzz.anglesDeg[(size_t) i] = (float) (double) (*a)[i];
    if (auto* dots = child(fz, "dots").getArray())
        for (int i = 0; i < juce::jmin(3, dots->size()); ++i)
            fuzz.dots[(size_t) i] = point(child((*dots)[i], "center"));
    for (int i = 0; i < 3; ++i)
        fuzzDotCenters[(size_t) i] = fuzz.dots[(size_t) i];

    if (auto* wr = child(root, "fuzz_mode_word_rects").getArray())
        for (int i = 0; i < juce::jmin(3, wr->size()); ++i)
            fuzzWordRects[(size_t) i] = rectFromArray((*wr)[i]);
    if (auto* dc = child(root, "fuzz_mode_dot_centers").getArray())
        for (int i = 0; i < juce::jmin(3, dc->size()); ++i)
            fuzzDotCenters[(size_t) i] = point((*dc)[i]);

    if (auto* fs = child(root, "footswitches").getArray())
    {
        for (const auto& f : *fs)
        {
            FootswitchSpec s;
            s.id = child(f, "id").toString();
            s.label = child(f, "label").toString();
            s.center = point(child(f, "center"));
            s.ringOuterDiameter = num(f, "native_ring_outer_diameter", 82.0f);
            s.holeDiameter = num(f, "native_hole_diameter", 52.0f);
            s.buttonDiameter = num(f, "button_visible_diameter", 56.0f);
            s.spriteSize = num(f, "sprite_size", 62.0f);
            s.pressedScale = num(f, "pressed_scale", 0.955f);
            s.pressedDy = num(f, "pressed_dy", 1.1f);
            s.pressedBrightness = num(f, "pressed_brightness", 0.84f);
            footswitches.push_back(s);
        }
    }

    if (auto* ledsVar = child(root, "leds").getDynamicObject())
    {
        for (const auto& prop : ledsVar->getProperties())
        {
            LedSpec s;
            s.id = prop.name.toString();
            s.center = point(child(prop.value, "center"));
            s.lensRadius = num(prop.value, "lens_radius", 15.0f);
            s.glowZeroRadius = num(prop.value, "glow_zero_radius", 43.0f);
            s.colour = colourFrom(prop.value, "colour", juce::Colour(0xFFE9AB45));
            s.paramId = s.id == "clank" ? "CORE_CLANK_ON" : "CORE_BOIL_ON";
            leds.push_back(s);
        }
    }

    loaded = ! knobs.empty() && ! footswitches.empty() && ! topBar.empty();
}

const LayoutData& LayoutData::instance()
{
    static LayoutData data;
    return data;
}

const KnobSpec* LayoutData::findKnob(const juce::String& id) const
{
    for (const auto& k : knobs)
        if (k.id == id)
            return &k;
    return nullptr;
}

const TopBarElement* LayoutData::findTopBar(const juce::String& id) const
{
    const auto it = topBar.find(id);
    return it == topBar.end() ? nullptr : &it->second;
}

const FootswitchSpec* LayoutData::findFootswitch(const juce::String& id) const
{
    for (const auto& f : footswitches)
        if (f.id == id)
            return &f;
    return nullptr;
}
} // namespace tenebrae
