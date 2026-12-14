#!/usr/bin/env python3
"""Iteration 4A — 14-preset factory contract for Iteration 4B.

The C++ factory presets in ``src/dsp/pole_a_presets.h`` are the base layer.
This module mirrors that shared base + branch logic exactly and adds 14
product-level presets that cover all six MANIFEST scenarios. The validator
renders every snapshot through ``tenebrae_cli`` (no C++ changes in 4A) and
stores the resulting numeric snapshot in ``presets_4b.json``.
"""
from __future__ import annotations

# Shared base applied by applyPoleAPreset() before any branch.
SHARED_BASE = {
    "CORE_CLANK_ON": 1.0, "CORE_BOIL_ON": 0.0,
    "SYS_MIX": 100.0, "SYS_OUTPUT": 0.0,
    "ADV_INPUT_TRIM": 0.0, "ADV_GATE_ENABLE": 1.0,
    "ADV_GATE_THRESH": -54.0, "ADV_GATE_RELEASE": 60.0,
    "ADV_TIGHT_FREQ_LINK": 1.0, "ADV_CLANK_FREQ": 1700.0,
    "ADV_STACK_ORDER": 0.0, "ADV_OVERSAMPLING": 1.0,
    "ADV_STEREO_MODE": 0.0,
}

BASE_PRESETS = {
    "A1": {
        "CORE_TIGHT": 65.0, "CORE_CLANK": 55.0, "CORE_PUSH": 6.0,
        "ADV_DEHUM_MIX": 100.0, "ADV_DEHUM_VOICE": 2.0, "ADV_MUD_CUT": 45.0,
        "ADV_PICK_ATTACK": 45.0, "ADV_FIZZ_LPF": 5800.0,
        "ADV_CLANK_ASYM": 35.0, "ADV_CLANK_KNEE": 45.0,
        "ADV_CLANK_SAG": 50.0, "ADV_AMP_PROFILE": 0.0,
    },
    "A2": {
        "CORE_TIGHT": 85.0, "CORE_CLANK": 30.0, "CORE_PUSH": 14.0,
        "ADV_DEHUM_MIX": 50.0, "ADV_DEHUM_VOICE": 1.0, "ADV_MUD_CUT": 65.0,
        "ADV_PICK_ATTACK": 45.0, "ADV_FIZZ_LPF": 5700.0,
        "ADV_CLANK_ASYM": 30.0, "ADV_CLANK_KNEE": 50.0,
        "ADV_CLANK_SAG": 45.0, "ADV_AMP_PROFILE": 0.0,
    },
    "A3": {
        "CORE_TIGHT": 75.0, "CORE_CLANK": 80.0, "CORE_PUSH": 18.0,
        "ADV_DEHUM_MIX": 100.0, "ADV_DEHUM_VOICE": 0.0, "ADV_MUD_CUT": 50.0,
        "ADV_PICK_ATTACK": 45.0, "ADV_FIZZ_LPF": 6000.0,
        "ADV_CLANK_ASYM": 60.0, "ADV_CLANK_KNEE": 70.0,
        "ADV_CLANK_SAG": 70.0, "ADV_AMP_PROFILE": 0.0,
    },
    "B1": {
        "CORE_CLANK_ON": 0.0, "CORE_BOIL_ON": 1.0,
        "CORE_TIGHT": 55.0, "CORE_BOIL": 85.0, "CORE_WEIGHT": 80.0,
        "CORE_CORE": 25.0, "CORE_REGISTER": 1.0, "CORE_FUZZ_MODE": 0.0,
        "CORE_PUSH": 4.0, "ADV_STARVE_VOLT": 55.0, "ADV_SPUTTER_GATE": 60.0,
        "ADV_FUZZ_TONE": 4200.0, "ADV_BOIL_GAIN": 5.0,
        "ADV_DEHUM_MIX": 100.0, "ADV_DEHUM_VOICE": 2.0,
        "ADV_MUD_CUT": 45.0, "ADV_PICK_ATTACK": 45.0,
        "ADV_AMP_PROFILE": 0.0,
    },
    "B1b": {
        "CORE_CLANK_ON": 1.0, "CORE_BOIL_ON": 1.0, "ADV_STACK_ORDER": 2.0,
        "CORE_TIGHT": 65.0, "CORE_CLANK": 55.0, "CORE_BOIL": 85.0,
        "CORE_WEIGHT": 75.0, "CORE_CORE": 45.0, "CORE_REGISTER": 1.0,
        "CORE_FUZZ_MODE": 0.0, "CORE_PUSH": 5.0,
        "ADV_STARVE_VOLT": 55.0, "ADV_SPUTTER_GATE": 55.0,
        "ADV_FUZZ_TONE": 4300.0, "ADV_BOIL_GAIN": 4.0,
        "ADV_DEHUM_MIX": 100.0, "ADV_DEHUM_VOICE": 2.0,
        "ADV_MUD_CUT": 45.0, "ADV_PICK_ATTACK": 45.0,
        "ADV_FIZZ_LPF": 5800.0, "ADV_AMP_PROFILE": 0.0,
    },
    "B2": {
        "CORE_CLANK_ON": 0.0, "CORE_BOIL_ON": 1.0,
        "CORE_TIGHT": 50.0, "CORE_BOIL": 85.0, "CORE_WEIGHT": 85.0,
        "CORE_CORE": 35.0, "CORE_REGISTER": 1.0, "CORE_FUZZ_MODE": 1.0,
        "CORE_PUSH": 4.0, "ADV_STARVE_VOLT": 60.0, "ADV_SPUTTER_GATE": 45.0,
        "ADV_SUB_HPF": 40.0, "ADV_SUB_OCT_UP": 55.0,
        "ADV_FUZZ_TONE": 3000.0, "ADV_BOIL_GAIN": 8.0,
        "ADV_DEHUM_MIX": 100.0, "ADV_DEHUM_VOICE": 2.0,
        "ADV_MUD_CUT": 45.0, "ADV_PICK_ATTACK": 45.0,
        "ADV_AMP_PROFILE": 0.0,
    },
    "B3": {
        "CORE_CLANK_ON": 1.0, "CORE_BOIL_ON": 1.0, "ADV_STACK_ORDER": 0.0,
        "CORE_TIGHT": 70.0, "CORE_CLANK": 15.0, "CORE_BOIL": 60.0,
        "CORE_WEIGHT": 40.0, "CORE_CORE": 45.0, "CORE_REGISTER": 1.0,
        "CORE_FUZZ_MODE": 2.0, "CORE_PUSH": 4.0,
        "ADV_STARVE_VOLT": 65.0, "ADV_SPUTTER_GATE": 40.0,
        "ADV_FOLD_SYM": 15.0, "ADV_FUZZ_TONE": 1400.0,
        "ADV_BOIL_GAIN": 4.0, "ADV_DEHUM_MIX": 100.0,
        "ADV_DEHUM_VOICE": 2.0, "ADV_MUD_CUT": 60.0,
        "ADV_PICK_ATTACK": 45.0, "ADV_FIZZ_LPF": 2400.0,
        "ADV_CLANK_FREQ": 1500.0, "ADV_AMP_PROFILE": 0.0,
    },
    "B4": {
        "CORE_CLANK_ON": 1.0, "CORE_BOIL_ON": 1.0, "ADV_STACK_ORDER": 2.0,
        "CORE_TIGHT": 55.0, "CORE_CLANK": 50.0, "CORE_BOIL": 65.0,
        "CORE_WEIGHT": 55.0, "CORE_CORE": 55.0, "CORE_REGISTER": 2.0,
        "CORE_FUZZ_MODE": 0.0, "CORE_PUSH": 5.0,
        "ADV_STARVE_VOLT": 75.0, "ADV_SPUTTER_GATE": 25.0,
        "ADV_FUZZ_TONE": 3800.0, "ADV_BOIL_GAIN": 2.0,
        "ADV_DEHUM_MIX": 100.0, "ADV_DEHUM_VOICE": 2.0,
        "ADV_MUD_CUT": 50.0, "ADV_PICK_ATTACK": 45.0,
        "ADV_FIZZ_LPF": 5800.0, "ADV_AMP_PROFILE": 0.0,
    },
}

# 14 product presets: base C++ preset + explicit overrides.
PRESETS = [
    {"name": "Loathe Clank", "base": "A1", "scenario": "Loathe Clank", "overrides": {}},
    {"name": "Loathe Clank Bright", "base": "A3", "scenario": "Loathe Clank",
     "overrides": {"CORE_TIGHT": 70.0, "CORE_PUSH": 12.0, "ADV_FIZZ_LPF": 6500.0}},
    {"name": "Fortin Tight", "base": "A2", "scenario": "Modern Tight Boost", "overrides": {}},
    {"name": "Fortin Tight Extreme", "base": "A2", "scenario": "Modern Tight Boost",
     "overrides": {"CORE_TIGHT": 95.0, "CORE_PUSH": 16.0, "ADV_MUD_CUT": 75.0}},
    {"name": "Bubbling Synth-Fuzz", "base": "B1b", "scenario": "Bubbling Synth-Fuzz Breakdown", "overrides": {}},
    {"name": "Bubbling Breakdown", "base": "B1", "scenario": "Bubbling Synth-Fuzz Breakdown",
     "overrides": {"CORE_BOIL": 95.0, "CORE_WEIGHT": 90.0,
                    "ADV_SPUTTER_GATE": 70.0, "ADV_BOIL_GAIN": 6.0}},
    {"name": "Sub-Weight Wall", "base": "B2", "scenario": "Sub-Weight Doom / Thall Wall", "overrides": {}},
    {"name": "Sub-Weight Doom", "base": "B2", "scenario": "Sub-Weight Doom / Thall Wall",
     "overrides": {"CORE_WEIGHT": 95.0, "ADV_SUB_OCT_UP": 70.0,
                    "ADV_BOIL_GAIN": 10.0, "ADV_FUZZ_TONE": 2600.0}},
    {"name": "Metallic Wavefold", "base": "B3", "scenario": "Metallic Wavefold Lead / Riff", "overrides": {}},
    {"name": "Metallic Wavefold Lead", "base": "B3", "scenario": "Metallic Wavefold Lead / Riff",
     "overrides": {"CORE_PUSH": 6.0, "ADV_FUZZ_TONE": 2200.0,
                    "ADV_REG_LEAD_SMOOTH": 85.0}},
    {"name": "Shoegaze Chords", "base": "B4", "scenario": "Complex Shoegaze Chords", "overrides": {}},
    {"name": "Shoegaze Cathedral", "base": "B4", "scenario": "Complex Shoegaze Chords",
     "overrides": {"CORE_REGISTER": 2.0, "ADV_REG_CHORD_ASSIST": 90.0,
                    "CORE_CORE": 65.0, "ADV_FUZZ_TONE": 3200.0,
                    "SYS_OUTPUT": -2.0}},
    {"name": "Singing Lead", "base": "A1", "scenario": "Singing Lead",
     "overrides": {"CORE_REGISTER": 1.0, "ADV_REG_LEAD_SMOOTH": 90.0,
                    "CORE_CLANK": 45.0, "ADV_MUD_CUT": 35.0,
                    "ADV_FIZZ_LPF": 6200.0, "CORE_PUSH": 8.0}},
    {"name": "JCM800 Crusher", "base": "B3", "scenario": "JCM800 Crusher",
     "overrides": {"ADV_AMP_PROFILE": 2.0, "ADV_FUZZ_TONE": 3000.0,
                    "ADV_FIZZ_LPF": 4000.0, "CORE_PUSH": 5.0,
                    "CORE_CLANK": 20.0, "ADV_CLANK_FREQ": 1800.0}},
]


def build_snapshot(defaults: dict, preset: dict) -> dict:
    snap = dict(defaults)
    snap.update(SHARED_BASE)
    snap.update(BASE_PRESETS[preset["base"]])
    snap.update(preset["overrides"])
    return snap
