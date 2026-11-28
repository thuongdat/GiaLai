import math

import pytest

from river_cross_section import survey_core as core

READINGS = [(0.0, 0.950, "Cọc bờ trái"), (3.5, 1.650, ""), (6.0, 3.250, ""), (10.0, 4.850, ""),
            (14.5, 5.120, ""), (19.0, 3.250, ""), (23.0, 1.500, ""), (26.5, 0.850, "Cọc bờ phải")]


def section():
    hi = core.instrument_height(10.0, 1.45)
    return core.reduce_levels(hi, READINGS)


def test_leveling_and_closure():
    assert core.instrument_height(10.0, 1.45) == pytest.approx(11.45)
    bm_calc, err = core.closure_error(10.0, 1.45, 1.452)
    assert bm_calc == pytest.approx(9.998)
    assert err == pytest.approx(-0.002)
    pts = section()
    assert pts[0][1] == pytest.approx(10.5)
    assert pts[4][1] == pytest.approx(6.33)


def test_hydraulics_rectangle():
    pts = [(0, 5), (0, 0), (10, 0), (10, 5)]
    a, p, r, b = core.hydraulic_params(pts, 2.0)
    assert (a, p, b) == pytest.approx((20.0, 14.0, 10.0))
    assert r == pytest.approx(20 / 14)


def test_hydraulics_partial_wet_triangle():
    # chữ V: đáy 0 tại x=5, bờ cao 5 tại x=0 và x=10; mực nước 2.5 -> tam giác rộng 5
    a, p, r, b = core.hydraulic_params([(0, 5), (5, 0), (10, 5)], 2.5)
    assert a == pytest.approx(0.5 * 5 * 2.5)
    assert b == pytest.approx(5.0)
    assert p == pytest.approx(2 * math.hypot(2.5, 2.5))


def test_dry_section():
    assert core.hydraulic_params([(0, 5), (10, 5)], 2.0) == (0.0, 0.0, 0.0, 0.0)


def test_bank_stations():
    pts = section()  # mực nước 8.2: X = 6 và 19 nằm đúng mép nước (Z = 8.2)
    assert core.bank_stations(pts, 8.2) == (6.0, 19.0)
    assert core.bank_stations(pts, 9.0) == (3.5, 23.0)
    assert core.bank_stations(pts, 0.0) == (0.0, 26.5)


def test_perpendicular_endpoints():
    # Tim sông chảy về hướng Bắc (azimuth 0): bờ trái ở phía Tây
    (lx, ly), (rx, ry) = core.perpendicular_endpoints(100, 200, 0.0, 50)
    assert (lx, ly) == pytest.approx((50, 200))
    assert (rx, ry) == pytest.approx((150, 200))
    # Chảy về hướng Đông (azimuth 90°): bờ trái ở phía Bắc
    (lx, ly), _ = core.perpendicular_endpoints(0, 0, math.pi / 2, 10)
    assert (lx, ly) == pytest.approx((0, 10))


def test_chainages():
    assert core.chainages(450, 200) == [0, 200, 400, 450]
    assert core.chainages(400, 200) == [0, 200, 400]
    assert core.chainages(0, 200) == []


def _secs():
    pts = [(x, z, n, 1000 + x, 2000.0) for x, z, n in section()]
    return [{"name": "MC-01", "station": 0.0, "points": pts, "bank": (3.5, 23.0),
             "mann": (0.06, 0.035, 0.06), "cutline": [(1000, 2000), (1026.5, 2000)],
             "lengths": (0, 0, 0)},
            {"name": "MC-02", "station": 200.0, "points": pts, "bank": (3.5, 23.0),
             "mann": (0.06, 0.035, 0.06), "cutline": None, "lengths": (200, 200, 200)}]


def test_hecras_geometry_fixed_width():
    txt = core.hecras_geometry_text(_secs(), river="SongBa", reach="Reach1")
    assert "River Reach=SongBa          ,Reach1          " in txt
    lines = txt.splitlines()
    i = lines.index("#Sta/Elev= 8 ")
    assert all(len(l) == 80 for l in lines[i + 1:i + 2])  # 10 giá trị x 8 ký tự
    assert txt.index("Node Name=MC-02") < txt.index("Node Name=MC-01")  # thượng lưu trước
    assert "Bank Sta=3.5,23" in txt
    assert "XS GIS Cut Line=2" in txt


def test_sdf_and_mike11():
    sdf = core.hecras_sdf_text(_secs(), "SongBa", "Reach1")
    assert "NUMBER OF CROSS-SECTIONS: 2" in sdf
    assert "1000.000, 2000.000, 10.500" in sdf
    assert sdf.count("CROSS-SECTION:") == 2
    mike = core.mike11_text(_secs(), "SongBa")
    assert mike.count("PROFILE        8") == 2
    assert "<#1>" in mike and "<#2>" in mike and "<#3>" in mike
    assert "    2  1000.000  2000.000  1026.500  2000.000" in mike
