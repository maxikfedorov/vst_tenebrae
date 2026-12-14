// Offline editor renderer + UI self-test for numeric audits (no vision model).
#include <juce_gui_basics/juce_gui_basics.h>

#include "plugin_editor.h"
#include "sprite_mip_cache.h"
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

struct Options
{
    std::string out = "ui_snapshot.png";
    std::string json;
    std::string state;
    std::string presetName;
    float reactive = 0.0f;
    int fuzz = -1;
    int reg = -1;
    int scale = 0;
    int presetIndex = -1;
    std::string readoutId;
    std::string outlineKnob;
    float outlineRadius = 0.0f;
    float outlineThickness = 0.0f;
    std::string abSlot;
    bool fuzzHover = false;
    bool pressed = false;
    bool selfTest = false;
    bool cacheAudit = false;
};

bool writePng(juce::Image& image, const std::string& path)
{
    juce::File file(juce::File::getCurrentWorkingDirectory().getChildFile(juce::String(path)));
    file.deleteFile();
    juce::FileOutputStream stream(file);
    if (! stream.openedOk())
        return false;
    juce::PNGImageFormat png;
    if (! png.writeImageToStream(image, stream))
        return false;
    stream.flush();
    return true;
}

int runSelfTest(tenebrae::TenebraeAudioProcessor& processor)
{
    using namespace tenebrae;
    auto* tight = processor.parameters().getParameter("CORE_TIGHT");
    auto* mix = processor.parameters().getParameter("SYS_MIX");
    const float defaultTight = tight != nullptr ? tight->convertFrom0to1(tight->getValue()) : 0.0f;

    // 1 gesture = 1 undo step, through the same ParameterAttachment path the
    // custom knobs use.
    juce::ParameterAttachment attachment(*tight, [](float) {}, &processor.undoManager());
    attachment.beginGesture();
    attachment.setValueAsPartOfGesture(73.0f);
    attachment.endGesture();
    juce::MessageManager::getInstance()->runDispatchLoopUntil(700);
    const float afterSet = tight->convertFrom0to1(tight->getValue());
    processor.undoManager().undo();
    juce::MessageManager::getInstance()->runDispatchLoopUntil(700);
    const float afterUndo = tight->convertFrom0to1(tight->getValue());
    processor.undoManager().redo();
    juce::MessageManager::getInstance()->runDispatchLoopUntil(700);
    const float afterRedo = tight->convertFrom0to1(tight->getValue());
    const bool undoOk = std::abs(afterSet - 73.0f) < 0.01f
                        && std::abs(afterUndo - defaultTight) < 0.01f
                        && std::abs(afterRedo - 73.0f) < 0.01f;

    // A/B round trip.
    const float savedA = tight->convertFrom0to1(tight->getValue());
    processor.toggleAB();  // shows B
    const float bValue = tight->convertFrom0to1(tight->getValue());
    processor.toggleAB();  // shows A again
    const float backA = tight->convertFrom0to1(tight->getValue());
    const bool abOk = std::abs(bValue - defaultTight) < 0.01f
                      && std::abs(backA - savedA) < 0.01f;

    // Mix lock survives a factory preset change.
    processor.setMixLocked(true);
    mix->setValueNotifyingHost(mix->convertTo0to1(42.0f));
    const bool presetOk = processor.loadPreset(0);
    const float lockedMix = mix->convertFrom0to1(mix->getValue());
    const bool mixOk = presetOk && std::abs(lockedMix - 42.0f) < 0.01f;

    // Factory preset contract + immutable Init entry + preset-value lookup.
    const int presetCount = processor.presets().count();
    const auto presetNames = processor.presets().names();
    const bool initFirst = presetCount >= 15 && ! presetNames.isEmpty()
                           && presetNames[0] == "Init";
    const bool presetsOk = presetCount >= 15 && initFirst;

    processor.loadPreset(2);
    float storedTight = 0.0f;
    const bool hasStoredTight = processor.presets().valueForParameter("CORE_TIGHT", storedTight);
    const float currentTight = tight->convertFrom0to1(tight->getValue());
    const bool presetValueOk = hasStoredTight && std::abs(currentTight - storedTight) < 0.01f;

    // 4B-fix: reactive skull wake-up. Feed silence -> the 60 FPS artwork timer
    // sleeps; feed a loud block -> the Top Bar's 20 Hz meter tick must restart
    // it without touching any parameter.
    auto feed = [&processor](float amplitude)
    {
        juce::AudioBuffer<float> buffer(2, 512);
        for (int ch = 0; ch < buffer.getNumChannels(); ++ch)
            for (int i = 0; i < buffer.getNumSamples(); ++i)
                buffer.setSample(ch, i, amplitude * std::sin(
                    juce::MathConstants<float>::twoPi * 1000.0f * (float) i / 48000.0f));
        juce::MidiBuffer midi;
        processor.processBlock(buffer, midi);
    };

    feed(0.0f);
    juce::MessageManager::getInstance()->runDispatchLoopUntil(260);
    std::unique_ptr<juce::AudioProcessorEditor> editor(processor.createEditor());
    auto* ten = dynamic_cast<TenebraeAudioProcessorEditor*>(editor.get());
    juce::MessageManager::getInstance()->runDispatchLoopUntil(360);
    const bool slept = ten != nullptr && ! ten->isArtworkAnimationActive();

    feed(0.80f);
    const float reactiveLevel = processor.getReactiveLevel();
    juce::MessageManager::getInstance()->runDispatchLoopUntil(240);
    const bool woke = ten != nullptr && ten->isArtworkAnimationActive();
    const bool skullWakeOk = slept && reactiveLevel > 1.0e-4f && woke;
    editor.reset();

    const bool pass = undoOk && abOk && mixOk && presetsOk && presetValueOk && skullWakeOk;
    std::cout << "{\"tool\":\"tenebrae_ui_snapshot\",\"mode\":\"self-test\","
              << "\"undo_redo\":" << (undoOk ? "true" : "false") << ","
              << "\"ab_round_trip\":" << (abOk ? "true" : "false") << ","
              << "\"mix_lock\":" << (mixOk ? "true" : "false") << ","
              << "\"skull_wakeup\":" << (skullWakeOk ? "true" : "false") << ","
              << "\"init_preset\":" << (initFirst ? "true" : "false") << ","
              << "\"preset_value_reset\":" << (presetValueOk ? "true" : "false") << ","
              << "\"timer_slept\":" << (slept ? "true" : "false") << ","
              << "\"timer_woke\":" << (woke ? "true" : "false") << ","
              << "\"reactive_level\":" << reactiveLevel << ","
              << "\"preset_count\":" << presetCount << ","
              << "\"after_set\":" << afterSet << ","
              << "\"after_undo\":" << afterUndo << ","
              << "\"after_redo\":" << afterRedo << ","
              << "\"default_tight\":" << defaultTight << ","
              << "\"pass\":" << (pass ? "true" : "false") << "}" << std::endl;
    return pass ? 0 : 1;
}
} // namespace

int main(int argc, char** argv)
{
    Options opt;
    for (int i = 1; i < argc; ++i)
    {
        const std::string a = argv[i];
        auto next = [&](std::string& target)
        {
            if (i + 1 < argc)
                target = argv[++i];
        };
        if (a == "--out") next(opt.out);
        else if (a == "--json") next(opt.json);
        else if (a == "--state") next(opt.state);
        else if (a == "--preset-name") next(opt.presetName);
        else if (a == "--reactive" && i + 1 < argc) opt.reactive = std::stof(argv[++i]);
        else if (a == "--fuzz" && i + 1 < argc) opt.fuzz = std::stoi(argv[++i]);
        else if (a == "--register" && i + 1 < argc) opt.reg = std::stoi(argv[++i]);
        else if (a == "--scale" && i + 1 < argc) opt.scale = std::stoi(argv[++i]);
        else if (a == "--preset-index" && i + 1 < argc) opt.presetIndex = std::stoi(argv[++i]);
        else if (a == "--readout") next(opt.readoutId);
        else if (a == "--outline-knob") next(opt.outlineKnob);
        else if (a == "--outline-radius" && i + 1 < argc) opt.outlineRadius = std::stof(argv[++i]);
        else if (a == "--outline-thickness" && i + 1 < argc) opt.outlineThickness = std::stof(argv[++i]);
        else if (a == "--ab") next(opt.abSlot);
        else if (a == "--fuzz-hover") opt.fuzzHover = true;
        else if (a == "--pressed") opt.pressed = true;
        else if (a == "--self-test") opt.selfTest = true;
        else if (a == "--cache-audit") opt.cacheAudit = true;
        else if (a == "--help" || a == "-h")
        {
            std::cout << "tenebrae_ui_snapshot [--out file.png] [--json file.json] "
                         "[--state v1|boil|eclipse|skull_peak] [--reactive 0..1] "
                         "[--fuzz 0..2] [--register 0..2] [--scale 85..150] "
                         "[--preset-index N] [--preset-name NAME] [--readout ID] "
                         "[--outline-knob ID --outline-radius 1.03..1.15 --outline-thickness 1.0..2.0] "
                         "[--ab A|B] [--fuzz-hover] [--pressed] [--self-test]" << std::endl;
            return 0;
        }
    }

    juce::ScopedJuceInitialiser_GUI juceInit;
    tenebrae::TenebraeAudioProcessor processor;
    processor.prepareToPlay(48000.0, 512);

    if (opt.selfTest)
        return runSelfTest(processor);

    if (opt.cacheAudit)
    {
        tenebrae::SpriteMipCache cache;
        cache.loadAll();
        std::cout << "{\"tool\":\"tenebrae_ui_snapshot\",\"mode\":\"cache-audit\",\"assets\":{";
        bool first = true;
        for (const char* name : { "pedal_body.png", "pedal_boil.jpg", "pedal_eclipse.jpg",
                                  "pedal_skull.jpg", "knob_tenebrae.png" })
        {
            auto img = cache.get(name, 645.0f, 1.0f, 2.0f);
            double sum = 0.0;
            int n = 0;
            if (img.isValid())
            {
                juce::Image::BitmapData bd(img, juce::Image::BitmapData::readOnly);
                for (int y = 0; y < img.getHeight(); y += 4)
                    for (int x = 0; x < img.getWidth(); x += 4)
                    {
                        const auto c = bd.getPixelColour(x, y);
                        if (c.getAlpha() > 8)
                        {
                            sum += 255.0 * (0.2126 * c.getFloatRed() + 0.7152 * c.getFloatGreen()
                                            + 0.0722 * c.getFloatBlue());
                            ++n;
                        }
                    }
            }
            if (! first) std::cout << ",";
            first = false;
            std::cout << "\"" << name << "\":{\"valid\":" << (img.isValid() ? "true" : "false")
                      << ",\"mean\":" << (n > 0 ? sum / n : 0.0) << ",\"w\":" << img.getWidth()
                      << ",\"h\":" << img.getHeight() << "}";
        }
        std::cout << "}}" << std::endl;
        return 0;
    }

    if (opt.presetIndex >= 0)
        processor.loadPreset(opt.presetIndex);

    std::unique_ptr<juce::AudioProcessorEditor> editor(processor.createEditor());
    auto* ten = dynamic_cast<tenebrae::TenebraeAudioProcessorEditor*>(editor.get());
    if (editor == nullptr || ten == nullptr)
    {
        std::cerr << "editor creation failed" << std::endl;
        return 2;
    }

    if (opt.scale > 0)
        ten->setEditorScalePercent(opt.scale);
    else
        ten->setEditorScalePercent(100);
    if (opt.fuzz >= 0)
        ten->setSnapshotFuzz(opt.fuzz);
    if (opt.reg >= 0)
        ten->setSnapshotRegister(opt.reg);
    if (opt.pressed)
        ten->setSnapshotFootswitchPressed(true);
    if (! opt.readoutId.empty())
        ten->setSnapshotKnobReadout(juce::String(opt.readoutId));
    if (! opt.outlineKnob.empty() && opt.outlineRadius > 0.0f)
        ten->setSnapshotKnobOutline(juce::String(opt.outlineKnob), opt.outlineRadius,
                                    opt.outlineThickness > 0.0f ? opt.outlineThickness : 1.5f);
    if (opt.fuzzHover)
        ten->setSnapshotFuzzHover(true);
    if (! opt.abSlot.empty())
        ten->setSnapshotAB(juce::String(opt.abSlot).toLowerCase() == "b");
    if (! opt.state.empty())
        ten->setSnapshotState(juce::String(opt.state), opt.reactive);
    if (! opt.presetName.empty())
        ten->setSnapshotPresetName(juce::String(opt.presetName));
    ten->setSnapshotMeters(-18.0f, -12.0f);

    const int W = editor->getWidth();
    const int H = editor->getHeight();
    juce::Image image(juce::Image::RGB, W, H, true);
    {
        juce::Graphics g(image);
        editor->paintEntireComponent(g, true);
    }

    if (! writePng(image, opt.out))
    {
        std::cerr << "PNG write failed" << std::endl;
        return 2;
    }

    double sum = 0.0, sumSq = 0.0, minLum = 255.0, maxLum = 0.0;
    for (int y = 0; y < H; ++y)
        for (int x = 0; x < W; ++x)
        {
            const auto c = image.getPixelAt(x, y);
            const double lum = 255.0 * (0.2126 * c.getFloatRed() + 0.7152 * c.getFloatGreen()
                                         + 0.0722 * c.getFloatBlue());
            sum += lum;
            sumSq += lum * lum;
            minLum = std::min(minLum, lum);
            maxLum = std::max(maxLum, lum);
        }
    const double pixels = (double) W * (double) H;
    const double mean = sum / pixels;
    const double stddev = std::sqrt(std::max(0.0, sumSq / pixels - mean * mean));

    const std::string result = [&]()
    {
        std::string r = "{";
        r += "\"tool\":\"tenebrae_ui_snapshot\",";
        r += "\"width\":" + std::to_string(W) + ",\"height\":" + std::to_string(H) + ",";
        r += "\"scale\":" + std::to_string(opt.scale > 0 ? opt.scale : 100) + ",";
        r += "\"state\":\"" + jsonEscape(opt.state) + "\",";
        r += "\"editor_state\":\"" + jsonEscape(ten->currentArtState().toStdString()) + "\",";
        r += "\"resizable\":" + std::string(editor->isResizable() ? "true" : "false") + ",";
        r += "\"pixel_mean\":" + std::to_string(mean) + ",";
        r += "\"pixel_std\":" + std::to_string(stddev) + ",";
        r += "\"min_luminance\":" + std::to_string(minLum) + ",";
        r += "\"max_luminance\":" + std::to_string(maxLum) + ",";
        r += "\"title\":\"" + jsonEscape(editor->getName().toStdString()) + "\",";
        r += "\"status_utf8\":\"" + jsonEscape("TENEBRAE v0.4.0 \xc2\xb7 Live UI \xc2\xb7 48 APVTS") + "\",";
        r += "\"fonts\":[\"EBGaramond12-Bold\",\"UISans-Regular\",\"UISans-Bold\"],";
        const auto rb = ten->readoutBoundsForSnapshot();
        r += "\"readout\":{\"visible\":" + std::string(ten->readoutVisibleForSnapshot() ? "true" : "false")
             + ",\"text\":\"" + jsonEscape(ten->readoutTextForSnapshot().toStdString()) + "\","
             + "\"bounds\":[" + std::to_string(rb.getX()) + "," + std::to_string(rb.getY()) + ","
             + std::to_string(rb.getWidth()) + "," + std::to_string(rb.getHeight()) + "]},";
        r += "\"ab_slot\":\"" + jsonEscape(opt.abSlot) + "\",";
        r += "\"pass\":";
        r += (stddev > 5.0 && W >= 800 && H >= 600) ? "true" : "false";
        r += "}";
        return r;
    }();

    std::cout << result << std::endl;
    if (! opt.json.empty())
        std::ofstream(opt.json) << result;
    return (stddev > 5.0) ? 0 : 1;
}
