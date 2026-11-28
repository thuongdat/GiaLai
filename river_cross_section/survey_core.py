# -*- coding: utf-8 -*-
"""Thuật toán lõi của plugin (không phụ thuộc QGIS) - có thể kiểm thử độc lập.

Gồm: tính thủy chuẩn (HI = BM + BS, Elev = HI - FS), sai số khép tuyến,
đặc trưng thủy lực (A, P, R), tìm cọc bờ và các bộ ghi định dạng
HEC-RAS (.sdf, .g01) và MIKE 11 (raw data .txt).
"""
import math

# Sai số khép tuyến cho phép mặc định (m)
DEFAULT_CLOSURE_TOLERANCE = 0.015


def instrument_height(bm, bs):
    """Chiều cao máy HI = BM + BS."""
    return bm + bs


def closure_error(bm, bs, close_fs):
    """Trả về (BM khép tính được, sai số khép = BM_khép - BM)."""
    bm_calc = instrument_height(bm, bs) - close_fs
    return bm_calc, bm_calc - bm


def reduce_levels(hi, readings):
    """readings: list (x, fs, note) -> list (x, z, note) sắp theo X tăng dần."""
    pts = [(x, hi - fs, note) for x, fs, note in readings]
    pts.sort(key=lambda p: p[0])
    return pts


def hydraulic_params(points, wl):
    """Diện tích ướt A, chu vi ướt P, bán kính thủy lực R và bề rộng mặt nước B.

    points: list (x, z[, ...]) sắp theo X. Các đoạn khô bị bỏ qua, đoạn cắt
    mực nước được nội suy tuyến tính tại giao điểm.
    """
    area = perim = top_width = 0.0
    for i in range(len(points) - 1):
        x1, z1 = points[i][0], points[i][1]
        x2, z2 = points[i + 1][0], points[i + 1][1]
        d1, d2 = wl - z1, wl - z2
        dx = x2 - x1
        if d1 <= 0 and d2 <= 0:
            continue
        if d1 >= 0 and d2 >= 0:
            area += 0.5 * (d1 + d2) * dx
            perim += math.hypot(dx, z2 - z1)
            top_width += dx
        else:
            wet_d = d1 if d1 > 0 else d2
            ratio = wet_d / abs(d1 - d2)
            dx_wet = dx * ratio
            area += 0.5 * wet_d * dx_wet
            perim += math.hypot(dx_wet, (z2 - z1) * ratio)
            top_width += dx_wet
    radius = area / perim if perim > 0 else 0.0
    return area, perim, radius, top_width


def bank_stations(points, wl):
    """Tự xác định cọc bờ trái/phải (LOB/ROB) theo mực nước.

    Bờ trái = điểm khô cuối cùng trước điểm ướt đầu tiên; bờ phải = điểm khô
    đầu tiên sau điểm ướt cuối cùng. Nếu không có điểm ướt -> hai đầu tuyến.
    """
    if not points:
        return 0.0, 0.0
    wet = [i for i, p in enumerate(points) if p[1] < wl]
    if not wet:
        return points[0][0], points[-1][0]
    left = max(wet[0] - 1, 0)
    right = min(wet[-1] + 1, len(points) - 1)
    return points[left][0], points[right][0]


def lowest_index(points):
    return min(range(len(points)), key=lambda i: points[i][1]) if points else -1


# ----------------------------------------------------------------------------
# HEC-RAS
# ----------------------------------------------------------------------------
def _num(v, width=8):
    """Định dạng số vừa khít cột cố định HEC-RAS."""
    for dec in (3, 2, 1, 0):
        s = f"{v:.{dec}f}"
        if len(s) <= width:
            return s.rjust(width)
    return f"{v:.{width - 6}e}".rjust(width)


def hecras_geometry_text(sections, title="RiverCrossSection", river="River", reach="Reach1"):
    """Tạo nội dung tệp hình học HEC-RAS dạng văn bản (.g01).

    sections: list dict gồm name, station (lý trình), points [(x,z,..)],
    bank (lob, rob), mann (n_lob, n_ch, n_rob), cutline [(x,y),...] hoặc None,
    lengths (lob, ch, rob) tới mặt cắt hạ lưu.
    """
    out = [f"Geom Title={title}", "Program Version=6.00", "Viewing Rectangle= 0 , 1 , 1 , 0 ", "",
           f"River Reach={river[:16]:<16},{reach[:16]:<16}", ""]
    # HEC-RAS sắp mặt cắt từ thượng lưu (lý trình lớn) xuống hạ lưu
    for s in sorted(sections, key=lambda s: -s["station"]):
        pts = s["points"]
        lob, rob = s["bank"]
        n_l, n_c, n_r = s["mann"]
        ll, lc, lr = s.get("lengths", (0.0, 0.0, 0.0))
        out.append(f"Type RM Length L Ch R = 1 ,{s['station']:<8g},{ll:g},{lc:g},{lr:g}")
        if s.get("cutline"):
            out.append(f"XS GIS Cut Line={len(s['cutline'])}")
            vals = [c for xy in s["cutline"] for c in xy]
            out.extend("".join(f"{v:.3f}".rjust(16)[:16] for v in vals[i:i + 4])
                       for i in range(0, len(vals), 4))
        out.append(f"Node Name={s['name']}")
        out.append(f"#Sta/Elev= {len(pts)} ")
        vals = [c for p in pts for c in (p[0], p[1])]
        out.extend("".join(_num(v) for v in vals[i:i + 10]) for i in range(0, len(vals), 10))
        out.append("#Mann= 3 , 0 , 0 ")
        mann = [pts[0][0], n_l, 0.0, lob, n_c, 0.0, rob, n_r, 0.0]
        out.append("".join(_num(v) for v in mann))
        out.append(f"Bank Sta={lob:g},{rob:g}")
        out.append("XS Rating Curve= 0 ,0")
        out.append("Exp/Cntr=0.3,0.1")
        out.append("")
    return "\n".join(out) + "\n"


def hecras_sdf_text(sections, river="River", reach="Reach1", units="METRIC"):
    """Tạo tệp trao đổi GIS HEC-RAS (.sdf) - Import Geometry Data > GIS Format.

    Mỗi mặt cắt cần points dạng (x, z, note, X, Y) để ghi SURFACE LINE 3D.
    """
    secs = sorted(sections, key=lambda s: -s["station"])
    out = ["# RAS geometry data exported by QGIS plugin River Cross-Section Survey", "",
           "BEGIN HEADER:", f"  UNITS: {units}", "  DTM TYPE: TIN", "  STREAM LAYER:",
           "  NUMBER OF REACHES: 1", "  CROSS-SECTION LAYER:",
           f"  NUMBER OF CROSS-SECTIONS: {len(secs)}", "END HEADER:", "",
           "BEGIN STREAM NETWORK:", "END STREAM NETWORK:", "",
           "BEGIN CROSS-SECTIONS:", ""]
    for s in secs:
        lob, rob = s["bank"]
        length = max(s["points"][-1][0] - s["points"][0][0], 1e-9)
        ll, lc, lr = s.get("lengths", (0.0, 0.0, 0.0))
        n_l, n_c, n_r = s["mann"]
        out += ["  CROSS-SECTION:",
                f"    STREAM ID: {river}",
                f"    REACH ID: {reach}",
                f"    STATION: {s['station']:g}",
                f"    NODE NAME: {s['name']}",
                f"    BANK POSITIONS: {(lob - s['points'][0][0]) / length:.4f}, "
                f"{(rob - s['points'][0][0]) / length:.4f}",
                f"    REACH LENGTHS: {ll:g}, {lc:g}, {lr:g}",
                "    NVALUES:",
                f"      0.0000, {n_l:g}",
                f"      {(lob - s['points'][0][0]) / length:.4f}, {n_c:g}",
                f"      {(rob - s['points'][0][0]) / length:.4f}, {n_r:g}",
                "    CUT LINE:"]
        for x, y in s.get("cutline") or []:
            out.append(f"      {x:.3f}, {y:.3f}")
        out.append("    SURFACE LINE:")
        for p in s["points"]:
            if len(p) >= 5:
                out.append(f"      {p[3]:.3f}, {p[4]:.3f}, {p[1]:.3f}")
            else:
                out.append(f"      {p[0]:.3f}, 0.000, {p[1]:.3f}")
        out += ["  END:", ""]
    out.append("END CROSS-SECTIONS:")
    return "\n".join(out) + "\n"


# ----------------------------------------------------------------------------
# MIKE 11
# ----------------------------------------------------------------------------
def mike11_text(sections, river="River", topo_id="TOPO"):
    """Tạo tệp MIKE 11 Cross-Section Raw Data (.txt) để Import trong XNS11 editor.

    Mã điểm: <#1> bờ trái, <#2> điểm thấp nhất, <#3> bờ phải.
    """
    out = []
    for s in sorted(sections, key=lambda s: s["station"]):
        pts = s["points"]
        cut = s.get("cutline") or []
        lob, rob = s["bank"]
        low = lowest_index(pts)
        out += [topo_id, river, f"{s['station']:.3f}", "COORDINATES"]
        if len(cut) >= 2:
            out.append(f"    2  {cut[0][0]:.3f}  {cut[0][1]:.3f}  {cut[-1][0]:.3f}  {cut[-1][1]:.3f}")
        else:
            out.append("    0")
        out += ["FLOW DIRECTION", "    0", "PROTECT DATA", "    0", "DATUM", "    0.00",
                "RADIUS TYPE", "    0", "DIVIDE X-Section", "0", "SECTION ID", s["name"],
                "INTERPOLATED", "    0", "ANGLE", "    0.00   0",
                "RESISTANCE NUMBERS", "   2  0     1.000     1.000     1.000    1.000    1.000",
                f"PROFILE        {len(pts)}"]
        left_done = right_done = False
        for i, p in enumerate(pts):
            marker = 0
            if not left_done and abs(p[0] - lob) < 1e-9:
                marker, left_done = 1, True
            elif i == low:
                marker = 2
            elif not right_done and abs(p[0] - rob) < 1e-9:
                marker, right_done = 3, True
            out.append(f"{p[0]:10.3f}{p[1]:10.3f}     1.000     <#{marker}>     0     0.000     0")
        out += ["LEVEL PARAMS", "   0  0    0.000  0    0.000  50", "*" * 31]
    return "\n".join(out) + "\n"


# ----------------------------------------------------------------------------
# Hình học tuyến mặt cắt
# ----------------------------------------------------------------------------
def perpendicular_endpoints(px, py, azimuth, half_width):
    """Hai đầu tuyến mặt cắt vuông góc tim sông tại điểm (px, py).

    azimuth: góc phương vị của tim sông theo chiều dòng chảy (radian, tính
    theo chiều kim đồng hồ từ hướng Bắc - như QgsGeometry.interpolateAngle).
    Trả về (trái, phải) nhìn theo chiều dòng chảy, để X = 0 tại cọc bờ trái.
    """
    # Vector pháp tuyến bên trái = xoay vector chỉ hướng (sin a, cos a) 90° ngược chiều kim đồng hồ
    nx, ny = -math.cos(azimuth), math.sin(azimuth)
    left = (px + half_width * nx, py + half_width * ny)
    right = (px - half_width * nx, py - half_width * ny)
    return left, right


def chainages(length, step, include_end=True):
    """Danh sách lý trình 0, step, 2*step, ... (kèm điểm cuối tuyến)."""
    if step <= 0 or length <= 0:
        return []
    n = int(math.floor(length / step + 1e-9))
    out = [i * step for i in range(n + 1)]
    if include_end and length - out[-1] > 1e-6:
        out.append(length)
    return out
