# RFC — DSP-архитектура TENEBRAE (Итерация 1A)

**Статус:** математический контракт фазы `A`; боевой C++ не реализован.  
**Область:** Stage 0, единый HIIR-домен, `CLANK`, `BOIL/SUB/FOLD`, `CORE`, `REGISTER`, Amp Interface, safety и инварианты проверки.

## 1. Нотация и общие законы

- `fs` — частота хоста; `fs_os = R·fs`, где `R ∈ {2,4}`.
- `x[n]` — вход в текущем домене; `t` — время; `sat(u)=u/(1+|u|)`.
- Все нелинейности и ADAA считаются в `double`; буферы ввода-вывода остаются `float`.
- Любая асимметричная функция удовлетворяет Zero-Point Law: `f0(x)=f(x)-f(0)` для текущих параметров.
- Все stateful-блоки сбрасываются при `prepare`, смене OS/топологии и после hard-bypass; `NaN/Inf` вызывает reset состояния блока.
- Параметрическое сглаживание выполняется на каждом отсчёте: уровни `15 ms`, частоты/времена `40 ms`; переключения — линейные crossfade `8/20 ms`.
- Ветка, параллельная ADAA1, получает один `D(z)=(1+z^-1)/2` на каждый активный последовательный ADAA1; параллельные ADAA1 считаются одной задержкой.

## 2. Сигнальный граф

```text
IN -> hard-bypass selector
       └─ active:
          mono/dual-mono -> DC20 -> InputTrim -> Gate -> De-Humbucker -> GuardLPF
               -> PickAttack -> MudCut -> s[n]
                                      ├─ RegisterBrain sidechain (0 ms audio latency)
                                      └─ HIIR Up(R)
                                           ├─ dry reference d4[n]
                                           ├─ CLANK C(...)
                                           └─ BOIL B(...) + LR4 CORE K(...)
                                           -> routing/mix inside fs_os
                                      -> HIIR Down(R)
                                      -> PUSH -> Amp Interface -> SYS_OUTPUT
                                      -> SafetyLimiter -> OUT
```

- Hard-bypass выполняется до любого фильтра и копирует сэмплы побитово.
- `SYS_MIX` смешивает `dry` и `wet` до `HIIR Down`; обе ветки уже находятся в одном `fs_os`-домене и проходят один и тот же down-filter.
- Stage-0 выход `s[n]` является dry-reference: `SYS_MIX=0` сохраняет DI Sculpt, но не проходит нелинейные каналы.
- `Mono Sum`: `s=(L+R)/2`, один процессор, результат дублируется на L/R. `Dual Mono`: два идентичных независимых процессора.
- `RegisterBrain` читает `s[n]` и управляет коэффициентами следующего блока; аудио-задержки он не добавляет.

## 3. Единый HIIR-домен и фаза

### 3.1 Oversampling

- Используется header-only HIIR Laurent de Soras: `UpSampler2x`/`DownSampler2x`, собранные в цепочку `R=2` или `R=4`.
- SIMD-путь — только SSE2; рабочие буферы `alignas(16)`. Флаги `-mavx`, `-mavx2`, `-march=native` запрещены.
- Один экземпляр up/down обслуживает dry, CLANK, BOIL, CORE и routing. Второй oversampler запрещён.
- Latency `L_HIIR(R, fs)` сообщается хосту через PDC и измеряется импульсом; при смене `R` latency обновляется до обработки нового блока.

### 3.2 ADAA1

Для memoryless `f` с первообразной `F`:

```text
Δ = x[n] - x[n-1]
|Δ| <= 1e-5: y[n] = f((x[n] + x[n-1]) / 2)
otherwise:   y[n] = (F(x[n]) - F(x[n-1])) / Δ
```

- Fallback использует midpoint, сохраняя ожидаемую задержку `0.5` отсчёта.
- Для смещённой функции `f_b(x)=f(x+b)-f(b)` первообразная равна `F_b(x)=F(x+b)-x·f(b)`.
- В линейном приближении ADAA1 соответствует boxcar `D(z)=(1+z^-1)/2`; этот FIR добавляется только параллельной линейной ветке.
- `CORE` получает один `D` относительно ADAA1-ветки BOIL. Dry получает `D^k`, где `k` — число последовательных ADAA1 на выбранном wet-маршруте: `0/1/2`; при Parallel `k=1`.
- Компенсация проверяется не только фазой, но и 50/50 ripple-тестом линейной конфигурации: `100 Hz–14 kHz`, ripple `< 0.5 dB`.

## 4. Базовые линейные фильтры

Все динамические HP/LP/Bell/Shelf используют Cytomic TPT/ZDF SVF. Для частоты `fc`, `Q` и текущей частоты дискретизации:

```text
g = tan(pi·fc/fs)
k = 1/Q
a1 = 1 / (1 + g·(g + k))
a2 = g·a1
a3 = g·a2
v3 = x - ic2
v1 = a1·ic1 + a2·v3
v2 = ic2 + a2·ic1 + a3·v3
ic1' = 2·v1 - ic1
ic2' = 2·v2 - ic2
low = v2
band = v1
high = x - k·v1 - v2
```

`ic1'`, `ic2'` становятся состояниями следующего отсчёта. Коэффициенты допускают по-сэмпловую модуляцию без Direct-Form instability. Bell/Shelf получаются линейным смешиванием `low/band/high` с gain `A=10^(G/20)`.

## 5. Stage 0

### 5.1 DC Blocker и Input Trim

```text
Rdc = 1 - 2·pi·20/fs
y[n] = x[n] - x[n-1] + Rdc·y[n-1]
s1[n] = 10^(ADV_INPUT_TRIM/20) · y[n]
```

### 5.2 Input Gate

- Детектор: `e=abs(s1)`, attack `0.5 ms`, release `ADV_GATE_RELEASE`.
- Порог открытия `T+3 dB`, закрытия `T`; `T=ADV_GATE_THRESH`.
- Gain следует бинарному состоянию линейным one-pole: attack `1 ms`, release `ADV_GATE_RELEASE`; полностью закрытый gate умножает сигнал на `0`.
- При `ADV_GATE_ENABLE=false` gate заменяется unity.

### 5.3 De-Humbucker RLC Morph

Физическая база Лемме — нагруженная RLC-цепь, то есть second-order low-pass с резонансом. Контракт расширяет её минимально-фазовым биквадратом, чтобы морфинг полюсов и нулей оставался устойчивым:

```text
H(s) = K · (s² + (ωz/Qz)·s + ωz²) / (s² + (ωp/Qp)·s + ωp²)
K = ωp² / ωz²
```

`H(0)=1`; полюсы и нули находятся в LHP. Параметры морфируются в логарифмических координатах:

```text
p(m) = p_humbucker · (p_voice / p_humbucker)^m
Q(m) = Q_humbucker · (Q_voice / Q_humbucker)^m
m = 1 - (1 - CORE_TIGHT/100) · (1 - ADV_DEHUM_MIX/100)
```

| Профиль | `fp` | `Qp` | `fz` | `Qz` |
| :--- | ---: | ---: | ---: | ---: |
| Humbucker source | `3000 Hz` | `1.00` | `20000 Hz` | `0.707` |
| P90 | `3900 Hz` | `1.80` | `20000 Hz` | `0.707` |
| Single | `4800 Hz` | `2.40` | `20000 Hz` | `0.707` |
| Bass VI | `2600 Hz` | `1.40` | `20000 Hz` | `0.707` |

- `fz=20 kHz` аппроксимирует all-pole-модель Лемме; отдельный guard LPF не позволяет нулю стать «полкой».
- Дискретизация — TPT/bilinear с prewarp; фазовый отклик остаётся минимально-фазовым, без allpass-инверсии и пространственной гребёнки.
- `ADV_DEHUM_VOICE` меняет целевые `fp/Qp`; `ADV_DEHUM_MIX` и `CORE_TIGHT` оба влияют на `m`.

### 5.4 Guard LPF

Однополюсный TPT LPF, `fc=8000 Hz`:

```text
g = tan(pi·8000/fs)
a = g/(1+g)
y[n] = a·x[n] + (1-a)·y[n-1]
```

### 5.5 Pick-Attack Transient Shaper

- In-line ZDF Bell: `fc=3200 Hz`, `Q=0.80`.
- Огибающая входа: attack `0.2 ms`, release `15 ms`; `r=sat(e/0.25)`.
- Gain: `G_pick_dB = 9 · (ADV_PICK_ATTACK/100) · r`.
- На установившемся сигнале gain стремится к нулю; параллельный HPF не используется.

### 5.6 Dynamic Mud Cut

- In-line ZDF Bell: `fc=320 Hz`, `Q=0.90`.
- Огибающая полосы `250–400 Hz`: attack `3 ms`, release `60 ms`; `r=sat(e_band/0.20)`.
- Gain: `G_mud_dB = -9 · (ADV_MUD_CUT/100) · r`.

## 6. Канал CLANK

Пусть `c=CORE_CLANK/100`, `a=ADV_CLANK_ASYM/100`, `k=ADV_CLANK_KNEE/100`.

### 6.1 Pre-HPF

```text
ADV_TIGHT_FREQ_LINK=true:  fc = 60 · (650/60)^(CORE_TIGHT/100)
ADV_TIGHT_FREQ_LINK=false: fc = ADV_HPF_MANUAL
```

Используется ZDF SVF HPF, `Q=0.707`. `CORE_TIGHT` при linked-режиме управляет частотой; при unlinked — сохраняет влияние через De-Humbucker macro.

### 6.2 Mid-Clank Bell

- `fc=ADV_CLANK_FREQ`, `Q=1.10`, `G_dB=12·c`.
- `CORE_CLANK` масштабирует gain; `ADV_CLANK_FREQ` задаёт центр.

### 6.3 LED-образный асимметричный клиппер

```text
g  = 1 + 9·c
gp = g·(1 + a)
gn = g·(1 - a)
q(u;k) = (1-k)·clamp(u,-1,1) + k·tanh(u)
f(x)  = q(gp·x;k), x >= 0
        q(gn·x;k), x < 0
```

Первообразные:

```text
C(u) = -u,                 u < -1
       u²/2,               |u| <= 1
       u - 1/2,             u > 1
T(u) = log(cosh(u))
Q(u) = (1-k)·C(u) + k·T(u)
```

- Dynamic bias: `b=b0·(1-r)`, `b0=0.25·a`; `r` — огибающая входа с attack `1 ms`.
- Recovery: `tau_rec=80·(1-s)²+2 ms`, `s=ADV_CLANK_SAG/100`; большее значение быстрее восстанавливает bias.
- Функция клиппера: `f_b(x)=f(x+b)-f(b)`; ADAA1 работает по `f_b` и `Q` в `double`.
- Нулевой вход при любых параметрах даёт точный ноль; ниже `-75 dBFS` bias дополнительно плавно уходит в ноль.

### 6.4 Post-Clip Anti-Fizz

ZDF SVF LPF, `fc=ADV_FIZZ_LPF`, `Q=0.707`, затем DC blocker `20 Hz`. Этот фильтр стоит до Amp Interface и до любого усилителя.

## 7. Канал BOIL

`b=CORE_BOIL/100`, `w=CORE_WEIGHT/100`, `m=CORE_FUZZ_MODE`. Все три режима завершаются `ADV_FUZZ_TONE` LPF и `ADV_BOIL_GAIN`.

### 7.1 Режим `BOIL` — Starved Voltage-Sag

Состояние шины `V_rail` и номинал `V_nom=ADV_STARVE_VOLT/100`:

```text
V_rest = max(0.08, V_nom·(1 - 0.55·b))
depth  = b·(0.35 + 0.65·w)
V_tgt  = max(0.08, V_rest·(1 - 0.75·depth·sat(e/0.25)))
```

- При `V_tgt<V_rail`: attack `1.5 ms`; иначе recovery `20+100·(1-b) ms`.
- `V_rail` ограничен снизу `0.08`; вход и все коэффициенты ограничены конечными значениями.
- Dynamic bias: `beta=0.30·(1-V_rail)`.
- Drive: `g=1+11·b`.

Нелинейность с текущим `V=V_rail`:

```text
f(x) = tanh((g·x + beta)/V) - tanh(beta/V)
F(x) = (V/g)·log(cosh((g·x + beta)/V)) - x·tanh(beta/V)
```

`f(0)=0`; ADAA1 использует `F`. Статический DC компенсируется мгновенно вычитанием `f(0)`, затем следует 2-pole DC blocker `20 Hz` (два TPT HPF, `Q=0.5412` и `1.3066`).

Sputter gate:

```text
s = ADV_SPUTTER_GATE/100
T = -60 + 36·s + 12·w dBFS
H = 4 + 2·s dB
open  if e > T + H
close if e < T
```

- Переход gain: attack `2 ms`, release `20 ms`.
- Soft deadzone: `dz=0.02+0.10·s·w`; `dead(x)=x·sat(|x|/dz)`.
- Отдельный noise gate закрывает выход ниже `-78 dBFS`; его release `30 ms`.

### 7.2 Режим `SUB` — OC-2/CMOS и Harmonic Weight

1. Вход проходит 4-pole HPF `ADV_SUB_HPF`: два ZDF HPF с `Q=0.5412` и `1.3066`; default `38 Hz` исключает `20.6 Hz` blocking distortion.
2. `RegisterBrain` передаёт оценку `f0` и фазу `theta_f` без аудио-задержки. Делитель OC-2: `theta_sub=theta_f/2`, `s_sub=sin(theta_sub)`.
3. Harmonic Weight: `h=0.5·sin(2·theta_f)+(1/3)·sin(3·theta_f)`.
4. Низкорегистровый crossfade:

```text
w_low = 0.5·(1 - tanh((f0 - 58)/4)) + guard   # guard из §9.4, затем sat
sub   = (1-w_low)·s_sub + w_low·h
```

5. `+1 oct` rectifier: `r=abs(x_hp)`; DC удаляется `20 Hz` blocker; `o=ADV_SUB_OCT_UP/100`.
6. CMOS-образный fuzz: `f_cmos=tanh((1+7·b)·x_hp)`; итог до тона:

```text
u_sub = (1-o)·sub + o·r
y_sub = (1-w)·f_cmos + w·u_sub
```

`CORE_WEIGHT` увеличивает долю `sub`; `ADV_SUB_OCT_UP` — rectifier; `ADV_SUB_HPF` сохраняет физическое влияние во всём диапазоне.

### 7.3 Режим `FOLD` — Lockhart Wavefolder

Одна memoryless-ячейка Lockhart используется с ADAA1; каскад из нескольких ADAA не применяется, чтобы задержка оставалась одной `0.5`-отсчётной.

```text
R=15 kOhm; Is=1e-17 A; Vt=0.025864 V; Af=1; n=1
B1=1/Vt
B2=2·Af·B1/R
D1=Is·B1
A1=2·Af/R
L(x)=sign(x)
zL(x)=ln(D1·R) + L(x)·(B1+B2·R)·x
Omega(z): Omega + ln(Omega) = z
fL(x)=A1·R·x - L(x)·Vt·Omega(zL(x))
FL(x)=0.5·A1·R·x² - n·Vt/(2·(B1+B2·R)) · Omega(zL(x))·(Omega(zL(x))+2)
```

Переход от Lambert-W к Wright-Omega: `W(a·exp(b))=Omega(ln(a)+b)`; поэтому в `zL` используется `ln(D1·R)`, а не `D1·R·exp(...)`. Численная производная `FL` совпадает с `fL` в контрольных точках до `1e-10`.

Drive и симметрия:

```text
g = 1 + 7·w
q = 0.35·ADV_FOLD_SYM/100
f(x) = fL(g·x + q) - fL(q)
F(x) = FL(g·x + q)/g - x·fL(q)
```

`f(0)=0`; `F` подаётся в ADAA1. Выход проходит DC blocker `20 Hz`.

Wright-Omega approximation:

```text
z < -3.341459552768620: omega0 = exp(z)
-3.341459552768620 <= z < 8:
    omega0 = 0.631318346429682
            + z·(0.363195263804445
            + z·(0.04775931364975583
            + z·(-0.001314293149877800)))
z >= 8: omega0 = z - ln(z)
omega_{j+1} = omega_j - (omega_j - exp(z - omega_j))/(omega_j + 1), j=0..2
omega = omega3
```

- Выполняются ровно три Newton-шага; вход `z` ограничивается конечным диапазоном.
- План Итерации 3A: сравнить Lockhart+ADAA1 с `sin(k·pi·tanh(g·x))` по `ns/sample`, RMS error, THD, aliasing `>8 kHz` и OOD.
- Lockhart остаётся основным кандидатом, если стоимость не выше `1.5×` эталона при лучшем спектре; иначе решение фиксируется отдельным RFC, а не заменяется молча.

## 8. `CORE`, LR4 и routing

`x4` — вход BOIL в OS-домене, `fx=ADV_CORE_XOVER`, `c=CORE_CORE/100`.

```text
l = LR4_LP(x4, fx)
h = LR4_HP(x4, fx)
u_B = l + (1-c)·h
u_K = h
k_lin = K(h)
k_aligned = D(k_lin)
B_total(x4) = B(u_B) + c·k_aligned
```

- LR4 — два последовательных Butterworth 2-pole SVF с `Q=0.707`; сумма LP+HP образует allpass, а не инверсию фазы.
- `K` — линейный Clank Core: ZDF HPF `800 Hz`, Bell `+3 dB @ 2.2 kHz`, LPF `3.0 kHz`; нелинейности в `K` нет.
- `CORE=0`: фузз получает `l+h`; `CORE=100`: фузз получает low-band, Core — high-band.
- `ADV_BOIL_GAIN` применяется к `B_total`.

Routing:

```text
Clank -> Boil: y = B_total(C(x4))
Boil -> Clank: y = C(B_total(x4))
Parallel:      y = 0.5·C(x4) + 0.5·gB·B_total(x4), если оба канала ON
```

- Если включён один канал, коэффициент `0.5` не применяется.
- `ADV_STACK_ORDER` имеет физический смысл при двух включённых каналах; при одном канале трактуется как условно неактивный.
- `SYS_MIX`: `y_mix=(1-mix)·dry_aligned + mix·y`; `dry_aligned=D^k(dry)`.

## 9. `RegisterBrain`

### 9.1 Быстрый контур

- Четыре ZDF-полосы: `<65`, `65–180`, `180–650`, `>650 Hz`; энергии сглаживаются attack/release.
- Spectral Tilt: `tilt_dB=10·log10(E_>350/E_<350)`, где граница `350 Hz` — ZDF split.
- 4-band SFM считается по четырём сглаженным энергиям:

```text
SFM = exp((ln(E1+eps)+ln(E2+eps)+ln(E3+eps)+ln(E4+eps))/4)
      / ((E1+E2+E3+E4)/4+eps)
eps = 1e-12
```

- Все признаки нормируются к `[0,1]`; выход контура доступен на каждом hop.

### 9.2 Медленный/периодический контур YIN

- Вход `s[n]` проходит anti-alias ZDF LPF с `fc_aa=0.45·fs/D` и децимацию `D=4` для `44.1/48 kHz`, `D=8` для `>=88.2 kHz`; анализ остаётся в диапазоне примерно `11–24 kHz`.
- Окно `W=25–30 ms`, hop `2–4 ms`; анализ выполняется в заранее выделенном кольцевом буфере.
- Диапазон поиска `f0=30..1000 Hz`; CMNDF:

```text
d(tau) = sum(j=0..W-1) (x[j] - x[j+tau])²
d'(tau) = d(tau) / ((1/tau)·sum(j=1..tau) d(j)), tau > 0
d'(0) = 1
```

- `tau*` — первый локальный минимум ниже `0.10`; при отсутствии — глобальный минимум. Параболическая интерполяция даёт `f0`.
- Pick-transient blanking: при превышении transient threshold признаки и YIN замораживаются на `ADV_REG_BLANK_MS`; калибровочный диапазон `4–8 ms`, реестр допускает `2–12 ms`.
- При `f0=36 Hz` окно `30 ms` содержит около `1.08` периода: YIN-оценка там считается низкоуверенной. В этом случае `w_sub` ограничивается быстрым `<65 Hz` контуром, а `periodicity` не используется для отключения защиты.
- `RegisterBrain` не добавляет задержку аудио; оценки применяются к следующему hop с параметрическим сглаживанием.

### 9.3 Веса и решения

```text
z_sub   = 4·r_sub   - 2·periodicity
z_riff  = 4·r_riff  - 1·SFM
z_chord = 5·(1-periodicity) + 2·SFM + 1·r_mid
z_lead  = 4·r_high  + 2·periodicity - 1·r_sub
w = softmax(ADV_REG_SENS/100 · z)
```

- `periodicity=1-min(d')`; `r_sub/r_riff/r_mid/r_high` — доли энергии полос.
- `SMART`: `w=(w_sub,w_riff,w_chord,w_lead)`.
- `CHORD`: `z_chord += 3·ADV_REG_CHORD_ASSIST/100`; остальные веса сохраняются, но chord получает приоритет.
- `RAW`: адаптивные веса не применяются; `RegisterBrain` не управляет фильтрами/drive, но продолжает поставлять `f0` для фазового делителя `SUB`.
- Сглаживание весов: attack `ADV_REG_ATTACK_MS`, release `ADV_REG_RELEASE_MS`.
- Шмитт: смена класса только при `w_candidate-w_current > 0.08` два hop подряд; иначе класс удерживается.
- `ADV_REG_ULTRALOW` масштабирует `w_sub` ниже `58 Hz`; `ADV_REG_CHORD_ASSIST` — ослабление clip/starve и рост CORE; `ADV_REG_LEAD_SMOOTH` — смягчение верхнего Bell и снятие starve.

### 9.4 Применение весов к DSP

```text
u = ADV_REG_ULTRALOW/100
a = ADV_REG_CHORD_ASSIST/100
l = ADV_REG_LEAD_SMOOTH/100
guard          = u·w_sub
w_low          = sat(0.5·(1-tanh((f0-58)/4)) + guard)
clip_scale     = 1 - 0.60·a·w_chord
starve_scale   = (1 - 0.70·a·w_chord)·(1 - 0.80·l·w_lead)
core_boost     = 0.25·a·w_chord
lead_bell_cut  = 6·l·w_lead dB
riff_drive     = 1 + 0.15·w_riff
```

- `guard` умножает частоту Pre-HPF на `1+0.5·guard` и добавляется к `w_low` в `SUB`.
- `clip_scale` умножает drive CLANK/BOIL; `riff_drive` — только drive CLANK.
- `starve_scale` умножает `depth` в `BOIL`.
- `core_boost` добавляется к `c=CORE_CORE/100` с итоговым `sat`.
- `lead_bell_cut` вычитается из Mid-Clank Bell.
- В `RAW` все перечисленные коэффициенты равны нейтральным: `guard=0`, `clip_scale=1`, `starve_scale=1`, `core_boost=0`, `lead_bell_cut=0`, `riff_drive=1`.

## 10. Amp Interface и выход

`PUSH` применяется после HIIR Down: `p=10^(CORE_PUSH/20)`. Профили — ZDF-цепочки без нелинейности:

| Профиль | Фильтры |
| :--- | :--- |
| Modern (5150) | HPF `75 Hz Q0.707`; low-shelf `+2 dB @110 Hz`; Bell `+2.5 dB @2.2 kHz Q1.0`; LPF `9 kHz Q0.707`. |
| Dark (Diezel) | HPF `60 Hz`; low-shelf `+3 dB @90 Hz`; Bell `-2 dB @700 Hz Q0.8`; Bell `+1.5 dB @3.2 kHz`; LPF `7.5 kHz`. |
| Crunch (Marshall) | HPF `80 Hz`; Bell `+2 dB @120 Hz`; Bell `+3 dB @1.2 kHz Q0.9`; LPF `6.5 kHz`. |
| Flat (Direct) | Unity; ни один фильтр не добавляется. |

`SYS_OUTPUT` применяется после профиля. `SafetyLimiter` — memoryless soft limiter:

```text
knee=0.80; ceiling=10^(-0.1/20)
|x| <= knee: y=x
otherwise:  y=sign(x)·(knee+(ceiling-knee)·tanh((|x|-knee)/(ceiling-knee)))
```

SafetyLimiter не работает в hard-bypass, чтобы не нарушить `Null Test == 0.0`.

`Zero-Idle Hibernation`: сон после `>=2.0 s`, если вход `< -96 dBFS` и выход `< -100 dBFS`; состояния сбрасываются. Пробуждение — за `0` сэмплов, без fade-in.

## 11. Инварианты и тестовые гейты

| Гейт | Требование |
| :--- | :--- |
| Hard-bypass | `max(abs(out-in)) == 0.0f` после `8 ms`; побитово, без OS-latency. |
| Silence | Пик `< -120 dBFS` при свипе всех параметров и асимметрий. |
| Phase/Mix | 50/50 linear ripple `< 0.5 dB`, `100 Hz–14 kHz`. |
| Finite | `non_finite_count == 0`; reset-путь проверен на `NaN/Inf`. |
| Dead-Control | Каждый из `48` параметров изменяет метрику в допустимом контексте. |
| Register | `0` сэмплов аудио-задержки sidechain; YIN работает на decimated ring buffer. |
| Multi-SR × Block | `44.1..192 kHz` × `16..4096`, одинаковый результат с точностью до заданного допуска. |
| CPU | `RTF < 0.025 @ 96 kHz`, `4x`, stereo, один поток. |
| Hibernation | Не менее трёх циклов sleep/wake; wake без потери первого сэмпла. |

## 12. CPU-бюджет

Бюджет одного ядра для `96 kHz`, `4x`, stereo, `Dual Mono`; общий предел `25 ms` на секунду аудио.

| Узел | Доля | Максимум |
| :--- | ---: | ---: |
| Stage 0 | `8%` | `2.0 ms` |
| RegisterBrain | `16%` | `4.0 ms` |
| HIIR Up/Down | `10%` | `2.5 ms` |
| CLANK | `14%` | `3.5 ms` |
| BOIL/SUB/FOLD | `26%` | `6.5 ms` |
| CORE/routing/mix | `8%` | `2.0 ms` |
| Amp/output/safety | `4%` | `1.0 ms` |
| Headroom | `14%` | `3.5 ms` |

Бюджет не разрешает аллокации, mutex, `juce::String` или виртуальные вызовы в `processBlock`. При превышении сначала уменьшается частота YIN hop в пределах `2–4 ms`, затем принимается отдельное решение по FOLD; это не меняется неявно.

## 13. Решения по вопросам Итерации 0

- Основная ветка: `main`.
- Плата на холсте: `702.5×648.0 px`; масштаб `0.534653`.
- Крутилки рисуются по эталону `Ø168 px` в координатах фрейма, то есть `~89.8 px` на холсте; сокет `Ø71 px` не является размером спрайта.
- Top Bar отделяется золотой линией и мягкой тенью вниз.
- LED рисуются аддитивно поверх негорящих запечённых линз.

## 14. Источники

- HIIR, Laurent de Soras: <https://ldesoras.free.fr/prod.html#hiir>.
- Cytomic TPT SVF: <https://cytomic.com/files/dsp/SvfLinearTrapOptimised2.pdf>.
- H. Lemme, *The Secrets of Electric Guitar Pickups*: <http://www.buildyourguitar.com/resources/lemme/>.
- A. de Cheveigné, H. Kawahara, *YIN, a fundamental frequency estimator for speech and music*, JASA 111(4), 2002.
- NeuralAmpModelerCore v0.7.0: <https://github.com/sdatkinson/NeuralAmpModelerCore>.
- Lockhart reference equations: <https://github.com/danmohd/LockhartWavefolderJUCE> и <https://github.com/maurizdeb/CutTheMooog>.
- Wright Omega: Corless & Jeffrey, *The Wright omega function*, 2002.

Формулы Lockhart приведены как математический контракт; исходный код reference-репозиториев в TENEBRAE не переносится.
