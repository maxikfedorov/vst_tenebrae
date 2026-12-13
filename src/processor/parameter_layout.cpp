#include "parameter_layout.h"

#include "parameter_registry.h"

#include <cmath>

namespace tenebrae
{
namespace
{
juce::StringArray splitLabels(const char* labels)
{
    juce::StringArray result;
    result.addTokens(juce::String(labels), "|", "");
    return result;
}
} // namespace

juce::AudioProcessorValueTreeState::ParameterLayout createParameterLayout()
{
    juce::AudioProcessorValueTreeState::ParameterLayout layout;
    for (const auto& spec : kParamSpecs)
    {
        const juce::ParameterID id(spec.id, 1);
        const juce::String name(spec.id);
        switch (spec.type)
        {
            case ParamType::Float:
            {
                juce::NormalisableRange<float> range(spec.minValue, spec.maxValue);
                if (spec.logarithmic && spec.minValue > 0.0f && spec.maxValue > spec.minValue)
                    range.setSkewForCentre(std::sqrt(spec.minValue * spec.maxValue));
                layout.add(std::make_unique<juce::AudioParameterFloat>(id, name, range, spec.defaultValue));
                break;
            }
            case ParamType::Choice:
            {
                layout.add(std::make_unique<juce::AudioParameterChoice>(
                    id, name, splitLabels(spec.choiceLabels), static_cast<int>(spec.defaultValue)));
                break;
            }
            case ParamType::Bool:
            {
                layout.add(std::make_unique<juce::AudioParameterBool>(id, name, spec.defaultValue >= 0.5f));
                break;
            }
        }
    }
    return layout;
}

} // namespace tenebrae
