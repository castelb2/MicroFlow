import pytest

from microflow.drivers import dp_ams5915, flow_slf3s
from microflow.drivers.sim import pump_curve


def test_crc8_datasheet_example():
    # Sensirion CRC example: 0xBEEF -> 0x92
    assert flow_slf3s.crc8([0xBE, 0xEF]) == 0x92


def _frame(*words):
    raw = []
    for w in words:
        w &= 0xFFFF
        msb, lsb = w >> 8, w & 0xFF
        raw += [msb, lsb, flow_slf3s.crc8([msb, lsb])]
    return raw


def test_slf3s_decode_1300f_scale():
    # 1300F: 500 counts per mL/min = 0.5 counts per uL/min; temperature 200 counts per deg C
    r = flow_slf3s.decode(_frame(500, 23 * 200, 0x0001), counts_per_ul_min=0.5)
    assert r.flow_ul_min == pytest.approx(1000.0)
    assert r.temp_c == pytest.approx(23.0)
    assert r.air_in_line and not r.high_flow


def test_slf3s_decode_negative_flow():
    r = flow_slf3s.decode(_frame(-100, 0, 0), counts_per_ul_min=0.5)
    assert r.flow_ul_min == pytest.approx(-200.0)


def test_slf3s_bad_crc_raises():
    raw = _frame(500, 0, 0)
    raw[2] ^= 0xFF
    with pytest.raises(IOError):
        flow_slf3s.decode(raw, 0.5)


def _ams_raw(counts, t_counts=0):
    return [(counts >> 8) & 0x3F, counts & 0xFF, (t_counts >> 3) & 0xFF, (t_counts & 0x7) << 5]


def test_ams5915_endpoints():
    lo = dp_ams5915.decode(_ams_raw(1638), 0, 100)
    hi = dp_ams5915.decode(_ams_raw(14745), 0, 100)
    assert lo.dp_pa == pytest.approx(0.0) and lo.at_floor
    assert hi.dp_pa == pytest.approx(10000.0) and not hi.at_floor


def test_ams5915_temperature():
    # T = counts * 200 / 2048 - 50 ; 750 counts -> 23.24 deg C
    r = dp_ams5915.decode(_ams_raw(1638, 750), 0, 100)
    assert r.temp_c == pytest.approx(750 * 200 / 2048 - 50)


def test_sim_pump_curve_matches_gravimetric():
    assert pump_curve(13.9) == 0
    assert pump_curve(20) == pytest.approx(242.3)
    assert pump_curve(100) == pytest.approx(1697.3)


def test_slf3s_open_survives_id_read_error(monkeypatch):
    """If the product-ID read fails (Errno 5) but measurements work, open() still succeeds."""
    import sys, types
    frame = _frame(100, 23 * 200, 0)

    class Msg(list):
        def __init__(self, kind, addr, data):
            super().__init__(data if kind == "w" else [0] * data)
            self.kind, self.n = kind, data

    class Bus:
        def __init__(self, n): self.last = None
        def i2c_rdwr(self, m):
            if m.kind == "w":
                self.last = tuple(m)
            elif self.last == (0xE1, 0x02):
                raise OSError(5, "Input/output error")
            else:
                m[:] = frame
        def close(self): pass

    fake = types.SimpleNamespace(SMBus=Bus, i2c_msg=types.SimpleNamespace(
        write=lambda a, d: Msg("w", a, d), read=lambda a, n: Msg("r", a, n)))
    monkeypatch.setitem(sys.modules, "smbus2", fake)
    s = flow_slf3s.SLF3S(bus=1, address=0x08, counts_per_ul_min=0.5)
    s.open()
    assert s.info["product_number"] == "unread" and s.read().flow_ul_min == 200


def test_pump_duty_capped_at_rated_voltage():
    from microflow.drivers.sim import SimPump
    from microflow.run import SimClock
    p = SimPump(SimClock(), supply_v=7.8, max_v_eff=3.0)
    p.set_duty(100)
    assert abs(p.duty_pct - 100 * 3.0 / 7.8) < 1e-9 and p.limited == 1
    p.set_duty(30)                                  # 2.34 V: allowed
    assert p.duty_pct == 30 and p.limited == 1


def test_stall_search_finds_sim_stall(tmp_path):
    """Sim pump stalls below 13.95 % at 7.4 V = 1.032 V effective."""
    from tests.components import c07b_stall
    r = c07b_stall.main(["--sim", "--vsupply", "7.8", "--start", "1.2", "--stop", "0.8"], data_root=tmp_path)
    assert r["stall_v"] == 1.0 and r["last_running_v"] == 1.05 and r["restart_v"] == 1.05
