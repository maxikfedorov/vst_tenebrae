#include "advanced_layout.h"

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

juce::String str(const juce::var& v, const char* name)
{
    return child(v, name).toString();
}

float arrayNum(const juce::var& v, int index, float fallback = 0.0f)
{
    if (auto* a = v.getArray())
        if (index >= 0 && index < a->size())
            return (float) (double) (*a)[index];
    return fallback;
}

juce::Rectangle<float> rectFromArray(const juce::var& v)
{
    if (! v.isArray())
        return {};
    return { arrayNum(v, 0), arrayNum(v, 1), arrayNum(v, 2), arrayNum(v, 3) };
}

bool hasRect(const juce::var& v)
{
    return v.isArray() && v.getArray() != nullptr && v.getArray()->size() == 4;
}

juce::Colour colourFrom(const juce::String& s, juce::Colour fallback = juce::Colours::white)
{
    const auto t = s.trim();
    if (t.isEmpty())
        return fallback;
    if (t.startsWith("#") && t.length() == 7)
        return juce::Colour::fromString("FF" + t.substring(1));
    if (t.startsWith("#") && t.length() == 9)
        return juce::Colour::fromString(t.substring(1));
    return juce::Colour::fromString(t);
}

juce::StringArray stringArray(const juce::var& v)
{
    juce::StringArray out;
    if (auto* a = v.getArray())
        for (const auto& item : *a)
            out.add(item.toString());
    return out;
}

std::vector<float> floatArray(const juce::var& v)
{
    std::vector<float> out;
    if (auto* a = v.getArray())
        for (const auto& item : *a)
            out.push_back((float) (double) item);
    return out;
}

std::vector<bool> boolArray(const juce::var& v)
{
    std::vector<bool> out;
    if (auto* a = v.getArray())
        for (const auto& item : *a)
            out.push_back((bool) item);
    return out;
}
} // namespace

const AdvControlSpec* AdvTabSpec::findControl(const juce::String& controlId) const
{
    for (const auto& c : controls)
        if (c.id == controlId)
            return &c;
    return nullptr;
}

AdvancedLayoutData::AdvancedLayoutData()
{
    const auto text = juce::String::fromUTF8(BinaryData::advanced_layout_json,
                                              (int) BinaryData::advanced_layout_jsonSize);
    juce::var root;
    if (juce::JSON::parse(text, root).failed() || ! root.isObject())
        return;
    parse(root);
    loaded = getNumTabs() > 0;
}

const AdvancedLayoutData& AdvancedLayoutData::instance()
{
    static const AdvancedLayoutData data;
    return data;
}

const AdvTabSpec& AdvancedLayoutData::getTab(int index) const noexcept
{
    static const AdvTabSpec empty;
    if (tabs.empty())
        return empty;
    return tabs[(size_t) juce::jlimit(0, (int) tabs.size() - 1, index)];
}

const AdvControlSpec* AdvancedLayoutData::findControl(const juce::String& id) const
{
    for (const auto& t : tabs)
        if (const auto* c = t.findControl(id))
            return c;
    return nullptr;
}

juce::String AdvancedLayoutData::displayNameForParameter(const juce::String& id) const
{
    const auto it = displayNames.find(id);
    if (it != displayNames.end())
        return it->second;
    return id;
}

void AdvancedLayoutData::parse(const juce::var& root)
{
    const auto drawer = child(root, "drawer");
    drawerBounds = rectFromArray(child(drawer, "bounds"));
    tabsBounds = rectFromArray(child(drawer, "tabs_bounds"));
    closeBounds = rectFromArray(child(child(drawer, "close"), "bounds"));
    closeGlyph = str(child(drawer, "close"), "glyph");
    leftZone = rectFromArray(child(drawer, "left_zone"));
    rightZone = rectFromArray(child(drawer, "right_zone"));
    airTop = num(drawer, "air_top_px", 17.0f);
    airBottom = num(drawer, "air_bottom_px", 28.0f);

    drawerBg = colourFrom(str(drawer, "bg_colour"), juce::Colour(0xFF14110D));
    panelBg = colourFrom(str(drawer, "panel_colour"), juce::Colour(0xFF191613));
    const auto grid = child(drawer, "grid");
    cardWidth = num(grid, "card_w", 157.5f);
    cardHeight = num(grid, "card_h", 162.0f);
    cardGap = num(grid, "gap_y", 10.0f);
    gridOriginX = arrayNum(child(grid, "origin"), 0, 16.0f);
    gridOriginY = arrayNum(child(grid, "origin"), 1, 358.0f);

    codexCard = rectFromArray(child(drawer, "codex_card"));
    codexCardBg = colourFrom(str(drawer, "codex_card_colour"), juce::Colour(0xFF191613));
    codexCardBorder = colourFrom(str(drawer, "codex_card_border"), juce::Colour(0xFF3A3020));
    codexImage = rectFromArray(child(drawer, "codex_image"));
    codexFrame = rectFromArray(child(drawer, "codex_frame"));
    codexCaption = rectFromArray(child(drawer, "codex_caption"));
    codexFrameColour = colourFrom(str(drawer, "codex_frame_colour"), juce::Colour(0xFF6E5834));

    const auto topLineVar = child(drawer, "top_line");
    topLine = { 0.0f, num(topLineVar, "y", 304.0f),
                drawerBounds.getWidth(), num(topLineVar, "height", 1.0f) };
    topLineColour = colourFrom(str(topLineVar, "colour"), juce::Colour(0xFF8A6D3B));
    const auto shadowVar = child(drawer, "top_shadow");
    topShadow = { 0.0f, num(shadowVar, "y", 294.0f), drawerBounds.getWidth(),
                  num(shadowVar, "height", 10.0f) };
    topShadowColour = colourFrom(str(shadowVar, "colour"), juce::Colour(0xFF0D0B0A));
    topShadowAlphaStart = num(shadowVar, "alpha_start", 0.55f);
    topShadowAlphaEnd = num(shadowVar, "alpha_end", 0.0f);

    const auto ts = child(drawer, "tab_style");
    tabStyle.underline = colourFrom(str(ts, "underline_colour"), juce::Colour(0xFFD8B878));
    tabStyle.glow = colourFrom(str(ts, "glow_colour"), juce::Colour(0xFFD8B878));
    tabStyle.underlineH = num(ts, "underline_h", 2.0f);
    tabStyle.glowAlpha = num(ts, "glow_alpha", 0.18f);
    tabStyle.glowHeight = num(ts, "glow_height", 28.0f);
    tabStyle.activeText = colourFrom(str(ts, "active_text"), juce::Colour(0xFFF0C76E));
    tabStyle.inactiveText = colourFrom(str(ts, "inactive_text"), juce::Colour(0xFFC4B498));
    tabStyle.divider = colourFrom(str(ts, "divider"), juce::Colour(0xFF2E271C));

    const auto sp = child(root, "spotlight");
    spotlight.alpha = num(sp, "alpha", 0.42f);
    spotlight.colour = colourFrom(str(sp, "colour"), juce::Colour(0xFF0D0B09));
    spotlight.veilBounds = rectFromArray(child(sp, "veil_bounds"));
    spotlight.holeRadius = num(sp, "hole_radius", 44.0f);
    spotlight.glowRadius = num(sp, "glow_radius", 40.0f);
    spotlight.glowColour = colourFrom(str(sp, "glow_colour"), juce::Colour(0xFFD8B878));
    spotlight.glowWidth = num(sp, "glow_width_px", 1.5f);
    spotlight.glowAlpha = num(sp, "glow_alpha", 0.85f);
    const auto feather = child(sp, "feather");
    if (auto* qs = child(feather, "quarter_size").getArray())
        if (qs->size() >= 2)
        {
            spotlight.featherQuarterW = juce::jmax(8, (int) (double) (*qs)[0]);
            spotlight.featherQuarterH = juce::jmax(8, (int) (double) (*qs)[1]);
        }
    spotlight.featherBoxRadius = (int) num(feather, "box_radius_qpx", 5.0f);
    spotlight.featherPasses = (int) num(feather, "blur_passes", 3.0f);
    spotlight.ellipseRx = num(feather, "ellipse_rx_px", 46.0f);
    spotlight.ellipseRy = num(feather, "ellipse_ry_px", 66.0f);
    spotlight.ellipseCenterYOffset = num(feather, "ellipse_center_y_offset_px", 12.0f);

    const auto tp = child(root, "typography");
    typo.floorTag = num(tp, "floor_tag_px", 10.0f);
    typo.floorControl = num(tp, "floor_control_px", 11.5f);
    typo.tabLabel = num(tp, "tab_label_px", 11.5f);
    typo.cardLabel = num(tp, "card_label_px", 11.5f);
    typo.cardValue = num(tp, "card_value_px", 12.0f);
    typo.controlButton = num(tp, "control_button_px", 11.5f);
    typo.cardHint = num(tp, "card_hint_px", 10.5f);
    typo.infoTitle = num(tp, "info_title_px", 12.0f);
    typo.infoBody = num(tp, "info_body_px", 10.5f);
    typo.captionTitle = num(tp, "caption_title_px", 15.5f);
    typo.captionBody = num(tp, "caption_body_px", 12.0f);
    typo.captionLineHeight = num(tp, "caption_line_height_px", 15.5f);
    typo.aboutTitle = num(tp, "about_title_px", 24.0f);
    typo.aboutBody = num(tp, "about_body_px", 11.5f);

    if (auto* names = child(root, "param_display_names").getDynamicObject())
        for (const auto& prop : names->getProperties())
            displayNames[prop.name.toString()] = prop.value.toString();

    if (auto* pairArr = child(root, "contrast_pairs").getArray())
    {
        for (const auto& pv : *pairArr)
        {
            ContrastPair pair;
            pair.role = str(pv, "role");
            pair.fg = colourFrom(str(pv, "fg"));
            pair.bg = colourFrom(str(pv, "bg"));
            pair.minRatio = num(pv, "min", 5.5f);
            contrastPairs.push_back(pair);
        }
    }

    // About overlay.
    const auto av = child(root, "about");
    about.cardBounds = rectFromArray(child(av, "card_bounds"));
    about.backdropAlpha = num(av, "backdrop_alpha", 0.72f);
    about.backdropColour = colourFrom(str(av, "backdrop_colour"), juce::Colour(0xFF0D0B0A));
    about.bgColour = colourFrom(str(av, "bg_colour"), juce::Colour(0xFF151311));
    const auto fo = child(av, "frame_outer");
    about.frameOuterColour = colourFrom(str(fo, "colour"), juce::Colour(0xFF8A6D3B));
    about.frameOuterWidth = num(fo, "width", 1.2f);
    const auto fi = child(av, "frame_inner");
    about.frameInnerColour = colourFrom(str(fi, "colour"), juce::Colour(0xFF8A6D3B));
    about.frameInnerWidth = num(fi, "width", 0.8f);
    about.frameInnerInset = num(fi, "inset", 6.0f);
    const auto ban = child(av, "banner");
    about.bannerAsset = str(ban, "asset");
    about.bannerBounds = rectFromArray(child(ban, "bounds"));
    if (auto* elems = child(av, "elements").getDynamicObject())
    {
        for (const auto& prop : elems->getProperties())
        {
            AboutElementSpec e;
            e.id = prop.name.toString();
            const auto& ev = prop.value;
            e.text = str(ev, "text");
            e.fontName = str(ev, "font");
            e.size = num(ev, "size", 12.0f);
            e.align = str(ev, "align");
            e.colour = colourFrom(str(ev, "colour"), juce::Colour(0xFFE8DCC8));
            e.bounds = rectFromArray(child(ev, "bounds"));
            about.elements[e.id] = e;
        }
    }

    // Tabs and controls.
    if (auto* tabArr = child(root, "tabs").getArray())
    {
        for (const auto& tv : *tabArr)
        {
            AdvTabSpec tab;
            tab.index = (int) num(tv, "index", (float) tabs.size());
            tab.id = str(tv, "id");
            tab.number = str(tv, "number");
            tab.label = str(tv, "label");
            tab.title = str(tv, "title");
            tab.tabRect = rectFromArray(child(tv, "tab_rect"));
            tab.spotlight = stringArray(child(tv, "spotlight"));
            tab.captionTitle = str(tv, "caption_title");
            tab.captionLines = stringArray(child(tv, "caption_lines"));

            const auto codex = child(tv, "codex");
            tab.codexAsset = str(codex, "asset");
            const auto modesVar = child(codex, "modes");
            if (modesVar.isObject())
            {
                tab.hasCodexModes = true;
                if (auto* mo = modesVar.getDynamicObject())
                {
                    for (const auto& prop : mo->getProperties())
                    {
                        AdvModeSpec ms;
                        ms.asset = str(prop.value, "asset");
                        ms.title = str(prop.value, "caption_title");
                        ms.lines = stringArray(child(prop.value, "caption_lines"));
                        tab.codexModes[prop.name.toString()] = ms;
                    }
                }
            }

            if (auto* dimModes = child(tv, "dim_by_fuzz_mode").getDynamicObject())
            {
                for (const auto& prop : dimModes->getProperties())
                    tab.dimByFuzzMode[prop.name.toString()] = stringArray(prop.value);
            }

            if (auto* ctrlArr = child(tv, "controls").getArray())
            {
                for (const auto& cv : *ctrlArr)
                {
                    AdvControlSpec c;
                    c.id = str(cv, "id");
                    c.type = str(cv, "type");
                    c.widget = str(cv, "widget");
                    c.layoutKind = str(cv, "layout");
                    c.displayName = str(cv, "display_name");
                    c.label = str(cv, "label");
                    c.unit = str(cv, "unit");
                    c.role = str(cv, "role");
                    c.hint = str(cv, "hint");
                    c.title = str(cv, "title");
                    c.bounds = rectFromArray(child(cv, "bounds"));

                    const auto lr = child(cv, "label_rect");
                    if (hasRect(lr)) { c.labelRect = rectFromArray(lr); c.hasLabelRect = true; }
                    const auto cr = child(cv, "control_rect");
                    if (hasRect(cr)) { c.controlRect = rectFromArray(cr); c.hasControlRect = true; }
                    const auto vr = child(cv, "value_rect");
                    if (hasRect(vr)) { c.valueRect = rectFromArray(vr); c.hasValueRect = true; }
                    const auto hr = child(cv, "hint_rect");
                    if (hasRect(hr)) { c.hintRect = rectFromArray(hr); c.hasHintRect = true; }
                    const auto br = child(cv, "bar_rect");
                    if (hasRect(br)) { c.barRect = rectFromArray(br); c.hasBarRect = true; }

                    c.choices = stringArray(child(cv, "choices"));
                    c.segLabels = stringArray(child(cv, "seg_labels"));
                    const auto rangeVar = child(cv, "range");
                    if (rangeVar.isArray())
                    {
                        c.minValue = arrayNum(rangeVar, 0);
                        c.maxValue = arrayNum(rangeVar, 1);
                    }
                    c.logarithmic = (bool) child(cv, "logarithmic");

                    const auto defVar = child(cv, "default");
                    if (c.type == "Bool")
                    {
                        c.defaultValueIsBool = true;
                        c.defaultValueBool = (bool) defVar;
                        c.defaultValue = c.defaultValueBool ? 1.0f : 0.0f;
                    }
                    else if (c.type == "Choice")
                    {
                        c.defaultValueChoice = (int) (double) defVar;
                        c.defaultValue = (float) c.defaultValueChoice;
                    }
                    else
                    {
                        c.defaultValue = (float) (double) defVar;
                    }

                    const auto dim = child(cv, "dim_when");
                    if (dim.isObject())
                    {
                        c.hasDim = true;
                        c.dimParam = str(dim, "param");
                        c.dimOp = str(dim, "op");
                        const auto val = child(dim, "value");
                        if (val.isBool())
                        {
                            c.dimIsBool = true;
                            c.dimBoolValue = (bool) val;
                        }
                        else
                        {
                            c.dimValue = (float) (double) val;
                        }
                    }

                    c.infoLines = stringArray(child(cv, "lines"));
                    c.infoSizes = floatArray(child(cv, "line_sizes"));
                    c.infoColours = stringArray(child(cv, "line_colours"));
                    c.infoWrap = boolArray(child(cv, "line_wrap"));
                    c.bars = stringArray(child(cv, "bars"));
                    c.mockWeights = floatArray(child(cv, "mock_weights"));
                    c.mockF0 = num(cv, "mock_f0_hz", 0.0f);
                    c.dimLabel = str(cv, "dim_label");
                    c.buttons = stringArray(child(cv, "buttons"));
                    if (auto* bindings = child(cv, "mock_bindings").getArray())
                    {
                        for (const auto& bv : *bindings)
                        {
                            if (bv.isArray() && bv.getArray() != nullptr && bv.getArray()->size() >= 2)
                            {
                                AdvControlSpec::CcSample s;
                                s.name = (*bv.getArray())[0].toString();
                                s.cc = (int) (double) (*bv.getArray())[1];
                                c.mockBindings.add(s);
                            }
                        }
                    }
                    tab.controls.add(c);
                }
            }
            tabs.push_back(std::move(tab));
        }
    }
}
} // namespace tenebrae
