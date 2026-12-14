#include "top_system_bar.h"

#include "midi_cc_router.h"
#include "plugin_processor.h"
#include "tenebrae_look_and_feel.h"

#include <cmath>

namespace tenebrae
{
namespace
{
using Lnf = TenebraeLookAndFeel;

float dbToNorm(float db)
{
    const float t = juce::jlimit(0.0f, 1.0f, (db + 48.0f) / 48.0f);
    return std::pow(t, 1.45f);
}

void drawChevron(juce::Graphics& g, juce::Rectangle<float> r, bool left, juce::Colour colour)
{
    const float cx = r.getCentreX(), cy = r.getCentreY(), w = r.getHeight() * 0.22f;
    juce::Path p;
    if (left)
    {
        p.startNewSubPath(cx + w * 0.55f, cy - w);
        p.lineTo(cx - w * 0.55f, cy);
        p.lineTo(cx + w * 0.55f, cy + w);
    }
    else
    {
        p.startNewSubPath(cx - w * 0.55f, cy - w);
        p.lineTo(cx + w * 0.55f, cy);
        p.lineTo(cx - w * 0.55f, cy + w);
    }
    g.setColour(colour);
    g.strokePath(p, juce::PathStrokeType(1.5f, juce::PathStrokeType::curved,
                                         juce::PathStrokeType::rounded));
}

void drawFloppy(juce::Graphics& g, juce::Rectangle<float> r, juce::Colour colour)
{
    const float side = juce::jmin(r.getWidth(), r.getHeight()) * 0.62f;
    juce::Rectangle<float> body(side, side);
    body.setCentre(r.getCentre());
    g.setColour(colour);
    g.drawRoundedRectangle(body, 1.0f, 1.5f);
    juce::Rectangle<float> shutter(body.getWidth() * 0.52f, body.getHeight() * 0.30f);
    shutter.setCentre({ body.getCentreX(), body.getY() + body.getHeight() * 0.22f });
    g.fillRect(shutter);
    juce::Rectangle<float> label(body.getWidth() * 0.62f, body.getHeight() * 0.34f);
    label.setCentre({ body.getCentreX(), body.getBottom() - body.getHeight() * 0.20f });
    g.drawRect(label, 0.9f);
}
} // namespace

//==============================================================================
MiniKnob::MiniKnob(juce::AudioProcessorValueTreeState& state, const juce::String& paramId,
                   const juce::String& labelText, int decimalsToShow,
                   const juce::String& suffixText, bool sign)
    : apvts(state), id(paramId), label(labelText), suffix(suffixText),
      decimals(decimalsToShow), showSign(sign),
      attachment(*state.getParameter(paramId),
                 [this](float v)
                 {
                     value = v;
                     norm = param != nullptr ? param->convertTo0to1(v) : v;
                     repaint();
                 },
                 state.undoManager)
{
    param = state.getParameter(paramId);
    setMouseCursor(juce::MouseCursor::PointingHandCursor);
    attachment.sendInitialUpdate();
}

juce::String MiniKnob::displayText() const
{
    float v = value;
    if (decimals == 0)
        v = std::round(v);
    juce::String num(v, decimals);
    if (showSign && v > 0.0f)
        num = "+" + num;
    return label + ": " + num + suffix;
}

void MiniKnob::paint(juce::Graphics& g)
{
    const float side = (float) juce::jmin(getWidth(), getHeight());
    const float radius = side * 0.42f;
    const auto centre = getLocalBounds().toFloat().getCentre();
    const float start = juce::degreesToRadians(-135.0f);
    const float end = juce::degreesToRadians(135.0f);
    const float angle = start + norm * (end - start);

    juce::Path track;
    track.addCentredArc(centre.x, centre.y, radius, radius, 0.0f, start, end, true);
    g.setColour(juce::Colour(0xFF3A3020));
    g.strokePath(track, juce::PathStrokeType(1.2f, juce::PathStrokeType::curved,
                                             juce::PathStrokeType::rounded));

    juce::Path val;
    val.addCentredArc(centre.x, centre.y, radius, radius, 0.0f, start, angle, true);
    g.setColour(Lnf::gold);
    g.strokePath(val, juce::PathStrokeType(1.6f, juce::PathStrokeType::curved,
                                           juce::PathStrokeType::rounded));

    const float capR = radius * 0.52f;
    g.setColour(juce::Colour(0xFF14110D));
    g.fillEllipse(juce::Rectangle<float>(capR * 2.0f, capR * 2.0f).withCentre(centre));
    g.setColour(Lnf::gold.withAlpha(0.65f));
    g.drawEllipse(juce::Rectangle<float>(capR * 2.0f, capR * 2.0f).withCentre(centre), 0.8f);

    const auto tip = centre.getPointOnCircumference(capR * 0.86f, angle);
    g.setColour(Lnf::cream);
    g.drawLine({ centre, tip }, 1.3f);

    if (midiLearning)
    {
        g.setColour(Lnf::amber.withAlpha(0.95f));
        g.drawEllipse(getLocalBounds().toFloat().reduced(1.0f), 1.5f);
    }
    if (midiMapped)
    {
        g.setColour(juce::Colour(0xFFE54640));
        g.fillEllipse(juce::Rectangle<float>(4.0f, 4.0f)
                          .withCentre({ (float) getWidth() - 4.0f, 4.0f }));
    }
}

void MiniKnob::setNorm(float newNorm, bool partOfGesture)
{
    if (param == nullptr)
        return;
    const float denorm = param->convertFrom0to1(juce::jlimit(0.0f, 1.0f, newNorm));
    if (partOfGesture)
        attachment.setValueAsPartOfGesture(denorm);
    else
        attachment.setValueAsCompleteGesture(denorm);
}

void MiniKnob::mouseDown(const juce::MouseEvent& e)
{
    if (e.mods.isPopupMenu())
    {
        if (onContextMenu)
            onContextMenu(id);
        return;
    }
    dragging = true;
    dragStart = norm;
    attachment.beginGesture();
    repaint();
}

void MiniKnob::mouseDrag(const juce::MouseEvent& e)
{
    const float dy = (float) (e.getMouseDownY() - e.y);
    const float range = 150.0f * juce::jmax(0.5f, designScale);
    setNorm(dragStart + dy / range, true);
    repaint();
}

void MiniKnob::mouseUp(const juce::MouseEvent&)
{
    if (dragging)
    {
        dragging = false;
        attachment.endGesture();
        apvts.copyState();
        repaint();
    }
}

void MiniKnob::mouseDoubleClick(const juce::MouseEvent&)
{
    if (param != nullptr)
    {
        float presetValue = 0.0f;
        if (presetValueProvider && presetValueProvider(id, presetValue))
            attachment.setValueAsCompleteGesture(presetValue);
        else
            attachment.setValueAsCompleteGesture(param->getDefaultValue());
        apvts.copyState();
    }
}

void MiniKnob::mouseEnter(const juce::MouseEvent&) { hover = true; repaint(); }
void MiniKnob::mouseExit(const juce::MouseEvent&) { hover = false; repaint(); }

//==============================================================================
class TopSystemBar::PresetBox : public juce::ComboBox
{
public:
    PresetBox(TenebraeAudioProcessor& p, TopSystemBar& owner)
        : processor(p), bar(owner)
    {
        setJustificationType(juce::Justification::centredLeft);
        setColour(juce::ComboBox::backgroundColourId, juce::Colours::transparentBlack);
        setColour(juce::ComboBox::outlineColourId, juce::Colours::transparentBlack);
        setColour(juce::ComboBox::textColourId, juce::Colours::transparentBlack);
        setColour(juce::ComboBox::arrowColourId, juce::Colours::transparentBlack);
        setColour(juce::PopupMenu::backgroundColourId, juce::Colour(0xFF151311));
        setColour(juce::PopupMenu::textColourId, Lnf::cream);
        setColour(juce::PopupMenu::highlightedBackgroundColourId, juce::Colour(0xFF3A3020));
        setTextWhenNothingSelected("Preset");
        onChange = [this]
        {
            const int index = getSelectedItemIndex();
            if (index >= 0)
            {
                processor.loadPreset(index);
                if (bar.onStateChanged)
                    bar.onStateChanged();
            }
        };
    }

    void refresh()
    {
        const auto names = processor.presets().names();
        if (getNumItems() != names.size())
        {
            clear(juce::dontSendNotification);
            addItemList(names, 1);
        }
        setSelectedItemIndex(processor.presets().currentIndex(), juce::dontSendNotification);
    }

    void activateIndex(int index)
    {
        auto& pm = processor.presets();
        if (index < 0 || index >= pm.count())
            return;
        processor.loadPreset(index);
        bar.refreshState();
    }

    void showPopup() override
    {
        auto& pm = processor.presets();
        const int firstUser = pm.firstUserIndex();
        const int count = pm.count();
        juce::PopupMenu menu;
        if (count > 0)
            menu.addItem(1, pm.names()[0], true, pm.currentIndex() == 0);
        menu.addSeparator();
        for (int i = 1; i < firstUser; ++i)
            menu.addItem(i + 1, pm.names()[i], true, pm.currentIndex() == i);
        menu.addSeparator();
        juce::PopupMenu userMenu;
        bool anyUser = false;
        for (int i = firstUser; i < count; ++i)
            if (pm.isUserPreset(i))
            {
                anyUser = true;
                userMenu.addItem(i + 1, pm.names()[i], true, pm.currentIndex() == i);
            }
        if (! anyUser)
            userMenu.addItem(1, "(No user presets)", false, false);
        menu.addSubMenu("User", userMenu);
        juce::Component::SafePointer<PresetBox> safe(this);
        menu.showMenuAsync(juce::PopupMenu::Options().withTargetComponent(this)
                               .withMinimumWidth(juce::jmax(190, getWidth())),
            [safe](int result)
            {
                if (safe == nullptr)
                    return;
                safe->hidePopup();
                if (result > 0)
                    safe->activateIndex(result - 1);
            });
    }

    void setForceDirtyForSnapshot(bool on) { forceDirty = on; repaint(); }

    void paint(juce::Graphics& g) override
    {
        const auto r = getLocalBounds().toFloat().reduced(0.5f);
        g.setColour(juce::Colour(0xFF1D1915));
        g.fillRoundedRectangle(r, 3.0f);
        g.setColour(Lnf::gold.withAlpha(0.45f));
        g.drawRoundedRectangle(r, 3.0f, 1.0f);

        const float s = juce::jmax(0.7f, (float) getHeight() / 28.0f);
        const float pad = 6.0f * s, arrowW = 18.0f * s, gap = 4.0f * s, starW = 12.0f * s;
        const float namePad = 8.0f * s;
        const auto arrowRect = juce::Rectangle<float>(r.getRight() - pad - arrowW, r.getY(),
                                                       arrowW, r.getHeight());
        const auto starRect = juce::Rectangle<float>(arrowRect.getX() - gap - starW, r.getY(),
                                                     starW, r.getHeight());
        const auto textRect = juce::Rectangle<float>(r.getX() + namePad, r.getY(),
                                                     starRect.getX() - (r.getX() + namePad) - 2.0f * s,
                                                     r.getHeight());

        auto shown = bar.presetOverride.isNotEmpty() ? bar.presetOverride
                                                     : processor.currentPresetName();
        bool dirty = processor.isPresetDirty() || forceDirty || bar.presetOverrideDirty;
        if (shown.endsWith("*"))
        {
            shown = shown.dropLastCharacters(1).trimEnd();
            dirty = true;
        }
        g.setColour(Lnf::cream);
        g.setFont(Lnf::uiFont(12.5f * s));
        g.drawText(shown, textRect, juce::Justification::centredLeft, true);

        if (dirty)
        {
            g.setColour(Lnf::cream);
            g.setFont(Lnf::boldFont(13.5f * s));
            g.drawText("*", starRect, juce::Justification::centred, false);
        }

        // Dedicated dropdown chevron slot (never overlaps the dirty star).
        const float cx = arrowRect.getCentreX(), cy = arrowRect.getCentreY();
        const float w = 3.4f * s;
        juce::Path chevron;
        chevron.startNewSubPath(cx - w, cy - w * 0.5f);
        chevron.lineTo(cx, cy + w * 0.55f);
        chevron.lineTo(cx + w, cy - w * 0.5f);
        g.setColour(Lnf::gold.withAlpha(0.9f));
        g.strokePath(chevron, juce::PathStrokeType(1.5f * s, juce::PathStrokeType::curved,
                                                   juce::PathStrokeType::rounded));
    }

private:
    TenebraeAudioProcessor& processor;
    TopSystemBar& bar;
    bool forceDirty = false;
};

//==============================================================================
class TopSystemBar::BarButton : public juce::Button
{
public:
    enum class Kind { Undo, Redo, ABA, Copy, ABB, Prev, Next, Save, Advanced, Lock, Trim, Menu };

    BarButton(Kind k, const juce::String& text) : juce::Button(text), kind(k)
    {
        setMouseCursor(juce::MouseCursor::PointingHandCursor);
    }

    void setCache(SpriteMipCache* c) { cache = c; }
    void setActive(bool a) { active = a; repaint(); }
    void setFlipLeft(bool f) { flipLeft = f; repaint(); }
    bool isActiveVisual() const noexcept { return active; }
    bool isEnabledVisual() const noexcept { return enabledVisual; }
    void setEnabledVisual(bool e) { enabledVisual = e; repaint(); }

    void paintButton(juce::Graphics& g, bool highlighted, bool down) override
    {
        auto area = getLocalBounds().toFloat().reduced(0.5f);
        const bool hot = highlighted || down;
        const bool bare = kind == Kind::ABA || kind == Kind::ABB || kind == Kind::Copy;
        const auto col = active ? Lnf::cream
                                : (enabledVisual ? Lnf::gold : Lnf::gold.withAlpha(0.35f));
        const auto trimCol = active ? juce::Colour(0xFFF0C76E) : juce::Colour(0xFF7A6E5C);

        if (bare)
        {
            if (hot)
            {
                g.setColour(juce::Colour(0x22E8DCC8));
                g.fillRoundedRectangle(area, 2.0f);
            }
        }
        else
        {
            g.setColour(active ? juce::Colour(0xFF3A3020)
                               : (hot ? juce::Colour(0xFF2A241C) : juce::Colour(0xFF1D1915)));
            g.fillRoundedRectangle(area, 3.0f);
            g.setColour(Lnf::gold.withAlpha(0.45f));
            g.drawRoundedRectangle(area, 3.0f, 1.0f);
        }

        const float s = juce::jmax(0.75f, (float) getHeight() / 28.0f);
        switch (kind)
        {
            case Kind::Undo:
            case Kind::Redo:
                drawIcon(g, kind == Kind::Undo ? "icon_undo.png" : "icon_redo.png", col,
                         16.0f * s);
                break;
            case Kind::Lock:
                drawIcon(g, active ? "icon_lock_closed.png" : "icon_lock_open.png", col,
                         14.0f * s);
                break;
            case Kind::Trim:
                drawTintedIcon(g, "icon_trim.png", trimCol, 14.0f * s);
                break;
            case Kind::ABA:
            case Kind::ABB:
                g.setFont(Lnf::boldFont(14.5f * s));
                g.setColour(active ? Lnf::cream : Lnf::gold.withAlpha(0.85f));
                g.drawText(kind == Kind::ABA ? "A" : "B", getLocalBounds(),
                           juce::Justification::centred, false);
                break;
            case Kind::Copy:
            {
                const auto r = getLocalBounds().toFloat();
                const float cx = r.getCentreX(), cy = r.getCentreY();
                const float hh = 4.4f * s, hw = 2.6f * s;
                juce::Path p;
                if (flipLeft)
                {
                    p.startNewSubPath(cx + hw, cy - hh);
                    p.lineTo(cx - hw, cy);
                    p.lineTo(cx + hw, cy + hh);
                }
                else
                {
                    p.startNewSubPath(cx - hw, cy - hh);
                    p.lineTo(cx + hw, cy);
                    p.lineTo(cx - hw, cy + hh);
                }
                g.setColour(col);
                g.strokePath(p, juce::PathStrokeType(1.8f, juce::PathStrokeType::curved,
                                                     juce::PathStrokeType::rounded));
                break;
            }
            case Kind::Prev:
                drawChevron(g, getLocalBounds().toFloat(), true, col);
                break;
            case Kind::Next:
                drawChevron(g, getLocalBounds().toFloat(), false, col);
                break;
            case Kind::Save:
                drawFloppy(g, getLocalBounds().toFloat(), col);
                break;
            case Kind::Advanced:
                g.setColour(col);
                g.setFont(Lnf::boldFont(12.2f * s));
                g.drawText("ADVANCED", getLocalBounds().reduced(4, 0),
                           juce::Justification::centred, false);
                break;
            case Kind::Menu:
                g.setColour(col);
                for (int i = -1; i <= 1; ++i)
                    g.fillEllipse(juce::Rectangle<float>(3.0f * s, 3.0f * s)
                                      .withCentre({ (float) getWidth() * 0.5f + (float) i * 5.6f * s,
                                                    (float) getHeight() * 0.5f }));
                break;
        }
    }

private:
    void drawIcon(juce::Graphics& g, const char* file, juce::Colour col, float maxPx)
    {
        juce::ignoreUnused(col);
        if (cache == nullptr)
            return;
        const float psf = juce::jmax(1.0f, g.getInternalContext().getPhysicalPixelScaleFactor());
        auto img = cache->get(file, maxPx, psf, 2.0f);
        if (! img.isValid())
            img = cache->getSource(file);
        if (! img.isValid())
            return;

        // Crop the generous transparent margin, then blit a strictly square
        // glyph (undo/redo 16 px, lock 14 px) centred with air in the button.
        {
            const int iw = img.getWidth(), ih = img.getHeight();
            juce::Image::BitmapData bd(img, juce::Image::BitmapData::readOnly);
            int minX = iw, minY = ih, maxX = -1, maxY = -1;
            for (int y = 0; y < ih; ++y)
                for (int x = 0; x < iw; ++x)
                    if (bd.getPixelColour(x, y).getAlpha() > 8)
                    {
                        minX = juce::jmin(minX, x); maxX = juce::jmax(maxX, x);
                        minY = juce::jmin(minY, y); maxY = juce::jmax(maxY, y);
                    }
            if (maxX > minX && maxY > minY)
                img = img.getClippedImage({ minX, minY, maxX - minX + 1, maxY - minY + 1 });
        }

        const auto r = getLocalBounds().toFloat();
        juce::Rectangle<float> dst(maxPx, maxPx);
        dst.setCentre(r.getCentre());
        g.setColour(juce::Colours::white);
        g.setOpacity(enabledVisual ? 1.0f : 0.40f);
        g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);
        g.drawImage(img, dst, juce::RectanglePlacement::centred);
        g.setOpacity(1.0f);
    }

    juce::Image croppedIcon(const char* file, float maxPx)
    {
        if (cache == nullptr)
            return {};
        const float psf = juce::jmax(1.0f, (float) getHeight() / 28.0f);
        auto img = cache->get(file, maxPx, psf, 2.0f);
        if (! img.isValid())
            img = cache->getSource(file);
        if (! img.isValid())
            return {};
        const int iw = img.getWidth(), ih = img.getHeight();
        juce::Image::BitmapData bd(img, juce::Image::BitmapData::readOnly);
        int minX = iw, minY = ih, maxX = -1, maxY = -1;
        for (int y = 0; y < ih; ++y)
            for (int x = 0; x < iw; ++x)
                if (bd.getPixelColour(x, y).getAlpha() > 8)
                {
                    minX = juce::jmin(minX, x); maxX = juce::jmax(maxX, x);
                    minY = juce::jmin(minY, y); maxY = juce::jmax(maxY, y);
                }
        if (maxX > minX && maxY > minY)
            return img.getClippedImage({ minX, minY, maxX - minX + 1, maxY - minY + 1 });
        return img;
    }

    void drawTintedIcon(juce::Graphics& g, const char* file, juce::Colour colour, float maxPx)
    {
        auto img = croppedIcon(file, maxPx);
        if (! img.isValid())
            return;
        juce::Image tinted(juce::Image::ARGB, img.getWidth(), img.getHeight(), true);
        juce::Image::BitmapData src(img, juce::Image::BitmapData::readOnly);
        juce::Image::BitmapData dst(tinted, juce::Image::BitmapData::writeOnly);
        for (int y = 0; y < img.getHeight(); ++y)
            for (int x = 0; x < img.getWidth(); ++x)
            {
                const auto a = src.getPixelColour(x, y).getAlpha();
                dst.setPixelColour(x, y, colour.withAlpha(a));
            }
        const auto r = getLocalBounds().toFloat();
        juce::Rectangle<float> dstRect(maxPx, maxPx);
        dstRect.setCentre(r.getCentre());
        g.setOpacity(enabledVisual ? 1.0f : 0.40f);
        g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);
        g.drawImage(tinted, dstRect, juce::RectanglePlacement::centred);
        g.setOpacity(1.0f);
    }

    Kind kind;
    SpriteMipCache* cache = nullptr;
    bool active = false;
    bool enabledVisual = true;
    bool flipLeft = false;
};

//==============================================================================
TopSystemBar::TopSystemBar(TenebraeAudioProcessor& p, const LayoutData& l, SpriteMipCache& c)
    : processor(p), layout(l), mips(c)
{
    auto make = [this](BarButton::Kind kind, const juce::String& text)
    {
        auto* b = new BarButton(kind, text);
        b->setCache(&mips);
        buttons.add(b);
        addAndMakeVisible(b);
        return b;
    };

    undoBtn = make(BarButton::Kind::Undo, "Undo");
    redoBtn = make(BarButton::Kind::Redo, "Redo");
    abA = make(BarButton::Kind::ABA, "A");
    abButton = make(BarButton::Kind::Copy, "Copy A to B");
    abB = make(BarButton::Kind::ABB, "B");
    auto* prev = make(BarButton::Kind::Prev, "Previous preset");
    auto* next = make(BarButton::Kind::Next, "Next preset");
    auto* save = make(BarButton::Kind::Save, "Save preset");
    advancedBtn = make(BarButton::Kind::Advanced, "Advanced");
    lockBtn = make(BarButton::Kind::Lock, "Mix lock");
    trimBtn = make(BarButton::Kind::Trim, "Pole B unity trim");
    menuBtn = make(BarButton::Kind::Menu, "Settings");

    undoBtn->onClick = [this] { processor.undoManager().undo(); refreshState(); };
    redoBtn->onClick = [this] { processor.undoManager().redo(); refreshState(); };
    abA->onClick = [this] { if (processor.isShowingB()) processor.toggleAB(); refreshState(); };
    abB->onClick = [this] { if (! processor.isShowingB()) processor.toggleAB(); refreshState(); };
    abButton->onClick = [this]
    {
        const bool toB = ! processor.isShowingB();
        processor.copyActiveSlotToOther();
        startCopyFlash(toB);
        refreshState();
    };
    prev->onClick = [this] { processor.loadPreviousPreset(); refreshState(); };
    next->onClick = [this] { processor.loadNextPreset(); refreshState(); };
    save->onClick = [this]
    {
        juce::Component::SafePointer<TopSystemBar> safe(this);
        auto* aw = new juce::AlertWindow("Save preset", "Name for the user preset:",
                                         juce::MessageBoxIconType::NoIcon);
        aw->addTextEditor("name", processor.currentPresetName() + " Edit");
        aw->addButton("Save", 1);
        aw->addButton("Cancel", 0);
        aw->enterModalState(true, juce::ModalCallbackFunction::create(
            [safe, aw](int result)
            {
                if (result == 1 && safe != nullptr)
                {
                    const auto name = aw->getTextEditorContents("name");
                    safe->processor.saveUserPreset(name);
                    safe->refreshState();
                }
                delete aw;
            }), false);
    };
    advancedBtn->onClick = [this]
    {
        if (onAdvancedClicked)
            onAdvancedClicked();
    };
    advancedBtn->setTooltip("Open or close Advanced drawer");
    lockBtn->onClick = [this]
    {
        processor.setMixLocked(! processor.isMixLocked());
        refreshState();
        if (onStateChanged) onStateChanged();
    };
    trimBtn->onClick = [this]
    {
        processor.setPoleBUnityTrimEnabled(! processor.isPoleBUnityTrimEnabled());
        refreshState();
        if (onStateChanged) onStateChanged();
    };
    menuBtn->onClick = [this] { showSettingsMenu(); };

    undoBtn->setTooltip("Undo (Ctrl+Z)");
    redoBtn->setTooltip("Redo (Ctrl+Shift+Z)");
    abA->setTooltip("Compare slot A");
    abB->setTooltip("Compare slot B");
    abButton->setTooltip("Copy active slot to the other slot");
    prev->setTooltip("Previous preset");
    next->setTooltip("Next preset");
    save->setTooltip("Save user preset");
    lockBtn->setTooltip("Lock Mix across presets and A/B");
    trimBtn->setTooltip("Pole B unity trim ON: BOIL -4.5 / SUB -2.5 / FOLD -7.5 dB at 100% CORE_BOIL");
    menuBtn->setTooltip("Settings");

    presetBox = std::make_unique<PresetBox>(processor, *this);
    addAndMakeVisible(*presetBox);

    mixKnob = std::make_unique<MiniKnob>(processor.parameters(), "SYS_MIX", "MIX", 0, "%", false);
    outKnob = std::make_unique<MiniKnob>(processor.parameters(), "SYS_OUTPUT", "OUT", 1, " dB", true);
    auto presetProvider = [this](const juce::String& id, float& value)
    {
        return processor.presets().valueForParameter(id, value);
    };
    mixKnob->setPresetValueProvider(presetProvider);
    outKnob->setPresetValueProvider(presetProvider);
    mixKnob->onContextMenu = [this](const juce::String& id)
    {
        if (onMidiContextMenu)
            onMidiContextMenu(id);
    };
    outKnob->onContextMenu = [this](const juce::String& id)
    {
        if (onMidiContextMenu)
            onMidiContextMenu(id);
    };
    addAndMakeVisible(*mixKnob);
    addAndMakeVisible(*outKnob);

    lastMeterMs = juce::Time::getMillisecondCounterHiRes();
    refreshState();
    startTimerHz(20);
}

TopSystemBar::~TopSystemBar() = default;

juce::Rectangle<float> TopSystemBar::scaled(const juce::String& id) const
{
    if (const auto* e = layout.findTopBar(id))
        return e->rect * designScale;
    return {};
}

void TopSystemBar::setDesignScale(float scale)
{
    designScale = scale;
    if (mixKnob) mixKnob->setDesignScale(scale);
    if (outKnob) outKnob->setDesignScale(scale);
    resized();
    repaint();
}

void TopSystemBar::resized()
{
    auto place = [this](juce::Component& c, const juce::String& id)
    {
        c.setBounds(scaled(id).toNearestInt());
    };

    place(*undoBtn, "undo");
    place(*redoBtn, "redo");

    const auto ab = scaled("ab");
    const float cW = 14.0f * designScale;
    const float aW = (ab.getWidth() - cW) * 0.5f;
    abA->setBounds(juce::Rectangle<float>(ab.getX(), ab.getY(), aW, ab.getHeight()).toNearestInt());
    abButton->setBounds(juce::Rectangle<float>(ab.getX() + aW, ab.getY(), cW, ab.getHeight()).toNearestInt());
    abB->setBounds(juce::Rectangle<float>(ab.getX() + aW + cW, ab.getY(), aW, ab.getHeight()).toNearestInt());

    place(*buttons[5], "prev");
    place(*presetBox, "preset");
    place(*buttons[6], "next");
    place(*buttons[7], "save");
    place(*buttons[8], "advanced");
    place(*mixKnob, "mix_knob");
    place(*lockBtn, "mix_lock");
    place(*outKnob, "out_knob");
    place(*trimBtn, "out_trim");
    place(*menuBtn, "menu");
}

void TopSystemBar::refreshState()
{
    presetBox->refresh();
    undoBtn->setEnabledVisual(processor.undoManager().canUndo());
    redoBtn->setEnabledVisual(processor.undoManager().canRedo());
    abA->setActive(! processor.isShowingB());
    abB->setActive(processor.isShowingB());
    abButton->setFlipLeft(processor.isShowingB());
    abButton->setTooltip(processor.isShowingB() ? "Copy B to A" : "Copy A to B");
    lockBtn->setActive(processor.isMixLocked());
    if (trimBtn != nullptr)
    {
        const bool trimOn = processor.isPoleBUnityTrimEnabled();
        trimBtn->setActive(trimOn);
        trimBtn->setTooltip(trimOn
            ? "Pole B unity trim ON: BOIL -4.5 / SUB -2.5 / FOLD -7.5 dB at 100% CORE_BOIL"
            : "Pole B unity trim OFF: raw Pole B boost into the amp");
    }
    repaint();
    if (onStateChanged) onStateChanged();
}

void TopSystemBar::setPresetNameOverrideForSnapshot(const juce::String& name)
{
    presetOverride = name;
    presetOverrideDirty = name.trimEnd().endsWith("*");
    if (presetBox != nullptr)
        presetBox->setForceDirtyForSnapshot(presetOverrideDirty);
    repaint();
}

bool TopSystemBar::miniReadoutActive() const
{
    return (mixKnob != nullptr && mixKnob->active())
           || (outKnob != nullptr && outKnob->active());
}

juce::String TopSystemBar::miniReadoutText() const
{
    if (mixKnob != nullptr && mixKnob->active())
        return mixKnob->displayText();
    if (outKnob != nullptr && outKnob->active())
        return outKnob->displayText();
    return {};
}

juce::Rectangle<float> TopSystemBar::miniReadoutBounds() const
{
    if (mixKnob != nullptr && mixKnob->active())
        return mixKnob->getBounds().toFloat();
    if (outKnob != nullptr && outKnob->active())
        return outKnob->getBounds().toFloat();
    return {};
}

juce::Rectangle<float> TopSystemBar::presetRectForSnapshot() const
{
    return scaled("preset");
}

void TopSystemBar::setLevels(float inDb, float outDb)
{
    const double now = juce::Time::getMillisecondCounterHiRes();
    const float dt = (float) juce::jlimit(0.002, 0.2, (now - lastMeterMs) / 1000.0);
    lastMeterMs = now;
    const float attack = 1.0f - std::exp(-dt / 0.02f);
    const float release = 1.0f - std::exp(-dt / 0.28f);

    auto ballistics = [&](float& meter, float target)
    {
        target = juce::jlimit(-60.0f, 6.0f, target);
        meter += (target - meter) * (target > meter ? attack : release);
    };
    ballistics(meterIn, inDb);
    ballistics(meterOut, outDb);
    holdIn = meterIn > holdIn ? meterIn : juce::jmax(meterIn, holdIn - 12.0f * dt);
    holdOut = meterOut > holdOut ? meterOut : juce::jmax(meterOut, holdOut - 12.0f * dt);
    repaint();
}

void TopSystemBar::snapMetersForSnapshot(float inDb, float outDb)
{
    meterIn = holdIn = inDb;
    meterOut = holdOut = outDb;
    lastMeterMs = juce::Time::getMillisecondCounterHiRes();
    repaint();
}

void TopSystemBar::timerCallback()
{
    if (processor.isShowingB() != abB->isActiveVisual())
        refreshState();

    // Undo/redo availability changes asynchronously after the first gesture
    // (APVTS flushes transactions on the timer); poll it on the 20 Hz meter tick.
    const bool canUndo = processor.undoManager().canUndo();
    const bool canRedo = processor.undoManager().canRedo();
    if (undoBtn != nullptr && undoBtn->isEnabledVisual() != canUndo)
        undoBtn->setEnabledVisual(canUndo);
    if (redoBtn != nullptr && redoBtn->isEnabledVisual() != canRedo)
        redoBtn->setEnabledVisual(canRedo);

    setLevels(processor.inputPeakDb(), processor.outputPeakDb());

    // 4B-fix: the 20 Hz meter tick is the heartbeat that wakes the editor's
    // 60 FPS artwork timer as soon as fresh audio appears after idle.
    if (processor.reactiveArtworkEnabled() && processor.getReactiveLevel() > 1.0e-4f
        && onReactiveWake)
        onReactiveWake();

    if (copyFlashStart > 0.0)
    {
        repaint();
        if (juce::Time::getMillisecondCounterHiRes() - copyFlashStart > 420.0)
        {
            copyFlashStart = 0.0;
            startTimerHz(20);
        }
    }
}

void TopSystemBar::paint(juce::Graphics& g)
{
    const auto bounds = getLocalBounds().toFloat();
    juce::ColourGradient bg(juce::Colour(0xFF151311), 0.0f, 0.0f,
                             juce::Colour(0xFF100E0C), 0.0f, bounds.getBottom(), false);
    g.setGradientFill(bg);
    g.fillRect(bounds);
    g.setColour(juce::Colour(0xFF8A6D3B));
    g.fillRect(0.0f, bounds.getBottom() - 1.0f, bounds.getWidth(), 1.0f);

    // Soft 12 px shadow under the bar.
    for (int i = 0; i < juce::roundToInt(12.0f * designScale); ++i)
    {
        const float a = 0.55f * (1.0f - (float) i / juce::jmax(1.0f, 12.0f * designScale));
        g.setColour(juce::Colours::black.withAlpha(a * 0.28f));
        g.fillRect(0.0f, bounds.getBottom() + (float) i, bounds.getWidth(), 1.0f);
    }

    // A > B shared frame.
    const auto ab = scaled("ab").reduced(0.5f);
    g.setColour(Lnf::gold.withAlpha(0.55f));
    g.drawRoundedRectangle(ab, 3.0f, 1.0f);

    // Reference grid dividers (1 px, 20 px tall) between groups.
    for (const auto& [id, elem] : layout.topBar)
        if (id.startsWith("div_"))
        {
            g.setColour(Lnf::gold.withAlpha(0.35f));
            g.fillRect(elem.rect * designScale);
        }

    drawBrand(g);

    g.setColour(Lnf::gold.withAlpha(0.80f));
    g.setFont(Lnf::boldFont(juce::jmax(12.0f, 12.0f * designScale)));
    g.drawText("MIX", scaled("mix_label"), juce::Justification::centred, false);
    g.drawText("OUT", scaled("out_label"), juce::Justification::centred, false);

    drawMeters(g);
}

void TopSystemBar::drawBrand(juce::Graphics& g)
{
    const auto r = scaled("logo");
    if (r.isEmpty())
        return;

    const float top = r.getY() + 2.0f * designScale;
    auto small = Lnf::boldFont(juce::jmax(11.5f, 11.5f * designScale));
    small.setExtraKerningFactor(0.16f);
    g.setFont(small);
    g.setColour(Lnf::dim);
    g.drawText("FEDOROV", juce::Rectangle<float>(r.getX(), top, r.getWidth(),
                                                 r.getHeight() * 0.34f),
               juce::Justification::centredLeft, false);

    auto title = Lnf::displayFont(juce::jmax(14.5f, 14.5f * designScale));
    title.setExtraKerningFactor(0.04f);
    g.setFont(title);
    g.setColour(Lnf::cream);
    g.drawText("TENEBRAE",
               juce::Rectangle<float>(r.getX(), top + r.getHeight() * 0.34f,
                                      r.getWidth(), r.getHeight() * 0.62f),
               juce::Justification::centredLeft, false);
    if (brandHover)
    {
        g.setColour(Lnf::gold.withAlpha(0.85f));
        g.fillRect(r.getX(), r.getBottom() - 1.0f, r.getWidth(), 1.0f);
    }
}

void TopSystemBar::mouseMove(const juce::MouseEvent& e)
{
    const bool nowHover = scaled("logo").contains(e.position);
    if (nowHover != brandHover)
    {
        brandHover = nowHover;
        setMouseCursor(nowHover ? juce::MouseCursor::PointingHandCursor
                                : juce::MouseCursor::NormalCursor);
        repaint();
    }
}

void TopSystemBar::mouseDown(const juce::MouseEvent& e)
{
    if (scaled("logo").contains(e.position) && onBrandClicked)
        onBrandClicked();
}

void TopSystemBar::mouseExit(const juce::MouseEvent&)
{
    if (brandHover)
    {
        brandHover = false;
        repaint();
    }
}

void TopSystemBar::setAdvancedActive(bool active)
{
    if (advancedBtn != nullptr)
        advancedBtn->setActive(active);
    repaint();
}

void TopSystemBar::refreshMidiVisuals(const MidiCcRouter& router)
{
    auto apply = [&router](MiniKnob* knob, const char* id)
    {
        if (knob == nullptr)
            return;
        const int index = router.getParamIndexForId(id);
        knob->setMidiVisualState(index >= 0 && router.getCcForParam(index) >= 0,
                                 index >= 0 && router.isLearning(index));
    };
    apply(mixKnob.get(), "SYS_MIX");
    apply(outKnob.get(), "SYS_OUTPUT");
}

void TopSystemBar::drawMeters(juce::Graphics& g)
{
    const auto r = scaled("meter");
    if (r.isEmpty())
        return;

    g.setColour(juce::Colour(0xFF1A1713));
    g.fillRoundedRectangle(r, 2.0f);
    g.setColour(Lnf::gold.withAlpha(0.40f));
    g.drawRoundedRectangle(r, 2.0f, 1.0f);

    const float s = designScale;
    const float labelW = 25.0f * s;
    const float pad = 5.0f * s;
    const float air = 8.0f * s;
    const float rowH = 8.0f * s;
    const float gap = 3.0f * s;
    const float totalH = rowH * 2.0f + gap;
    const float y0 = r.getCentreY() - totalH * 0.5f;
    const float barX = r.getX() + pad + labelW;
    const float barW = r.getRight() - air - barX;

    g.setFont(Lnf::boldFont(juce::jmax(11.0f, 11.0f * s)));

    auto drawRow = [&](float y, const char* label, float db, float hold)
    {
        juce::Rectangle<float> labelR(r.getX() + pad, y, labelW, rowH);
        g.setColour(Lnf::cream.withAlpha(0.92f));
        g.drawText(label, labelR, juce::Justification::centredLeft, false);

        juce::Rectangle<float> track(barX, y, barW, rowH);
        g.setColour(juce::Colour(0xFF2A2118));
        g.fillRoundedRectangle(track, 1.5f);
        const float fillW = barW * dbToNorm(db);
        if (fillW > 0.5f)
        {
            juce::Rectangle<float> fill(barX, y, fillW, rowH);
            juce::ColourGradient grad(juce::Colour(0xFF4A3A22), barX, y,
                                       juce::Colour(0xFFB8322A), barX + barW, y, false);
            grad.addColour(0.55, juce::Colour(0xFFC9A24B));
            g.setGradientFill(grad);
            g.fillRoundedRectangle(fill, 1.5f);
        }
        const float hx = barX + barW * dbToNorm(hold);
        g.setColour(Lnf::cream.withAlpha(0.95f));
        g.fillRect(juce::Rectangle<float>(juce::jmax(1.5f, 2.0f * s), rowH)
                       .withCentre({ hx, y + rowH * 0.5f }));
        g.setColour(Lnf::gold.withAlpha(0.40f));
        g.drawRoundedRectangle(track, 1.5f, 0.8f);
    };

    drawRow(y0, "IN", meterIn, holdIn);
    drawRow(y0 + rowH + gap, "OUT", meterOut, holdOut);
}

void TopSystemBar::drawMiniReadouts(juce::Graphics& g)
{
    auto drawOne = [&](MiniKnob& knob, const juce::String& id)
    {
        if (! knob.active())
            return;
        const auto kr = scaled(id);
        if (kr.isEmpty())
            return;
        const auto text = knob.displayText();
        auto f = Lnf::boldFont(juce::jmax(12.5f, 12.5f * designScale));
        const float w = juce::jmax(58.0f * designScale, f.getStringWidthFloat(text) + 10.0f);
        const float h = 15.0f * designScale;
        juce::Rectangle<float> box(w, h);
        box.setCentre({ kr.getCentreX(), kr.getBottom() + h * 0.55f });
        box = box.constrainedWithin(getLocalBounds().toFloat().reduced(2.0f));
        g.setColour(juce::Colour(0xF0181510));
        g.fillRoundedRectangle(box, 3.0f);
        g.setColour(Lnf::gold.withAlpha(0.55f));
        g.drawRoundedRectangle(box, 3.0f, 1.0f);
        g.setColour(Lnf::cream);
        g.setFont(f);
        g.drawText(text, box, juce::Justification::centred, false);
    };
    drawOne(*mixKnob, "mix_knob");
    drawOne(*outKnob, "out_knob");
}

void TopSystemBar::paintOverChildren(juce::Graphics& g)
{
    drawCopyFlash(g);
}

void TopSystemBar::startCopyFlash(bool toB)
{
    copyFlashToB = toB;
    copyFlashSnapshot = false;
    copyFlashStart = juce::Time::getMillisecondCounterHiRes();
    startTimerHz(60);
    repaint();
}

void TopSystemBar::drawCopyFlash(juce::Graphics& g)
{
    float p = 0.0f;
    if (copyFlashSnapshot)
        p = copyFlashSnapshotProgress;
    else if (copyFlashStart > 0.0)
        p = (float) juce::jlimit(0.0, 1.0,
                                 (juce::Time::getMillisecondCounterHiRes() - copyFlashStart) / 420.0);
    if (p <= 0.0f || p >= 1.0f)
        return;

    const auto ab = scaled("ab");
    const float s = designScale;
    const float cW = 14.0f * s;
    const float aW = (ab.getWidth() - cW) * 0.5f;
    const float ax = ab.getX() + aW * 0.5f;
    const float bx = ab.getRight() - aW * 0.5f;

    const float eased = p * p * (3.0f - 2.0f * p);
    const float x = copyFlashToB ? ax + (bx - ax) * eased : bx + (ax - bx) * eased;
    const float alpha = std::sin(juce::MathConstants<float>::pi * p);

    juce::ColourGradient glow(Lnf::cream.withAlpha(0.55f * alpha), x, ab.getCentreY(),
                               Lnf::cream.withAlpha(0.0f), x + 14.0f * s, ab.getCentreY(), true);
    g.setGradientFill(glow);
    g.fillEllipse(juce::Rectangle<float>(18.0f * s, 18.0f * s)
                       .withCentre({ x, ab.getCentreY() }));
    g.setColour(Lnf::cream.withAlpha(0.45f * alpha));
    g.fillRect(juce::Rectangle<float>(1.0f * s, ab.getHeight() * 0.7f)
                    .withCentre({ x, ab.getCentreY() }));

    const auto slotA = juce::Rectangle<float>(ab.getX(), ab.getY(), aW, ab.getHeight());
    const auto slotB = juce::Rectangle<float>(ab.getRight() - aW, ab.getY(), aW, ab.getHeight());
    g.setColour(Lnf::cream.withAlpha(0.24f * alpha));
    g.fillRoundedRectangle(slotA.reduced(1.0f), 2.0f);
    g.fillRoundedRectangle(slotB.reduced(1.0f), 2.0f);
}

void TopSystemBar::showSettingsMenu()
{
    juce::PopupMenu scales;
    const int current = processor.uiScalePercent();
    for (const int pct : layout.uiScales)
        scales.addItem("Scale " + juce::String(pct) + " %", true, pct == current,
                       [this, pct] { if (onScaleRequested) onScaleRequested(pct); });

    juce::PopupMenu menu;
    menu.addSubMenu("UI Scale", scales);
    menu.addItem("Tooltips", true, processor.tooltipsEnabled(),
                 [this]
                 {
                     processor.setTooltipsEnabled(! processor.tooltipsEnabled());
                     if (onTooltipsToggled) onTooltipsToggled(processor.tooltipsEnabled());
                     if (onStateChanged) onStateChanged();
                 });
    menu.addItem("Reactive Artwork", true, processor.reactiveArtworkEnabled(),
                 [this]
                 {
                     processor.setReactiveArtworkEnabled(! processor.reactiveArtworkEnabled());
                     if (onStateChanged) onStateChanged();
                 });
    menu.addSeparator();
    menu.addItem("Reset to Init", [this]
    {
        processor.presets().resetToInit();
        refreshState();
    });

    menu.showMenuAsync(juce::PopupMenu::Options().withTargetComponent(buttons[10])
                            .withMinimumWidth(170));
}
} // namespace tenebrae
