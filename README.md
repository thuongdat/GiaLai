# GiaLai

- `index.html`: trang nhúng WebGIS Google Earth Engine *Hiện trạng bồi lở, mất dòng & biến động sông suối, ao hồ tỉnh Gia Lai (2005–2025)*.
- `river_cross_section/`: plugin QGIS **River Cross-Section Survey** (khảo sát mặt cắt sông 5 bước).

## Plugin QGIS: River Cross-Section Survey (v1.1.0)

Yêu cầu: QGIS 3.30 trở lên (đã nhắm tới 3.40 LTR), dùng matplotlib có sẵn trong QGIS.

### Cài đặt

1. Tải tệp `dist/river_cross_section_plugin_v1.1.0.zip`.
2. QGIS → **Plugins → Manage and Install Plugins… → Install from ZIP** → chọn tệp ZIP → **Install Plugin**.
3. Mở tại **Vector → Thủy văn - Tài nguyên nước → Khảo sát Mặt cắt Sông (5 Bước)** hoặc biểu tượng trên thanh công cụ.

### Chức năng

| Bước | Chức năng |
|---|---|
| 1A | Tự phát sinh tuyến mặt cắt vuông góc tim sông theo bước khoảng cách và bề rộng mỗi bên; thuộc tính `Ten_MC`, `LyTrinh_m`, `BeRong_m`. Tim sông số hóa theo chiều dòng chảy, hệ tọa độ phẳng (VN-2000). |
| 1–2 | Chọn tuyến mặt cắt trên bản đồ, nhập cao độ mốc BM, mia sau BS → HI = BM + BS. |
| 3–4 | Bảng số đọc mia trước FS theo khoảng cách thước dây X → Elev = HI − FS. Nhập/lưu CSV số đọc. |
| 5 | Mực nước, vết lũ lịch sử, kiểm tra sai số khép tuyến về mốc BM (ngưỡng tùy chỉnh, mặc định ±0.015 m). |
| Thủy lực | Diện tích ướt A, chu vi ướt P, bán kính thủy lực R = A/P, bề rộng mặt nước B, cọc bờ LOB/ROB (tự động hoặc nhập tay). |
| Xuất | CSV Station–Elevation; HEC-RAS GIS Import (`.sdf`) và hình học dạng văn bản (`.g01`) với `#Sta/Elev`, `#Mann`, `Bank Sta`, `XS GIS Cut Line`; MIKE 11 Cross-Section Raw Data (`.txt`) với mã `<#1>` bờ trái, `<#2>` điểm thấp nhất, `<#3>` bờ phải; lớp 3D PointZ + LineStringZ để lưu Shapefile/DXF. |

Có thể lưu nhiều mặt cắt vào danh sách để xuất một lần cho cả đoạn sông. Khi xuất HEC-RAS, khoảng cách tới mặt cắt hạ lưu được lấy theo hiệu lý trình.

### Phát triển

```bash
python3 -m pytest tests     # kiểm thử thuật toán lõi (survey_core.py, không cần QGIS)
python3 build_plugin.py     # tạo dist/river_cross_section_plugin_v<version>.zip
```
