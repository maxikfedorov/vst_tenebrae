# RFC — Итерация 3B: боевой C++20 Полюс B, `CORE` и `RegisterBrain`

**Статус:** контракт фазы `A` (3A) для реализации `3B`. Боевой C++ в 3A не изменялся.
**Область:** `boil_stage.h`, `register_brain.h`, интеграция в `tenebrae_engine.*`, обновление `tenebrae_cli`, CPU-бюджет и Windows-сборка.
**Источники:** `docs/iterations/iter_1a/iter_1a_dsp_rfc.md`, `docs/PARAMETER_REGISTRY.md`, прототип `src/scripts/proto_boil_register_3a.py`, результаты `docs/iterations/iter_3a/plots/validation_iter_3a.json`.

## 1. Целевой сигнальный граф

```text
IN -> hard-bypass selector
      └─ active:
         mono-sum / dual-mono -> DC20 -> InputTrim -> Gate -> De-Humbucker
              -> Guard LPF -> Mud -> Pick -> s[n]
                                        ├─ RegisterBrain sidechain (0 сэмплов аудио-задержки)
                                        └─ HIIR Up(R=2|4)
                                             ├─ CLANK C(...)
                                             ├─ BOIL/SUB/FOLD B(...) + LR4 CORE K(...)
                                             └─ routing (Clank->Boil | Boil->Clank | Parallel)
                                        -> SYS_MIX внутри fs_os -> HIIR Down
                                        -> PUSH -> Amp Interface -> SYS_OUTPUT -> SafetyLimiter
```

- Единственный HIIR-домен обслуживает CLANK, BOIL, CORE, routing и `SYS_MIX`; второй oversampler запрещён.
- `RegisterBrain` читает `s[n]` и обновляет коэффициенты следующего hop; он не добавляет задержку аудио и не аллоцирует память.
- Hard-bypass остаётся побитовым: при `CORE_CLANK_ON=false && CORE_BOIL_ON=false` после `8 ms` crossover `out[n]=in[n]`.

## 2. Новые классы и владение состоянием

### 2.1 `src/dsp/boil_stage.h`

```cpp
class BoilStage {
public:
    void prepare(double sampleRate, int maxBlockSize, int channels);
    void reset() noexcept;
    void configure(const ParameterSnapshot&, const RegisterControls&) noexcept;
    void process(int channel, const float* osIn, float* osOut, int numOsSamples) noexcept;
private:
    // Rail/sputter control at ~1.5 ms grid, audio nonlinearity per OS sample.
    // 4-pole HPF/LPF, LR4 split, dynamic bias, DC blockers.
};
```

- Все состояния и коэффициенты — `double`; аудио — `float`.
- `configure` вызывается один раз на блок; внутри 4x-цикла нет `tan`, `log`, `pow` и аллокаций.
- `BOIL`: `V_rest = max(0.08, V_nom·(1-0.55b))·(1+0.6·rail_boost)`, `depth = b(0.35+0.65w)·starve_scale`, `V_tgt = max(0.08, V_rest(1-0.75·depth·tanh(e/0.25)))`.
- `SUB`: production-делитель — гистерезисный Schmitt + CD4013-подобный flip-flop, а не offline-Hilbert. 4-pole HPF `ADV_SUB_HPF` на входе **и** выходе суб-ветки, LPF `240 Hz`; `+1 oct` — двухполупериодный выпрямитель `|x|` после BPF `120 Hz–2 kHz`.
- `FOLD`: выбран **Bounded Sinusoidal Wavefolder** `sin(k·π·tanh(g·x+sym))`, `k=0.8+0.7w`, ADAA1 в `double`. Lockhart остаётся compile-time альтернативой для A/B.

### 2.2 `src/dsp/register_brain.h`

```cpp
struct RegisterControls {
    float guard, clipScale, starveScale, coreBoost;
    float leadBellCut, riffDrive, railBoost, leadTrim;
    float f0Hz;
};

class RegisterBrain {
public:
    void prepare(double sampleRate, int maxBlockSize);
    void reset() noexcept;
    void configure(const ParameterSnapshot&) noexcept;
    void process(const float* audio, int numSamples) noexcept; // sidechain only
    const RegisterControls& controls() const noexcept;
};
```

- Быстрый контур: 4 ZDF-полосы (`<65`, `65–180`, `180–650`, `>650 Hz`), Spectral Tilt `350 Hz`, 4-band SFM, pick-transient blanking `ADV_REG_BLANK_MS`.
- Медленный контур: anti-alias LPF, децимация `4x` при `44.1/48 kHz` и `8x` при `>=88.2 kHz`, окно `30 ms`, hop `4 ms`, YIN CMNDF `30..1000 Hz`.
- Октавная коррекция: если самый низкий сильный частичный лежит в `60..160 Hz`, а `r_sub < 0.12`, корень регистра берётся `f0/2` (слабая/отсутствующая фундаментальная у живых DI).
- Для `w_low` в `SUB` используется медленный rolling minimum `f0` (окно `100 ms`), чтобы одиночные октавные выбросы не открывали саб-ветку.
- Веса: `softmax(0.9·ADV_REG_SENS/100 · z)`; `CHORD` добавляет `+3·ADV_REG_CHORD_ASSIST/100` к `z_chord`. Сглаживание attack/release на hop-частоте.
- `RAW` возвращает нейтральные коэффициенты и продолжает поставлять `f0` для фазового делителя `SUB`.

### 2.3 `tenebrae_engine.*`

- Порядок: `diSculpt -> clank -> boil -> core/routing -> amp -> SYS_OUTPUT -> limiter`; при выключенном канале соответствующий узел не вызывается.
- `ADV_STACK_ORDER` переключает топологию с фиксированными trim-константами `{0: -2.5 dB, 1: +7.5 dB, 2: +4.3 dB}` (калибровка 3A, разброс RMS `0.10 dB` на тестовом рифе).
- `SYS_MIX` смешивает dry/wet строго внутри одного `fs_os`; dry получает `D^k` (2-tap FIR) по числу последовательных ADAA1.
- `ADV_STEREO_MODE` сохраняет `Mono Sum` fast path: один экземпляр всего тракта, копирование `L=R` на выходе.

## 3. CPU Budget Plan (`RTF < 0.025 @ 96 kHz`, 4x, stereo)

В 2B один Полюс A в `Dual Mono` занял `0.0223` RTF. Полюс B добавляет три режима, `CORE` и sidechain, поэтому бюджет пересобран:

| Приём | Экономия | Ожидаемый вклад |
| :--- | :--- | ---: |
| `Mono Sum` single-channel fast path (дефолт) | `~2×` на всём тракте | база `0.0223 -> ~0.011` |
| YIN на децимированном буфере `4x/8x`, hop `4 ms`, кольцевой буфер без аллокаций | `~8..12×` на sidechain | `<= 0.0015` |
| Precomputed `sin/cos/tan` коэффициенты один раз на блок, табличный `fastTanh`/`logCosh` | убирает тригонометрию из 4x-цикла | `<= 0.0005` |
| Bounded Sine FOLD: `9` операций/сэмпл против `28` у Lockhart | `~3×` на FOLD | `<= 0.0015` |
| `CORE` LR4 + линейный K только на high-band | `~0.5×` BOIL | `<= 0.001` |
| Tremolo/UI/метр не входят в аудио-поток | — | — |

Целевой бюджет `Mono Sum`, `4x`, `96 kHz`: `0.011 (Pole A) + 0.0015 (Brain) + 0.0025 (BOIL/FOLD) + 0.001 (CORE) + 0.001 (routing/amp) ≈ 0.017 < 0.025`. Запас `> 30%`.
Обязательные условия: ноль аллокаций, мьютексов, `juce::String`, виртуальных вызовов в `processBlock`; `Dual Mono` допускает `~0.021` и проверяется отдельным гейтом.

## 4. Выбор FOLD: Lockhart vs Bounded Sine

| Критерий | Lockhart + ADAA1 | Bounded Sine + ADAA1 |
| :--- | ---: | ---: |
| Two-Tone ASR | `-53.97 dB` | `-80.93 dB` |
| Ultra-HF `>8 kHz` | `0.0106%` | `0.0202%` |
| Операций/сэмпл (4x) | `~28` (Wright Omega, 3 Newton) | `~9` |
| Риск OOD через NAM | выше (широкий спектр) | ниже |
| Характер | аналоговый скрежет | металлический, контролируемый |

**Решение:** production `FOLD = Bounded Sine`. Причина — на `17 dB` лучше ASR и в `3×` дешевле при сопоставимом Ultra-HF. Металлический характер обеспечивается `k=ALPHA(w)` и `ADV_FOLD_SYM`; Lockhart сохраняется как compile-time `TENEBRAE_FOLD_LOCKHART` для слепого A/B в 3B.

## 5. RegisterBrain: калибровочные формулы

```text
r = (r_sub, r_low, r_mid, r_high)          # доли энергии 4 полос
rhythm = clip(onset_rate / 18, 0, 1.5)     # onsets/s по 10 ms блокам
palm   = max(0, rhythm-1) · clip(1-2·median(r_sub), 0, 1)
z_sub  = 4·r_sub - 2·periodicity + 2.5·clip((58-f0)/20, 0, 1)
z_riff = 4·r_low + 2·r_sub - SFM + 2·rhythm + 20·palm
z_chord= 5·(1-periodicity) + 2.5·SFM + 3·r_mid + 4·r_low
         - 4·max(r_high-0.12,0) - 8·max(r_high-0.30,0) - 0.8·rhythm - 20·palm
z_lead = 4·r_high + 2·periodicity - r_sub - 2·r_low - 2·clip((100-f0)/50,0,1)
```

Матрица воздействий (`SMART`/`CHORD`):

```text
guard        = ADV_REG_ULTRALOW/100 · w_sub
clip_scale   = 1 - 0.72·a·w_chord
starve_scale = (1 - 0.75·a·w_chord)·(1 - 0.85·l·w_lead)
core_boost   = 0.32·a·w_chord          # итоговый c = sat(CORE_CORE/100 + core_boost)
lead_bell_cut= 6·l·w_lead dB
riff_drive   = 1 + 0.15·w_riff
rail_boost   = 0.30·l·w_lead           # поднимает V_rest, снимает starve на лидах
lead_trim    = 1 - 0.25·l·w_lead       # мягкое снятие «иголки»
```

`a=ADV_REG_CHORD_ASSIST/100`, `l=ADV_REG_LEAD_SMOOTH/100`. В `RAW` все коэффициенты нейтральны.

## 6. Интеграция параметров и Dead-Control `48/48`

- `CORE_BOIL`, `CORE_WEIGHT`, `CORE_CORE`, `CORE_REGISTER`, `CORE_FUZZ_MODE`, `CORE_BOIL_ON` получают физическое влияние в своих допустимых контекстах.
- Tab III: `ADV_STARVE_VOLT`, `ADV_SPUTTER_GATE`, `ADV_SUB_HPF`, `ADV_SUB_OCT_UP`, `ADV_FOLD_SYM`, `ADV_CORE_XOVER`, `ADV_FUZZ_TONE`, `ADV_BOIL_GAIN`.
- Tab IV: `ADV_REG_SENS`, `ADV_REG_ULTRALOW`, `ADV_REG_CHORD_ASSIST`, `ADV_REG_LEAD_SMOOTH`, `ADV_REG_ATTACK_MS`, `ADV_REG_RELEASE_MS`, `ADV_REG_BLANK_MS`.
- Tab V: `ADV_STACK_ORDER`, `ADV_OVERSAMPLING`, `ADV_STEREO_MODE`, `ADV_AMP_PROFILE`, `ADV_BOIL_LATCH`.
- `SYS_MIDI_CHANNEL` не влияет на аудио; для него Dead-Control выполняется проверкой CC-маршрутизации (`MIDI_CC_MAP`), а не `max_abs_diff`.
- Обязательный гейт 3B: `dead_control_pole_b` — каждый аудио-параметр даёт `max_abs_diff > 1e-4`; `dead_control_all = 48/48` с учётом MIDI-контракта.

## 7. План валидации 3B

1. `tenebrae_cli --boil-sub-fold-test` — Zero-Point, DC, rail/gate, SUB `<35 Hz`, FOLD ASR.
2. `--register-classify` — 8 DI, веса и `f0`, Pick-Blanking.
3. `--stack-order-test` — разброс RMS `<= ±3 dB`, `diff > 1e-2`.
4. `--dead-control-pole-b` и `--dead-control-all`.
5. `--multi-sr-test` — `44.1..192 kHz × 16..4096`, `0` NaN/Inf, `RTF < 0.025`.
6. NAM-матрица `Baseline` + `B1..B4` × 3 усилителя × 4 DI, `post_ir_trim_db=-6.0`, `0` non-finite, `OOD <= 0.15`.
7. Windows x64: `cmake --build build_win --target Tenebrae_VST3 Tenebrae_Standalone`, `0` MinGW DLL, экспорты `GetPluginFactory/InitDll/ExitDll`, `deploy_vst3.sh --system`, MD5-сверка.

## 8. Риски и открытые вопросы

- `SUB` production-делитель на CD4013 даёт другую фазу, чем offline-Hilbert прототипа; калибровку `ADV_SUB_OCT_UP` и `<35 Hz` повторить на боевом C++.
- Живые DI Client имеют слабую фундаментальную (`Fast Riff dop F` ~43.7 Hz проявляется как 87 Hz); октавная коррекция обязательна и должна быть покрыта тестом.
- `B2` имеет высокий crest factor; перед NAM нужен trim `+4 dB`, но `SafetyLimiter` остаётся после `SYS_OUTPUT`, не внутри полюса.
- `B3` FOLD выбирает sine по метрикам; слепой A/B с Lockhart нужен на слух Заказчика.
- Windows VST3 build/deploy остаётся обязательным финальным шагом 3B для прослушивания обоих полюсов в Ableton Live.
