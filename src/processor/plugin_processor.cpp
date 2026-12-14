#include "plugin_processor.h"

#include "parameter_layout.h"
#include "plugin_editor.h"

#include <cmath>

namespace tenebrae
{
namespace
{
juce::PropertiesFile::Options propertiesOptions()
{
    juce::PropertiesFile::Options options;
    options.applicationName = "TENEBRAE";
    options.filenameSuffix = "settings";
    options.folderName = "TENEBRAE";
    options.osxLibrarySubFolder = "Application Support";
    return options;
}
} // namespace

TenebraeAudioProcessor::TenebraeAudioProcessor()
    : juce::AudioProcessor(BusesProperties()
                               .withInput("Input", juce::AudioChannelSet::stereo(), true)
                               .withOutput("Output", juce::AudioChannelSet::stereo(), true))
    , apvts_(*this, &undoManager_, "TENEBRAE", createParameterLayout())
    , midiCcRouter_(apvts_)
{
    for (std::size_t i = 0; i < kParamCount; ++i)
        rawParameters_[i] = apvts_.getRawParameterValue(kParamSpecs[i].id);

    properties_ = std::make_unique<juce::PropertiesFile>(propertiesOptions());
    uiScale_ = juce::jlimit(85, 150, properties_->getIntValue("uiScale", 100));
    tooltips_ = properties_->getBoolValue("tooltips", true);
    reactiveArtwork_ = properties_->getBoolValue("reactiveArtwork", true);
    mixLocked_ = properties_->getBoolValue("mixLocked", false);
    engine_.setPoleBUnityTrimEnabled(poleBUnityTrim_);

    presets_ = std::make_unique<PresetManager>(apvts_, properties_.get());
    slotA_ = apvts_.copyState();
    slotB_ = apvts_.copyState();
    loadedSignature_ = presetSignature();
}

TenebraeAudioProcessor::~TenebraeAudioProcessor() = default;

void TenebraeAudioProcessor::prepareToPlay(double sampleRate, int samplesPerBlock)
{
    engine_.prepare(sampleRate, samplesPerBlock, getTotalNumOutputChannels());
}

void TenebraeAudioProcessor::releaseResources() {}

bool TenebraeAudioProcessor::isBusesLayoutSupported(const BusesLayout& layouts) const
{
    const auto in = layouts.getMainInputChannelSet();
    const auto out = layouts.getMainOutputChannelSet();
    if (in != out)
        return false;
    return out == juce::AudioChannelSet::mono() || out == juce::AudioChannelSet::stereo();
}

void TenebraeAudioProcessor::processBlock(juce::AudioBuffer<float>& buffer, juce::MidiBuffer& midiMessages)
{
    juce::ScopedNoDenormals noDenormals;

    const int totalIn = getTotalNumInputChannels();
    const int totalOut = getTotalNumOutputChannels();
    for (int ch = totalIn; ch < totalOut; ++ch)
        buffer.clear(ch, 0, buffer.getNumSamples());

    for (std::size_t i = 0; i < kParamCount; ++i)
        if (rawParameters_[i] != nullptr)
            snapshot_.values[i] = rawParameters_[i]->load(std::memory_order_relaxed);

    // RT-safe MIDI CC: updates atomics + this block's snapshot (0 ms latency);
    // APVTS notifications are deferred to the message thread.
    midiCcRouter_.process(midiMessages, snapshot_.choice(Param::SYS_MIDI_CHANNEL), snapshot_);

    engine_.process(buffer.getArrayOfReadPointers(), buffer.getArrayOfWritePointers(),
                    buffer.getNumChannels(), buffer.getNumSamples(), snapshot_);
}

juce::AudioProcessorEditor* TenebraeAudioProcessor::createEditor()
{
    return new TenebraeAudioProcessorEditor(*this);
}

juce::String TenebraeAudioProcessor::presetSignature() const
{
    juce::String sig;
    for (std::size_t i = 0; i < kParamCount; ++i)
        if (rawParameters_[i] != nullptr)
        {
            sig << juce::String(rawParameters_[i]->load(std::memory_order_relaxed), 6) << ';';
        }
    return sig;
}

bool TenebraeAudioProcessor::isPresetDirty() const
{
    return presetSignature() != loadedSignature_;
}

juce::String TenebraeAudioProcessor::currentPresetName() const
{
    return presets_ != nullptr ? presets_->currentName() : juce::String("Init");
}

bool TenebraeAudioProcessor::loadPreset(int index)
{
    if (presets_ == nullptr || ! presets_->loadIndex(index, mixLocked_))
        return false;
    loadedSignature_ = presetSignature();
    return true;
}

bool TenebraeAudioProcessor::loadPreviousPreset()
{
    const bool ok = presets_ != nullptr && presets_->loadPrevious(mixLocked_);
    if (ok)
        loadedSignature_ = presetSignature();
    return ok;
}

bool TenebraeAudioProcessor::loadNextPreset()
{
    const bool ok = presets_ != nullptr && presets_->loadNext(mixLocked_);
    if (ok)
        loadedSignature_ = presetSignature();
    return ok;
}

bool TenebraeAudioProcessor::saveUserPreset(const juce::String& name)
{
    const bool ok = presets_ != nullptr && presets_->saveUserPreset(name);
    if (ok)
        loadedSignature_ = presetSignature();
    return ok;
}

void TenebraeAudioProcessor::toggleAB()
{
    const float mix = mixLocked_ && rawParameters_[static_cast<size_t>(Param::SYS_MIX)] != nullptr
                          ? rawParameters_[static_cast<size_t>(Param::SYS_MIX)]->load()
                          : 100.0f;

    if (! showingB_)
    {
        slotA_ = apvts_.copyState();
        apvts_.replaceState(slotB_.createCopy());
        showingB_ = true;
    }
    else
    {
        slotB_ = apvts_.copyState();
        apvts_.replaceState(slotA_.createCopy());
        showingB_ = false;
    }

    if (mixLocked_)
        if (auto* parameter = apvts_.getParameter("SYS_MIX"))
            parameter->setValueNotifyingHost(parameter->convertTo0to1(mix));
}

void TenebraeAudioProcessor::copyActiveSlotToOther()
{
    if (showingB_)
        slotA_ = apvts_.copyState();
    else
        slotB_ = apvts_.copyState();
}

void TenebraeAudioProcessor::setReactiveArtworkEnabled(bool enabled)
{
    reactiveArtwork_ = enabled;
    if (properties_ != nullptr)
    {
        properties_->setValue("reactiveArtwork", enabled);
        properties_->saveIfNeeded();
    }
}

void TenebraeAudioProcessor::setTooltipsEnabled(bool enabled)
{
    tooltips_ = enabled;
    if (properties_ != nullptr)
    {
        properties_->setValue("tooltips", enabled);
        properties_->saveIfNeeded();
    }
}

void TenebraeAudioProcessor::setUiScalePercent(int percent)
{
    uiScale_ = juce::jlimit(85, 150, percent);
    if (properties_ != nullptr)
    {
        properties_->setValue("uiScale", uiScale_);
        properties_->saveIfNeeded();
    }
}

void TenebraeAudioProcessor::getStateInformation(juce::MemoryBlock& destData)
{
    auto state = apvts_.copyState();
    if (state.isValid())
    {
        state.setProperty("uiScale", uiScale_, nullptr);
        state.setProperty("tooltips", tooltips_, nullptr);
        state.setProperty("reactiveArtwork", reactiveArtwork_, nullptr);
        state.setProperty("mixLocked", mixLocked_, nullptr);
        state.setProperty("poleBUnityTrim", poleBUnityTrim_, nullptr);
        if (slotA_.isValid())
        {
            auto a = slotA_.createCopy();
            a.setProperty("slotName", "A", nullptr);
            state.addChild(a, -1, nullptr);
        }
        if (slotB_.isValid())
        {
            auto b = slotB_.createCopy();
            b.setProperty("slotName", "B", nullptr);
            state.addChild(b, -1, nullptr);
        }
        state.addChild(midiCcRouter_.createState(), -1, nullptr);
        if (auto xml = state.createXml())
            copyXmlToBinary(*xml, destData);
    }
}

void TenebraeAudioProcessor::setStateInformation(const void* data, int sizeInBytes)
{
    if (auto xml = getXmlFromBinary(data, sizeInBytes))
    {
        auto root = juce::ValueTree::fromXml(*xml);
        if (! root.isValid())
            return;

        if (root.hasProperty("uiScale"))
            uiScale_ = juce::jlimit(85, 150, (int) root.getProperty("uiScale"));
        if (root.hasProperty("tooltips"))
            tooltips_ = (bool) root.getProperty("tooltips");
        if (root.hasProperty("reactiveArtwork"))
            reactiveArtwork_ = (bool) root.getProperty("reactiveArtwork");
        if (root.hasProperty("mixLocked"))
            mixLocked_ = (bool) root.getProperty("mixLocked");
        if (root.hasProperty("poleBUnityTrim"))
        {
            poleBUnityTrim_ = (bool) root.getProperty("poleBUnityTrim");
            engine_.setPoleBUnityTrimEnabled(poleBUnityTrim_);
        }

        juce::ValueTree params = root.createCopy();
        juce::ValueTree ccTree;
        for (int i = params.getNumChildren(); --i >= 0;)
        {
            const auto child = params.getChild(i);
            if (child.hasType("MIDI_CC_MAP"))
            {
                ccTree = child.createCopy();
                params.removeChild(i, nullptr);
            }
            else if (child.hasType(apvts_.state.getType()) && child.hasProperty("slotName"))
            {
                const auto slot = juce::String(child.getProperty("slotName").toString());
                auto copy = child.createCopy();
                copy.removeProperty("slotName", nullptr);
                if (slot == "A")
                    slotA_ = copy;
                else if (slot == "B")
                    slotB_ = copy;
                params.removeChild(i, nullptr);
            }
        }
        if (ccTree.isValid())
            midiCcRouter_.restoreState(ccTree);
        else
            midiCcRouter_.restoreState({});
        for (const auto& prop : { "uiScale", "tooltips", "reactiveArtwork", "mixLocked",
                                  "poleBUnityTrim" })
            params.removeProperty(prop, nullptr);

        apvts_.replaceState(params);
        showingB_ = false;
        loadedSignature_ = presetSignature();
    }
}

} // namespace tenebrae

juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter()
{
    return new tenebrae::TenebraeAudioProcessor();
}
