#include "plugin_processor.h"

#include "parameter_layout.h"
#include "plugin_editor.h"

namespace tenebrae
{

TenebraeAudioProcessor::TenebraeAudioProcessor()
    : juce::AudioProcessor(BusesProperties()
                               .withInput("Input", juce::AudioChannelSet::stereo(), true)
                               .withOutput("Output", juce::AudioChannelSet::stereo(), true))
    , apvts_(*this, &undoManager_, "TENEBRAE", createParameterLayout())
{
    for (std::size_t i = 0; i < kParamCount; ++i)
        rawParameters_[i] = apvts_.getRawParameterValue(kParamSpecs[i].id);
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
    juce::ignoreUnused(midiMessages);

    const int totalIn = getTotalNumInputChannels();
    const int totalOut = getTotalNumOutputChannels();
    for (int ch = totalIn; ch < totalOut; ++ch)
        buffer.clear(ch, 0, buffer.getNumSamples());

    for (std::size_t i = 0; i < kParamCount; ++i)
    {
        if (rawParameters_[i] != nullptr)
            snapshot_.values[i] = rawParameters_[i]->load(std::memory_order_relaxed);
    }

    engine_.process(buffer.getArrayOfReadPointers(), buffer.getArrayOfWritePointers(), buffer.getNumChannels(),
                    buffer.getNumSamples(), snapshot_);
}

juce::AudioProcessorEditor* TenebraeAudioProcessor::createEditor()
{
    return new TenebraeAudioProcessorEditor(*this);
}

void TenebraeAudioProcessor::getStateInformation(juce::MemoryBlock& destData)
{
    auto state = apvts_.copyState();
    if (state.isValid())
    {
        if (auto xml = state.createXml())
            copyXmlToBinary(*xml, destData);
    }
}

void TenebraeAudioProcessor::setStateInformation(const void* data, int sizeInBytes)
{
    if (auto xml = getXmlFromBinary(data, sizeInBytes))
    {
        auto state = juce::ValueTree::fromXml(*xml);
        if (state.isValid())
            apvts_.replaceState(state);
    }
}

} // namespace tenebrae

// VST3 / Standalone entry point.
juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter()
{
    return new tenebrae::TenebraeAudioProcessor();
}
