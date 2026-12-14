#pragma once

#include <juce_audio_processors/juce_audio_processors.h>

#include "parameter_registry.h"

#include <array>
#include <atomic>
#include <functional>

namespace tenebrae
{
/** Real-time-safe MIDI CC -> APVTS parameter router.

    Audio thread (processBlock) only touches lock-free atomics and the flat
    ParameterSnapshot. Parameter notifications/automation are deferred to the
    message thread through AsyncUpdater, so setValueNotifyingHost() is never
    called on the audio thread. The CC map lives in a non-APVTS ValueTree
    ("MIDI_CC_MAP") inside the plugin state, keeping the 48-ID registry intact.
*/
class MidiCcRouter : private juce::AsyncUpdater
{
public:
    explicit MidiCcRouter(juce::AudioProcessorValueTreeState& state);
    ~MidiCcRouter() override;

    /** Called from processBlock. No allocation, no locks, no juce::String. */
    void process(const juce::MidiBuffer& midi, int midiChannel,
                 ParameterSnapshot& snapshot) noexcept;

    // Message-thread API -----------------------------------------------------
    void armLearn(int paramIndex) noexcept;
    void armLearnForId(const juce::String& paramId);
    void cancelLearn() noexcept;
    bool isLearning(int paramIndex) const noexcept;
    int getLearnParamIndex() const noexcept { return learnTarget.load(std::memory_order_relaxed); }

    void clearParam(int paramIndex);
    void clearAll();
    /** Test / restore helper: bind a CC (0..127) to a parameter ID. */
    bool setMapping(const juce::String& paramId, int cc);
    /** Test helper: apply a normalized value immediately to the APVTS. */
    void flushPendingToApvts();

    int getParamIndexForId(const juce::String& paramId) const noexcept;
    juce::String getParamIdForIndex(int index) const;
    int getCcForParam(int paramIndex) const noexcept;
    int getParamForCc(int cc) const noexcept;
    int getMappedCount() const noexcept;
    juce::uint32 getRevision() const noexcept { return revision.load(std::memory_order_acquire); }
    int getLastLearnedCc() const noexcept { return lastLearnedCc.load(std::memory_order_relaxed); }

    juce::ValueTree createState() const;
    void restoreState(const juce::ValueTree& tree);

    /** Message thread notification hook for UI refresh. */
    std::function<void()> onChanged;

private:
    void handleAsyncUpdate() override;
    void notifyChanged();
    float denormaliseForSnapshot(int paramIndex, float norm) const noexcept;

    juce::AudioProcessorValueTreeState& apvts;
    std::array<juce::AudioProcessorParameter*, static_cast<size_t>(kParamCount)> params {};
    std::array<std::atomic<int>, 128> ccToParam;
    std::atomic<int> learnTarget { -1 };
    std::atomic<int> lastLearnedCc { -1 };
    std::atomic<juce::uint32> revision { 0 };
    juce::uint32 lastNotifiedRevision = 0;
    std::array<std::atomic<float>, static_cast<size_t>(kParamCount)> pendingCcNorm;
    std::array<std::atomic<bool>, static_cast<size_t>(kParamCount)> pendingCcDirty;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(MidiCcRouter)
};
} // namespace tenebrae
