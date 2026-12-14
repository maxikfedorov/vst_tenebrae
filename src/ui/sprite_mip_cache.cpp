#include "sprite_mip_cache.h"

#include <BinaryData.h>

namespace tenebrae
{
namespace
{
constexpr int kLadder[] = { 48, 64, 96, 128, 160, 192, 256, 320, 384, 512, 640, 768, 1024 };

struct AssetRef
{
    const char* name;
    const char* data;
    int size;
    bool buildLevels;
};

const AssetRef kAssets[] = {
    { "pedal_body.png", BinaryData::pedal_body_png, BinaryData::pedal_body_pngSize, true },
    { "pedal_boil.jpg", BinaryData::pedal_boil_jpg, BinaryData::pedal_boil_jpgSize, true },
    { "pedal_boil_v2.jpg", BinaryData::pedal_boil_v2_jpg, BinaryData::pedal_boil_v2_jpgSize, true },
    { "pedal_boil_v2_bloom.png", BinaryData::pedal_boil_v2_bloom_png,
      BinaryData::pedal_boil_v2_bloom_pngSize, true },
    { "pedal_eclipse.jpg", BinaryData::pedal_eclipse_jpg, BinaryData::pedal_eclipse_jpgSize, true },
    { "pedal_skull.jpg", BinaryData::pedal_skull_jpg, BinaryData::pedal_skull_jpgSize, true },
    { "pedal_emissive_boil.png", BinaryData::pedal_emissive_boil_png,
      BinaryData::pedal_emissive_boil_pngSize, true },
    { "pedal_emissive_eclipse.png", BinaryData::pedal_emissive_eclipse_png,
      BinaryData::pedal_emissive_eclipse_pngSize, true },
    { "pedal_emissive_skull.png", BinaryData::pedal_emissive_skull_png,
      BinaryData::pedal_emissive_skull_pngSize, true },
    { "bg_tenebrae.jpg", BinaryData::bg_tenebrae_jpg, BinaryData::bg_tenebrae_jpgSize, true },
    { "knob_tenebrae.png", BinaryData::knob_tenebrae_png, BinaryData::knob_tenebrae_pngSize, true },
    { "fs_button.png", BinaryData::fs_button_png, BinaryData::fs_button_pngSize, true },
    { "sw_pos_up.png", BinaryData::sw_pos_up_png, BinaryData::sw_pos_up_pngSize, true },
    { "sw_pos_center.png", BinaryData::sw_pos_center_png, BinaryData::sw_pos_center_pngSize, true },
    { "sw_pos_down.png", BinaryData::sw_pos_down_png, BinaryData::sw_pos_down_pngSize, true },
    { "pedal_underglow.png", BinaryData::pedal_underglow_png,
      BinaryData::pedal_underglow_pngSize, true },
    { "icon_undo.png", BinaryData::icon_undo_png, BinaryData::icon_undo_pngSize, true },
    { "icon_redo.png", BinaryData::icon_redo_png, BinaryData::icon_redo_pngSize, true },
    { "icon_lock_closed.png", BinaryData::icon_lock_closed_png, BinaryData::icon_lock_closed_pngSize, true },
    { "icon_lock_open.png", BinaryData::icon_lock_open_png, BinaryData::icon_lock_open_pngSize, true },
    { "icon_trim.png", BinaryData::icon_trim_png, BinaryData::icon_trim_pngSize, true },
    { "codex_tab1_di_sculpt.jpg", BinaryData::codex_tab1_di_sculpt_jpg, BinaryData::codex_tab1_di_sculpt_jpgSize, true },
    { "codex_tab2_clank.jpg", BinaryData::codex_tab2_clank_jpg, BinaryData::codex_tab2_clank_jpgSize, true },
    { "codex_tab3_boil.jpg", BinaryData::codex_tab3_boil_jpg, BinaryData::codex_tab3_boil_jpgSize, true },
    { "codex_tab3_sub.jpg", BinaryData::codex_tab3_sub_jpg, BinaryData::codex_tab3_sub_jpgSize, true },
    { "codex_tab3_fold.jpg", BinaryData::codex_tab3_fold_jpg, BinaryData::codex_tab3_fold_jpgSize, true },
    { "codex_tab4_register.jpg", BinaryData::codex_tab4_register_jpg, BinaryData::codex_tab4_register_jpgSize, true },
    { "codex_tab5_amp_interface.jpg", BinaryData::codex_tab5_amp_interface_jpg, BinaryData::codex_tab5_amp_interface_jpgSize, true },
    { "about_banner.jpg", BinaryData::about_banner_jpg, BinaryData::about_banner_jpgSize, true },
};

juce::Image loadEmbedded(const char* data, int size)
{
    return juce::ImageFileFormat::loadFrom(data, (size_t) size);
}

juce::Image toArgb(juce::Image image)
{
    if (! image.isValid() || image.getFormat() == juce::Image::ARGB)
        return image;
    juce::Image out(juce::Image::ARGB, image.getWidth(), image.getHeight(), true);
    juce::Graphics g(out);
    g.drawImage(image, juce::Rectangle<float>(0.0f, 0.0f, (float) out.getWidth(),
                                              (float) out.getHeight()));
    return out;
}

juce::Image toArgbMask(juce::Image image)
{
    if (! image.isValid())
        return {};
    juce::Image out(juce::Image::ARGB, image.getWidth(), image.getHeight(), true);
    juce::Image::BitmapData src(image, juce::Image::BitmapData::readOnly);
    juce::Image::BitmapData dst(out, juce::Image::BitmapData::writeOnly);
    for (int y = 0; y < out.getHeight(); ++y)
        for (int x = 0; x < out.getWidth(); ++x)
        {
            const auto c = src.getPixelColour(x, y);
            const auto v = juce::jlimit(0, 255, juce::roundToInt(
                (0.2126f * c.getFloatRed() + 0.7152f * c.getFloatGreen()
                 + 0.0722f * c.getFloatBlue()) * 255.0f));
            dst.setPixelColour(x, y, juce::Colours::white.withAlpha((juce::uint8) v));
        }
    return out;
}

juce::Image applyBodyAlpha(juce::Image plateRgb, juce::Image bodyRgba)
{
    if (! plateRgb.isValid() || ! bodyRgba.isValid()
        || plateRgb.getWidth() != bodyRgba.getWidth()
        || plateRgb.getHeight() != bodyRgba.getHeight())
        return {};

    juce::Image out(juce::Image::ARGB, plateRgb.getWidth(), plateRgb.getHeight(), true);
    juce::Image::BitmapData src(plateRgb, juce::Image::BitmapData::readOnly);
    juce::Image::BitmapData alpha(bodyRgba, juce::Image::BitmapData::readOnly);
    juce::Image::BitmapData dst(out, juce::Image::BitmapData::writeOnly);

    for (int y = 0; y < out.getHeight(); ++y)
        for (int x = 0; x < out.getWidth(); ++x)
        {
            const auto rgb = src.getPixelColour(x, y);
            const auto a = alpha.getPixelColour(x, y).getAlpha();
            dst.setPixelColour(x, y, rgb.withAlpha(a));
        }
    return out;
}
} // namespace

void SpriteMipCache::loadAll()
{
    entries.clear();

    for (const auto& a : kAssets)
    {
        auto image = loadEmbedded(a.data, a.size);
        jassert(image.isValid());
        if (! image.isValid())
            continue;
        if (juce::String(a.name) == "pedal_underglow.png")
            add(a.name, toArgbMask(image), a.buildLevels);
        else
            add(a.name, toArgb(image), a.buildLevels);
    }

    // Full-plate JPEGs are clipped by the body alpha once, here.
    const auto body = getSource("pedal_body.png");
    for (const auto& [state, name] : std::initializer_list<std::pair<const char*, const char*>> {
             { "boil", "pedal_boil.jpg" }, { "boil_v2", "pedal_boil_v2.jpg" },
             { "eclipse", "pedal_eclipse.jpg" }, { "skull_peak", "pedal_skull.jpg" } })
    {
        auto plate = applyBodyAlpha(getSource(name), body);
        jassert(plate.isValid());
        if (plate.isValid())
        {
            entries[name].source = plate;
            buildLevels(entries[name]);
        }
    }
    loaded = ! entries.empty();
}

void SpriteMipCache::add(const juce::String& name, juce::Image source, bool buildLevelsWanted)
{
    Entry e;
    e.source = std::move(source);
    if (buildLevelsWanted && e.source.isValid())
        buildLevels(e);
    entries[name] = std::move(e);
}

void SpriteMipCache::buildLevels(Entry& e) const
{
    e.levels.clear();
    const int srcW = e.source.getWidth();
    for (const int target : kLadder)
    {
        if (target > srcW)
            continue;
        const int h = juce::jmax(1, juce::roundToInt((float) e.source.getHeight()
                                                      * (float) target / (float) srcW));
        juce::Image level(juce::Image::ARGB, target, h, true);
        {
            juce::Graphics g(level);
            g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);
            g.setColour(juce::Colours::white);
            g.setOpacity(1.0f);
            g.drawImage(e.source, juce::Rectangle<float>(0.0f, 0.0f, (float) target, (float) h));
        }
        e.levels.emplace_back(target, std::move(level));
    }
    if (e.levels.empty() && e.source.isValid())
        e.levels.emplace_back(srcW, e.source);
}

juce::Image SpriteMipCache::get(const juce::String& assetName, float targetPx,
                                float pixelScale, float oversample) const
{
    const auto it = entries.find(assetName);
    if (it == entries.end())
        return {};
    const auto& levels = it->second.levels;
    if (levels.empty())
        return it->second.source;
    const float wanted = juce::jmax(1.0f, targetPx * juce::jmax(1.0f, pixelScale)
                                            * juce::jmax(1.0f, oversample));
    for (const auto& level : levels)
        if ((float) level.first >= wanted)
            return level.second;
    return levels.back().second;
}

juce::Image SpriteMipCache::getSource(const juce::String& assetName) const
{
    const auto it = entries.find(assetName);
    return it == entries.end() ? juce::Image{} : it->second.source;
}

bool SpriteMipCache::contains(const juce::String& assetName) const
{
    return entries.find(assetName) != entries.end();
}

float SpriteMipCache::sourceWidth(const juce::String& assetName) const
{
    const auto it = entries.find(assetName);
    return it == entries.end() ? 0.0f : (float) it->second.source.getWidth();
}

juce::Image SpriteMipCache::plate(const juce::String& state) const
{
    if (state == "v1")
        return getSource("pedal_body.png");
    if (state == "boil")
        return getSource("pedal_boil.jpg");
    if (state == "boil_v2")
        return getSource("pedal_boil_v2.jpg");
    if (state == "eclipse")
        return getSource("pedal_eclipse.jpg");
    if (state == "skull_peak")
        return getSource("pedal_skull.jpg");
    return getSource("pedal_body.png");
}
} // namespace tenebrae
