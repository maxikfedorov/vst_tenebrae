#include "about_overlay.h"

#include "advanced_layout.h"
#include "sprite_mip_cache.h"
#include "tenebrae_look_and_feel.h"

namespace tenebrae
{
AboutOverlay::AboutOverlay(SpriteMipCache& cache)
    : mips(cache)
{
    setAlwaysOnTop(true);
    setVisible(false);
    setWantsKeyboardFocus(true);
    setMouseCursor(juce::MouseCursor::PointingHandCursor);
}

float AboutOverlay::scale() const noexcept
{
    return juce::jmax(0.5f, (float) getWidth() / 960.0f);
}

juce::Point<float> AboutOverlay::toDesign(juce::Point<float> p) const
{
    const float s = scale();
    return { p.x / s, p.y / s };
}

juce::Rectangle<float> AboutOverlay::cardBoundsDesign() const
{
    return AdvancedLayoutData::instance().getAbout().cardBounds;
}

void AboutOverlay::open()
{
    setVisible(true);
    toFront(true);
    grabKeyboardFocus();
    repaint();
}

void AboutOverlay::close()
{
    setVisible(false);
    repaint();
}

void AboutOverlay::dismiss()
{
    close();
    if (onDismiss)
        onDismiss();
}

void AboutOverlay::paint(juce::Graphics& g)
{
    const auto& about = AdvancedLayoutData::instance().getAbout();
    const auto& elems = about.elements;
    const float s = scale();
    juce::Graphics::ScopedSaveState state(g);
    g.addTransform(juce::AffineTransform(s, 0.0f, 0.0f, 0.0f, s, 0.0f));

    g.setColour(about.backdropColour.withAlpha(about.backdropAlpha));
    g.fillRect(juce::Rectangle<float>(0.0f, 0.0f, 960.0f, 720.0f));

    const auto card = about.cardBounds;
    g.setColour(about.bgColour);
    g.fillRoundedRectangle(card, 8.0f);
    g.setColour(about.frameOuterColour);
    g.drawRoundedRectangle(card.reduced(0.5f), 8.0f, about.frameOuterWidth);
    g.setColour(about.frameInnerColour.withAlpha(0.40f));
    g.drawRoundedRectangle(card.reduced(about.frameInnerInset), 5.0f,
                           about.frameInnerWidth);

    // Banner.
    auto banner = mips.getSource(about.bannerAsset);
    if (! banner.isValid())
        banner = mips.get(about.bannerAsset, about.bannerBounds.getWidth() * s,
                          juce::jmax(1.0f, g.getInternalContext().getPhysicalPixelScaleFactor()),
                          2.0f);
    if (banner.isValid())
    {
        juce::Graphics::ScopedSaveState imgState(g);
        g.setColour(juce::Colours::white);
        g.setOpacity(1.0f);
        g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);
        g.drawImage(banner, about.bannerBounds, juce::RectanglePlacement::stretchToFit, false);
    }
    g.setColour(juce::Colour(0xFF6E5834));
    g.drawRect(about.bannerBounds, 1.0f);

    for (const auto& [id, e] : elems)
    {
        if (id == "divider")
        {
            g.setColour(e.colour);
            g.fillRect(e.bounds);
            continue;
        }
        if (id == "close")
        {
            g.setColour(hoverClose ? juce::Colour(0xFF2B1F13) : juce::Colour(0xFF1E1B17));
            g.fillRoundedRectangle(e.bounds, 3.0f);
            g.setColour(juce::Colour(0xFF4E4029));
            g.drawRoundedRectangle(e.bounds.reduced(0.5f), 3.0f, 1.0f);
        }
        g.setColour(e.colour);
        const float px = e.size > 0.0f ? e.size : 11.5f;
        if (e.fontName.contains("Garamond"))
            g.setFont(TenebraeLookAndFeel::displayFont(px));
        else if (e.fontName.contains("Bold"))
            g.setFont(TenebraeLookAndFeel::boldFont(px));
        else
            g.setFont(TenebraeLookAndFeel::uiFont(px));
        g.drawFittedText(e.text, e.bounds.toNearestInt(), juce::Justification::centred, 1, 1.0f);
    }
}

void AboutOverlay::mouseDown(const juce::MouseEvent& e)
{
    const auto p = toDesign(e.position);
    mouseDownInsideCard = cardBoundsDesign().contains(p);
}

void AboutOverlay::mouseUp(const juce::MouseEvent& e)
{
    const auto& about = AdvancedLayoutData::instance().getAbout();
    const auto p = toDesign(e.position);
    const auto it = about.elements.find("close");
    const bool onClose = it != about.elements.end() && it->second.bounds.contains(p);
    if (! mouseDownInsideCard || onClose || ! cardBoundsDesign().contains(p))
        dismiss();
}

void AboutOverlay::mouseMove(const juce::MouseEvent& e)
{
    const auto& about = AdvancedLayoutData::instance().getAbout();
    const auto p = toDesign(e.position);
    const auto it = about.elements.find("close");
    const bool nowHover = it != about.elements.end() && it->second.bounds.contains(p);
    if (nowHover != hoverClose)
    {
        hoverClose = nowHover;
        repaint();
    }
}

bool AboutOverlay::keyPressed(const juce::KeyPress& key)
{
    if (key.getKeyCode() == juce::KeyPress::escapeKey)
    {
        dismiss();
        return true;
    }
    return false;
}
} // namespace tenebrae
