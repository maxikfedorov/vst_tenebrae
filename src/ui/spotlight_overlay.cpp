#include "spotlight_overlay.h"

#include "layout_loader.h"

#include <cmath>
#include <vector>

namespace tenebrae
{
namespace
{
void boxBlurHorizontal(std::vector<float>& buffer, int w, int h, int radius)
{
    if (radius <= 0)
        return;
    std::vector<float> out(buffer.size(), 0.0f);
    const int window = radius * 2 + 1;
    for (int y = 0; y < h; ++y)
    {
        const int row = y * w;
        for (int x = 0; x < w; ++x)
        {
            float sum = 0.0f;
            for (int k = -radius; k <= radius; ++k)
            {
                const int xx = juce::jlimit(0, w - 1, x + k);
                sum += buffer[(size_t) (row + xx)];
            }
            out[(size_t) (row + x)] = sum / (float) window;
        }
    }
    buffer.swap(out);
}

void boxBlurVertical(std::vector<float>& buffer, int w, int h, int radius)
{
    if (radius <= 0)
        return;
    std::vector<float> out(buffer.size(), 0.0f);
    const int window = radius * 2 + 1;
    for (int x = 0; x < w; ++x)
    {
        for (int y = 0; y < h; ++y)
        {
            float sum = 0.0f;
            for (int k = -radius; k <= radius; ++k)
            {
                const int yy = juce::jlimit(0, h - 1, y + k);
                sum += buffer[(size_t) (yy * w + x)];
            }
            out[(size_t) (y * w + x)] = sum / (float) window;
        }
    }
    buffer.swap(out);
}
} // namespace

SpotlightOverlay::SpotlightOverlay(const AdvancedLayoutData& l)
    : layout(l)
{
    setInterceptsMouseClicks(false, false);
    rebuildMask();
}

void SpotlightOverlay::setActiveTab(int index)
{
    const int next = juce::jlimit(0, juce::jmax(0, layout.getNumTabs() - 1), index);
    if (next != tab || ! veilMask.isValid())
    {
        tab = next;
        rebuildMask();
    }
    repaint();
}

void SpotlightOverlay::snapAlpha(float alpha)
{
    stopTimer();
    fadeAnimating = false;
    fadeAlpha = juce::jlimit(0.0f, 1.0f, alpha);
    fadeStartAlpha = fadeTargetAlpha = fadeAlpha;
    repaint();
}

void SpotlightOverlay::fadeTo(float targetAlpha, int durationMs)
{
    const float target = juce::jlimit(0.0f, 1.0f, targetAlpha);
    stopTimer();
    if (durationMs <= 0)
    {
        snapAlpha(target);
        if (onFadeFinished)
            onFadeFinished();
        return;
    }
    fadeStartAlpha = fadeAlpha;
    fadeTargetAlpha = target;
    fadeDurationMs = durationMs;
    fadeStartMs = juce::Time::getMillisecondCounterHiRes();
    fadeAnimating = true;
    startTimerHz(60);
}

void SpotlightOverlay::timerCallback()
{
    if (! fadeAnimating)
    {
        stopTimer();
        return;
    }
    const double now = juce::Time::getMillisecondCounterHiRes();
    const float t = juce::jlimit(0.0f, 1.0f,
                                 (float) ((now - fadeStartMs) / (double) fadeDurationMs));
    // Smoothstep: zero slope at both ends so both the darkening and its
    // removal feel gradual instead of snapping in/out.
    const float eased = t * t * (3.0f - 2.0f * t);
    fadeAlpha = juce::jlimit(0.0f, 1.0f,
                             fadeStartAlpha + (fadeTargetAlpha - fadeStartAlpha) * eased);
    if (t >= 1.0f)
    {
        fadeAlpha = fadeTargetAlpha;
        fadeAnimating = false;
        stopTimer();
        repaint();
        if (onFadeFinished)
            onFadeFinished();
        return;
    }
    repaint();
    if (auto* parent = getParentComponent())
        parent->repaint();
}

void SpotlightOverlay::rebuildMask()
{
    const auto& sp = layout.spotlight;
    const auto& tabSpec = layout.getTab(tab);
    const auto& base = LayoutData::instance();
    const int w = juce::jmax(8, sp.featherQuarterW);
    const int h = juce::jmax(8, sp.featherQuarterH);
    const auto veil = sp.veilBounds;
    const float stepX = veil.getWidth() / (float) w;
    const float stepY = veil.getHeight() / (float) h;

    std::vector<float> hole((size_t) w * h, 0.0f);
    for (const auto& id : tabSpec.spotlight)
    {
        for (const auto& knob : base.knobs)
        {
            if (id != knob.id)
                continue;
            const float cx = knob.center.x;
            const float cy = knob.center.y + sp.ellipseCenterYOffset;
            for (int py = 0; py < h; ++py)
            {
                const float designY = veil.getY() + ((float) py + 0.5f) * stepY;
                for (int px = 0; px < w; ++px)
                {
                    const float designX = veil.getX() + ((float) px + 0.5f) * stepX;
                    const float dx = (designX - cx) / juce::jmax(1.0f, sp.ellipseRx);
                    const float dy = (designY - cy) / juce::jmax(1.0f, sp.ellipseRy);
                    const float d = std::sqrt(dx * dx + dy * dy);
                    const float t = juce::jlimit(0.0f, 1.0f, (1.15f - d) / 0.30f);
                    const float v = t * t * (3.0f - 2.0f * t);
                    const size_t idx = (size_t) (py * w + px);
                    hole[idx] = juce::jmax(hole[idx], v);
                }
            }
        }
    }

    const int radius = juce::jmax(1, sp.featherBoxRadius);
    for (int pass = 0; pass < juce::jmax(1, sp.featherPasses); ++pass)
    {
        boxBlurHorizontal(hole, w, h, radius);
        boxBlurVertical(hole, w, h, radius);
    }

    veilMask = juce::Image(juce::Image::ARGB, w, h, true);
    for (int py = 0; py < h; ++py)
    {
        for (int px = 0; px < w; ++px)
        {
            const float cut = juce::jlimit(0.0f, 1.0f, hole[(size_t) (py * w + px)]);
            const float a = juce::jlimit(0.0f, 1.0f, sp.alpha * (1.0f - cut));
            veilMask.setPixelAt(px, py, sp.colour.withAlpha((juce::uint8) juce::roundToInt(a * 255.0f)));
        }
    }
}

void SpotlightOverlay::paint(juce::Graphics& g)
{
    if (! active || fadeAlpha <= 0.001f)
        return;
    if (! veilMask.isValid())
        rebuildMask();
    const auto& sp = layout.spotlight;
    const auto& tabSpec = layout.getTab(tab);
    const auto& base = LayoutData::instance();

    juce::Graphics::ScopedSaveState state(g);
    g.addTransform(juce::AffineTransform(designScale, 0.0f, 0.0f, 0.0f, designScale, 0.0f));
    g.beginTransparencyLayer(fadeAlpha);
    g.setColour(juce::Colours::white);
    g.setOpacity(1.0f);
    g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);
    g.drawImage(veilMask, sp.veilBounds, juce::RectanglePlacement::stretchToFit, false);

    for (const auto& id : tabSpec.spotlight)
        for (const auto& knob : base.knobs)
            if (id == knob.id)
            {
                const float r = sp.glowRadius;
                g.setColour(sp.glowColour.withAlpha(sp.glowAlpha));
                g.drawEllipse(juce::Rectangle<float>(r * 2.0f, r * 2.0f).withCentre(knob.center),
                              sp.glowWidth);
            }
    g.endTransparencyLayer();
}
}
