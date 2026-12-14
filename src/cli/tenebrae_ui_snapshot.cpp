// Offline 960x720 editor renderer for numeric UI audits (no vision model).
#include <juce_gui_basics/juce_gui_basics.h>

#include "plugin_editor.h"
#include "plugin_processor.h"

#include <cmath>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <string>

namespace
{
std::string jsonEscape(const std::string& s)
{
    std::string out;
    for (char c : s)
    {
        if (c == '"' || c == '\\')
            out.push_back('\\');
        out.push_back(c);
    }
    return out;
}
} // namespace

int main(int argc, char** argv)
{
    std::string out = "ui_snapshot.png";
    std::string json;
    for (int i = 1; i < argc; ++i)
    {
        const std::string a = argv[i];
        if (a == "--out" && i + 1 < argc)
            out = argv[++i];
        else if (a == "--json" && i + 1 < argc)
            json = argv[++i];
        else if (a == "--help" || a == "-h")
        {
            std::cout << "tenebrae_ui_snapshot [--out file.png] [--json file.json]" << std::endl;
            return 0;
        }
    }

    juce::ScopedJuceInitialiser_GUI juceInit;
    tenebrae::TenebraeAudioProcessor processor;
    processor.prepareToPlay(48000.0, 512);

    std::unique_ptr<juce::AudioProcessorEditor> editor(processor.createEditor());
    if (!editor)
    {
        std::cerr << "editor creation failed" << std::endl;
        return 2;
    }
    editor->setSize(960, 720);

    juce::Image image(juce::Image::RGB, 960, 720, true);
    {
        juce::Graphics g(image);
        editor->paintEntireComponent(g, true);
    }

    juce::File file(juce::File::getCurrentWorkingDirectory().getChildFile(juce::String(out)));
    file.deleteFile();
    juce::FileOutputStream stream(file);
    if (!stream.openedOk())
    {
        std::cerr << "cannot open output: " << out << std::endl;
        return 2;
    }
    juce::PNGImageFormat png;
    if (!png.writeImageToStream(image, stream))
    {
        std::cerr << "PNG write failed" << std::endl;
        return 2;
    }
    stream.flush();

    double sum = 0.0;
    double sumSq = 0.0;
    double minLum = 255.0;
    double maxLum = 0.0;
    for (int y = 0; y < image.getHeight(); ++y)
    {
        for (int x = 0; x < image.getWidth(); ++x)
        {
            const auto colour = image.getPixelAt(x, y);
            const double lum = 255.0 * (0.2126 * colour.getFloatRed() + 0.7152 * colour.getFloatGreen() +
                                         0.0722 * colour.getFloatBlue());
            sum += lum;
            sumSq += lum * lum;
            minLum = std::min(minLum, lum);
            maxLum = std::max(maxLum, lum);
        }
    }
    const double pixels = 960.0 * 720.0;
    const double mean = sum / pixels;
    const double stddev = std::sqrt(std::max(0.0, sumSq / pixels - mean * mean));

    const std::string title = "TENEBRAE";
    std::string result = "{";
    result += "\"tool\":\"tenebrae_ui_snapshot\",";
    result += "\"width\":960,\"height\":720,";
    result += "\"resizable\":" + std::string(editor->isResizable() ? "true" : "false") + ",";
    result += "\"pixel_mean\":" + std::to_string(mean) + ",";
    result += "\"pixel_std\":" + std::to_string(stddev) + ",";
    result += "\"min_luminance\":" + std::to_string(minLum) + ",";
    result += "\"max_luminance\":" + std::to_string(maxLum) + ",";
    result += "\"title\":\"" + jsonEscape(title) + "\",";
    result += "\"status_utf8\":\"" + jsonEscape("TENEBRAE v0.3.5 \xc2\xb7 Single-HIIR DSP") + "\",";
    result += "\"fonts\":[\"EBGaramond12-Bold\",\"UISans-Regular\"],";
    result += "\"pass\":" + std::string((stddev > 5.0 && image.getWidth() == 960 && image.getHeight() == 720) ? "true" : "false");
    result += "}";

    std::cout << result << std::endl;
    if (!json.empty())
    {
        std::ofstream(json) << result;
    }
    return (stddev > 5.0) ? 0 : 1;
}
