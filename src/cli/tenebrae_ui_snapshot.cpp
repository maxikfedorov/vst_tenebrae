// Offline editor renderer + UI self-test for numeric audits (no vision model).
#include <juce_gui_basics/juce_gui_basics.h>

#include "plugin_editor.h"
#include "sprite_mip_cache.h"
#include "plugin_processor.h"
#include "midi_cc_router.h"
#include "parameter_registry.h"
#include "adv_controls.h"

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
    int drawerTab = -1;
    int drawerFuzzMode = -1;
    int boilOn = -1;
    int clankOn = -1;
    int trimOn = -1;
    bool fuzzHover = false;
    bool pressed = false;
    bool about = false;
    bool brainMock = false;
    bool midiSelfTest = false;
    bool midiMock = false;
    bool selfTest = false;
    bool cacheAudit = false;
};

struct MidiTestResult
{
    bool learn = false;
    bool snapshotUpdate = false;
    bool apvtsUpdate = false;
    bool stateRoundtrip = false;
    bool channelFilter = false;
    bool params48 = false;
    int ccForTight = -1;
    float snapshotValue = 0.0f;
    float apvtsValue = 0.0f;
    bool pass() const
    {
        return learn && snapshotUpdate && apvtsUpdate && stateRoundtrip
               && channelFilter && params48;
    }
};

MidiTestResult runMidiSelfTest(tenebrae::TenebraeAudioProcessor& processor)
{
    using namespace tenebrae;
    MidiTestResult res;
    auto& router = processor.midiCcRouter();
    auto& apvts = processor.parameters();
    const int idx = findParamIndex("CORE_TIGHT");
    auto* tight = apvts.getParameter("CORE_TIGHT");
    auto* midiCh = apvts.getParameter("SYS_MIDI_CHANNEL");
    if (idx < 0 || tight == nullptr)
        return res;

    router.clearAll();
    tight->setValueNotifyingHost(tight->convertTo0to1(0.0f));
    if (midiCh != nullptr)
        midiCh->setValueNotifyingHost(0.0f);
    juce::MessageManager::getInstance()->runDispatchLoopUntil(140);

    auto send = [&processor](int channel, int cc, int value)
    {
        juce::AudioBuffer<float> buffer(2, 64);
        buffer.clear();
        juce::MidiBuffer midi;
        midi.addEvent(juce::MidiMessage::controllerEvent(channel, cc, value), 0);
        processor.processBlock(buffer, midi);
    };

    router.armLearnForId("CORE_TIGHT");
    send(1, 20, 100);
    res.ccForTight = router.getCcForParam(idx);
    res.learn = res.ccForTight == 20 && ! router.isLearning(idx);

    send(1, 20, 127);
    res.snapshotValue = processor.snapshotValueForTest(idx);
    res.snapshotUpdate = std::abs(res.snapshotValue - 100.0f) < 0.05f;

    juce::MessageManager::getInstance()->runDispatchLoopUntil(180);
    res.apvtsValue = tight->convertFrom0to1(tight->getValue());
    res.apvtsUpdate = std::abs(res.apvtsValue - 100.0f) < 0.05f;

    res.params48 = apvts.processor.getParameters().size() == 48;

    // Channel filter: SYS_MIDI_CHANNEL = 2 (normalized 2/16 = 0.125).
    if (midiCh != nullptr)
        midiCh->setValueNotifyingHost(midiCh->convertTo0to1(2.0f));
    juce::MessageManager::getInstance()->runDispatchLoopUntil(140);
    send(1, 20, 64);
    const float afterCh1 = processor.snapshotValueForTest(idx);
    send(2, 20, 0);
    const float afterCh2 = processor.snapshotValueForTest(idx);
    res.channelFilter = std::abs(afterCh1 - 100.0f) < 0.05f
                        && std::abs(afterCh2 - 0.0f) < 0.05f;
    if (midiCh != nullptr)
        midiCh->setValueNotifyingHost(midiCh->convertTo0to1(0.0f));
    juce::MessageManager::getInstance()->runDispatchLoopUntil(60);

    // MIDI_CC_MAP state round trip (outside APVTS, global to the instance).
    juce::MemoryBlock block;
    processor.getStateInformation(block);
    router.clearAll();
    const bool cleared = router.getCcForParam(idx) == -1;
    processor.setStateInformation(block.getData(), (int) block.getSize());
    res.stateRoundtrip = cleared && router.getCcForParam(idx) == 20;
    {
        TenebraeAudioProcessor second;
        second.setStateInformation(block.getData(), (int) block.getSize());
        res.stateRoundtrip = res.stateRoundtrip
                             && second.midiCcRouter().getCcForParam(idx) == 20
                             && second.parameters().processor.getParameters().size() == 48;
    }
    router.clearAll();
    return res;
}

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
    setAdvSelfTestWaitHook([](int ms)
    {
        juce::MessageManager::getInstance()->runDispatchLoopUntil(ms);
    });
    auto* tight = processor.parameters().getParameter("CORE_TIGHT");
    auto* mix = processor.parameters().getParameter("SYS_MIX");
    const float defaultTight = tight != nullptr ? tight->convertFrom0to1(tight->getValue()) : 0.0f;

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

    const float savedA = tight->convertFrom0to1(tight->getValue());
    processor.toggleAB();
    const float bValue = tight->convertFrom0to1(tight->getValue());
    processor.toggleAB();
    const float backA = tight->convertFrom0to1(tight->getValue());
    const bool abOk = std::abs(bValue - defaultTight) < 0.01f
                      && std::abs(backA - savedA) < 0.01f;

    processor.setMixLocked(true);
    mix->setValueNotifyingHost(mix->convertTo0to1(42.0f));
    const bool presetOk = processor.loadPreset(0);
    const float lockedMix = mix->convertFrom0to1(mix->getValue());
    const bool mixOk = presetOk && std::abs(lockedMix - 42.0f) < 0.01f;

    // 1.0.0 trim toggle: default ON, persists across presets, state round-trip.
    const bool trimDefaultOn = processor.isPoleBUnityTrimEnabled();
    processor.setPoleBUnityTrimEnabled(false);
    const bool trimOff = ! processor.isPoleBUnityTrimEnabled();
    processor.loadPreset(2);
    const bool trimSurvivesPreset = ! processor.isPoleBUnityTrimEnabled();
    juce::MemoryBlock trimState;
    processor.getStateInformation(trimState);
    processor.setPoleBUnityTrimEnabled(true);
    processor.setStateInformation(trimState.getData(), (int) trimState.getSize());
    const bool trimStateRoundtrip = ! processor.isPoleBUnityTrimEnabled();
    processor.setPoleBUnityTrimEnabled(true);
    const bool trimRestoredOn = processor.isPoleBUnityTrimEnabled();
    const bool trimOk = trimDefaultOn && trimOff && trimSurvivesPreset
                        && trimStateRoundtrip && trimRestoredOn;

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

    // 5C: Init / Factory (14) / User separation and user preset save/load.
    bool userPresetSaved = false, userPresetInUserMenu = false;
    bool userPresetLoaded = false, userPresetFactoryIntact = false, userPresetCleaned = false;
    {
        auto& pm = processor.presets();
        pm.removeUserPreset("5C Self Test");
        const int baseCount = pm.count();
        const int firstUserBefore = pm.firstUserIndex();
        const int factoryCountBefore = pm.factoryPresetCount();
        juce::StringArray factoryBefore;
        for (int i = 1; i < firstUserBefore; ++i)
            factoryBefore.add(pm.names()[i]);
        processor.loadPreset(0);
        tight->setValueNotifyingHost(tight->convertTo0to1(63.0f));
        const bool saved = processor.saveUserPreset("5C Self Test");
        const int savedIndex = pm.currentIndex();
        const auto namesAfter = pm.names();
        userPresetSaved = saved && savedIndex >= firstUserBefore && savedIndex < pm.count()
                          && savedIndex < namesAfter.size()
                          && namesAfter[savedIndex] == "5C Self Test"
                          && pm.isUserPreset(savedIndex) && namesAfter.size() == baseCount + 1;
        bool factoryNamesOk = namesAfter.size() > 0 && namesAfter[0] == "Init";
        for (int i = 0; i < factoryBefore.size(); ++i)
            factoryNamesOk = factoryNamesOk && i + 1 < namesAfter.size()
                             && namesAfter[i + 1] == factoryBefore[i];
        userPresetInUserMenu = userPresetSaved && factoryCountBefore == 14
                               && pm.firstUserIndex() == firstUserBefore
                               && pm.factoryPresetCount() == factoryCountBefore
                               && pm.isUserPreset(savedIndex) && !pm.isUserPreset(0)
                               && !pm.isUserPreset(1) && factoryNamesOk;
        processor.loadPreset(0);
        const bool loaded = processor.loadPreset(savedIndex);
        const float loadedTight = tight->convertFrom0to1(tight->getValue());
        userPresetLoaded = loaded && processor.currentPresetName() == "5C Self Test"
                           && std::abs(loadedTight - 63.0f) < 0.01f;
        pm.removeUserPreset("5C Self Test");
        processor.loadPreset(0);
        userPresetCleaned = pm.count() == baseCount && pm.firstUserIndex() == firstUserBefore
                            && pm.factoryPresetCount() == factoryCountBefore;
        userPresetFactoryIntact = factoryNamesOk && userPresetCleaned;
    }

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

    auto feedSilence = [&feed]
    {
        for (int i = 0; i < 64; ++i)
            feed(0.0f);
    };

    feedSilence();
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

    // 5B: all 36 Advanced controls -- set, 1-step undo, redo, preset reset.
    int advPassed = 0, advTotal = 0;
    juce::String advFailure;
    const bool advancedOk = ten != nullptr
                            && ten->runAdvancedSelfTest(advPassed, advTotal, advFailure);
    const int drawerControls = ten != nullptr ? ten->drawerControlCount() : 0;

    // 5B: drawer animation timer stops at rest; brain monitor sleeps in silence.
    bool drawerSleepOk = false;
    bool drawerSlideBufferOk = false;
    bool drawerSlideBufferedStarted = false, drawerSlideUnbufferedSettled = false;
    bool drawerSequenceOpenOk = false, drawerSequenceCloseOk = false;
    bool brainSleepOk = false;
    bool brainSilentSleep = false, brainMonitorWoke = false, brainMonitorSlept = false;
    if (ten != nullptr)
    {
        ten->setSnapshotDrawerTab(0);
        ten->setSnapshotDrawerOpen(false);
        const bool idleSleep = ! ten->isDrawerAnimationActive();
        ten->startDrawerTransitionForTest(true);
        const bool started = ten->isDrawerAnimationActive();
        const bool slideBuffered = ten->isDrawerSlideBuffered();
        // 1.0.0 sequence: open = slide phase first with spotlight still at 0.
        const bool openSlidePhase = ten->isDrawerSlidePhaseForTest()
                                    && ten->spotlightAlphaForTest() < 0.001f
                                    && ! ten->isSpotlightFadeActiveForTest();
        juce::MessageManager::getInstance()->runDispatchLoopUntil(760);
        const bool settled = ! ten->isDrawerAnimationActive() && ten->isDrawerOpen();
        const bool openFadedIn = ! ten->isSpotlightFadeActiveForTest()
                                 && ten->spotlightAlphaForTest() > 0.99f
                                 && ten->isSpotlightVisibleForTest();
        const bool slideUnbuffered = ! ten->isDrawerSlideBuffered();
        drawerSequenceOpenOk = openSlidePhase && settled && openFadedIn;
        // 1.0.0 sequence: close = spotlight fade first, then drawer slide.
        ten->startDrawerTransitionForTest(false);
        const bool closeFadePhase = ten->isSpotlightFadePhaseForTest()
                                    && ten->isSpotlightFadeActiveForTest()
                                    && ! ten->isDrawerAnimationActive()
                                    && ten->isDrawerOpen();
        juce::MessageManager::getInstance()->runDispatchLoopUntil(760);
        const bool closedIdle = ! ten->isDrawerAnimationActive() && ! ten->isDrawerOpen();
        const bool closeFadedOut = ! ten->isSpotlightFadeActiveForTest()
                                   && ten->spotlightAlphaForTest() < 0.001f
                                   && ! ten->isSpotlightVisibleForTest();
        drawerSequenceCloseOk = closeFadePhase && closedIdle && closeFadedOut;
        drawerSleepOk = idleSleep && started && settled && closedIdle;
        drawerSlideBufferOk = started && slideBuffered && slideUnbuffered && closedIdle;
        drawerSlideBufferedStarted = slideBuffered;
        drawerSlideUnbufferedSettled = slideUnbuffered;

        feedSilence();
        ten->setSnapshotDrawerTab(3);  // Tab IV REGISTER BRAIN
        juce::MessageManager::getInstance()->runDispatchLoopUntil(160);
        brainSilentSleep = ! ten->isBrainMonitorActive();
        feed(0.80f);
        ten->drawerAudioTickForTest();
        brainMonitorWoke = ten->isBrainMonitorActive();
        feedSilence();
        juce::MessageManager::getInstance()->runDispatchLoopUntil(160);
        brainMonitorSlept = ! ten->isBrainMonitorActive();
        brainSleepOk = brainSilentSleep && brainMonitorWoke && brainMonitorSlept;
        ten->setSnapshotDrawerOpen(false);
    }

    const MidiTestResult mt = runMidiSelfTest(processor);
    editor.reset();

    const bool pass = undoOk && abOk && mixOk && trimOk && presetsOk && presetValueOk && skullWakeOk
                      && advancedOk && advTotal == 36 && advPassed == 36
                      && mt.pass() && drawerSleepOk && drawerSlideBufferOk && brainSleepOk
                      && userPresetSaved && userPresetInUserMenu && userPresetLoaded
                      && userPresetFactoryIntact && userPresetCleaned
                      && drawerSequenceOpenOk && drawerSequenceCloseOk;
    std::cout << "{\"tool\":\"tenebrae_ui_snapshot\",\"mode\":\"self-test\","
              << "\"undo_redo\":" << (undoOk ? "true" : "false") << ","
              << "\"ab_round_trip\":" << (abOk ? "true" : "false") << ","
              << "\"mix_lock\":" << (mixOk ? "true" : "false") << ","
              << "\"poleB_trim_default_on\":" << (trimDefaultOn ? "true" : "false") << ","
              << "\"poleB_trim_toggle_off\":" << (trimOff ? "true" : "false") << ","
              << "\"poleB_trim_survives_preset\":" << (trimSurvivesPreset ? "true" : "false") << ","
              << "\"poleB_trim_state_roundtrip\":" << (trimStateRoundtrip ? "true" : "false") << ","
              << "\"poleB_trim_ok\":" << (trimOk ? "true" : "false") << ","
              << "\"skull_wakeup\":" << (skullWakeOk ? "true" : "false") << ","
              << "\"init_preset\":" << (initFirst ? "true" : "false") << ","
              << "\"preset_value_reset\":" << (presetValueOk ? "true" : "false") << ","
              << "\"advanced_controls_passed\":" << advPassed << ","
              << "\"advanced_controls_total\":" << advTotal << ","
              << "\"advanced_controls_ok\":" << (advancedOk ? "true" : "false") << ","
              << "\"drawer_controls\":" << drawerControls << ","
              << "\"advanced_failure\":\"" << jsonEscape(advFailure.toStdString()) << "\","
              << "\"drawer_timer_sleep\":" << (drawerSleepOk ? "true" : "false") << ","
              << "\"drawer_slide_buffered\":" << (drawerSlideBufferedStarted ? "true" : "false") << ","
              << "\"drawer_slide_unbuffered_after\":" << (drawerSlideUnbufferedSettled ? "true" : "false") << ","
              << "\"drawer_slide_buffer_ok\":" << (drawerSlideBufferOk ? "true" : "false") << ","
              << "\"drawer_sequence_open_slide_then_fade\":" << (drawerSequenceOpenOk ? "true" : "false") << ","
              << "\"drawer_sequence_close_fade_then_slide\":" << (drawerSequenceCloseOk ? "true" : "false") << ","
              << "\"user_preset_saved\":" << (userPresetSaved ? "true" : "false") << ","
              << "\"user_preset_in_user_menu\":" << (userPresetInUserMenu ? "true" : "false") << ","
              << "\"user_preset_loaded\":" << (userPresetLoaded ? "true" : "false") << ","
              << "\"user_preset_factory_intact\":" << (userPresetFactoryIntact ? "true" : "false") << ","
              << "\"user_preset_cleaned\":" << (userPresetCleaned ? "true" : "false") << ","
              << "\"brain_silent_sleep\":" << (brainSilentSleep ? "true" : "false") << ","
              << "\"brain_monitor_woke\":" << (brainMonitorWoke ? "true" : "false") << ","
              << "\"brain_monitor_slept\":" << (brainMonitorSlept ? "true" : "false") << ","
              << "\"brain_timer_sleep\":" << (brainSleepOk ? "true" : "false") << ","
              << "\"midi_learn\":" << (mt.learn ? "true" : "false") << ","
              << "\"midi_snapshot\":" << (mt.snapshotUpdate ? "true" : "false") << ","
              << "\"midi_apvts\":" << (mt.apvtsUpdate ? "true" : "false") << ","
              << "\"midi_state_roundtrip\":" << (mt.stateRoundtrip ? "true" : "false") << ","
              << "\"midi_channel_filter\":" << (mt.channelFilter ? "true" : "false") << ","
              << "\"midi_48_params\":" << (mt.params48 ? "true" : "false") << ","
              << "\"midi_cc\":" << mt.ccForTight << ","
              << "\"midi_snapshot_value\":" << mt.snapshotValue << ","
              << "\"midi_apvts_value\":" << mt.apvtsValue << ","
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
        else if (a == "--drawer-tab" && i + 1 < argc) opt.drawerTab = std::stoi(argv[++i]);
        else if (a == "--drawer-fuzz-mode" && i + 1 < argc) opt.drawerFuzzMode = std::stoi(argv[++i]);
        else if (a == "--boil-on" && i + 1 < argc) opt.boilOn = std::stoi(argv[++i]);
        else if (a == "--clank-on" && i + 1 < argc) opt.clankOn = std::stoi(argv[++i]);
        else if (a == "--trim" && i + 1 < argc) opt.trimOn = std::stoi(argv[++i]);
        else if (a == "--fuzz-hover") opt.fuzzHover = true;
        else if (a == "--pressed") opt.pressed = true;
        else if (a == "--about") opt.about = true;
        else if (a == "--brain-mock") opt.brainMock = true;
        else if (a == "--midi-self-test") opt.midiSelfTest = true;
        else if (a == "--midi-mock") opt.midiMock = true;
        else if (a == "--self-test") opt.selfTest = true;
        else if (a == "--cache-audit") opt.cacheAudit = true;
        else if (a == "--help" || a == "-h")
        {
            std::cout << "tenebrae_ui_snapshot [--out file.png] [--json file.json] "
                         "[--state v1|boil|eclipse|skull_peak] [--reactive 0..1] "
                         "[--fuzz 0..2] [--register 0..2] [--scale 85..150] "
                         "[--preset-index N] [--preset-name NAME] [--readout ID] "
                         "[--outline-knob ID --outline-radius 1.03..1.15 --outline-thickness 1.0..2.0] "
                         "[--ab A|B] [--drawer-tab 0..4] [--drawer-fuzz-mode 0..2] "
                         "[--boil-on 0|1] [--clank-on 0|1] [--trim 0|1] "
                         "[--fuzz-hover] [--pressed] [--about] [--brain-mock] [--midi-mock] "
                         "[--midi-self-test] [--self-test]" << std::endl;
            return 0;
        }
    }

    juce::ScopedJuceInitialiser_GUI juceInit;
    tenebrae::TenebraeAudioProcessor processor;
    processor.prepareToPlay(48000.0, 512);

    if (opt.selfTest)
        return runSelfTest(processor);

    if (opt.midiSelfTest)
    {
        const auto mt = runMidiSelfTest(processor);
        const bool pass = mt.pass();
        std::cout << "{\"tool\":\"tenebrae_ui_snapshot\",\"mode\":\"midi-self-test\","
                  << "\"learn\":" << (mt.learn ? "true" : "false") << ","
                  << "\"snapshot_update\":" << (mt.snapshotUpdate ? "true" : "false") << ","
                  << "\"apvts_update\":" << (mt.apvtsUpdate ? "true" : "false") << ","
                  << "\"state_roundtrip\":" << (mt.stateRoundtrip ? "true" : "false") << ","
                  << "\"channel_filter\":" << (mt.channelFilter ? "true" : "false") << ","
                  << "\"params_48\":" << (mt.params48 ? "true" : "false") << ","
                  << "\"cc_for_tight\":" << mt.ccForTight << ","
                  << "\"snapshot_value\":" << mt.snapshotValue << ","
                  << "\"apvts_value\":" << mt.apvtsValue << ","
                  << "\"pass\":" << (pass ? "true" : "false") << "}" << std::endl;
        return pass ? 0 : 1;
    }

    if (opt.cacheAudit)
    {
        tenebrae::SpriteMipCache cache;
        cache.loadAll();
        std::cout << "{\"tool\":\"tenebrae_ui_snapshot\",\"mode\":\"cache-audit\",\"assets\":{";
        bool first = true;
        for (const char* name : { "pedal_body.png", "pedal_boil.jpg", "pedal_eclipse.jpg",
                                  "pedal_skull.jpg", "knob_tenebrae.png",
                                  "codex_tab1_di_sculpt.jpg", "codex_tab5_amp_interface.jpg",
                                  "about_banner.jpg" })
        {
            auto img = cache.get(name, 236.0f, 1.0f, 2.0f);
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

    if (opt.midiMock)
    {
        auto& r = processor.midiCcRouter();
        r.setMapping("CORE_TIGHT", 1);
        r.setMapping("CORE_CLANK", 2);
        r.setMapping("CORE_PUSH", 11);
        r.setMapping("CORE_BOIL", 20);
        r.setMapping("CORE_FUZZ_MODE", 22);
        r.setMapping("SYS_MIX", 7);
    }

    auto setBoolParam = [&processor](const char* paramId, bool value)
    {
        if (auto* p = processor.parameters().getParameter(paramId))
            p->setValueNotifyingHost(p->convertTo0to1(value ? 1.0f : 0.0f));
    };
    if (opt.boilOn >= 0)
        setBoolParam("CORE_BOIL_ON", opt.boilOn != 0);
    if (opt.clankOn >= 0)
        setBoolParam("CORE_CLANK_ON", opt.clankOn != 0);
    if (opt.trimOn >= 0)
        processor.setPoleBUnityTrimEnabled(opt.trimOn != 0);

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
    if (opt.drawerFuzzMode >= 0)
        ten->setSnapshotFuzz(opt.drawerFuzzMode);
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
    if (opt.brainMock)
        ten->setSnapshotBrainMock(true);
    if (opt.drawerTab >= 0)
        ten->setSnapshotDrawerTab(opt.drawerTab);
    if (opt.about)
        ten->setSnapshotAbout(true);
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
        r += "\"status_utf8\":\"" + jsonEscape("TENEBRAE v1.0.0 \xc2\xb7 Live UI \xc2\xb7 48 APVTS") + "\",";
        r += "\"fonts\":[\"EBGaramond12-Bold\",\"UISans-Regular\",\"UISans-Bold\"],";
        const auto rb = ten->readoutBoundsForSnapshot();
        r += "\"readout\":{\"visible\":" + std::string(ten->readoutVisibleForSnapshot() ? "true" : "false")
             + ",\"text\":\"" + jsonEscape(ten->readoutTextForSnapshot().toStdString()) + "\","
             + "\"bounds\":[" + std::to_string(rb.getX()) + "," + std::to_string(rb.getY()) + ","
             + std::to_string(rb.getWidth()) + "," + std::to_string(rb.getHeight()) + "]},";
        r += "\"ab_slot\":\"" + jsonEscape(opt.abSlot) + "\",";
        r += "\"drawer_tab\":" + std::to_string(opt.drawerTab) + ",";
        r += "\"drawer_open\":" + std::string(ten->isDrawerOpen() ? "true" : "false") + ",";
        r += "\"drawer_controls\":" + std::to_string(ten->drawerControlCount()) + ",";
        r += "\"drawer_animation_active\":" + std::string(ten->isDrawerAnimationActive() ? "true" : "false") + ",";
        r += "\"brain_monitor_active\":" + std::string(ten->isBrainMonitorActive() ? "true" : "false") + ",";
        r += "\"about_visible\":" + std::string(ten->isAboutOpen() ? "true" : "false") + ",";
        r += "\"midi_mapped\":" + std::to_string(processor.midiCcRouter().getMappedCount()) + ",";
        r += "\"poleB_unity_trim\":" + std::string(processor.isPoleBUnityTrimEnabled() ? "true" : "false") + ",";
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
