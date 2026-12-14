#include "advanced_drawer.h"

#include "adv_controls.h"
#include "midi_cc_router.h"
#include "plugin_processor.h"
#include "tenebrae_look_and_feel.h"

#include <cmath>

namespace tenebrae
{
namespace
{
using Lnf = TenebraeLookAndFeel;

float rawParam(juce::AudioProcessorValueTreeState& apvts, const char* id, float fallback = 0.0f)
{
    if (auto* p = apvts.getRawParameterValue(id))
        return p->load(std::memory_order_relaxed);
    return fallback;
}

juce::Font fontByName(const juce::String& name, float px)
{
    if (name.containsIgnoreCase("Garamond"))
        return Lnf::displayFont(px);
    if (name.containsIgnoreCase("Bold"))
        return Lnf::boldFont(px);
    return Lnf::uiFont(px);
}
} // namespace

class AdvancedDrawer::BrainTimer : public juce::Timer
{
public:
    explicit BrainTimer(AdvancedDrawer& o) : owner(o) {}
    void timerCallback() override
    {
        if (! owner.isFullyOpen() || owner.activeTab != 3
            || owner.processor.getReactiveLevel() <= 1.0e-4f)
        {
            stopTimer();
            owner.repaint();
            return;
        }
        owner.repaint();
    }
private:
    AdvancedDrawer& owner;
};

AdvancedDrawer::AdvancedDrawer(TenebraeAudioProcessor& p, MidiCcRouter& r, SpriteMipCache& cache)
    : processor(p), router(r), mips(cache), layout(AdvancedLayoutData::instance())
{
    setOpaque(false);
    brainTimer = std::make_unique<BrainTimer>(*this);
    for (const auto& spec : kParamSpecs)
        processor.parameters().addParameterListener(spec.id, this);
    rebuildControlsForTab();
    applyLayoutSize();
    updateSlidePosition();
}

AdvancedDrawer::~AdvancedDrawer()
{
    stopTimer();
    if (brainTimer)
        brainTimer->stopTimer();
    for (const auto& spec : kParamSpecs)
        processor.parameters().removeParameterListener(spec.id, this);
}

void AdvancedDrawer::notifyOpenState()
{
    if (onOpenStateChanged)
        onOpenStateChanged();
}

void AdvancedDrawer::setDesignScale(float scale)
{
    designScale = juce::jmax(0.5f, scale);
    applyLayoutSize();
    updateSlidePosition();
    repaint();
}

void AdvancedDrawer::applyLayoutSize()
{
    const float s = designScale;
    setSize(juce::roundToInt(960.0f * s), juce::roundToInt(416.0f * s));
    layoutControls();
}

void AdvancedDrawer::updateSlidePosition()
{
    const float s = designScale;
    const float y = 304.0f * s + (1.0f - progress) * 416.0f * s;
    setTopLeftPosition(0, juce::roundToInt(y));
}

void AdvancedDrawer::setSlideBuffered(bool enabled)
{
    if (slideBuffered == enabled)
        return;
    slideBuffered = enabled;
    setBufferedToImage(enabled);
}

void AdvancedDrawer::layoutControls()
{
    const float s = designScale;
    for (auto* c : controls)
    {
        const auto b = c->controlSpec().bounds;
        c->setDesignScale(s);
        c->setBounds(juce::roundToInt(b.getX() * s),
                     juce::roundToInt((b.getY() - 304.0f) * s),
                     juce::roundToInt(b.getWidth() * s),
                     juce::roundToInt(b.getHeight() * s));
    }
}

void AdvancedDrawer::open(bool animate)
{
    targetOpen = true;
    if (! animate)
    {
        setOpenImmediate(true);
        return;
    }
    if (progress >= 0.999f)
    {
        progress = 1.0f;
        setVisible(true);
        setSlideBuffered(false);
        updateSlidePosition();
        ensureBrainMonitor();
        notifyOpenState();
        return;
    }
    animStartProgress = progress;
    animStartMs = juce::Time::getMillisecondCounterHiRes();
    animateToTarget = true;
    setVisible(true);
    setSlideBuffered(true);
    if (! isTimerRunning())
        startTimerHz(60);
    notifyOpenState();
}

void AdvancedDrawer::close(bool animate)
{
    targetOpen = false;
    if (brainTimer)
        brainTimer->stopTimer();
    if (! animate)
    {
        setOpenImmediate(false);
        return;
    }
    if (progress <= 0.0001f)
    {
        progress = 0.0f;
        setSlideBuffered(false);
        setVisible(false);
        notifyOpenState();
        return;
    }
    animStartProgress = progress;
    animStartMs = juce::Time::getMillisecondCounterHiRes();
    animateToTarget = false;
    setSlideBuffered(true);
    if (! isTimerRunning())
        startTimerHz(60);
    notifyOpenState();
}

void AdvancedDrawer::toggle()
{
    if (targetOpen)
        close(true);
    else
        open(true);
}

void AdvancedDrawer::setOpenImmediate(bool shouldOpen)
{
    stopTimer();
    targetOpen = shouldOpen;
    progress = shouldOpen ? 1.0f : 0.0f;
    animateToTarget = false;
    setSlideBuffered(false);
    if (brainTimer)
        brainTimer->stopTimer();
    if (shouldOpen)
    {
        setVisible(true);
        applyLayoutSize();
        updateSlidePosition();
        ensureBrainMonitor();
    }
    else
    {
        updateSlidePosition();
        setVisible(false);
    }
    notifyOpenState();
    repaint();
}

void AdvancedDrawer::timerCallback()
{
    const double now = juce::Time::getMillisecondCounterHiRes();
    const float t = juce::jlimit(0.0f, 1.0f, (float) ((now - animStartMs) / 170.0));
    const float eased = 1.0f - std::pow(1.0f - t, 3.0f);
    const float target = targetOpen ? 1.0f : 0.0f;
    progress = juce::jlimit(0.0f, 1.0f, animStartProgress + (target - animStartProgress) * eased);
    updateSlidePosition();
    if (t >= 1.0f)
    {
        progress = target;
        updateSlidePosition();
        stopTimer();
        animateToTarget = false;
        setSlideBuffered(false);
        if (! targetOpen)
        {
            setVisible(false);
        }
        else
        {
            ensureBrainMonitor();
        }
        notifyOpenState();
        if (onSlideFinished)
            onSlideFinished();
    }
    repaint();
}

void AdvancedDrawer::setActiveTab(int index)
{
    const int next = juce::jlimit(0, juce::jmax(0, layout.getNumTabs() - 1), index);
    if (next == activeTab && controls.size() > 0)
        return;
    activeTab = next;
    rebuildControlsForTab();
    if (brainTimer)
        brainTimer->stopTimer();
    ensureBrainMonitor();
    if (onActiveTabChanged)
        onActiveTabChanged(activeTab);
    repaint();
}

int AdvancedDrawer::registryControlCount() const
{
    int count = 0;
    for (int t = 0; t < layout.getNumTabs(); ++t)
        for (const auto& c : layout.getTab(t).controls)
            if (c.type == "Float" || c.type == "Bool" || c.type == "Choice")
                ++count;
    return count;
}

void AdvancedDrawer::rebuildControlsForTab()
{
    controls.clear();
    const auto& tab = layout.getTab(activeTab);
    for (const auto& spec : tab.controls)
    {
        if (spec.type != "Float" && spec.type != "Bool" && spec.type != "Choice")
            continue;
        auto* comp = new AdvControlComponent(processor, router, spec, mips);
        const juce::String id = spec.id;
        comp->setDimProvider([this, id]
        {
            const auto* s = layout.getTab(activeTab).findControl(id);
            return s != nullptr && isDimmed(*s);
        });
        controls.add(comp);
        addAndMakeVisible(comp);
        comp->setVisible(true);
    }
    layoutControls();
}

void AdvancedDrawer::refreshFromState()
{
    for (auto* c : controls)
        c->refresh();
    repaint();
}

bool AdvancedDrawer::isDimmed(const AdvControlSpec& c) const
{
    const auto& tab = layout.getTab(activeTab);
    const auto modeIt = tab.dimByFuzzMode.find(currentFuzzName());
    if (modeIt != tab.dimByFuzzMode.end() && modeIt->second.contains(c.id))
        return true;
    if (! c.hasDim)
        return false;
    const float v = rawParam(processor.parameters(), c.dimParam.toRawUTF8(), 0.0f);
    if (c.dimOp == "le")
        return v <= c.dimValue;
    if (c.dimIsBool)
        return (v > 0.5f) == c.dimBoolValue;
    return std::abs(v - c.dimValue) < 1.0e-4f;
}

int AdvancedDrawer::currentFuzzMode() const
{
    return juce::jlimit(0, 2, juce::roundToInt(
        rawParam(processor.parameters(), "CORE_FUZZ_MODE", 0.0f)));
}

juce::String AdvancedDrawer::currentFuzzName() const
{
    static const char* names[] = { "BOIL", "SUB", "FOLD" };
    return names[currentFuzzMode()];
}

void AdvancedDrawer::parameterChanged(const juce::String& parameterID, float)
{
    if (parameterID == "CORE_FUZZ_MODE" || parameterID == "CORE_REGISTER"
        || parameterID == "CORE_TIGHT" || parameterID == "ADV_TIGHT_FREQ_LINK"
        || parameterID == "ADV_HPF_MANUAL")
    {
        if (activeTab == 3)
            ensureBrainMonitor();
    }
    for (auto* c : controls)
        c->refresh();
    repaint();
}

void AdvancedDrawer::ensureBrainMonitor()
{
    if (! brainTimer)
        return;
    const bool needed = isFullyOpen() && activeTab == 3 && ! brainMock
                        && processor.getReactiveLevel() > 1.0e-4f;
    if (needed)
    {
        if (! brainTimer->isTimerRunning())
            brainTimer->startTimerHz(30);
    }
    else
    {
        brainTimer->stopTimer();
    }
}

bool AdvancedDrawer::isBrainMonitorActive() const noexcept
{
    return brainTimer != nullptr && brainTimer->isTimerRunning();
}

bool AdvancedDrawer::hoverReadoutActive() const
{
    for (auto* c : controls)
        if (c->readoutActive())
            return true;
    return false;
}

juce::String AdvancedDrawer::hoverReadoutText() const
{
    for (auto* c : controls)
        if (c->readoutActive())
            return c->readoutText();
    return {};
}

juce::Rectangle<float> AdvancedDrawer::hoverReadoutBoundsInEditor() const
{
    const float s = designScale;
    for (auto* c : controls)
        if (c->readoutActive())
        {
            const auto r = c->readoutBoundsInDesign();
            return { (float) getX() + r.getX() * s,
                     (float) getY() + (r.getY() - 304.0f) * s,
                     r.getWidth() * s, r.getHeight() * s };
        }
    return {};
}

void AdvancedDrawer::mouseDown(const juce::MouseEvent& e)
{
    const float s = juce::jmax(0.5f, designScale);
    const juce::Point<float> dp(e.position.x / s, e.position.y / s + 304.0f);
    if (layout.closeBounds.contains(dp))
    {
        close(true);
        return;
    }
    for (int i = 0; i < layout.getNumTabs(); ++i)
    {
        if (layout.getTab(i).tabRect.contains(dp))
        {
            setActiveTab(i);
            return;
        }
    }
    handleInfoClick(dp);
}

void AdvancedDrawer::mouseMove(const juce::MouseEvent& e)
{
    const float s = juce::jmax(0.5f, designScale);
    const juce::Point<float> dp(e.position.x / s, e.position.y / s + 304.0f);
    int newHover = -1;
    for (int i = 0; i < layout.getNumTabs(); ++i)
        if (layout.getTab(i).tabRect.contains(dp))
            newHover = i;
    const bool newClose = layout.closeBounds.contains(dp);
    if (newHover != hoveredTab || newClose != hoverClose)
    {
        hoveredTab = newHover;
        hoverClose = newClose;
        repaint();
    }
}

void AdvancedDrawer::mouseExit(const juce::MouseEvent&)
{
    if (hoveredTab != -1 || hoverClose)
    {
        hoveredTab = -1;
        hoverClose = false;
        repaint();
    }
}

//==============================================================================
void AdvancedDrawer::paint(juce::Graphics& g)
{
    const float s = designScale;
    juce::Graphics::ScopedSaveState state(g);
    g.addTransform(juce::AffineTransform(s, 0.0f, 0.0f, 0.0f, s, -304.0f * s));
    g.setColour(layout.drawerBg);
    g.fillRect(juce::Rectangle<float>(0.0f, 304.0f, 960.0f, 416.0f));
    g.setColour(layout.topLineColour);
    g.fillRect(layout.topLine);

    drawTabs(g);
    drawCodex(g);
    drawInfoCells(g);
}

void AdvancedDrawer::drawTabs(juce::Graphics& g)
{
    const auto& ts = layout.tabStyle;
    const float s = designScale;
    juce::ignoreUnused(s);

    for (int i = 0; i < layout.getNumTabs(); ++i)
    {
        const auto& tab = layout.getTab(i);
        const auto r = tab.tabRect;
        const bool active = i == activeTab;
        if (i > 0)
        {
            g.setColour(ts.divider.withAlpha(0.45f));
            g.fillRect(r.getX() - 1.0f, r.getY() + 9.0f, 1.0f, r.getHeight() - 18.0f);
        }
        if (active)
        {
            const float h = juce::jmin(ts.glowHeight, r.getHeight());
            const float bottom = r.getBottom();
            juce::ColourGradient glow(ts.glow.withAlpha(ts.glowAlpha), r.getX(), bottom,
                                       ts.glow.withAlpha(0.0f), r.getX(), bottom - h, false);
            g.setGradientFill(glow);
            g.fillRect(juce::Rectangle<float>(r.getX(), bottom - h, r.getWidth(), h));
            g.setColour(ts.underline);
            g.fillRect(juce::Rectangle<float>(r.getX(), r.getBottom() - ts.underlineH,
                                              r.getWidth(), ts.underlineH));
        }
        const auto colour = active ? ts.activeText
                            : (i == hoveredTab ? juce::Colour(0xFFE8DCC8) : ts.inactiveText);
        g.setColour(colour);
        g.setFont(Lnf::boldFont(layout.typo.tabLabel));
        g.drawText(tab.label, r.toNearestInt(), juce::Justification::centred, false);
    }

    // Minimal close cross (no heavy box).
    const auto c = layout.closeBounds;
    const auto cc = hoverClose ? juce::Colour(0xFFF0C76E) : juce::Colour(0xFFC4B498);
    g.setColour(cc);
    const float pad = 9.0f;
    g.drawLine(c.getX() + pad, c.getY() + pad, c.getRight() - pad, c.getBottom() - pad, 1.4f);
    g.drawLine(c.getRight() - pad, c.getY() + pad, c.getX() + pad, c.getBottom() - pad, 1.4f);
}

void AdvancedDrawer::drawCodex(juce::Graphics& g)
{
    const auto& tab = layout.getTab(activeTab);
    const auto card = layout.codexCard;
    g.setColour(layout.codexCardBg);
    g.fillRoundedRectangle(card, 6.0f);
    g.setColour(layout.codexCardBorder);
    g.drawRoundedRectangle(card.reduced(0.5f), 6.0f, 1.0f);

    juce::String asset = tab.codexAsset;
    juce::String title = tab.captionTitle;
    juce::StringArray lines = tab.captionLines;
    if (tab.hasCodexModes)
    {
        const auto it = tab.codexModes.find(currentFuzzName());
        if (it != tab.codexModes.end())
        {
            asset = it->second.asset;
            title = it->second.title;
            lines = it->second.lines;
        }
    }

    auto img = mips.getSource(asset);
    if (! img.isValid())
        img = mips.get(asset, layout.codexImage.getWidth() * designScale,
                       juce::jmax(1.0f, g.getInternalContext().getPhysicalPixelScaleFactor()),
                       2.0f);
    if (img.isValid())
    {
        juce::Graphics::ScopedSaveState imgState(g);
        g.setColour(juce::Colours::white);
        g.setOpacity(1.0f);
        g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);
        g.drawImage(img, layout.codexImage, juce::RectanglePlacement::stretchToFit, false);
    }
    g.setColour(layout.codexFrameColour);
    g.drawRect(layout.codexFrame, 1.0f);

    const auto cap = layout.codexCaption;
    const float titleH = layout.typo.captionTitle + 4.0f;
    const float lineH = layout.typo.captionLineHeight;
    const float total = titleH + 4.0f + (float) lines.size() * lineH;
    float y = cap.getY() + juce::jmax(0.0f, (cap.getHeight() - total) * 0.5f);
    g.setColour(juce::Colour(0xFFD8B878));
    g.setFont(Lnf::displayFont(layout.typo.captionTitle));
    g.drawText(title, juce::Rectangle<float>(cap.getX(), y, cap.getWidth(), titleH).toNearestInt(),
               juce::Justification::centred, false);
    y += titleH + 4.0f;
    g.setColour(juce::Colour(0xFFC8BCAA));
    g.setFont(Lnf::uiFont(layout.typo.captionBody));
    for (const auto& line : lines)
    {
        g.drawText(line, juce::Rectangle<float>(cap.getX(), y, cap.getWidth(), lineH).toNearestInt(),
                   juce::Justification::centred, false);
        y += lineH;
    }
}

void AdvancedDrawer::drawInfoCells(juce::Graphics& g)
{
    const auto& tab = layout.getTab(activeTab);
    for (const auto& c : tab.controls)
    {
        if (c.type == "info")
            drawClankReadout(g, c);
        else if (c.type == "brain_monitor")
            drawBrainMonitor(g, c);
        else if (c.type == "cc_map")
            drawCcMap(g, c);
    }
}

void AdvancedDrawer::drawClankReadout(juce::Graphics& g, const AdvControlSpec& c)
{
    const auto r = c.bounds;
    g.setColour(juce::Colour(0xFF16130F));
    g.fillRoundedRectangle(r, 6.0f);
    g.setColour(juce::Colour(0xFF4E4029));
    g.drawRoundedRectangle(r.reduced(0.5f), 6.0f, 1.0f);
    g.setColour(juce::Colour(0xFF8A6D3B));
    g.fillRect(r.getX() + 6.0f, r.getY() + 12.0f, 2.5f, 18.0f);
    g.setColour(juce::Colour(0xFFD8B878));
    g.setFont(Lnf::boldFont(layout.typo.infoTitle));
    g.drawText(c.title, juce::Rectangle<float>(r.getX() + 14.0f, r.getY() + 12.0f,
                                               r.getWidth() - 24.0f, 16.0f),
               juce::Justification::centredLeft, false);

    const float tight = rawParam(processor.parameters(), "CORE_TIGHT", 50.0f);
    const bool linked = rawParam(processor.parameters(), "ADV_TIGHT_FREQ_LINK", 1.0f) > 0.5f;
    const float manual = rawParam(processor.parameters(), "ADV_HPF_MANUAL", 180.0f);
    const float fc = linked ? 50.0f + 500.0f * std::pow(juce::jlimit(0.0f, 100.0f, tight) / 100.0f,
                                                         1.42f)
                            : manual;
    const auto l1 = "Pre-HPF: " + juce::String(juce::roundToInt(fc)) + " Hz";
    const auto l2 = linked ? "Mode: LINKED (TIGHT " + juce::String(juce::roundToInt(tight)) + "%)"
                           : "Mode: MANUAL (" + juce::String(juce::roundToInt(manual)) + " Hz)";
    const auto l3 = juce::String::fromUTF8("Slope: 6 dB/oct \xC2\xB7 TPT");
    const float x = r.getX() + 10.0f;
    const float w = r.getWidth() - 20.0f;
    g.setColour(juce::Colour(0xFFF0C76E));
    g.setFont(Lnf::boldFont(12.0f));
    g.drawText(l1, juce::Rectangle<float>(x, r.getY() + 48.0f, w, 17.0f),
               juce::Justification::centredLeft, false);
    g.setColour(juce::Colour(0xFFE8DCC8));
    g.setFont(Lnf::uiFont(10.5f));
    g.drawText(l2, juce::Rectangle<float>(x, r.getY() + 78.0f, w, 15.0f),
               juce::Justification::centredLeft, false);
    g.setColour(juce::Colour(0xFFC8BCAA));
    g.drawText(l3, juce::Rectangle<float>(x, r.getY() + 104.0f, w, 15.0f),
               juce::Justification::centredLeft, false);
}

void AdvancedDrawer::drawBrainMonitor(juce::Graphics& g, const AdvControlSpec& c)
{
    const auto r = c.bounds;
    const bool raw = rawParam(processor.parameters(), "CORE_REGISTER", 1.0f) < 0.5f;
    g.setColour(juce::Colour(0xFF16130F));
    g.fillRoundedRectangle(r, 6.0f);
    g.setColour(juce::Colour(0xFF4E4029));
    g.drawRoundedRectangle(r.reduced(0.5f), 6.0f, 1.0f);
    g.setColour(raw ? juce::Colour(0xFF6B6253) : juce::Colour(0xFF8A6D3B));
    g.fillRect(r.getX() + 6.0f, r.getY() + 12.0f, 2.5f, 18.0f);
    g.setColour(raw ? juce::Colour(0xFF9D8E75) : juce::Colour(0xFFD8B878));
    g.setFont(Lnf::boldFont(layout.typo.infoTitle));
    g.drawText(c.title, juce::Rectangle<float>(r.getX() + 14.0f, r.getY() + 12.0f,
                                               r.getWidth() - 24.0f, 16.0f),
               juce::Justification::centredLeft, false);
    if (raw)
    {
        g.setColour(juce::Colour(0xFF9D8E75));
        g.setFont(Lnf::boldFont(layout.typo.infoTitle));
        g.drawText(c.dimLabel.isEmpty() ? juce::String("BYPASSED (RAW)") : c.dimLabel,
                   r.toNearestInt(), juce::Justification::centred, false);
        return;
    }

    float weights[4] = { 0.0f, 0.0f, 0.0f, 0.0f };
    float f0 = 0.0f;
    if (brainMock)
    {
        for (int i = 0; i < 4 && i < (int) c.mockWeights.size(); ++i)
            weights[i] = c.mockWeights[(size_t) i];
        f0 = c.mockF0;
    }
    else
    {
        const auto& t = processor.registerTelemetry();
        weights[0] = t.wSub.load(std::memory_order_relaxed);
        weights[1] = t.wRiff.load(std::memory_order_relaxed);
        weights[2] = t.wChord.load(std::memory_order_relaxed);
        weights[3] = t.wLead.load(std::memory_order_relaxed);
        f0 = t.f0Hz.load(std::memory_order_relaxed);
    }

    g.setColour(juce::Colour(0xFFF0C76E));
    g.setFont(Lnf::boldFont(10.5f));
    const juce::String f0Text = "f0 " + juce::String(f0, 2) + " Hz";
    g.drawText(f0Text, juce::Rectangle<float>(r.getX() + 14.0f, r.getY() + 36.0f,
                                              r.getWidth() - 24.0f, 15.0f),
               juce::Justification::centredLeft, false);

    float maxW = 0.0f;
    for (float w : weights)
        maxW = juce::jmax(maxW, w);
    static const char* fallbackNames[] = { "SUB", "RIFF", "CHORD", "LEAD" };
    for (int i = 0; i < 4; ++i)
    {
        const float rowY = r.getY() + 58.0f + (float) i * 19.0f;
        const auto name = i < c.bars.size() ? c.bars[i] : juce::String(fallbackNames[i]);
        g.setColour(juce::Colour(0xFFC8BCAA));
        g.setFont(Lnf::boldFont(10.0f));
        g.drawText(name, juce::Rectangle<float>(r.getX() + 14.0f, rowY, 40.0f, 12.0f),
                   juce::Justification::centredLeft, false);
        const float bx = r.getX() + 56.0f;
        const float bw = r.getWidth() - 70.0f;
        g.setColour(juce::Colour(0xFF2E271C));
        g.fillRoundedRectangle({ bx, rowY + 2.0f, bw, 8.0f }, 2.0f);
        const float frac = juce::jlimit(0.0f, 1.0f, weights[i]);
        if (frac > 0.01f)
        {
            g.setColour(weights[i] >= maxW && maxW > 0.001f ? juce::Colour(0xFFF0C76E)
                                                            : juce::Colour(0xFFD8B878));
            g.fillRoundedRectangle({ bx, rowY + 2.0f, juce::jmax(4.0f, bw * frac), 8.0f }, 2.0f);
        }
    }
    g.setColour(juce::Colour(0xFF9D8E75));
    g.setFont(Lnf::uiFont(10.0f));
    g.drawText("lock-free atomic telemetry",
               juce::Rectangle<float>(r.getX() + 14.0f, r.getY() + r.getHeight() - 22.0f,
                                      r.getWidth() - 24.0f, 14.0f),
               juce::Justification::centredLeft, false);
}

void AdvancedDrawer::ccButtonRects(const AdvControlSpec& c, juce::Rectangle<float>& clearR,
                                   juce::Rectangle<float>& clearAllR) const
{
    const auto r = c.bounds;
    const float bw = 62.0f, bh = 20.0f, gap = 6.0f;
    clearAllR = { r.getRight() - 12.0f - bw, r.getY() + 9.0f, bw, bh };
    clearR = { clearAllR.getX() - gap - bw, clearAllR.getY(), bw, bh };
}

void AdvancedDrawer::drawCcMap(juce::Graphics& g, const AdvControlSpec& c)
{
    const auto r = c.bounds;
    g.setColour(juce::Colour(0xFF16130F));
    g.fillRoundedRectangle(r, 6.0f);
    g.setColour(juce::Colour(0xFF4E4029));
    g.drawRoundedRectangle(r.reduced(0.5f), 6.0f, 1.0f);
    g.setColour(juce::Colour(0xFFD8B878));
    g.setFont(Lnf::boldFont(layout.typo.infoTitle));
    g.drawText(c.title, juce::Rectangle<float>(r.getX() + 14.0f, r.getY() + 12.0f,
                                               r.getWidth() - 170.0f, 16.0f),
               juce::Justification::centredLeft, false);

    juce::Rectangle<float> clearR, clearAllR;
    ccButtonRects(c, clearR, clearAllR);
    const bool hasAny = router.getMappedCount() > 0;
    auto drawBtn = [&](juce::Rectangle<float> br, const juce::String& text, bool enabled)
    {
        g.setColour(juce::Colour(0xFF1E1B17));
        g.fillRoundedRectangle(br, 3.0f);
        g.setColour(enabled ? juce::Colour(0xFF4E4029) : juce::Colour(0xFF2A241C));
        g.drawRoundedRectangle(br.reduced(0.5f), 3.0f, 1.0f);
        g.setColour(enabled ? juce::Colour(0xFFE8DCC8) : juce::Colour(0xFF9D8E75));
        g.setFont(Lnf::boldFont(10.5f));
        g.drawText(text, br.toNearestInt(), juce::Justification::centred, false);
    };
    drawBtn(clearR, c.buttons.size() > 0 ? c.buttons[0] : juce::String("Clear"),
            selectedCcParam >= 0);
    drawBtn(clearAllR, c.buttons.size() > 1 ? c.buttons[1] : juce::String("Clear All"), hasAny);

    struct Mapping { int index; juce::String name; int cc; };
    juce::Array<Mapping> mappings;
    for (int i = 0; i < (int) kParamCount; ++i)
    {
        const int cc = router.getCcForParam(i);
        if (cc >= 0)
        {
            const auto id = juce::String(kParamSpecs[(size_t) i].id);
            mappings.add({ i, layout.displayNameForParameter(id), cc });
        }
    }
    if (selectedCcParam < 0 || router.getCcForParam(selectedCcParam) < 0)
        selectedCcParam = mappings.isEmpty() ? -1 : mappings[0].index;

    const float colW = (r.getWidth() - 28.0f - 10.0f) * 0.5f;
    const float startY = r.getY() + 44.0f;
    const float rowH = 26.0f;
    if (mappings.isEmpty())
    {
        g.setColour(juce::Colour(0xFF9D8E75));
        g.setFont(Lnf::uiFont(10.5f));
        g.drawText("No CC bindings",
                   juce::Rectangle<float>(r.getX() + 14.0f, startY, r.getWidth() - 28.0f, 40.0f),
                   juce::Justification::centred, false);
    }
    for (int i = 0; i < mappings.size() && i < 6; ++i)
    {
        const int col = i / 3;
        const int row = i % 3;
        const auto rowRect = juce::Rectangle<float>(r.getX() + 14.0f + (float) col * (colW + 10.0f),
                                                    startY + (float) row * rowH, colW, 20.0f);
        const bool selected = mappings[i].index == selectedCcParam;
        g.setColour(juce::Colour(0xFF14110D));
        g.fillRoundedRectangle(rowRect, 3.0f);
        g.setColour(selected ? juce::Colour(0xFF8A6D3B) : juce::Colour(0xFF2E271C));
        g.drawRoundedRectangle(rowRect.reduced(0.5f), 3.0f, selected ? 1.3f : 1.0f);
        g.setColour(juce::Colour(0xFFC8BCAA));
        g.setFont(Lnf::uiFont(10.0f));
        g.drawText(mappings[i].name,
                   juce::Rectangle<float>(rowRect.getX() + 5.0f, rowRect.getY(),
                                          rowRect.getWidth() - 46.0f, rowRect.getHeight()),
                   juce::Justification::centredLeft, false);
        g.setColour(juce::Colour(0xFFF0C76E));
        g.setFont(Lnf::boldFont(10.0f));
        g.drawText("CC " + juce::String(mappings[i].cc),
                   juce::Rectangle<float>(rowRect.getRight() - 44.0f, rowRect.getY(),
                                          39.0f, rowRect.getHeight()),
                   juce::Justification::centredRight, false);
    }
    if (mappings.size() > 6)
    {
        g.setColour(juce::Colour(0xFF9D8E75));
        g.setFont(Lnf::uiFont(10.0f));
        g.drawText("+" + juce::String(mappings.size() - 6) + " more",
                   juce::Rectangle<float>(r.getX() + 14.0f, r.getY() + 124.0f,
                                          r.getWidth() - 28.0f, 12.0f),
                   juce::Justification::centredRight, false);
    }
    g.setColour(juce::Colour(0xFF9D8E75));
    g.setFont(Lnf::uiFont(10.0f));
    g.drawText(c.hint, juce::Rectangle<float>(r.getX() + 14.0f, r.getY() + r.getHeight() - 22.0f,
                                              r.getWidth() - 28.0f, 14.0f),
               juce::Justification::centredLeft, false);
}

void AdvancedDrawer::handleInfoClick(juce::Point<float> designPoint)
{
    if (activeTab != 4)
        return;
    const auto& tab = layout.getTab(activeTab);
    for (const auto& c : tab.controls)
    {
        if (c.type != "cc_map" || ! c.bounds.contains(designPoint))
            continue;
        juce::Rectangle<float> clearR, clearAllR;
        ccButtonRects(c, clearR, clearAllR);
        if (clearAllR.contains(designPoint))
        {
            router.clearAll();
            selectedCcParam = -1;
            repaint();
            return;
        }
        if (clearR.contains(designPoint))
        {
            if (selectedCcParam >= 0)
                router.clearParam(selectedCcParam);
            repaint();
            return;
        }
        const float colW = (c.bounds.getWidth() - 28.0f - 10.0f) * 0.5f;
        const float startY = c.bounds.getY() + 44.0f;
        for (int i = 0; i < 6; ++i)
        {
            const int col = i / 3;
            const int row = i % 3;
            const auto rowRect = juce::Rectangle<float>(
                c.bounds.getX() + 14.0f + (float) col * (colW + 10.0f),
                startY + (float) row * 26.0f, colW, 20.0f);
            if (! rowRect.contains(designPoint))
                continue;
            int n = 0;
            for (int p = 0; p < (int) kParamCount; ++p)
            {
                if (router.getCcForParam(p) >= 0)
                {
                    if (n == i)
                    {
                        selectedCcParam = p;
                        repaint();
                        return;
                    }
                    ++n;
                }
            }
        }
    }
}

bool AdvancedDrawer::runControlSelfTest(int& passed, int& total, juce::String& failure)
{
    const int originalTab = activeTab;
    passed = 0;
    total = 0;
    failure.clear();
    for (int t = 0; t < layout.getNumTabs(); ++t)
    {
        setActiveTab(t);
        for (auto* comp : controls)
        {
            ++total;
            juce::String localFailure;
            if (comp->runSelfTest(localFailure))
                ++passed;
            else if (failure.isEmpty())
                failure = localFailure;
        }
    }
    setActiveTab(originalTab);
    return failure.isEmpty() && total == 36 && passed == total;
}
} // namespace tenebrae
