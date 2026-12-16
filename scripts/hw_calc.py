#!/usr/bin/env python3
"""
Deterministic Hardware Engineering Calculator (Zero LLM Mental Math).

Subcommands:
  trace    IPC-2221/IPC-2152 conservative PCB trace width & voltage drop
  via      Via current capacity & minimum parallel via count
  gate     MOSFET gate-drive resistor power, derating & switching loss estimate
  buck     Buck inductor ripple, peak current & output ripple voltage
  ntc-hys  10k/custom B-parameter NTC divider + LM393 hysteresis trip/release & ADC offset
  divider  Resistor voltage divider output & Thevenin impedance
  rc       RC low-pass filter cutoff frequency (-3dB)
  led      LED current-limiting resistor & actual current check
  creepage IPC-2221B Table 6-1 minimum conductor clearance/creepage by peak voltage

Zero external dependencies (Python 3 stdlib only).
"""

import argparse
import math


def cmd_trace(a):
    # IPC-2221 conservative formula (outer k=0.048, inner k=0.024)
    k = 0.048 if a.layer == 'outer' else 0.024
    b, c = 0.44, 0.725
    area_mils2 = (a.current / (k * (a.temp_rise ** b))) ** (1.0 / c)
    thickness_mil = a.oz * 1.378
    width_mil = area_mils2 / thickness_mil
    width_mm = width_mil * 0.0254
    # Copper resistivity at (25 + temp_rise) C: rho = 1.68e-8 * (1 + 0.00393 * dT)
    rho = 1.68e-8 * (1.0 + 0.00393 * a.temp_rise)
    area_m2 = (width_mm * 1e-3) * (a.oz * 35e-6)
    res_ohm = rho * (a.length_mm * 1e-3) / area_m2
    vdrop = res_ohm * a.current
    ploss = (a.current ** 2) * res_ohm
    print(f'[IPC-2221 Conservative Trace Sizing] I={a.current:.2f}A, dT={a.temp_rise:.1f}C, {a.oz}oz {a.layer}')
    print(f'  Min Width : {width_mm:.2f} mm ({width_mil:.1f} mil)')
    print(f'  Safe Rec. : {width_mm * 1.25:.2f} mm ({width_mil * 1.25:.1f} mil)  [+25% margin]')
    print(f'  Resistance: {res_ohm * 1e3:.2f} mOhm over {a.length_mm:.1f} mm')
    print(f'  V_drop    : {vdrop * 1e3:.1f} mV | I2R Loss: {ploss:.3f} W')


def cmd_via(a):
    # Plating thickness ~20um (0.8mil) standard JLCPCB; cylindrical copper cross-section
    t_mm = a.plating_um * 1e-3
    area_mm2 = math.pi * ((a.drill_mm / 2.0 + t_mm) ** 2 - (a.drill_mm / 2.0) ** 2)
    area_mils2 = area_mm2 / (0.0254 ** 2)
    # IPC-2221 outer-like cooling conservative factor for via barrel
    i_via = 0.048 * (a.temp_rise ** 0.44) * (area_mils2 ** 0.725)
    n_min = math.ceil(a.current / i_via)
    n_safe = math.ceil(n_min * 1.5)
    print(f'[Via Current Capacity] drill={a.drill_mm}mm, plating={a.plating_um}um, dT={a.temp_rise}C')
    print(f'  Per-Via Capacity : {i_via:.2f} A')
    print(f'  Min Vias ({a.current:.1f}A)  : {n_min} pcs')
    print(f'  Safe Rec. (1.5x) : {n_safe} pcs')


def cmd_gate(a):
    p_total = a.qg_nc * 1e-9 * a.vdd * a.fsw_khz * 1e3
    r_tot = a.r_ext + a.r_int + a.r_drv
    p_rext = p_total * (a.r_ext / r_tot)
    ratio = (p_rext / a.r_rated_w) * 100.0
    status = 'PASS (<=50% derating)' if ratio <= 50 else ('WARN (50-70%)' if ratio <= 70 else 'FAIL (>70% OVERSTRESSED!)')
    i_pk = a.vdd / r_tot
    print(f'[MOSFET Gate Drive Thermal Check] Qg={a.qg_nc}nC, VDD={a.vdd}V, fsw={a.fsw_khz}kHz')
    print(f'  Total Gate Power : {p_total * 1e3:.1f} mW | Peak Ig: {i_pk:.2f} A')
    print(f'  R_ext ({a.r_ext}R) Power: {p_rext * 1e3:.1f} mW / {a.r_rated_w * 1e3:.0f} mW rated ({ratio:.1f}%) -> {status}')
    if a.vbus and a.iload and a.qgd_nc:
        i_g_on = max(0.05, (a.vdd - a.vplat) / r_tot)
        i_g_off = max(0.05, a.vplat / r_tot)
        tr = a.qgd_nc * 1e-9 / i_g_on
        tf = a.qgd_nc * 1e-9 / i_g_off
        p_sw = 0.5 * a.vbus * a.iload * (tr + tf) * a.fsw_khz * 1e3
        print(f'  Est. tr/tf       : {tr * 1e9:.1f} ns / {tf * 1e9:.1f} ns | P_sw: {p_sw:.2f} W')


def cmd_buck(a):
    d = a.vout / a.vin
    l_h = a.l_uh * 1e-6
    f_hz = a.fsw_khz * 1e3
    di = (a.vin - a.vout) * d / (l_h * f_hz)
    i_pk = a.iout + di / 2.0
    i_rms = math.sqrt(a.iout ** 2 + (di ** 2) / 12.0)
    print(f'[Buck Inductor Sizing] Vin={a.vin}V -> Vout={a.vout}V (D={d*100:.1f}%), L={a.l_uh}uH, fsw={a.fsw_khz}kHz, Io={a.iout}A')
    print(f'  Ripple dI_L : {di:.2f} A_pp ({di / max(a.iout, 1e-6) * 100:.1f}% of Iout)')
    print(f'  I_peak      : {i_pk:.2f} A  (Req. Isat >= {i_pk * 1.3:.2f} A)')
    print(f'  I_rms       : {i_rms:.2f} A  (Req. Irms >= {i_rms * 1.2:.2f} A)')
    if a.cout_uf:
        c_f = a.cout_uf * 1e-6
        dv_c = di / (8.0 * f_hz * c_f)
        dv_esr = di * a.esr_mohm * 1e-3
        print(f'  Output Ripple: Cap={dv_c*1e3:.1f} mV + ESR={dv_esr*1e3:.1f} mV -> Total ~{(dv_c+dv_esr)*1e3:.1f} mV_pp')


def ntc_r(t_c, r25, beta):
    return r25 * math.exp(beta * (1.0 / (t_c + 273.15) - 1.0 / 298.15))


def solve_ntc_temp(target_v_plus, v_out, v_ana, r_ntc_pu, r25, beta, r_ser, r_hys, r_out_pu):
    # Exact 2-node KCL binary search for temperature where V(+IN) == target_v_plus
    # Node 1 (NTC): (V_ana - V1)/R_pu + (V2 - V1)/R_ser = V1/R_ntc(T)
    # Node 2 (+IN): (V1 - V2)/R_ser + (V_fb - V2)/R_fb = 0
    # When comparator output is HIGH (open-drain), feedback sees V_out through R_hys + R_out_pu
    # When LOW, feedback sees V_out (V_sat) through R_hys
    r_fb = r_hys + (r_out_pu if v_out > 1.0 else 0.0)
    lo, hi = -40.0, 150.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        rn = ntc_r(mid, r25, beta)
        # Solve 2x2 linear system for V1, V2
        # (1/R_pu + 1/R_ser + 1/rn)*V1 - (1/R_ser)*V2 = V_ana/R_pu
        # -(1/R_ser)*V1 + (1/R_ser + 1/r_fb)*V2 = V_out/r_fb
        a11 = 1.0 / r_ntc_pu + 1.0 / r_ser + 1.0 / rn
        a12 = -1.0 / r_ser
        a21 = -1.0 / r_ser
        a22 = 1.0 / r_ser + 1.0 / r_fb
        b1 = v_ana / r_ntc_pu
        b2 = v_out / r_fb
        det = a11 * a22 - a12 * a21
        v2 = (a11 * b2 - a21 * b1) / det
        # As T rises, rn drops -> V2 drops
        if v2 > target_v_plus:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def cmd_ntc_hys(a):
    vref = a.v_ana * a.r_ref_bot / (a.r_ref_top + a.r_ref_bot)
    t_trip = solve_ntc_temp(vref, a.v_dig, a.v_ana, a.r_ntc_pu, a.r25, a.beta, a.r_ser, a.r_hys, a.r_out_pu)
    t_rel = solve_ntc_temp(vref, a.v_sat, a.v_ana, a.r_ntc_pu, a.r25, a.beta, a.r_ser, a.r_hys, a.r_out_pu)
    r_fb_hi = a.r_ser + a.r_hys + a.r_out_pu
    r_pu_eff = (a.r_ntc_pu * r_fb_hi) / (a.r_ntc_pu + r_fb_hi)
    print(f'[NTC Comparator Hysteresis] R25={a.r25/1e3:.1f}k B={a.beta}, Vref={vref:.4f}V')
    print(f'  Trip Temp (rising)   : {t_trip:.2f} C')
    print(f'  Release Temp (fall)  : {t_rel:.2f} C  (Hysteresis dT = {t_trip - t_rel:.2f} C)')
    print(f'  ADC Effective R_pu   : {r_pu_eff/1e3:.4f} kOhm (nominal {a.r_ntc_pu/1e3:.1f} kOhm, delta {(r_pu_eff/a.r_ntc_pu - 1)*100:.2f}%)')


def cmd_divider(a):
    vout = a.vin * a.r_bot / (a.r_top + a.r_bot)
    rth = (a.r_top * a.r_bot) / (a.r_top + a.r_bot)
    i_ua = (a.vin / (a.r_top + a.r_bot)) * 1e6
    print(f'[Voltage Divider] Vin={a.vin}V, Rtop={a.r_top}R, Rbot={a.r_bot}R')
    print(f'  Vout = {vout:.4f} V | Ratio = 1/{(a.r_top+a.r_bot)/a.r_bot:.3f} | R_th = {rth:.1f} Ohm | I = {i_ua:.1f} uA')


def cmd_rc(a):
    fc = 1.0 / (2.0 * math.pi * a.r_ohm * a.c_uf * 1e-6)
    tau_ms = a.r_ohm * a.c_uf * 1e-3
    print(f'[RC Low-Pass Filter] R={a.r_ohm} Ohm, C={a.c_uf} uF')
    print(f'  f_c (-3dB) = {fc:.2f} Hz | tau = {tau_ms:.3f} ms (5*tau settle = {5*tau_ms:.2f} ms)')


def cmd_led(a):
    if a.r_ohm:
        i_ma = max(0.0, (a.vcc - a.vf) / a.r_ohm) * 1e3
        p_mw = (i_ma * 1e-3) ** 2 * a.r_ohm * 1e3
        print(f'[LED Current] Vcc={a.vcc}V, Vf={a.vf}V, R={a.r_ohm}R -> I={i_ma:.2f} mA, P(R)={p_mw:.2f} mW')
    else:
        r_req = (a.vcc - a.vf) / (a.target_ma * 1e-3)
        print(f'[LED Resistor] Vcc={a.vcc}V, Vf={a.vf}V, Target={a.target_ma}mA -> R_ideal={r_req:.1f} Ohm')


def cmd_creepage(a):
    """IPC-2221B Table 6-1 minimum electrical conductor spacing (mm) by peak DC/AC voltage."""
    v = abs(a.voltage)
    # Columns: (max_v, B1_internal, B2_ext_uncoated_<=3050m, B4_ext_soldermask, A6_ext_leads_uncoated)
    table = [
        (15.0,  0.05, 0.10, 0.05, 0.13),
        (30.0,  0.05, 0.10, 0.05, 0.13),
        (50.0,  0.10, 0.60, 0.13, 0.13),
        (100.0, 0.10, 0.60, 0.13, 0.13),
        (150.0, 0.20, 0.60, 0.40, 0.40),
        (170.0, 0.20, 1.25, 0.40, 0.40),
        (250.0, 0.20, 1.25, 0.40, 0.40),
        (300.0, 0.20, 1.25, 0.40, 0.40),
        (500.0, 0.25, 2.50, 0.80, 0.80),
    ]
    if v <= 500.0:
        row = next(r for r in table if v <= r[0])
        b1, b2, b4, a6 = row[1], row[2], row[3], row[4]
    else:
        dv = v - 500.0
        b1 = 0.25 + dv * 0.0025
        b2 = 2.50 + dv * 0.0050
        b4 = 0.80 + dv * 0.00305
        a6 = 0.80 + dv * 0.00305

    margin = a.safety_factor
    print(f'[IPC-2221B Conductor Spacing] V_peak={v:.1f}V (safety_factor={margin:.2f}x)')
    print(f'  B1 Internal Layer              : {b1:.3f} mm ({b1/0.0254:.1f} mil) | Rec: {b1*margin:.3f} mm')
    print(f'  B2 External Uncoated (<=3050m) : {b2:.3f} mm ({b2/0.0254:.1f} mil) | Rec: {b2*margin:.3f} mm')
    print(f'  B4 External Soldermask Coated  : {b4:.3f} mm ({b4/0.0254:.1f} mil) | Rec: {b4*margin:.3f} mm')
    print(f'  A6 External Uncoated Leads/Pads: {a6:.3f} mm ({a6/0.0254:.1f} mil) | Rec: {a6*margin:.3f} mm')
    if v >= 150.0:
        print('  [SAFETY NOTE] For mains / reinforced isolation (IEC 62368-1 / UL 60950), use >=6.4mm creepage (>=4.0mm with PCB milled slot).')


def main():
    p = argparse.ArgumentParser(description='Deterministic Hardware Engineering Calculator')
    sub = p.add_subparsers(dest='cmd', required=True)

    pt = sub.add_parser('trace', help='IPC-2221 trace width & voltage drop')
    pt.add_argument('--current', type=float, required=True)
    pt.add_argument('--temp-rise', type=float, default=10.0)
    pt.add_argument('--oz', type=float, default=1.0)
    pt.add_argument('--layer', choices=['outer', 'inner'], default='outer')
    pt.add_argument('--length-mm', type=float, default=50.0)
    pt.set_defaults(func=cmd_trace)

    pv = sub.add_parser('via', help='Via current capacity & count')
    pv.add_argument('--current', type=float, required=True)
    pv.add_argument('--drill-mm', type=float, default=0.3)
    pv.add_argument('--plating-um', type=float, default=20.0)
    pv.add_argument('--temp-rise', type=float, default=10.0)
    pv.set_defaults(func=cmd_via)

    pg = sub.add_parser('gate', help='MOSFET gate resistor power & switching loss')
    pg.add_argument('--qg-nc', type=float, required=True)
    pg.add_argument('--vdd', type=float, default=12.0)
    pg.add_argument('--fsw-khz', type=float, required=True)
    pg.add_argument('--r-ext', type=float, required=True)
    pg.add_argument('--r-int', type=float, default=2.0)
    pg.add_argument('--r-drv', type=float, default=0.75)
    pg.add_argument('--r-rated-w', type=float, default=0.1)
    pg.add_argument('--vbus', type=float, default=0.0)
    pg.add_argument('--iload', type=float, default=0.0)
    pg.add_argument('--qgd-nc', type=float, default=0.0)
    pg.add_argument('--vplat', type=float, default=4.3)
    pg.set_defaults(func=cmd_gate)

    pb = sub.add_parser('buck', help='Buck inductor & output ripple')
    pb.add_argument('--vin', type=float, required=True)
    pb.add_argument('--vout', type=float, required=True)
    pb.add_argument('--iout', type=float, required=True)
    pb.add_argument('--l-uh', type=float, required=True)
    pb.add_argument('--fsw-khz', type=float, required=True)
    pb.add_argument('--cout-uf', type=float, default=0.0)
    pb.add_argument('--esr-mohm', type=float, default=30.0)
    pb.set_defaults(func=cmd_buck)

    pn = sub.add_parser('ntc-hys', help='NTC comparator hysteresis & ADC pull-up shift')
    pn.add_argument('--r-ref-top', type=float, required=True)
    pn.add_argument('--r-ref-bot', type=float, required=True)
    pn.add_argument('--r-ser', type=float, required=True)
    pn.add_argument('--r-hys', type=float, required=True)
    pn.add_argument('--r-out-pu', type=float, default=10000.0)
    pn.add_argument('--r-ntc-pu', type=float, default=10000.0)
    pn.add_argument('--r25', type=float, default=10000.0)
    pn.add_argument('--beta', type=float, default=3950.0)
    pn.add_argument('--v-ana', type=float, default=3.3)
    pn.add_argument('--v-dig', type=float, default=3.3)
    pn.add_argument('--v-sat', type=float, default=0.15)
    pn.set_defaults(func=cmd_ntc_hys)

    pd = sub.add_parser('divider', help='Resistor voltage divider')
    pd.add_argument('--vin', type=float, required=True)
    pd.add_argument('--r-top', type=float, required=True)
    pd.add_argument('--r-bot', type=float, required=True)
    pd.set_defaults(func=cmd_divider)

    pr = sub.add_parser('rc', help='RC low-pass filter cutoff')
    pr.add_argument('--r-ohm', type=float, required=True)
    pr.add_argument('--c-uf', type=float, required=True)
    pr.set_defaults(func=cmd_rc)

    pl = sub.add_parser('led', help='LED current / resistor sizing')
    pl.add_argument('--vcc', type=float, default=3.3)
    pl.add_argument('--vf', type=float, required=True)
    pl.add_argument('--r-ohm', type=float, default=0.0)
    pl.add_argument('--target-ma', type=float, default=3.0)
    pl.set_defaults(func=cmd_led)

    pc = sub.add_parser('creepage', help='IPC-2221B minimum clearance/creepage by peak voltage')
    pc.add_argument('--voltage', type=float, required=True, help='Peak DC or AC working voltage (V_peak)')
    pc.add_argument('--safety-factor', type=float, default=1.25, help='Engineering margin multiplier (default 1.25)')
    pc.set_defaults(func=cmd_creepage)

    args = p.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
