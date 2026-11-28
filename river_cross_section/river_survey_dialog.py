# -*- coding: utf-8 -*-
"""Giao diện plugin: Bước 1A tạo tuyến, Bước 1-5 khảo sát, tính toán và xuất dữ liệu."""
import csv
import os

from qgis.PyQt.QtCore import Qt, QVariant
from qgis.PyQt.QtWidgets import (
    QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout,
    QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QTabWidget,
    QVBoxLayout, QWidget,
)
from qgis.core import (
    QgsFeature, QgsField, QgsGeometry, QgsLineString, QgsPoint, QgsPointXY,
    QgsProject, QgsVectorLayer, QgsWkbTypes,
)

try:  # matplotlib >= 3.5 (hỗ trợ cả Qt5 và Qt6)
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
except ImportError:  # pragma: no cover
    from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from . import survey_core as core

SAMPLE_DATA = [
    ("0.0", "0.950", "Cọc bờ trái"),
    ("3.5", "1.650", "Mép bãi bồi"),
    ("6.0", "3.250", "Mép nước trái"),
    ("10.0", "4.850", "Lòng sông"),
    ("14.5", "5.120", "Lạch sâu nhất"),
    ("19.0", "3.250", "Mép nước phải"),
    ("23.0", "1.500", "Bờ phải"),
    ("26.5", "0.850", "Cọc bờ phải"),
]


def to_float(text, label):
    try:
        return float(str(text).strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"Giá trị '{text}' tại ô '{label}' không phải là số.")


def spin(value, maximum=1e7, decimals=3, minimum=0.0):
    s = QDoubleSpinBox()
    s.setDecimals(decimals)
    s.setRange(minimum, maximum)
    s.setValue(value)
    return s


class RiverSurveyDialog(QDialog):
    def __init__(self, iface):
        super().__init__(iface.mainWindow())
        self.iface = iface
        self.sections = {}  # tên mặt cắt -> dict dữ liệu (để xuất nhiều mặt cắt)
        self.setWindowTitle("Khảo sát Mặt cắt Sông - Quy trình 5 Bước (QGIS) v1.1")
        self.resize(1150, 780)
        tabs = QTabWidget()
        tabs.addTab(self._build_generator_tab(), "Bước 1A: Tạo tuyến mặt cắt")
        tabs.addTab(self._build_survey_tab(), "Bước 1-5: Khảo sát && Tính toán")
        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        QgsProject.instance().layersAdded.connect(self.load_line_layers)
        QgsProject.instance().layersRemoved.connect(self.load_line_layers)
        self.load_line_layers()
        self.calculate_and_plot(silent=True)

    # ------------------------------------------------------------------
    # Giao diện
    # ------------------------------------------------------------------
    def _build_generator_tab(self):
        w = QWidget()
        form = QFormLayout(w)
        self.cb_center = QComboBox()
        form.addRow("Lớp tim sông (Line, hệ mét VN-2000):", self.cb_center)
        self.sp_step = spin(200.0, decimals=2)
        form.addRow("Bước khoảng cách dọc sông (m):", self.sp_step)
        self.sp_half = spin(50.0, decimals=2)
        form.addRow("Bề rộng mặt cắt mỗi bên (m):", self.sp_half)
        self.sp_start = spin(0.0, decimals=2)
        form.addRow("Lý trình bắt đầu (m):", self.sp_start)
        self.txt_prefix = QLineEdit("MC-")
        form.addRow("Tiền tố tên mặt cắt:", self.txt_prefix)
        btn = QPushButton("Tạo lớp Tuyến Mặt Cắt")
        btn.setStyleSheet("background-color: #1976D2; color: white; font-weight: bold;")
        btn.clicked.connect(self.generate_sections)
        form.addRow(btn)
        note = QLabel(
            "Tim sông cần được số hóa theo chiều dòng chảy (thượng lưu → hạ lưu). "
            "Mỗi tuyến được vẽ từ bờ trái sang bờ phải (nhìn xuôi dòng), nên khoảng cách X = 0 "
            "tại cọc bờ trái. Nếu chọn đối tượng trên lớp tim sông, chỉ đối tượng đã chọn được xử lý.")
        note.setWordWrap(True)
        form.addRow(note)
        return w

    def _build_survey_tab(self):
        w = QWidget()
        main = QVBoxLayout(w)

        top = QGroupBox("Bước 1 & 2: Tuyến mặt cắt & Mốc cao độ chuẩn (BM)")
        g = QGridLayout(top)
        g.addWidget(QLabel("Lớp tuyến mặt cắt (Line):"), 0, 0)
        self.cb_layer = QComboBox()
        self.cb_layer.currentIndexChanged.connect(self.load_section_features)
        g.addWidget(self.cb_layer, 0, 1)
        g.addWidget(QLabel("Đối tượng tuyến:"), 0, 2)
        self.cb_feature = QComboBox()
        self.cb_feature.currentIndexChanged.connect(self.on_feature_changed)
        g.addWidget(self.cb_feature, 0, 3)
        btn_refresh = QPushButton("Làm mới lớp")
        btn_refresh.clicked.connect(self.load_line_layers)
        g.addWidget(btn_refresh, 0, 4)

        g.addWidget(QLabel("Tên mặt cắt:"), 1, 0)
        self.txt_section_name = QLineEdit("MC-01")
        g.addWidget(self.txt_section_name, 1, 1)
        g.addWidget(QLabel("Lý trình (m):"), 1, 2)
        self.txt_station = QLineEdit("0")
        g.addWidget(self.txt_station, 1, 3)
        g.addWidget(QLabel("Sông / Đoạn:"), 2, 0)
        self.txt_river = QLineEdit("SongBa")
        g.addWidget(self.txt_river, 2, 1)
        self.txt_reach = QLineEdit("Reach1")
        g.addWidget(self.txt_reach, 2, 2)

        g.addWidget(QLabel("Cao độ Mốc BM (m):"), 3, 0)
        self.txt_bm = QLineEdit("10.000")
        g.addWidget(self.txt_bm, 3, 1)
        g.addWidget(QLabel("Mia sau đầu tuyến BS (m):"), 3, 2)
        self.txt_bs = QLineEdit("1.450")
        g.addWidget(self.txt_bs, 3, 3)
        self.lbl_hi = QLabel("Chiều cao máy HI = 11.450 m")
        self.lbl_hi.setStyleSheet("font-weight: bold; color: #0055aa;")
        g.addWidget(self.lbl_hi, 3, 4)

        g.addWidget(QLabel("Mực nước hiện tại (m):"), 4, 0)
        self.txt_wl = QLineEdit("8.200")
        g.addWidget(self.txt_wl, 4, 1)
        g.addWidget(QLabel("Vết lũ lịch sử (m):"), 4, 2)
        self.txt_flood = QLineEdit("9.650")
        g.addWidget(self.txt_flood, 4, 3)

        g.addWidget(QLabel("Mia khép về mốc BM (FS cuối):"), 5, 0)
        self.txt_close_fs = QLineEdit("1.452")
        g.addWidget(self.txt_close_fs, 5, 1)
        g.addWidget(QLabel("Sai số cho phép (m):"), 5, 2)
        self.txt_tol = QLineEdit(f"{core.DEFAULT_CLOSURE_TOLERANCE:.3f}")
        g.addWidget(self.txt_tol, 5, 3)
        self.lbl_closure = QLabel("Sai số khép tuyến: --")
        g.addWidget(self.lbl_closure, 6, 0, 1, 5)

        g.addWidget(QLabel("Hệ số nhám Manning n (bãi trái / lòng / bãi phải):"), 7, 0, 1, 2)
        self.txt_n_lob = QLineEdit("0.060")
        self.txt_n_ch = QLineEdit("0.035")
        self.txt_n_rob = QLineEdit("0.060")
        g.addWidget(self.txt_n_lob, 7, 2)
        g.addWidget(self.txt_n_ch, 7, 3)
        g.addWidget(self.txt_n_rob, 7, 4)
        g.addWidget(QLabel("Cọc bờ LOB / ROB (m, để trống = tự động):"), 8, 0, 1, 2)
        self.txt_lob = QLineEdit()
        self.txt_rob = QLineEdit()
        g.addWidget(self.txt_lob, 8, 2)
        g.addWidget(self.txt_rob, 8, 3)
        main.addWidget(top)

        mid = QHBoxLayout()
        left = QGroupBox("Bước 3 & 4: Số liệu đo mia dọc thước dây (Elev = HI - FS)")
        lv = QVBoxLayout(left)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["Khoảng cách X (m)", "Mia trước FS (m)", "Cao độ Z (m)", "Ghi chú địa hình"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.set_table_rows(SAMPLE_DATA)
        lv.addWidget(self.table)
        row = QHBoxLayout()
        for text, slot in (("+ Thêm điểm", self.add_row), ("- Xóa điểm", self.del_row),
                           ("Nhập CSV", self.import_readings), ("Lưu CSV số đọc", self.export_readings)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        lv.addLayout(row)
        btn_calc = QPushButton("Tính toán && Vẽ Mặt cắt")
        btn_calc.setStyleSheet("background-color: #1976D2; color: white; font-weight: bold;")
        btn_calc.clicked.connect(lambda: self.calculate_and_plot())
        lv.addWidget(btn_calc)
        mid.addWidget(left, 5)

        right = QGroupBox("Biểu đồ Mặt cắt ngang & Thủy lực")
        rv = QVBoxLayout(right)
        self.figure = Figure(figsize=(5, 4))
        self.canvas = FigureCanvas(self.figure)
        rv.addWidget(self.canvas)
        self.lbl_hydro = QLabel("A: -- m² | P: -- m | R: -- m")
        self.lbl_hydro.setStyleSheet("font-weight: bold;")
        rv.addWidget(self.lbl_hydro)
        mid.addWidget(right, 6)

        saved = QGroupBox("Danh sách mặt cắt để xuất")
        sv = QVBoxLayout(saved)
        self.lst_sections = QListWidget()
        sv.addWidget(self.lst_sections)
        b_add = QPushButton("Lưu mặt cắt hiện tại")
        b_add.clicked.connect(self.store_current_section)
        b_rm = QPushButton("Xóa khỏi danh sách")
        b_rm.clicked.connect(self.remove_stored_section)
        b_load = QPushButton("Mở lại để sửa")
        b_load.clicked.connect(self.load_stored_section)
        for b in (b_add, b_load, b_rm):
            sv.addWidget(b)
        mid.addWidget(saved, 2)
        main.addLayout(mid)

        exp = QHBoxLayout()
        for text, slot, style in (
            ("Xuất CSV (Station-Elevation)", self.export_csv, ""),
            ("Xuất HEC-RAS (.sdf)", self.export_sdf, ""),
            ("Xuất HEC-RAS (.g01)", self.export_g01, ""),
            ("Xuất MIKE 11 (.txt)", self.export_mike11, ""),
            ("Tạo lớp 3D (PointZ + LineStringZ)", self.create_3d_layers,
             "background-color: #2E7D32; color: white; font-weight: bold;"),
        ):
            b = QPushButton(text)
            b.clicked.connect(slot)
            if style:
                b.setStyleSheet(style)
            exp.addWidget(b)
        main.addLayout(exp)
        hint = QLabel("Các nút xuất dùng toàn bộ danh sách mặt cắt đã lưu; nếu danh sách trống thì "
                      "xuất mặt cắt hiện tại.")
        hint.setStyleSheet("color: gray;")
        main.addWidget(hint)
        return w

    # ------------------------------------------------------------------
    # Bảng số liệu
    # ------------------------------------------------------------------
    def set_table_rows(self, rows):
        self.table.setRowCount(0)
        for x, fs, note in rows:
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem(str(x)))
            self.table.setItem(r, 1, QTableWidgetItem(str(fs)))
            self.table.setItem(r, 2, QTableWidgetItem(""))
            self.table.setItem(r, 3, QTableWidgetItem(note))

    def table_rows(self):
        rows = []
        for r in range(self.table.rowCount()):
            cells = [self.table.item(r, c) for c in (0, 1, 3)]
            x, fs, note = [(c.text().strip() if c else "") for c in cells]
            if x and fs:
                rows.append((x, fs, note))
        return rows

    def add_row(self):
        r = self.table.currentRow() + 1 if self.table.currentRow() >= 0 else self.table.rowCount()
        self.table.insertRow(r)

    def del_row(self):
        if self.table.currentRow() >= 0:
            self.table.removeRow(self.table.currentRow())

    def import_readings(self):
        path, _ = QFileDialog.getOpenFileName(self, "Nhập số đọc mia (X, FS, Ghi chú)", "", "CSV (*.csv)")
        if not path:
            return
        rows = []
        with open(path, newline="", encoding="utf-8-sig") as f:
            for rec in csv.reader(f):
                if len(rec) < 2:
                    continue
                try:
                    to_float(rec[0], "X")
                    to_float(rec[1], "FS")
                except ValueError:
                    continue  # bỏ qua dòng tiêu đề
                rows.append((rec[0], rec[1], rec[2] if len(rec) > 2 else ""))
        self.set_table_rows(rows)
        self.calculate_and_plot()

    def export_readings(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Lưu số đọc mia", f"{self.txt_section_name.text()}_so_doc.csv", "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            wr = csv.writer(f)
            wr.writerow(["X_m", "FS_m", "GhiChu"])
            wr.writerows(self.table_rows())

    # ------------------------------------------------------------------
    # Lớp dữ liệu
    # ------------------------------------------------------------------
    def load_line_layers(self, *args):
        cur_c = self.cb_center.currentData() if self.cb_center.count() else None
        cur_l = self.cb_layer.currentData() if self.cb_layer.count() else None
        for cb in (self.cb_center, self.cb_layer):
            cb.blockSignals(True)
            cb.clear()
        for layer in QgsProject.instance().mapLayers().values():
            if isinstance(layer, QgsVectorLayer) and layer.geometryType() == QgsWkbTypes.LineGeometry:
                self.cb_center.addItem(layer.name(), layer.id())
                self.cb_layer.addItem(layer.name(), layer.id())
        for cb, cur in ((self.cb_center, cur_c), (self.cb_layer, cur_l)):
            idx = cb.findData(cur)
            if idx >= 0:
                cb.setCurrentIndex(idx)
            cb.blockSignals(False)
        self.load_section_features()

    def _layer(self, combo):
        lid = combo.currentData()
        return QgsProject.instance().mapLayer(lid) if lid else None

    def load_section_features(self, *args):
        self.cb_feature.blockSignals(True)
        self.cb_feature.clear()
        layer = self._layer(self.cb_layer)
        if layer:
            names = layer.fields().names()
            for f in layer.getFeatures():
                label = str(f["Ten_MC"]) if "Ten_MC" in names else f"FID {f.id()}"
                self.cb_feature.addItem(label, f.id())
            sel = layer.selectedFeatureIds()
            if sel:
                idx = self.cb_feature.findData(sel[0])
                if idx >= 0:
                    self.cb_feature.setCurrentIndex(idx)
        self.cb_feature.blockSignals(False)
        self.on_feature_changed()

    def current_feature(self):
        layer = self._layer(self.cb_layer)
        fid = self.cb_feature.currentData()
        if layer is None or fid is None:
            return None, None
        return layer, layer.getFeature(fid)

    def on_feature_changed(self, *args):
        layer, feat = self.current_feature()
        if not feat or not feat.isValid():
            return
        names = layer.fields().names()
        if "Ten_MC" in names and feat["Ten_MC"]:
            self.txt_section_name.setText(str(feat["Ten_MC"]))
        if "LyTrinh_m" in names and feat["LyTrinh_m"] is not None:
            self.txt_station.setText(f"{float(feat['LyTrinh_m']):g}")

    # ------------------------------------------------------------------
    # Bước 1A: tạo tuyến vuông góc tim sông
    # ------------------------------------------------------------------
    def generate_sections(self):
        center = self._layer(self.cb_center)
        if not center:
            QMessageBox.warning(self, "Thiếu lớp", "Vui lòng chọn lớp tim sông (Line).")
            return
        if center.crs().isGeographic():
            QMessageBox.warning(self, "Hệ tọa độ", "Lớp tim sông đang dùng hệ tọa độ địa lý (độ). "
                                "Hãy chuyển sang hệ tọa độ phẳng tính bằng mét (VD: VN-2000 / TM-3).")
            return
        step, half = self.sp_step.value(), self.sp_half.value()
        start, prefix = self.sp_start.value(), self.txt_prefix.text()
        if step <= 0 or half <= 0:
            QMessageBox.warning(self, "Tham số", "Bước khoảng cách và bề rộng phải lớn hơn 0.")
            return
        feats = center.selectedFeatures() or list(center.getFeatures())
        out = QgsVectorLayer(f"LineString?crs={center.crs().authid()}",
                             f"TuyenMatCat_{center.name()}", "memory")
        pr = out.dataProvider()
        pr.addAttributes([QgsField("Ten_MC", QVariant.String), QgsField("LyTrinh_m", QVariant.Double),
                          QgsField("BeRong_m", QVariant.Double), QgsField("TimSong_ID", QVariant.Int)])
        out.updateFields()
        new, count = [], 0
        for cf in feats:
            geom = cf.geometry()
            if geom.isMultipart():
                parts = geom.asGeometryCollection()
                geom = max(parts, key=lambda p: p.length()) if parts else geom
            for d in core.chainages(geom.length(), step):
                p = geom.interpolate(d).asPoint()
                (lx, ly), (rx, ry) = core.perpendicular_endpoints(
                    p.x(), p.y(), geom.interpolateAngle(d), half)
                count += 1
                f = QgsFeature(out.fields())
                f.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(lx, ly), QgsPointXY(rx, ry)]))
                f.setAttributes([f"{prefix}{count:02d}", round(start + d, 3), 2 * half, cf.id()])
                new.append(f)
        pr.addFeatures(new)
        out.updateExtents()
        QgsProject.instance().addMapLayer(out)
        idx = self.cb_layer.findData(out.id())
        if idx >= 0:
            self.cb_layer.setCurrentIndex(idx)
        QMessageBox.information(self, "Hoàn tất", f"Đã tạo {count} tuyến mặt cắt trong lớp '{out.name()}'.")

    # ------------------------------------------------------------------
    # Bước 2-5: tính toán
    # ------------------------------------------------------------------
    def collect_section(self):
        """Đọc giao diện, tính toán, trả dict mặt cắt (ném ValueError khi lỗi)."""
        bm = to_float(self.txt_bm.text(), "Cao độ BM")
        bs = to_float(self.txt_bs.text(), "Mia sau BS")
        close_fs = to_float(self.txt_close_fs.text(), "Mia khép FS cuối")
        tol = to_float(self.txt_tol.text(), "Sai số cho phép")
        wl = to_float(self.txt_wl.text(), "Mực nước")
        flood = to_float(self.txt_flood.text(), "Vết lũ")
        station = to_float(self.txt_station.text(), "Lý trình")
        mann = tuple(to_float(t.text(), "Manning n")
                     for t in (self.txt_n_lob, self.txt_n_ch, self.txt_n_rob))
        rows = self.table_rows()
        readings = [(to_float(x, f"X dòng {i + 1}"), to_float(fs, f"FS dòng {i + 1}"), note)
                    for i, (x, fs, note) in enumerate(rows)]
        hi = core.instrument_height(bm, bs)
        bm_calc, err = core.closure_error(bm, bs, close_fs)
        points = core.reduce_levels(hi, readings)
        if len(points) < 2:
            raise ValueError("Cần ít nhất 2 điểm đo để dựng mặt cắt.")
        auto_lob, auto_rob = core.bank_stations(points, wl)
        lob = to_float(self.txt_lob.text(), "LOB") if self.txt_lob.text().strip() else auto_lob
        rob = to_float(self.txt_rob.text(), "ROB") if self.txt_rob.text().strip() else auto_rob
        area, perim, radius, width = core.hydraulic_params(points, wl)
        return {
            "name": self.txt_section_name.text().strip() or "MC",
            "station": station, "river": self.txt_river.text().strip() or "River",
            "reach": self.txt_reach.text().strip() or "Reach1",
            "bm": bm, "bs": bs, "hi": hi, "close_fs": close_fs, "bm_calc": bm_calc, "err": err,
            "tol": tol, "wl": wl, "flood": flood, "mann": mann, "bank": (lob, rob),
            "readings": rows, "points": points, "area": area, "perim": perim,
            "radius": radius, "width": width,
            "layer_id": self.cb_layer.currentData(), "fid": self.cb_feature.currentData(),
        }

    def calculate_and_plot(self, silent=False):
        try:
            s = self.collect_section()
        except ValueError as e:
            if not silent:
                QMessageBox.warning(self, "Lỗi nhập liệu", str(e))
            return None
        for r in range(self.table.rowCount()):
            x, fs = self.table.item(r, 0), self.table.item(r, 1)
            if x and fs and x.text().strip() and fs.text().strip():
                z = s["hi"] - to_float(fs.text(), "FS")
                self.table.setItem(r, 2, QTableWidgetItem(f"{z:.3f}"))
        self.lbl_hi.setText(f"Chiều cao máy HI = {s['hi']:.3f} m")
        ok = abs(s["err"]) <= s["tol"]
        self.lbl_closure.setText(
            f"BM khép = {s['bm_calc']:.3f} m | Sai số khép tuyến: {s['err']:+.3f} m "
            f"({'Đạt chuẩn' if ok else 'Cảnh báo: Vượt sai số cho phép!'})")
        self.lbl_closure.setStyleSheet(f"font-weight: bold; color: {'green' if ok else 'red'};")
        self.lbl_hydro.setText(
            f"A = {s['area']:.2f} m²  |  P = {s['perim']:.2f} m  |  R = A/P = {s['radius']:.3f} m  |  "
            f"B mặt nước = {s['width']:.2f} m  |  LOB/ROB = {s['bank'][0]:g}/{s['bank'][1]:g} m")
        self.plot(s)
        return s

    def plot(self, s):
        xs = [p[0] for p in s["points"]]
        zs = [p[1] for p in s["points"]]
        wl, flood = s["wl"], s["flood"]
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        ax.fill_between(xs, zs, wl, where=[z <= wl for z in zs], interpolate=True,
                        color="#4FC3F7", alpha=0.5, label=f"Mực nước ({wl:.2f} m)")
        ax.plot(xs, zs, marker="o", color="#5D4037", linewidth=2, label="Địa hình đáy sông")
        ax.axhline(wl, color="#0288D1", linewidth=1.2)
        ax.axhline(flood, color="#D32F2F", linestyle="--", linewidth=1.2, label=f"Vết lũ ({flood:.2f} m)")
        for b in s["bank"]:
            ax.axvline(b, color="#7B1FA2", linestyle=":", linewidth=1)
        ax.set_title(f"Mặt cắt ngang {s['name']} - Lý trình {s['station']:g} m")
        ax.set_xlabel("Khoảng cách từ cọc bờ trái (m)")
        ax.set_ylabel("Cao độ (m)")
        ax.grid(True, linestyle=":", alpha=0.6)
        ax.legend(loc="lower right", fontsize=8)
        self.figure.tight_layout()
        self.canvas.draw()

    # ------------------------------------------------------------------
    # Danh sách mặt cắt
    # ------------------------------------------------------------------
    def store_current_section(self):
        s = self.calculate_and_plot()
        if not s:
            return
        s["lob_text"], s["rob_text"] = self.txt_lob.text(), self.txt_rob.text()
        self.sections[s["name"]] = s
        self.refresh_section_list()

    def refresh_section_list(self):
        self.lst_sections.clear()
        for s in sorted(self.sections.values(), key=lambda s: s["station"]):
            self.lst_sections.addItem(f"{s['name']}  (Lý trình {s['station']:g} m)")
            self.lst_sections.item(self.lst_sections.count() - 1).setData(Qt.UserRole, s["name"])

    def _selected_stored(self):
        item = self.lst_sections.currentItem()
        return self.sections.get(item.data(Qt.UserRole)) if item else None

    def remove_stored_section(self):
        s = self._selected_stored()
        if s:
            del self.sections[s["name"]]
            self.refresh_section_list()

    def load_stored_section(self):
        s = self._selected_stored()
        if not s:
            return
        for widget, value in ((self.txt_section_name, s["name"]), (self.txt_station, f"{s['station']:g}"),
                              (self.txt_river, s["river"]), (self.txt_reach, s["reach"]),
                              (self.txt_bm, f"{s['bm']:.3f}"), (self.txt_bs, f"{s['bs']:.3f}"),
                              (self.txt_close_fs, f"{s['close_fs']:.3f}"), (self.txt_tol, f"{s['tol']:.3f}"),
                              (self.txt_wl, f"{s['wl']:.3f}"), (self.txt_flood, f"{s['flood']:.3f}"),
                              (self.txt_lob, s.get("lob_text", "")), (self.txt_rob, s.get("rob_text", ""))):
            widget.setText(value)
        for widget, value in zip((self.txt_n_lob, self.txt_n_ch, self.txt_n_rob), s["mann"]):
            widget.setText(f"{value:g}")
        self.set_table_rows(s["readings"])
        self.calculate_and_plot()

    # ------------------------------------------------------------------
    # Xuất dữ liệu
    # ------------------------------------------------------------------
    def export_sections(self, need_geometry=False):
        """Danh sách mặt cắt cần xuất, kèm tọa độ thực (cutline, X/Y từng điểm) nếu có."""
        if self.sections:
            secs = list(self.sections.values())
        else:
            s = self.calculate_and_plot()
            if not s:
                return None
            secs = [s]
        out, missing = [], []
        for s in secs:
            s = dict(s)
            geom = self._section_geometry(s)
            if geom is not None:
                line = geom.asPolyline() if not geom.isMultipart() else geom.asMultiPolyline()[0]
                s["cutline"] = [(p.x(), p.y()) for p in line]
                pts = []
                for x, z, note in s["points"]:
                    g = geom.interpolate(min(max(x, 0.0), geom.length()))
                    p = g.asPoint()
                    pts.append((x, z, note, p.x(), p.y()))
                s["points"] = pts
            else:
                s["cutline"] = None
                missing.append(s["name"])
            out.append(s)
        out.sort(key=lambda s: -s["station"])
        # Khoảng cách tới mặt cắt hạ lưu kế tiếp
        for i, s in enumerate(out):
            d = s["station"] - out[i + 1]["station"] if i + 1 < len(out) else 0.0
            s["lengths"] = (abs(d), abs(d), abs(d))
        if need_geometry and missing:
            QMessageBox.warning(self, "Thiếu tọa độ tuyến",
                                "Các mặt cắt sau chưa gắn với tuyến trên bản đồ nên sẽ không có tọa độ thực: "
                                + ", ".join(missing))
        return out

    def _section_geometry(self, s):
        layer = QgsProject.instance().mapLayer(s.get("layer_id")) if s.get("layer_id") else None
        if layer is None or s.get("fid") is None:
            return None
        f = layer.getFeature(s["fid"])
        return f.geometry() if f.isValid() and not f.geometry().isEmpty() else None

    def _save_path(self, title, default, filt):
        path, _ = QFileDialog.getSaveFileName(self, title, default, filt)
        return path

    def _write(self, path, text):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        QMessageBox.information(self, "Thành công", f"Đã xuất tệp:\n{path}")

    def export_csv(self):
        secs = self.export_sections()
        if not secs:
            return
        path = self._save_path("Lưu bảng Station-Elevation (CSV)",
                               f"{secs[0]['name']}.csv" if len(secs) == 1 else "MatCat.csv", "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            wr = csv.writer(f)
            wr.writerow(["River", "Reach", "Section", "RS_m", "Station_X_m", "Elevation_Z_m",
                         "MapX", "MapY", "Description"])
            for s in secs:
                for p in s["points"]:
                    mx, my = (f"{p[3]:.3f}", f"{p[4]:.3f}") if len(p) >= 5 else ("", "")
                    wr.writerow([s["river"], s["reach"], s["name"], f"{s['station']:g}",
                                 f"{p[0]:.3f}", f"{p[1]:.3f}", mx, my, p[2]])
        QMessageBox.information(self, "Thành công", f"Đã xuất tệp:\n{path}")

    def export_sdf(self):
        secs = self.export_sections(need_geometry=True)
        if not secs:
            return
        path = self._save_path("Xuất HEC-RAS GIS Import (.sdf)", "MatCat_HECRAS.sdf", "HEC-RAS SDF (*.sdf)")
        if path:
            self._write(path, core.hecras_sdf_text(secs, secs[0]["river"], secs[0]["reach"]))

    def export_g01(self):
        secs = self.export_sections()
        if not secs:
            return
        path = self._save_path("Xuất HEC-RAS Geometry (.g01)", "MatCat.g01", "HEC-RAS Geometry (*.g01 *.geo)")
        if path:
            title = os.path.splitext(os.path.basename(path))[0]
            self._write(path, core.hecras_geometry_text(secs, title, secs[0]["river"], secs[0]["reach"]))

    def export_mike11(self):
        secs = self.export_sections()
        if not secs:
            return
        path = self._save_path("Xuất MIKE 11 Cross-Section Raw Data (.txt)", "MatCat_MIKE11.txt", "Text (*.txt)")
        if path:
            self._write(path, core.mike11_text(secs, secs[0]["river"]))

    def create_3d_layers(self):
        secs = self.export_sections(need_geometry=True)
        if not secs:
            return
        secs = [s for s in secs if s["cutline"]]
        if not secs:
            QMessageBox.warning(self, "Thiếu lớp tuyến",
                                "Vui lòng chọn lớp tuyến mặt cắt và đối tượng tuyến để gắn tọa độ thực.")
            return
        crs = QgsProject.instance().mapLayer(secs[0]["layer_id"]).crs().authid()
        tag = secs[0]["name"] if len(secs) == 1 else "MatCat"
        pt = QgsVectorLayer(f"PointZ?crs={crs}", f"{tag}_Points3D", "memory")
        ln = QgsVectorLayer(f"LineStringZ?crs={crs}", f"{tag}_Line3D", "memory")
        pt.dataProvider().addAttributes([
            QgsField("MatCat", QVariant.String), QgsField("LyTrinh_m", QVariant.Double),
            QgsField("KhoangCach", QVariant.Double), QgsField("CaoDo_Z", QVariant.Double),
            QgsField("GhiChu", QVariant.String)])
        ln.dataProvider().addAttributes([
            QgsField("MatCat", QVariant.String), QgsField("LyTrinh_m", QVariant.Double),
            QgsField("MucNuoc", QVariant.Double), QgsField("VetLu", QVariant.Double),
            QgsField("A_m2", QVariant.Double), QgsField("P_m", QVariant.Double),
            QgsField("R_m", QVariant.Double)])
        pt.updateFields()
        ln.updateFields()
        pfeats, lfeats = [], []
        for s in secs:
            verts = []
            for x, z, note, mx, my in s["points"]:
                f = QgsFeature(pt.fields())
                f.setGeometry(QgsGeometry(QgsPoint(mx, my, z)))
                f.setAttributes([s["name"], s["station"], x, round(z, 3), note])
                pfeats.append(f)
                verts.append(QgsPoint(mx, my, z))
            f = QgsFeature(ln.fields())
            f.setGeometry(QgsGeometry(QgsLineString(verts)))
            f.setAttributes([s["name"], s["station"], s["wl"], s["flood"],
                             round(s["area"], 3), round(s["perim"], 3), round(s["radius"], 4)])
            lfeats.append(f)
        pt.dataProvider().addFeatures(pfeats)
        ln.dataProvider().addFeatures(lfeats)
        for lyr in (pt, ln):
            lyr.updateExtents()
            QgsProject.instance().addMapLayer(lyr)
        QMessageBox.information(
            self, "Hoàn tất",
            f"Đã tạo lớp '{pt.name()}' và '{ln.name()}'.\nNhấp chuột phải vào lớp → Export → "
            "Save Features As… để lưu sang Shapefile (.shp) hoặc AutoCAD (.dxf).")

    def cleanup(self):
        """Ngắt kết nối tín hiệu dự án khi gỡ plugin."""
        for sig in (QgsProject.instance().layersAdded, QgsProject.instance().layersRemoved):
            try:
                sig.disconnect(self.load_line_layers)
            except (TypeError, RuntimeError):
                pass
