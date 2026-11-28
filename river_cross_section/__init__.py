# -*- coding: utf-8 -*-
def classFactory(iface):  # noqa: N802 (tên hàm bắt buộc của QGIS)
    from .river_survey_plugin import RiverCrossSectionPlugin
    return RiverCrossSectionPlugin(iface)
