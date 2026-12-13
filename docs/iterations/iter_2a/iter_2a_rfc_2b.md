# RFC 2B — C++20 implementation contract for Pole A (`DI Sculpt`, `CLANK`, `PUSH`, `Amp Interface`)

**Источник калибровки:** `src/scripts/proto_clank_2a.py` (Итерация 2A).  
**Статус:** контракт для фазы `2B`; боевой C++ в 2A не менялся.  
**Границы:** только Полюс A; `BOIL/SUB/FOLD/CORE/RegisterBrain` остаются на Итерации 3B.

## 1. Общие законы

- Все состояния, коэффициенты, ADAA1 и накопления — `double`; аудио-буферы — `float`.
- Один HIIR-домен `4x` (`UpSampler2xSse` ×2 / `DownSampler2xSse` ×2), `alignas(16)`.
- Параметры передаются через `ParameterSnapshot` один раз на блок; сглаживание — на каждом отсчёте: уровни `15 ms`, частоты/времена `40 ms`.
- Ноль аллокаций, мьютексов и `juce::String` в `processBlock`.
- Любая нелинейность удовлетворяет Zero-Point Law: `f0(x)=f(x)-f(0)`; на цифровом нуле выход строго `0`.
- `ScopedNoDenormals` на стороне processor; `std::isfinite` reset любого блока.

## 2. Классы и файлы

### 2.1 `src/dsp/zdf_svf.h`

```cpp
struct ZdfSvf {
    double g{}, k{}, a1{}, a2{}, a3{}, ic1{}, ic2{};
    void setLowpass (double fc, double q, double fs);
    void setHighpass(double fc, double q, double fs);
    void setPeak    (double fc, double q, double gainDb, double fs);
    float processLow (float x) noexcept;
    float processHigh(float x) noexcept;
    float processBand(float x) noexcept;
    void reset() noexcept;
};
```

- TPT-уравнения строго из RFC 1A §4:

```text
g = tan(pi*fc/fs); k = 1/Q
a1 = 1/(1 + g*(g + k)); a2 = g*a1; a3 = g*a2
v3 = x - ic2
v1 = a1*ic1 + a2*v3
v2 = ic2 + a2*ic1 + a3*v3
ic1 = 2*v1 - ic1; ic2 = 2*v2 - ic2
low = v2; band = v1; high = x - k*v1 - v2
```

- Bell/Shelf реализуются линейной комбинацией `low/band/high` с `A=10^(G/20)`; коэффициенты допускают по-сэмпловую модуляцию.
- Для `2B` применить `setLowpass/Highpass` и `Peak` с фиксированными коэффициентами на блок, обновление — только при изменении параметров.

### 2.2 `src/dsp/di_sculpt_stage.h`

Порядок: `DC20 -> InputTrim -> Gate -> De-Humbucker -> GuardLPF -> MudCut -> PickAttack`.

| Узел | Реализация | Константы 2A |
| :--- | :--- | :--- |
| DC blocker | 2-pole TPT HPF | `20 Hz`, `Q 0.5412/1.3066` |
| Input trim | `10^(ADV_INPUT_TRIM/20)` | `-12..+12 dB` |
| Gate | детектор attack `0.5 ms`, release `ADV_GATE_RELEASE`; гистерезис `5 dB`; gain attack `1.5 ms` | закрытие в ноль |
| De-Humbucker | минимально-фазный биквадрат `H(s)=K(s²+(ωz/Qz)s+ωz²)/(s²+(ωp/Qp)s+ωp²)` | см. §3 |
| Guard LPF | 1-pole TPT | `8 kHz` |
| Mud Cut | in-line dynamic bell `320 Hz`, `Q 0.90`, `-9 dB` при `MUD_CUT=100`, огибающая attack `3 ms` / release `60 ms`, `r=tanh(e/0.20)` | `G=-9·r·MUD_CUT/100` |
| Pick Attack | in-line dynamic bell `3.2 kHz`, `Q 0.85`, `+9 dB` при `PICK_ATTACK=100`; `r` из быстрой (`0.2/10 ms`) и медленной (`20/120 ms`) огибающих | `G=+9·r·PICK/100` |

- `m = 1 - (1 - TIGHT/100)·(1 - DEHUM_MIX/100)`.
- `fp(m)=fp_src·(fp_voice/fp_src)^m`, `Qp(m)=Qp_src·(Qp_voice/Qp_src)^m`; `fz=20 kHz`, `Qz=0.707`.
- Дискретизация — bilinear с prewarp по `fp/fz`; `K=ωp²/ωz²` даёт `H(0)=1`.

### 2.3 `src/dsp/clank_stage.h`

Порядок: `PreHPF -> MidBell -> HIIR Up(4x) -> Bias/ADAA1 -> AntiFizz LPF -> DC Blocker -> HIIR Down -> DriveComp -> PUSH`.

| Узел | Реализация | Константы 2A |
| :--- | :--- | :--- |
| Pre-HPF | 1-pole TPT HPF, `6 dB/oct` | `fc = 60 + 300·(TIGHT/100)^0.30` (60..360 Hz) |
| Mid-Clank | TPT bell, `Q 1.0` | `fc=ADV_CLANK_FREQ`, `G=12·CLANK/100 dB` |
| Clipper | LED-like `q(u;k)=(1-k)clamp(u,-1,1)+k·tanh(u)` | `g=1+9c`, `gp=g(1+a)`, `gn=g(1-a)`, `a=ASYM/100`, `k=KNEE/100` |
| Bias | `b=b0(1-r)·gate`, `b0=0.25a`, `r` огибающая attack `1 ms`, release `80(1-s)²+2 ms`; gate плавно 0 ниже `-75 dBFS` | `s=SAG/100` |
| ADAA1 | `y=(F(xn)-F(xn-1))/Δ`, midpoint при `|Δ|<=1e-5`; bias удерживается постоянным на интервале | `double` |
| Anti-Fizz | 2-pole TPT LPF; затем 2-pole DC blocker `20 Hz` | `fc=ADV_FIZZ_LPF` (3.5..10 kHz) |
| DriveComp | `1/(1+9c)` после down | компенсация громкости CLANK |
| PUSH | `10^(CORE_PUSH/20)` | `0..+20 dB` |

Первообразная клиппера (исправление RFC 1A):

```text
C(u) = -u - 0.5,  u < -1
       u²/2,       |u| <= 1
       u - 0.5,    u > 1
T(u) = log(cosh(u))            # logaddexp(u,-u) - log(2)
Q(u) = (1-k)·C(u) + k·T(u)
F(x) = Q(gp·x)/gp, x >= 0;  Q(gn·x)/gn, x < 0
F_b(x) = F(x+b) - x·f(b),  f_b(x)=f(x+b)-f(b)
```

- `gn` ограничен снизу `1e-4`; при `c<=1e-9` весь клиппер обходится (линейный режим).
- Параллельная dry-ветка при активном ADAA получает 2-tap `(1+z^-1)/2`; при `c=0` компенсация не применяется.
- `SYS_MIX` смешивает dry/wet строго внутри 4x-домена до down.

### 2.4 `src/dsp/amp_interface.h`

| Профиль | Секции | Trim |
| :--- | :--- | ---: |
| Modern (5150) | HPF `130 Hz` 2-pole; low-shelf `-1.5 dB @110 Hz`; bell `+1.8 dB @2.2 kHz Q1.0` | `0.0 dB` |
| Dark (Diezel) | HPF `60 Hz`; low-shelf `+2.0 dB @90 Hz`; bell `+2.2 dB @3.2 kHz Q0.9`; LPF `8.2 kHz` | `-0.5 dB` |
| Crunch (Marshall) | HPF `85 Hz`; bell `+3.0 dB @1.2 kHz Q0.9`; LPF `6.2 kHz` | `+4.0 dB` |
| Flat (Direct) | нет секций | `0.0 dB` |

- Переключение профилей — линейный кроссфейд `20 ms`; при одном профиле состояние второго сбрасывается.
- Профили — только ZDF-фильтры без нелинейности.

## 3. Откалиброванные константы De-Humbucker

| Профиль | `fp` | `Qp` | `fz` | `Qz` | Измеренный пик |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Humbucker source | `2100 Hz` | `1.05` | `20000 Hz` | `0.707` | hump `~2.1 kHz` |
| P90 | `3900 Hz` | `1.80` | `20000 Hz` | `0.707` | `3547 Hz` |
| Single | `4800 Hz` | `2.40` | `20000 Hz` | `0.707` | `4299 Hz` |
| Bass VI | `3300 Hz` | `1.40` | `20000 Hz` | `0.707` | `2804 Hz` |

- `Bass VI` поднят с RFC `2600 Hz` до `3300 Hz`, потому что bilinear-нуль `20 kHz` смещает максимум к `~0.86·fp`; цель — пик `2.6–2.9 kHz`.
- `Guard LPF 8 kHz` гарантирует `<= -32 dB @12 kHz` для всех голосов.

## 4. Целевые пресеты 2B

| Пресет | TIGHT | CLANK | PUSH | De-Hum | FIZZ | ASYM/KNEE/SAG |
| :--- | ---: | ---: | ---: | :--- | ---: | :--- |
| `A1 Loathe Clank` | 65% | 55% | +6 dB | Bass VI, 100% | 5.8 kHz | 35/45/50 |
| `A2 Modern Tight Boost` | 80% | 30% | +12 dB | Single, 100% | 6.2 kHz | 30/50/45 |
| `A3 Extreme Push` | 75% | 80% | +18 dB | P90, 100% | 6.0 kHz | 60/70/70 |

- `MUD_CUT` = 45/55/50%; `PICK_ATTACK` = 45/50/45%.
- `Amp Interface` выбирается автоматически под целевой усилитель: 5150 → Modern, Diezel → Dark, Marshall → Crunch.

## 5. Гейты приёмки 2B

| Гейт | Требование |
| :--- | :--- |
| Null/Bypass | `max(abs(out-in)) == 0.0` после `8 ms` |
| Silence | пик `< -120 dBFS`, DC `== 0` |
| 50/50 Phase | ripple `< 0.5 dB` при `CLANK=0` и `CLANK=50` |
| Aliasing | `ASR(4x+ADAA) < ASR(1x)`; `Ultra-HF(LPF) < Ultra-HF(no LPF)`; HF-control `7.0/7.3 kHz` улучшается `>= 15 dB` |
| De-Humbucker | пик каждой voice в `2.6–4.3 kHz`, подавление `2.1 kHz > 0.5 dB`, `12 kHz < 0 dB` |
| NAM Sub-Mud 5150 | `< 16.5%` и ниже baseline на всех 4 DI |
| Clank Band | рост `> +1 pp` в среднем и `> 0` на каждом усилителе |
| Presence/Clank | `<= 0.20` и рост `<= 0.065` |
| Amp Interface | CV центроида и Clank Band между усилителями ниже, чем с `Flat` |
| CPU | `RTF < 0.025 @ 96 kHz`, 4x, stereo (Полюс A без RegisterBrain) |

## 6. План переноса

1. `zdf_svf.h` + unit-тесты на совпадение АЧХ с Python-прототипом (`1e-6`).
2. `di_sculpt_stage` + `clank_stage` + `amp_interface` с `ParameterSnapshot`.
3. Подключить в `tenebrae_engine` вместо линейного wet passthrough; hard-bypass не трогать.
4. Прогнать `tenebrae_cli --null/--silence/--hiir-phase/--multi-sr`, `nam_reamp_cli`, `validate_iter_2b.py`.
5. Обновить `docs/SPEC.md`, `PARAMETER_REGISTRY` (если появятся новые константы), отчёт `iter_2b_report.md`.
