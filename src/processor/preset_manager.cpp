#include "preset_manager.h"

#include "parameter_registry.h"

#include <BinaryData.h>

#include <cstring>

namespace tenebrae
{
namespace
{
constexpr const char* kUserPrefix = "userPreset::";
} // namespace

PresetManager::PresetManager(juce::AudioProcessorValueTreeState& state,
                             juce::PropertiesFile* properties)
    : apvts(state), props(properties)
{
    load();
}

void PresetManager::load()
{
    presets.clear();

    // Init is always the first, immutable entry. Its values are the registry
    // defaults, so double-click resets land on the saved pre-edit state.
    Preset init;
    init.name = "Init";
    init.factory = true;
    for (const auto& spec : kParamSpecs)
        init.values[juce::String(spec.id)] = spec.defaultValue;
    presets.push_back(std::move(init));

    parseFactory(juce::String::fromUTF8(BinaryData::presets_4b_json,
                                        (int) BinaryData::presets_4b_jsonSize));
    loadUserPresets();
    current = 0;
}

void PresetManager::parseFactory(const juce::String& json)
{
    juce::var root;
    if (juce::JSON::parse(json, root).failed() || ! root.isObject())
        return;

    const auto* presetsVar = root.getProperty("presets", {}).getArray();
    if (presetsVar == nullptr)
        return;

    for (const auto& p : *presetsVar)
    {
        Preset preset;
        preset.factory = true;
        preset.name = p.getProperty("name", {}).toString();
        if (preset.name.isEmpty())
            continue;
        const auto snapshot = p.getProperty("snapshot", {});
        if (auto* obj = snapshot.getDynamicObject())
            for (const auto& prop : obj->getProperties())
                preset.values[prop.name.toString()] = (float) (double) prop.value;
        if (! preset.values.empty())
            presets.push_back(std::move(preset));
    }
}

void PresetManager::loadUserPresets()
{
    if (props == nullptr)
        return;
    const auto keys = props->getAllProperties().getAllKeys();
    for (const auto& key : keys)
    {
        if (! key.startsWith(kUserPrefix))
            continue;
        juce::var parsed;
        if (juce::JSON::parse(props->getValue(key), parsed).failed() || ! parsed.isObject())
            continue;
        Preset preset;
        preset.name = key.substring((int) std::strlen(kUserPrefix));
        preset.factory = false;
        if (preset.name.equalsIgnoreCase("Init"))
            continue;
        if (auto* obj = parsed.getDynamicObject())
            for (const auto& prop : obj->getProperties())
                preset.values[prop.name.toString()] = (float) (double) prop.value;
        if (! preset.values.empty())
            presets.push_back(std::move(preset));
    }
}

juce::StringArray PresetManager::names() const
{
    juce::StringArray out;
    for (const auto& p : presets)
        out.add(p.name);
    return out;
}

juce::String PresetManager::currentName() const
{
    if (current >= 0 && current < (int) presets.size())
        return presets[(size_t) current].name;
    return "Init";
}

void PresetManager::apply(const Preset& preset)
{
    for (const auto& spec : kParamSpecs)
    {
        const auto it = preset.values.find(juce::String(spec.id));
        if (it == preset.values.end())
            continue;
        if (auto* parameter = apvts.getParameter(spec.id))
        {
            const float normalised = parameter->convertTo0to1(it->second);
            parameter->setValueNotifyingHost(juce::jlimit(0.0f, 1.0f, normalised));
        }
    }
}

bool PresetManager::loadIndex(int index, bool preserveMix)
{
    if (index < 0 || index >= (int) presets.size())
        return false;

    const float mix = apvts.getRawParameterValue("SYS_MIX") != nullptr
                          ? apvts.getRawParameterValue("SYS_MIX")->load()
                          : 100.0f;

    apply(presets[(size_t) index]);

    if (preserveMix)
        if (auto* parameter = apvts.getParameter("SYS_MIX"))
            parameter->setValueNotifyingHost(parameter->convertTo0to1(mix));

    current = index;
    apvts.copyState();
    return true;
}

bool PresetManager::loadPrevious(bool preserveMix)
{
    if (presets.empty())
        return false;
    const int next = (current <= 0 ? (int) presets.size() : current) - 1;
    return loadIndex(next, preserveMix);
}

bool PresetManager::loadNext(bool preserveMix)
{
    if (presets.empty())
        return false;
    const int next = (current + 1) % (int) presets.size();
    return loadIndex(next, preserveMix);
}

juce::String PresetManager::serialiseCurrent() const
{
    juce::DynamicObject::Ptr obj = new juce::DynamicObject();
    for (const auto& spec : kParamSpecs)
        if (auto* raw = apvts.getRawParameterValue(spec.id))
            obj->setProperty(spec.id, raw->load());
    return juce::JSON::toString(juce::var(obj.get()));
}

bool PresetManager::saveUserPreset(const juce::String& name)
{
    if (props == nullptr || name.trim().isEmpty())
        return false;

    const auto trimmed = name.trim();
    if (trimmed.equalsIgnoreCase("Init"))
        return false;
    props->setValue(juce::String(kUserPrefix) + trimmed, serialiseCurrent());
    props->saveIfNeeded();

    for (auto& p : presets)
        if (! p.factory && p.name == trimmed)
        {
            juce::var parsed;
            if (! juce::JSON::parse(serialiseCurrent(), parsed).failed())
                if (auto* obj = parsed.getDynamicObject())
                {
                    p.values.clear();
                    for (const auto& prop : obj->getProperties())
                        p.values[prop.name.toString()] = (float) (double) prop.value;
                }
            return true;
        }

    Preset preset;
    preset.name = trimmed;
    preset.factory = false;
    juce::var parsed;
    if (! juce::JSON::parse(serialiseCurrent(), parsed).failed())
        if (auto* obj = parsed.getDynamicObject())
            for (const auto& prop : obj->getProperties())
                preset.values[prop.name.toString()] = (float) (double) prop.value;
    presets.push_back(std::move(preset));
    current = (int) presets.size() - 1;
    return true;
}

bool PresetManager::removeUserPreset(const juce::String& name)
{
    const auto trimmed = name.trim();
    if (trimmed.isEmpty())
        return false;
    for (int i = 0; i < (int) presets.size(); ++i)
    {
        if (presets[(size_t) i].factory || presets[(size_t) i].name != trimmed)
            continue;
        if (props != nullptr)
        {
            props->removeValue(juce::String(kUserPrefix) + trimmed);
            props->saveIfNeeded();
        }
        presets.erase(presets.begin() + i);
        if (current == i)
            current = 0;
        else if (current > i)
            --current;
        return true;
    }
    return false;
}

int PresetManager::firstUserIndex() const noexcept
{
    for (int i = 0; i < (int) presets.size(); ++i)
        if (! presets[(size_t) i].factory)
            return i;
    return (int) presets.size();
}

int PresetManager::factoryPresetCount() const noexcept
{
    int count = 0;
    for (int i = 1; i < (int) presets.size(); ++i)
        if (presets[(size_t) i].factory)
            ++count;
        else
            break;
    return count;
}

bool PresetManager::isUserPreset(int index) const noexcept
{
    return index >= 0 && index < (int) presets.size() && ! presets[(size_t) index].factory;
}

void PresetManager::resetToInit()
{
    loadIndex(0, false);
}

bool PresetManager::valueForParameter(const juce::String& id, float& out) const
{
    if (current < 0 || current >= (int) presets.size())
        return false;
    const auto it = presets[(size_t) current].values.find(id);
    if (it == presets[(size_t) current].values.end())
        return false;
    out = it->second;
    return true;
}
} // namespace tenebrae
