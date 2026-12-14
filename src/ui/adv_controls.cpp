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

juce::String formatFloatValue(const AdvControlSpec& spec, float v)
{
    const auto unit = spec.unit;
    if (unit == "dB")
        return (v > 0.0f ? "+" : "") + juce::String(v, 1) + " dB";
    if (unit == "dBFS")
        return juce::String(juce::roundToInt(v)) + " dBFS";
    if (unit == "%")
        return juce::String(juce::roundToInt(v)) + " %";
    if (unit == "ms")
        return (v < 10.0f ? juce::String(v, 1) : juce::String(juce::roundToInt(v))) + " ms";
    if (unit == "Hz")
        return v >= 1000.0f ? juce::String(v / 1000.0f, 2) + " kHz"
                            : juce::String(juce::roundToInt(v)) + " Hz";
    return juce::String(v, 1);
}

juce::String selectorLabel(const AdvControlSpec& spec, int index)
{
    if (! spec.segLabels.isEmpty())
        return spec.segLabels[juce::jlimit(0, spec.segLabels.size() - 1, index)];
    if (! spec.choices.isEmpty())
        return spec.choices[juce::jlimit(0, spec.choices.size() - 1, index)];
    return {};
}

void fillButton(juce::Graphics& g, juce::Rectangle<float> r, const juce::String& text,
                bool active, bool dim, float fontPx)
{
    const auto bg = active && ! dim ? juce::Colour(0xFF2B1F13)
                   : dim ? juce::Colour(0xFF151311) : juce::Colour(0xFF120F0B);
    const auto border = active && ! dim ? juce::Colour(0xFFD8B878)
                      : dim ? juce::Colour(0xFF2E271C) : juce::Colour(0xFF2E271C);
    const auto fg = active && ! dim ? juce::Colour(0xFFF0C76E)
                  : dim ? juce::Colour(0xFF9D8E75) : juce::Colour(0xFFC4B498);
    g.setColour(bg);
    g.fillRoundedRectangle(r, 4.0f);
    g.setColour(border);
    g.drawRoundedRectangle(r.reduced(0.5f), 4.0f, 1.0f);
    g.setColour(fg);
    g.setFont(Lnf::boldFont(fontPx));
    g.drawFittedText(text, r.toNearestInt(), juce::Justification::centred, 1, 1.0f);
}
std::function<void(int)> gSelfTestWaitHook;

} // namespace

void setAdvSelfTestWaitHook(std::function<void(int)> hook)
{
    gSelfTestWaitHook = std::move(hook);
}

AdvControlComponent::AdvControlComponent(TenebraeAudioProcessor& p, MidiCcRouter& r,
                                         const AdvControlSpec& s, SpriteMipCache& cache)
    : processor(p), router(r), spec(s), mips(cache), apvts(p.parameters()),
      attachment(*p.parameters().getParameter(s.id),
                 [this](float v)
                 {
                     value = v;
                     norm = param != nullptr ? param->convertTo0to1(v)
                                             : juce::jlimit(0.0f, 1.0f, v);
                     repaint();
                 },
                 p.parameters().undoManager)
{
    param = apvts.getParameter(spec.id);
    paramIndex = router.getParamIndexForId(spec.id);
    setMouseCursor(juce::MouseCursor::PointingHandCursor);
    attachment.sendInitialUpdate();
}

AdvControlComponent::~AdvControlComponent() = default;

bool AdvControlComponent::isDimmed() const
{
    if (dimProvider)
        return dimProvider();
    if (! spec.hasDim || param == nullptr)
        return false;
    if (auto* raw = apvts.getRawParameterValue(spec.dimParam))
    {
        const float v = raw->load(std::memory_order_relaxed);
        if (spec.dimOp == "le")
            return v <= spec.dimValue;
        if (spec.dimIsBool)
            return (v > 0.5f) == spec.dimBoolValue;
        return std::abs(v - spec.dimValue) < 1.0e-4f;
    }
    return false;
}

int AdvControlComponent::currentChoiceIndex() const
{
    if (spec.type == "Bool")
        return value > 0.5f ? 1 : 0;
    return juce::jlimit(0, juce::jmax(0, spec.choices.size() - 1), juce::roundToInt(value));
}

float AdvControlComponent::normalisedForBar() const
{
    if (spec.type == "Float")
        return juce::jlimit(0.0f, 1.0f, norm);
    if (spec.type == "Bool")
        return value > 0.5f ? 1.0f : 0.0f;
    const int n = juce::jmax(1, spec.choices.size() - 1);
    return juce::jlimit(0.0f, 1.0f, (float) currentChoiceIndex() / (float) n);
}

juce::String AdvControlComponent::readoutText() const
{
    if (spec.type == "Float")
        return spec.label + ": " + formatFloatValue(spec, value);
    if (spec.type == "Bool")
    {
        if (spec.segLabels.size() >= 2)
            return spec.label + ": " + spec.segLabels[value > 0.5f ? 1 : 0];
        return spec.label + ": " + (value > 0.5f ? "ON" : "OFF");
    }
    const int idx = currentChoiceIndex();
    const auto& list = spec.choices.isEmpty() ? spec.segLabels : spec.choices;
    if (idx >= 0 && idx < list.size())
        return spec.label + ": " + list[idx];
    return spec.label;
}

juce::Rectangle<float> AdvControlComponent::readoutBoundsInDesign() const
{
    const auto& cr = spec.controlRect;
    const float d = 56.0f;
    return { cr.getCentreX() - d * 0.5f, cr.getCentreY() - d * 0.5f, d, d };
}

void AdvControlComponent::setFromNorm(float newNorm, bool partOfGesture)
{
    if (param == nullptr)
        return;
    norm = juce::jlimit(0.0f, 1.0f, newNorm);
    const float denorm = param->convertFrom0to1(norm);
    if (partOfGesture)
        attachment.setValueAsPartOfGesture(denorm);
    else
        attachment.setValueAsCompleteGesture(denorm);
    repaint();
}

void AdvControlComponent::setValueComplete(float denormalised)
{
    if (param == nullptr)
        return;
    attachment.setValueAsCompleteGesture(denormalised);
    apvts.copyState();
    repaint();
}

void AdvControlComponent::resetToPresetValue()
{
    if (param == nullptr)
        return;
    float presetValue = 0.0f;
    if (processor.presets().valueForParameter(spec.id, presetValue))
        attachment.setValueAsCompleteGesture(presetValue);
    else
        attachment.setValueAsCompleteGesture(param->convertFrom0to1(param->getDefaultValue()));
    apvts.copyState();
    repaint();
}

void AdvControlComponent::showContextMenu()
{
    if (paramIndex < 0)
        return;
    const int cc = router.getCcForParam(paramIndex);
    juce::PopupMenu menu;
    menu.addItem(1, "Learn MIDI CC...");
    if (cc >= 0)
        menu.addItem(2, "Clear CC#" + juce::String(cc));
    else
        menu.addItem(2, "Clear CC#--", false, false);
    menu.addSeparator();
    menu.addItem(3, "Reset to Preset Value");
    const int index = paramIndex;
    juce::Component::SafePointer<AdvControlComponent> safe(this);
    menu.showMenuAsync(juce::PopupMenu::Options().withTargetComponent(this),
        [safe, index](int result)
        {
            if (safe == nullptr)
                return;
            if (result == 1)
                safe->router.armLearnForId(safe->spec.id);
            else if (result == 2)
                safe->router.clearParam(index);
            else if (result == 3)
                safe->resetToPresetValue();
            safe->repaint();
        });
}

void AdvControlComponent::paint(juce::Graphics& g)
{
    const auto& specRef = spec;
    const float s = designScale;
    juce::Graphics::ScopedSaveState state(g);
    g.addTransform(juce::AffineTransform(s, 0.0f, -specRef.bounds.getX() * s,
                                         0.0f, s, -specRef.bounds.getY() * s));

    const bool dim = isDimmed();
    const bool learning = paramIndex >= 0 && router.isLearning(paramIndex);
    const bool mapped = paramIndex >= 0 && router.getCcForParam(paramIndex) >= 0;
    const auto& ty = AdvancedLayoutData::instance().typo;

    const auto card = specRef.bounds;
    g.setColour(dim ? juce::Colour(0xFF171512) : juce::Colour(0xFF191613));
    g.fillRoundedRectangle(card, 6.0f);
    g.setColour(dim ? juce::Colour(0xFF2E271C)
                    : (hover ? juce::Colour(0xFF6E5834) : juce::Colour(0xFF3A3020)));
    g.drawRoundedRectangle(card.reduced(0.5f), 6.0f, 1.0f);

    // Label.
    g.setColour(dim ? juce::Colour(0xFF9D8E75) : juce::Colour(0xFFE8DCC8));
    g.setFont(Lnf::boldFont(ty.cardLabel));
    g.drawText(specRef.label, specRef.labelRect.toNearestInt(),
               juce::Justification::centred, false);

    if (specRef.type == "Float")
    {
        const auto cr = specRef.controlRect;
        const auto centre = cr.getCentre();
        const float diameter = 56.0f;
        const float radius = diameter * 0.5f;
        // Soft shadow.
        g.setColour(juce::Colours::black.withAlpha(0.30f));
        g.fillEllipse(juce::Rectangle<float>(radius * 2.05f, radius * 2.05f)
                          .withCentre({ centre.x + 1.2f, centre.y + 2.2f }));

        const float psf = juce::jmax(1.0f, g.getInternalContext().getPhysicalPixelScaleFactor());
        auto sprite = mips.get("knob_tenebrae.png", diameter * s, psf, 2.0f);
        if (! sprite.isValid())
            sprite = mips.getSource("knob_tenebrae.png");
        if (sprite.isValid())
        {
            juce::Graphics::ScopedSaveState layer(g);
            g.setColour(juce::Colours::white);
            g.setOpacity(1.0f);
            g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);
            const float w = (float) sprite.getWidth();
            const float k = diameter / w;
            const float angle = juce::degreesToRadians(-135.0f + norm * 270.0f);
            const auto transform = juce::AffineTransform::translation(-w * 0.5f, -w * 0.5f)
                                       .scaled(k, k)
                                       .translated(centre.x, centre.y)
                                       .rotated(angle, centre.x, centre.y);
            g.drawImageTransformed(sprite, transform, false);
        }
        if (dim)
        {
            g.setColour(juce::Colour(0x80110F0D));
            g.fillEllipse(juce::Rectangle<float>(diameter, diameter).withCentre(centre));
        }
        g.setColour(dim ? juce::Colour(0xFF2E271C) : juce::Colour(0xFF6E5834));
        g.drawEllipse(juce::Rectangle<float>(diameter + 2.0f, diameter + 2.0f).withCentre(centre),
                      1.0f);

        // Value.
        g.setColour(dim ? juce::Colour(0xFF9D8E75) : juce::Colour(0xFFF4D58D));
        g.setFont(Lnf::uiFont(ty.cardValue));
        g.drawText(formatFloatValue(specRef, value), specRef.valueRect.toNearestInt(),
                   juce::Justification::centred, false);

        // Mini fill bar.
        const auto br = specRef.barRect;
        g.setColour(juce::Colour(0xFF2E271C));
        g.fillRoundedRectangle(br, 2.0f);
        const float frac = normalisedForBar();
        if (frac > 0.01f)
        {
            g.setColour(dim ? juce::Colour(0xFF6B6253) : juce::Colour(0xFFD8B878));
            g.fillRoundedRectangle({ br.getX(), br.getY(), juce::jmax(3.0f, br.getWidth() * frac),
                                     br.getHeight() }, 2.0f);
        }
    }
    else
    {
        drawSelector(g, dim);
        if (specRef.hasHintRect && specRef.hint.isNotEmpty())
        {
            g.setColour(juce::Colour(0xFF9D8E75));
            g.setFont(Lnf::uiFont(ty.cardHint));
            g.drawText(specRef.hint, specRef.hintRect.toNearestInt(),
                       juce::Justification::centred, false);
        }
    }

    if (mapped)
    {
        g.setColour(juce::Colour(0xFFE54640));
        g.fillEllipse(juce::Rectangle<float>(4.0f, 4.0f).withCentre(
            { card.getRight() - 8.0f, card.getY() + 8.0f }));
    }
    if (learning)
    {
        g.setColour(Lnf::amber.withAlpha(0.95f));
        g.drawRoundedRectangle(card.reduced(1.0f), 6.0f, 1.6f);
        g.setFont(Lnf::boldFont(10.0f));
        g.drawText("LEARN", juce::Rectangle<float>(card.getX() + 6.0f, card.getY() + 4.0f,
                                                   card.getWidth() - 12.0f, 12.0f),
                   juce::Justification::centredRight, false);
    }
    if (ccSelected)
    {
        g.setColour(Lnf::gold.withAlpha(0.45f));
        g.drawRoundedRectangle(card.reduced(1.0f), 6.0f, 1.0f);
    }
}

void AdvControlComponent::drawSelector(juce::Graphics& g, bool dim)
{
    const auto& ty = AdvancedLayoutData::instance().typo;
    const auto cr = spec.controlRect;
    const auto widget = spec.widget;
    const int active = currentChoiceIndex();
    const float fontPx = ty.controlButton;

    if (widget == "toggle" || (widget == "segmented" && spec.layoutKind != "stack"))
    {
        const juce::StringArray labels = widget == "toggle"
            ? (spec.segLabels.isEmpty() ? juce::StringArray { "OFF", "ON" }
                                         : spec.segLabels)
            : (spec.segLabels.isEmpty() ? spec.choices : spec.segLabels);
        const int n = juce::jmax(1, labels.size());
        const float gap = 4.0f;
        const float w = (cr.getWidth() - gap * (float) (n - 1)) / (float) n;
        const float h = 30.0f;
        const float y = cr.getY() + (cr.getHeight() - h) * 0.5f;
        for (int i = 0; i < n; ++i)
        {
            const juce::Rectangle<float> r(cr.getX() + (float) i * (w + gap), y, w, h);
            fillButton(g, r, labels[i], i == active, dim, fontPx);
        }
        return;
    }

    if (widget == "segmented" && spec.layoutKind == "stack")
    {
        const auto labels = spec.segLabels.isEmpty() ? spec.choices : spec.segLabels;
        const int n = juce::jmax(1, labels.size());
        const float gap = 4.0f;
        const float h = (cr.getHeight() - gap * (float) (n - 1)) / (float) n;
        for (int i = 0; i < n; ++i)
        {
            const juce::Rectangle<float> r(cr.getX(), cr.getY() + (float) i * (h + gap),
                                           cr.getWidth(), h);
            fillButton(g, r, labels[i], i == active, dim, fontPx);
        }
        return;
    }

    if (widget == "grid")
    {
        const auto labels = spec.segLabels.isEmpty() ? spec.choices : spec.segLabels;
        const int n = labels.size();
        const float gap = 4.0f;
        const float cellW = (cr.getWidth() - gap) * 0.5f;
        const float cellH = 26.0f;
        for (int i = 0; i < n; ++i)
        {
            juce::Rectangle<float> r;
            if (n == 3 && i == 2)
                r = { cr.getX(), cr.getY() + cellH + gap, cr.getWidth(), cellH };
            else
            {
                const int col = i % 2;
                const int row = i / 2;
                r = { cr.getX() + (float) col * (cellW + gap),
                      cr.getY() + (float) row * (cellH + gap), cellW, cellH };
            }
            fillButton(g, r, labels[i], i == active, dim, fontPx);
        }
        return;
    }

    // Dropdown (SYS_MIDI_CHANNEL).
    const float boxH = 34.0f;
    const juce::Rectangle<float> box(cr.getX(), cr.getY() + (cr.getHeight() - boxH) * 0.5f,
                                     cr.getWidth(), boxH);
    g.setColour(juce::Colour(0xFF120F0B));
    g.fillRoundedRectangle(box, 4.0f);
    g.setColour(juce::Colour(0xFF4E4029));
    g.drawRoundedRectangle(box.reduced(0.5f), 4.0f, 1.0f);
    const auto text = spec.choices.isEmpty()
        ? selectorLabel(spec, active)
        : spec.choices[juce::jlimit(0, spec.choices.size() - 1, active)];
    g.setColour(dim ? juce::Colour(0xFF9D8E75) : juce::Colour(0xFFF0C76E));
    g.setFont(Lnf::uiFont(ty.cardValue));
    g.drawText(text, box.withTrimmedLeft(10.0f).withTrimmedRight(24.0f).toNearestInt(),
               juce::Justification::centredLeft, true);
    const float cx = box.getRight() - 13.0f, cy = box.getCentreY();
    juce::Path chevron;
    chevron.startNewSubPath(cx - 3.5f, cy - 1.8f);
    chevron.lineTo(cx, cy + 2.0f);
    chevron.lineTo(cx + 3.5f, cy - 1.8f);
    g.setColour(juce::Colour(0xFFC4B498));
    g.strokePath(chevron, juce::PathStrokeType(1.5f, juce::PathStrokeType::curved,
                                               juce::PathStrokeType::rounded));
}

void AdvControlComponent::mouseDown(const juce::MouseEvent& e)
{
    if (e.mods.isPopupMenu())
    {
        showContextMenu();
        return;
    }
    if (spec.type == "Float")
    {
        dragging = true;
        dragStartNorm = norm;
        attachment.beginGesture();
        repaint();
        return;
    }
    const juce::Point<float> designPoint(e.position.x / designScale + spec.bounds.getX(),
                                         e.position.y / designScale + spec.bounds.getY());
    handleSelectorClick(designPoint);
}

void AdvControlComponent::mouseDrag(const juce::MouseEvent& e)
{
    if (! dragging || spec.type != "Float")
        return;
    const float dy = (float) (e.getMouseDownY() - e.y);
    const float range = 170.0f * juce::jmax(0.5f, designScale);
    setFromNorm(dragStartNorm + dy / range, true);
}

void AdvControlComponent::mouseUp(const juce::MouseEvent&)
{
    if (! dragging)
        return;
    dragging = false;
    attachment.endGesture();
    apvts.copyState();
    repaint();
}

void AdvControlComponent::mouseDoubleClick(const juce::MouseEvent& e)
{
    if (e.mods.isPopupMenu())
        return;
    resetToPresetValue();
}

void AdvControlComponent::mouseEnter(const juce::MouseEvent&) { hover = true; repaint(); }
void AdvControlComponent::mouseExit(const juce::MouseEvent&) { hover = false; repaint(); }

void AdvControlComponent::handleSelectorClick(juce::Point<float> p)
{
    const auto cr = spec.controlRect;
    const auto widget = spec.widget;
    if (! cr.contains(p))
        return;

    if (widget == "dropdown")
    {
        juce::PopupMenu menu;
        for (int i = 0; i < spec.choices.size(); ++i)
            menu.addItem(i + 1, spec.choices[i], true, i == currentChoiceIndex());
        juce::Component::SafePointer<AdvControlComponent> safe(this);
        menu.showMenuAsync(juce::PopupMenu::Options().withTargetComponent(this),
            [safe](int result)
            {
                if (safe != nullptr && result > 0)
                    safe->setValueComplete((float) (result - 1));
            });
        return;
    }

    int newIndex = currentChoiceIndex();
    if (widget == "toggle")
    {
        newIndex = (p.x >= cr.getCentreX()) ? 1 : 0;
        if (spec.type == "Bool")
        {
            if (newIndex != currentChoiceIndex())
                setValueComplete(newIndex == 1 ? 1.0f : 0.0f);
            return;
        }
    }
    else if (widget == "segmented" && spec.layoutKind == "stack")
    {
        const int n = juce::jmax(1, spec.segLabels.isEmpty() ? spec.choices.size()
                                                             : spec.segLabels.size());
        const float gap = 4.0f;
        const float h = (cr.getHeight() - gap * (float) (n - 1)) / (float) n;
        newIndex = juce::jlimit(0, n - 1,
            (int) ((p.y - cr.getY()) / juce::jmax(1.0f, h + gap)));
    }
    else if (widget == "segmented")
    {
        const int n = juce::jmax(1, spec.segLabels.isEmpty() ? spec.choices.size()
                                                             : spec.segLabels.size());
        const float gap = 4.0f;
        const float w = (cr.getWidth() - gap * (float) (n - 1)) / (float) n;
        newIndex = juce::jlimit(0, n - 1,
            (int) ((p.x - cr.getX()) / juce::jmax(1.0f, w + gap)));
    }
    else if (widget == "grid")
    {
        const int n = spec.segLabels.isEmpty() ? spec.choices.size() : spec.segLabels.size();
        const float cellH = 26.0f;
        const float gap = 4.0f;
        if (n == 3 && p.y >= cr.getY() + cellH + gap)
            newIndex = 2;
        else
        {
            const int col = p.x >= cr.getCentreX() ? 1 : 0;
            const int row = p.y >= cr.getY() + cellH + gap ? 1 : 0;
            newIndex = juce::jlimit(0, n - 1, row * 2 + col);
        }
    }
    if (newIndex != currentChoiceIndex())
        setValueComplete((float) newIndex);
}

bool AdvControlComponent::runSelfTest(juce::String& failure)
{
    if (param == nullptr)
    {
        failure = "missing param " + spec.id;
        return false;
    }
    auto wait = [](int ms)
    {
        if (gSelfTestWaitHook)
            gSelfTestWaitHook(ms);
        else
            juce::Thread::sleep(ms);
    };
    const float originalNorm = param->getValue();
    const float originalValue = param->convertFrom0to1(originalNorm);

    // Target value guaranteed different from the current one.
    float targetDenorm = originalValue;
    if (spec.type == "Float")
    {
        const float lo = spec.minValue, hi = spec.maxValue;
        const float alt = originalValue > (lo + hi) * 0.5f ? lo + (hi - lo) * 0.2f
                                                           : lo + (hi - lo) * 0.8f;
        targetDenorm = alt;
    }
    else if (spec.type == "Bool")
    {
        targetDenorm = originalValue > 0.5f ? 0.0f : 1.0f;
    }
    else
    {
        const int n = juce::jmax(1, spec.choices.size());
        const int cur = juce::jlimit(0, n - 1, juce::roundToInt(originalValue));
        targetDenorm = (float) ((cur + 1) % n);
    }

    attachment.beginGesture();
    attachment.setValueAsPartOfGesture(targetDenorm);
    attachment.endGesture();
    apvts.copyState();
    wait(150);
    const float afterSet = param->convertFrom0to1(param->getValue());
    if (std::abs(afterSet - targetDenorm) > 0.05f)
    {
        failure = spec.id + " set failed (" + juce::String(afterSet) + " vs "
                  + juce::String(targetDenorm) + ")";
        return false;
    }

    processor.undoManager().undo();
    wait(50);
    const float afterUndo = param->convertFrom0to1(param->getValue());
    if (std::abs(afterUndo - originalValue) > 0.05f)
    {
        failure = spec.id + " undo failed (" + juce::String(afterUndo) + " vs "
                  + juce::String(originalValue) + ")";
        return false;
    }
    processor.undoManager().redo();
    wait(50);
    const float afterRedo = param->convertFrom0to1(param->getValue());
    if (std::abs(afterRedo - targetDenorm) > 0.05f)
    {
        failure = spec.id + " redo failed";
        return false;
    }

    // Double-click path: reset to the current preset value (fallback default).
    float expected = 0.0f;
    if (! processor.presets().valueForParameter(spec.id, expected))
        expected = param->convertFrom0to1(param->getDefaultValue());
    resetToPresetValue();
    wait(50);
    const float afterReset = param->convertFrom0to1(param->getValue());
    if (std::abs(afterReset - expected) > 0.05f)
    {
        failure = spec.id + " preset reset failed (" + juce::String(afterReset) + " vs "
                  + juce::String(expected) + ")";
        return false;
    }
    return true;
}
} // namespace tenebrae
