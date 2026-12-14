#include "plugin_editor.h"

#include "parameter_registry.h"
#include "tenebrae_look_and_feel.h"

namespace tenebrae
{

struct TenebraeAudioProcessorEditor::LookAndFeelHolder
{
    TenebraeLookAndFeel lookAndFeel;
};

TenebraeAudioProcessorEditor::TenebraeAudioProcessorEditor(juce::AudioProcessor& processor)
    : juce::AudioProcessorEditor(processor)
{
    lookAndFeel_ = std::make_unique<LookAndFeelHolder>();
    setLookAndFeel(&lookAndFeel_->lookAndFeel);
    setOpaque(true);

    // JUCE 7 fixed-window contract (docs/runbooks/ui_juce7_hidpi_rules.md).
    setConstrainer(nullptr);
    setResizable(false, false);
    setSize(960, 720);
    jassert(!isResizable());
}

TenebraeAudioProcessorEditor::~TenebraeAudioProcessorEditor()
{
    setLookAndFeel(nullptr);
}

void TenebraeAudioProcessorEditor::paint(juce::Graphics& g)
{
    using Lnf = TenebraeLookAndFeel;
    const auto bounds = getLocalBounds();
    g.fillAll(Lnf::background);

    // Top bar with the mandatory gold separator and soft shadow.
    constexpr int topBar = 48;
    g.setColour(juce::Colour(0xFF171512));
    g.fillRect(0, 0, bounds.getWidth(), topBar);
    g.setColour(Lnf::gold.withAlpha(0.85f));
    g.fillRect(0, topBar - 1, bounds.getWidth(), 1);
    g.setColour(juce::Colours::black.withAlpha(0.35f));
    g.fillRect(0, topBar, bounds.getWidth(), 2);

    g.setColour(Lnf::cream);
    g.setFont(Lnf::displayFont(30.0f));
    g.drawText("TENEBRAE", juce::Rectangle<int>(0, 6, bounds.getWidth(), 34), juce::Justification::centred);

    g.setColour(Lnf::dim);
    g.setFont(Lnf::uiFont(11.5f));
    g.drawText("PRE-AMP DI SCULPTOR", juce::Rectangle<int>(0, 30, bounds.getWidth(), 14),
               juce::Justification::centred);

    // Skeleton faceplate placeholders: six sockets in the 3+3 layout.
    const int centreY = 330;
    const int startX = bounds.getWidth() / 2 - 300;
    for (int i = 0; i < 6; ++i)
    {
        const int cx = startX + i * 120;
        g.setColour(Lnf::gold.withAlpha(0.55f));
        g.drawEllipse(static_cast<float>(cx - 34), static_cast<float>(centreY - 34), 68.0f, 68.0f, 1.5f);
        g.setColour(Lnf::gold.withAlpha(0.18f));
        g.fillEllipse(static_cast<float>(cx - 22), static_cast<float>(centreY - 22), 44.0f, 44.0f);
    }

    g.setColour(Lnf::cream.withAlpha(0.92f));
    g.setFont(Lnf::displayFont(22.0f));
    g.drawText("SKELETON", juce::Rectangle<int>(0, 410, bounds.getWidth(), 30), juce::Justification::centred);

    g.setColour(Lnf::dim);
    g.setFont(Lnf::uiFont(12.0f));
    juce::String status;
    status << "v0.3.5  -  48 APVTS parameters  -  Single-HIIR DSP";

    // Non-ASCII (the middle dot) goes through fromUTF8 exactly as the runbook
    // requires; this string is built at runtime, not a raw narrow literal.
    juce::String decorated;
    decorated << juce::String::fromUTF8("TENEBRAE v0.3.5 \xc2\xb7 Skeleton \xc2\xb7 48 APVTS \xc2\xb7 HIIR 4x");
    g.drawText(decorated, juce::Rectangle<int>(0, 452, bounds.getWidth(), 18), juce::Justification::centred);
    g.setColour(Lnf::dim.withAlpha(0.6f));
    g.drawText(status, juce::Rectangle<int>(0, 474, bounds.getWidth(), 18), juce::Justification::centred);

    g.setColour(Lnf::gold.withAlpha(0.30f));
    g.drawRect(bounds.reduced(18), 1);
}

} // namespace tenebrae
