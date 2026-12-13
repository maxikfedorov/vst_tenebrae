# TENEBRAE — реестр параметров APVTS

**Статус:** контракт Итерации 1A; C++ `APVTS` не реализован.  
**Версия контракта:** `1.0.0`  
**Всего APVTS-параметров:** `48` = `10 CORE_*` + `3 SYS_*` + `35 ADV_*`.

## 1. Правила контракта

- `ID` стабилен и не переименовывается после реализации; `Display Name` может локализоваться.
- Все `Float` хранятся в физических единицах; нормализованное значение — только транспорт APVTS/UI.
- `linear`: `v = min + n(max - min)`.
- `log`: `v = min·(max/min)^n`; используется для частот и времён.
- `Choice` и `Bool` не сглаживаются параметрическим smoother-ом; их аудио-переходы заданы явно.
- Макро-ручка не подменяет `ADV_*`: она масштабирует/смещает отдельные коэффициенты, а `ADV_*` задаёт базовую форму. Каждый параметр сохраняет физическое влияние в своей допустимой конфигурации.
- `Dead-Control 100%` проверяет каждый параметр в каждом допустимом контексте, указанном в `Physical Role`; условный параметр не считается мёртвым, если его контекст воспроизводим.

## 2. Лицевая панель — `CORE_*`

| ID | Display Name | Type | Range | Skew / Taper | Default | Unit | Smoothing | UI Location | Physical Role |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `CORE_TIGHT` | Tight | Float | `0..100` | linear | `50` | `%` | `15 ms` | Face | Всегда управляет глубиной De-Humbucker; при `ADV_TIGHT_FREQ_LINK=true` также задаёт частоту Pre-HPF. |
| `CORE_CLANK` | Clank | Float | `0..100` | linear | `50` | `%` | `15 ms` | Face | Масштабирует drive асимметричного клиппера и gain Mid-Clank Bell; форма задаётся `ADV_CLANK_*`. |
| `CORE_PUSH` | Push | Float | `0..20` | linear | `0` | `dB` | `15 ms` | Face | Чистый post-oversampling boost `10^(PUSH/20)` в Amp Interface. |
| `CORE_BOIL` | Boil | Float | `0..100` | linear | `50` | `%` | `15 ms` | Face | Масштабирует входной drive фузза и глубину sag/starve; номинал шины задаёт `ADV_STARVE_VOLT`. |
| `CORE_WEIGHT` | Weight | Float | `0..100` | linear | `50` | `%` | `15 ms` | Face | Режимный вес: `BOIL` — sag/sputter; `SUB` — суб/гармонический вес; `FOLD` — drive фолдера. |
| `CORE_CORE` | Core | Float | `0..100` | linear | `50` | `%` | `15 ms` | Face | Маршрутизация высокополосной LR4-ветки между фуззом и Clank Core. |
| `CORE_REGISTER` | Register | Choice | `0=RAW, 1=SMART, 2=CHORD` | discrete | `1` | — | `20 ms` crossfade | Face | RAW отключает адаптацию; SMART включает 4-регистровый мозг; CHORD добавляет приоритет прозрачности аккордов. |
| `CORE_FUZZ_MODE` | Fuzz Mode | Choice | `0=BOIL, 1=SUB, 2=FOLD` | discrete | `0` | — | `20 ms` crossfade | Face | Выбирает нелинейную топологию канала BOIL. |
| `CORE_CLANK_ON` | Clank On | Bool | `false/true` | discrete | `true` | — | `8 ms` linear xfade | Face | Включает канал CLANK и янтарный LED; состояние участвует в hard-bypass. |
| `CORE_BOIL_ON` | Boil On | Bool | `false/true` | discrete | `false` | — | `8 ms` linear xfade | Face | Включает канал BOIL и рубиновый LED; `ADV_BOIL_LATCH=false` делает удержание momentary. |

## 3. Системные — `SYS_*`

| ID | Display Name | Type | Range | Skew / Taper | Default | Unit | Smoothing | UI Location | Physical Role |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `SYS_MIX` | Mix | Float | `0..100` | linear | `100` | `%` | `15 ms` | Top Bar | Глобальный dry/wet внутри единого OS-домена: `dry·(1-m) + wet·m`; dry проходит те же HIIR Up/Down. |
| `SYS_OUTPUT` | Output | Float | `-18..12` | linear | `0` | `dB` | `15 ms` | Top Bar | Глобальный post-Amp utility trim `10^(OUT/20)`. |
| `SYS_MIDI_CHANNEL` | MIDI Channel | Choice | `0=Omni, 1..16` | discrete | `0` | — | n/a | Adv Tab V | Фильтр входящего MIDI CC; маршрутизация CC задаётся отдельной картой. |

## 4. Advanced Tab I — `DI SCULPT & GATE` (`8`)

| ID | Display Name | Type | Range | Skew / Taper | Default | Unit | Smoothing | UI Location | Physical Role |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `ADV_INPUT_TRIM` | Input Trim | Float | `-12..12` | linear | `0` | `dB` | `15 ms` | Adv Tab I | Stage-0 gain до gate и RLC-морфинга. |
| `ADV_GATE_ENABLE` | Gate Enable | Bool | `false/true` | discrete | `true` | — | `8 ms` | Adv Tab I | Включает входной noise gate. |
| `ADV_GATE_THRESH` | Gate Threshold | Float | `-72..-18` | linear | `-54` | `dBFS` | `15 ms` | Adv Tab I | Порог детектора входа; при `ADV_GATE_ENABLE=false` не используется. |
| `ADV_GATE_RELEASE` | Gate Release | Float | `5..250` | log | `60` | `ms` | `40 ms` | Adv Tab I | Время закрытия входного gate. |
| `ADV_DEHUM_MIX` | De-Hum Mix | Float | `0..100` | linear | `50` | `%` | `15 ms` | Adv Tab I | Глубина морфинга полюсов/нулей от базового хамбакера к выбранному `ADV_DEHUM_VOICE`. |
| `ADV_DEHUM_VOICE` | De-Hum Voice | Choice | `0=P90, 1=Single, 2=Bass VI` | discrete | `0` | — | `40 ms` coefficient morph | Adv Tab I | Целевой RLC-профиль; при `ADV_DEHUM_MIX=0` не влияет. |
| `ADV_PICK_ATTACK` | Pick Attack | Float | `0..100` | linear | `35` | `%` | `15 ms` | Adv Tab I | In-line ZDF peaking transient shaper в полосе `2–5 kHz`. |
| `ADV_MUD_CUT` | Mud Cut | Float | `0..100` | linear | `35` | `%` | `15 ms` | Adv Tab I | Динамический ZDF bell-cut `250–400 Hz`, управляемый огибающей. |

## 5. Advanced Tab II — `CLANK CIRCUIT` (`7`)

| ID | Display Name | Type | Range | Skew / Taper | Default | Unit | Smoothing | UI Location | Physical Role |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `ADV_TIGHT_FREQ_LINK` | Tight Freq Link | Bool | `false/true` | discrete | `true` | — | `20 ms` | Adv Tab II | `true`: Pre-HPF следует `CORE_TIGHT`; `false`: используется `ADV_HPF_MANUAL`. |
| `ADV_HPF_MANUAL` | Manual HPF | Float | `60..650` | log | `180` | `Hz` | `40 ms` | Adv Tab II | Частота Pre-HPF при `ADV_TIGHT_FREQ_LINK=false`. |
| `ADV_CLANK_FREQ` | Clank Focus | Float | `900..2800` | log | `1700` | `Hz` | `40 ms` | Adv Tab II | Центр Mid-Clank Bell. |
| `ADV_CLANK_ASYM` | Clank Asymmetry | Float | `0..100` | linear | `35` | `%` | `15 ms` | Adv Tab II | Разница положительной/отрицательной наклонных зон клиппера. |
| `ADV_CLANK_KNEE` | Clank Knee | Float | `0..100` | linear | `45` | `%` | `15 ms` | Adv Tab II | Смесь мягкого `tanh` и жёсткого `clamp` колена. |
| `ADV_FIZZ_LPF` | Fizz LPF | Float | `3500..10000` | log | `5500` | `Hz` | `40 ms` | Adv Tab II | Post-Clip ZDF SVF LPF до Amp Interface. |
| `ADV_CLANK_SAG` | Clank Bias Recovery | Float | `0..100` | linear | `50` | `%` | `15 ms` | Adv Tab II | Скорость восстановления динамического bias; выше — «нервнее» зерно. |

## 6. Advanced Tab III — `BOIL & FUZZ` (`8`)

| ID | Display Name | Type | Range | Skew / Taper | Default | Unit | Smoothing | UI Location | Physical Role |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `ADV_STARVE_VOLT` | Starve Voltage | Float | `25..100` | linear | `70` | `%` | `40 ms` | Adv Tab III | Номинал аналоговой шины; нижняя граница состояния `V_rail >= 0.08`. |
| `ADV_SPUTTER_GATE` | Sputter Gate | Float | `0..100` | linear | `35` | `%` | `15 ms` | Adv Tab III | Гистерезисный порог/deadzone между нотами в режиме `BOIL`. |
| `ADV_SUB_HPF` | Sub HPF | Float | `32..80` | log | `38` | `Hz` | `40 ms` | Adv Tab III | Частота 4-полюсного HPF суб-тракта в режиме `SUB`. |
| `ADV_SUB_OCT_UP` | Sub +1 Oct | Float | `0..100` | linear | `35` | `%` | `15 ms` | Adv Tab III | Бленд полноволнового `+1 oct` выпрямителя в режиме `SUB`. |
| `ADV_FOLD_SYM` | Fold Symmetry | Float | `-100..100` | linear | `0` | `%` | `15 ms` | Adv Tab III | Симметрия/смещение Lockhart-фолдера в режиме `FOLD`. |
| `ADV_CORE_XOVER` | Core Crossover | Float | `250..1400` | log | `650` | `Hz` | `40 ms` | Adv Tab III | Частота LR4-разделения высокополосной Core-маршрутизации. |
| `ADV_FUZZ_TONE` | Fuzz Tone | Float | `1500..8000` | log | `4500` | `Hz` | `40 ms` | Adv Tab III | Post-fuzz ZDF LPF для всех трёх режимов. |
| `ADV_BOIL_GAIN` | Boil Gain | Float | `-12..12` | linear | `0` | `dB` | `15 ms` | Adv Tab III | Баланс канала BOIL относительно CORE/CLANK. |

## 7. Advanced Tab IV — `REGISTER BRAIN` (`7`)

| ID | Display Name | Type | Range | Skew / Taper | Default | Unit | Smoothing | UI Location | Physical Role |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `ADV_REG_SENS` | Brain Sensitivity | Float | `0..100` | linear | `60` | `%` | `15 ms` | Adv Tab IV | Масштаб наклона весов `(w_sub, w_riff, w_chord, w_lead)` до Шмитта; в `RAW` не используется. |
| `ADV_REG_ULTRALOW` | Ultra-Low Guard | Float | `0..100` | linear | `70` | `%` | `15 ms` | Adv Tab IV | Сила защиты/перераспределения энергии ниже `58 Hz`. |
| `ADV_REG_CHORD_ASSIST` | Chord Assist | Float | `0..100` | linear | `60` | `%` | `15 ms` | Adv Tab IV | Сила ослабления clip/starve и повышения CORE для аккордов; усиливается в `CHORD`. |
| `ADV_REG_LEAD_SMOOTH` | Lead Smooth | Float | `0..100` | linear | `60` | `%` | `15 ms` | Adv Tab IV | Смягчение верха и снятие starve на лидах. |
| `ADV_REG_ATTACK_MS` | Brain Attack | Float | `4..30` | log | `10` | `ms` | `40 ms` | Adv Tab IV | Время атаки весов регистра. |
| `ADV_REG_RELEASE_MS` | Brain Release | Float | `50..250` | log | `140` | `ms` | `40 ms` | Adv Tab IV | Время отпускания весов регистра. |
| `ADV_REG_BLANK_MS` | Pick Blank | Float | `2..12` | linear | `6` | `ms` | `15 ms` | Adv Tab IV | Pick-transient blanking детектора. |

## 8. Advanced Tab V — `AMP INTERFACE & ROUTING` (`5 ADV_*` + `SYS_MIDI_CHANNEL`)

| ID | Display Name | Type | Range | Skew / Taper | Default | Unit | Smoothing | UI Location | Physical Role |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `ADV_AMP_PROFILE` | Amp Profile | Choice | `0=Modern (5150), 1=Dark (Diezel), 2=Crunch (Marshall), 3=Flat (Direct)` | discrete | `0` | — | `20 ms` coefficient xfade | Adv Tab V | Выбирает выходной ZDF-фильтр/импедансный профиль. |
| `ADV_STACK_ORDER` | Stack Order | Choice | `0=Clank -> Boil, 1=Boil -> Clank, 2=Parallel` | discrete | `0` | — | `20 ms` topology xfade | Adv Tab V | Порядок каналов; `Parallel` смешивает их внутри OS. При одном включённом канале не влияет. |
| `ADV_BOIL_LATCH` | Boil Latch | Bool | `false=Momentary, true=Latch` | discrete | `true` | — | n/a | Adv Tab V | Определяет, фиксируется ли `CORE_BOIL_ON` нажатием или активен только при удержании. |
| `ADV_OVERSAMPLING` | Oversampling | Choice | `0=2x, 1=4x` | discrete | `1` | — | `20 ms` topology xfade | Adv Tab V | Выбирает единый HIIR-домен и сообщаемую latency. |
| `ADV_STEREO_MODE` | Stereo Mode | Choice | `0=Mono Sum, 1=Dual Mono` | discrete | `0` | — | `8 ms` linear xfade | Adv Tab V | Mono Sum: wet `(L+R)/2`; Dual Mono: независимые идентичные процессоры L/R. На моно-входе не влияет. |

Шестой контрол вкладки — `SYS_MIDI_CHANNEL`; его единственная каноническая строка находится в §3, `UI Location=Adv Tab V`. Повторная APVTS-запись запрещена. `MIDI_CC_MAP` является non-APVTS state и описан в §9.

## 9. Состояние вне APVTS

| State | Хранилище | Назначение |
| :--- | :--- | :--- |
| `UI_SCALE` | `PropertiesFile` | Масштаб окна `85/100/115/130/150%`. |
| `TOOLTIPS` | `PropertiesFile` | Включение подсказок. |
| `MIX_LOCK` | plugin `ValueTree`, non-audio | Блокировка `SYS_MIX`; не создаёт второй параметр. |
| `MIDI_CC_MAP` | plugin `ValueTree`, non-audio | Таблица `channel-independent CC -> APVTS ID`, плюс режим Learn. |
| `A/B` | plugin `ValueTree`, non-audio | Два полных снимка параметров и служебные операции копирования. |

Запрещены APVTS-ID для этих сущностей и любые дубли `SYS_MIDI_CHANNEL`.

## 10. Hard-bypass и Null Test

- Условие: `CORE_CLANK_ON=false && CORE_BOIL_ON=false` после завершения линейного `8 ms` complementary crossfade.
- Переход: `out=(1-t)·dry+t·wet`, затем состояния сбрасываются; в bypass не выполняется ни один DSP-узел.
- Установившийся bypass: `out[n] = in[n]` для каждого канала, побитово, без `SYS_MIX`, `SYS_OUTPUT`, Amp Interface, SafetyLimiter и OS-latency.
- Поддерживаемые bypass-раскладки имеют одинаковое число входных и выходных каналов; лишние выходные каналы равны нулю.
- `Null Test == 0.0` определён как `max(abs(out-in)) == 0.0f` после перехода; во время перехода и при активном канале bypass не действует.
- Параметры, не влияющие на звук в hard-bypass, проверяются `Dead-Control` только в активной конфигурации; изменение параметров в bypass не является ошибкой.
