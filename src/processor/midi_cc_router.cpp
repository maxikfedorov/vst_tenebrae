#include "midi_cc_router.h"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace tenebrae
{
MidiCcRouter::MidiCcRouter(juce::AudioProcessorValueTreeState& state)
    : apvts(state)
{
    for (auto& slot : ccToParam)
        slot.store(-1, std::memory_order_relaxed);
    for (auto& v : pendingCcNorm)
        v.store(0.0f, std::memory_order_relaxed);
    for (auto& d : pendingCcDirty)
        d.store(false, std::memory_order_relaxed);
    for (size_t i = 0; i < static_cast<size_t>(kParamCount); ++i)
        params[i] = apvts.getParameter(kParamSpecs[i].id);
}

MidiCcRouter::~MidiCcRouter()
{
    cancelPendingUpdate();
}

float MidiCcRouter::denormaliseForSnapshot(int paramIndex, float norm) const noexcept
{
    if (paramIndex < 0 || paramIndex >= static_cast<int>(kParamCount))
        return 0.0f;
    const auto& spec = kParamSpecs[(size_t) paramIndex];
    norm = juce::jlimit(0.0f, 1.0f, norm);
    switch (spec.type)
    {
        case ParamType::Float:
        {
            if (spec.logarithmic && spec.minValue > 0.0f && spec.maxValue > spec.minValue)
            {
                const float centre = std::sqrt(spec.minValue * spec.maxValue);
                const float prop = (centre - spec.minValue) / (spec.maxValue - spec.minValue);
                if (prop > 0.0f && prop < 1.0f)
                {
                    const float skew = std::log(0.5f) / std::log(prop);
                    return spec.minValue + (spec.maxValue - spec.minValue)
                               * std::pow(norm, 1.0f / skew);
                }
            }
            return spec.minValue + norm * (spec.maxValue - spec.minValue);
        }
        case ParamType::Choice:
        {
            const int steps = juce::roundToInt(spec.maxValue);
            return (float) juce::jlimit(0, juce::jmax(0, steps), juce::roundToInt(norm * (float) steps));
        }
        case ParamType::Bool:
            return norm >= 0.5f ? 1.0f : 0.0f;
    }
    return norm;
}

void MidiCcRouter::process(const juce::MidiBuffer& midi, int midiChannel,
                           ParameterSnapshot& snapshot) noexcept
{
    for (const auto meta : midi)
    {
        const auto msg = meta.getMessage();
        if (! msg.isController())
            continue;
        const int ch = msg.getChannel();
        if (midiChannel != 0 && ch != midiChannel)
            continue;
        const int cc = msg.getControllerNumber();
        const int value = msg.getControllerValue();
        if (cc < 0 || cc > 127)
            continue;

        const int learning = learnTarget.load(std::memory_order_relaxed);
        if (learning >= 0 && learning < static_cast<int>(kParamCount))
        {
            ccToParam[(size_t) cc].store(learning, std::memory_order_relaxed);
            lastLearnedCc.store(cc, std::memory_order_relaxed);
            learnTarget.store(-1, std::memory_order_relaxed);
            revision.fetch_add(1, std::memory_order_release);
            triggerAsyncUpdate();
            continue;
        }

        const int paramIndex = ccToParam[(size_t) cc].load(std::memory_order_relaxed);
        if (paramIndex < 0 || paramIndex >= static_cast<int>(kParamCount))
            continue;

        const float norm = juce::jlimit(0.0f, 1.0f, (float) value / 127.0f);
        pendingCcNorm[(size_t) paramIndex].store(norm, std::memory_order_relaxed);
        pendingCcDirty[(size_t) paramIndex].store(true, std::memory_order_release);
        snapshot.values[(size_t) paramIndex] = denormaliseForSnapshot(paramIndex, norm);
        triggerAsyncUpdate();
    }
}

void MidiCcRouter::handleAsyncUpdate()
{
    bool changed = false;
    for (size_t i = 0; i < static_cast<size_t>(kParamCount); ++i)
    {
        if (! pendingCcDirty[i].exchange(false, std::memory_order_acq_rel))
            continue;
        const float norm = pendingCcNorm[i].load(std::memory_order_relaxed);
        if (params[i] != nullptr)
            params[i]->setValueNotifyingHost(juce::jlimit(0.0f, 1.0f, norm));
        changed = true;
    }
    // Binding changes also arrive here after the audio thread learned a CC.
    if (changed || lastNotifiedRevision != revision.load(std::memory_order_acquire))
    {
        lastNotifiedRevision = revision.load(std::memory_order_acquire);
        notifyChanged();
    }
}

void MidiCcRouter::notifyChanged()
{
    if (onChanged)
        onChanged();
}

void MidiCcRouter::armLearn(int paramIndex) noexcept
{
    const int target = (paramIndex >= 0 && paramIndex < static_cast<int>(kParamCount))
                           ? paramIndex : -1;
    learnTarget.store(target, std::memory_order_relaxed);
    revision.fetch_add(1, std::memory_order_release);
    lastNotifiedRevision = revision.load(std::memory_order_acquire);
}

void MidiCcRouter::armLearnForId(const juce::String& paramId)
{
    armLearn(getParamIndexForId(paramId));
    notifyChanged();
}

void MidiCcRouter::cancelLearn() noexcept
{
    if (learnTarget.exchange(-1, std::memory_order_relaxed) >= 0)
    {
        revision.fetch_add(1, std::memory_order_release);
        lastNotifiedRevision = revision.load(std::memory_order_acquire);
    }
}

bool MidiCcRouter::isLearning(int paramIndex) const noexcept
{
    return paramIndex >= 0 && learnTarget.load(std::memory_order_relaxed) == paramIndex;
}

int MidiCcRouter::getParamIndexForId(const juce::String& paramId) const noexcept
{
    const char* raw = paramId.toRawUTF8();
    for (size_t i = 0; i < static_cast<size_t>(kParamCount); ++i)
        if (std::strcmp(kParamSpecs[i].id, raw) == 0)
            return (int) i;
    return -1;
}

juce::String MidiCcRouter::getParamIdForIndex(int index) const
{
    if (index < 0 || index >= static_cast<int>(kParamCount))
        return {};
    return juce::String(kParamSpecs[(size_t) index].id);
}

int MidiCcRouter::getCcForParam(int paramIndex) const noexcept
{
    if (paramIndex < 0)
        return -1;
    for (int cc = 0; cc < 128; ++cc)
        if (ccToParam[(size_t) cc].load(std::memory_order_relaxed) == paramIndex)
            return cc;
    return -1;
}

int MidiCcRouter::getParamForCc(int cc) const noexcept
{
    if (cc < 0 || cc > 127)
        return -1;
    return ccToParam[(size_t) cc].load(std::memory_order_relaxed);
}

int MidiCcRouter::getMappedCount() const noexcept
{
    int count = 0;
    for (const auto& slot : ccToParam)
        if (slot.load(std::memory_order_relaxed) >= 0)
            ++count;
    return count;
}

void MidiCcRouter::clearParam(int paramIndex)
{
    if (paramIndex < 0)
        return;
    for (auto& slot : ccToParam)
    {
        int expected = paramIndex;
        slot.compare_exchange_strong(expected, -1, std::memory_order_relaxed);
    }
    revision.fetch_add(1, std::memory_order_release);
    lastNotifiedRevision = revision.load(std::memory_order_acquire);
    notifyChanged();
}

void MidiCcRouter::clearAll()
{
    for (auto& slot : ccToParam)
        slot.store(-1, std::memory_order_relaxed);
    learnTarget.store(-1, std::memory_order_relaxed);
    revision.fetch_add(1, std::memory_order_release);
    lastNotifiedRevision = revision.load(std::memory_order_acquire);
    notifyChanged();
}

bool MidiCcRouter::setMapping(const juce::String& paramId, int cc)
{
    if (cc < 0 || cc > 127)
        return false;
    const int index = getParamIndexForId(paramId);
    if (index < 0)
        return false;
    ccToParam[(size_t) cc].store(index, std::memory_order_relaxed);
    revision.fetch_add(1, std::memory_order_release);
    lastNotifiedRevision = revision.load(std::memory_order_acquire);
    notifyChanged();
    return true;
}

void MidiCcRouter::flushPendingToApvts()
{
    handleAsyncUpdate();
}

juce::ValueTree MidiCcRouter::createState() const
{
    juce::ValueTree tree("MIDI_CC_MAP");
    for (int cc = 0; cc < 128; ++cc)
    {
        const int index = ccToParam[(size_t) cc].load(std::memory_order_relaxed);
        if (index < 0 || index >= static_cast<int>(kParamCount))
            continue;
        juce::ValueTree entry("CC");
        entry.setProperty("number", cc, nullptr);
        entry.setProperty("param", juce::String(kParamSpecs[(size_t) index].id), nullptr);
        tree.appendChild(entry, nullptr);
    }
    return tree;
}

void MidiCcRouter::restoreState(const juce::ValueTree& tree)
{
    for (auto& slot : ccToParam)
        slot.store(-1, std::memory_order_relaxed);
    learnTarget.store(-1, std::memory_order_relaxed);

    if (tree.isValid() && tree.hasType("MIDI_CC_MAP"))
    {
        for (int i = 0; i < tree.getNumChildren(); ++i)
        {
            const auto child = tree.getChild(i);
            if (! child.hasType("CC"))
                continue;
            const int cc = (int) child.getProperty("number", -1);
            const auto id = child.getProperty("param").toString();
            const int index = getParamIndexForId(id);
            if (cc >= 0 && cc < 128 && index >= 0)
                ccToParam[(size_t) cc].store(index, std::memory_order_relaxed);
        }
    }
    revision.fetch_add(1, std::memory_order_release);
    lastNotifiedRevision = revision.load(std::memory_order_acquire);
    notifyChanged();
}
} // namespace tenebrae
